from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import (
    AccessError,
    ValidationError,
)


DEADLINE_CURSOR_KEY = (
    "project_collaboration."
    "notification_deadline_cursor"
)


class ProjectNotificationDeadlineService(
    models.AbstractModel
):

    _inherit = "project.notification.service"

    @api.model
    def _deadline_candidate_domain(self, now):

        return [
            (
                "state",
                "not in",
                ["completed", "cancelled"],
            ),
            ("deadline", "!=", False),
            (
                "deadline",
                "<=",
                now + timedelta(days=7),
            ),
            ("assigned_user_ids", "!=", False),
            ("workspace_id.active", "=", True),
            (
                "workspace_id.state",
                "not in",
                ["completed", "cancelled"],
            ),
            (
                "workspace_id.company_id.active",
                "=",
                True,
            ),
            (
                "workspace_id.company_id."
                "collaboration_enabled",
                "=",
                True,
            ),
        ]

    @api.model
    def _generate_deadline_notifications(
        self,
        tasks,
        *,
        now,
    ):

        if not self.env.su:

            raise AccessError(
                self.env._(
                    "Internal deadline reminder "
                    "authority is required."
                )
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        candidates = tasks.sudo().filtered_domain(
            self._deadline_candidate_domain(now)
        )

        created_count = 0

        for task in candidates:

            try:

                task._check_open_ancestors()

            except ValidationError:

                continue

            if task.deadline < now:

                event_type = "deadline_overdue"

            else:

                event_type = "deadline_upcoming"

            deadline_key = (
                fields.Datetime.to_string(
                    task.deadline,
                )
            )

            created_count += (
                self._publish_business_event(
                    event_type,
                    task.workspace_id,
                    task.assigned_user_ids,
                    source_key=(
                        f"deadline:{deadline_key}"
                    ),
                    task=task,
                )
            )

        return created_count

    @api.model
    def _cron_generate_deadline_notifications(
        self,
    ):

        if not self.env.su:

            raise AccessError(
                self.env._(
                    "Internal scheduler "
                    "authority is required."
                )
            )

        self.env[
            "project.security.guard"
        ]._acquire()

        Parameters = self.env[
            "ir.config_parameter"
        ].sudo()

        Task = self.env[
            "project.task.item"
        ].sudo().with_context({})

        cursor = int(
            Parameters.get_param(
                DEADLINE_CURSOR_KEY,
                "0",
            )
        )

        now = fields.Datetime.now()

        domain = self._deadline_candidate_domain(
            now,
        )

        tasks = Task.search(
            domain + [
                ("id", ">", cursor),
            ],
            order="id asc",
            limit=100,
        )

        created_count = (
            self._generate_deadline_notifications(
                tasks,
                now=now,
            )
        )

        remaining = 0

        if tasks:

            last_id = tasks[-1].id

            remaining = Task.search_count(
                domain + [
                    ("id", ">", last_id),
                ]
            )

            next_cursor = (
                last_id if remaining else 0
            )

        else:

            next_cursor = 0

        Parameters.set_param(
            DEADLINE_CURSOR_KEY,
            str(next_cursor),
        )

        if self.env.context.get("cron_id"):

            self.env["ir.cron"]._commit_progress(
                len(tasks),
                remaining=remaining,
            )

        return created_count