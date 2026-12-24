from collections import Counter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


TASK_MODEL = "project.task.item"

WORKSPACE_MODEL = "project.workspace"

REGISTRATION_MODEL = (
    "project.workspace.registration"
)


class ProjectDashboardUI(models.AbstractModel):

    _inherit = "project.dashboard.service"

    # ==================================================
    # SECTION 1
    # Presentation helpers
    # ==================================================

    @api.model
    def _pc_ui_card(
        self,
        key,
        label,
        count,
        metric=None,
    ):

        return {
            "key": key,

            "label": label,

            "count": count,

            "metric": metric,
        }

    @api.model
    def _pc_ui_counts(self, rows, field_name):

        counts = Counter()

        for row in rows:

            counts.update(
                row.get(field_name, {})
            )

        return dict(counts)

    @api.model
    def _pc_ui_chart(
        self,
        key,
        title,
        metric,
        counts,
        model_name,
        field_name,
    ):

        definition = self.env[
            model_name
        ].fields_get(
            [field_name],
            ["selection"],
        )

        labels = dict(
            definition.get(
                field_name,
                {},
            ).get("selection", [])
        )

        bars = []

        for value, count in counts.items():

            if not count:
                continue

            bars.append({
                "value": value,

                "label": labels.get(
                    value,
                    str(value),
                ),

                "count": count,
            })

        maximum = max(
            (
                bar["count"]
                for bar in bars
            ),
            default=1,
        )

        for bar in bars:

            bar["width"] = round(
                bar["count"] / maximum * 100,
                2,
            )

        return {
            "key": key,

            "title": title,

            "metric": metric,

            "bars": bars,
        }

    # ==================================================
    # SECTION 2
    # Platform Owner presentation
    # ==================================================

    @api.model
    def _pc_ui_platform(self, view, data, now):

        rows = data["company_breakdown"]

        project_count = sum(
            row["project_count"]
            for row in rows
        )

        task_count = sum(
            row["task_count"]
            for row in rows
        )

        task_states = self._pc_ui_counts(
            rows,
            "task_states",
        )

        open_count = sum(
            count
            for state, count in task_states.items()
            if state not in (
                "completed",
                "cancelled",
            )
        )

        task_domain = [
            ("workspace_id.active", "=", True),
        ]

        Task = self.env[TASK_MODEL]

        overdue_count = Task.search_count(
            self._pc_overdue_domain(
                task_domain,
                now,
            )
        )

        upcoming_count = Task.search_count(
            self._pc_upcoming_domain(
                task_domain,
                now,
            )
        )

        view["cards"] = [
            self._pc_ui_card(
                "companies",
                _("Companies"),
                data["company_count"],
            ),

            self._pc_ui_card(
                "projects",
                _("Projects"),
                project_count,
                "projects",
            ),

            self._pc_ui_card(
                "tasks",
                _("Total Tasks"),
                task_count,
                "tasks",
            ),

            self._pc_ui_card(
                "open",
                _("Open Tasks"),
                open_count,
                "open_tasks",
            ),

            self._pc_ui_card(
                "overdue",
                _("Overdue Tasks"),
                overdue_count,
                "overdue_tasks",
            ),

            self._pc_ui_card(
                "upcoming",
                _("Upcoming Deadlines"),
                upcoming_count,
                "upcoming_tasks",
            ),
        ]

        view["company_rows"] = rows

        view["charts"] = [
            self._pc_ui_chart(
                "project_states",
                _("Projects by Status"),
                "project_state",
                self._pc_ui_counts(
                    rows,
                    "project_states",
                ),
                WORKSPACE_MODEL,
                "state",
            ),

            self._pc_ui_chart(
                "task_states",
                _("Tasks by Status"),
                "task_state",
                task_states,
                TASK_MODEL,
                "state",
            ),

            self._pc_ui_chart(
                "task_priorities",
                _("Tasks by Priority"),
                "task_priority",
                self._pc_ui_counts(
                    rows,
                    "task_priorities",
                ),
                TASK_MODEL,
                "priority",
            ),
        ]

    # ==================================================
    # SECTION 3
    # Company Administrator presentation
    # ==================================================

    @api.model
    def _pc_ui_company(self, view, data):

        rows = data["company_breakdown"]

        registration_count = sum(
            row["registration_count"]
            for row in rows
        )

        view["cards"] = [
            self._pc_ui_card(
                "companies",
                _("Assigned Companies"),
                len(rows),
            ),

            self._pc_ui_card(
                "registrations",
                _("Project Registrations"),
                registration_count,
                "registrations",
            ),
        ]

        view["company_rows"] = rows

        view["charts"] = [
            self._pc_ui_chart(
                "registration_states",
                _("Registration Status"),
                "registration_state",
                data["registration_states"],
                REGISTRATION_MODEL,
                "state",
            ),
        ]

    # ==================================================
    # SECTION 4
    # Manager and member presentation
    # ==================================================

    @api.model
    def _pc_ui_participation(
        self,
        view,
        data,
        scope,
    ):

        rows = data["project_breakdown"]

        view["cards"] = [
            self._pc_ui_card(
                "projects",
                _("Managed Projects")
                if scope == "managed"
                else _("My Projects"),
                len(rows),
                "projects",
            ),

            self._pc_ui_card(
                "tasks",
                _("Total Tasks")
                if scope == "managed"
                else _("My Assigned Tasks"),

                sum(
                    row["task_count"]
                    for row in rows
                ),

                "tasks",
            ),

            self._pc_ui_card(
                "open",
                _("Open Tasks"),

                sum(
                    row["open_task_count"]
                    for row in rows
                ),

                "open_tasks",
            ),

            self._pc_ui_card(
                "overdue",
                _("Overdue Tasks"),

                sum(
                    row["overdue_task_count"]
                    for row in rows
                ),

                "overdue_tasks",
            ),

            self._pc_ui_card(
                "upcoming",
                _("Upcoming Deadlines"),

                sum(
                    row["upcoming_task_count"]
                    for row in rows
                ),

                "upcoming_tasks",
            ),
        ]

        view["project_rows"] = rows

        view["upcoming_deadlines"] = (
            data["upcoming_deadlines"]
        )

        view["charts"] = [
            self._pc_ui_chart(
                "task_states",
                _("Tasks by Status"),
                "task_state",
                self._pc_ui_counts(
                    rows,
                    "task_states",
                ),
                TASK_MODEL,
                "state",
            ),

            self._pc_ui_chart(
                "task_priorities",
                _("Tasks by Priority"),
                "task_priority",
                self._pc_ui_counts(
                    rows,
                    "task_priorities",
                ),
                TASK_MODEL,
                "priority",
            ),
        ]

        if scope == "managed":

            view["team_workload"] = (
                data["team_workload"]
            )

    # ==================================================
    # SECTION 5
    # Public dashboard UI API
    # ==================================================

    @api.model
    def pc_get_dashboard_ui(self, scope=None):

        service = self._pc_reporting_service()

        # Existing Lesson 10.1 authorization remains
        # the authoritative reporting boundary.

        report = service.pc_get_dashboard(scope)

        actual_scope = report["scope"]

        data = report.get(
            "data",
            report,
        )

        now = fields.Datetime.now()

        selected_companies = (
            service._pc_company_names(
                service.env.companies.ids
            )
        )

        view = {
            "scope": actual_scope,

            "available_scopes": (
                report["available_scopes"]
            ),

            "generated_at": (
                fields.Datetime.to_string(now)
            ),

            "selected_companies": list(
                selected_companies.values()
            ),

            "cards": [],

            "charts": [],

            "company_rows": [],

            "project_rows": [],

            "upcoming_deadlines": [],

            "team_workload": {
                "members": [],
                "unassigned_open_task_count": 0,
            },

            "client_projects": [],
        }

        if actual_scope == "platform":

            service._pc_ui_platform(
                view,
                data,
                now,
            )

        elif actual_scope == "company":

            service._pc_ui_company(
                view,
                data,
            )

        elif actual_scope in (
            "managed",
            "personal",
        ):

            service._pc_ui_participation(
                view,
                data,
                actual_scope,
            )

        elif actual_scope == "client":

            if data.get("available"):

                # Explicitly whitelist the approved
                # publication fields.

                view["client_projects"] = [
                    {
                        "project_name": (
                            project["project_name"]
                        ),

                        "progress": project["progress"],

                        "published_at": (
                            project["published_at"]
                        ),
                    }
                    for project in data["projects"]
                ]

        else:

            raise AccessError(
                _("Unsupported dashboard scope.")
            )

        return view