from uuid import uuid4

from markupsafe import escape

from odoo import api, models
from odoo.exceptions import AccessError


MEMBERSHIP_EVENTS = {
    "invited": "membership_invited",
    "active": "membership_activated",
    "suspended": "membership_suspended",
    "removed": "membership_removed",
}


class ProjectNotificationBusinessService(models.AbstractModel):

    _inherit = "project.notification.service"

    @api.model
    def _publish_business_event(
        self,
        event_type,
        workspace,
        recipients,
        *,
        source_key,
        task=None,
    ):

        if not self.env.su:
            raise AccessError(
                self.env._(
                    "Internal notification authority is required."
                )
            )

        if event_type in MEMBERSHIP_EVENTS.values():

            self.env[
                "project.security.guard"
            ]._acquire()

            previous = self.env[
                "project.notification"
            ].sudo().with_context({}).search([
                ("workspace_id", "=", workspace.id),
                ("recipient_id", "in", recipients.ids),
                (
                    "event_type",
                    "in",
                    list(MEMBERSHIP_EVENTS.values()),
                ),
                ("superseded", "=", False),
            ])

            previous.write({
                "superseded": True,
            })

        return self._emit(
            event_type,
            workspace,
            recipients,
            source_key=source_key,
            task=task,
        )


class ProjectMembershipNotificationEvents(models.Model):

    _inherit = "project.workspace.member"

    def _publish_membership_notification(
        self,
        source_key,
    ):

        self.ensure_one()

        if not self.env.su:
            raise AccessError(
                self.env._(
                    "Internal membership authority is required."
                )
            )

        event_type = MEMBERSHIP_EVENTS.get(
            self.state,
        )

        if not event_type:
            return 0

        return self.env[
            "project.notification.service"
        ].sudo()._publish_business_event(
            event_type,
            self.workspace_id,
            self.user_id,
            source_key=source_key,
        )

    @api.model_create_multi
    def create(self, vals_list):

        memberships = super().create(
            vals_list,
        )

        for membership in memberships.sudo():

            membership._publish_membership_notification(
                source_key=(
                    f"membership-create:{membership.id}"
                ),
            )

        return memberships

    def write(self, vals):

        if "state" not in vals:
            return super().write(vals)

        if not self.env.su:
            return super().write(vals)

        self.env[
            "project.security.guard"
        ]._acquire()

        previous_states = {
            membership.id: membership.state
            for membership in self
        }

        result = super().write(vals)

        for membership in self:

            if (
                previous_states[membership.id]
                == membership.state
            ):
                continue

            membership._publish_membership_notification(
                source_key=(
                    f"membership-change:{uuid4().hex}"
                ),
            )

        return result


class ProjectTaskNotificationEvents(models.Model):

    _inherit = "project.task.item"

    def _publish_task_notification(
        self,
        event_type,
        recipients,
        source_key,
    ):

        self.ensure_one()

        task = self.sudo()

        return task.env[
            "project.notification.service"
        ].sudo()._publish_business_event(
            event_type,
            task.workspace_id,
            recipients,
            source_key=source_key,
            task=task,
        )

    @api.model_create_multi
    def create(self, vals_list):

        tasks = super().create(vals_list)

        for task in tasks.sudo():

            if not task.assigned_user_ids:
                continue

            task._publish_task_notification(
                "task_assigned",
                task.assigned_user_ids,
                source_key=(
                    f"task-create:{task.id}"
                ),
            )

        return tasks

    def write(self, vals):

        if "assigned_user_ids" not in vals:
            return super().write(vals)

        self.check_access("write")

        self.env[
            "project.security.guard"
        ]._acquire()

        previous_assignees = {
            task.id: set(
                task.sudo().assigned_user_ids.ids
            )
            for task in self
        }

        result = super().write(vals)

        Users = self.env["res.users"].sudo()

        for task in self.sudo():

            old_ids = previous_assignees[
                task.id
            ]

            new_ids = set(
                task.assigned_user_ids.ids
            )

            if old_ids == new_ids:
                continue

            added_ids = new_ids - old_ids

            removed_ids = old_ids - new_ids

            if not old_ids:

                event_type = "task_assigned"

                recipient_ids = added_ids

            else:

                event_type = "task_reassigned"

                recipient_ids = (
                    added_ids | removed_ids
                )

            recipients = Users.browse(
                sorted(recipient_ids),
            )

            task._publish_task_notification(
                event_type,
                recipients,
                source_key=(
                    f"assignment-change:{uuid4().hex}"
                ),
            )

        return result

    def action_transition(self, target_state):

        self.ensure_one()

        self.check_access("write")

        self.env[
            "project.security.guard"
        ]._acquire()

        previous_state = self.state

        result = super().action_transition(
            target_state,
        )

        task = self.sudo()

        if previous_state == task.state:
            return result

        memberships = self.env[
            "project.workspace.member"
        ].sudo().search([
            (
                "workspace_id",
                "=",
                task.workspace_id.id,
            ),
            ("state", "=", "active"),
            ("role", "=", "manager"),
        ])

        recipients = (
            task.assigned_user_ids
            | memberships.user_id
        )

        # Do not notify users about workflow
        # changes they performed themselves.

        recipients -= self.env[
            "res.users"
        ].sudo().browse(self.env.uid)

        event_type = (
            "task_completed"
            if task.state == "completed"
            else "task_status_changed"
        )

        task._publish_task_notification(
            event_type,
            recipients,
            source_key=(
                f"workflow-change:{uuid4().hex}"
            ),
        )

        return result

    def message_post(self, **kwargs):

        message = super().message_post(
            **kwargs,
        )

        task = self.sudo()

        message_su = message.sudo()

        if (
            message_su.model != "project.task.item"
            or message_su.res_id != task.id
            or message_su.message_type != "comment"
        ):
            return message

        eligible_users = self.env[
            "project.communication.security"
        ].sudo()._eligible_users(
            task.workspace_id,
        )

        sender = self.env[
            "res.users"
        ].sudo().browse(self.env.uid)

        mention_partner_ids = {
            mention["id"]
            for mention in (
                message_su.pc_task_mention_data
                or []
            )
        }

        mentioned_users = eligible_users.filtered(
            lambda user: (
                user.partner_id.id
                in mention_partner_ids
            )
        ) - sender

        if mentioned_users:

            task._publish_task_notification(
                "task_mention",
                mentioned_users,
                source_key=(
                    f"message:{message.id}"
                ),
            )

        parent_id = kwargs.get("parent_id")

        if parent_id:

            parent = self.env[
                "mail.message"
            ].sudo().browse(
                parent_id,
            ).exists()

            if (
                parent
                and parent.model == "project.task.item"
                and parent.res_id == task.id
                and parent.pc_workspace_id
                    == task.workspace_id
            ):

                reply_recipients = (
                    eligible_users.filtered(
                        lambda user: (
                            user.partner_id
                            == parent.author_id
                        )
                    )
                    - sender
                    - mentioned_users
                )

                if reply_recipients:

                    task._publish_task_notification(
                        "task_reply",
                        reply_recipients,
                        source_key=(
                            f"message:{message.id}"
                        ),
                    )

        return message


class ProjectAnnouncementNotificationEvents(models.Model):

    _inherit = "project.workspace"

    def action_pc_announce(self, body):

        self.ensure_one()

        workspace = self.sudo(False)

        workspace.env[
            "project.security.guard"
        ]._acquire()

        workspace._check_project_manager_authority()

        workspace._check_task_project_open()

        workspace.env[
            "project.communication.security"
        ]._require_access(
            workspace,
            posting=True,
        )

        if not isinstance(body, str):
            raise AccessError(
                self.env._(
                    "Invalid announcement content."
                )
            )

        body = body.strip()

        if not body or len(body) > 10000:
            raise AccessError(
                self.env._(
                    "An announcement must contain "
                    "between 1 and 10000 characters."
                )
            )

        channel = workspace.env[
            "discuss.channel"
        ].sudo().search([
            ("workspace_id", "=", workspace.id),
        ], limit=1)

        if not channel:
            raise AccessError(
                self.env._(
                    "The project discussion is unavailable."
                )
            )

        channel = channel.with_env(
            workspace.env,
        )

        message = channel.message_post(
            body=escape(body),
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        eligible_users = workspace.env[
            "project.communication.security"
        ].sudo()._eligible_users(
            workspace,
        )

        recipients = (
            eligible_users
            - workspace.env["res.users"]
                .sudo().browse(workspace.env.uid)
        )

        workspace.env[
            "project.notification.service"
        ].sudo()._publish_business_event(
            "project_announcement",
            workspace.sudo(),
            recipients,
            source_key=(
                f"announcement:{message.id}"
            ),
        )

        return True