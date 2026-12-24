from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_dashboard_administration",
)
class TestDashboardAdministration(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.Service = cls.env[
            "project.dashboard.service"
        ]

        cls.Task = cls.env[
            "project.task.item"
        ]

        cls.manager_b = cls._make_user(
            "foreign_manager",
            "project_manager",
            cls.company_b,
        )

        now = fields.Datetime.now()

        cls.task_a = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "PC10 Authorized Task",

            "workspace_id": cls.project_a.id,

            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],

            "priority": "high",

            "deadline": now + timedelta(days=3),
        })

        cls.hidden_task = cls._as_user(
            cls.Task,
            cls.second_manager,
        ).create({
            "name": "PC10 PRIVATE TASK SECRET 92731",

            "workspace_id": cls.project_b.id,

            "priority": "urgent",

            "deadline": now - timedelta(days=3),
        })

    # ==================================================
    # TEST HELPERS
    # ==================================================

    def _service(self, user, companies=None):

        return self._as_user(
            self.Service,
            user,
            companies,
        )

    def _dashboard(
        self,
        user,
        scope,
        companies=None,
    ):

        payload = self._service(
            user,
            companies,
        ).pc_get_dashboard(scope)

        # Extract the existing Lesson 10.1
        # dashboard result.

        return payload.get("data", payload)

    def _company_row(self, data, company):

        rows = [
            row
            for row in data["company_breakdown"]
            if row["company_id"] == company.id
        ]

        self.assertEqual(len(rows), 1)

        return rows[0]

    def _action_records(self, user, action):

        records = self._as_user(
            self.env[action["res_model"]],
            user,
        ).with_context(
            action["context"]
        )

        return records.search(
            action["domain"]
        )

    def _rpc(self, method, args, kwargs=None):

        response = self.url_open(
            "/web/dataset/call_kw",
            json=self.build_rpc_payload({
                "model": "project.dashboard.service",
                "method": method,
                "args": args,
                "kwargs": kwargs or {},
            }),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()

    # ==================================================
    # PLATFORM OWNER REPORTING
    # ==================================================

    def test_01_platform_company_totals_match_records(
        self,
    ):

        data = self._dashboard(
            self.owner,
            "platform",
        )

        Workspace = self._as_user(
            self.Workspace,
            self.owner,
        )

        Task = self._as_user(
            self.Task,
            self.owner,
        )

        for row in data["company_breakdown"]:

            company_id = row["company_id"]

            project_count = Workspace.search_count([
                ("active", "=", True),
                ("company_id", "=", company_id),
            ])

            task_count = Task.search_count([
                ("workspace_id.active", "=", True),
                ("company_id", "=", company_id),
            ])

            self.assertEqual(
                row["project_count"],
                project_count,
            )

            self.assertEqual(
                row["task_count"],
                task_count,
            )

            self.assertEqual(
                sum(row["project_states"].values()),
                project_count,
            )

            self.assertEqual(
                sum(row["task_states"].values()),
                task_count,
            )

            self.assertEqual(
                sum(row["task_priorities"].values()),
                task_count,
            )

        self.assertEqual(
            sum(
                row["project_count"]
                for row in data["company_breakdown"]
            ),
            Workspace.search_count([
                ("active", "=", True),
            ]),
        )

    def test_02_platform_includes_empty_company(self):

        data = self._dashboard(
            self.owner,
            "platform",
        )

        row = self._company_row(
            data,
            self.company_b,
        )

        self.assertEqual(
            row["project_count"],
            0,
        )

        self.assertEqual(
            row["task_count"],
            0,
        )

    def test_03_platform_global_project_scope(self):

        registration = self._as_user(
            self.Registration,
            self.owner,
        ).create({
            "name": "PC10 Foreign Company Project",
            "company_id": self.company_b.id,
            "manager_id": self.manager_b.id,
        })

        workspace = self.Workspace.search([
            ("registration_id", "=", registration.id),
        ], limit=1)

        self.assertTrue(workspace)

        task = self._as_user(
            self.Task,
            self.manager_b,
        ).create({
            "name": "PC10 Foreign Company Task",
            "workspace_id": workspace.id,
        })

        data = self._dashboard(
            self.owner,
            "platform",
            self.company_a,
        )

        row = self._company_row(
            data,
            self.company_b,
        )

        self.assertEqual(row["project_count"], 1)

        self.assertEqual(row["task_count"], 1)

        self.assertTrue(task.exists())

    # ==================================================
    # COMPANY ADMINISTRATOR REPORTING
    # ==================================================

    def test_04_admin_only_assigned_company(self):

        data = self._dashboard(
            self.admin,
            "company",
        )

        self.assertEqual(
            {
                row["company_id"]
                for row in data["company_breakdown"]
            },
            {self.company_a.id},
        )

        row = self._company_row(
            data,
            self.company_a,
        )

        self.assertEqual(
            row["registration_count"],
            2,
        )

        self.assertNotIn("task_count", row)

        self.assertNotIn("task_states", row)

        self.assertNotIn("task_priorities", row)

    def test_05_registration_lifecycle_summary(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_plan()

        self.registration_a.invalidate_recordset()

        self.assertEqual(
            self.registration_a.state,
            "planning",
        )

        data = self._dashboard(
            self.admin,
            "company",
        )

        self.assertGreaterEqual(
            data["registration_states"].get(
                "planning",
                0,
            ),
            1,
        )

    def test_06_private_task_growth_does_not_leak(
        self,
    ):

        before = self._dashboard(
            self.admin,
            "company",
        )

        self._as_user(
            self.Task,
            self.second_manager,
        ).create({
            "name": "NEW PRIVATE TASK 92844",
            "workspace_id": self.project_b.id,
            "priority": "critical",
        })

        after = self._dashboard(
            self.admin,
            "company",
        )

        # Ignore any timestamp in a flat response.

        before.pop("generated_at", None)
        after.pop("generated_at", None)

        self.assertEqual(before, after)

        self.assertNotIn(
            "NEW PRIVATE TASK 92844",
            str(after),
        )

        self.assertNotIn(
            self.hidden_task.name,
            str(after),
        )

    def test_07_company_selection_restricts_admin(
        self,
    ):

        data = self._dashboard(
            self.admin,
            "company",
            self.company_b,
        )

        self.assertEqual(
            data["company_breakdown"],
            [],
        )

        self.assertEqual(
            data["registration_states"],
            {},
        )

    # ==================================================
    # SECURE DRILL-DOWN
    # ==================================================

    def test_08_platform_project_drilldown(self):

        action = self._service(
            self.owner,
        ).pc_get_dashboard_action(
            "platform",
            "projects",
            company_id=self.company_a.id,
        )

        self.assertEqual(
            action["res_model"],
            "project.workspace",
        )

        result = self._action_records(
            self.owner,
            action,
        )

        self.assertIn(
            self.project_a.id,
            result.ids,
        )

        self.assertIn(
            self.project_b.id,
            result.ids,
        )

        self.assertEqual(
            result.company_id.ids,
            [self.company_a.id],
        )

    def test_09_platform_task_metric_drilldown(self):

        service = self._service(
            self.owner,
        )

        cases = [
            (
                "task_state",
                "new",
                self.task_a.id,
            ),
            (
                "task_priority",
                "high",
                self.task_a.id,
            ),
            (
                "open_tasks",
                None,
                self.task_a.id,
            ),
            (
                "overdue_tasks",
                None,
                self.hidden_task.id,
            ),
            (
                "upcoming_tasks",
                None,
                self.task_a.id,
            ),
        ]

        for metric, value, expected_id in cases:

            with self.subTest(metric=metric):

                action = (
                    service.pc_get_dashboard_action(
                        "platform",
                        metric,
                        company_id=self.company_a.id,
                        value=value,
                    )
                )

                result = self._action_records(
                    self.owner,
                    action,
                )

                self.assertIn(
                    expected_id,
                    result.ids,
                )

                self.assertEqual(
                    action["res_model"],
                    "project.task.item",
                )

    def test_10_admin_registration_drilldown(self):

        service = self._service(self.admin)

        action = service.pc_get_dashboard_action(
            "company",
            "registrations",
            company_id=self.company_a.id,
        )

        self.assertEqual(
            action["res_model"],
            "project.workspace.registration",
        )

        result = self._action_records(
            self.admin,
            action,
        )

        self.assertEqual(
            set(result.ids),
            {
                self.registration_a.id,
                self.registration_b.id,
            },
        )

        state_action = (
            service.pc_get_dashboard_action(
                "company",
                "registration_state",
                value=self.registration_a.state,
            )
        )

        state_records = self._action_records(
            self.admin,
            state_action,
        )

        self.assertIn(
            self.registration_a.id,
            state_records.ids,
        )

    # ==================================================
    # SECURITY
    # ==================================================

    def test_11_admin_cannot_request_private_metrics(
        self,
    ):

        service = self._service(self.admin)

        for metric in (
            "projects",
            "project_state",
            "tasks",
            "task_state",
            "task_priority",
            "open_tasks",
            "overdue_tasks",
            "upcoming_tasks",
        ):

            with self.subTest(metric=metric):

                with self.assertRaises(AccessError):

                    service.pc_get_dashboard_action(
                        "company",
                        metric,
                    )

    def test_12_dual_role_does_not_expand_admin_scope(
        self,
    ):

        self.admin.write({
            "group_ids": [
                Command.link(
                    self.env.ref(
                        "project_collaboration."
                        "group_collaboration_project_member"
                    ).id
                ),
            ],
        })

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.admin.id,
            "member",
            "Dashboard dual-role test",
        )

        project.action_activate_member(
            self.admin.id,
            "Dashboard dual-role activation",
        )

        service = self._service(self.admin)

        personal = service.pc_get_dashboard(
            "personal",
        )

        self.assertTrue(personal)

        with self.assertRaises(AccessError):

            service.pc_get_dashboard_action(
                "company",
                "tasks",
            )

        data = self._dashboard(
            self.admin,
            "company",
        )

        row = self._company_row(
            data,
            self.company_a,
        )

        self.assertNotIn("task_count", row)

    def test_13_forged_company_rejected(self):

        admin_service = self._service(
            self.admin,
        )

        with self.assertRaises(AccessError):

            admin_service.pc_get_dashboard_action(
                "company",
                "registrations",
                company_id=self.company_b.id,
            )

        owner_service = self._service(
            self.owner,
        )

        with self.assertRaises(AccessError):

            owner_service.pc_get_dashboard_action(
                "platform",
                "projects",
                company_id=2147483647,
            )

    def test_14_malformed_filters_rejected(self):

        service = self._service(
            self.owner,
        )

        for invalid_company in (
            True,
            False,
            -1,
            0,
            "123",
            [self.company_a.id],
        ):

            with self.subTest(
                company=invalid_company,
            ):

                with self.assertRaises(AccessError):

                    service.pc_get_dashboard_action(
                        "platform",
                        "projects",
                        company_id=invalid_company,
                    )

        with self.assertRaises(AccessError):

            service.pc_get_dashboard_action(
                "platform",
                "task_priority",
                value="invalid_priority",
            )

        with self.assertRaises(AccessError):

            service.pc_get_dashboard_action(
                "platform",
                "projects",
                value="unexpected_value",
            )

        with self.assertRaises(AccessError):

            service.pc_get_dashboard_action(
                "platform",
                "res.users",
            )

    def test_15_revoked_assignment_blocks_stale_action(
        self,
    ):

        service = self._service(self.admin)

        action = service.pc_get_dashboard_action(
            "company",
            "registrations",
            company_id=self.company_a.id,
        )

        self.assertTrue(
            self._action_records(
                self.admin,
                action,
            )
        )

        self._as_user(
            self.assignment,
            self.owner,
        ).write({
            "active": False,
        })

        data = self._dashboard(
            self.admin,
            "company",
        )

        self.assertEqual(
            data["company_breakdown"],
            [],
        )

        with self.assertRaises(AccessError):

            service.pc_get_dashboard_action(
                "company",
                "registrations",
                company_id=self.company_a.id,
            )

        # Even an action obtained before revocation
        # must no longer return registration records.

        self.assertFalse(
            self._action_records(
                self.admin,
                action,
            )
        )

    def test_16_archived_project_excluded(self):

        registration = self._as_user(
            self.Registration,
            self.admin,
        ).create({
            "name": "PC10 Archive Reporting Project",
            "company_id": self.company_a.id,
            "manager_id": self.manager.id,
        })

        workspace = self.Workspace.search([
            ("registration_id", "=", registration.id),
        ], limit=1)

        manager_workspace = self._as_user(
            workspace,
            self.manager,
        )

        manager_workspace.action_plan()
        manager_workspace.action_start()
        manager_workspace.action_complete()

        before = self._company_row(
            self._dashboard(
                self.admin,
                "company",
            ),
            self.company_a,
        )["registration_count"]

        self._as_user(
            workspace,
            self.owner,
        ).action_archive()

        after = self._company_row(
            self._dashboard(
                self.admin,
                "company",
            ),
            self.company_a,
        )["registration_count"]

        self.assertEqual(
            after,
            before - 1,
        )

        action = self._service(
            self.owner,
        ).pc_get_dashboard_action(
            "platform",
            "projects",
        )

        self.assertNotIn(
            workspace.id,
            self._action_records(
                self.owner,
                action,
            ).ids,
        )

    # ==================================================
    # HTTP AND DIRECT RPC
    # ==================================================

    def test_17_administrative_rpc_security(self):

        self.authenticate(
            self.admin.login,
            "pc4-test-password",
        )

        allowed = self._rpc(
            "pc_get_dashboard_action",
            [
                "company",
                "registrations",
            ],
            {
                "company_id": self.company_a.id,
            },
        )

        self.assertNotIn(
            "error",
            allowed,
            allowed,
        )

        self.assertEqual(
            allowed["result"]["res_model"],
            "project.workspace.registration",
        )

        denied = self._rpc(
            "pc_get_dashboard_action",
            [
                "platform",
                "tasks",
            ],
        )

        self.assertIn(
            "error",
            denied,
            denied,
        )

        self.assertEqual(
            denied["error"]["data"]["name"],
            "odoo.exceptions.AccessError",
        )

    def test_18_direct_rpc_bypass_rejected(self):

        self.authenticate(
            self.member.login,
            "pc4-test-password",
        )

        denied = self._rpc(
            "pc_get_dashboard_action",
            [
                "company",
                "registrations",
            ],
        )

        self.assertIn(
            "error",
            denied,
        )

        private_method = self._rpc(
            "_pc_admin_company_ids",
            [],
        )

        self.assertIn(
            "error",
            private_method,
        )

        forged_context = self._rpc(
            "pc_get_dashboard_action",
            [
                "platform",
                "tasks",
            ],
            {
                "context": {
                    "allowed_company_ids": [
                        self.company_a.id,
                    ],
                    "active_test": False,
                },
            },
        )

        self.assertIn(
            "error",
            forged_context,
        )