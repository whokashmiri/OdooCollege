from odoo import api, models
from odoo.exceptions import AccessError


# Server-only identity: a JSON/RPC caller cannot manufacture this object.
_PC_NATIVE_SEPARATOR_TOKEN = object()
_PC_NATIVE_SEPARATOR_CONTEXT_KEY = "_pc_native_separator_grant"


class DiscussChannelFinalSecurity(models.Model):
    _inherit = "discuss.channel"

    @api.model
    def _pc_check_channel_links(self, vals):
        parent = self.sudo().browse(
            vals.get("parent_channel_id") or []
        ).exists()
        if parent.workspace_id:
            raise AccessError(
                self.env._("Protected discussions cannot have subchannels.")
            )
        # Some native versions expose the originating message as a field.
        if "from_message_id" in self._fields and vals.get("from_message_id"):
            message = self.env["mail.message"].sudo().browse(
                vals["from_message_id"]
            ).exists()
            if message.pc_workspace_id:
                raise AccessError(
                    self.env._("Protected messages cannot be linked to subchannels.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        field_names = ["parent_channel_id"]
        if "from_message_id" in self._fields:
            field_names.append("from_message_id")
        defaults = self.default_get(field_names)
        for vals in vals_list:
            self._pc_check_channel_links({**defaults, **vals})
        return super().create(vals_list)

    def write(self, vals):
        self._pc_check_channel_links(vals)
        return super().write(vals)

    def _message_post_after_hook(self, message, msg_vals):
        if not self._pc_protected_channels():
            return super()._message_post_after_hook(message, msg_vals)

        self.ensure_one()
        self._pc_require_access(posting=True)
        message_su = message.sudo()
        if (
            message_su.model != "discuss.channel"
            or message_su.res_id != self.id
            or message_su.pc_workspace_id.id != self.sudo().workspace_id.id
        ):
            raise AccessError(
                self.env._("The separator anchor must belong to this project discussion.")
            )

        # Confirmed by the installed native posting traceback:
        # Discuss calls _set_new_message_separator(message.id + 1).
        # That is an exclusive unread boundary, not a message reference.
        grant = (
            _PC_NATIVE_SEPARATOR_TOKEN,
            self.env.uid,
            self.id,
            message.id + 1,
        )
        channel = self.with_context(**{
            _PC_NATIVE_SEPARATOR_CONTEXT_KEY: grant,
        })
        return super(
            DiscussChannelFinalSecurity, channel
        )._message_post_after_hook(message, msg_vals)

    def _pc_require_native_recipient_operation(self):
        # Empty Discuss recordsets are failed thread lookups when obtained
        # from the native recipient routes. Do not fall through to lookups.
        if not self or self._pc_protected_channels():
            raise AccessError(
                self.env._(
                    "Recipient suggestions and email lookup are disabled "
                    "for protected project discussions."
                )
            )

    def _message_get_suggested_recipients(self, *args, **kwargs):
        self._pc_require_native_recipient_operation()
        # The inspected native reply controller passes reply_message by keyword.
        # Block using a protected message as a reply context in a native group.
        reply_message = kwargs.get("reply_message")
        if (
            getattr(reply_message, "_name", None) == "mail.message"
            and reply_message.sudo().mapped("pc_workspace_id")
        ):
            raise AccessError(
                self.env._("Protected project messages cannot suggest recipients.")
            )
        return super()._message_get_suggested_recipients(*args, **kwargs)

    def _partner_find_from_emails_single(self, *args, **kwargs):
        self._pc_require_native_recipient_operation()
        return super()._partner_find_from_emails_single(*args, **kwargs)

    def message_subscribe(self, *args, **kwargs):
        if self._pc_protected_channels():
            raise AccessError(
                self.env._("Use project membership, not mail followers.")
            )
        return super().message_subscribe(*args, **kwargs)

    def message_unsubscribe(self, *args, **kwargs):
        if self._pc_protected_channels():
            raise AccessError(
                self.env._("Use project membership, not mail followers.")
            )
        return super().message_unsubscribe(*args, **kwargs)


class DiscussChannelMemberFinalSecurity(models.Model):
    _inherit = "discuss.channel.member"

    def _pc_authorized_project_marker_members(self):
        # Classify under sudo, enforce project access as the original caller.
        protected = self.sudo().filtered(
            lambda member: bool(member.channel_id.workspace_id)
        )
        Security = self.env["project.communication.security"].sudo(False)
        for member in protected:
            Security._require_access(member.channel_id.workspace_id)
            if member.partner_id.id != self.env.user.partner_id.id:
                raise AccessError(
                    self.env._("You may only operate on your own discussion membership.")
                )
        return protected

    def _pc_require_local_marker_message(self, message_id):
        protected = self._pc_authorized_project_marker_members()
        if not protected or not message_id:
            # Preserve ordinary operations and native empty-marker semantics.
            return protected
        message = self.env["mail.message"].sudo().browse(message_id).exists()
        for member in protected:
            if (
                len(message) != 1
                or message.model != "discuss.channel"
                or message.res_id != member.channel_id.id
            ):
                raise AccessError(
                    self.env._("The marker message must belong to this discussion.")
                )
        return protected

    def _mark_as_read(self, *args, **kwargs):
        # Caller provides an actual message ID, never a synthetic boundary.
        message_id = args[0] if args else kwargs.get("last_message_id")
        protected = self._pc_require_local_marker_message(message_id)
        if len(self) == 1 and len(protected) == 1 and type(message_id) is int and message_id > 0:
            # If the native method computes the exclusive boundary internally,
            # it can use only this exact validated anchor + 1.
            grant = (
                _PC_NATIVE_SEPARATOR_TOKEN,
                self.env.uid,
                protected.channel_id.id,
                message_id + 1,
            )
            member = self.with_context(**{
                _PC_NATIVE_SEPARATOR_CONTEXT_KEY: grant,
            })
            return super(
                DiscussChannelMemberFinalSecurity, member
            )._mark_as_read(*args, **kwargs)
        return super()._mark_as_read(*args, **kwargs)

    def _set_new_message_separator(
        self,
        *args,
        **kwargs,
    ):

        message_id = (
            args[0]
            if args
            else kwargs.get("message_id")
        )

        protected = (
            self._pc_authorized_project_marker_members()
        )

        if not protected:
            return super()._set_new_message_separator(
                *args,
                **kwargs,
            )

        grant = self.env.context.get(
            _PC_NATIVE_SEPARATOR_CONTEXT_KEY
        )

        trusted_boundary = (
            len(self) == 1
            and len(protected) == 1
            and type(message_id) is int
            and isinstance(grant, tuple)
            and len(grant) == 4
            and grant[0] is _PC_NATIVE_SEPARATOR_TOKEN
            and grant[1] == self.env.uid
            and grant[2] == protected.channel_id.id
            and grant[3] == message_id
        )

        if not trusted_boundary:

            self._pc_require_local_marker_message(
                message_id
            )

        return super()._set_new_message_separator(
            *args,
            **kwargs,
        )

    def _notify_typing(self, *args, **kwargs):
        # Protected discussions deliberately do not broadcast typing.
        protected = self._pc_authorized_project_marker_members()
        if not protected:
            return super()._notify_typing(*args, **kwargs)
        ordinary = self - self.browse(protected.ids)
        if ordinary:
            return super(
                DiscussChannelMemberFinalSecurity, ordinary
            )._notify_typing(*args, **kwargs)
        return None

    @api.model
    def _pc_check_protected_message_markers(self, channel_id, vals):
        for field_name in ("seen_message_id", "fetched_message_id"):
            message_id = vals.get(field_name)
            if not message_id:
                continue
            message = self.env["mail.message"].sudo().browse(
                message_id
            ).exists()
            if message.pc_workspace_id and (
                message.model != "discuss.channel"
                or message.res_id != channel_id
            ):
                raise AccessError(
                    self.env._("A protected message belongs to another discussion.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get([
            "channel_id", "seen_message_id", "fetched_message_id",
        ])
        for vals in vals_list:
            effective = {**defaults, **vals}
            self._pc_check_protected_message_markers(
                effective.get("channel_id"), effective
            )
        return super().create(vals_list)

    def write(self, vals):
        if not {"channel_id", "seen_message_id", "fetched_message_id"}.intersection(vals):
            return super().write(vals)
        for member in self.sudo():
            channel_id = vals.get("channel_id", member.channel_id.id)
            # Also validate retained markers if the native member is moved.
            effective = {
                "seen_message_id": member.seen_message_id.id,
                "fetched_message_id": member.fetched_message_id.id,
                **vals,
            }
            self._pc_check_protected_message_markers(channel_id, effective)
        return super().write(vals)



class MailThreadFinalSecurity(models.AbstractModel):
    _inherit = "mail.thread"

    def _message_get_suggested_recipients(self, *args, **kwargs):
        # A generic mail.thread can be given a protected reply_context by
        # the native recipients route even if its own record is not protected.
        reply_message = kwargs.get("reply_message")
        if (
            getattr(reply_message, "_name", None) == "mail.message"
            and reply_message.sudo().mapped("pc_workspace_id")
        ):
            raise AccessError(
                self.env._("Protected project messages cannot suggest recipients.")
            )
        return super()._message_get_suggested_recipients(*args, **kwargs)


class MailMessageFinalSecurity(models.Model):
    _inherit = "mail.message"

    @api.model
    def _message_fetch(self, *args, **kwargs):
        # The native /mail/thread/messages controller passes thread by keyword.
        # An empty Discuss recordset represents a failed/missing thread lookup,
        # not an intentional unscoped inbox query.
        thread = kwargs.get("thread")
        if getattr(thread, "_name", None) == "discuss.channel" and not thread:
            raise AccessError(
                self.env._("The requested discussion is not accessible.")
            )
        return super()._message_fetch(*args, **kwargs)
