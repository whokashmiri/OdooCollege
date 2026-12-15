from odoo import _, api, fields, models
from odoo.fields import Domain
from odoo.exceptions import AccessError, ValidationError
from .communication_security import (_DISCUSSION_SYNC_TOKEN,)


class ProjectWorkspace(models.Model):
    _name = "project.workspace"
    _description = "Project Workspace"
    _rec_name = "name"
    _order = "id desc"
    _check_company_auto = True

    registration_id = fields.Many2one(
        comodel_name="project.workspace.registration",
        string="Project Registration",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        copy=False,
    )

    name = fields.Char(
        related="registration_id.name",
        string="Project Name",
        store=True,
        readonly=True,
    )

    code = fields.Char(
        related="registration_id.code",
        string="Project Reference",
        store=True,
        readonly=True,
        index=True,
    )

    company_id = fields.Many2one(
        related="registration_id.company_id",
        string="Company",
        store=True,
        readonly=True,
        index=True,
    )

    manager_id = fields.Many2one(
        related="registration_id.manager_id",
        string="Primary Project Manager",
        store=True,
        readonly=True,
        index=True,
    )

    progress = fields.Float(
        string="Project Progress (%)",
        compute="_compute_project_progress",
        store=True,
        readonly=True,
    )

    can_manage_project = fields.Boolean(
    string="Can Manage Project",
    compute="_compute_project_permissions",
    )

    is_my_project = fields.Boolean(
    string="My Project",
    compute="_compute_personal_project_flags",
    search="_search_is_my_project",
    compute_sudo=False,
)

    is_managed_by_me = fields.Boolean(
        string="Managed by Me",
        compute="_compute_personal_project_flags",
        search="_search_is_managed_by_me",
        compute_sudo=False,
    )



    task_count = fields.Integer(
        string="Tasks",
        compute="_compute_navigation_counts",
        compute_sudo=False,
    )

    root_task_count = fields.Integer(
        string="Root Tasks",
        compute="_compute_navigation_counts",
        compute_sudo=False,
    )

    completed_task_count = fields.Integer(
        string="Completed Tasks",
        compute="_compute_navigation_counts",
        compute_sudo=False,
    )

    overdue_task_count = fields.Integer(
        string="Overdue Tasks",
        compute="_compute_navigation_counts",
        compute_sudo=False,
    )

    due_soon_task_count = fields.Integer(
        string="Tasks Due Soon",
        compute="_compute_navigation_counts",
        compute_sudo=False,
    )

    visible_member_count = fields.Integer(
        string="Visible Memberships",
        compute="_compute_visible_member_count",
        compute_sudo=False,
    )

    

    can_edit_project = fields.Boolean(
        string="Can Edit Project",
        compute="_compute_project_permissions",
    )

    state = fields.Selection(
        related="registration_id.state",
        string="Project Status",
        store=True,
        readonly=True,
        index=True,
    )


    discussion_channel_ids = fields.One2many(
        comodel_name="discuss.channel",
        inverse_name="workspace_id",
        string="Project Discussion",
        readonly=True,
        copy=False,
    )

    discussion_channel_id = fields.Many2one(
        comodel_name="discuss.channel",
        string="Discussion",
        compute="_compute_discussion_channel",
        compute_sudo=False,
    )

    can_access_discussion = fields.Boolean(
        compute="_compute_discussion_channel",
        compute_sudo=False,
    )


    active = fields.Boolean(
        related="registration_id.active",
        store=True,
        readonly=True,
    )

    description = fields.Text(
        string="Project Description",
    )

    start_date = fields.Date(
        string="Start Date",
    )

    planned_end_date = fields.Date(
        string="Planned End Date",
    )

    actual_end_date = fields.Date(
        string="Actual End Date",
        readonly=True,
        copy=False,
    )

    priority = fields.Selection(
        selection=[
            ("0", "Low"),
            ("1", "Normal"),
            ("2", "High"),
            ("3", "Urgent"),
        ],
        string="Priority",
        required=True,
        default="1",
    )

    member_ids = fields.One2many(
        comodel_name="project.workspace.member",
        inverse_name="workspace_id",
        string="Project Members",
        readonly=True,
        copy=False,
    )
    manager_recovery_required = fields.Boolean(
        string="Manager Recovery Required",
        compute="_compute_manager_recovery_required",
    )


    active_participant_roster = fields.Text(
        string="Active Project Participants",
        compute="_compute_active_participant_roster",
        compute_sudo=False,
        readonly=True,
    )

    active_participant_count = fields.Integer(
        string="Active Participants",
        compute="_compute_active_participant_roster",
        compute_sudo=False,
    )

    is_task_creation_candidate = fields.Boolean(
        string="Available for Task Creation",
        compute="_compute_task_creation_candidate",
        search="_search_task_creation_candidate",
        compute_sudo=False,
    )


    task_ids = fields.One2many(
    comodel_name="project.task.item",
    inverse_name="workspace_id",
    string="Project Tasks",
    readonly=True,
    copy=False,
)

    _unique_registration = models.Constraint(
        "UNIQUE(registration_id)",
        "A registration can have only one project workspace.",
    )

    _check_planned_project_dates = models.Constraint(
        """
        CHECK(
            start_date IS NULL
            OR planned_end_date IS NULL
            OR planned_end_date >= start_date
        )
        """,
        "The planned end date cannot be before "
        "the project start date.",
    )

    _check_actual_project_dates = models.Constraint(
        """
        CHECK(
            start_date IS NULL
            OR actual_end_date IS NULL
            OR actual_end_date >= start_date
        )
        """,
        "The actual end date cannot be before "
        "the project start date.",
    )

    @api.constrains(
        "start_date",
        "planned_end_date",
        "actual_end_date",
    )
    def _check_project_dates(self):
        for workspace in self:
            if (
                workspace.start_date
                and workspace.planned_end_date
                and workspace.planned_end_date
                < workspace.start_date
            ):
                raise ValidationError(
                    _("The planned end date cannot "
                      "be before the start date.")
                )

            if (
                workspace.start_date
                and workspace.actual_end_date
                and workspace.actual_end_date
                < workspace.start_date
            ):
                raise ValidationError(
                    _("The actual end date cannot "
                      "be before the start date.")
                )

    @api.model_create_multi
    def create(self, vals_list):
       
        if not self.env.su:
            raise AccessError(
                _("Create projects through the "
                  "Project Registration interface.")
            )

        return super().create(vals_list)

    @api.depends(
        "state",
        "active",
        "company_id",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
    )



    @api.depends(
        "manager_id",
        "state",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
    )



    def _compute_manager_recovery_required(self):
        Membership = self.env[
            "project.workspace.member"
        ].sudo()

        for workspace in self:
            workspace.manager_recovery_required = False

            if workspace.state in (
                "completed",
                "cancelled",
            ):
                continue

            membership = Membership.search([
                ("workspace_id", "=", workspace.id),
                ("user_id", "=", workspace.manager_id.id),
                ("role", "=", "manager"),
                ("state", "=", "active"),
            ], limit=1)

            if not membership:
                workspace.manager_recovery_required = True
                continue

            try:
                Membership._check_user_eligibility(
                    workspace,
                    membership.user_id,
                    "manager",
                )

            except ValidationError:
                workspace.manager_recovery_required = True

    @api.depends(
        "state",
        "active",
        "company_id",
        "company_id.collaboration_enabled",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
    )
    @api.depends_context("uid", "company")
    def _compute_project_permissions(self):
        for workspace in self:
            workspace.can_manage_project = False
            workspace.can_edit_project = False

            try:
                workspace._check_project_manager_authority()

            except AccessError:
                continue

            workspace.can_manage_project = True

            try:
                workspace._check_workspace_editable()

            except (AccessError, ValidationError):
                continue

            workspace.can_edit_project = True


    @api.depends_context("uid","company")
    def _compute_project_permissions(self):
        for workspace in self:
            workspace.can_manage_project = False
            workspace.can_edit_project = False

            try:
                workspace._check_project_manager_authority()
            except AccessError:
                continue

            workspace.can_manage_project = True

            try:
                workspace._check_workspace_editable()
            except(AccessError , ValidationError):
                continue

            workspace.can_edit_project = True



    def _check_project_manager_authority(self):
        self.ensure_one()
        self.check_access("write")

        user = self.env.user

        if not user.active:
            raise AccessError(
                _("Your user account is inactive.")
            )

        if user.has_group(
            "project_collaboration."
            "group_collaboration_platform_owner"
        ):
            return True

        if not user.has_group(
            "project_collaboration."
            "group_collaboration_project_manager"
        ):
            raise AccessError(
                _("You do not have the Project "
                  "Manager application role.")
            )

        if self.company_id.id not in user.company_ids.ids:
            raise AccessError(
                _("You do not belong to the project company.")
            )

        if self.company_id.id not in self.env.companies.ids:
            raise AccessError(
                _("Select the project company first.")
            )

        membership = self.env[
            "project.workspace.member"
        ].sudo().search([
            ("workspace_id", "=", self.id),
            ("user_id", "=", user.id),
            ("role", "=", "manager"),
            ("state", "=", "active"),
        ], limit=1)

        if not membership:
            raise AccessError(
                _("An active project manager "
                  "membership is required.")
            )

        return True

    def _check_workspace_editable(self):
        self.ensure_one()
        self._check_project_manager_authority()

        if not self.active:
            raise ValidationError(
                _("Archived projects are read-only.")
            )

        if self.state in ("completed", "cancelled"):
            raise ValidationError(
                _("Completed or cancelled projects "
                  "cannot be edited.")
            )

        if not self.company_id.sudo().collaboration_enabled:
            raise ValidationError(
                _("Project Collaboration is disabled "
                  "for this company.")
            )

    def write(self, vals):
        allowed_fields = {
            "description",
            "start_date",
            "planned_end_date",
            "priority",
        }

        self.check_access("write")
        self.env[
            "project.security.guard"
        ]._acquire()

        if set(vals) - allowed_fields:
            raise AccessError(
                _("Protected project fields cannot "
                  "be modified directly.")
            )

        for workspace in self:
            workspace._check_workspace_editable()

        return super().write(vals)


    
    def action_invite_member(
        self,
        user_id,
        role,
        reason,
    ):
        self.ensure_one()

        authority = (
            self._check_membership_management_authority(
                lock=True,
            )
        )

        reason = self._validate_membership_reason(
            reason
        )

        self._check_manageable_membership_role(
            authority,
            role,
        )

        if type(user_id) is not int or user_id <= 0:
            raise ValidationError(
                _("A valid user is required.")
            )

        if (
            user_id == self.env.uid
            and authority == "manager"
        ):
            raise AccessError(
                _("Project Managers cannot invite themselves.")
            )

        user = self.env[
            "res.users"
        ].sudo().browse(user_id).exists()

        if not user:
            raise ValidationError(
                _("The selected user does not exist.")
            )

        Membership = self.env[
            "project.workspace.member"
        ]

        Membership._check_user_eligibility(
            self,
            user,
            role,
        )

        membership_model = (
            Membership.with_context({}).sudo()
        )

        existing = membership_model.search([
            ("workspace_id", "=", self.id),
            ("user_id", "=", user.id),
        ], limit=1)

        if existing:
            raise ValidationError(
                _("This user already has a project "
                  "membership. Use the appropriate "
                  "membership lifecycle operation.")
            )

        membership = membership_model.create({
            "workspace_id": self.id,
            "user_id": user.id,
            "role": role,
            "state": "invited",
            "invited_by_id": self.env.uid,
            "invited_at": fields.Datetime.now(),
            "change_reason": reason,
        })

        membership._record_audit(
            event="invited",
            reason=reason,
        )

        return True


    def _transition_state(self, target_state):
        self.ensure_one()

        self.env[
            "project.security.guard"
        ]._acquire()
        self._check_workspace_editable()

        if self.manager_recovery_required:
            raise ValidationError(
                _("Restore an eligible primary project manager "
                "before changing the project lifecycle.")
            )

        transitions = {
            "draft": {"planning", "cancelled"},
            "planning": {"active", "cancelled"},
            "active": {
                "on_hold",
                "completed",
                "cancelled",
            },
            "on_hold": {"active", "cancelled"},
            "completed": set(),
            "cancelled": set(),
        }

        if target_state not in transitions[self.state]:
            raise ValidationError(
                _("The requested project lifecycle "
                  "transition is not permitted.")
            )

        if target_state == "active":
            self.env[
                "project.workspace.registration"
            ]._check_manager_eligibility(
                self.company_id,
                self.manager_id,
            )

            primary_membership = self.env[
                "project.workspace.member"
            ].sudo().search([
                ("workspace_id", "=", self.id),
                ("user_id", "=", self.manager_id.id),
                ("role", "=", "manager"),
                ("state", "=", "active"),
            ], limit=1)

            if not primary_membership:
                raise ValidationError(
                    _("The primary project manager "
                      "must have active membership.")
                )

        

        if target_state == "completed":

            unfinished_tasks = self.env[
                "project.task.item"
            ].sudo().search_count([
                ("workspace_id", "=", self.id),
                (
                    "state",
                    "not in",
                    ["completed", "cancelled"],
                ),
            ])

            if unfinished_tasks:
                raise ValidationError(
                    _("Complete or cancel all unfinished tasks "
                    "before completing the project.")
                )
            completion_date = fields.Date.context_today(self)

            if (
                self.start_date
                and completion_date < self.start_date
            ):
                raise ValidationError(
                    _("The project cannot be completed "
                      "before its start date.")
                )

            super(ProjectWorkspace, self).write({
                "actual_end_date": completion_date,
            })

        self.sudo().registration_id._set_lifecycle_values({
            "state": target_state,
        })

        return True



    def _check_task_project_open(self):
        self.ensure_one()

        self.check_access("read")

        if not self.env.user.active:
            raise AccessError(
                _("Your user account is inactive.")
            )

        workspace = self.sudo()

        if not workspace.active:
            raise ValidationError(
                _("Tasks in archived projects "
                  "cannot be modified.")
            )

        if workspace.state in (
            "completed",
            "cancelled",
        ):
            raise ValidationError(
                _("Tasks in completed or cancelled "
                  "projects cannot be modified.")
            )

        if (
            not workspace.company_id.active
            or not workspace.company_id.collaboration_enabled
        ):
            raise ValidationError(
                _("Task management is unavailable "
                  "for this company.")
            )

        return True



    def _task_navigation_action(
        self,
        name,
        additional_domain=None,
        default_view="list",
    ):
        self.ensure_one()
        self.check_access("read")

        self.env[
            "project.task.item"
        ].check_access("read")

        view_modes = [
            default_view,
        ] + [
            mode
            for mode in (
                "list",
                "kanban",
                "calendar",
                "form",
            )
            if mode != default_view
        ]

        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "project.task.item",
            "view_mode": ",".join(view_modes),
            "views": [
                (False, mode)
                for mode in view_modes
            ],
            "domain": [
                ("workspace_id", "=", self.id),
            ] + (additional_domain or []),
            "context": {
                "default_workspace_id": self.id,
            },
            "target": "current",
        }

    def action_open_tasks(self):
        return self._task_navigation_action(
            _("Project Tasks"),
        )

    def action_open_root_tasks(self):
        return self._task_navigation_action(
            _("Root Tasks"),
            [
                ("parent_task_id", "=", False),
            ],
        )

    def action_open_completed_tasks(self):
        return self._task_navigation_action(
            _("Completed Tasks"),
            [
                ("state", "=", "completed"),
            ],
        )

    def action_open_overdue_tasks(self):
        return self._task_navigation_action(
            _("Overdue Tasks"),
            [
                ("is_overdue", "=", True),
            ],
        )

    def action_open_due_soon_tasks(self):
        return self._task_navigation_action(
            _("Tasks Due Soon"),
            [
                ("is_due_soon", "=", True),
            ],
        )

    def action_open_task_calendar(self):
        return self._task_navigation_action(
            _("Project Calendar"),
            default_view="calendar",
        )

    def action_open_visible_memberships(self):
        self.ensure_one()
        self.check_access("read")

        self.env[
            "project.workspace.member"
        ].check_access("read")

        return {
            "type": "ir.actions.act_window",
            "name": _("Visible Memberships"),
            "res_model": "project.workspace.member",
            "view_mode": "list,form",
            "views": [
                (False, "list"),
                (False, "form"),
            ],
            "domain": [
                ("workspace_id", "=", self.id),
            ],
            "target": "current",
        }

    

    def _transition_membership(
        self,
        user_id,
        target_state,
        reason,
    ):
        self.ensure_one()

        authority = (
            self._check_membership_management_authority(
                revocation=target_state in (
                    "suspended",
                    "removed",
                ),
                lock=True,
            )
        )

        reason = self._validate_membership_reason(
            reason
        )

        membership = self._get_membership_for_operation(
            user_id
        )

        self._check_manageable_membership_role(
            authority,
            membership.role,
        )

        transitions = {
            "invited": {"active", "removed"},
            "active": {"suspended", "removed"},
            "suspended": {"active", "removed"},
            "removed": {"invited"},
        }

        if target_state not in transitions[
            membership.state
        ]:
            raise ValidationError(
                _("The requested membership transition "
                  "is not permitted.")
            )

        if target_state in (
            "suspended",
            "removed",
        ):
            self._check_primary_manager_protection(
                membership
            )

        if target_state in (
            "active",
            "invited",
        ):
            membership._check_user_eligibility(
                self,
                membership.user_id,
                membership.role,
            )

        now = fields.Datetime.now()

        values = {
            "state": target_state,
        }

        if target_state == "active":
            if membership.state == "invited":
                values["joined_at"] = now

            elif not membership.joined_at:
                values["joined_at"] = now

            event = "activated"

        elif target_state == "suspended":
            values["suspended_at"] = now
            event = "suspended"

        elif target_state == "removed":
            values["removed_at"] = now
            event = "removed"

        else:
            values.update({
                "invited_by_id": self.env.uid,
                "invited_at": now,
                "joined_at": False,
                "suspended_at": False,
                "removed_at": False,
            })

            event = "reinvited"

        return membership._apply_membership_change(
            values=values,
            event=event,
            reason=reason,
        )

    def action_activate_member(
        self,
        user_id,
        reason,
    ):
        return self._transition_membership(
            user_id,
            "active",
            reason,
        )

    def action_suspend_member(
        self,
        user_id,
        reason,
    ):
        return self._transition_membership(
            user_id,
            "suspended",
            reason,
        )

    def action_remove_member(
        self,
        user_id,
        reason,
    ):
        return self._transition_membership(
            user_id,
            "removed",
            reason,
        )

    def action_reinvite_member(
        self,
        user_id,
        reason,
    ):
        return self._transition_membership(
            user_id,
            "invited",
            reason,
        )



    def action_plan(self):
        
        return self._transition_state("planning")




    def action_change_member_role(
        self,
        user_id,
        new_role,
        reason,
    ):
        self.ensure_one()

        authority = (
            self._check_membership_management_authority(
                lock=True,
            )
        )

        if authority not in (
            "owner",
            "company_admin",
        ):
            raise AccessError(
                _("Only the Platform Owner or an "
                  "authorized Company Administrator "
                  "can change project membership roles.")
            )

        reason = self._validate_membership_reason(
            reason
        )

        membership = self._get_membership_for_operation(
            user_id
        )

        self._check_manageable_membership_role(
            authority,
            new_role,
        )

        if membership.state not in (
            "invited",
            "active",
        ):
            raise ValidationError(
                _("Only invited or active memberships "
                  "can have their roles changed.")
            )

        if membership.role == new_role:
            raise ValidationError(
                _("The membership already has "
                  "the requested role.")
            )

        if new_role != "manager":
            self._check_primary_manager_protection(
                membership
            )

        membership._check_user_eligibility(
            self,
            membership.user_id,
            new_role,
        )

        return membership._apply_membership_change(
            values={
                "role": new_role,
            },
            event="role_changed",
            reason=reason,
        )






    def action_replace_primary_manager(
        self,
        user_id,
        reason,
    ):
        self.ensure_one()

        authority = (
            self._check_membership_management_authority(
                lock=True,
            )
        )

        if authority not in (
            "owner",
            "company_admin",
        ):
            raise AccessError(
                _("Only the Platform Owner or an "
                  "authorized Company Administrator "
                  "can replace the primary manager.")
            )

        reason = self._validate_membership_reason(
            reason
        )

        workspace = self.sudo()

        membership = self._get_membership_for_operation(
            user_id
        )

        if membership.user_id == workspace.manager_id:
            raise ValidationError(
                _("This user is already "
                  "the primary project manager.")
            )

        if (
            membership.role != "manager"
            or membership.state != "active"
        ):
            raise ValidationError(
                _("The replacement user must have "
                  "an active manager membership.")
            )

        membership._check_user_eligibility(
            workspace,
            membership.user_id,
            "manager",
        )

        previous_manager = workspace.manager_id

        workspace.registration_id._set_primary_manager(
            membership.user_id
        )

        membership._record_audit(
            event="manager_replaced",
            reason=(
                f"{reason}\n"
                f"Previous primary manager ID: "
                f"{previous_manager.id}"
            ),
            old_state=membership.state,
            old_role=membership.role,
        )

        return True


    def action_start(self):
        self.ensure_one()
        self._check_workspace_editable()

        if self.state != "planning":
            raise ValidationError(
                _("Only projects in Planning can be started")
            )
        return self._transition_state("active")

    def action_hold(self):
        return self._transition_state("on_hold")

    def action_resume(self):
        self.ensure_one()
        self._check_workspace_editable()

        if self.state != "on_hold":
            raise ValidationError(
                _("Only project on Hold can be resumed")
            )
        return self._transition_state("active")

    def action_complete(self):
        return self._transition_state("completed")

    def action_cancel(self):
        return self._transition_state("cancelled")

    def _check_archive_authority(self):
        self.ensure_one()
        self.check_access("write")

        if (
            not self.env.user.active
            or not self.env.user.has_group(
                "project_collaboration."
                "group_collaboration_platform_owner"
            )
        ):
            raise AccessError(
                _("Only the Platform Owner can "
                  "archive or restore projects.")
            )

    def action_archive(self):
        for workspace in self:
            workspace._check_archive_authority()

            self.env[
                "project.security.guard"
            ]._acquire()

            if workspace.state not in (
                "completed",
                "cancelled",
            ):
                raise ValidationError(
                    _("Only completed or cancelled "
                      "projects can be archived.")
                )

        for workspace in self:
            workspace.sudo().registration_id \
                ._set_lifecycle_values({
                    "active": False,
                })

        return True

    def action_unarchive(self):
        for workspace in self:
            workspace._check_archive_authority()

        for workspace in self:
            self.env[
                "project.security.guard"
            ]._acquire()
            workspace.sudo().registration_id \
                ._set_lifecycle_values({
                    "active": True,
                })

        return True




    def _check_membership_management_authority(
        self,
        revocation=False,
        lock=False,
    ):
        self.ensure_one()

        user = self.env.user

        if not user.active:
            raise AccessError(
                _("Your user account is inactive.")
            )

        if lock:
            self.env[
                "project.security.guard"
            ]._acquire()

        is_owner = user.has_group(
            "project_collaboration."
            "group_collaboration_platform_owner"
        )

        is_company_admin = user.has_group(
            "project_collaboration."
            "group_collaboration_company_admin"
        )

        workspace = self.sudo().exists()

        if not workspace:
            raise AccessError(
                _("The requested project is unavailable.")
            )

        if is_owner or is_company_admin:
            try:
                workspace.company_id.with_env(
                    self.env
                )._check_collaboration_admin()

                authority = (
                    "owner" if is_owner else "company_admin"
                )

            except AccessError:
                # A company administrator may independently
                # hold an active project manager membership.
                self._check_project_manager_authority()
                authority = "manager"

        else:
            self._check_project_manager_authority()
            authority = "manager"

        if not revocation:
            if not workspace.active:
                raise ValidationError(
                    _("Archived projects cannot have "
                    "new membership grants.")
                )

            if workspace.state in (
                "completed",
                "cancelled",
            ):
                raise ValidationError(
                    _("Terminal projects cannot have "
                    "new membership grants.")
                )

            if not workspace.company_id.collaboration_enabled:
                raise ValidationError(
                    _("Project Collaboration is disabled "
                    "for this company.")
                )

        return authority

    def _validate_membership_reason(self, reason):
        if not isinstance(reason, str):
            raise ValidationError(
                _("A membership change reason is required.")
            )

        reason = reason.strip()

        if not reason:
            raise ValidationError(
                _("A membership change reason is required.")
            )

        return reason

    def _get_membership_for_operation(self, user_id):
        self.ensure_one()

        if type(user_id) is not int or user_id <= 0:
            raise ValidationError(
                _("A valid member user is required.")
            )

        membership = self.env[
            "project.workspace.member"
        ].sudo().search([
            ("workspace_id", "=", self.id),
            ("user_id", "=", user_id),
        ], limit=1)

        if not membership:
            raise ValidationError(
                _("The requested project membership "
                  "does not exist.")
            )

        return membership

    def _check_manageable_membership_role(
        self,
        authority,
        role,
    ):
        if role not in (
            "manager",
            "member",
            "client",
        ):
            raise ValidationError(
                _("Unsupported project membership role.")
            )

        if authority == "manager" and role == "manager":
            raise AccessError(
                _("Project Managers cannot grant or "
                  "modify manager-level memberships.")
            )

    def _check_primary_manager_protection(
        self,
        membership,
    ):
        self.ensure_one()

        workspace = self.sudo()

        if membership.user_id.id != workspace.manager_id.id:
            return

        if workspace.state in (
            "completed",
            "cancelled",
        ):
            return

        raise ValidationError(
            _("The primary project manager cannot "
            "be suspended, removed or demoted. "
            "Replace the primary manager first.")
        )



    def action_manage_memberships(self):
        self.ensure_one()

        self._check_membership_management_authority(
            revocation=True,
        )

        workspace = self.sudo()

        wizard = self.env[
            "project.membership.management.wizard"
        ].with_context({}).create({
            "workspace_ref": workspace.id,
            "project_label": (
                f"{workspace.code} — {workspace.name}"
            ),
            "company_id": workspace.company_id.id,
            "operation": "suspend"
            if (
                not workspace.active
                or workspace.state in (
                    "completed",
                    "cancelled",
                )
                or not workspace.company_id.collaboration_enabled
            )
            else "invite",
        })

        return {
            "type": "ir.actions.act_window",
            "name": _("Manage Project Membership"),
            "res_model": (
                "project.membership.management.wizard"
            ),
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }



    @api.depends(
        "task_ids",
        "task_ids.parent_task_id",
        "task_ids.leaf_progress_total",
        "task_ids.eligible_leaf_count",
    )
    def _compute_project_progress(self):
        for workspace in self:
            roots = workspace.task_ids.filtered(
                lambda task: not task.parent_task_id
            )

            total = sum(
                roots.mapped("leaf_progress_total")
            )

            count = sum(
                roots.mapped("eligible_leaf_count")
            )

            workspace.progress = (
                total / count
                if count
                else 0.0
            )




    @api.depends(
        "member_ids.user_id",
        "member_ids.state",
        "member_ids.role",
        "company_id",
    )
    @api.depends_context("uid", "company")
    def _compute_personal_project_flags(self):
        Membership = self.env[
            "project.workspace.member"
        ]

        for workspace in self:
            workspace.is_my_project = False
            workspace.is_managed_by_me = False

            if not workspace.id:
                continue

            workspace.check_access("read")

            membership = Membership.search([
                ("workspace_id", "=", workspace.id),
                ("user_id", "=", self.env.uid),
                ("state", "=", "active"),
                ("role", "in", ["manager", "member"]),
            ], limit=1)

            if not membership:
                continue

            workspace.is_my_project = True

            workspace.is_managed_by_me = (
                membership.role == "manager"
                and self.env.user.has_group(
                    "project_collaboration."
                    "group_collaboration_project_manager"
                )
            )


    
    @api.model
    def _personal_membership_domain(self, manager_only=False):
        user = self.env.user

        if not user.active:
            return Domain.FALSE

        is_manager = user.has_group(
            "project_collaboration."
            "group_collaboration_project_manager"
        )

        if manager_only and not is_manager:
            return Domain.FALSE

        roles = (
            ["manager"]
            if manager_only
            else ["manager", "member"]
        )

        return Domain(
            "member_ids",
            "any",
            [
                ("user_id", "=", user.id),
                ("state", "=", "active"),
                ("role", "in", roles),
            ],
        )

    @api.model
    def _search_personal_project_boolean(
        self,
        operator,
        value,
        domain,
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

        if any(type(item) is not bool for item in value):
            return NotImplemented

        requested = set(value)

        if operator == "not in":
            requested = {True, False} - requested

        if requested == {True, False}:
            return Domain.TRUE

        if not requested:
            return Domain.FALSE

        if requested == {True}:
            return domain

        return ~domain

    @api.model
    def _search_is_my_project(self, operator, value):
        return self._search_personal_project_boolean(
            operator,
            value,
            self._personal_membership_domain(),
        )

    @api.model
    def _search_is_managed_by_me(self, operator, value):
        return self._search_personal_project_boolean(
            operator,
            value,
            self._personal_membership_domain(
                manager_only=True,
            ),
        )



    @api.depends(
        "task_ids",
        "task_ids.state",
        "task_ids.deadline",
        "task_ids.parent_task_id",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
    )
    @api.depends_context("uid", "company")
    def _compute_navigation_counts(self):
        Task = self.env["project.task.item"]

        for workspace in self:
            workspace.task_count = 0
            workspace.root_task_count = 0
            workspace.completed_task_count = 0
            workspace.overdue_task_count = 0
            workspace.due_soon_task_count = 0

            if not workspace.id:
                continue

            workspace.check_access("read")

            base_domain = [
                ("workspace_id", "=", workspace.id),
            ]

            workspace.task_count = Task.search_count(
                base_domain
            )

            workspace.root_task_count = Task.search_count(
                base_domain + [
                    ("parent_task_id", "=", False),
                ]
            )

            workspace.completed_task_count = (
                Task.search_count(
                    base_domain + [
                        ("state", "=", "completed"),
                    ]
                )
            )

            workspace.overdue_task_count = (
                Task.search_count(
                    base_domain + [
                        ("is_overdue", "=", True),
                    ]
                )
            )

            workspace.due_soon_task_count = (
                Task.search_count(
                    base_domain + [
                        ("is_due_soon", "=", True),
                    ]
                )
            )

    @api.depends(
        "member_ids",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
    )
    @api.depends_context("uid", "company")
    def _compute_visible_member_count(self):
        Membership = self.env[
            "project.workspace.member"
        ]

        for workspace in self:
            workspace.visible_member_count = 0

            if not workspace.id:
                continue

            workspace.check_access("read")

            workspace.visible_member_count = (
                Membership.search_count([
                    ("workspace_id", "=", workspace.id),
                ])
            )




    @api.depends(
        "manager_id",
        "member_ids",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
        "member_ids.user_id.name",
        "member_ids.user_id.active",
    )
    @api.depends_context("uid", "company")
    def _compute_active_participant_roster(self):
        Membership = self.env[
            "project.workspace.member"
        ]

        role_labels = {
            "manager": _("Project Manager"),
            "member": _("Project Member"),
        }

        for workspace in self:
            workspace.active_participant_roster = False
            workspace.active_participant_count = 0

            if not workspace.id:
                continue

            if not self.env.user.active:
                continue

            # Authorize using the original caller.
            workspace.check_access("read")

            # Elevate only the explicitly scoped
            # membership query.
            memberships = Membership.sudo().search([
                ("workspace_id", "=", workspace.id),
                ("state", "=", "active"),
                ("role", "in", ["manager", "member"]),
            ])

            participants = []

            for membership in memberships:
                try:
                    Membership._check_user_eligibility(
                        workspace,
                        membership.user_id,
                        membership.role,
                    )

                except ValidationError:
                    continue

                participant_name = (
                    membership.user_id.name or ""
                )

                participant_name = " ".join(
                    participant_name.split()
                )

                role_label = role_labels[
                    membership.role
                ]

                is_primary = (
                    membership.user_id.id
                    == workspace.manager_id.id
                )

                if is_primary:
                    role_label = _(
                        "Primary Project Manager"
                    )

                participants.append((
                    0 if is_primary else (
                        1 if membership.role == "manager"
                        else 2
                    ),
                    participant_name,
                    role_label,
                ))

            participants.sort(
                key=lambda item: (
                    item[0],
                    item[1].casefold(),
                )
            )

            workspace.active_participant_count = len(
                participants
            )

            workspace.active_participant_roster = (
                "\n".join(
                    f"{name} | {role}"
                    for _, name, role in participants
                )
                if participants
                else _("No eligible active participants.")
            )




    @api.model
    def _task_creation_candidate_domain(self):
        user = self.env.user

        if not user.active:
            return Domain.FALSE

        is_owner = user.has_group(
            "project_collaboration."
            "group_collaboration_platform_owner"
        )

        if not is_owner:
            if not user.has_group(
                "project_collaboration."
                "group_collaboration_project_manager"
            ):
                return Domain.FALSE

        # Only retrieve company IDs required for
        # the collaboration configuration condition.
        companies = self.env["res.company"].sudo().search([
            ("active", "=", True),
            ("collaboration_enabled", "=", True),
        ])

        domain = Domain.AND([
            Domain("active", "=", True),
            Domain(
                "state",
                "not in",
                ["completed", "cancelled"],
            ),
            Domain(
                "company_id",
                "in",
                companies.ids,
            ),
        ])

        if not is_owner:
            domain = Domain.AND([
                domain,
                self._personal_membership_domain(
                    manager_only=True,
                ),
            ])

        return domain

    @api.depends(
        "state",
        "active",
        "company_id",
        "company_id.collaboration_enabled",
        "company_id.active",
        "member_ids.state",
        "member_ids.role",
        "member_ids.user_id",
    )
    @api.depends_context("uid", "company")
    def _compute_task_creation_candidate(self):
        for workspace in self:
            workspace.is_task_creation_candidate = False

            if not workspace.id:
                continue

            try:
                workspace._check_project_manager_authority()
                workspace._check_task_project_open()

            except (AccessError, ValidationError):
                continue

            workspace.is_task_creation_candidate = True

    @api.model
    def _search_task_creation_candidate(
        self,
        operator,
        value,
    ):
        return self._search_personal_project_boolean(
            operator,
            value,
            self._task_creation_candidate_domain(),
        )


    @api.depends(
    "discussion_channel_ids",
    "member_ids.state",
    "member_ids.role",
    "member_ids.user_id",
    "company_id.active",
)
    @api.depends_context("uid", "company")
    def _compute_discussion_channel(self):
        Security = self.env[
            "project.communication.security"
        ]

        Channel = self.env["discuss.channel"]

        for workspace in self:
            workspace.discussion_channel_id = False
            workspace.can_access_discussion = False

            if not workspace.id:
                continue

            workspace.check_access("read")

            if not Security._has_access(workspace):
                continue

            channel = Channel.search([
                ("workspace_id", "=", workspace.id),
            ], limit=1)

            if channel:
                workspace.discussion_channel_id = channel
                workspace.can_access_discussion = True



    
    def _ensure_project_discussion(self):
        if not self.env.su:
            raise AccessError(
                _("Discussion provisioning requires "
                  "the internal project service.")
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        Channel = self.env[
            "discuss.channel"
        ].sudo().with_context(
            {},
            _pc_discussion_sync=_DISCUSSION_SYNC_TOKEN,
            install_mode=True,
        )

        result = Channel.browse()

        for workspace in self:
            existing = Channel.search([
                ("workspace_id", "=", workspace.id),
            ], limit=1)

            if existing:
                result |= existing
                continue

            channel = Channel.create({
                "name": (
                    f"{workspace.code} — {workspace.name}"
                ),
                "channel_type": "group",
                "workspace_id": workspace.id,
            })

            result |= channel

        return result



    @api.depends(
    "discussion_channel_ids",
    "member_ids.state",
    "member_ids.role",
    "member_ids.user_id",
    "company_id.active",
)
    @api.depends_context("uid", "company")
    def _compute_discussion_channel(self):
        Security = self.env[
            "project.communication.security"
        ]

        Channel = self.env["discuss.channel"]

        for workspace in self:
            workspace.discussion_channel_id = False
            workspace.can_access_discussion = False

            if not workspace.id:
                continue

            workspace.check_access("read")

            if not Security._has_access(workspace):
                continue

            channel = Channel.search([
                ("workspace_id", "=", workspace.id),
            ], limit=1)

            if channel:
                workspace.discussion_channel_id = channel
                workspace.can_access_discussion = True



    def _ensure_project_discussion(self):
        if not self.env.su:
            raise AccessError(
                _("Discussion provisioning requires "
                  "the internal project service.")
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        Channel = self.env[
            "discuss.channel"
        ].sudo().with_context(
            {},
            _pc_discussion_sync=_DISCUSSION_SYNC_TOKEN,
            install_mode=True,
        )

        result = Channel.browse()

        for workspace in self:
            existing = Channel.search([
                ("workspace_id", "=", workspace.id),
            ], limit=1)

            if existing:
                result |= existing
                continue

            channel = Channel.create({
                "name": (
                    f"{workspace.code} — {workspace.name}"
                ),
                "channel_type": "group",
                "workspace_id": workspace.id,
            })

            result |= channel

        return result



    def _sync_project_discussion_members(self):
        if not self.env.su:
            raise AccessError(
                _("Discussion synchronization requires "
                  "the internal project service.")
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        Security = self.env[
            "project.communication.security"
        ]

        ChannelMember = self.env[
            "discuss.channel.member"
        ].sudo().with_context(
            {},
            _pc_discussion_sync=_DISCUSSION_SYNC_TOKEN,
        )

        for workspace in self:
            channel = (
                workspace._ensure_project_discussion()
            )

            eligible_partners = (
                Security._eligible_partners(workspace)
            )

            current_members = ChannelMember.search([
                ("channel_id", "=", channel.id),
            ])

            invalid_members = current_members.filtered(
                lambda member: (
                    member.guest_id
                    or member.partner_id.id
                    not in eligible_partners.ids
                )
            )

            if invalid_members:
                invalid_members.unlink()

            remaining_members = (
                current_members - invalid_members
            )

            missing_partners = (
                eligible_partners
                - remaining_members.partner_id
            )

            if missing_partners:
                ChannelMember.create([
                    {
                        "channel_id": channel.id,
                        "partner_id": partner.id,
                    }
                    for partner in missing_partners
                ])

        return True



    def _sync_project_discussion_members(self):
        if not self.env.su:
            raise AccessError(
                _("Discussion synchronization requires "
                  "the internal project service.")
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        Security = self.env[
            "project.communication.security"
        ]

        ChannelMember = self.env[
            "discuss.channel.member"
        ].sudo().with_context(
            {},
            _pc_discussion_sync=_DISCUSSION_SYNC_TOKEN,
        )

        for workspace in self:
            channel = (
                workspace._ensure_project_discussion()
            )

            eligible_partners = (
                Security._eligible_partners(workspace)
            )

            current_members = ChannelMember.search([
                ("channel_id", "=", channel.id),
            ])

            invalid_members = current_members.filtered(
                lambda member: (
                    member.guest_id
                    or member.partner_id.id
                    not in eligible_partners.ids
                )
            )

            if invalid_members:
                invalid_members.unlink()

            remaining_members = (
                current_members - invalid_members
            )

            missing_partners = (
                eligible_partners
                - remaining_members.partner_id
            )

            if missing_partners:
                ChannelMember.create([
                    {
                        "channel_id": channel.id,
                        "partner_id": partner.id,
                    }
                    for partner in missing_partners
                ])

        return True




    def action_open_discussion(self):
        self.ensure_one()
        self.check_access("read")

        self.env[
            "project.communication.security"
        ]._require_access(self)

        channel = self.env[
            "discuss.channel"
        ].search([
            ("workspace_id", "=", self.id),
        ], limit=1)

        if not channel:
            raise AccessError(
                _("The project discussion "
                "is not available.")
            )

        channel.check_access("read")

        action = self.env[
            "ir.actions.actions"
        ]._for_xml_id(
            "mail.action_discuss"
        )

        action["context"] = {
            "active_id": channel.id,
        }

        return action



    def unlink(self):
        raise AccessError(
            _("Project workspaces cannot be deleted.")
        )
