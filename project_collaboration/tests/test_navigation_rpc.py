
from odoo import Command
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_navigation_rpc",
)
class TestNavigationRPC(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Task = cls.env["project.task.item"]

        cls.secret = "PC7-RPC-SECRET-85931"

        cls.task = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "Protected RPC Task",
            "workspace_id": cls.project_a.id,
            "description": cls.secret,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

    def _login_as(self, user):
        self.authenticate(
            user.login,
            "pc4-test-password",
        )

        self.assertEqual(
            self.session.uid,
            user.id,
        )

    def _rpc(
        self,
        model,
        method,
        args,
        kwargs=None,
    ):
        payload = self.build_rpc_payload({
            "model": model,
            "method": method,
            "args": args,
            "kwargs": kwargs or {},
        })

        response = self.url_open(
            "/web/dataset/call_kw",
            json=payload,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        return response.json()

    def _assert_denied(self, response):
        self.assertIn(
            "error",
            response,
            response,
        )

        self.assertIn(
            response["error"].get(
                "data", {}
            ).get("name"),
            [
                "odoo.exceptions.AccessError",
                "odoo.exceptions.AccessDenied",
            ],
            response,
        )

    def _assert_success(self, response):
        self.assertNotIn(
            "error",
            response,
        )

        return response["result"]

    def test_01_member_roster_read(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.workspace",
            "read",
            [
                [self.project_a.id],
                [
                    "active_participant_roster",
                    "active_participant_count",
                ],
            ],
        )

        result = self._assert_success(response)[0]

        self.assertEqual(
            result["active_participant_count"],
            2,
        )

        self.assertIn(
            self.manager.name,
            result["active_participant_roster"],
        )

    def test_02_outsider_project_selector(self):
        self._login_as(self.outsider)

        response = self._rpc(
            "project.workspace",
            "name_search",
            [],
            {
                "name": self.project_a.name,
                "operator": "=",
            },
        )

        result = self._assert_success(response)

        self.assertNotIn(
            self.project_a.id,
            [
                record_id
                for record_id, label in result
            ],
        )

    def test_03_outsider_task_selector(self):
        self._login_as(self.outsider)

        response = self._rpc(
            "project.task.item",
            "name_search",
            [],
            {
                "name": self.task.name,
                "operator": "=",
            },
        )

        result = self._assert_success(response)

        self.assertNotIn(
            self.task.id,
            [
                record_id
                for record_id, label in result
            ],
        )

    def test_04_client_cannot_read_internal_content(self):
        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "Client disclosure test",
        )

        project.action_activate_member(
            self.client.id,
            "Activate test client",
        )

        self.env.flush_all()

        self._login_as(self.client)

        workspace_response = self._rpc(
            "project.workspace",
            "read",
            [
                [self.project_a.id],
                [
                    "description",
                    "active_participant_roster",
                    "progress",
                ],
            ],
        )

        self._assert_denied(workspace_response)

        task_response = self._rpc(
            "project.task.item",
            "read",
            [
                [self.task.id],
                [
                    "description",
                    "assignment_history",
                ],
            ],
        )

        self._assert_denied(task_response)

    def test_05_admin_indirect_roster_disclosure(self):
        self._login_as(self.admin)

        response = self._rpc(
            "project.workspace.member",
            "web_read",
            [
                [self.membership.id],
                {
                    "workspace_id": {
                        "fields": {
                            "active_participant_roster": {},
                            "description": {},
                            "progress": {},
                            "task_ids": {
                                "fields": {
                                    "description": {},
                                },
                            },
                        },
                    },
                },
            ],
        )

        if "error" in response:
            self._assert_denied(response)

        else:
            result = response["result"]

            self.assertNotIn(
                self.secret,
                str(result),
            )

            for record in result:
                workspace = record.get(
                    "workspace_id"
                )

                if isinstance(workspace, dict):
                    for protected_field in (
                        "active_participant_roster",
                        "description",
                        "progress",
                        "task_ids",
                    ):
                        self.assertNotIn(
                            protected_field,
                            workspace,
                        )

    def test_06_candidate_selector_cannot_be_bypassed(self):
        self._login_as(self.manager)

        candidates = self._rpc(
            "project.workspace",
            "search_read",
            [
                [
                    (
                        "is_task_creation_candidate",
                        "=",
                        True,
                    ),
                ],
                ["name"],
            ],
        )

        result = self._assert_success(candidates)

        self.assertNotIn(
            self.project_b.id,
            [
                record["id"]
                for record in result
            ],
        )

        forged_creation = self._rpc(
            "project.task.item",
            "create",
            [{
                "name": "Forged Cross-Project Task",
                "workspace_id": self.project_b.id,
            }],
        )

        self._assert_denied(forged_creation)

    def test_07_member_cannot_forge_workflow(self):
        manager_task = self._as_user(
            self.task,
            self.manager,
        )

        manager_task.action_transition("to_do")
        manager_task.action_transition("in_progress")
        manager_task.action_transition("in_review")

        self.env.flush_all()

        self._login_as(self.member)

        response = self._rpc(
            "project.task.item",
            "action_workflow",
            [
                [self.task.id],
            ],
            {
                "context": {
                    "allowed_company_ids": [
                        self.company_a.id,
                    ],
                    "task_target_state": "completed",
                },
            },
        )

        self._assert_denied(response)

    def test_08_revoked_session_loses_navigation(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.workspace",
            "action_open_tasks",
            [
                [self.project_a.id],
            ],
        )

        self._assert_success(response)

        self._as_user(
            self.project_a,
            self.manager,
        ).action_suspend_member(
            self.member.id,
            "PC7 session revocation",
        )

        self.env.flush_all()

        for model, method, args in (
            (
                "project.workspace",
                "action_open_tasks",
                [[self.project_a.id]],
            ),
            (
                "project.workspace",
                "read",
                [
                    [self.project_a.id],
                    ["active_participant_roster"],
                ],
            ),
            (
                "project.task.item",
                "action_open_project",
                [[self.task.id]],
            ),
        ):
            response = self._rpc(
                model,
                method,
                args,
            )

            self._assert_denied(response)
