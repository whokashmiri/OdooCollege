from odoo.tests import HttpCase, tagged

from .test_release_security import ReleaseSecurityFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_release_security",
)
class TestReleaseRPC(
    ReleaseSecurityFixtureMixin,
    HttpCase,
):

    def _login(self, user):

        self.authenticate(
            user.login,
            "pc4-test-password",
        )

        self.assertEqual(
            self.session.uid,
            user.id,
        )

    def _json(self, route, params):

        response = self.url_open(
            route,
            json=self.build_rpc_payload(params),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()

    def _rpc(
        self,
        model,
        method,
        args=None,
        kwargs=None,
    ):

        return self._json(
            "/web/dataset/call_kw",
            {
                "model": model,
                "method": method,
                "args": args or [],
                "kwargs": kwargs or {},
            },
        )

    def _ok(self, response):

        self.assertNotIn(
            "error",
            response,
            response,
        )

        self.assertIn(
            "result",
            response,
            response,
        )

        return response["result"]

    def _denied(self, response):

        self.assertIn(
            "error",
            response,
            response,
        )

        error = response["error"]

        self.assertIn(
            error.get("data", {}).get("name"),
            (
                "odoo.exceptions.AccessError",
                "werkzeug.exceptions.NotFound",
            ),
            response,
        )

        self.assertNotIn(
            "result",
            response,
            response,
        )

    # ==================================================
    # DIRECT RECORD ACCESS
    # ==================================================

    def test_01_rpc_search_read_and_guessed_ids(self):

        self._login(self.member)

        task_ids = [
            self.task_a.id,
            self.task_b.id,
            self.task_c.id,
        ]

        context = {
            "allowed_company_ids": [
                self.company_a.id,
                self.company_b.id,
            ],
        }

        domain = [
            ("id", "in", task_ids),
        ]

        rows = self._ok(
            self._rpc(
                "project.task.item",
                "search_read",
                [domain],
                {
                    "fields": [
                        "id",
                        "name",
                        "workspace_id",
                    ],
                    "context": context,
                },
            )
        )

        self.assertEqual(
            {row["id"] for row in rows},
            {self.task_a.id},
        )

        results = self._ok(
            self._rpc(
                "project.task.item",
                "name_search",
                [],
                {
                    "name": "PC11",
                    "domain": domain,
                    "context": context,
                },
            )
        )

        self.assertEqual(
            {row[0] for row in results},
            {self.task_a.id},
        )

        for hidden_task in (
            self.task_b,
            self.task_c,
        ):

            with self.subTest(task=hidden_task.id):

                self._denied(
                    self._rpc(
                        "project.task.item",
                        "read",
                        [[hidden_task.id]],
                        {
                            "fields": ["name"],
                            "context": context,
                        },
                    )
                )

        self._denied(
            self._rpc(
                "project.task.item",
                "read",
                [[
                    self.task_a.id,
                    self.task_b.id,
                ]],
                {
                    "fields": ["name"],
                    "context": context,
                },
            )
        )

    # ==================================================
    # FORGED PARAMETERS AND PUBLIC METHODS
    # ==================================================

    def test_02_rpc_privilege_manipulation(self):

        self._login(self.member)

        # A project member cannot directly promote
        # their membership role.

        self._denied(
            self._rpc(
                "project.workspace.member",
                "write",
                [
                    [self.membership.id],
                    {
                        "role": "manager",
                    },
                ],
            )
        )

        # A project member cannot manipulate protected
        # workflow fields directly.

        self._denied(
            self._rpc(
                "project.task.item",
                "write",
                [
                    [self.task_a.id],
                    {
                        "state": "completed",
                    },
                ],
            )
        )

        # A personal reporting scope cannot be converted
        # into a platform-wide reporting scope.

        self._denied(
            self._rpc(
                "project.dashboard.service",
                "pc_get_dashboard_ui",
                ["platform"],
            )
        )

        # A valid dashboard metric must not permit
        # a foreign project identifier.

        self._denied(
            self._rpc(
                "project.dashboard.service",
                "pc_get_dashboard_action",
                [
                    "personal",
                    "tasks",
                ],
                {
                    "workspace_id": self.project_b.id,
                },
            )
        )

        self.env.invalidate_all()

        self.assertEqual(
            self.membership.role,
            "member",
        )

        self.assertEqual(
            self.task_a.state,
            "new",
        )

    # ==================================================
    # REVOCATION WITHOUT LOGOUT OR REAUTHENTICATION
    # ==================================================

    def test_03_revocation_in_existing_http_session(self):

        self._login(self.member)

        domain = [
            ("id", "=", self.task_a.id),
        ]

        before = self._ok(
            self._rpc(
                "project.task.item",
                "search_read",
                [domain],
                {
                    "fields": ["id", "name"],
                },
            )
        )

        self.assertEqual(
            [row["id"] for row in before],
            [self.task_a.id],
        )

        discussion_before = self._ok(
            self._json(
                "/mail/thread/messages",
                {
                    "thread_model": "discuss.channel",
                    "thread_id": self.channel_a.id,
                    "fetch_params": {},
                },
            )
        )

        self.assertIn(
            self.discussion_message.id,
            discussion_before["messages"],
        )

        # Revoke membership without logging out
        # the authenticated HTTP session.

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "Phase 11 HTTP session revocation",
        )

        self.assertEqual(
            self.session.uid,
            self.member.id,
        )

        after = self._ok(
            self._rpc(
                "project.task.item",
                "search_read",
                [domain],
                {
                    "fields": ["id", "name"],
                },
            )
        )

        self.assertEqual(after, [])

        self._denied(
            self._json(
                "/mail/thread/messages",
                {
                    "thread_model": "discuss.channel",
                    "thread_id": self.channel_a.id,
                    "fetch_params": {},
                },
            )
        )

        for message in (
            self.discussion_message,
            self.task_message,
        ):

            self._denied(
                self._rpc(
                    "mail.message",
                    "read",
                    [[message.id]],
                    {
                        "fields": ["body"],
                    },
                )
            )

        dashboard = self._ok(
            self._rpc(
                "project.dashboard.service",
                "pc_get_dashboard_ui",
                ["personal"],
            )
        )

        self.assertNotIn(
            self.project_a.id,
            [
                row["workspace_id"]
                for row in dashboard["project_rows"]
            ],
        )