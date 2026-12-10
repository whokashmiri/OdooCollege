
from odoo import api, models


class ResUsers(models.Model):
    _inherit = "res.users"

    def write(self, vals):
        watched_fields = {
            "active",
            "company_id",
            "company_ids",
            "group_ids",
        }

        relevant = bool(
            watched_fields.intersection(vals)
        )

        guard_acquired = False

        if relevant:
            guard_acquired = self.env[
                "project.security.guard"
            ]._acquire(required=False)

        result = super().write(vals)

        if guard_acquired:
            self.env[
                "project.workspace.member"
            ].sudo()._revoke_invalid_memberships(
                user_ids=self.ids,
            )

        return result


class ResGroups(models.Model):
    _inherit = "res.groups"

    def write(self, vals):
        watched_fields = {
            "user_ids",
            "all_user_ids",
            "implied_ids",
            "implied_by_ids",
        }

        relevant = bool(
            watched_fields.intersection(vals)
        )

        guard_acquired = False

        if relevant:
            guard_acquired = self.env[
                "project.security.guard"
            ]._acquire(required=False)

        result = super().write(vals)

        if guard_acquired:
            self.env[
                "project.workspace.member"
            ].sudo()._revoke_invalid_memberships()

        return result

    @api.model_create_multi
    def create(self, vals_list):
        guard_acquired = self.env[
            "project.security.guard"
        ]._acquire(required=False)

        groups = super().create(vals_list)

        if guard_acquired:
            self.env[
                "project.workspace.member"
            ].sudo()._revoke_invalid_memberships()

        return groups

    def unlink(self):
        guard_acquired = self.env[
            "project.security.guard"
        ]._acquire(required=False)

        result = super().unlink()

        if guard_acquired:
            self.env[
                "project.workspace.member"
            ].sudo()._revoke_invalid_memberships()

        return result


class ResCompanySecurity(models.Model):
    _inherit = "res.company"

    def write(self, vals):
        watched_fields = {
            "user_ids",
            "active",
            "collaboration_enabled",
        }

        relevant = bool(
            watched_fields.intersection(vals)
        )

        guard_acquired = False

        if relevant:
            guard_acquired = self.env[
                "project.security.guard"
            ]._acquire(required=False)

        result = super().write(vals)

        if (
            guard_acquired
            and {"user_ids", "active"}.intersection(vals)
        ):
            self.env[
                "project.workspace.member"
            ].sudo()._revoke_invalid_memberships()

        return result
