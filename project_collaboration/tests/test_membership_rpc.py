
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_membership_rpc")
class TestMembershipRPC(
    MembershipFixtureMixin,
    HttpCase,
):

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

    def _assert_rpc_denied(self, response):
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

    def test_01_active_member_can_read(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.workspace",
            "read",
            [
                [self.project_a.id],
                ["name", "description"],
            ],
        )

        self.assertNotIn(
            "error",
            response,
            response,
        )

        self.assertEqual(
            response["result"][0]["description"],
            self.secret,
        )

    def test_02_outsider_direct_record_denied(self):
        self._login_as(self.outsider)

        response = self._rpc(
            "project.workspace",
            "read",
            [
                [self.project_a.id],
                ["description"],
            ],
        )

        self._assert_rpc_denied(response)

    def test_03_cross_project_invitation_denied(self):
        self._login_as(self.manager)

        response = self._rpc(
            "project.workspace",
            "action_invite_member",
            [
                [self.project_b.id],
                self.outsider.id,
                "member",
                "Unauthorized RPC invitation",
            ],
        )

        self._assert_rpc_denied(response)

    def test_04_direct_membership_promotion_denied(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.workspace.member",
            "write",
            [
                [self.membership.id],
                {
                    "role": "manager",
                    "state": "active",
                },
            ],
        )

        self._assert_rpc_denied(response)

    def test_05_existing_session_loses_access(self):
        self._login_as(self.member)

        response = self._rpc(
            "project.workspace",
            "read",
            [
                [self.project_a.id],
                ["description"],
            ],
        )

        self.assertNotIn("error", response)

        manager_project = self._as_user(
            self.project_a,
            self.manager,
        )

        manager_project.action_suspend_member(
            self.member.id,
            "RPC session revocation test",
        )

        self.env.flush_all()

        # Keep the existing member HTTP session.
        # Do not authenticate again.
        response = self._rpc(
            "project.workspace",
            "read",
            [
                [self.project_a.id],
                ["description"],
            ],
        )

        self._assert_rpc_denied(response)
