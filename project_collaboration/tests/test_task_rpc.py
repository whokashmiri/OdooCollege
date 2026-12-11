
from odoo import Command
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_task_rpc")
class TestTaskRPC(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Task = cls.env["project.task.item"]

        cls.task_secret = (
            "PC5-RPC-TASK-CONTENT-73182"
        )

        cls.task = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "RPC Security Task",
            "workspace_id": cls.project_a.id,
            "description": cls.task_secret,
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

    def _rpc(self, model, method, args, kwargs=None):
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

        error_data = response["error"].get(
            "data",
            {},
        )

        self.assertIn(
            error_data.get("name"),
            [
                "odoo.exceptions.AccessError",
                "odoo.exceptions.AccessDenied",
            ],
            response,
        )

    def test_01_active_member_read(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.task.item",
            "read",
            [
                [self.task.id],
                ["description"],
            ],
        )

        self.assertNotIn(
            "error",
            response,
        )

        self.assertEqual(
            response["result"][0]["description"],
            self.task_secret,
        )

    def test_02_company_admin_denied(self):
        self._login_as(self.admin)

        response = self._rpc(
            "project.task.item",
            "read",
            [
                [self.task.id],
                ["description"],
            ],
        )

        self._assert_denied(response)

    def test_03_outsider_search_denied(self):
        self._login_as(self.outsider)

        response = self._rpc(
            "project.task.item",
            "search_read",
            [
                [("id", "=", self.task.id)],
                ["name", "description"],
            ],
        )

        self.assertNotIn(
            "error",
            response,
        )

        self.assertEqual(
            response["result"],
            [],
        )

    def test_04_direct_workflow_bypass_denied(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.task.item",
            "write",
            [
                [self.task.id],
                {
                    "state": "completed",
                    "progress": 100.0,
                },
            ],
        )

        self._assert_denied(response)

    def test_05_existing_session_revocation(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.task.item",
            "read",
            [
                [self.task.id],
                ["description"],
            ],
        )

        self.assertNotIn("error", response)

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_suspend_member(
            self.member.id,
            "Task RPC revocation verification",
        )

        self.env.flush_all()

        self.assertFalse(
            self.task.assigned_user_ids
        )

        response = self._rpc(
            "project.task.item",
            "read",
            [
                [self.task.id],
                ["description"],
            ],
        )

        self._assert_denied(response)
