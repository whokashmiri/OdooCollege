
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


MEMBER_ROLES = [
    ("manager", "Project Manager"),
    ("member", "Project Member"),
    ("client", "Read-only Client"),
]

MEMBER_STATES = [
    ("invited", "Invited"),
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("removed", "Removed"),
]

ROLE_GROUPS = {
    "manager": (
        "project_collaboration."
        "group_collaboration_project_manager"
    ),
    "member": (
        "project_collaboration."
        "group_collaboration_project_member"
    ),
    "client": (
        "project_collaboration."
        "group_collaboration_client"
    ),
}


class ProjectWorkspaceMember(models.Model):
    _name = "project.workspace.member"
    _description = "Project Workspace Membership"
    _rec_name = "user_id"
    _order = "workspace_id, user_id"
    _check_company_auto = True
    _allow_sudo_commands = False

    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Project",
        required=True,
        index=True,
        ondelete="restrict",
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        related="workspace_id.company_id",
        string="Company",
        store=True,
        readonly=True,
        index=True,
    )

    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Member",
        required=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )

    role = fields.Selection(
        selection=MEMBER_ROLES,
        string="Project Role",
        required=True,
        default="member",
        index=True,
    )

    state = fields.Selection(
        selection=MEMBER_STATES,
        string="Membership Status",
        required=True,
        default="invited",
        index=True,
    )

    invited_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Invited By",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    invited_at = fields.Datetime(
        string="Invited At",
        readonly=True,
        copy=False,
    )

    joined_at = fields.Datetime(
        string="Joined At",
        readonly=True,
        copy=False,
    )

    suspended_at = fields.Datetime(
        string="Suspended At",
        readonly=True,
        copy=False,
    )

    removed_at = fields.Datetime(
        string="Removed At",
        readonly=True,
        copy=False,
    )

    change_reason = fields.Text(
        string="Last Change Reason",
        readonly=True,
        copy=False,
    )

    _unique_workspace_user = models.Constraint(
        "UNIQUE(workspace_id, user_id)",
        "This user already has a membership "
        "for the selected project.",
    )

    @api.model
    def _check_user_eligibility(self, workspace, user, role):
        workspace.ensure_one()
        user.ensure_one()

        if role not in ROLE_GROUPS:
            raise ValidationError(
                _("Unsupported project membership role.")
            )

        user = user.sudo()
        workspace = workspace.sudo()

        if not user.exists() or not user.active:
            raise ValidationError(
                _("The selected user must have "
                  "an active account.")
            )

        if workspace.company_id not in user.company_ids:
            raise ValidationError(
                _("The selected user must belong "
                  "to the project's company.")
            )

        if not user.has_group("base.group_user"):
            raise ValidationError(
                _("Only internal users are supported "
                  "by this membership workflow.")
            )

        if not user.has_group(ROLE_GROUPS[role]):
            raise ValidationError(
                _("The selected user does not hold "
                  "the required application role.")
            )

        return True


    
    @api.model
    def _revoke_invalid_memberships(self, user_ids=None):
        if not self.env.su:
            raise AccessError(
                _("Internal eligibility review required.")
            )

        domain = [
            (
                "state",
                "in",
                ["invited", "active"],
            ),
        ]

        if user_ids is not None:
            domain.append(
                ("user_id", "in", list(user_ids))
            )

        memberships = self.with_context(
            active_test=False,
        ).search(domain)

        revoked_count = 0

        for membership in memberships:
            try:
                membership._check_user_eligibility(
                    membership.workspace_id,
                    membership.user_id,
                    membership.role,
                )

            except ValidationError:
                membership._apply_membership_change(
                    values={
                        "state": "suspended",
                        "suspended_at": (
                            fields.Datetime.now()
                        ),
                    },
                    event="eligibility_revoked",
                    reason=(
                        "Membership eligibility was lost "
                        "after an account, company or "
                        "application role change."
                    ),
                )

                revoked_count += 1

        return revoked_count

    @api.constrains(
        "workspace_id",
        "user_id",
        "role",
        "state",
    )
    def _check_membership_eligibility(self):
        for membership in self:
            if membership.state not in (
                "invited",
                "active",
            ):
                continue

            self._check_user_eligibility(
                membership.workspace_id,
                membership.user_id,
                membership.role,
            )


    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(
                _("Use the controlled project "
                  "membership invitation operation.")
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        now = fields.Datetime.now()
        prepared = []

        for vals in vals_list:
            values = dict(vals)

            values.setdefault(
                "invited_by_id",
                self.env.uid,
            )

            values.setdefault(
                "invited_at",
                now,
            )

            if values.get("state") == "active":
                values.setdefault(
                    "joined_at",
                    now,
                )

            prepared.append(values)

        memberships = super().create(prepared)

        memberships.workspace_id.sudo() \
            ._sync_project_discussion_members()

        return memberships


    

    def write(self, vals):
        if not self.env.su:
            raise AccessError(
                _("Use controlled membership "
                  "management operations.")
            )

        protected_fields = {
            "workspace_id",
            "company_id",
            "user_id",
        }

        if protected_fields.intersection(vals):
            raise ValidationError(
                _("Membership identity and company "
                  "ownership cannot be changed.")
            )

        assignment_review_required = bool(
            {"state", "role"}.intersection(vals)
        )

        if assignment_review_required:
            self.env[
                "project.security.guard"
            ]._acquire()

        result = super().write(vals)

        if assignment_review_required:
            Task = self.env[
                "project.task.item"
            ].sudo()

            for membership in self:
                if (
                    membership.state != "active"
                    or membership.role not in (
                        "manager",
                        "member",
                    )
                ):
                    Task._revoke_assignment(
                        workspace_id=membership.workspace_id.id,
                        user_id=membership.user_id.id,
                    )

            self.workspace_id.sudo() \
                ._sync_project_discussion_members()

        return result



    def unlink(self):
        raise AccessError(
            _("Membership history cannot be deleted. "
              "Remove the membership instead.")
        )

    def _record_audit(
        self,
        event,
        reason,
        old_state=False,
        old_role=False,
    ):
        self.ensure_one()

        if not self.env.su:
            raise AccessError(
                _("Internal audit operation required.")
            )

        return self.env[
            "project.workspace.audit"
        ].with_context({}).sudo().create({
            "workspace_id": self.workspace_id.id,
            "membership_id": self.id,
            "actor_id": self.env.uid,
            "target_user_id": self.user_id.id,
            "event": event,
            "old_state": old_state,
            "new_state": self.state,
            "old_role": old_role,
            "new_role": self.role,
            "reason": reason,
            "event_at": fields.Datetime.now(),
        })

    def _apply_membership_change(
        self,
        values,
        event,
        reason,
    ):
        self.ensure_one()

        if not self.env.su:
            raise AccessError(
                _("Internal membership operation required.")
            )

        allowed_fields = {
            "role",
            "state",
            "invited_by_id",
            "invited_at",
            "joined_at",
            "suspended_at",
            "removed_at",
        }

        if set(values) - allowed_fields:
            raise AccessError(
                _("Unsupported membership change.")
            )

        old_state = self.state
        old_role = self.role

        prepared = dict(values)
        prepared["change_reason"] = reason

        self.write(prepared)

        self._record_audit(
            event=event,
            reason=reason,
            old_state=old_state,
            old_role=old_role,
        )

        return True
