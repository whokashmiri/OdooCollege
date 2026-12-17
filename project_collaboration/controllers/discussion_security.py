
from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.addons.mail.controllers.thread import ThreadController
from odoo.addons.mail.controllers.discuss.channel import ChannelController
from odoo.addons.mail.controllers.discuss.public_page import PublicPageController


def _protected_workspace(model, record_id):
    """Use sudo only to classify the target, never to authorize or return it."""
    if model != "discuss.channel" or not record_id:
        return request.env["project.workspace"].browse()

    return (
        request.env["discuss.channel"]
        .sudo()
        .browse(int(record_id))
        .exists()
        .workspace_id
    )


def _deny_project_thread(model, record_id):
    if _protected_workspace(model, record_id):
        raise NotFound()


def _authorized_project_channel(channel_id):
    workspace = _protected_workspace("discuss.channel", channel_id)

    if workspace:
        security = request.env["project.communication.security"].sudo(False)

        if not security._has_access(workspace):
            raise NotFound()

    return bool(workspace)


def _check_marker(channel_id, message_id):
    if not message_id:
        return

    message = (
        request.env["mail.message"]
        .sudo()
        .browse(int(message_id))
        .exists()
    )

    if (
        not message
        or message.model != "discuss.channel"
        or message.res_id != int(channel_id)
    ):
        raise NotFound()


def _deny_protected_channel_token(token):
    if not token:
        return

    protected = request.env["discuss.channel"].sudo().search(
        [
            ("uuid", "=", token),
            ("workspace_id", "!=", False),
        ],
        limit=1,
    )

    if protected:
        raise NotFound()


class ProjectThreadController(ThreadController):

    @http.route()
    def mail_thread_messages(self, thread_model, thread_id, fetch_params=None):
        # Task chatter is not enabled in this increment. Keep other models native.
        if thread_model == "discuss.channel":
            if not self._get_thread_with_access(
                thread_model, thread_id, mode="read"
            ):
                raise NotFound()

        return super().mail_thread_messages(
            thread_model, thread_id, fetch_params=fetch_params
        )

    @http.route()
    def mail_thread_recipients(self, thread_model, thread_id, message_id=None):
        _deny_project_thread(thread_model, thread_id)

        if message_id:
            message = (
                request.env["mail.message"]
                .sudo()
                .browse(int(message_id))
                .exists()
            )

            if message.pc_workspace_id:
                raise NotFound()

        return super().mail_thread_recipients(
            thread_model, thread_id, message_id=message_id
        )

    @http.route()
    def mail_thread_recipients_get_suggested_recipients(
        self, thread_model, thread_id, partner_ids=None, main_email=False
    ):
        _deny_project_thread(thread_model, thread_id)

        return super().mail_thread_recipients_get_suggested_recipients(
            thread_model,
            thread_id,
            partner_ids=partner_ids,
            main_email=main_email,
        )

    @http.route()
    def mail_thread_partner_from_email(self, thread_model, thread_id, emails):
        _deny_project_thread(thread_model, thread_id)

        return super().mail_thread_partner_from_email(
            thread_model, thread_id, emails
        )

    @http.route()
    def mail_thread_subscribe(self, res_model, res_id, partner_ids):
        _deny_project_thread(res_model, res_id)

        return super().mail_thread_subscribe(
            res_model, res_id, partner_ids
        )

    @http.route()
    def mail_thread_unsubscribe(self, res_model, res_id, partner_ids):
        _deny_project_thread(res_model, res_id)

        return super().mail_thread_unsubscribe(
            res_model, res_id, partner_ids
        )


class ProjectChannelController(ChannelController):

    @http.route()
    def discuss_channel_notify_typing(self, channel_id, is_typing):
        if _authorized_project_channel(channel_id):
            return None

        return super().discuss_channel_notify_typing(
            channel_id, is_typing
        )

    @http.route()
    def discuss_channel_mark_as_read(self, channel_id, last_message_id):
        try:
            protected = _authorized_project_channel(channel_id)
        except NotFound:
            # Native mark-as-read ignores a membership which has disappeared.
            return None

        if protected:
            _check_marker(channel_id, last_message_id)

        return super().discuss_channel_mark_as_read(
            channel_id, last_message_id
        )

    @http.route()
    def discuss_channel_set_new_message_separator(
        self, channel_id, message_id
    ):
        if _authorized_project_channel(channel_id):
            _check_marker(channel_id, message_id)

        return super().discuss_channel_set_new_message_separator(
            channel_id, message_id
        )


class ProjectPublicPageController(PublicPageController):

    @http.route()
    def discuss_channel(
        self,
        channel_id,
        *,
        highlight_message_id=None,
    ):
        _authorized_project_channel(channel_id)

        return super().discuss_channel(
            channel_id,
            highlight_message_id=highlight_message_id,
        )

    @http.route()
    def discuss_channel_invitation(
        self,
        channel_id,
        invitation_token,
        email_token=None,
    ):
        _deny_project_thread(
            "discuss.channel",
            channel_id,
        )

        return super().discuss_channel_invitation(
            channel_id,
            invitation_token,
            email_token=email_token,
        )

    @http.route()
    def discuss_channel_chat_from_token(
        self,
        create_token,
        channel_name=None,
    ):
        _deny_protected_channel_token(create_token)

        return super().discuss_channel_chat_from_token(
            create_token,
            channel_name=channel_name,
        )

    @http.route()
    def discuss_channel_meet_from_token(
        self,
        create_token,
        channel_name=None,
    ):
        _deny_protected_channel_token(create_token)

        return super().discuss_channel_meet_from_token(
            create_token,
            channel_name=channel_name,
        )

    def _response_discuss_channel_invitation(
        self,
        store,
        channel,
        guest_email=None,
    ):
        if channel.sudo().workspace_id:
            raise NotFound()

        return super()._response_discuss_channel_invitation(
            store,
            channel,
            guest_email=guest_email,
        )

