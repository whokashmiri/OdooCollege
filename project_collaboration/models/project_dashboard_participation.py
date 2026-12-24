from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


WORKSPACE_MODEL = "project.workspace"

TASK_MODEL = "project.task.item"

MANAGER_GROUP = (
    "project_collaboration."
    "group_collaboration_project_manager"
)

TERMINAL_TASK_STATES = [
    "completed",
    "cancelled",
]


class ProjectDashboardParticipation(models.AbstractModel):

    _inherit = "project.dashboard.service"

    # ==================================================
    # SECTION 1
    # Reuse secure reporting environment
    # ==================================================

    @api.model
    def _pc_reporting_service(self):

        reporting = self._reporting_environment()

        if isinstance(reporting, api.Environment):

            return reporting[self._name]

        return reporting

    # ==================================================
    # SECTION 2
    # Scope-specific project authorization
    # ==================================================

    @api.model
    def _pc_participation_workspace_ids(self, scope):

        if scope == "managed":

            return self._workspace_ids([
                "manager",
            ])

        if scope == "personal":

            roles = ["member"]

            if self.env.user.has_group(
                MANAGER_GROUP
            ):

                roles.append("manager")

            return self._workspace_ids(roles)

        raise AccessError(
            _("Unsupported participation scope.")
        )

    @api.model
    def _pc_participation_task_domain(
        self,
        scope,
        workspace_ids,
    ):

        domain = [
            ("workspace_id", "in", workspace_ids),
            ("workspace_id.active", "=", True),
        ]

        if scope == "personal":

            domain.append((
                "assigned_user_ids",
                "in",
                [self.env.uid],
            ))

        return domain

    # ==================================================
    # SECTION 3
    # Deadline domains
    # ==================================================

    @api.model
    def _pc_open_task_domain(self, domain):

        return domain + [
            (
                "state",
                "not in",
                TERMINAL_TASK_STATES,
            ),
        ]

    @api.model
    def _pc_overdue_domain(self, domain, now):

        return self._pc_open_task_domain(
            domain
        ) + [
            ("deadline", "!=", False),
            ("deadline", "<", now),
        ]

    @api.model
    def _pc_upcoming_domain(self, domain, now):

        return self._pc_open_task_domain(
            domain
        ) + [
            ("deadline", ">=", now),
            (
                "deadline",
                "<=",
                now + timedelta(days=7),
            ),
        ]

    # ==================================================
    # SECTION 4
    # Group task statistics by project
    # ==================================================

    @api.model
    def _pc_project_group_counts(
        self,
        domain,
        field_name,
    ):

        rows = self.env[
            TASK_MODEL
        ]._read_group(
            domain,
            ["workspace_id", field_name],
            ["__count"],
        )

        result = {}

        for workspace, value, count in rows:

            if not workspace:
                continue

            result.setdefault(
                workspace.id,
                {},
            )[value] = count

        return result

    @api.model
    def _pc_project_counts(self, domain):

        rows = self.env[
            TASK_MODEL
        ]._read_group(
            domain,
            ["workspace_id"],
            ["__count"],
        )

        return {
            workspace.id: count
            for workspace, count in rows
            if workspace
        }

    # ==================================================
    # SECTION 5
    # Individual project progress
    # ==================================================

    @api.model
    def _pc_project_progress(self, domain):

        rows = self.env[
            TASK_MODEL
        ]._read_group(
            domain + [
                ("is_leaf_task", "=", True),
                ("state", "!=", "cancelled"),
            ],
            ["workspace_id"],
            [
                "leaf_progress_total:sum",
                "eligible_leaf_count:sum",
            ],
        )

        result = {}

        for workspace, total, count in rows:

            if not workspace:
                continue

            count = count or 0

            total = total or 0.0

            result[workspace.id] = {
                "progress": (
                    round(total / count, 2)
                    if count
                    else 0.0
                ),

                "eligible_leaf_count": count,
            }

        return result

    # ==================================================
    # SECTION 6
    # Project breakdown
    # ==================================================

    @api.model
    def _pc_project_breakdown(
        self,
        scope,
        workspace_ids,
        task_domain,
        now,
    ):

        workspaces = self.env[
            WORKSPACE_MODEL
        ].search([
            ("id", "in", workspace_ids),
            ("active", "=", True),
        ], order="id")

        states = self._pc_project_group_counts(
            task_domain,
            "state",
        )

        priorities = self._pc_project_group_counts(
            task_domain,
            "priority",
        )

        overdue = self._pc_project_counts(
            self._pc_overdue_domain(
                task_domain,
                now,
            )
        )

        upcoming = self._pc_project_counts(
            self._pc_upcoming_domain(
                task_domain,
                now,
            )
        )

        progress = {}

        if scope == "managed":

            progress = self._pc_project_progress(
                task_domain
            )

        rows = []

        for workspace in workspaces:

            task_states = states.get(
                workspace.id,
                {},
            )

            task_count = sum(
                task_states.values()
            )

            open_count = sum(
                count
                for state, count
                in task_states.items()
                if state not in TERMINAL_TASK_STATES
            )

            row = {
                "workspace_id": workspace.id,

                "project_name": workspace.name,

                "project_state": workspace.state,

                "company_id": workspace.company_id.id,

                "task_count": task_count,

                "open_task_count": open_count,

                "task_states": task_states,

                "task_priorities": priorities.get(
                    workspace.id,
                    {},
                ),

                "overdue_task_count": overdue.get(
                    workspace.id,
                    0,
                ),

                "upcoming_task_count": upcoming.get(
                    workspace.id,
                    0,
                ),
            }

            if scope == "managed":

                row.update(
                    progress.get(
                        workspace.id,
                        {
                            "progress": 0.0,
                            "eligible_leaf_count": 0,
                        },
                    )
                )

            rows.append(row)

        return rows

    # ==================================================
    # SECTION 7
    # Upcoming deadline preview
    # ==================================================

    @api.model
    def _pc_upcoming_deadlines(
        self,
        domain,
        now,
    ):

        tasks = self.env[
            TASK_MODEL
        ].search(
            self._pc_upcoming_domain(
                domain,
                now,
            ),
            order="deadline asc, id asc",
            limit=20,
        )

        return [
            {
                "task_id": task.id,

                "task_name": task.name,

                "workspace_id": (
                    task.workspace_id.id
                ),

                "state": task.state,

                "priority": task.priority,

                "deadline": (
                    fields.Datetime.to_string(
                        task.deadline
                    )
                ),
            }
            for task in tasks
        ]

    # ==================================================
    # SECTION 8
    # Team workload
    # ==================================================

    @api.model
    def _pc_workload_counts(self, domain):

        rows = self.env[
            TASK_MODEL
        ]._read_group(
            domain,
            [
                "workspace_id",
                "assigned_user_ids",
            ],
            ["__count"],
        )

        return {
            (workspace.id, user.id): count

            for workspace, user, count in rows

            if workspace and user
        }

    @api.model
    def _pc_team_workload(self, domain, now):

        open_domain = self._pc_open_task_domain(
            domain
        )

        open_counts = self._pc_workload_counts(
            open_domain
        )

        overdue_counts = self._pc_workload_counts(
            self._pc_overdue_domain(
                domain,
                now,
            )
        )

        user_ids = sorted({
            user_id

            for workspace_id, user_id
            in open_counts
        })

        users = self.env[
            "res.users"
        ].search_read(
            [("id", "in", user_ids)],
            ["name"],
        )

        names = {
            user["id"]: user["name"]
            for user in users
        }

        rows = []

        for key, count in sorted(
            open_counts.items()
        ):

            workspace_id, user_id = key

            rows.append({
                "workspace_id": workspace_id,

                "user_id": user_id,

                "user_name": names.get(user_id),

                "open_task_count": count,

                "overdue_task_count": (
                    overdue_counts.get(key, 0)
                ),
            })

        unassigned_count = self.env[
            TASK_MODEL
        ].search_count(
            open_domain + [
                ("assigned_user_ids", "=", False),
            ]
        )

        return {
            "members": rows,

            "unassigned_open_task_count": (
                unassigned_count
            ),
        }

    # ==================================================
    # SECTION 9
    # Extend managed dashboard
    # ==================================================

    @api.model
    def _managed_dashboard(self, now):

        data = super()._managed_dashboard(now)

        workspace_ids = (
            self._pc_participation_workspace_ids(
                "managed"
            )
        )

        domain = self._pc_participation_task_domain(
            "managed",
            workspace_ids,
        )

        data.update({
            "project_breakdown": (
                self._pc_project_breakdown(
                    "managed",
                    workspace_ids,
                    domain,
                    now,
                )
            ),

            "team_workload": (
                self._pc_team_workload(
                    domain,
                    now,
                )
            ),

            "upcoming_deadlines": (
                self._pc_upcoming_deadlines(
                    domain,
                    now,
                )
            ),
        })

        return data

    # ==================================================
    # SECTION 10
    # Extend personal dashboard
    # ==================================================

    @api.model
    def _personal_dashboard(self, now):

        data = super()._personal_dashboard(now)

        workspace_ids = (
            self._pc_participation_workspace_ids(
                "personal"
            )
        )

        domain = self._pc_participation_task_domain(
            "personal",
            workspace_ids,
        )

        data.update({
            "project_breakdown": (
                self._pc_project_breakdown(
                    "personal",
                    workspace_ids,
                    domain,
                    now,
                )
            ),

            "upcoming_deadlines": (
                self._pc_upcoming_deadlines(
                    domain,
                    now,
                )
            ),
        })

        return data

    # ==================================================
    # SECTION 11
    # Secure project-specific drill-down
    # ==================================================

    @api.model
    def pc_get_dashboard_action(
        self,
        scope,
        metric,
        company_id=None,
        value=None,
        workspace_id=None,
    ):

        if scope not in ("managed", "personal"):

            if workspace_id is not None:

                raise AccessError(
                    _("Unexpected project filter.")
                )

            return super().pc_get_dashboard_action(
                scope,
                metric,
                company_id=company_id,
                value=value,
            )

        service = self._pc_reporting_service()

        service._require_scope(scope)

        workspace_ids = (
            service._pc_participation_workspace_ids(
                scope
            )
        )

        if workspace_id is not None:

            if (
                type(workspace_id) is not int
                or workspace_id not in workspace_ids
            ):

                raise AccessError(
                    _("Unauthorized dashboard project.")
                )

            workspace_ids = [workspace_id]

        if company_id is not None:

            if (
                type(company_id) is not int
                or company_id not in (
                    service.env.companies.ids
                )
            ):

                raise AccessError(
                    _("Unauthorized dashboard company.")
                )

        # Reuse the fixed project/task metric
        # definitions from Lesson 10.2.
        #
        # This does not grant platform authority.

        model_name, title, field_name = (
            service._pc_dashboard_metric(
                "platform",
                metric,
            )
        )

        records = service.env[model_name]

        records.check_access("read")

        service._pc_validate_dashboard_value(
            records,
            field_name,
            value,
        )

        domain = (
            service._pc_dashboard_action_domain(
                scope,
                metric,
                model_name,
                company_id,
                field_name,
                value,
            )
        )

        if model_name == WORKSPACE_MODEL:

            domain.append((
                "id",
                "in",
                workspace_ids,
            ))

        elif model_name == TASK_MODEL:

            domain.extend(
                service._pc_participation_task_domain(
                    scope,
                    workspace_ids,
                )
            )

        else:

            raise AccessError(
                _("Unsupported participation model.")
            )

        return {
            "type": "ir.actions.act_window",

            "name": title,

            "res_model": model_name,

            "view_mode": "list,form",

            "views": [
                (False, "list"),
                (False, "form"),
            ],

            "domain": domain,

            "target": "current",

            "context": {
                "active_test": True,

                "allowed_company_ids": (
                    service.env.companies.ids
                ),
            },
        }