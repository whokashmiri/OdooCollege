
from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.addons.mail.controllers.thread import ThreadController
from odoo.addons.mail.controllers.discuss.channel import ChannelController
from odoo.addons.mail.controllers.discuss.public_page import PublicPageController
from html.parser import HTMLParser

from odoo.exceptions import AccessError
from odoo.addons.mail.tools.discuss import Store

from odoo.addons.mail.controllers.webclient import (
    WebclientController,
)


TASK_MODEL = "project.task.item"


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

    if model == TASK_MODEL:
        raise NotFound()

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


def _task_thread_id(value):

    if isinstance(value, str):

        if (
            not value.isascii()
            or not value.isdecimal()
            or len(value) > 10
        ):
            raise NotFound()

        value = int(value)

    if (
        type(value) is not int
        or value <= 0
        or value > 2147483647
    ):
        raise NotFound()

    return value


def _authorized_task_thread(
    thread_id,
    *,
    posting=False,
    context=None,
):

    if (
        not request.session.uid
        or request.session.uid != request.env.uid
    ):
        raise NotFound()

    user = request.env.user

    if (
        user._is_public()
        or user.share
        or not user.active
    ):
        raise NotFound()

    task_id = _task_thread_id(thread_id)

    Task = request.env[TASK_MODEL].sudo(False)

    if context is not None:

        if not isinstance(context, dict):
            raise NotFound()

        if "allowed_company_ids" in context:

            company_ids = context[
                "allowed_company_ids"
            ]

            if (
                not isinstance(company_ids, list)
                or not company_ids
                or any(
                    type(cid) is not int
                    or cid <= 0
                    for cid in company_ids
                )
            ):
                raise NotFound()

            if not set(company_ids).issubset(
                user.company_ids.ids
            ):
                raise NotFound()

            Task = Task.with_context(
                allowed_company_ids=company_ids,
            )

    task = Task.browse(task_id)

    try:

        task._pc_require_task_communication_access(
            posting=posting,
        )

    except AccessError:

        raise NotFound() from None

    return task


def _task_reply_metadata(messages):

    result = {}

    for message in messages:

        parent = message.parent_id

        if not parent:
            continue

        parent_su = parent.sudo()

        if (
            parent_su.model == TASK_MODEL
            and parent_su.res_id == message.res_id
            and parent_su.pc_workspace_id
                == message.pc_workspace_id
            and parent.has_access("read")
        ):

            result[str(message.id)] = parent.id

    return result


class _TaskMessageHTMLParser(HTMLParser):

    _ALLOWED_TAGS = {
        "p",
        "div",
        "br",
        "span",
        "b",
        "strong",
        "i",
        "em",
        "u",
        "s",
        "ul",
        "ol",
        "li",
        "blockquote",
        "pre",
        "code",
    }

    _BLOCK_TAGS = {
        "p",
        "div",
        "br",
        "li",
        "blockquote",
        "pre",
    }

    def __init__(self):

        super().__init__(
            convert_charrefs=True,
        )

        self.parts = []

    def handle_starttag(self, tag, attrs):

        if (
            tag not in self._ALLOWED_TAGS
            or attrs
        ):
            raise NotFound()

        if tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):

        if tag not in self._ALLOWED_TAGS:
            raise NotFound()

        if tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):

        self.parts.append(data)

    def handle_comment(self, data):

        raise NotFound()

    def handle_decl(self, decl):

        raise NotFound()

    def handle_pi(self, data):

        raise NotFound()

    def get_text(self):

        return "".join(self.parts).strip()


def _task_message_text(body):

    if (
        not isinstance(body, str)
        or len(body) > 50000
    ):
        raise NotFound()

    parser = _TaskMessageHTMLParser()

    parser.feed(body)
    parser.close()

    text = parser.get_text()

    if not text or len(text) > 10000:
        raise NotFound()

    return text

def _task_message_post_values(post_data):

    if not isinstance(post_data, dict):
        raise NotFound()

    allowed_fields = {
        "body",
        "message_type",
        "subtype_xmlid",
        "parent_id",
        "attachment_ids",
        "attachment_tokens",
        "partner_ids",
        "partner_ids_mention_token",
        "partner_emails",
        "role_ids",
        "mention_partner_ids",
    }

    if set(post_data) - allowed_fields:
        raise NotFound()

    disabled_fields = {
        "attachment_ids",
        "attachment_tokens",
        "partner_ids",
        "partner_ids_mention_token",
        "partner_emails",
        "role_ids",
    }

    for field_name in disabled_fields:

        if post_data.get(field_name):
            raise NotFound()

    message_type = post_data.get(
        "message_type",
        "comment",
    )

    if message_type != "comment":
        raise NotFound()

    subtype_xmlid = post_data.get(
        "subtype_xmlid"
    )

    if subtype_xmlid not in (
        None,
        False,
        "mail.mt_comment",
    ):
        raise NotFound()

    parent_id = post_data.get(
        "parent_id"
    )

    if parent_id is None or parent_id is False:
        parent_id = False

    else:
        parent_id = _task_thread_id(parent_id)

    return {
        "body": _task_message_text(
            post_data.get("body")
        ),
        "message_type": "comment",
        "subtype_xmlid": "mail.mt_comment",
        "parent_id": parent_id,
        "mention_partner_ids": post_data.get(
            "mention_partner_ids",
        ),
    }

class ProjectThreadController(ThreadController):

    @http.route()
    def mail_thread_messages(
        self,
        thread_model,
        thread_id,
        fetch_params=None,
        context=None,
    ):

        if thread_model == TASK_MODEL:

            task = _authorized_task_thread(
                thread_id,
                posting=False,
                context=context,
            )

            Messages = task.env[
                "mail.message"
            ]

            try:

                result = Messages._pc_fetch_task_history(
                    task.id,
                    fetch_params=fetch_params,
                )

            except AccessError:

                raise NotFound() from None

            messages = result.pop("messages")

            return {
                **result,
                "data": Store().add(
                    messages
                ).get_result(),
                "messages": messages.ids,
            }

        try:

            thread = self._get_thread_with_access(
                thread_model,
                thread_id,
                mode="read",
            )

        except (
            KeyError,
            TypeError,
            ValueError,
        ):

            raise NotFound() from None

        if not thread:
            raise NotFound()

        return super().mail_thread_messages(
            thread_model,
            thread_id,
            fetch_params=fetch_params,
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

    @http.route()
    def mail_message_post(
        self,
        thread_model,
        thread_id,
        post_data,
        context=None,
        **kwargs,
    ):

        if thread_model != TASK_MODEL:

            return super().mail_message_post(
                thread_model,
                thread_id,
                post_data,
                context=context,
                **kwargs,
            )

        task = _authorized_task_thread(
            thread_id,
            posting=True,
            context=context,
        )

        if set(kwargs) - {
            "canned_response_ids",
        }:
            raise NotFound()

        if kwargs.get("canned_response_ids"):
            raise NotFound()

        values = _task_message_post_values(
            post_data
        )

        try:

            message = task.message_post(
                **values
            )

        except AccessError:

            raise NotFound() from None

        return {
            "store_data": Store().add(
                message
            ).get_result(),
            "message_id": message.id,
        }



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


class ProjectMailWebclientController(
    WebclientController
):

    @http.route()
    def mail_data(
        self,
        fetch_params,
        context=None,
    ):

        return super().mail_data(
            fetch_params,
            context=context,
        )

    @http.route()
    def mail_action(
        self,
        fetch_params,
        context=None,
    ):

        return super().mail_action(
            fetch_params,
            context=context,
        )

    @classmethod
    def _process_request_for_all(
        cls,
        store,
        name,
        params,
    ):

        if (
            name != "mail.thread"
            or not isinstance(params, dict)
            or params.get("thread_model") != TASK_MODEL
        ):

            return super()._process_request_for_all(
                store,
                name,
                params,
            )

        task_id = _task_thread_id(
            params.get("thread_id")
        )

        request_list = params.get(
            "request_list",
            [],
        )

        allowed_requests = {
            "hasReadAccess",
            "hasWriteAccess",
            "canPostOnReadonly",
            "display_name",
        }

        if (
            not isinstance(request_list, list)
            or any(
                not isinstance(item, str)
                for item in request_list
            )
            or set(request_list) - allowed_requests
        ):

            raise NotFound()

        if params.get("access_params"):

            raise NotFound()

        values = {
            "model": TASK_MODEL,
            "id": task_id,
            "hasReadAccess": False,
            "hasWriteAccess": False,
            "canPostOnReadonly": False,
        }

        try:

            task = _authorized_task_thread(
                task_id,
                posting=False,
            )

        except NotFound:

            store.add_model_values(
                "mail.thread",
                values,
            )

            return

        capabilities = (
            task._pc_task_chatter_capabilities()
        )

        if capabilities["read"]:

            values.update({
                "hasReadAccess": True,
                "canPostOnReadonly":
                    capabilities["post"],
                "display_name":
                    task.display_name,
            })

        store.add_model_values(
            "mail.thread",
            values,
        )