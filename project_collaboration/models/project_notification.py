from odoo import api, fields, models

from odoo.exceptions import ValidationError


# ------------------------------------------------------
# Notification event definitions
# ------------------------------------------------------

EVENT_TYPES = [
    ("membership_invited", "Project Invitation"),
    ("membership_activated", "Membership Activated"),
    ("membership_suspended", "Membership Suspended"),
    ("membership_removed", "Membership Removed"),

    ("task_assigned", "Task Assigned"),
    ("task_reassigned", "Task Reassigned"),
    ("task_status_changed", "Task Status Changed"),
    ("task_completed", "Task Completed"),

    ("deadline_upcoming", "Upcoming Deadline"),
    ("deadline_overdue", "Overdue Task"),

    ("project_announcement", "Project Announcement"),

    ("task_mention", "Task Mention"),
    ("task_reply", "Task Reply"),

    ("activity_assigned", "Activity Assigned"),
]


EVENT_LABELS = dict(EVENT_TYPES)


MEMBERSHIP_STATES = {
    "membership_invited": "invited",
    "membership_activated": "active",
    "membership_suspended": "suspended",
    "membership_removed": "removed",
}


TASK_EVENTS = {
    "task_assigned",
    "task_reassigned",
    "task_status_changed",
    "task_completed",
    "deadline_upcoming",
    "deadline_overdue",
    "task_mention",
    "task_reply",
    "activity_assigned",
}


PREFERENCE_FIELDS = (
    "notify_task_updates",
    "notify_deadlines",
    "notify_mentions",
    "notify_announcements",
)


EVENT_PREFERENCES = {
    "task_assigned": "notify_task_updates",
    "task_reassigned": "notify_task_updates",
    "task_status_changed": "notify_task_updates",
    "task_completed": "notify_task_updates",
    "activity_assigned": "notify_task_updates",

    "deadline_upcoming": "notify_deadlines",
    "deadline_overdue": "notify_deadlines",

    "task_mention": "notify_mentions",
    "task_reply": "notify_mentions",

    "project_announcement": "notify_announcements",
}


# ------------------------------------------------------
# Private notification storage
# ------------------------------------------------------

class ProjectNotification(models.Model):

    _name = "project.notification"

    _description = "Protected Project Notification"

    _rec_name = "event_type"

    _order = "id desc"


    recipient_id = fields.Many2one(
        comodel_name="res.users",
        string="Recipient",
        required=True,
        index=True,
        readonly=True,
        ondelete="cascade",
    )


    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Project Workspace",
        required=True,
        index=True,
        readonly=True,
        ondelete="cascade",
    )


    task_id = fields.Many2one(
        comodel_name="project.task.item",
        string="Task",
        index=True,
        readonly=True,
        ondelete="cascade",
    )


    event_type = fields.Selection(
        selection=EVENT_TYPES,
        string="Notification Type",
        required=True,
        index=True,
        readonly=True,
    )


    event_key = fields.Char(
        string="Internal Event Key",
        required=True,
        readonly=True,
        copy=False,
        size=220,
    )


    token = fields.Char(
        string="Notification Token",
        required=True,
        readonly=True,
        copy=False,
        size=32,
    )


    read_at = fields.Datetime(
        string="Read At",
        readonly=True,
        index=True,
        copy=False,
    )


    _unique_recipient_event = models.Constraint(
        "UNIQUE(recipient_id, event_key)",
        "This notification event already exists "
        "for the recipient.",
    )


    _unique_notification_token = models.Constraint(
        "UNIQUE(token)",
        "The notification token must be unique.",
    )
    
    superseded = fields.Boolean(
        string="Superseded",
        default=False,
        readonly=True,
        copy=False,
        index=True,
    )


    @api.constrains(
        "event_type",
        "workspace_id",
        "task_id",
    )
    def _check_notification_target(self):

        for notification in self:

            if (
                notification.event_type in TASK_EVENTS
                and not notification.task_id
            ):

                raise ValidationError(
                    self.env._(
                        "A task notification requires "
                        "a valid task."
                    )
                )

            if (
                notification.event_type not in TASK_EVENTS
                and notification.task_id
            ):

                raise ValidationError(
                    self.env._(
                        "This notification type does not "
                        "support a task association."
                    )
                )

            if (
                notification.task_id
                and notification.task_id.workspace_id
                != notification.workspace_id
            ):

                raise ValidationError(
                    self.env._(
                        "The notification task must belong "
                        "to the notification project."
                    )
                )


# ------------------------------------------------------
# Individual notification preferences
# ------------------------------------------------------

class ProjectNotificationPreference(models.Model):

    _name = "project.notification.preference"

    _description = "Project Notification Preferences"

    _rec_name = "user_id"


    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        required=True,
        index=True,
        readonly=True,
        ondelete="cascade",
    )


    notify_task_updates = fields.Boolean(
        string="Task Updates",
        default=True,
    )


    notify_deadlines = fields.Boolean(
        string="Deadline Reminders",
        default=True,
    )


    notify_mentions = fields.Boolean(
        string="Mentions and Replies",
        default=True,
    )


    notify_announcements = fields.Boolean(
        string="Project Announcements",
        default=True,
    )


    _unique_user_preferences = models.Constraint(
        "UNIQUE(user_id)",
        "Only one notification preference record "
        "is allowed per user.",
    )