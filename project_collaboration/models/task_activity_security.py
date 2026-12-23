from uuid import uuid4
from datetime import date

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain
from odoo.tools import html2plaintext


TASK_MODEL = "project.task.item"

_ACTIVITY_SUBSCRIBE_TOKEN = object()

PROTECTED_FIELDS = {
    "pc_workspace_id",
    "pc_lifecycle_state",
    "pc_activity_actor_id",
}


def _deny(env):

    raise AccessError(
        env._("Unauthorized project task activity operation.")
    )


def _valid_id(value):

    return (
        type(value) is int
        and 0 < value <= 2147483647
    )


def _validate_text(env, value, maximum, required=False):

    if not isinstance(value, str):
        _deny(env)

    value = value.strip()

    if (
        len(value) > maximum
        or (required and not value)
    ):

        raise ValidationError(
            env._("Invalid activity text.")
        )

    return value


def _validate_deadline(env, value):

    if not isinstance(value, str):
        _deny(env)

    try:

        result = date.fromisoformat(value)

    except ValueError:

        raise ValidationError(
            env._("Use a valid YYYY-MM-DD activity deadline.")
        ) from None

    if result.isoformat() != value:
        _deny(env)

    return result


# =====================================================
# NATIVE ACTIVITY PROTECTION
# =====================================================

class MailActivityTaskSecurity(models.Model):

    _inherit = "mail.activity"

    pc_workspace_id = fields.Many2one(
        "project.workspace",
        string="Protected Project",
        readonly=True,
        copy=False,
        index=True,
        ondelete="restrict",
    )

    pc_lifecycle_state = fields.Selection(
        [
            ("pending", "Pending"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        string="Protected Activity Status",
        readonly=True,
        copy=False,
        index=True,
    )

    pc_activity_actor_id = fields.Many2one(
        "res.users",
        string="Activity Closed By",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    @api.model
    def _pc_is_task_target(self, values):

        if values.get("res_model") == TASK_MODEL:
            return True

        model_id = values.get("res_model_id")

        if not _valid_id(model_id):
            return False

        model = self.env["ir.model"].sudo().browse(
            model_id
        ).exists()

        return bool(
            model and model.model == TASK_MODEL
        )

    def _pc_protected(self):

        return self.sudo().filtered(
            lambda activity:
                activity.res_model == TASK_MODEL
                or bool(activity.pc_workspace_id)
        )

    @api.model_create_multi
    def create(self, vals_list):

        for field_name in PROTECTED_FIELDS:

            if "default_" + field_name in self.env.context:
                _deny(self.env)

        defaults = self.default_get([
            "res_model",
            "res_model_id",
            *PROTECTED_FIELDS,
        ])

        for vals in vals_list:

            effective = {
                **defaults,
                **vals,
            }

            if self._pc_is_task_target(effective):
                _deny(self.env)

            if any(
                effective.get(name)
                for name in PROTECTED_FIELDS
            ):
                _deny(self.env)

        return super().create(vals_list)

    def write(self, vals):

        if self._pc_protected():
            _deny(self.env)

        if self._pc_is_task_target(vals):
            _deny(self.env)

        if PROTECTED_FIELDS.intersection(vals):
            _deny(self.env)

        return super().write(vals)

    def unlink(self):

        if self._pc_protected():
            _deny(self.env)

        return super().unlink()

    @api.model
    def _search(self, domain, *args, **kwargs):

        if not self.env.su:

            domain = (
                Domain(domain)
                & Domain("res_model", "!=", TASK_MODEL)
                & Domain("pc_workspace_id", "=", False)
            )

        return super()._search(
            domain,
            *args,
            **kwargs,
        )

    def _check_access(self, operation):

        result = super()._check_access(operation)

        if self.env.su or not self:
            return result

        protected = self._pc_protected()

        if not protected:
            return result

        forbidden = self.browse(protected.ids)

        if result:
            forbidden |= result[0]

        return (
            forbidden,
            lambda: AccessError(
                self.env._(
                    "Use the authorized task activity interface."
                )
            ),
        )

    def action_notify(self):

        if self._pc_protected():
            _deny(self.env)

        return super().action_notify()

    def _action_done(
        self,
        feedback=False,
        attachment_ids=None,
    ):

        if self._pc_protected():
            _deny(self.env)

        return super()._action_done(
            feedback=feedback,
            attachment_ids=attachment_ids,
        )

    @api.model
    def _pc_native_context(self, task, assigned_user):

        task.ensure_one()

        return {
            "allowed_company_ids": [
                task.sudo().workspace_id.company_id.id,
            ],

            # Suppress native assignment messages.
            "mail_activity_quick_update": True,

            # Authorize only the expected native
            # follower callback, which becomes a no-op.
            "_pc_activity_subscribe": (
                _ACTIVITY_SUBSCRIBE_TOKEN,
                self.env.uid,
                task.id,
                assigned_user.sudo().partner_id.id,
            ),
        }

    @api.model
    def _pc_native_create(self, task, assigned_user, values):

        scoped = self.with_context(
            self._pc_native_context(
                task,
                assigned_user,
            )
        ).sudo()

        return super(
            MailActivityTaskSecurity,
            scoped,
        ).create([values])

    def _pc_native_write(self, values):

        self.ensure_one()

        activity = self.sudo()

        if (
            activity.res_model != TASK_MODEL
            or not activity.pc_workspace_id
        ):
            _deny(self.env)

        task = self.env[TASK_MODEL].sudo().browse(
            activity.res_id
        ).exists()

        if (
            not task
            or task.workspace_id != activity.pc_workspace_id
        ):
            _deny(self.env)

        assigned_user = self.env["res.users"].sudo().browse(
            values.get("user_id", activity.user_id.id)
        )

        scoped = activity.with_context(
            self._pc_native_context(
                task,
                assigned_user,
            )
        )

        return super(
            MailActivityTaskSecurity,
            scoped,
        ).write(values)


# =====================================================
# CONTROLLED TASK ACTIVITY OPERATIONS
# =====================================================

class ProjectTaskActivitySecurity(models.Model):

    _inherit = TASK_MODEL

    def _pc_activity_is_manager(self):

        self.ensure_one()

        return bool(
            self.env["project.workspace.member"].sudo().search_count([
                ("workspace_id", "=", self.sudo().workspace_id.id),
                ("user_id", "=", self.env.uid),
                ("state", "=", "active"),
                ("role", "=", "manager"),
            ])
        )

    def _pc_activity_assignee(self, user_id):

        self.ensure_one()

        if not _valid_id(user_id):
            _deny(self.env)

        if (
            user_id != self.env.uid
            and not self._pc_activity_is_manager()
        ):
            _deny(self.env)

        workspace = self.sudo().workspace_id

        eligible = self.env[
            "project.communication.security"
        ]._eligible_users(workspace)

        if user_id not in eligible.ids:
            _deny(self.env)

        user = eligible.browse(user_id)

        # Assignment is not itself authorization.
        # Confirm that the recipient can access this task.

        recipient_task = self.with_user(user).with_context(
            allowed_company_ids=[workspace.company_id.id],
        )

        recipient_task._pc_require_task_communication_access()

        return user

    def _pc_get_activity(self, activity_id):

        self.ensure_one()

        if not _valid_id(activity_id):
            _deny(self.env)

        activity = self.env["mail.activity"].sudo().browse(
            activity_id
        ).exists()

        if (
            not activity
            or activity.res_model != TASK_MODEL
            or activity.res_id != self.id
            or activity.pc_workspace_id != self.sudo().workspace_id
            or activity.pc_lifecycle_state != "pending"
            or not activity.active
        ):
            _deny(self.env)

        return activity

    def _pc_require_activity_management(self, activity):

        if (
            activity.user_id.id != self.env.uid
            and not self._pc_activity_is_manager()
        ):
            _deny(self.env)

    def pc_schedule_activity(
        self,
        assigned_user_id,
        summary,
        date_deadline,
        note="",
    ):

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        user = task._pc_activity_assignee(
            assigned_user_id
        )

        summary = _validate_text(
            task.env,
            summary,
            200,
            required=True,
        )

        note = _validate_text(
            task.env,
            note,
            4000,
        )

        deadline = _validate_deadline(
            task.env,
            date_deadline,
        )

        activity_type = task.env.ref(
            "mail.mail_activity_data_todo",
            raise_if_not_found=False,
        )

        if (
            not activity_type
            or not activity_type.active
            or activity_type.res_model not in (False, TASK_MODEL)
        ):
            _deny(task.env)

        activity = task.env["mail.activity"]._pc_native_create(
            task,
            user,
            {
                "res_model_id": task.env["ir.model"]._get(
                    TASK_MODEL
                ).id,

                "res_id": task.id,

                "activity_type_id": activity_type.id,

                "user_id": user.id,

                "summary": summary,

                "note": Markup("<p>%s</p>") % escape(note),

                "date_deadline": deadline,

                "automated": False,

                "pc_workspace_id": task.sudo().workspace_id.id,

                "pc_lifecycle_state": "pending",
            },
        )
        
        task._publish_task_notification(
            "activity_assigned",
            activity.sudo().user_id,
            source_key=(
                f"activity-create:{activity.id}"
            )
        )

        return activity.id

    def pc_list_activities(self):

        task = self.sudo(False)

        task._pc_require_task_communication_access()

        activities = task.env["mail.activity"].sudo().with_context(
            active_test=False,
        ).search(
            [
                ("res_model", "=", TASK_MODEL),
                ("res_id", "=", task.id),
                ("pc_workspace_id", "=", task.workspace_id.id),
            ],
            order="id desc",
            limit=100,
        )

        return [
            {
                "id": activity.id,
                "summary": activity.summary,
                "note": html2plaintext(activity.note or ""),
                "assigned_user_id": activity.user_id.id,
                "assigned_user_name": activity.user_id.name,
                "date_deadline": fields.Date.to_string(
                    activity.date_deadline
                ),
                "status": activity.pc_lifecycle_state,
                "feedback": html2plaintext(
                    activity.feedback or ""
                ),
            }
            for activity in activities
        ]

    def pc_change_activity(
        self,
        activity_id,
        date_deadline,
        assigned_user_id=None,
    ):

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        activity = task._pc_get_activity(activity_id)

        task._pc_require_activity_management(activity)
        
        previous_user_id = activity.user_id.id

        values = {
            "date_deadline": _validate_deadline(
                task.env,
                date_deadline,
            ),
        }

        if assigned_user_id is not None:

            if not task._pc_activity_is_manager():
                _deny(task.env)

            user = task._pc_activity_assignee(
                assigned_user_id
            )

            values["user_id"] = user.id

        else:

            eligible = task.env[
                "project.communication.security"
            ]._eligible_users(task.sudo().workspace_id)

            if activity.user_id.id not in eligible.ids:
                _deny(task.env)

        result = activity._pc_native_write(values)
        
        if activity.user_id.id != previous_user_id:
            
            task._publish_task_notification(
                "activity_assigned",
                activity.user_id,
                source_key=(
                    f"activity-reassigned:"
                    f"{activity.id}:{uuid4().hex}"
                ),
            )
            
        return result

    def pc_complete_activity(
        self,
        activity_id,
        feedback="",
    ):

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        activity = task._pc_get_activity(activity_id)

        # Only the actual assignee completes the activity.
        if activity.user_id.id != task.env.uid:
            _deny(task.env)

        feedback = _validate_text(
            task.env,
            feedback,
            2000,
        )

        activity._pc_native_write({
            "active": False,
            "pc_lifecycle_state": "completed",
            "pc_activity_actor_id": task.env.uid,
            "feedback": feedback,
        })

        # Reuse our authorized task posting operation,
        # rather than native unrestricted activity messages.

        task.message_post(
            body=(
                "Activity completed: "
                + activity.summary
                + ("\n" + feedback if feedback else "")
            ),
        )

        return True

    def pc_cancel_activity(
        self,
        activity_id,
        reason,
    ):

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        activity = task._pc_get_activity(activity_id)

        task._pc_require_activity_management(activity)

        reason = _validate_text(
            task.env,
            reason,
            2000,
            required=True,
        )

        activity._pc_native_write({
            "active": False,
            "pc_lifecycle_state": "cancelled",
            "pc_activity_actor_id": task.env.uid,
            "feedback": reason,
        })

        return True

    def message_subscribe(
        self,
        partner_ids=None,
        subtype_ids=None,
    ):

        grant = self.env.context.get(
            "_pc_activity_subscribe"
        )

        if (
            self.env.su
            and isinstance(grant, tuple)
            and len(grant) == 4
            and grant[0] is _ACTIVITY_SUBSCRIBE_TOKEN
            and grant[1] == self.env.uid
            and self.ids == [grant[2]]
            and partner_ids == [grant[3]]
            and not subtype_ids
        ):

            # Native activity creation expects a follower
            # subscription callback. Our protected tasks
            # do not create followers through this path.

            return None

        return super().message_subscribe(
            partner_ids=partner_ids,
            subtype_ids=subtype_ids,
        )

    def activity_schedule(self, *args, **kwargs):

        _deny(self.env)

    def activity_feedback(self, *args, **kwargs):

        _deny(self.env)

    def activity_reschedule(self, *args, **kwargs):

        _deny(self.env)

    def activity_unlink(self, *args, **kwargs):

        _deny(self.env)

    def action_transition(self, *args, **kwargs):

        result = super().action_transition(
            *args,
            **kwargs,
        )

        terminal_tasks = self.sudo().filtered(
            lambda task:
                task.state in ("completed", "cancelled")
        )

        if terminal_tasks:

            activities = self.env[
                "mail.activity"
            ].sudo().search([
                ("res_model", "=", TASK_MODEL),
                ("res_id", "in", terminal_tasks.ids),
                ("active", "=", True),
                ("pc_lifecycle_state", "=", "pending"),
            ])

            for activity in activities:

                activity._pc_native_write({
                    "active": False,
                    "pc_lifecycle_state": "cancelled",
                    "pc_activity_actor_id": self.env.uid,
                    "feedback": "The related task was closed.",
                })

        return result


    def pc_activity_panel(self):
        task = self.sudo(False)

        task._pc_require_task_communication_access()

        activities = task.pc_list_activities()

        can_post = True

        try:
            task._pc_require_task_communication_access(
                posting=True,
            )
        except AccessError:
            can_post = False

        is_manager = (
            can_post
            and task._pc_activity_is_manager()
        )

        current_user_id = task.env.uid

        candidates = []

        if can_post:
            workspace = task.sudo().workspace_id

            security = task.env[
                "project.communication.security"
            ]

            eligible_users = security._eligible_users(
                workspace,
            )

            if not is_manager:
                eligible_users = eligible_users.filtered(
                    lambda user: user.id == current_user_id
                )

            for candidate in eligible_users:

                candidate_task = task.with_user(
                    candidate
                ).with_context(
                    allowed_company_ids=[
                        workspace.company_id.id,
                    ],
                )

                try:
                    candidate_task._pc_require_task_communication_access()

                except AccessError:
                    continue

                candidates.append({
                    "id": candidate.id,
                    "name": candidate.name,
                })

        for activity in activities:

            is_pending = (
                activity["status"] == "pending"
            )

            is_assignee = (
                activity["assigned_user_id"]
                == current_user_id
            )

            activity["can_manage"] = bool(
                can_post
                and is_pending
                and (is_manager or is_assignee)
            )

            activity["can_complete"] = bool(
                can_post
                and is_pending
                and is_assignee
            )

            activity["can_reassign"] = bool(
                can_post
                and is_pending
                and is_manager
            )

        return {
            "activities": activities,
            "assignees": sorted(
                candidates,
                key=lambda candidate: candidate["name"],
            ),
            "can_post": can_post,
            "is_manager": bool(is_manager),
            "current_user_id": current_user_id,
            "today": fields.Date.to_string(
                fields.Date.context_today(task),
            ),
        }

# =====================================================
# MEMBERSHIP REVOCATION
# =====================================================

class ProjectWorkspaceMemberActivitySecurity(models.Model):

    _inherit = "project.workspace.member"

    def write(self, vals):

        review_required = bool(
            {"state", "role"}.intersection(vals)
        )

        result = super().write(vals)

        if not review_required:
            return result

        Security = self.env[
            "project.communication.security"
        ]

        Activity = self.env["mail.activity"].sudo()

        for workspace in self.sudo().workspace_id:

            eligible_users = Security._eligible_users(
                workspace
            )

            activities = Activity.search([
                ("res_model", "=", TASK_MODEL),
                ("pc_workspace_id", "=", workspace.id),
                ("active", "=", True),
                ("pc_lifecycle_state", "=", "pending"),
                ("user_id", "not in", eligible_users.ids),
            ])

            for activity in activities:

                activity._pc_native_write({
                    "active": False,
                    "pc_lifecycle_state": "cancelled",
                    "pc_activity_actor_id": self.env.uid,
                    "feedback": (
                        "Activity assignment eligibility "
                        "was revoked."
                    ),
                })

        return result
    
    
    
class ResUsersTaskActivitySecurity(models.Model):

    _inherit = "res.users"

    def _bus_send(self, *args, **kwargs):

        notification_type = (
            args[0]
            if args
            else kwargs.get("notification_type")
        )

        grant = self.env.context.get(
            "_pc_activity_subscribe"
        )

        protected_activity_operation = (
            self.env.su
            and isinstance(grant, tuple)
            and len(grant) == 4
            and grant[0] is _ACTIVITY_SUBSCRIBE_TOKEN
        )

        if (
            protected_activity_operation
            and notification_type == "mail.activity/updated"
        ):
            return None

        return super()._bus_send(
            *args,
            **kwargs,
        )
        
        
        
class IrAttachmentTaskActivityBoundary(models.Model):

    _inherit = "ir.attachment"

    @api.model
    def _pc_check_activity_attachment_target(
        self,
        res_model,
        res_id,
    ):

        if res_model != "mail.activity" or not res_id:
            return

        activity = self.env[
            "mail.activity"
        ].sudo().with_context(
            active_test=False,
        ).browse(
            int(res_id),
        ).exists()

        if (
            not activity
            or activity.res_model == TASK_MODEL
            or activity.pc_workspace_id
        ):

            raise AccessError(
                self.env._(
                    "Attachments cannot be linked to "
                    "protected task activities. "
                    "Use the protected task attachment "
                    "operation instead."
                )
            )


    @api.model_create_multi
    def create(self, vals_list):

        defaults = self.default_get([
            "res_model",
            "res_id",
        ])

        for vals in vals_list:

            effective = {
                **defaults,
                **vals,
            }

            self._pc_check_activity_attachment_target(
                effective.get("res_model"),
                effective.get("res_id"),
            )

        return super().create(vals_list)


    def write(self, vals):

        for attachment in self.sudo():

            # Protect the existing attachment target.

            self._pc_check_activity_attachment_target(
                attachment.res_model,
                attachment.res_id,
            )

            # Protect the proposed attachment target.

            self._pc_check_activity_attachment_target(
                vals.get(
                    "res_model",
                    attachment.res_model,
                ),
                vals.get(
                    "res_id",
                    attachment.res_id,
                ),
            )

        return super().write(vals)