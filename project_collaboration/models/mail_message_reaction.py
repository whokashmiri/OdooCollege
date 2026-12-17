from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain


class MailMessageReaction(models.Model):
    _inherit = "mail.message.reaction"

    @api.model
    def _pc_reject_protected_message_ids(self, message_ids):
        messages = self.env["mail.message"].sudo().browse(
            [mid for mid in message_ids if mid]
        ).exists()
        if any(messages.mapped("pc_workspace_id")):
            raise AccessError(
                self.env._("Reactions are disabled for protected project messages.")
            )

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(["message_id"])
        prepared = []
        for incoming in vals_list:
            vals = dict(incoming)
            if "message_id" not in vals and "message_id" in defaults:
                vals["message_id"] = defaults["message_id"]
            prepared.append(vals)
        self._pc_reject_protected_message_ids(
            [vals.get("message_id") for vals in prepared]
        )
        return super().create(prepared)

    def write(self, vals):
        self._pc_reject_protected_message_ids(
            self.sudo().message_id.ids
        )
        if "message_id" in vals:
            self._pc_reject_protected_message_ids([vals["message_id"]])
        return super().write(vals)

    def unlink(self):
        self._pc_reject_protected_message_ids(
            self.sudo().message_id.ids
        )
        return super().unlink()

    @api.model
    def _search(self, domain, *args, **kwargs):
        if not self.env.su and not kwargs.get("bypass_access", False):
            domain = Domain(domain) & Domain(
                "message_id.pc_workspace_id", "=", False
            )
        return super()._search(domain, *args, **kwargs)

    def _check_access(self, operation):
        result = super()._check_access(operation)
        if self.env.su or not self:
            return result
        forbidden = self.sudo().filtered(
            lambda reaction: bool(reaction.message_id.pc_workspace_id)
        ).sudo(False)
        if not forbidden:
            return result
        if result:
            forbidden |= result[0]
        return (
            forbidden,
            lambda: AccessError(
                self.env._("Protected project reactions are not accessible.")
            ),
        )
