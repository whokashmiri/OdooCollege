
import math

from odoo import _, api, fields, models, Command
from odoo.exceptions import AccessError, ValidationError


TASK_PRIORITIES = [
    ("low", "Low"),
    ("normal", "Normal"),
    ("high", "High"),
    ("urgent", "Urgent"),
    ("critical", "Critical"),
]


TASK_STATES = [
    ("new", "New"),
    ("to_do", "To Do"),
    ("in_progress", "In Progress"),
    ("in_review", "In Review"),
    ("blocked", "Blocked"),
    ("completed", "Completed"),
    ("cancelled", "Cancelled"),
]


TASK_TRANSITIONS = {
    "new": {
        "to_do",
        "cancelled",
    },
    "to_do": {
        "in_progress",
        "blocked",
        "cancelled",
    },
    "in_progress": {
        "in_review",
        "blocked",
        "cancelled",
    },
    "in_review": {
        "in_progress",
        "completed",
        "cancelled",
    },
    "blocked": {
        "in_progress",
        "cancelled",
    },
    "completed": {
        "to_do",
    },
    "cancelled": set(),
}


MEMBER_TRANSITIONS = {
    ("to_do", "in_progress"),
    ("to_do", "blocked"),
    ("in_progress", "in_review"),
    ("in_progress", "blocked"),
    ("blocked", "in_progress"),
}


class ProjectTaskItem(models.Model):
    _name = "project.task.item"
    _description = "Project Task"
    _order = "id desc"
    _rec_name = "name"
    _check_company_auto = True
    _allow_sudo_commands = False

    name = fields.Char(
        string="Task Name",
        required=True,
        index=True,
    )

    reference = fields.Char(
        string="Task Reference",
        required=True,
        readonly=True,
        copy=False,
        index=True,
    )

    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Project",
        required=True,
        index=True,
        ondelete="restrict",
    )

    company_id = fields.Many2one(
        related="workspace_id.company_id",
        string="Company",
        store=True,
        readonly=True,
        index=True,
    )

    description = fields.Text(
        string="Description",
    )

    assigned_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="project_task_item_assignee_rel",
        column1="task_id",
        column2="user_id",
        string="Assignees",
        check_company=True,
        copy=False,
    )

    created_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Created By",
        required=True,
        readonly=True,
        copy=False,
        index=True,
        ondelete="restrict",
    )

    assignment_history = fields.Text(
        string="Assignment History",
        readonly=True,
        copy=False,
    )

    planned_start = fields.Datetime(
        string="Planned Start",
    )

    planned_end = fields.Datetime(
        string="Planned End",
    )

    actual_start = fields.Datetime(
        string="Actual Start",
        readonly=True,
        copy=False,
    )

    actual_end = fields.Datetime(
        string="Actual Completion",
        readonly=True,
        copy=False,
    )

    last_completed_at = fields.Datetime(
        string="Last Completed At",
        readonly=True,
        copy=False,
    )

    deadline = fields.Datetime(
        string="Deadline",
        index=True,
    )

    estimated_hours = fields.Float(
        string="Estimated Hours",
        default=0.0,
    )

    actual_hours = fields.Float(
        string="Actual Hours",
        default=0.0,
        copy=False,
    )

    priority = fields.Selection(
        selection=TASK_PRIORITIES,
        string="Priority",
        required=True,
        default="normal",
        index=True,
    )

    state = fields.Selection(
        selection=TASK_STATES,
        string="Status",
        required=True,
        default="new",
        readonly=True,
        index=True,
        copy=False,
    )

    tag_ids = fields.Many2many(
        comodel_name="project.task.tag",
        relation="project_task_item_tag_rel",
        column1="task_id",
        column2="tag_id",
        string="Tags",
        check_company=True,
    )

    progress = fields.Float(
        string="Progress (%)",
        default=0.0,
        copy=False,
    )

    is_overdue = fields.Boolean(
        string="Overdue",
        compute="_compute_is_overdue",
    )

    available_assignee_ids = fields.Many2many(
        comodel_name="res.users",
        string="Available Assignees",
        compute="_compute_available_assignees",
    )

    can_manage_task = fields.Boolean(
        compute="_compute_task_permissions",
    )

    can_update_task = fields.Boolean(
        compute="_compute_task_permissions",
    )

    _unique_task_reference = models.Constraint(
        "UNIQUE(reference)",
        "The task reference must be unique.",
    )

    _check_planned_dates = models.Constraint(
        """
        CHECK(
            planned_start IS NULL
            OR planned_end IS NULL
            OR planned_end >= planned_start
        )
        """,
        "Planned end cannot precede planned start.",
    )



    @api.depends("deadline", "state")
    def _compute_is_overdue(self):
        now = fields.Datetime.now()

        for task in self:
            task.is_overdue = bool(
                task.deadline
                and task.deadline < now
                and task.state not in (
                    "completed",
                    "cancelled",
                )
            )

    @api.depends(
        "workspace_id",
        "workspace_id.member_ids.state",
        "workspace_id.member_ids.role",
        "workspace_id.member_ids.user_id",
    )
    @api.depends_context("uid", "company")
    def _compute_available_assignees(self):
        Users = self.env["res.users"]

        Membership = self.env[
            "project.workspace.member"
        ].sudo()

        for task in self:
            task.available_assignee_ids = Users.browse([])

            workspace = task.workspace_id

            if not workspace:
                continue

            try:
                workspace.check_access("read")

            except AccessError:
                continue

            memberships = Membership.search([
                ("workspace_id", "=", workspace.id),
                ("state", "=", "active"),
                ("role", "in", ["manager", "member"]),
            ])

            eligible_ids = []

            for membership in memberships:
                try:
                    Membership._check_user_eligibility(
                        workspace,
                        membership.user_id,
                        membership.role,
                    )

                except ValidationError:
                    continue

                eligible_ids.append(
                    membership.user_id.id
                )

            task.available_assignee_ids = Users.browse(
                eligible_ids
            )

    @api.depends(
        "workspace_id",
        "workspace_id.state",
        "workspace_id.active",
        "assigned_user_ids",
        "state",
    )
    @api.depends_context("uid", "company")
    def _compute_task_permissions(self):
        for task in self:
            task.can_manage_task = False
            task.can_update_task = False

            if not task.workspace_id:
                continue

            try:
                task.workspace_id._check_task_project_open()

                if not task.id:
                    task.workspace_id._check_project_manager_authority()
                    authority = "manager"

                else:
                    authority = task._get_task_authority()

            except (AccessError, ValidationError):
                continue

            task.can_manage_task = (
                authority == "manager"
            )

            task.can_update_task = bool(
                task.state not in (
                    "completed",
                    "cancelled",
                )
                and (
                    authority == "manager"
                    or self.env.uid
                    in task.assigned_user_ids.ids
                )
            )

    @api.constrains(
        "planned_start",
        "planned_end",
        "actual_start",
        "actual_end",
    )
    def _check_task_dates(self):
        for task in self:
            if (
                task.planned_start
                and task.planned_end
                and task.planned_end < task.planned_start
            ):
                raise ValidationError(
                    _("Planned end cannot precede "
                      "planned start.")
                )

            if (
                task.actual_start
                and task.actual_end
                and task.actual_end < task.actual_start
            ):
                raise ValidationError(
                    _("Actual completion cannot precede "
                      "actual start.")
                )

    @api.constrains(
        "estimated_hours",
        "actual_hours",
        "progress",
        "state",
    )
    def _check_task_numbers(self):
        for task in self:
            for value in (
                task.estimated_hours,
                task.actual_hours,
                task.progress,
            ):
                if not math.isfinite(value) or value < 0:
                    raise ValidationError(
                        _("Hours and progress must be "
                          "finite, non-negative numbers.")
                    )

            if task.state == "completed":
                if task.progress != 100:
                    raise ValidationError(
                        _("Completed tasks must have "
                          "100 percent progress.")
                    )

            elif task.progress >= 100:
                raise ValidationError(
                    _("Unfinished tasks must have "
                      "progress below 100 percent.")
                )




    def _get_task_authority(self):
        self.ensure_one()
        self.check_access("write")

        user = self.env.user

        if not user.active:
            raise AccessError(
                _("Your user account is inactive.")
            )

        workspace = self.workspace_id
        workspace.check_access("read")

        try:
            workspace._check_project_manager_authority()
            return "manager"

        except AccessError:
            pass

        if not user.has_group(
            "project_collaboration."
            "group_collaboration_project_member"
        ):
            raise AccessError(
                _("Project membership authority is required.")
            )

        membership = self.env[
            "project.workspace.member"
        ].sudo().search([
            ("workspace_id", "=", workspace.id),
            ("user_id", "=", user.id),
            ("role", "=", "member"),
            ("state", "=", "active"),
        ], limit=1)

        if not membership:
            raise AccessError(
                _("An eligible active project "
                  "membership is required.")
            )

        membership._check_user_eligibility(
            workspace,
            membership.user_id,
            membership.role,
        )

        return "member"

    @api.model
    def _resolve_relation_commands(
        self,
        commands,
        existing_ids=None,
    ):
        result = set(existing_ids or [])

        if commands is False:
            return []

        if not isinstance(commands, (tuple, list)):
            raise ValidationError(
                _("Invalid relational command format.")
            )

        def validate_id(record_id):
            if (
                type(record_id) is not int
                or record_id <= 0
            ):
                raise ValidationError(
                    _("A valid related record ID is required.")
                )

            return record_id

        for command in commands:
            if (
                not isinstance(command, (tuple, list))
                or len(command) != 3
            ):
                raise ValidationError(
                    _("Invalid relational command.")
                )

            operation, record_id, payload = command

            if type(operation) is not int:
                raise ValidationError(
                    _("Invalid relational operation.")
                )

            if operation == Command.SET:
                if not isinstance(payload, (tuple, list)):
                    raise ValidationError(
                        _("Invalid related record IDs.")
                    )

                result = {
                    validate_id(value)
                    for value in payload
                }

            elif operation == Command.LINK:
                result.add(
                    validate_id(record_id)
                )

            elif operation == Command.UNLINK:
                result.discard(
                    validate_id(record_id)
                )

            elif operation == Command.CLEAR:
                result.clear()

            else:
                raise AccessError(
                    _("Creating, editing or deleting related "
                      "records through task assignments "
                      "or tags is prohibited.")
                )

        return sorted(result)

    @api.model
    def _check_assignee_eligibility(
        self,
        workspace,
        user_ids,
    ):
        if not user_ids:
            return

        Membership = self.env[
            "project.workspace.member"
        ].sudo()

        memberships = Membership.search([
            ("workspace_id", "=", workspace.id),
            ("user_id", "in", user_ids),
            ("state", "=", "active"),
            ("role", "in", ["manager", "member"]),
        ])

        eligible_ids = set()

        for membership in memberships:
            Membership._check_user_eligibility(
                workspace,
                membership.user_id,
                membership.role,
            )

            eligible_ids.add(
                membership.user_id.id
            )

        if eligible_ids != set(user_ids):
            raise ValidationError(
                _("Every assignee must be an eligible "
                  "active internal member of this project.")
            )

    @api.model
    def _check_task_tags(
        self,
        workspace,
        tag_ids,
    ):
        if not tag_ids:
            return

        tags = self.env[
            "project.task.tag"
        ].sudo().search([
            ("id", "in", tag_ids),
            ("workspace_id", "=", workspace.id),
        ])

        if set(tags.ids) != set(tag_ids):
            raise ValidationError(
                _("All task tags must belong "
                  "to the same project as the task.")
            )

    def _assignment_log(self, previous_ids, new_ids, event):
        self.ensure_one()

        timestamp = fields.Datetime.to_string(
            fields.Datetime.now()
        )

        line = (
            f"{timestamp} UTC | "
            f"Actor ID: {self.env.uid} | "
            f"{event} | "
            f"Previous user IDs: {sorted(previous_ids)} | "
            f"New user IDs: {sorted(new_ids)}"
        )

        if self.assignment_history:
            return (
                self.assignment_history
                + "\n"
                + line
            )

        return line




    @api.model_create_multi
    def create(self, vals_list):
        self.check_access("create")

        self.env[
            "project.security.guard"
        ]._acquire()

        allowed_fields = {
            "name",
            "workspace_id",
            "description",
            "assigned_user_ids",
            "planned_start",
            "planned_end",
            "deadline",
            "estimated_hours",
            "priority",
            "tag_ids",
        }

        clean_context = {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }

        prepared = []

        for vals in vals_list:
            if set(vals) - allowed_fields:
                raise AccessError(
                    _("Protected task fields cannot "
                      "be supplied during creation.")
                )

            values = dict(vals)

            name = values.get("name")

            if not isinstance(name, str) or not name.strip():
                raise ValidationError(
                    _("A task name is required.")
                )

            workspace_id = values.get(
                "workspace_id"
            )

            if (
                type(workspace_id) is not int
                or workspace_id <= 0
            ):
                raise ValidationError(
                    _("A valid project is required.")
                )

            workspace = self.env[
                "project.workspace"
            ].browse(workspace_id).exists()

            if not workspace:
                raise ValidationError(
                    _("The requested project is unavailable.")
                )

            workspace._check_project_manager_authority()
            workspace._check_task_project_open()

            assignee_ids = (
                self._resolve_relation_commands(
                    values.get("assigned_user_ids", []),
                )
            )

            tag_ids = self._resolve_relation_commands(
                values.get("tag_ids", []),
            )

            self._check_assignee_eligibility(
                workspace,
                assignee_ids,
            )

            self._check_task_tags(
                workspace,
                tag_ids,
            )

            reference = self.env.ref(
                "project_collaboration."
                "sequence_project_task_item"
            ).sudo().next_by_id()

            if not reference:
                raise ValidationError(
                    _("Unable to generate a task reference.")
                )

            values.update({
                "name": name.strip(),
                "reference": reference,
                "workspace_id": workspace.id,
                "created_by_id": self.env.uid,
                "assigned_user_ids": [
                    Command.set(assignee_ids),
                ],
                "tag_ids": [
                    Command.set(tag_ids),
                ],
                "state": "new",
                "progress": 0.0,
                "actual_hours": 0.0,
                "actual_start": False,
                "actual_end": False,
                "last_completed_at": False,
                "assignment_history": False,
            })

            prepared.append(values)

        tasks = super(
            ProjectTaskItem,
            self.with_context(clean_context),
        ).create(prepared)

        for task in tasks:
            if task.assigned_user_ids:
                history = task._assignment_log(
                    [],
                    task.assigned_user_ids.ids,
                    "Initial assignment",
                )

                super(
                    ProjectTaskItem,
                    task,
                ).write({
                    "assignment_history": history,
                })

        return tasks



    def write(self, vals):
        self.check_access("write")

        self.env[
            "project.security.guard"
        ]._acquire()

        manager_fields = {
            "name",
            "description",
            "assigned_user_ids",
            "planned_start",
            "planned_end",
            "deadline",
            "estimated_hours",
            "actual_hours",
            "priority",
            "tag_ids",
            "progress",
        }

        member_fields = {
            "actual_hours",
            "progress",
        }

        for task in self:
            authority = task._get_task_authority()

            task.workspace_id._check_task_project_open()

            if task.state in (
                "completed",
                "cancelled",
            ):
                raise ValidationError(
                    _("Completed and cancelled tasks "
                      "cannot be edited directly.")
                )

            if authority == "manager":
                allowed_fields = manager_fields

            else:
                if (
                    self.env.uid
                    not in task.assigned_user_ids.ids
                ):
                    raise AccessError(
                        _("You can modify operational fields "
                          "only on tasks assigned to you.")
                    )

                allowed_fields = member_fields

            if set(vals) - allowed_fields:
                raise AccessError(
                    _("One or more task fields are "
                      "protected from this operation.")
                )

            values = dict(vals)

            if "name" in values:
                name = values["name"]

                if (
                    not isinstance(name, str)
                    or not name.strip()
                ):
                    raise ValidationError(
                        _("A task name is required.")
                    )

                values["name"] = name.strip()

            if "assigned_user_ids" in values:
                previous_ids = (
                    task.assigned_user_ids.ids
                )

                new_ids = (
                    task._resolve_relation_commands(
                        values["assigned_user_ids"],
                        previous_ids,
                    )
                )

                task._check_assignee_eligibility(
                    task.workspace_id,
                    new_ids,
                )

                values["assigned_user_ids"] = [
                    Command.set(new_ids),
                ]

                if set(previous_ids) != set(new_ids):
                    values["assignment_history"] = (
                        task._assignment_log(
                            previous_ids,
                            new_ids,
                            "Assignment updated",
                        )
                    )

            if "tag_ids" in values:
                tag_ids = task._resolve_relation_commands(
                    values["tag_ids"],
                    task.tag_ids.ids,
                )

                task._check_task_tags(
                    task.workspace_id,
                    tag_ids,
                )

                values["tag_ids"] = [
                    Command.set(tag_ids),
                ]

            super(
                ProjectTaskItem,
                task,
            ).write(values)

        return True



    def action_transition(self, target_state):
        self.ensure_one()
        self.check_access("write")

        self.env[
            "project.security.guard"
        ]._acquire()

        authority = self._get_task_authority()

        self.workspace_id._check_task_project_open()

        if not isinstance(target_state, str):
            raise ValidationError(
                _("Invalid task workflow state.")
            )

        current_state = self.state

        if target_state not in TASK_TRANSITIONS[
            current_state
        ]:
            raise ValidationError(
                _("The requested task workflow "
                  "transition is not permitted.")
            )

        if authority != "manager":
            if (
                self.env.uid
                not in self.assigned_user_ids.ids
            ):
                raise AccessError(
                    _("Only assigned project members "
                      "can perform this task operation.")
                )

            if (
                current_state,
                target_state,
            ) not in MEMBER_TRANSITIONS:
                raise AccessError(
                    _("This workflow transition "
                      "requires project manager authority.")
                )

        values = {
            "state": target_state,
        }

        now = fields.Datetime.now()

        if target_state == "in_progress":
            if not self.assigned_user_ids:
                raise ValidationError(
                    _("Assign an eligible participant "
                      "before starting the task.")
                )

            self._check_assignee_eligibility(
                self.workspace_id,
                self.assigned_user_ids.ids,
            )

            if not self.actual_start:
                values["actual_start"] = now

        elif target_state == "completed":
            if not self.actual_start:
                raise ValidationError(
                    _("A task must have started "
                      "before it can be completed.")
                )

            values.update({
                "actual_end": now,
                "last_completed_at": now,
                "progress": 100.0,
            })

        elif (
            current_state == "completed"
            and target_state == "to_do"
        ):
            values.update({
                "actual_end": False,
                "progress": 0.0,
            })

        super(
            ProjectTaskItem,
            self,
        ).write(values)

        return True

    def action_workflow(self):
        self.ensure_one()

        return self.action_transition(
            self.env.context.get(
                "task_target_state"
            ),
        )

    def copy(self, default=None):
        raise AccessError(
            _("Task duplication is not supported. "
              "Create a new task instead.")
        )

    def unlink(self):
        raise AccessError(
            _("Project tasks cannot be deleted. "
              "Cancel unfinished tasks instead.")
        )





    @api.model
    def _revoke_assignment(
        self,
        workspace_id,
        user_id,
    ):
        if not self.env.su:
            raise AccessError(
                _("Internal assignment reconciliation "
                  "authority is required.")
            )

        tasks = self.with_context({}).search([
            ("workspace_id", "=", workspace_id),
            ("assigned_user_ids", "in", [user_id]),
        ])

        Membership = self.env[
            "project.workspace.member"
        ]

        for task in tasks:
            previous_ids = (
                task.assigned_user_ids.ids
            )

            remaining_ids = []

            memberships = Membership.search([
                ("workspace_id", "=", workspace_id),
                (
                    "user_id",
                    "in",
                    [
                        record_id
                        for record_id in previous_ids
                        if record_id != user_id
                    ],
                ),
                ("state", "=", "active"),
                ("role", "in", ["manager", "member"]),
            ])

            for membership in memberships:
                try:
                    Membership._check_user_eligibility(
                        task.workspace_id,
                        membership.user_id,
                        membership.role,
                    )

                except ValidationError:
                    continue

                remaining_ids.append(
                    membership.user_id.id
                )

            history = task._assignment_log(
                previous_ids,
                remaining_ids,
                "Membership eligibility revoked",
            )

            super(
                ProjectTaskItem,
                task,
            ).write({
                "assigned_user_ids": [
                    Command.set(remaining_ids),
                ],
                "assignment_history": history,
            })

        return len(tasks)
