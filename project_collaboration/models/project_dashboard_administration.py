from collections import Counter
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


WORKSPACE_MODEL = "project.workspace"

REGISTRATION_MODEL = "project.workspace.registration"

TASK_MODEL = "project.task.item"

COMPANY_ADMIN_MODEL = "project.workspace.company.admin"


TERMINAL_TASK_STATES = (
    "completed",
    "cancelled",
)


class ProjectDashboardAdministration(models.AbstractModel):

    _inherit = "project.dashboard.service"

    # ==================================================
    # SECTION 1
    # Company authorization and aggregate helpers
    # ==================================================

    @api.model
    def _pc_admin_company_ids(self):

        assignments = self.env[
            COMPANY_ADMIN_MODEL
        ].search([
            ("user_id", "=", self.env.uid),
            ("active", "=", True),
            ("company_id", "in", self.env.companies.ids),
        ])

        return assignments.company_id.ids

    @api.model
    def _pc_company_names(self, company_ids=None):

        domain = []

        if company_ids is not None:
            domain.append(
                ("id", "in", list(company_ids))
            )

        companies = self.env[
            "res.company"
        ].search_read(
            domain,
            ["name"],
        )

        return {
            company["id"]: company["name"]
            for company in companies
        }

    @api.model
    def _pc_count_by_company(
        self,
        records,
        domain,
        field_name,
    ):

        rows = records._read_group(
            domain,
            ["company_id", field_name],
            ["__count"],
        )

        result = {}

        for company, value, count in rows:

            if not company:
                continue

            result.setdefault(
                company.id,
                {},
            )[value] = count

        return result

    @api.model
    def _pc_sum_group_counts(self, company_counts):

        result = Counter()

        for counts in company_counts.values():
            result.update(counts)

        return dict(result)

    # ==================================================
    # SECTION 2
    # Platform Owner dashboard
    # ==================================================

    @api.model
    def _platform_dashboard(self, now):

        data = super()._platform_dashboard(now)

        Workspace = self.env[WORKSPACE_MODEL]

        Task = self.env[TASK_MODEL]

        project_domain = [
            ("active", "=", True),
        ]

        task_domain = [
            ("workspace_id.active", "=", True),
        ]

        projects_by_company = (
            self._pc_count_by_company(
                Workspace,
                project_domain,
                "state",
            )
        )

        tasks_by_company = (
            self._pc_count_by_company(
                Task,
                task_domain,
                "state",
            )
        )

        priorities_by_company = (
            self._pc_count_by_company(
                Task,
                task_domain,
                "priority",
            )
        )

        company_names = self._pc_company_names()

        company_ids = sorted(
            set(company_names)
            | set(projects_by_company)
            | set(tasks_by_company)
            | set(priorities_by_company)
        )

        company_breakdown = []

        for company_id in company_ids:

            project_states = projects_by_company.get(
                company_id,
                {},
            )

            task_states = tasks_by_company.get(
                company_id,
                {},
            )

            task_priorities = priorities_by_company.get(
                company_id,
                {},
            )

            company_breakdown.append({
                "company_id": company_id,

                "company_name": company_names.get(
                    company_id,
                ),

                "project_count": sum(
                    project_states.values()
                ),

                "project_states": project_states,

                "task_count": sum(
                    task_states.values()
                ),

                "task_states": task_states,

                "task_priorities": task_priorities,
            })

        data["company_breakdown"] = company_breakdown

        return data

    # ==================================================
    # SECTION 3
    # Company Administrator dashboard
    # ==================================================

    @api.model
    def _company_dashboard(self):

        data = super()._company_dashboard()

        Registration = self.env[REGISTRATION_MODEL]

        company_ids = self._pc_admin_company_ids()

        registration_domain = [
            ("active", "=", True),
            ("company_id", "in", company_ids),
        ]

        registration_counts = (
            self._pc_count_by_company(
                Registration,
                registration_domain,
                "state",
            )
        )

        company_names = self._pc_company_names(
            company_ids,
        )

        company_breakdown = []

        for company_id in sorted(company_ids):

            states = registration_counts.get(
                company_id,
                {},
            )

            company_breakdown.append({
                "company_id": company_id,

                "company_name": company_names.get(
                    company_id,
                ),

                "registration_count": sum(
                    states.values()
                ),

                "registration_states": states,
            })

        data.update({
            "company_breakdown": company_breakdown,

            "registration_states": (
                self._pc_sum_group_counts(
                    registration_counts
                )
            ),
        })

        return data

    # ==================================================
    # SECTION 4
    # Secure drill-down company authorization
    # ==================================================

    @api.model
    def _pc_validate_drilldown_company(
        self,
        scope,
        company_id,
    ):

        if company_id is None:
            return

        if (
            type(company_id) is not int
            or company_id <= 0
            or company_id > 2147483647
        ):
            raise AccessError(
                _("Invalid dashboard company.")
            )

        if scope == "company":

            if company_id not in (
                self._pc_admin_company_ids()
            ):
                raise AccessError(
                    _("Unauthorized dashboard company.")
                )

            return

        # Platform scope follows the existing global
        # workspace and task authorization policy.

        if self.env["res.company"].search_count([
            ("id", "=", company_id),
        ], limit=1):

            return

        if self.env[WORKSPACE_MODEL].search_count([
            ("company_id", "=", company_id),
            ("active", "=", True),
        ], limit=1):

            return

        if self.env[TASK_MODEL].search_count([
            ("company_id", "=", company_id),
            ("workspace_id.active", "=", True),
        ], limit=1):

            return

        raise AccessError(
            _("Unauthorized dashboard company.")
        )

    # ==================================================
    # SECTION 5
    # Secure selection value validation
    # ==================================================

    @api.model
    def _pc_validate_dashboard_value(
        self,
        records,
        field_name,
        value,
    ):

        if field_name is None:

            if value is not None:
                raise AccessError(
                    _("Unexpected dashboard filter.")
                )

            return

        if type(value) is not str:
            raise AccessError(
                _("Invalid dashboard filter.")
            )

        definition = records.fields_get(
            [field_name],
            ["selection"],
        )

        selection = definition.get(
            field_name,
            {},
        ).get("selection", [])

        allowed_values = {
            key
            for key, label in selection
        }

        if value not in allowed_values:
            raise AccessError(
                _("Invalid dashboard filter.")
            )

    # ==================================================
    # SECTION 6
    # Server-controlled drill-down specifications
    # ==================================================

    @api.model
    def _pc_dashboard_metric(
        self,
        scope,
        metric,
    ):

        if type(metric) is not str:
            raise AccessError(
                _("Invalid dashboard metric.")
            )

        if scope == "platform":

            metrics = {
                "projects": (
                    WORKSPACE_MODEL,
                    _("Projects"),
                    None,
                ),

                "project_state": (
                    WORKSPACE_MODEL,
                    _("Projects by Status"),
                    "state",
                ),

                "tasks": (
                    TASK_MODEL,
                    _("Tasks"),
                    None,
                ),

                "task_state": (
                    TASK_MODEL,
                    _("Tasks by Status"),
                    "state",
                ),

                "task_priority": (
                    TASK_MODEL,
                    _("Tasks by Priority"),
                    "priority",
                ),

                "open_tasks": (
                    TASK_MODEL,
                    _("Open Tasks"),
                    None,
                ),

                "overdue_tasks": (
                    TASK_MODEL,
                    _("Overdue Tasks"),
                    None,
                ),

                "upcoming_tasks": (
                    TASK_MODEL,
                    _("Upcoming Tasks"),
                    None,
                ),
            }

        elif scope == "company":

            metrics = {
                "registrations": (
                    REGISTRATION_MODEL,
                    _("Project Registrations"),
                    None,
                ),

                "registration_state": (
                    REGISTRATION_MODEL,
                    _("Registrations by Status"),
                    "state",
                ),
            }

        else:

            raise AccessError(
                _("Unsupported administrative scope.")
            )

        if metric not in metrics:
            raise AccessError(
                _("Unauthorized dashboard metric.")
            )

        return metrics[metric]

    # ==================================================
    # SECTION 7
    # Build authorized report domains
    # ==================================================

    @api.model
    def _pc_dashboard_action_domain(
        self,
        scope,
        metric,
        model_name,
        company_id,
        field_name,
        value,
    ):

        if scope == "company":

            domain = [
                ("active", "=", True),
                (
                    "company_id",
                    "in",
                    self._pc_admin_company_ids(),
                ),
            ]

        elif model_name == WORKSPACE_MODEL:

            domain = [
                ("active", "=", True),
            ]

        elif model_name == TASK_MODEL:

            domain = [
                ("workspace_id.active", "=", True),
            ]

        else:

            raise AccessError(
                _("Unsupported report model.")
            )

        if company_id is not None:

            domain.append(
                ("company_id", "=", company_id)
            )

        if field_name is not None:

            domain.append(
                (field_name, "=", value)
            )

        if metric in (
            "open_tasks",
            "overdue_tasks",
            "upcoming_tasks",
        ):

            domain.append((
                "state",
                "not in",
                list(TERMINAL_TASK_STATES),
            ))

        if metric in (
            "overdue_tasks",
            "upcoming_tasks",
        ):

            now = fields.Datetime.now()

            now_string = fields.Datetime.to_string(
                now
            )

            if metric == "overdue_tasks":

                domain.extend([
                    ("deadline", "!=", False),
                    ("deadline", "<", now_string),
                ])

            else:

                end_string = (
                    fields.Datetime.to_string(
                        now + timedelta(days=7)
                    )
                )

                domain.extend([
                    ("deadline", ">=", now_string),
                    ("deadline", "<=", end_string),
                ])

        return domain

    # ==================================================
    # SECTION 8
    # Public secure RPC endpoint
    # ==================================================

    @api.model
    def pc_get_dashboard_action(
        self,
        scope,
        metric,
        company_id=None,
        value=None,
    ):

        reporting = self._reporting_environment()

        # Reuse the sanitized reporting environment
        # from Lesson 10.1.

        if isinstance(reporting, api.Environment):

            service = reporting[self._name]

        else:

            service = reporting

        if (
            type(scope) is not str
            or scope not in ("platform", "company")
        ):
            raise AccessError(
                _("Invalid administrative scope.")
            )

        service._require_scope(scope)

        model_name, title, field_name = (
            service._pc_dashboard_metric(
                scope,
                metric,
            )
        )

        service._pc_validate_drilldown_company(
            scope,
            company_id,
        )

        records = service.env[model_name]

        records.check_access("read")

        service._pc_validate_dashboard_value(
            records,
            field_name,
            value,
        )

        domain = service._pc_dashboard_action_domain(
            scope,
            metric,
            model_name,
            company_id,
            field_name,
            value,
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