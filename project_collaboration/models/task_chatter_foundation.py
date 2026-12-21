from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from .communication_security import (
    _DISCUSSION_POST_TOKEN,
    _TASK_POST_TOKEN,
)


TASK_MODEL = "project.task.item"


def _deny_task_chatter(env):

    raise AccessError(
        env._(
            "Task collaboration functionality "
            "is not enabled for this operation."
        )
    )


class ProjectTaskChatterFoundation(models.Model):

    _inherit = "project.task.item"

    def message_post(
        self,
        *,
        body="",
        message_type="comment",
        parent_id=False,
        subtype_xmlid=None,
        mention_partner_ids=None,
        **kwargs,
    ):

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        if message_type != "comment":

            raise AccessError(
                self.env._(
                    "Only task discussion comments "
                    "are supported."
                )
            )

        if subtype_xmlid not in (
            None,
            False,
            "mail.mt_comment",
        ):

            raise AccessError(
                self.env._(
                    "Unsupported task message subtype."
                )
            )

        if kwargs:

            raise AccessError(
                self.env._(
                    "Unsupported task message parameters."
                )
            )

        if not isinstance(body, str):

            raise AccessError(
                self.env._(
                    "Invalid task message content."
                )
            )

        text = str(body).strip()

        if mention_partner_ids is None:

            mention_partner_ids = []

        mentions = []

        if mention_partner_ids != []:

            mentions = task._pc_resolve_task_mentions(
                mention_partner_ids,
            )

        if mentions:

            mention_text = " ".join(
                "@" + mention["name"]
                for mention in mentions
            )

            text = mention_text + "\n" + text


        if not text or len(text) > 10000:

            raise AccessError(
                self.env._(
                    "A task message must contain "
                    "between 1 and 10000 characters."
                )
            )

        if (
            parent_id is not False
            and parent_id is not None
        ):

            if (
                type(parent_id) is not int
                or parent_id <= 0
            ):

                raise AccessError(
                    self.env._(
                        "Invalid task reply reference."
                    )
                )

            parent = task.env[
                "mail.message"
            ].sudo().browse(
                parent_id,
            ).exists()

            if (
                not parent
                or parent.model != TASK_MODEL
                or parent.res_id != task.id
                or parent.pc_workspace_id
                    != task.sudo().workspace_id
            ):

                raise AccessError(
                    self.env._(
                        "Replies must belong to "
                        "the same task discussion."
                    )
                )

            parent.sudo(False).check_access(
                "read",
            )

        grant = (
            _TASK_POST_TOKEN,
            task.env.uid,
            task.id,
        )

        posting_task = task.with_context({
            "allowed_company_ids":
                task.env.companies.ids,

            "_pc_task_post":
                grant,

            "_pc_task_mention_ids":
                tuple(
                    mention["id"]
                    for mention in mentions
                ),

            "mail_create_nosubscribe":
                True,

            "mail_post_autofollow":
                False,

            "mail_post_autofollow_author_skip":
                True,
        }).sudo()

        message = super(
            ProjectTaskChatterFoundation,
            posting_task,
        ).message_post(
            body=Markup("<p>%s</p>") % escape(text),
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            parent_id=parent_id or False,
        )

        message = message.with_env(
            task.env,
        )

        message.check_access("read")

        return message

    def message_notify(self, *args, **kwargs):

        _deny_task_chatter(self.env)

    def message_subscribe(self, *args, **kwargs):

        _deny_task_chatter(self.env)

    def message_unsubscribe(self, *args, **kwargs):

        _deny_task_chatter(self.env)

    def _message_subscribe(self, *args, **kwargs):

        _deny_task_chatter(self.env)

    def message_new(self, *args, **kwargs):

        _deny_task_chatter(self.env)

    def message_update(self, *args, **kwargs):

        _deny_task_chatter(self.env)

    def _message_get_suggested_recipients(
        self,
        *args,
        **kwargs,
    ):

        _deny_task_chatter(self.env)

    def _partner_find_from_emails_single(
        self,
        *args,
        **kwargs,
    ):

        _deny_task_chatter(self.env)

    def _notify_thread(
        self,
        message,
        msg_vals=False,
        **kwargs,
    ):

        return []

    @api.model
    def _get_thread_with_access(
        self,
        thread_id,
        *,
        mode="read",
        **kwargs,
    ):

        return self.browse()


class MailMessageTaskFoundation(models.Model):

    _inherit = "mail.message"

    pc_task_mention_data = fields.Json(
        string="Protected Task Mentions",
        default=lambda self: [],
        readonly=True,
        copy=False,
    )



    @api.model
    def _pc_workspace_for_thread(
        self,
        model_name,
        record_id,
    ):

        if model_name == TASK_MODEL:

            if (
                type(record_id) is not int
                or record_id <= 0
            ):

                return self.env[
                    "project.workspace"
                ].browse()

            task = self.env[
                TASK_MODEL
            ].sudo().browse(
                record_id,
            ).exists()

            return task.workspace_id

        return super()._pc_workspace_for_thread(
            model_name,
            record_id,
        )


    @api.model_create_multi
    def create(self, vals_list):

        metadata_field = "pc_task_mention_data"

        # -----------------------------------------
        # 1. Reject caller-controlled context
        #    defaults for protected mention metadata.
        # -----------------------------------------

        if "default_" + metadata_field in self.env.context:

            raise AccessError(
                self.env._(
                    "Task mention metadata cannot "
                    "be supplied through context defaults."
                )
            )

        defaults = self.default_get([
            "model",
            "res_id",
            "parent_id",
        ])

        effective_values = [
            {
                **defaults,
                **vals,
            }
            for vals in vals_list
        ]

        # -----------------------------------------
        # 2. Validate explicitly provided metadata.
        #
        # Task metadata is only ever generated
        # below, from the authorized posting grant.
        # Ordinary native mail may carry an empty
        # inherited value (e.g. mail.mail).
        # -----------------------------------------

        for incoming, effective in zip(
            vals_list,
            effective_values,
        ):

            if metadata_field not in incoming:
                continue

            value = incoming[metadata_field]

            is_empty_metadata = (
                value is False
                or value is None
                or (
                    type(value) is list
                    and not value
                )
            )

            if (
                effective.get("model") == TASK_MODEL
                or not is_empty_metadata
            ):

                raise AccessError(
                    self.env._(
                        "Task mention metadata must be "
                        "generated by the authorized "
                        "task posting operation."
                    )
                )

        # -----------------------------------------
        # 3. Identify protected task messages.
        # -----------------------------------------

        task_values = [
            vals
            for vals in effective_values
            if vals.get("model") == TASK_MODEL
        ]

        if not task_values:

            for vals in effective_values:

                if vals.get("parent_id"):

                    parent = self.sudo().browse(
                        vals["parent_id"],
                    ).exists()

                    if parent and parent.model == TASK_MODEL:

                        _deny_task_chatter(self.env)

            return super().create(vals_list)

        if len(task_values) != len(vals_list):

            raise AccessError(
                self.env._(
                    "Mixed task message creation "
                    "is not permitted."
                )
            )

        # -----------------------------------------
        # 4. Require the private posting grant.
        # -----------------------------------------

        grant = self.env.context.get(
            "_pc_task_post",
        )

        for vals in task_values:

            task_id = vals.get("res_id")

            if (
                type(task_id) is not int
                or task_id <= 0
            ):

                _deny_task_chatter(self.env)

            if not (
                self.env.su
                and isinstance(grant, tuple)
                and len(grant) == 3
                and grant[0] is _TASK_POST_TOKEN
                and grant[1] == self.env.uid
                and grant[2] == task_id
            ):

                raise AccessError(
                    self.env._(
                        "Use the authorized task "
                        "message posting operation."
                    )
                )

            task = self.env[
                TASK_MODEL
            ].sudo(False).browse(
                task_id,
            )

            task._pc_require_task_communication_access(
                posting=True,
            )

            if vals.get("author_id") != (
                self.env.user.partner_id.id
            ):

                raise AccessError(
                    self.env._(
                        "Invalid task message author."
                    )
                )

            if vals.get("author_guest_id"):

                _deny_task_chatter(self.env)

            if vals.get("message_type") != "comment":

                _deny_task_chatter(self.env)

            if vals.get("subtype_id") != (
                self.env.ref("mail.mt_comment").id
            ):

                _deny_task_chatter(self.env)

            if any(
                vals.get(field_name)
                for field_name in (
                    "attachment_ids",
                    "partner_ids",
                    "tracking_value_ids",
                    "outgoing_email_to",
                    "incoming_email_to",
                    "incoming_email_cc",
                )
            ):

                _deny_task_chatter(self.env)

        # -----------------------------------------
        # 5. Stamp mention metadata. The ids were
        #    validated by message_post and are only
        #    honoured together with the private grant.
        # -----------------------------------------

        mention_ids = self.env.context.get(
            "_pc_task_mention_ids",
            (),
        )

        if (
            not isinstance(mention_ids, tuple)
            or any(
                type(partner_id) is not int
                for partner_id in mention_ids
            )
        ):

            _deny_task_chatter(self.env)

        mention_data = []

        if mention_ids:

            partners = self.env[
                "res.partner"
            ].sudo().browse(
                list(mention_ids),
            ).exists()

            if len(partners) != len(mention_ids):

                _deny_task_chatter(self.env)

            names = {
                partner.id: partner.name or ""
                for partner in partners
            }

            mention_data = [
                {
                    "id": partner_id,
                    "name": names[partner_id],
                }
                for partner_id in mention_ids
            ]

        prepared = [
            {
                **vals,
                metadata_field: list(mention_data),
            }
            for vals in vals_list
        ]

        protected_messages = self.with_context(
            _pc_discussion_post=
                _DISCUSSION_POST_TOKEN,
        )

        return super(
            MailMessageTaskFoundation,
            protected_messages,
        ).create(prepared)
    def write(self, vals):

        if "pc_task_mention_data" in vals:

            raise AccessError(
                self.env._(
                    "Task mention metadata "
                    "cannot be modified."
                )
            )

        if vals.get("model") == TASK_MODEL:

            _deny_task_chatter(self.env)

        if self.sudo().filtered(
            lambda message:
                message.model == TASK_MODEL
        ):

            _deny_task_chatter(self.env)

        if vals.get("parent_id"):

            parent = self.sudo().browse(
                vals["parent_id"],
            ).exists()

            if parent and parent.model == TASK_MODEL:

                _deny_task_chatter(self.env)

        return super().write(vals)

    def unlink(self):

        if self.sudo().filtered(
            lambda message:
                message.model == TASK_MODEL
        ):

            _deny_task_chatter(self.env)

        return super().unlink()

    @api.model
    def _search(
        self,
        domain,
        *args,
        **kwargs,
    ):

        if (
            not self.env.su
            and not kwargs.get(
                "bypass_access",
                False,
            )
        ):

            Security = self.env[
                "project.communication.security"
            ]

            workspace_ids = (
                Security._accessible_workspace_ids()
            )

            Task = self.env[TASK_MODEL]

            tasks = Task.browse()

            if (
                workspace_ids
                and Task.browse().has_access("read")
            ):

                tasks = Task.search([
                    (
                        "workspace_id",
                        "in",
                        workspace_ids,
                    ),
                ])

            branches = [
                Domain(
                    "model",
                    "!=",
                    TASK_MODEL,
                ),
            ]

            for workspace, project_tasks in (
                tasks.sudo().grouped(
                    "workspace_id",
                ).items()
            ):

                branches.append(
                    Domain.AND([
                        Domain(
                            "model",
                            "=",
                            TASK_MODEL,
                        ),
                        Domain(
                            "pc_workspace_id",
                            "=",
                            workspace.id,
                        ),
                        Domain(
                            "res_id",
                            "in",
                            project_tasks.ids,
                        ),
                    ])
                )

            domain = (
                Domain(domain)
                & Domain.OR(branches)
            )

        return super()._search(
            domain,
            *args,
            **kwargs,
        )

    def _check_access(self, operation):

        result = super()._check_access(
            operation,
        )

        if self.env.su or not self:

            return result

        task_messages = self.sudo().filtered(
            lambda message:
                message.model == TASK_MODEL
        )

        forbidden = self.browse()

        for message in task_messages:

            task = self.env[
                TASK_MODEL
            ].browse(
                message.res_id,
            )

            try:

                if operation != "read":

                    _deny_task_chatter(self.env)

                task._pc_require_task_communication_access()

                if (
                    not message.pc_workspace_id
                    or message.pc_workspace_id
                        != task.sudo().workspace_id
                ):

                    _deny_task_chatter(self.env)

            except AccessError:

                forbidden |= self.browse(
                    message.id,
                )

        if not forbidden:

            return result

        if result:

            forbidden |= result[0]

        return (
            forbidden,
            lambda: AccessError(
                self.env._(
                    "Protected task message "
                    "access has been denied."
                )
            ),
        )

    @api.model
    def _get_with_access(
        self,
        message_id,
        mode="read",
        **kwargs,
    ):

        message = self.sudo().browse(
            message_id,
        ).exists()

        if message and message.model == TASK_MODEL:

            return self.browse()

        return super()._get_with_access(
            message_id,
            mode=mode,
            **kwargs,
        )

    @api.model
    def _message_fetch(
        self,
        domain,
        *,
        thread=None,
        **kwargs,
    ):

        if (
            thread is not None
            and thread._name == TASK_MODEL
        ):

            _deny_task_chatter(self.env)

        return super()._message_fetch(
            domain,
            thread=thread,
            **kwargs,
        )



    @api.model
    def _pc_fetch_task_history(
        self,
        task_id,
        fetch_params=None,
    ):

        Messages = self.sudo(False)
        error = Messages.env._(
            "The requested task discussion "
            "is not accessible."
        )

        if (
            type(task_id) is not int
            or task_id <= 0
            or task_id > 2147483647
        ):
            raise AccessError(error)

        task = Messages.env[
            TASK_MODEL
        ].browse(task_id)

        task._pc_require_task_communication_access(
            posting=False,
        )

        if fetch_params is None:
            fetch_params = {}

        if not isinstance(fetch_params, dict):
            raise AccessError(error)

        allowed_parameters = {
            "search_term",
            "is_notification",
            "before",
            "after",
            "around",
            "limit",
        }

        if set(fetch_params) - allowed_parameters:
            raise AccessError(error)

        params = dict(fetch_params)
        limit = params.get("limit", 30)

        if (
            type(limit) is not int
            or not 1 <= limit <= 100
        ):
            raise AccessError(error)
        params["limit"] = limit
        search_term = params.get("search_term")
        if search_term is not None:
            if (
                not isinstance(search_term, str)
                or len(search_term) > 256
            ):
                raise AccessError(error)

        notification_filter = params.get(
            "is_notification"
        )

        if (
            notification_filter is not None
            and type(notification_filter) is not bool
        ):
            raise AccessError(error)

        history_domain = Domain.AND([
            Domain("model", "=", TASK_MODEL),
            Domain("res_id", "=", task.id),
            Domain(
                "pc_workspace_id",
                "=",
                task.workspace_id.id,
            ),
        ])

        for parameter in (
            "before",
            "after",
            "around",
        ):

            cursor = params.get(parameter)
            if cursor is None or cursor is False:
                params.pop(parameter, None)
                continue
            if (
                type(cursor) is not int
                or cursor <= 0
                or cursor > 2147483647
            ):
                raise AccessError(error)
            cursor_exists = Messages.search_count(
                history_domain
                & Domain("id", "=", cursor)
            )
            if not cursor_exists:
                raise AccessError(error)
        result = super(
            MailMessageTaskFoundation,
            Messages,
        )._message_fetch(
            domain=history_domain,
            thread=task,
            **params,
        )

        messages = result["messages"]
        messages.check_access("read")
        result["reply_to"] = {}
        parent_ids = messages.mapped(
            "parent_id"
        ).ids

        if parent_ids:
            authorized_parents = Messages.search(
                history_domain
                & Domain(
                    "id",
                    "in",
                    parent_ids,
                )
            )
            authorized_parent_ids = set(
                authorized_parents.filtered(
                    lambda parent:
                        parent.has_access("read")
                ).ids
            )

            result["reply_to"] = {
                str(message.id):
                    message.parent_id.id
                for message in messages
                if message.parent_id.id
                    in authorized_parent_ids
            }

        result["task_attachments"] = Messages.env[
            "ir.attachment"
        ]._pc_history_files(
            task,
            messages,
        )


        result["task_mentions"] = {
            str(message.id):
                message.pc_task_mention_data
            for message in messages
            if message.pc_task_mention_data
        }

        return result


class MailFollowersTaskFoundation(models.Model):

    _inherit = "mail.followers"

    @api.model_create_multi
    def create(self, vals_list):

        defaults = self.default_get([
            "res_model",
        ])

        for vals in vals_list:

            effective = {
                **defaults,
                **vals,
            }

            if effective.get("res_model") == TASK_MODEL:

                _deny_task_chatter(self.env)

        return super().create(vals_list)

    def write(self, vals):

        if vals.get("res_model") == TASK_MODEL:

            _deny_task_chatter(self.env)

        if self.sudo().filtered(
            lambda follower:
                follower.res_model == TASK_MODEL
        ):

            _deny_task_chatter(self.env)

        return super().write(vals)


class MailActivityTaskFoundation(models.Model):

    _inherit = "mail.activity"

    @api.model
    def _pc_is_task_activity_target(self, vals):

        if vals.get("res_model") == TASK_MODEL:

            return True

        model_id = vals.get("res_model_id")

        if not model_id:

            return False

        target_model = self.env[
            "ir.model"
        ].sudo().browse(
            model_id,
        ).exists()

        return bool(
            target_model
            and target_model.model == TASK_MODEL
        )

    @api.model_create_multi
    def create(self, vals_list):

        defaults = self.default_get([
            "res_model",
            "res_model_id",
        ])

        for vals in vals_list:

            effective = {
                **defaults,
                **vals,
            }

            if self._pc_is_task_activity_target(
                effective,
            ):

                _deny_task_chatter(self.env)

        return super().create(vals_list)

    def write(self, vals):

        if self._pc_is_task_activity_target(vals):

            _deny_task_chatter(self.env)

        if self.sudo().filtered(
            lambda activity:
                activity.res_model == TASK_MODEL
        ):

            _deny_task_chatter(self.env)

        return super().write(vals)