
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class ProjectMembershipManagementWizard(models.TransientModel):
    _name = "project.membership.management.wizard"
    _description = "Project Membership Management"

    workspace_ref = fields.Integer(
        string="Workspace Reference",
        required=True,
        readonly=True,
    )

    project_label = fields.Char(
        string="Project",
        readonly=True,
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        readonly=True,
    )

    roster = fields.Text(
        string="Current Membership Roster",
        compute="_compute_roster",
        readonly=True,
    )

    operation = fields.Selection(
        selection=[
            ("invite", "Invite Member"),
            ("activate", "Activate / Reactivate"),
            ("suspend", "Suspend Membership"),
            ("remove", "Remove Membership"),
            ("reinvite", "Reinvite Member"),
            ("change_role", "Change Project Role"),
            ("replace_manager", "Replace Primary Manager"),
        ],
        string="Operation",
        default="invite",
        required=True,
    )

    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Target User",
    )

    role = fields.Selection(
        selection=[
            ("manager", "Project Manager"),
            ("member", "Project Member"),
            ("client", "Read-only Client"),
        ],
        string="Project Role",
        default="member",
    )

    reason = fields.Text(
        string="Reason",
    )

    def action_apply(self):
        self.ensure_one()
        self.check_access("write")

        if (
            not self.workspace_ref
            or self.workspace_ref <= 0
        ):
            raise ValidationError(
                _("A valid project is required.")
            )

        if not self.user_id:
            raise ValidationError(
                _("A target user is required.")
            )

        # Do not elevate the original application caller.
        workspace = self.env[
            "project.workspace"
        ].browse(self.workspace_ref)

        user_id = self.user_id.id

        operations = {
            "activate": workspace.action_activate_member,
            "suspend": workspace.action_suspend_member,
            "remove": workspace.action_remove_member,
            "reinvite": workspace.action_reinvite_member,
            "replace_manager": (
                workspace.action_replace_primary_manager
            ),
        }

        if self.operation == "invite":
            workspace.action_invite_member(
                user_id,
                self.role,
                self.reason,
            )

        elif self.operation == "change_role":
            workspace.action_change_member_role(
                user_id,
                self.role,
                self.reason,
            )

        elif self.operation in operations:
            operations[self.operation](
                user_id,
                self.reason,
            )

        else:
            raise ValidationError(
                _("Unsupported membership operation.")
            )

        return {
            "type": "ir.actions.act_window_close",
        }


    @api.depends("workspace_ref")
    @api.depends_context("uid", "company")
    def _compute_roster(self):
        for wizard in self:
            wizard.roster = False

            if not wizard.workspace_ref:
                continue

            workspace = self.env[
                "project.workspace"
            ].browse(wizard.workspace_ref)

            try:
                workspace._check_membership_management_authority(
                    revocation=True,
                )

            except (AccessError, ValidationError):
                wizard.roster = _(
                    "Membership roster is no longer available."
                )

                continue

            memberships = self.env[
                "project.workspace.member"
            ].sudo().search([
                ("workspace_id", "=", workspace.id),
            ], order="user_id, id")

            lines = [
                "User | Role | Status",
                "-" * 45,
            ]

            for membership in memberships:
                lines.append(
                    f"{membership.user_id.name} | "
                    f"{membership.role} | "
                    f"{membership.state}"
                )

            wizard.roster = "\n".join(lines)