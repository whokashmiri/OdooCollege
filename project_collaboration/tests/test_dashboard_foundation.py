from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_dashboard_foundation",
)
class TestDashboardFoundation(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.Task = cls.env[
            "project.task.item"
        ]

        now = fields.Datetime.now()

        cls.task_a = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({

            "name": "PC101 Assigned Task",

            "workspace_id":
                cls.project_a.id,

            "priority": "high",

            "assigned_user_ids": [
                Command.set([
                    cls.member.id,
                ]),
            ],

            "deadline":
                now + timedelta(days=3),

        })

        cls.task_a.write({
            "manual_progress": 20.0,
        })

        cls.unassigned_task = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({

            "name": "PC101 Unassigned Task",

            "workspace_id":
                cls.project_a.id,

            "priority": "normal",

            "deadline":
                now - timedelta(days=2),

        })

        cls.unassigned_task.write({
            "manual_progress": 60.0,
        })

        cls.hidden_task = cls._as_user(
            cls.Task,
            cls.second_manager,
        ).create({

            "name": "PC101 PRIVATE OTHER PROJECT",

            "workspace_id":
                cls.project_b.id,

            "priority": "urgent",

            "deadline":
                now - timedelta(days=3),

        })

    def _service(
        self,
        user,
        companies=None,
    ):

        return self._as_user(

            self.env[
                "project.dashboard.service"
            ],

            user,

            companies=companies,

        )

    def _dashboard(
        self,
        user,
        scope=None,
        companies=None,
    ):

        return self._service(
            user,
            companies,
        ).pc_get_dashboard(
            scope,
        )

    def test_01_platform_owner_totals(self):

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

        Company = self._as_user(
            self.Company,
            self.owner,
        )

        self.assertEqual(

            data["project_count"],

            Workspace.search_count([
                ("active", "=", True),
            ]),

        )

        self.assertEqual(

            data["task_summary"]["total"],

            Task.search_count([
                (
                    "workspace_id.active",
                    "=",
                    True,
                ),
            ]),

        )

        self.assertEqual(

            data["company_count"],

            Company.search_count([]),

        )

        self.assertEqual(

            sum(
                row["count"]
                for row in
                data["projects_by_company"]
            ),

            data["project_count"],

        )

    def test_02_company_admin_metadata_only(self):

        data = self._dashboard(
            self.admin,
            "company",
        )

        self.assertEqual(
            data["company_count"],
            1,
        )

        self.assertEqual(
            data["registration_count"],
            2,
        )

        self.assertNotIn(
            "task_summary",
            data,
        )

        self.assertNotIn(
            "progress_summary",
            data,
        )

    def test_03_company_admin_wrong_company(self):

        data = self._dashboard(

            self.admin,

            "company",

            companies=self.company_b,

        )

        self.assertEqual(
            data["company_count"],
            0,
        )

        self.assertEqual(
            data["registration_count"],
            0,
        )

        self.assertFalse(
            data["registrations_by_company"],
        )

    def test_04_manager_scope(self):

        data = self._dashboard(
            self.manager,
            "managed",
        )

        self.assertEqual(
            data["project_count"],
            1,
        )

        self.assertEqual(
            data["task_summary"]["total"],
            2,
        )

        self.assertEqual(
            data["task_summary"]["by_priority"],
            {
                "high": 1,
                "normal": 1,
            },
        )

    def test_05_member_personal_scope(self):

        data = self._dashboard(
            self.member,
            "personal",
        )

        self.assertEqual(
            data["project_count"],
            1,
        )

        self.assertEqual(
            data["task_summary"]["total"],
            1,
        )

        self.assertNotIn(
            "progress_summary",
            data,
        )

    def test_06_deadline_statistics(self):

        manager_data = self._dashboard(
            self.manager,
            "managed",
        )

        member_data = self._dashboard(
            self.member,
            "personal",
        )

        self.assertEqual(
            manager_data[
                "task_summary"
            ]["overdue"],
            1,
        )

        self.assertEqual(
            manager_data[
                "task_summary"
            ]["upcoming"],
            1,
        )

        self.assertEqual(
            member_data[
                "task_summary"
            ]["overdue"],
            0,
        )

        self.assertEqual(
            member_data[
                "task_summary"
            ]["upcoming"],
            1,
        )

    def test_07_outsider_has_no_statistics(self):

        data = self._dashboard(
            self.outsider,
            "personal",
        )

        self.assertEqual(
            data["project_count"],
            0,
        )

        self.assertEqual(
            data["task_summary"]["total"],
            0,
        )

        self.assertEqual(
            data["task_summary"]["overdue"],
            0,
        )

    def test_08_member_selected_company_isolation(self):

        data = self._dashboard(

            self.member,

            "personal",

            companies=self.company_b,

        )

        self.assertEqual(
            data["project_count"],
            0,
        )

        self.assertEqual(
            data["task_summary"]["total"],
            0,
        )

    def test_09_forged_reporting_scope(self):

        service = self._service(
            self.member,
        )

        for scope in (
            "platform",
            "company",
            "managed",
            "invalid",
            True,
            [],
        ):

            with self.subTest(scope=scope):

                with self.assertRaises(
                    AccessError,
                ):

                    service.pc_get_dashboard(
                        scope,
                    )

    def test_10_multiple_authorized_scopes(self):

        data = self._dashboard(
            self.manager,
        )

        self.assertEqual(
            data["scope"],
            "managed",
        )

        self.assertIn(
            "personal",
            data["available_scopes"],
        )

        personal = self._dashboard(
            self.manager,
            "personal",
        )

        self.assertEqual(
            personal["task_summary"]["total"],
            0,
        )

    def test_11_hierarchy_progress(self):

        data = self._dashboard(
            self.manager,
            "managed",
        )

        self.assertEqual(

            data["progress_summary"][
                "eligible_leaf_count"
            ],

            2,

        )

        self.assertAlmostEqual(

            data["progress_summary"][
                "progress"
            ],

            40.0,

            places=2,

        )

        Task = self._as_user(
            self.Task,
            self.manager,
        )

        child_a = Task.create({

            "name": "PC101 Child A",

            "workspace_id":
                self.project_a.id,

            "parent_task_id":
                self.task_a.id,

        })

        child_a.write({
            "manual_progress": 25.0,
        })

        child_b = Task.create({

            "name": "PC101 Child B",

            "workspace_id":
                self.project_a.id,

            "parent_task_id":
                self.task_a.id,

        })

        child_b.write({
            "manual_progress": 75.0,
        })

        data = self._dashboard(
            self.manager,
            "managed",
        )

        self.assertEqual(

            data["progress_summary"][
                "eligible_leaf_count"
            ],

            3,

        )

        self.assertAlmostEqual(

            data["progress_summary"][
                "progress"
            ],

            53.33,

            places=2,

        )

        child_a.action_transition(
            "cancelled",
        )

        data = self._dashboard(
            self.manager,
            "managed",
        )

        self.assertEqual(

            data["progress_summary"][
                "eligible_leaf_count"
            ],

            2,

        )

        self.assertAlmostEqual(

            data["progress_summary"][
                "progress"
            ],

            67.5,

            places=2,

        )

    def test_12_membership_revocation(self):

        before = self._dashboard(
            self.member,
            "personal",
        )

        self.assertEqual(
            before["task_summary"]["total"],
            1,
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(

            self.member.id,

            "Dashboard reporting revocation",

        )

        after = self._dashboard(
            self.member,
            "personal",
        )

        self.assertEqual(
            after["project_count"],
            0,
        )

        self.assertEqual(
            after["task_summary"]["total"],
            0,
        )

    def test_13_hidden_project_non_inference(self):

        before = self._dashboard(
            self.member,
            "personal",
        )

        self._as_user(
            self.Task,
            self.second_manager,
        ).create({

            "name": "Additional confidential task",

            "workspace_id":
                self.project_b.id,

            "priority": "critical",

        })

        after = self._dashboard(
            self.member,
            "personal",
        )

        self.assertEqual(

            before["task_summary"],

            after["task_summary"],

        )

        self.assertEqual(

            before["project_states"],

            after["project_states"],

        )

        self.assertEqual(

            before["project_count"],

            after["project_count"],

        )

    def test_14_client_reporting_fail_closed(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(

            self.client.id,

            "client",

            "Client dashboard eligibility test",

        )

        project.action_activate_member(

            self.client.id,

            "Client dashboard activation",

        )

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertFalse(
            data["available"],
        )

        self.assertNotIn(
            "task_summary",
            data,
        )

        self.assertNotIn(
            "project_count",
            data,
        )

        with self.assertRaises(AccessError):

            self._dashboard(
                self.client,
                "personal",
            )

    def test_15_elevation_does_not_grant_scope(self):

        service = self._service(
            self.member,
        ).sudo()

        with self.assertRaises(AccessError):

            service.pc_get_dashboard(
                "platform",
            )

    def test_16_invalid_company_context(self):

        service = self._service(
            self.outsider,
        ).with_context(

            allowed_company_ids=[
                self.company_b.id,
            ],

        )

        with self.assertRaises(AccessError):

            service.pc_get_dashboard(
                "personal",
            )

    def test_17_rpc_scope_authorization(self):

        self.authenticate(

            self.member.login,

            "pc4-test-password",

        )

        response = self.url_open(

            "/web/dataset/call_kw",

            json=self.build_rpc_payload({

                "model":
                    "project.dashboard.service",

                "method":
                    "pc_get_dashboard",

                "args": [
                    "platform",
                ],

                "kwargs": {},

            }),

        )

        self.assertEqual(
            response.status_code,
            200,
        )

        result = response.json()

        self.assertIn(
            "error",
            result,
        )

        self.assertNotIn(
            "result",
            result,
        )

    def test_18_private_aggregation_rpc_denied(self):

        self.authenticate(

            self.member.login,

            "pc4-test-password",

        )

        response = self.url_open(

            "/web/dataset/call_kw",

            json=self.build_rpc_payload({

                "model":
                    "project.dashboard.service",

                "method":
                    "_platform_dashboard",

                "args": [],

                "kwargs": {},

            }),

        )

        self.assertEqual(
            response.status_code,
            200,
        )

        result = response.json()

        self.assertIn(
            "error",
            result,
        )

        self.assertNotIn(
            "result",
            result,
        )