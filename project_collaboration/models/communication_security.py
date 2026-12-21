
from odoo import _, api, models
from odoo.exceptions import AccessError, ValidationError

_DISCUSSION_SYNC_TOKEN = object()
_DISCUSSION_POST_TOKEN = object()
_TASK_POST_TOKEN = object()

_TASK_ATTACHMENT_CREATE_TOKEN = object()


class ProjectCommunicationSecurity(models.AbstractModel):
    _name = "project.communication.security"
    _description = "Project Communication Authorization"

    @api.model
    def _eligible_users(self, workspace):
        workspace.ensure_one()

        workspace = workspace.sudo()

        Users = self.env["res.users"].sudo()
        Membership = self.env[
            "project.workspace.member"
        ].sudo()

        result = Users.browse()

        if not workspace.company_id.active:
            return result

        memberships = Membership.search([
            ("workspace_id", "=", workspace.id),
            ("state", "=", "active"),
            ("role", "in", ["manager", "member"]),
        ])

        for membership in memberships:
            user = membership.user_id

            try:
                Membership._check_user_eligibility(
                    workspace,
                    user,
                    membership.role,
                )

            except ValidationError:
                continue

            if not user.partner_id:
                continue

            # A messaging partner must identify exactly
            # one user, including archived accounts.
            identity_count = Users.with_context(
                active_test=False,
            ).search_count([
                ("partner_id", "=", user.partner_id.id),
            ])

            if identity_count != 1:
                continue

            result |= user

        return result

    @api.model
    def _has_access(self, workspace, *, posting=False):
        workspace.ensure_one()

        caller = self.env.user

        if not caller.active or caller.share:
            return False

        workspace_su = workspace.sudo()

        if workspace_su.company_id.id not in (
            caller.company_ids.ids
        ):
            return False

        if workspace_su.company_id.id not in (
            self.env.companies.ids
        ):
            return False

        eligible_users = self._eligible_users(
            workspace_su
        )

        if caller.id not in eligible_users.ids:
            return False

        if posting:
            if not workspace_su.active:
                return False

            if workspace_su.state in (
                "completed",
                "cancelled",
            ):
                return False

            if not (
                workspace_su.company_id
                .collaboration_enabled
            ):
                return False

        return True

    @api.model
    def _require_access(
        self,
        workspace,
        *,
        posting=False,
    ):
        if not self._has_access(
            workspace,
            posting=posting,
        ):
            raise AccessError(
                _("You are not authorized to access "
                  "this project discussion.")
            )

    @api.model
    def _eligible_partners(self, workspace):
        return self._eligible_users(
            workspace
        ).partner_id

    @api.model
    def _accessible_workspace_ids(self):
        caller = self.env.user

        if not caller.active or caller.share:
            return []

        memberships = self.env[
            "project.workspace.member"
        ].sudo().search([
            ("user_id", "=", caller.id),
            ("state", "=", "active"),
            ("role", "in", ["manager", "member"]),
            ("company_id", "in", self.env.companies.ids),
        ])

        workspace_ids = []

        for workspace in memberships.workspace_id:
            if self._has_access(workspace):
                workspace_ids.append(workspace.id)

        return workspace_ids

    @api.model
    def _can_access_channel(
        self,
        channel,
        *,
        posting=False,
    ):
        channel.ensure_one()

        workspace = channel.sudo().workspace_id

        if not workspace:
            return True

        return self._has_access(
            workspace,
            posting=posting,
        )

    @api.model
    def _require_channel_access(
        self,
        channel,
        *,
        posting=False,
    ):
        if not self._can_access_channel(
            channel,
            posting=posting,
        ):
            raise AccessError(
                self.env._(
                    "You are not authorized to access "
                    "this project discussion."
                )
            )
