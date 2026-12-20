import json

from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_chatter_ui_http",
)
class TestTaskChatterUIHTTP(
    MembershipFixtureMixin,
    HttpCase,
):

    TASK_MODEL = "project.task.item"

    REQUEST_FIELDS = [
        "hasReadAccess",
        "hasWriteAccess",
        "canPostOnReadonly",
        "display_name",
    ]

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        Task = cls.env[cls.TASK_MODEL]

        cls.task = cls._as_user(
            Task,
            cls.manager,
        ).create({
            "name": "PC833 Protected UI Task",
            "workspace_id": cls.project_a.id,
        })

        cls.message = cls._as_user(
            cls.task,
            cls.manager,
        ).message_post(
            body="PC833-PROTECTED-UI-SECRET",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

    def _login(self, user):

        if user:

            self.authenticate(
                user.login,
                "pc4-test-password",
            )

            self.assertEqual(
                self.session.uid,
                user.id,
            )

        else:

            self.authenticate(None, None)

            self.assertFalse(
                self.session.uid
            )

    def _json(self, route, params):

        response = self.url_open(
            route,
            json=self.build_rpc_payload(
                params
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()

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

        self.assertIn(
            response["error"].get(
                "data",
                {},
            ).get("name"),
            (
                "odoo.exceptions.AccessError",
                "werkzeug.exceptions.NotFound",
            ),
            response,
        )

        self.assertNotIn(
            "result",
            response,
        )

    def _metadata(
        self,
        task_id=None,
        request_list=None,
        access_params=None,
        context=None,
        route="/mail/data",
    ):

        thread_params = {
            "thread_model": self.TASK_MODEL,
            "thread_id": (
                self.task.id
                if task_id is None
                else task_id
            ),
            "request_list": (
                self.REQUEST_FIELDS
                if request_list is None
                else request_list
            ),
        }

        if access_params is not None:

            thread_params["access_params"] = (
                access_params
            )

        params = {
            "fetch_params": [
                [
                    "mail.thread",
                    thread_params,
                ],
            ],
        }

        if context is not None:

            params["context"] = context

        return self._json(
            route,
            params,
        )

    def _thread_row(
        self,
        result,
        task_id=None,
    ):

        task_id = (
            self.task.id
            if task_id is None
            else task_id
        )

        rows = [
            row
            for row in result.get(
                "mail.thread",
                [],
            )
            if (
                row.get("model")
                == self.TASK_MODEL
                and row.get("id")
                == task_id
            )
        ]

        self.assertEqual(
            len(rows),
            1,
            result,
        )

        return rows[0]

    def _history(self):

        return self._json(
            "/mail/thread/messages",
            {
                "thread_model": self.TASK_MODEL,
                "thread_id": self.task.id,
                "fetch_params": {},
            },
        )

    def _assert_no_access(
        self,
        result,
        task_id=None,
    ):

        row = self._thread_row(
            result,
            task_id=task_id,
        )

        self.assertFalse(
            row["hasReadAccess"]
        )

        self.assertFalse(
            row["hasWriteAccess"]
        )

        self.assertFalse(
            row["canPostOnReadonly"]
        )

        self.assertNotIn(
            "display_name",
            row,
        )

        serialized = json.dumps(result)

        self.assertNotIn(
            self.task.name,
            serialized,
        )

        self.assertNotIn(
            "PC833-PROTECTED-UI-SECRET",
            serialized,
        )

    # --------------------------------------------------
    # Test 01 - Authorized capability discovery
    # --------------------------------------------------

    def test_01_authorized_task_metadata(self):

        for user in (
            self.manager,
            self.member,
        ):

            with self.subTest(
                user=user.login
            ):

                self._login(user)

                result = self._ok(
                    self._metadata()
                )

                row = self._thread_row(
                    result
                )

                self.assertTrue(
                    row["hasReadAccess"]
                )

                self.assertFalse(
                    row["hasWriteAccess"]
                )

                self.assertTrue(
                    row["canPostOnReadonly"]
                )

                self.assertEqual(
                    row["display_name"],
                    self.task.display_name,
                )

                task = self._as_user(
                    self.task,
                    user,
                )

                self.assertTrue(
                    task.pc_can_read_task_chatter
                )

                self.assertTrue(
                    task.pc_can_post_task_chatter
                )

                self.assertNotIn(
                    "PC833-PROTECTED-UI-SECRET",
                    json.dumps(result),
                )

    # --------------------------------------------------
    # Test 02 - Unauthorized capability discovery
    # --------------------------------------------------

    def test_02_unauthorized_task_metadata(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "Task chatter UI client test",
        )

        project.action_activate_member(
            self.client.id,
            "Task chatter UI client activation",
        )

        for user in (
            self.owner,
            self.admin,
            self.outsider,
            self.foreign_user,
            self.client,
            None,
        ):

            with self.subTest(
                user=user.login if user else "public",
            ):

                self._login(user)

                result = self._ok(
                    self._metadata()
                )

                self._assert_no_access(
                    result
                )

        self._login(self.member)

        missing_id = 2147483647

        result = self._ok(
            self._metadata(
                task_id=missing_id,
            )
        )

        self._assert_no_access(
            result,
            task_id=missing_id,
        )

    # --------------------------------------------------
    # Test 03 - Generic endpoint restrictions
    # --------------------------------------------------

    def test_03_unsafe_metadata_requests_denied(self):

        self._login(self.member)

        for route in (
            "/mail/data",
            "/mail/action",
        ):

            with self.subTest(route=route):

                result = self._ok(
                    self._metadata(
                        route=route,
                    )
                )

                self.assertTrue(
                    self._thread_row(
                        result
                    )["hasReadAccess"]
                )

                for field_name in (
                    "attachments",
                    "followers",
                    "suggestedRecipients",
                    "activities",
                    "scheduledMessages",
                ):

                    with self.subTest(
                        field=field_name
                    ):

                        self._denied(
                            self._metadata(
                                request_list=[
                                    field_name,
                                ],
                                route=route,
                            )
                        )

                self._denied(
                    self._metadata(
                        route=route,
                        access_params={
                            "access_token":
                                "untrusted-token",
                        },
                    )
                )

    # --------------------------------------------------
    # Test 04 - Terminal task read-only history
    # --------------------------------------------------

    def test_04_terminal_task_metadata(self):

        self._as_user(
            self.task,
            self.manager,
        ).action_transition(
            "cancelled"
        )

        self._login(self.member)

        result = self._ok(
            self._metadata()
        )

        row = self._thread_row(
            result
        )

        self.assertTrue(
            row["hasReadAccess"]
        )

        self.assertFalse(
            row["hasWriteAccess"]
        )

        self.assertFalse(
            row["canPostOnReadonly"]
        )

        task = self._as_user(
            self.task,
            self.member,
        )

        self.assertTrue(
            task.pc_can_read_task_chatter
        )

        self.assertFalse(
            task.pc_can_post_task_chatter
        )

        history = self._ok(
            self._history()
        )

        self.assertIn(
            self.message.id,
            history["messages"],
        )

    # --------------------------------------------------
    # Test 05 - Same-session membership revocation
    # --------------------------------------------------

    def test_05_removed_member_metadata_revoked(self):

        self._login(self.member)

        before = self._ok(
            self._metadata()
        )

        self.assertTrue(
            self._thread_row(
                before
            )["hasReadAccess"]
        )

        self._ok(
            self._history()
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "Task chatter UI revocation",
        )

        # Deliberately do not authenticate again.

        self.assertEqual(
            self.session.uid,
            self.member.id,
        )

        after = self._ok(
            self._metadata()
        )

        self._assert_no_access(
            after
        )

        self._denied(
            self._history()
        )

        # Revocation must not delete historical messages.

        self.assertTrue(
            self.message.sudo().exists()
        )

    # --------------------------------------------------
    # Test 06 - Reply metadata isolation
    # --------------------------------------------------

    def test_06_reply_metadata(self):

        reply = self._as_user(
            self.task,
            self.member,
        ).message_post(
            body="PC833-AUTHORIZED-REPLY",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            parent_id=self.message.id,
        )

        other_task = self._as_user(
            self.env[self.TASK_MODEL],
            self.manager,
        ).create({
            "name": "PC833 Unrelated Task",
            "workspace_id": self.project_a.id,
        })

        other_message = self._as_user(
            other_task,
            self.manager,
        ).message_post(
            body="PC833-UNRELATED-SECRET",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        self._login(self.member)

        result = self._ok(
            self._history()
        )

        self.assertIn(
            reply.id,
            result["messages"],
        )

        self.assertEqual(
            result["reply_to"][
                str(reply.id)
            ],
            self.message.id,
        )

        self.assertNotIn(
            other_message.id,
            result["messages"],
        )

        self.assertNotIn(
            other_message.id,
            result["reply_to"].values(),
        )

        self.assertNotIn(
            "PC833-UNRELATED-SECRET",
            json.dumps(result),
        )