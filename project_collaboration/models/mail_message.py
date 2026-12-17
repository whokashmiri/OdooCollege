
from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from .communication_security import (
    _DISCUSSION_POST_TOKEN,
)


class MailMessage(models.Model):
    _inherit = "mail.message"

    pc_workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Protected Project",
        index=True,
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    @api.model
    def _pc_workspace_for_thread(
        self,
        model_name,
        record_id,
    ):
        if (
            model_name != "discuss.channel"
            or not record_id
        ):
            return self.env["project.workspace"]

        channel = self.env[
            "discuss.channel"
        ].sudo().browse(record_id).exists()

        return channel.workspace_id

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []

        defaults = self.default_get([
            "model",
            "res_id",
            "pc_workspace_id",
            "parent_id",
        ])

        Security = self.env[
            "project.communication.security"
        ].sudo(False)

        for incoming in vals_list:
            vals = dict(incoming)

            effective = {**defaults, **vals}

            workspace = self._pc_workspace_for_thread(
                effective.get("model"),
                effective.get("res_id"),
            )

            if effective.get("pc_workspace_id"):
                raise AccessError(
                    _("Protected message ownership "
                      "cannot be supplied directly.")
                )

            if effective.get("parent_id"):
                parent = self.sudo().browse(
                    effective["parent_id"]
                ).exists()

                if (
                    parent.pc_workspace_id or workspace
                ) and (
                    not parent
                    or parent.model != effective.get("model")
                    or parent.res_id != effective.get("res_id")
                ):
                    raise AccessError(
                        _("Replies must remain in their "
                          "original protected conversation.")
                    )

            if workspace:
                if self.env.context.get(
                    "_pc_discussion_post"
                ) is not _DISCUSSION_POST_TOKEN:
                    raise AccessError(
                        _("Use the protected project "
                          "discussion posting operation.")
                    )

                Security._require_access(
                    workspace,
                    posting=True,
                )

                if vals.get("attachment_ids"):
                    raise AccessError(
                        _("Project attachments are not "
                          "enabled yet.")
                    )

                vals["pc_workspace_id"] = workspace.id

            else:
                vals["pc_workspace_id"] = False

            prepared.append(vals)

        return super().create(prepared)

    def write(self, vals):
        protected = self.sudo().filtered(
            lambda message:
                bool(message.pc_workspace_id)
        )

        if "pc_workspace_id" in vals:
            raise AccessError(
                _("Protected message ownership "
                  "cannot be changed.")
            )

        if protected:
            raise AccessError(
                _("Protected discussion messages "
                  "cannot be modified directly.")
            )

        if {"model", "res_id", "parent_id"}.intersection(vals):
            for message in self.sudo():
                destination = (
                    self._pc_workspace_for_thread(
                        vals.get("model", message.model),
                        vals.get("res_id", message.res_id),
                    )
                )

                if destination:
                    raise AccessError(
                        _("Messages cannot be transferred "
                          "into a protected discussion.")
                    )

                if vals.get("parent_id"):
                    parent = self.sudo().browse(
                        vals["parent_id"]
                    ).exists()

                    if parent.pc_workspace_id:
                        raise AccessError(
                            _("Cross-conversation replies "
                              "are prohibited.")
                        )

        return super().write(vals)

    def unlink(self):
        if self.sudo().filtered(
            lambda message:
                bool(message.pc_workspace_id)
        ):
            raise AccessError(
                _("Protected message history "
                  "must be retained.")
            )

        return super().unlink()

    @api.model
    def _search(
        self,
        domain,
        offset=0,
        limit=None,
        order=None,
        *,
        bypass_access=False,
        **kwargs,
    ):
        if not self.env.su and not bypass_access:
            Security = self.env[
                "project.communication.security"
            ]

            workspace_ids = (
                Security._accessible_workspace_ids()
            )

            project_domain = Domain.OR([
                Domain(
                    "pc_workspace_id",
                    "=",
                    False,
                ),
                Domain(
                    "pc_workspace_id",
                    "in",
                    workspace_ids,
                ),
            ])

            domain = Domain(domain) & project_domain

        return super()._search(
            domain,
            offset=offset,
            limit=limit,
            order=order,
            bypass_access=bypass_access,
            **kwargs,
        )

    def _check_access(self, operation):
        result = super()._check_access(operation)

        if self.env.su or not self:
            return result

        Security = self.env[
            "project.communication.security"
        ]

        forbidden = self.browse()

        for message in self:
            workspace = message.sudo().pc_workspace_id

            if not workspace:
                continue

            if not Security._has_access(workspace):
                forbidden |= message

        if not forbidden:
            return result

        if result:
            forbidden |= result[0]

        error_message = self.env._(
            "Protected project message access "
            "has been denied."
        )

        return (
            forbidden,
            lambda: AccessError(error_message),
        )


    def _message_reaction(
        self,
        content,
        action,
        partner,
        guest,
        store,
    ):
        if self.sudo().filtered(
            lambda message:
                bool(message.pc_workspace_id)
        ):
            raise AccessError(
                self.env._(
                    "Reactions are disabled on "
                    "protected project messages."
                )
            )

        return super()._message_reaction(
            content,
            action,
            partner,
            guest,
            store,
        )


    @api.model
    def _get_with_access(
        self,
        message_id,
        mode="read",
        **kwargs,
    ):
        message = self.sudo().browse(
            message_id
        ).exists()

        if message.pc_workspace_id:
            Security = self.env[
                "project.communication.security"
            ].sudo(False)

            if not Security._has_access(
                message.pc_workspace_id
            ):
                return self.browse()

            if mode != "read":
                return self.browse()

        return super()._get_with_access(
            message_id,
            mode=mode,
            **kwargs,
        )
