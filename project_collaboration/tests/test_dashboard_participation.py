from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_dashboard_participation",
)
class TestDashboardParticipation(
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

        cls.Snapshot = cls.env[
            "project.client.progress.snapshot"
        ]

        cls.client_two = cls._make_user(
            "client_two",
            "client",
            cls.company_a | cls.company_b,
        )

        manager_project = cls._as_user(
            cls.project_a,
            cls.manager,
        )

        for client in (
            cls.client,
            cls.client_two,
        ):

            manager_project.action_invite_member(
                client.id,
                "client",
                "Dashboard client invitation",
            )

            manager_project.action_activate_member(
                client.id,
                "Dashboard client activation",
            )

        cls.client_membership = cls.Membership.search([
            ("workspace_id", "=", cls.project_a.id),
            ("user_id", "=", cls.client.id),
        ], limit=1)

        cls.client_two_membership = (
            cls.Membership.search([
                (
                    "workspace_id",
                    "=",
                    cls.project_a.id,
                ),
                (
                    "user_id",
                    "=",
                    cls.client_two.id,
                ),
            ], limit=1)
        )

        other_project = cls._as_user(
            cls.project_b,
            cls.second_manager,
        )

        other_project.action_invite_member(
            cls.client_two.id,
            "client",
            "Other project client invitation",
        )

        other_project.action_activate_member(
            cls.client_two.id,
            "Other project client activation",
        )

        cls.other_client_membership = (
            cls.Membership.search([
                (
                    "workspace_id",
                    "=",
                    cls.project_b.id,
                ),
                (
                    "user_id",
                    "=",
                    cls.client_two.id,
                ),
            ], limit=1)
        )

        now = fields.Datetime.now()

        tasks = cls._as_user(
            cls.Task,
            cls.manager,
        )

        cls.task_a = tasks.create({
            "name": "PC103 Member Task",

            "workspace_id": cls.project_a.id,

            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],

            "priority": "high",

            "deadline": now + timedelta(days=3),
        })

        cls.task_b = tasks.create({
            "name": "PC103 Manager Task",

            "workspace_id": cls.project_a.id,

            "assigned_user_ids": [
                Command.set([cls.manager.id]),
            ],

            "priority": "normal",

            "deadline": now - timedelta(days=3),
        })

        cls.task_a.write({
            "manual_progress": 20.0,
        })

        cls.task_b.write({
            "manual_progress": 60.0,
        })

        cls.hidden_task = cls._as_user(
            cls.Task,
            cls.second_manager,
        ).create({
            "name": "PC103 SECRET OTHER PROJECT",

            "workspace_id": cls.project_b.id,

            "priority": "urgent",
        })

    # ==================================================
    # HELPERS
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

        return payload.get("data", payload)

    def _project_row(self, data, project):

        rows = [
            row

            for row in data["project_breakdown"]

            if row["workspace_id"] == project.id
        ]

        self.assertEqual(len(rows), 1)

        return rows[0]

    def _manager_project(self):

        return self._as_user(
            self.project_a,
            self.manager,
        )

    def _publish(self, membership=None):

        if membership is None:

            membership = self.client_membership

        return self._service(
            self.manager,
        ).pc_publish_client_progress(
            self.project_a.id,
            membership.id,
        )

    def _action_records(self, user, action):

        return self._as_user(
            self.env[action["res_model"]],
            user,
        ).with_context(
            action["context"]
        ).search(
            action["domain"]
        )

    def _rpc(
        self,
        model,
        method,
        args,
        kwargs=None,
    ):

        response = self.url_open(
            "/web/dataset/call_kw",

            json=self.build_rpc_payload({
                "model": model,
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
    # MANAGER REPORTING
    # ==================================================

    def test_01_managed_project_scope(self):

        data = self._dashboard(
            self.manager,
            "managed",
        )

        self.assertEqual(
            {
                row["workspace_id"]
                for row in data["project_breakdown"]
            },
            {self.project_a.id},
        )

        row = self._project_row(
            data,
            self.project_a,
        )

        self.assertEqual(row["task_count"], 2)

    def test_02_project_hierarchical_progress(self):

        data = self._dashboard(
            self.manager,
            "managed",
        )

        row = self._project_row(
            data,
            self.project_a,
        )

        self.assertAlmostEqual(
            row["progress"],
            40.0,
            places=2,
        )

        child = self._as_user(
            self.Task,
            self.manager,
        ).create({
            "name": "PC103 Progress Child",

            "workspace_id": self.project_a.id,

            "parent_task_id": self.task_a.id,
        })

        child.write({
            "manual_progress": 80.0,
        })

        row = self._project_row(
            self._dashboard(
                self.manager,
                "managed",
            ),
            self.project_a,
        )

        self.assertEqual(
            row["eligible_leaf_count"],
            2,
        )

        self.assertAlmostEqual(
            row["progress"],
            70.0,
            places=2,
        )

        child.action_transition("cancelled")

        row = self._project_row(
            self._dashboard(
                self.manager,
                "managed",
            ),
            self.project_a,
        )

        self.assertAlmostEqual(
            row["progress"],
            60.0,
            places=2,
        )

    def test_03_project_task_metrics(self):

        data = self._dashboard(
            self.manager,
            "managed",
        )

        row = self._project_row(
            data,
            self.project_a,
        )

        self.assertEqual(
            row["task_states"]["new"],
            2,
        )

        self.assertEqual(
            row["task_priorities"]["high"],
            1,
        )

        self.assertEqual(
            row["overdue_task_count"],
            1,
        )

        self.assertEqual(
            row["upcoming_task_count"],
            1,
        )

        self.assertEqual(
            {
                task["task_id"]
                for task in data[
                    "upcoming_deadlines"
                ]
            },
            {self.task_a.id},
        )

    def test_04_multi_assignee_workload(self):

        self.task_b.write({
            "assigned_user_ids": [
                Command.link(self.member.id),
            ],
        })

        data = self._dashboard(
            self.manager,
            "managed",
        )

        workload = {
            row["user_id"]: row

            for row in data[
                "team_workload"
            ]["members"]
        }

        self.assertEqual(
            workload[
                self.member.id
            ]["open_task_count"],
            2,
        )

        self.assertEqual(
            workload[
                self.manager.id
            ]["open_task_count"],
            1,
        )

        self.assertEqual(
            workload[
                self.member.id
            ]["overdue_task_count"],
            1,
        )

        row = self._project_row(
            data,
            self.project_a,
        )

        # Three assignments, but only two tasks.

        self.assertEqual(
            row["task_count"],
            2,
        )

    # ==================================================
    # PERSONAL REPORTING
    # ==================================================

    def test_05_personal_assigned_task_metrics(self):

        data = self._dashboard(
            self.member,
            "personal",
        )

        row = self._project_row(
            data,
            self.project_a,
        )

        self.assertEqual(row["task_count"], 1)

        self.assertEqual(
            row["overdue_task_count"],
            0,
        )

        self.assertEqual(
            row["upcoming_task_count"],
            1,
        )

        self.assertNotIn("progress", row)

        self.assertNotIn(
            "team_workload",
            data,
        )

    def test_06_private_task_growth_not_disclosed(
        self,
    ):

        before = self._dashboard(
            self.member,
            "personal",
        )

        self._as_user(
            self.Task,
            self.second_manager,
        ).create({
            "name": "PC103 ANOTHER SECRET",

            "workspace_id": self.project_b.id,

            "priority": "critical",
        })

        after = self._dashboard(
            self.member,
            "personal",
        )

        before.pop("generated_at", None)
        after.pop("generated_at", None)

        self.assertEqual(before, after)

    def test_07_manager_member_only_project(self):

        project = self._as_user(
            self.project_b,
            self.second_manager,
        )

        project.action_invite_member(
            self.manager.id,
            "member",
            "Participation scope test",
        )

        project.action_activate_member(
            self.manager.id,
            "Participation scope activation",
        )

        managed = self._dashboard(
            self.manager,
            "managed",
        )

        personal = self._dashboard(
            self.manager,
            "personal",
        )

        self.assertEqual(
            {
                row["workspace_id"]
                for row in managed[
                    "project_breakdown"
                ]
            },
            {self.project_a.id},
        )

        self.assertEqual(
            {
                row["workspace_id"]
                for row in personal[
                    "project_breakdown"
                ]
            },
            {
                self.project_a.id,
                self.project_b.id,
            },
        )

    # ==================================================
    # SECURE DRILL-DOWN
    # ==================================================

    def test_08_manager_project_drilldown(self):

        action = self._service(
            self.manager,
        ).pc_get_dashboard_action(
            "managed",
            "tasks",
            workspace_id=self.project_a.id,
        )

        result = self._action_records(
            self.manager,
            action,
        )

        self.assertEqual(
            set(result.ids),
            {
                self.task_a.id,
                self.task_b.id,
            },
        )

    def test_09_personal_task_drilldown(self):

        action = self._service(
            self.member,
        ).pc_get_dashboard_action(
            "personal",
            "tasks",
        )

        result = self._action_records(
            self.member,
            action,
        )

        self.assertEqual(
            result.ids,
            [self.task_a.id],
        )

    def test_10_forged_scope_project_company(self):

        manager_service = self._service(
            self.manager,
        )

        with self.assertRaises(AccessError):

            manager_service.pc_get_dashboard_action(
                "managed",
                "tasks",
                workspace_id=self.project_b.id,
            )

        with self.assertRaises(AccessError):

            manager_service.pc_get_dashboard_action(
                "managed",
                "tasks",
                company_id=self.company_b.id,
            )

        with self.assertRaises(AccessError):

            self._service(
                self.member,
            ).pc_get_dashboard_action(
                "managed",
                "tasks",
            )

    def test_11_member_revocation_blocks_reporting(
        self,
    ):

        service = self._service(
            self.member,
        )

        action = service.pc_get_dashboard_action(
            "personal",
            "tasks",
        )

        self._manager_project().action_suspend_member(
            self.member.id,
            "Dashboard revocation test",
        )

        data = self._dashboard(
            self.member,
            "personal",
        )

        self.assertEqual(
            data["project_breakdown"],
            [],
        )

        self.assertFalse(
            self._action_records(
                self.member,
                action,
            )
        )

    # ==================================================
    # CLIENT PUBLICATION
    # ==================================================

    def test_12_client_without_publication(self):

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertFalse(
            data["available"],
        )

    def test_13_publish_authorized_progress(self):

        result = self._publish()

        self.assertTrue(
            result["published"],
        )

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertTrue(
            data["available"],
        )

        self.assertEqual(
            len(data["projects"]),
            1,
        )

        row = data["projects"][0]

        self.assertEqual(
            set(row),
            {
                "project_name",
                "progress",
                "published_at",
            },
        )

        self.assertAlmostEqual(
            row["progress"],
            40.0,
            places=2,
        )

    def test_14_publication_is_recipient_specific(
        self,
    ):

        self._publish()

        data = self._dashboard(
            self.client_two,
            "client",
        )

        self.assertFalse(
            data["available"],
        )

    def test_15_cross_project_publication_rejected(
        self,
    ):

        service = self._service(
            self.manager,
        )

        candidates = (
            service.pc_get_client_publication_candidates(
                self.project_a.id
            )
        )

        self.assertEqual(
            {
                row["membership_id"]
                for row in candidates
            },
            {
                self.client_membership.id,
                self.client_two_membership.id,
            },
        )

        with self.assertRaises(AccessError):

            service.pc_publish_client_progress(
                self.project_a.id,
                self.other_client_membership.id,
            )

    def test_16_non_manager_cannot_publish(self):

        for user in (
            self.member,
            self.admin,
            self.client,
            self.outsider,
            self.owner,
        ):

            with self.subTest(user=user.login):

                with self.assertRaises(AccessError):

                    self._service(
                        user,
                    ).pc_publish_client_progress(
                        self.project_a.id,
                        self.client_membership.id,
                    )

    def test_17_snapshot_remains_frozen(self):

        self._publish()

        self.task_a.write({
            "manual_progress": 80.0,
        })

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertAlmostEqual(
            data["projects"][0]["progress"],
            40.0,
            places=2,
        )

        self._publish()

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertAlmostEqual(
            data["projects"][0]["progress"],
            70.0,
            places=2,
        )

        self.assertEqual(
            self.Snapshot.search_count([
                (
                    "membership_id",
                    "=",
                    self.client_membership.id,
                ),
            ]),
            1,
        )

    def test_18_manual_revocation_is_idempotent(self):

        self._publish()

        service = self._service(
            self.manager,
        )

        for attempt in range(2):

            result = (
                service.pc_revoke_client_progress(
                    self.project_a.id,
                    self.client_membership.id,
                )
            )

            self.assertFalse(
                result["published"],
            )

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertFalse(data["available"])

    def test_19_suspension_and_reactivation(self):

        self._publish()

        self._manager_project().action_suspend_member(
            self.client.id,
            "Client publication suspension",
        )

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertFalse(data["available"])

        snapshot = self.Snapshot.search([
            (
                "membership_id",
                "=",
                self.client_membership.id,
            ),
        ], limit=1)

        self.assertTrue(snapshot.revoked_at)

        # Trusted fixture operation to exercise the
        # membership write hook on reactivation.
        #
        # Production users must continue using the
        # controlled membership lifecycle methods.

        self.client_membership.sudo().write({
            "state": "active",
        })

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertFalse(data["available"])

        self._publish()

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertTrue(data["available"])

    def test_20_removal_revokes_publication(self):

        self._publish()

        self._manager_project().action_remove_member(
            self.client.id,
            "Client publication removal",
        )

        data = self._dashboard(
            self.client,
            "client",
        )

        self.assertFalse(data["available"])

        snapshot = self.Snapshot.search([
            (
                "membership_id",
                "=",
                self.client_membership.id,
            ),
        ], limit=1)

        self.assertTrue(snapshot.revoked_at)

        with self.assertRaises(AccessError):

            self._publish()

    def test_21_client_company_context(self):

        self._publish(
            self.client_two_membership,
        )

        allowed = self._dashboard(
            self.client_two,
            "client",
            self.company_a,
        )

        self.assertTrue(
            allowed["available"],
        )

        denied = self._dashboard(
            self.client_two,
            "client",
            self.company_b,
        )

        self.assertFalse(
            denied["available"],
        )

    # ==================================================
    # DIRECT MODEL SECURITY
    # ==================================================

    def test_22_client_direct_storage_access_denied(
        self,
    ):

        self._publish()

        snapshot = self.Snapshot.search([
            (
                "membership_id",
                "=",
                self.client_membership.id,
            ),
        ], limit=1)

        target = self._as_user(
            snapshot,
            self.client,
        )

        with self.assertRaises(AccessError):

            target.read(["progress"])

        with self.assertRaises(AccessError):

            target.write({
                "progress": 100.0,
            })

        with self.assertRaises(AccessError):

            self._as_user(
                self.Task,
                self.client,
            ).search_count([])

        with self.assertRaises(AccessError):

            self._as_user(
                self.Workspace,
                self.client,
            ).search_count([])

    # ==================================================
    # HTTP AND RPC
    # ==================================================

    def test_23_client_rpc_security(self):

        self._publish()

        self.authenticate(
            self.client.login,
            "pc4-test-password",
        )

        allowed = self._rpc(
            "project.dashboard.service",
            "pc_get_dashboard",
            ["client"],
        )

        self.assertNotIn(
            "error",
            allowed,
            allowed,
        )

        for method, args in (
            (
                "pc_publish_client_progress",
                [
                    self.project_a.id,
                    self.client_membership.id,
                ],
            ),
            (
                "pc_get_dashboard_action",
                ["managed", "tasks"],
            ),
            (
                "_pc_publication_memberships",
                [],
            ),
        ):

            denied = self._rpc(
                "project.dashboard.service",
                method,
                args,
            )

            self.assertIn(
                "error",
                denied,
                denied,
            )

        storage = self._rpc(
            "project.client.progress.snapshot",
            "search_read",
            [[]],
            {
                "fields": ["progress"],
            },
        )

        self.assertIn(
            "error",
            storage,
            storage,
        )

    def test_24_client_existing_session_revocation(
        self,
    ):

        self._publish()

        self.authenticate(
            self.client.login,
            "pc4-test-password",
        )

        before = self._rpc(
            "project.dashboard.service",
            "pc_get_dashboard",
            ["client"],
        )

        self.assertNotIn(
            "error",
            before,
        )

        before_data = before["result"].get(
            "data",
            before["result"],
        )

        self.assertTrue(
            before_data["available"],
        )

        self._manager_project().action_suspend_member(
            self.client.id,
            "Existing client session revocation",
        )

        after = self._rpc(
            "project.dashboard.service",
            "pc_get_dashboard",
            ["client"],
        )

        self.assertNotIn(
            "error",
            after,
        )

        after_data = after["result"].get(
            "data",
            after["result"],
        )

        self.assertFalse(
            after_data["available"],
        )