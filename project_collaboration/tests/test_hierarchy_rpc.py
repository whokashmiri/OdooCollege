
from odoo import Command
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_hierarchy_rpc",
)
class TestHierarchyRPC(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        Task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        )

        cls.root = Task.create({
            "name": "RPC Root Task",
            "workspace_id": cls.project_a.id,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

        cls.child = Task.create({
            "name": "RPC Child Task",
            "workspace_id": cls.project_a.id,
            "parent_task_id": cls.root.id,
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

    def _rpc(self, method, args):
        payload = self.build_rpc_payload({
            "model": "project.task.item",
            "method": method,
            "args": args,
            "kwargs": {},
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

    def _assert_error(self, response, expected):
        self.assertIn(
            "error",
            response,
            response,
        )

        self.assertEqual(
            response["error"].get(
                "data", {}
            ).get("name"),
            expected,
            response,
        )

    def test_01_member_cannot_reparent_task(self):
        self._login_as(self.member)

        response = self._rpc(
            "write",
            [
                [self.child.id],
                {"parent_task_id": False},
            ],
        )

        self._assert_error(
            response,
            "odoo.exceptions.AccessError",
        )

    def test_02_outsider_cannot_read_subtask(self):
        self._login_as(self.outsider)

        response = self._rpc(
            "read",
            [
                [self.child.id],
                ["name", "progress", "parent_task_id"],
            ],
        )

        self._assert_error(
            response,
            "odoo.exceptions.AccessError",
        )

    def test_03_manager_cannot_create_cycle(self):
        self._login_as(self.manager)

        response = self._rpc(
            "write",
            [
                [self.root.id],
                {"parent_task_id": self.child.id},
            ],
        )

        self._assert_error(
            response,
            "odoo.exceptions.ValidationError",
        )
