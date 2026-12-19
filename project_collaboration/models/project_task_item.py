# project_task_item.py
import math
from datetime import timedelta

from odoo import _, api, fields, models, Command
from odoo.fields import Domain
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
    _inherit = ["mail.thread",]
    _description = "Project Task"
    _mail_post_access = "write"
    _order = "id desc"
    _rec_name = "name"
    _check_company_auto = True
    _allow_sudo_commands = False
    _parent_name = "parent_task_id"
    _parent_store = True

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

    parent_task_id = fields.Many2one(
        comodel_name="project.task.item",
        string="Parent Task",
        index = True,
        ondelete = "restrict",
        check_company=True,
        copy=False,
    )
    child_task_ids = fields.One2many(
        comodel_name="project.task.item",
        inverse_name="parent_task_id",
        string="Subtasks",
        readonly=True,
        copy= False,
    )

    parent_path=fields.Char(
        index= True,
        readonly=True,
        copy=False,
    )


    hierarchy_depth = fields.Integer(
        string="Hierarchy Level",
        compute="_compute_hierarchy_depth",
        store=True,
        recursive=True,
    )

    child_task_count = fields.Integer(
        string="Direct Subtasks",
        compute="_compute_child_task_count",
        store=False,
        compute_sudo=False,
    )

    is_leaf_task = fields.Boolean(
        string="Leaf Task",
        compute="_compute_is_leaf_task",
        store=True,
        compute_sudo=True,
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

    descendant_task_count = fields.Integer(
        string="All Descendants",
        compute="_compute_descendant_task_count",
        compute_sudo=False,
        store=False,
        recursive=True,
    )

    state = fields.Selection(
        selection=TASK_STATES,
        string="Status",
        required=True,
        default="new",
        readonly=True,
        index=True,
        copy=False,
        group_expand=True,
    )

    tag_ids = fields.Many2many(
        comodel_name="project.task.tag",
        relation="project_task_item_tag_rel",
        column1="task_id",
        column2="tag_id",
        string="Tags",
        check_company=True,
    )


    can_start_task = fields.Boolean(
        string="Can Start Task",
        compute="_compute_workflow_buttons",
        compute_sudo=False,
    )

    can_close_task = fields.Boolean(
        string="Can Close Task",
        compute="_compute_workflow_buttons",
        compute_sudo=False,
    )



    manual_progress = fields.Float(
        string="Manual Progress (%)",
        default=0.0,
        copy=False,
    )

    leaf_progress_total = fields.Float(
        compute="_compute_hierarchy_progress",
        store=True,
        recursive=True,
    )

    eligible_leaf_count = fields.Integer(
        compute="_compute_hierarchy_progress",
        store=True,
        recursive=True,
    )

    progress = fields.Float(
        string="Progress (%)",
        compute="_compute_hierarchy_progress",
        store=True,
        recursive=True,
        readonly=True,
    )



    is_overdue = fields.Boolean(
        string="Overdue",
        compute="_compute_deadline_indicators",
        search="_search_is_overdue",
        compute_sudo=False,
    )

    is_due_soon = fields.Boolean(
        string="Due Soon",
        compute="_compute_deadline_indicators",
        search="_search_is_due_soon",
        compute_sudo=False,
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
    def _compute_deadline_indicators(self):
        now = fields.Datetime.now()
        upcoming_limit = now + timedelta(days=7)

        for task in self:
            unfinished = task.state not in (
                "completed",
                "cancelled",
            )

            task.is_overdue = bool(
                unfinished
                and task.deadline
                and task.deadline < now
            )

            task.is_due_soon = bool(
                unfinished
                and task.deadline
                and now <= task.deadline <= upcoming_limit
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



    @api.model
    def _overdue_domain(self):
        return Domain.AND([
            Domain(
                "deadline",
                "!=",
                False,
            ),
            Domain(
                "deadline",
                "<",
                fields.Datetime.now(),
            ),
            Domain(
                "state",
                "not in",
                ["completed", "cancelled"],
            ),
        ])

    @api.model
    def _due_soon_domain(self):
        now = fields.Datetime.now()

        return Domain.AND([
            Domain("deadline", "!=", False),
            Domain("deadline", ">=", now),
            Domain(
                "deadline",
                "<=",
                now + timedelta(days=7),
            ),
            Domain(
                "state",
                "not in",
                ["completed", "cancelled"],
            ),
        ])

    @api.model
    def _search_deadline_boolean(
        self,
        operator,
        value,
        positive_domain,
    ):
        if operator == "=":
            operator = "in"
            value = [value]

        elif operator == "!=":
            operator = "not in"
            value = [value]

        if operator not in ("in", "not in"):
            return NotImplemented

        if not isinstance(value, (list, tuple)):
            return NotImplemented

        if any(
            type(item) is not bool
            for item in value
        ):
            return NotImplemented

        requested = set(value)

        if operator == "not in":
            requested = {True, False} - requested

        if requested == {True, False}:
            return Domain.TRUE

        if not requested:
            return Domain.FALSE

        if requested == {True}:
            return positive_domain

        return ~positive_domain

    @api.model
    def _search_is_overdue(self, operator, value):
        return self._search_deadline_boolean(
            operator,
            value,
            self._overdue_domain(),
        )

    @api.model
    def _search_is_due_soon(self, operator, value):
        return self._search_deadline_boolean(
            operator,
            value,
            self._due_soon_domain(),
        )


    @api.depends(
        "workspace_id",
        "workspace_id.state",
        "workspace_id.active",
        "workspace_id.company_id.active",
        "workspace_id.company_id.collaboration_enabled",
        "workspace_id.member_ids.state",
        "workspace_id.member_ids.role",
        "workspace_id.member_ids.user_id",
        "assigned_user_ids",
        "state",
        "parent_task_id",
        "parent_task_id.state",
        "parent_path",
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
                task._check_open_ancestors()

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
        "manual_progress",
        "state",
    )
    def _check_task_numbers(self):
        for task in self:
            for value in (
                task.estimated_hours,
                task.actual_hours,
                task.manual_progress,
            ):
                if not math.isfinite(value) or value < 0:
                    raise ValidationError(
                        _("Hours and manual progress must "
                          "be finite, non-negative numbers.")
                    )

            if task.state == "completed":
                if task.manual_progress != 100.0:
                    raise ValidationError(
                        _("Completed tasks must have "
                          "100 percent manual progress.")
                    )

            elif task.manual_progress >= 100.0:
                raise ValidationError(
                    _("Unfinished tasks must have manual "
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

            if (
                not isinstance(operation, int)
                or isinstance(operation, bool)
            ):
                raise ValidationError(
                    _("Invalid relational operation.")
                )

            operation = int(operation)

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



    @api.model
    @api.model_create_multi
    def create(self, vals_list):
        self = self.with_context(
            tracking_disable=True,
        )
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
            "parent_task_id",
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

            parent = self._get_validated_parent(
                workspace,
                values.get("parent_task_id", False),
            )

            self._check_new_task_depth(
                workspace,
                parent,
            )

            values["parent_task_id"] = (
                parent.id if parent else False
            )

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
                "manual_progress": 0.0,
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

        self = self.with_context(
            tracking_disable=True,
        )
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
            "manual_progress",
            "parent_task_id",
        }

        member_fields = {
            "actual_hours",
            "progress",
            "manual_progress",
        }

        for task in self:
            authority = task._get_task_authority()

            task.workspace_id._check_task_project_open()
            task._check_open_ancestors()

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


            if "progress" in values:
                if "manual_progress" in values:
                    raise ValidationError(
                        _("Supply only one manual "
                          "progress value.")
                    )

                values["manual_progress"] = (
                    values.pop("progress")
                )

            if "manual_progress" in values:
                if task.child_task_ids:
                    raise ValidationError(
                        _("Parent task progress is "
                          "calculated from subtasks "
                          "and cannot be edited directly.")
                    )

                proposed_progress = (
                    values["manual_progress"]
                )

                if (
                    type(proposed_progress)
                    not in (int, float)
                    or not math.isfinite(proposed_progress)
                    or proposed_progress < 0
                    or proposed_progress >= 100
                ):
                    raise ValidationError(
                        _("Manual progress must be "
                          "between 0 and less than 100.")
                    )



            if "parent_task_id" in values:
                parent = task._get_validated_parent(
                    task.workspace_id,
                    values["parent_task_id"],
                    moving_task=task,
                )

                task._check_subtree_move(parent)

                values["parent_task_id"] = (
                    parent.id if parent else False
                )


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





    def action_open_subtasks(self):
        self.ensure_one()
        self.check_access("read")

        return {
            "type": "ir.actions.act_window",
            "name": _("Subtasks"),
            "res_model": "project.task.item",
            "view_mode": "list,form",
            "domain": [
                ("workspace_id", "=", self.workspace_id.id),
                ("parent_task_id", "=", self.id),
            ],
            "context": {
                "default_workspace_id": self.workspace_id.id,
                "default_parent_task_id": self.id,
            },
            "target": "current",
        }

    def action_open_parent_task(self):
        self.ensure_one()
        self.check_access("read")

        parent = self.parent_task_id

        if not parent:
            raise ValidationError(
                _("This task has no parent task.")
            )

        parent.check_access("read")

        return {
            "type": "ir.actions.act_window",
            "name": _("Parent Task"),
            "res_model": "project.task.item",
            "res_id": parent.id,
            "view_mode": "form",
            "target": "current",
        }



    def _check_descendants_terminal(self):
        self.ensure_one()
        self.check_access("read")

        unfinished_count = self.sudo().search_count([
            ("workspace_id", "=", self.workspace_id.id),
            ("id", "child_of", self.id),
            ("id", "!=", self.id),
            (
                "state",
                "not in",
                ["completed", "cancelled"],
            ),
        ])

        if unfinished_count:
            raise ValidationError(
                _(
                    "This task has %(count)s unfinished "
                    "descendant task(s). Complete or cancel "
                    "them before closing the parent task."
                ) % {
                    "count": unfinished_count,
                }
            )




    def action_transition(self, target_state):
        self = self.with_context(
            tracking_disable=True,
        )
        self.ensure_one()
        self.check_access("write")

        self.env[
            "project.security.guard"
        ]._acquire()

        authority = self._get_task_authority()

        self.workspace_id._check_task_project_open()
        self._check_open_ancestors()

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

        if target_state in ("completed", "cancelled"):
            self._check_descendants_terminal()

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
                "manual_progress": 100.0,
            })

        elif (
            current_state == "completed"
            and target_state == "to_do"
        ):
            values.update({
                "actual_end": False,
                "manual_progress": 0.0,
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

        tasks = self.with_context(
            {},
            tracking_disable=True,
            ).search([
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



    @api.depends(
        "parent_task_id",
        "parent_task_id.hierarchy_depth",
    )
    def _compute_hierarchy_depth(self):
        for task in self:
            if task.parent_task_id:
                task.hierarchy_depth = (
                    task.parent_task_id.hierarchy_depth + 1
                )
            else:
                task.hierarchy_depth = 1

    @api.depends("child_task_ids")
    def _compute_child_task_count(self):
        for task in self:
            task.child_task_count = len(task.child_task_ids)

    @api.depends("child_task_ids")
    def _compute_is_leaf_task(self):
        for task in self:
            task.is_leaf_task = not bool(task.child_task_ids)


    @api.model
    def _get_validated_parent(
        self,
        workspace,
        parent_id,
        moving_task=None,
    ):
        if parent_id is False or parent_id is None:
            return self.browse([])

        if type(parent_id) is not int or parent_id <= 0:
            raise ValidationError(
                _("A valid parent task is required.")
            )

        parent = self.browse(parent_id).exists()

        if not parent:
            raise ValidationError(
                _("The requested parent task is unavailable.")
            )

        parent.check_access("read")

        if parent.workspace_id != workspace:
            raise ValidationError(
                _("Parent and child tasks must belong "
                  "to the same project.")
            )

        if parent.company_id != workspace.company_id:
            raise ValidationError(
                _("Parent and child tasks must belong "
                  "to the same company.")
            )

        current = parent
        visited = set()

        while current:
            if current.id in visited:
                raise ValidationError(
                    _("A circular task relationship exists.")
                )

            if moving_task and current.id == moving_task.id:
                raise ValidationError(
                    _("A task cannot become its own ancestor.")
                )

            visited.add(current.id)

            if current.workspace_id != workspace:
                raise ValidationError(
                    _("Invalid cross-project hierarchy.")
                )

            if current.state in (
                "completed",
                "cancelled",
            ):
                raise ValidationError(
                    _("Tasks cannot be placed below "
                      "completed or cancelled ancestors.")
                )

            current = current.parent_task_id

        return parent

    def _check_open_ancestors(self):
        for task in self:
            ancestor = task.parent_task_id
            visited = set()

            while ancestor:
                if ancestor.id in visited:
                    raise ValidationError(
                        _("A circular task relationship exists.")
                    )

                visited.add(ancestor.id)

                if ancestor.state in (
                    "completed",
                    "cancelled",
                ):
                    raise ValidationError(
                        _("Tasks below completed or cancelled "
                          "ancestors cannot be modified.")
                    )

                ancestor = ancestor.parent_task_id

    @api.model
    def _check_new_task_depth(
        self,
        workspace,
        parent,
    ):
        proposed_depth = (
            parent.hierarchy_depth + 1
            if parent
            else 1
        )

        maximum_depth = (
            workspace.company_id.sudo()
            .workspace_max_task_depth
        )

        if proposed_depth > maximum_depth:
            raise ValidationError(
                _(
                    "The proposed task level %(depth)s "
                    "exceeds the company maximum "
                    "of %(maximum)s levels."
                ) % {
                    "depth": proposed_depth,
                    "maximum": maximum_depth,
                }
            )

    def _check_subtree_move(self, parent):
        self.ensure_one()
        self.check_access("write")

        self._check_open_ancestors()

        descendants = self.sudo().search([
            ("workspace_id", "=", self.workspace_id.id),
            ("id", "child_of", self.id),
        ])

        subtree_height = max(
            (
                task.hierarchy_depth
                - self.hierarchy_depth
                + 1
                for task in descendants
            ),
            default=1,
        )

        proposed_depth = (
            parent.hierarchy_depth + 1
            if parent
            else 1
        )

        deepest_level = (
            proposed_depth
            + subtree_height
            - 1
        )

        maximum_depth = (
            self.workspace_id.company_id.sudo()
            .workspace_max_task_depth
        )

        if deepest_level > maximum_depth:
            raise ValidationError(
                _(
                    "Moving this task would place its "
                    "deepest descendant at level %(depth)s. "
                    "The company maximum is %(maximum)s."
                ) % {
                    "depth": deepest_level,
                    "maximum": maximum_depth,
                }
            )

    @api.constrains(
        "parent_task_id",
        "workspace_id",
    )
    def _check_hierarchy_consistency(self):
        for task in self:
            current = task.parent_task_id
            visited = {task.id}
            depth = 1

            while current:
                if current.id in visited:
                    raise ValidationError(
                        _("Circular task relationships "
                          "are prohibited.")
                    )

                if current.workspace_id != task.workspace_id:
                    raise ValidationError(
                        _("All ancestors must belong "
                          "to the same project.")
                    )

                if current.company_id != task.company_id:
                    raise ValidationError(
                        _("All ancestors must belong "
                          "to the same company.")
                    )

                visited.add(current.id)
                depth += 1
                current = current.parent_task_id

            maximum_depth = (
                task.workspace_id.company_id.sudo()
                .workspace_max_task_depth
            )

            if depth > maximum_depth:
                raise ValidationError(
                    _("The maximum task hierarchy "
                      "depth has been exceeded.")
                )




    @api.depends(
        "child_task_ids",
        "child_task_ids.descendant_task_count",
    )
    @api.depends_context("uid", "company")
    def _compute_descendant_task_count(self):
        for task in self:
            task.descendant_task_count = 0

            if not task.id:
                continue

            task.check_access("read")

            task.descendant_task_count = self.search_count([
                ("workspace_id", "=", task.workspace_id.id),
                ("id", "child_of", task.id),
                ("id", "!=", task.id),
            ])

    def action_open_all_descendants(self):
        self.ensure_one()
        self.check_access("read")

        return {
            "type": "ir.actions.act_window",
            "name": _("All Descendant Tasks"),
            "res_model": "project.task.item",
            "view_mode": "list,kanban,form",
            "views": [
                (False, "list"),
                (False, "kanban"),
                (False, "form"),
            ],
            "domain": [
                ("workspace_id", "=", self.workspace_id.id),
                ("id", "child_of", self.id),
                ("id", "!=", self.id),
            ],
            "context": {
                "default_workspace_id": self.workspace_id.id,
                "default_parent_task_id": self.id,
            },
            "target": "current",
        }

    def action_open_project(self):
        self.ensure_one()
        self.check_access("read")

        workspace = self.workspace_id

        workspace.check_access("read")

        return {
            "type": "ir.actions.act_window",
            "name": _("Project Workspace"),
            "res_model": "project.workspace",
            "res_id": workspace.id,
            "view_mode": "form",
            "views": [
                (False, "form"),
            ],
            "target": "current",
        }




    @api.depends(
        "workspace_id",
        "workspace_id.state",
        "workspace_id.active",
        "workspace_id.company_id.active",
        "workspace_id.company_id.collaboration_enabled",
        "workspace_id.member_ids.state",
        "workspace_id.member_ids.role",
        "workspace_id.member_ids.user_id",
        "assigned_user_ids",
        "state",
        "parent_task_id",
        "parent_task_id.state",
        "parent_path",
        "child_task_ids",
        "child_task_ids.state",
        "descendant_task_count",
        "can_manage_task",
        "can_update_task",
    )
    @api.depends_context("uid", "company")
    def _compute_workflow_buttons(self):
        for task in self:
            task.can_start_task = False
            task.can_close_task = False

            if not task.id:
                continue

            task.check_access("read")

            if not task.can_update_task:
                continue

            if (
                task.state in (
                    "to_do",
                    "blocked",
                    "in_review",
                )
                and task.assigned_user_ids
            ):
                if (
                    task.state != "in_review"
                    or task.can_manage_task
                ):
                    try:
                        task._check_assignee_eligibility(
                            task.workspace_id,
                            task.assigned_user_ids.ids,
                        )

                    except ValidationError:
                        pass

                    else:
                        task.can_start_task = True

            if task.can_manage_task:
                try:
                    task._check_descendants_terminal()

                except ValidationError:
                    continue

                task.can_close_task = True



    @api.depends(
        "manual_progress",
        "state",
        "child_task_ids",
        "child_task_ids.leaf_progress_total",
        "child_task_ids.eligible_leaf_count",
    )
    def _compute_hierarchy_progress(self):
        for task in self:
            children = task.child_task_ids

            if not children:
                if task.state == "cancelled":
                    task.leaf_progress_total = 0.0
                    task.eligible_leaf_count = 0

                else:
                    value = (
                        100.0
                        if task.state == "completed"
                        else task.manual_progress
                    )

                    task.leaf_progress_total = value
                    task.eligible_leaf_count = 1

                task.progress = (
                    100.0
                    if task.state == "completed"
                    else task.manual_progress
                )

                continue

            total = sum(
                children.mapped("leaf_progress_total")
            )

            count = sum(
                children.mapped("eligible_leaf_count")
            )

            task.leaf_progress_total = total
            task.eligible_leaf_count = count

            if count:
                task.progress = total / count

            elif task.state == "completed":
                task.progress = 100.0

            else:
                task.progress = 0.0
