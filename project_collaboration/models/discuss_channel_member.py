
from odoo import _, api, models
from odoo.exceptions import AccessError

from .communication_security import (
    _DISCUSSION_SYNC_TOKEN,
)


class DiscussChannelMember(models.Model):
    _inherit = "discuss.channel.member"

    def _pc_is_sync(self):
        return (
            self.env.su
            and self.env.context.get(
                "_pc_discussion_sync"
            ) is _DISCUSSION_SYNC_TOKEN
        )

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get([
            "channel_id",
            "partner_id",
            "guest_id",
        ])

        for vals in vals_list:
            effective = {**defaults, **vals}

            channel = self.env[
                "discuss.channel"
            ].sudo().browse(
                effective.get("channel_id")
            ).exists()

            if not channel.workspace_id:
                continue

            if not self._pc_is_sync():
                raise AccessError(
                    _("Protected discussion membership "
                      "cannot be created directly.")
                )

            if effective.get("guest_id"):
                raise AccessError(
                    _("Guests are not permitted.")
                )

            eligible = self.env[
                "project.communication.security"
            ]._eligible_partners(
                channel.workspace_id
            )

            if effective.get("partner_id") not in eligible.ids:
                raise AccessError(
                    _("The participant is not eligible "
                      "for this project discussion.")
                )

        return super().create(vals_list)

    def write(self, vals):
        protected = self.sudo().filtered(
            lambda member:
                bool(member.channel_id.workspace_id)
        )

        target_channel = self.env[
            "discuss.channel"
        ].sudo().browse(
            vals.get("channel_id")
        ).exists()

        if (
            protected
            or target_channel.workspace_id
        ) and not self._pc_is_sync():

            identity_fields = {
                "channel_id",
                "partner_id",
                "guest_id",
            }

            if identity_fields.intersection(vals):
                raise AccessError(
                    _("Discussion membership identity "
                      "cannot be changed.")
                )

            allowed = {
                "custom_channel_name",
                "fetched_message_id",
                "seen_message_id",
                "new_message_separator",
                "custom_notifications",
                "mute_until_dt",
                "unpin_dt",
                "last_interest_dt",
                "last_seen_dt",
            }

            if set(vals) - allowed:
                raise AccessError(
                    _("Unsupported project discussion "
                      "membership operation.")
                )

            Security = self.env[
                "project.communication.security"
            ].sudo(False)

            for member in protected:
                Security._require_access(
                    member.channel_id.workspace_id
                )

                if (
                    member.partner_id.id
                    != self.env.user.partner_id.id
                ):
                    raise AccessError(
                        _("You may only update your "
                          "own discussion preferences.")
                    )

                for field_name in (
                    "fetched_message_id",
                    "seen_message_id",
                ):
                    if not vals.get(field_name):
                        continue

                    message = self.env[
                        "mail.message"
                    ].sudo().browse(
                        vals[field_name]
                    ).exists()

                    if (
                        not message
                        or message.model != "discuss.channel"
                        or message.res_id
                        != member.channel_id.id
                    ):
                        raise AccessError(
                            _("Invalid discussion message.")
                        )

        return super().write(vals)


    def _rtc_join_call(
        self,
        store=None,
        check_rtc_session_ids=None,
        camera=False,
    ):
        self.ensure_one()

        if self.sudo().channel_id.workspace_id:
            raise AccessError(
                _("Voice and video calls are not "
                "enabled for project discussions.")
            )

        return super()._rtc_join_call(
            store=store,
            check_rtc_session_ids=check_rtc_session_ids,
            camera=camera,
        )
    

    def unlink(self):
        protected = self.sudo().filtered(
            lambda member:
                bool(member.channel_id.workspace_id)
        )

        if protected and not self._pc_is_sync():
            raise AccessError(
                _("Use project membership management "
                  "to remove discussion participants.")
            )

        return super().unlink()
