
from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from markupsafe import Markup, escape
from odoo.tools import html2plaintext
from odoo.addons.mail.tools.discuss import Store
from odoo.fields import Domain

from .communication_security import (
    _DISCUSSION_SYNC_TOKEN,
    _DISCUSSION_POST_TOKEN,
)


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Protected Project",
        readonly=True,
        copy=False,
        index=True,
        ondelete="restrict",
    )

    _unique_project_discussion = models.Constraint(
        "UNIQUE(workspace_id)",
        "A project can have only one dedicated discussion.",
    )

    def _pc_is_sync(self):
        return (
            self.env.su
            and self.env.context.get(
                "_pc_discussion_sync"
            ) is _DISCUSSION_SYNC_TOKEN
        )

    def _pc_protected_channels(self):
        return self.sudo().filtered(
            lambda channel: bool(channel.workspace_id)
        )

    def _pc_require_access(self, *, posting=False):
        Security = self.env[
            "project.communication.security"
        ].sudo(False)

        for channel in self._pc_protected_channels():
            Security._require_access(
                channel.workspace_id,
                posting=posting,
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            workspace_id = vals.get(
                "workspace_id",
                self.env.context.get(
                    "default_workspace_id"
                ),
            )

            if workspace_id:
                if not self._pc_is_sync():
                    raise AccessError(
                        _("Protected project discussions "
                          "cannot be created directly.")
                    )

                if (
                    vals.get("channel_type") != "group"
                    or vals.get("parent_channel_id")
                ):
                    raise AccessError(
                        _("Protected discussions must "
                          "be private root groups.")
                    )

            parent_id = vals.get(
                "parent_channel_id",
                self.env.context.get(
                    "default_parent_channel_id"
                ),
            )

            if parent_id:
                parent = self.sudo().browse(
                    parent_id
                ).exists()

                if parent.workspace_id:
                    raise AccessError(
                        _("Project discussion subchannels "
                          "are not supported.")
                    )

        return super().create(vals_list)

    def write(self, vals):
        protected = self._pc_protected_channels()

        if (
            "workspace_id" in vals
            and not self._pc_is_sync()
        ):
            raise AccessError(
                _("Discussion ownership is protected.")
            )

        if protected and not self._pc_is_sync():
            self._pc_require_access()

            allowed = {"last_interest_dt"}

            if set(vals) - allowed:
                raise AccessError(
                    _("Project discussion configuration "
                      "is managed by Project Collaboration.")
                )

        return super().write(vals)

    def unlink(self):
        if self._pc_protected_channels():
            raise AccessError(
                _("Protected project discussions "
                  "cannot be deleted.")
            )

        return super().unlink()

    def add_members(
        self,
        partner_ids=None,
        guest_ids=None,
        invite_to_rtc_call=False,
        post_joined_message=True,
    ):
        if self._pc_protected_channels():
            raise AccessError(
                _("Use project membership management "
                  "to grant discussion participation.")
            )

        return super().add_members(
            partner_ids=partner_ids,
            guest_ids=guest_ids,
            invite_to_rtc_call=invite_to_rtc_call,
            post_joined_message=post_joined_message,
        )

    def _add_members(
        self,
        *,
        guests=None,
        partners=None,
        users=None,
        create_member_params=None,
        invite_to_rtc_call=False,
        post_joined_message=True,
        inviting_partner=None,
    ):
        if self._pc_protected_channels():
            if not self._pc_is_sync():
                raise AccessError(
                    _("Direct project discussion "
                      "membership changes are prohibited.")
                )

            if guests or invite_to_rtc_call:
                raise AccessError(
                    _("Guests and calls are not enabled "
                      "for protected discussions.")
                )

        return super()._add_members(
            guests=guests,
            partners=partners,
            users=users,
            create_member_params=create_member_params,
            invite_to_rtc_call=invite_to_rtc_call,
            post_joined_message=post_joined_message,
            inviting_partner=inviting_partner,
        )

    def _allow_invite_by_email(self):
        self.ensure_one()

        if self.sudo().workspace_id:
            return False

        return super()._allow_invite_by_email()

    def _create_sub_channel(
        self,
        from_message_id=None,
        name=None,
    ):
        if self._pc_protected_channels():
            raise AccessError(
                _("Project discussion subchannels "
                  "are disabled.")
            )

        return super()._create_sub_channel(
            from_message_id=from_message_id,
            name=name,
        )

    def _find_or_create_member_for_self(self):
        self.ensure_one()

        if self.sudo().workspace_id:
            self._pc_require_access()

            member = self.env[
                "discuss.channel.member"
            ].sudo().search([
                ("channel_id", "=", self.id),
                (
                    "partner_id",
                    "=",
                    self.env.user.partner_id.id,
                ),
            ], limit=1)

            if not member:
                raise AccessError(
                    _("Discussion membership must "
                      "be synchronized first.")
                )

        return super()._find_or_create_member_for_self()

    def _action_unfollow(
        self,
        partner=None,
        guest=None,
        post_leave_message=True,
    ):
        if self._pc_protected_channels():
            if not self._pc_is_sync():
                raise AccessError(
                    _("Project discussion participation "
                      "is managed by project membership.")
                )

            post_leave_message = False

        return super()._action_unfollow(
            partner=partner,
            guest=guest,
            post_leave_message=post_leave_message,
        )


    

    def message_post(
        self,
        *,
        message_type="notification",
        partner_ids=None,
        **kwargs,
    ):
        self.ensure_one()

        if not self.sudo().workspace_id:
            return super().message_post(
                message_type=message_type,
                partner_ids=partner_ids,
                **kwargs,
            )

        channel = self.sudo(False)

        channel.env[
            "project.security.guard"
        ]._acquire()

        channel._pc_require_access(
            posting=True
        )

        channel.check_access("read")

        if message_type != "comment":
            raise AccessError(
                self.env._(
                    "Only ordinary project discussion "
                    "comments are currently supported."
                )
            )

        if partner_ids:
            raise AccessError(
                self.env._(
                    "Rich mentions are not enabled yet."
                )
            )

        values = dict(kwargs)

        for field_name in (
            "attachment_ids",
            "attachments",
        ):
            if values.get(field_name):
                raise AccessError(
                    self.env._(
                        "Attachments are disabled in "
                        "protected project discussions."
                    )
                )

            values.pop(field_name, None)

        allowed = {
            "body",
            "parent_id",
            "subtype_xmlid",
        }

        if set(values) - allowed:
            raise AccessError(
                self.env._(
                    "Unsupported protected discussion "
                    "message parameters."
                )
            )

        if values.get("subtype_xmlid") not in (
            None,
            False,
            "mail.mt_comment",
        ):
            raise AccessError(
                self.env._(
                    "Unsupported project message subtype."
                )
            )

        body = values.get("body") or ""

        if not isinstance(body, str):
            raise AccessError(
                self.env._(
                    "Invalid message content."
                )
            )

        text = html2plaintext(body).strip()

        if not text or len(text) > 10000:
            raise AccessError(
                self.env._(
                    "A message must contain between "
                    "1 and 10000 characters."
                )
            )

        parent_id = values.get("parent_id")

        if parent_id:
            if (
                not isinstance(parent_id, int)
                or isinstance(parent_id, bool)
                or parent_id <= 0
            ):
                raise AccessError(
                    self.env._(
                        "Invalid reply reference."
                    )
                )

            parent = channel.env[
                "mail.message"
            ].sudo().browse(parent_id).exists()

            if (
                not parent
                or parent.model != "discuss.channel"
                or parent.res_id != channel.id
                or parent.pc_workspace_id
                    != channel.sudo().workspace_id
            ):
                raise AccessError(
                    self.env._(
                        "The reply must belong to "
                        "the same discussion."
                    )
                )

            parent.sudo(False).check_access(
                "read"
            )

        channel = channel.with_context({
            "allowed_company_ids":
                channel.env.companies.ids,
            "_pc_discussion_post":
                _DISCUSSION_POST_TOKEN,
            "mail_post_autofollow": False,
        })

        return super(
            DiscussChannel,
            channel,
        ).message_post(
            body=Markup(
                "<p>%s</p>"
            ) % escape(text),
            parent_id=parent_id or False,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )


    def _message_update_content(
        self,
        message,
        /,
        *,
        partner_ids=None,
        **kwargs,
    ):
        if self._pc_protected_channels():
            raise AccessError(
                _("Protected project messages "
                "cannot be edited.")
            )

        return super()._message_update_content(
            message,
            partner_ids=partner_ids,
            **kwargs,
        )


    


    
    def _notify_thread(
        self,
        message,
        msg_vals=False,
        **kwargs,
    ):
        self.ensure_one()

        workspace = self.sudo().workspace_id

        if not workspace:
            return super()._notify_thread(
                message,
                msg_vals=msg_vals,
                **kwargs,
            )

        Security = self.env[
            "project.communication.security"
        ]

        eligible_users = (
            Security._eligible_users(workspace)
        )

        for user in eligible_users:
            partner = user.partner_id

            payload = {
                "data": Store(
                    bus_channel=partner
                ).add(message).get_result(),
                "id": self.id,
            }

            if self.env.context.get("temporary_id"):
                if user.id == self.env.uid:
                    payload["temporary_id"] = (
                        self.env.context["temporary_id"]
                    )

            self.env["bus.bus"]._sendone(
                partner,
                "discuss.channel/new_message",
                payload,
            )

        return []


    @api.model
    def _get_thread_with_access(
        self,
        thread_id,
        *,
        mode="read",
        **kwargs,
    ):
        channel_su = (
            self.sudo()
            .browse(thread_id)
            .exists()
        )

        if (
            channel_su
            and channel_su.workspace_id
        ):
            Security = self.env[
                "project.communication.security"
            ].sudo(False)

            if not Security._has_access(
                channel_su.workspace_id
            ):
                return self.browse()

        return super()._get_thread_with_access(
            thread_id,
            mode=mode,
            **kwargs,
        )



    @api.model
    def _search(
        self,
        domain,
        offset=0,
        limit=None,
        order=None,
        *,
        active_test=True,
        bypass_access=False,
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
                    "workspace_id",
                    "=",
                    False,
                ),
                Domain(
                    "workspace_id",
                    "in",
                    workspace_ids,
                ),
            ])

            domain = (
                Domain(domain) & project_domain
            )

        return super()._search(
            domain,
            offset=offset,
            limit=limit,
            order=order,
            active_test=active_test,
            bypass_access=bypass_access,
        )


