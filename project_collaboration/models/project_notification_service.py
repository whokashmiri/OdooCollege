from itertools import islice
from uuid import uuid4

from odoo import api, fields, models

from odoo.exceptions import (
    AccessError,
    MissingError,
    ValidationError,
)

from .project_notification import (
    EVENT_LABELS,
    EVENT_PREFERENCES,
    MEMBERSHIP_STATES,
    PREFERENCE_FIELDS,
    TASK_EVENTS,
)


TASK_MODEL = "project.task.item"


APPLICATION_GROUPS = (
    "project_collaboration.group_collaboration_platform_owner",
    "project_collaboration.group_collaboration_company_admin",
    "project_collaboration.group_collaboration_project_manager",
    "project_collaboration.group_collaboration_project_member",
    "project_collaboration.group_collaboration_client",
)


class ProjectNotificationService(models.AbstractModel):

    _name = "project.notification.service"

    _description = "Secure Project Notification Service"


    # ==================================================
    # SECTION 1
    # Caller authorization
    # ==================================================

    @api.model
    def _deny(self):

        raise AccessError(
            self.env._(
                "You are not authorized to access "
                "this notification operation."
            )
        )


    @api.model
    def _require_caller(self):

        service = self.sudo(False)

        caller = service.env.user

        if (
            not caller.active
            or caller.share
            or not caller.has_group("base.group_user")
        ):

            service._deny()

        if not any(
            caller.has_group(group)
            for group in APPLICATION_GROUPS
        ):

            service._deny()

        # Resolve and validate the caller's
        # selected company context.

        selected_companies = service.env.companies

        if not selected_companies:

            service._deny()

        return service


    # ==================================================
    # SECTION 2
    # Private storage access
    # ==================================================

    @api.model
    def _notification_storage(self):

        return self.env[
            "project.notification"
        ].sudo().with_context({})


    @api.model
    def _preference_storage(self):

        return self.env[
            "project.notification.preference"
        ].sudo().with_context({})


    # ==================================================
    # SECTION 3
    # Notification preferences
    # ==================================================

    @api.model
    def _get_preferences(self):

        preference = self._preference_storage().search([
            ("user_id", "=", self.env.uid),
        ], limit=1)

        return {
            field_name: (
                bool(preference[field_name])
                if preference
                else True
            )
            for field_name in PREFERENCE_FIELDS
        }


    @api.model
    def pc_get_preferences(self):

        service = self._require_caller()

        return service._get_preferences()


    @api.model
    def pc_set_preferences(self, values):

        service = self._require_caller()

        if not isinstance(values, dict):

            raise ValidationError(
                service.env._(
                    "Invalid notification preferences."
                )
            )

        if set(values) - set(PREFERENCE_FIELDS):

            raise ValidationError(
                service.env._(
                    "Unsupported notification preference."
                )
            )

        if any(
            type(value) is not bool
            for value in values.values()
        ):

            raise ValidationError(
                service.env._(
                    "Notification preferences must "
                    "be Boolean values."
                )
            )

        if not values:

            return service._get_preferences()

        service.env[
            "project.security.guard"
        ]._acquire()

        Preference = service._preference_storage()

        preference = Preference.search([
            ("user_id", "=", service.env.uid),
        ], limit=1)

        if preference:

            preference.write(values)

        else:

            Preference.create({
                "user_id": service.env.uid,
                **values,
            })

        return service._get_preferences()


    @api.model
    def _event_enabled(self, event_type):

        preference_field = EVENT_PREFERENCES.get(
            event_type,
        )

        # Account-access events are mandatory.

        if not preference_field:

            return True

        return self._get_preferences()[
            preference_field
        ]


    # ==================================================
    # SECTION 4
    # Current notification authorization
    # ==================================================

    @api.model
    def _target_visible(
        self,
        event_type,
        workspace,
        task=None,
    ):

        if event_type not in EVENT_LABELS:

            return False

        if not workspace:

            return False

        workspace = workspace.sudo().exists()

        if len(workspace) != 1:

            return False

        # Membership notifications are account-access
        # events, not permission to view project content.

        if event_type in MEMBERSHIP_STATES:

            if task:

                return False

            membership = self.env[
                "project.workspace.member"
            ].sudo().with_context({}).search([
                (
                    "workspace_id",
                    "=",
                    workspace.id,
                ),
                (
                    "user_id",
                    "=",
                    self.env.uid,
                ),
                (
                    "state",
                    "=",
                    MEMBERSHIP_STATES[event_type],
                ),
            ], limit=1)

            return bool(membership)

        # Other notifications require current access
        # to the underlying project and task.

        try:

            project = self.env[
                "project.workspace"
            ].browse(
                workspace.id,
            )

            security = self.env[
                "project.communication.security"
            ]

            security._require_access(project)

            project.check_access("read")

            if event_type in TASK_EVENTS:

                if not task:

                    return False

                target = task.sudo().exists()

                if len(target) != 1:

                    return False

                if (
                    target.workspace_id.id
                    != workspace.id
                ):

                    return False

                authorized_task = self.env[
                    TASK_MODEL
                ].browse(
                    target.id,
                )

                authorized_task._pc_require_task_communication_access()

            elif task:

                return False

            return True

        except (
            AccessError,
            MissingError,
            ValidationError,
        ):

            return False


    # ==================================================
    # SECTION 5
    # Internal notification creation
    # ==================================================

    @api.model
    def _emit(
        self,
        event_type,
        workspace,
        recipients,
        *,
        source_key,
        task=None,
    ):

        # This method is private and restricted to
        # trusted privileged business-event hooks.

        if not self.env.su:

            self._deny()

        if event_type not in EVENT_LABELS:

            raise ValidationError(
                self.env._(
                    "Unsupported notification event."
                )
            )

        if (
            getattr(workspace, "_name", None)
            != "project.workspace"
        ):

            raise ValidationError(
                self.env._(
                    "Invalid notification project."
                )
            )

        workspace = workspace.sudo().exists()

        workspace.ensure_one()

        if (
            getattr(recipients, "_name", None)
            != "res.users"
        ):

            raise ValidationError(
                self.env._(
                    "Invalid notification recipients."
                )
            )

        if (
            type(source_key) is not str
            or not source_key.strip()
            or len(source_key) > 128
        ):

            raise ValidationError(
                self.env._(
                    "A valid notification source key "
                    "is required."
                )
            )

        if task:

            if getattr(task, "_name", None) != TASK_MODEL:

                raise ValidationError(
                    self.env._(
                        "Invalid notification task."
                    )
                )

            task = task.sudo().exists()

            task.ensure_one()

            if task.workspace_id != workspace:

                raise ValidationError(
                    self.env._(
                        "Task and project do not match."
                    )
                )

        if bool(task) != (event_type in TASK_EVENTS):

            raise ValidationError(
                self.env._(
                    "Invalid notification event target."
                )
            )

        event_key = (
            f"{event_type}:"
            f"{workspace.id}:"
            f"{task.id if task else 0}:"
            f"{source_key}"
        )

        # Serialize notification creation using
        # the existing project security guard.

        self.env[
            "project.security.guard"
        ]._acquire()

        Notification = self._notification_storage()

        created = 0

        for recipient in recipients.sudo().exists():

            if not recipient.active or recipient.share:

                continue

            if event_type in MEMBERSHIP_STATES:

                company_ids = recipient.company_ids.ids

            else:

                if (
                    workspace.company_id
                    not in recipient.company_ids
                ):

                    continue

                company_ids = [
                    workspace.company_id.id,
                ]

            recipient_service = self.with_user(
                recipient,
            ).sudo(False).with_context({
                "allowed_company_ids": company_ids,
            })

            try:

                recipient_service = (
                    recipient_service._require_caller()
                )

            except AccessError:

                continue

            # Validate authorization as the intended
            # recipient, not as the event producer.

            if not recipient_service._target_visible(
                event_type,
                workspace,
                task,
            ):

                continue

            if not recipient_service._event_enabled(
                event_type,
            ):

                continue

            existing = Notification.search([
                ("recipient_id", "=", recipient.id),
                ("event_key", "=", event_key),
            ], limit=1)

            if existing:

                continue

            Notification.create({
                "recipient_id": recipient.id,

                "workspace_id": workspace.id,

                "task_id": (
                    task.id if task else False
                ),

                "event_type": event_type,

                "event_key": event_key,

                "token": uuid4().hex,

                "read_at": False,
            })

            created += 1

        return created


    # ==================================================
    # SECTION 6
    # Authorized notification record retrieval
    # ==================================================

    @api.model
    def _is_visible(self, notification):
        
        if notification.superseded:
            return False

        if not notification:

            return False

        if notification.recipient_id.id != self.env.uid:

            return False

        return self._target_visible(
            notification.event_type,
            notification.workspace_id,
            notification.task_id,
        )


    @api.model
    def _get_visible_notification(self, token):

        if (
            type(token) is not str
            or len(token) != 32
            or any(
                character not in "0123456789abcdef"
                for character in token
            )
        ):

            self._deny()

        notification = self._notification_storage().search([
            ("recipient_id", "=", self.env.uid),
            ("token", "=", token),
        ], limit=1)

        if not self._is_visible(notification):

            self._deny()

        return notification


    @api.model
    def _iter_visible(
        self,
        *,
        before_id=None,
        unread_only=False,
    ):

        Notification = self._notification_storage()

        workspace_ids = self.env[
            "project.communication.security"
        ]._accessible_workspace_ids()

        domain = [
            ("recipient_id", "=", self.env.uid),

            "|",

            (
                "event_type",
                "in",
                list(MEMBERSHIP_STATES),
            ),

            (
                "workspace_id",
                "in",
                workspace_ids,
            ),
            ("superseded", "=", False),
        ]

        if unread_only:

            domain.append(
                ("read_at", "=", False)
            )

        position = before_id

        visibility_cache = {}

        while True:

            batch_domain = list(domain)

            if position is not None:

                batch_domain.append(
                    ("id", "<", position)
                )

            records = Notification.search(
                batch_domain,
                order="id desc",
                limit=100,
            )

            if not records:

                break

            for notification in records:

                cache_key = (
                    (
                        notification.event_type
                        if notification.event_type
                        in MEMBERSHIP_STATES
                        else "protected_content"
                    ),
                    notification.workspace_id.id,
                    notification.task_id.id,
                )

                if cache_key not in visibility_cache:

                    visibility_cache[cache_key] = (
                        self._is_visible(notification)
                    )

                if visibility_cache[cache_key]:

                    yield notification

            position = records[-1].id

            if len(records) < 100:

                break


    # ==================================================
    # SECTION 7
    # Safe notification serialization
    # ==================================================

    @api.model
    def _serialize(self, notification):

        data = {
            "token": notification.token,

            "event_type": notification.event_type,

            "title": EVENT_LABELS[
                notification.event_type
            ],

            "is_read": bool(
                notification.read_at
            ),

            "created_at": fields.Datetime.to_string(
                notification.create_date,
            ),

            "read_at": (
                fields.Datetime.to_string(
                    notification.read_at,
                )
                if notification.read_at
                else False
            ),

            "target": None,
        }

        if notification.event_type in MEMBERSHIP_STATES:

            # Do not disclose project or task identifiers,
            # names or membership change reasons.

            return data

        workspace = self.env[
            "project.workspace"
        ].browse(
            notification.workspace_id.id,
        )

        data["project_name"] = workspace.display_name

        if notification.task_id:

            task = self.env[
                TASK_MODEL
            ].browse(
                notification.task_id.id,
            )

            data["task_name"] = task.display_name

            data["target"] = {
                "model": TASK_MODEL,
            }

        else:

            data["target"] = {
                "model": "project.workspace",
            }

        return data


    # ==================================================
    # SECTION 8
    # Public notification inbox API
    # ==================================================

    @api.model
    def pc_list_notifications(
        self,
        limit=50,
        cursor=None,
        unread_only=False,
    ):

        service = self._require_caller()

        if (
            type(limit) is not int
            or not 1 <= limit <= 100
        ):

            raise ValidationError(
                service.env._(
                    "Notification limit must be "
                    "between 1 and 100."
                )
            )

        if type(unread_only) is not bool:

            raise ValidationError(
                service.env._(
                    "Invalid unread notification filter."
                )
            )

        before_id = None

        if cursor is not None:

            before_id = service._get_visible_notification(
                cursor,
            ).id

        records = list(
            islice(
                service._iter_visible(
                    before_id=before_id,
                    unread_only=unread_only,
                ),
                limit + 1,
            )
        )

        has_more = len(records) > limit

        records = records[:limit]

        return {
            "items": [
                service._serialize(notification)
                for notification in records
            ],

            "next_cursor": (
                records[-1].token
                if has_more
                else False
            ),
        }


    @api.model
    def pc_get_unread_count(self):

        service = self._require_caller()

        return sum(
            1
            for notification
            in service._iter_visible(
                unread_only=True,
            )
        )


    @api.model
    def pc_mark_read(self, token):

        service = self._require_caller()

        service.env[
            "project.security.guard"
        ]._acquire()

        notification = service._get_visible_notification(
            token,
        )

        if not notification.read_at:

            notification.write({
                "read_at": fields.Datetime.now(),
            })

        return True


    @api.model
    def pc_open_notification(self, token):

        service = self._require_caller()

        service.env[
            "project.security.guard"
        ]._acquire()

        notification = service._get_visible_notification(
            token,
        )

        if not notification.read_at:

            notification.write({
                "read_at": fields.Datetime.now(),
            })

        # Generic membership events do not grant
        # access or provide a project navigation link.

        if notification.event_type in MEMBERSHIP_STATES:

            return False

        if notification.task_id:

            res_model = TASK_MODEL

            res_id = notification.task_id.id

            action_name = service.env._("Project Task")

        else:

            res_model = "project.workspace"

            res_id = notification.workspace_id.id

            action_name = service.env._(
                "Project Workspace"
            )

        return {
            "type": "ir.actions.act_window",

            "name": action_name,

            "res_model": res_model,

            "res_id": res_id,

            "view_mode": "form",

            "views": [
                (False, "form"),
            ],

            "target": "current",
        }
        
    
    
    @api.model
    def pc_get_navigation_state(self):

        try:

            unread_count = (
                self.pc_get_unread_count()
            )

        except AccessError:

            return {
                "available": False,
                "unread_count": 0,
            }

        return {
            "available": True,
            "unread_count": unread_count,
        }