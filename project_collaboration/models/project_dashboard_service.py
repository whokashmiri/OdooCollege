from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError


GROUP_PREFIX = "project_collaboration."


REPORT_SCOPE_GROUPS = {

    "platform":
        "group_collaboration_platform_owner",

    "company":
        "group_collaboration_company_admin",

    "managed":
        "group_collaboration_project_manager",

    "personal":
        "group_collaboration_project_member",

    "client":
        "group_collaboration_client",

}


TERMINAL_TASK_STATES = (
    "completed",
    "cancelled",
)


class ProjectDashboardService(models.AbstractModel):

    _name = "project.dashboard.service"

    _description = (
        "Secure Project Dashboard Reporting"
    )

    # ==================================================
    # SECTION 1
    # Caller authorization
    # ==================================================

    @api.model
    def _reporting_environment(self):

        service = self.sudo(False)

        user = service.env.user

        if (
            service.env.su
            or not user.active
            or user.share
        ):

            raise AccessError(
                self.env._(
                    "You are not authorized to "
                    "access project reporting."
                )
            )

        # Accessing env.companies validates the
        # selected company context.

        company_ids = service.env.companies.ids

        # Retain only the required reporting context.
        # Do not accept arbitrary context flags.

        return service.with_context({

            "allowed_company_ids": company_ids,

            "active_test": True,

        })

    @api.model
    def _available_scopes(self):

        user = self.env.user

        return [
            scope

            for scope, group in
            REPORT_SCOPE_GROUPS.items()

            if user.has_group(
                GROUP_PREFIX + group
            )
        ]

    @api.model
    def _require_scope(
        self,
        scope,
    ):

        available = self._available_scopes()

        if not available:

            raise AccessError(
                self.env._(
                    "You do not have an authorized "
                    "project reporting scope."
                )
            )

        if scope is None:

            return available[0], available

        if (
            type(scope) is not str
            or scope not in available
        ):

            raise AccessError(
                self.env._(
                    "The requested reporting "
                    "scope is not permitted."
                )
            )

        return scope, available

    # ==================================================
    # SECTION 2
    # Common aggregation helpers
    # ==================================================

    @api.model
    def _group_counts(
        self,
        records,
        domain,
        field_name,
    ):

        groups = records._read_group(

            domain=domain,

            groupby=[
                field_name,
            ],

            aggregates=[
                "__count",
            ],

        )

        return {

            value or "unknown": int(count)

            for value, count in groups

        }

    @api.model
    def _company_rows(
        self,
        counts,
    ):

        companies = self.env[
            "res.company"
        ].search([
            ("id", "in", list(counts)),
        ])

        visible_names = {

            company.id: company.name

            for company in companies

        }

        return [

            {
                "company_id": company_id,

                "company_name":
                    visible_names.get(company_id),

                "count": counts[company_id],
            }

            for company_id in sorted(counts)

        ]

    @api.model
    def _projects_by_company(
        self,
        records,
        domain,
    ):

        groups = records._read_group(

            domain=domain,

            groupby=[
                "company_id",
            ],

            aggregates=[
                "__count",
            ],

        )

        counts = {

            company.id: int(count)

            for company, count in groups

            if company

        }

        return self._company_rows(
            counts,
        )

    @api.model
    def _project_summary(
        self,
        domain,
    ):

        Workspace = self.env[
            "project.workspace"
        ]

        by_state = self._group_counts(

            Workspace,

            domain,

            "state",

        )

        return {

            "project_count":
                sum(by_state.values()),

            "project_states":
                by_state,

        }

    # ==================================================
    # SECTION 3
    # Task aggregates
    # ==================================================

    @api.model
    def _task_summary(
        self,
        domain,
        now,
    ):

        Task = self.env[
            "project.task.item"
        ]

        by_state = self._group_counts(

            Task,

            domain,

            "state",

        )

        by_priority = self._group_counts(

            Task,

            domain,

            "priority",

        )

        total = sum(
            by_state.values()
        )

        completed = by_state.get(
            "completed",
            0,
        )

        cancelled = by_state.get(
            "cancelled",
            0,
        )

        open_domain = domain + [

            (
                "state",
                "not in",
                list(TERMINAL_TASK_STATES),
            ),

        ]

        overdue_domain = open_domain + [

            ("deadline", "!=", False),

            ("deadline", "<", now),

        ]

        upcoming_domain = open_domain + [

            ("deadline", "!=", False),

            ("deadline", ">=", now),

            (
                "deadline",
                "<=",
                now + timedelta(days=7),
            ),

        ]

        return {

            "total": total,

            "completed": completed,

            "cancelled": cancelled,

            "open":
                total - completed - cancelled,

            "overdue":
                Task.search_count(overdue_domain),

            "upcoming":
                Task.search_count(upcoming_domain),

            "by_state": by_state,

            "by_priority": by_priority,

        }

    @api.model
    def _progress_summary(
        self,
        domain,
    ):

        Task = self.env[
            "project.task.item"
        ]

        rows = Task._read_group(

            domain=domain + [

                ("is_leaf_task", "=", True),

                ("state", "!=", "cancelled"),

            ],

            groupby=[],

            aggregates=[

                "leaf_progress_total:sum",

                "eligible_leaf_count:sum",

            ],

        )

        total, count = (

            rows[0]

            if rows

            else (0.0, 0)

        )

        total = float(
            total or 0.0
        )

        count = int(
            count or 0
        )

        progress = (

            round(total / count, 2)

            if count

            else 0.0

        )

        return {

            "progress": progress,

            "eligible_leaf_count": count,

        }

    # ==================================================
    # SECTION 4
    # Membership-based project scope
    # ==================================================

    @api.model
    def _workspace_ids(
        self,
        roles,
    ):

        memberships = self.env[
            "project.workspace.member"
        ].search([

            ("user_id", "=", self.env.uid),

            ("state", "=", "active"),

            ("role", "in", roles),

            (
                "company_id",
                "in",
                self.env.companies.ids,
            ),

        ])

        workspace_ids = (
            memberships.workspace_id.ids
        )

        # Membership is an additional filter.
        # The workspace search still enforces its
        # own ACLs and record rules.

        workspaces = self.env[
            "project.workspace"
        ].search([

            ("id", "in", workspace_ids),

            ("active", "=", True),

            (
                "company_id",
                "in",
                self.env.companies.ids,
            ),

        ])

        return workspaces.ids

    # ==================================================
    # SECTION 5
    # Platform Owner reporting
    # ==================================================

    @api.model
    def _platform_dashboard(
        self,
        now,
    ):

        Company = self.env[
            "res.company"
        ]

        Workspace = self.env[
            "project.workspace"
        ]

        project_domain = [
            ("active", "=", True),
        ]

        task_domain = [
            ("workspace_id.active", "=", True),
        ]

        return {

            "company_count":
                Company.search_count([]),

            **self._project_summary(
                project_domain,
            ),

            "projects_by_company":
                self._projects_by_company(
                    Workspace,
                    project_domain,
                ),

            "task_summary":
                self._task_summary(
                    task_domain,
                    now,
                ),

        }

    # ==================================================
    # SECTION 6
    # Company Administrator reporting
    # ==================================================

    @api.model
    def _company_dashboard(
        self,
    ):

        Assignment = self.env[
            "project.workspace.company.admin"
        ]

        Registration = self.env[
            "project.workspace.registration"
        ]

        assignments = Assignment.search([

            ("user_id", "=", self.env.uid),

            ("active", "=", True),

            (
                "company_id",
                "in",
                self.env.companies.ids,
            ),

        ])

        company_ids = (
            assignments.company_id.ids
        )

        registration_domain = [

            (
                "company_id",
                "in",
                company_ids,
            ),

        ]

        return {

            "company_count":
                len(company_ids),

            "registration_count":
                Registration.search_count(
                    registration_domain,
                ),

            "registrations_by_company":
                self._projects_by_company(
                    Registration,
                    registration_domain,
                ),

        }

    # ==================================================
    # SECTION 7
    # Project Manager reporting
    # ==================================================

    @api.model
    def _managed_dashboard(
        self,
        now,
    ):

        workspace_ids = self._workspace_ids([
            "manager",
        ])

        project_domain = [
            ("id", "in", workspace_ids),
        ]

        task_domain = [
            (
                "workspace_id",
                "in",
                workspace_ids,
            ),
        ]

        return {

            **self._project_summary(
                project_domain,
            ),

            "task_summary":
                self._task_summary(
                    task_domain,
                    now,
                ),

            "progress_summary":
                self._progress_summary(
                    task_domain,
                ),

        }

    # ==================================================
    # SECTION 8
    # Project Member reporting
    # ==================================================

    @api.model
    def _personal_dashboard(
        self,
        now,
    ):

        roles = [
            "member",
        ]

        if self.env.user.has_group(

            GROUP_PREFIX
            + "group_collaboration_project_manager"

        ):

            roles.append(
                "manager",
            )

        workspace_ids = self._workspace_ids(
            roles,
        )

        project_domain = [
            ("id", "in", workspace_ids),
        ]

        task_domain = [

            (
                "workspace_id",
                "in",
                workspace_ids,
            ),

            (
                "assigned_user_ids",
                "in",
                [self.env.uid],
            ),

        ]

        return {

            **self._project_summary(
                project_domain,
            ),

            "task_summary":
                self._task_summary(
                    task_domain,
                    now,
                ),

        }

    # ==================================================
    # SECTION 9
    # Read-only Client reporting
    # ==================================================

    @api.model
    def _client_dashboard(
        self,
    ):

        # Fail closed until an explicitly published
        # client summary mechanism is available.

        return {

            "available": False,

            "reason":
                "shared_summary_not_available",

        }

    # ==================================================
    # SECTION 10
    # Public dashboard API
    # ==================================================

    @api.model
    def pc_get_dashboard(
        self,
        scope=None,
    ):

        service = (
            self._reporting_environment()
        )

        scope, available = (
            service._require_scope(scope)
        )

        now = fields.Datetime.now()

        if scope == "platform":

            data = service._platform_dashboard(
                now,
            )

        elif scope == "company":

            data = service._company_dashboard()

        elif scope == "managed":

            data = service._managed_dashboard(
                now,
            )

        elif scope == "personal":

            data = service._personal_dashboard(
                now,
            )

        elif scope == "client":

            data = service._client_dashboard()

        else:

            raise AccessError(
                self.env._(
                    "Invalid reporting scope."
                )
            )

        return {

            "scope": scope,

            "available_scopes": available,

            "generated_at":
                fields.Datetime.to_string(now),

            **data,

        }