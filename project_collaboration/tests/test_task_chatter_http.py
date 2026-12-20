import json

from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_chatter_http",
)
class TestTaskChatterHTTP(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        Task = cls.env["project.task.item"]

        cls.task = cls._as_user(
            Task,
            cls.manager,
        ).create({
            "name": "PC833 Task A",
            "workspace_id": cls.project_a.id,
        })

        cls.other_task = cls._as_user(
            Task,
            cls.manager,
        ).create({
            "name": "PC833 Task B",
            "workspace_id": cls.project_a.id,
        })

        cls.foreign_task = cls._as_user(
            Task,
            cls.second_manager,
        ).create({
            "name": "PC833 Other Project Task",
            "workspace_id": cls.project_b.id,
        })

        cls.message = cls._as_user(
            cls.task,
            cls.manager,
        ).message_post(
            body="PC833-HISTORY-SECRET-A",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        cls.other_message = cls._as_user(
            cls.other_task,
            cls.manager,
        ).message_post(
            body="PC833-HISTORY-SECRET-B",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        cls.foreign_message = cls._as_user(
            cls.foreign_task,
            cls.second_manager,
        ).message_post(
            body="PC833-FOREIGN-SECRET",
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

    def _rpc(
        self,
        model,
        method,
        args,
        kwargs=None,
    ):

        return self._json(
            "/web/dataset/call_kw",
            {
                "model": model,
                "method": method,
                "args": args,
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

        self.assertIn(
            response["error"].get(
                "data", {}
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
            response,
        )

    def _history(
        self,
        task_id,
        fetch_params=None,
    ):

        return self._json(
            "/mail/thread/messages",
            {
                "thread_model": "project.task.item",
                "thread_id": task_id,
                "fetch_params": fetch_params or {},
            },
        )

    def _post(
        self,
        task_id,
        post_data=None,
        context=None,
    ):

        params = {
            "thread_model": "project.task.item",
            "thread_id": task_id,
            "post_data": {
                "body": "<p>PC833 HTTP message</p>",
                "message_type": "comment",
                **(post_data or {}),
            },
        }

        if context is not None:
            params["context"] = context

        return self._json(
            "/mail/message/post",
            params,
        )

    # --------------------------------------------------
    # Message history
    # --------------------------------------------------

    def test_01_authorized_history(self):

        for user in (
            self.manager,
            self.member,
        ):

            with self.subTest(user=user.login):

                self._login(user)

                result = self._ok(
                    self._history(
                        self.task.id
                    )
                )

                self.assertIn(
                    self.message.id,
                    result["messages"],
                )

                self.assertIn(
                    "PC833-HISTORY-SECRET-A",
                    json.dumps(result["data"]),
                )

    def test_02_task_and_project_isolation(self):

        self._login(self.member)

        result = self._ok(
            self._history(
                self.task.id
            )
        )

        self.assertIn(
            self.message.id,
            result["messages"],
        )

        self.assertNotIn(
            self.other_message.id,
            result["messages"],
        )

        self.assertNotIn(
            self.foreign_message.id,
            result["messages"],
        )

        serialized = json.dumps(result)

        self.assertNotIn(
            "PC833-HISTORY-SECRET-B",
            serialized,
        )

        self.assertNotIn(
            "PC833-FOREIGN-SECRET",
            serialized,
        )

        self._denied(
            self._history(
                self.foreign_task.id
            )
        )

    def test_03_search_and_pagination(self):

        second = self._as_user(
            self.task,
            self.manager,
        ).message_post(
            body="PC833-SECOND-MESSAGE",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        self._login(self.member)

        result = self._ok(
            self._history(
                self.task.id,
                {
                    "search_term":
                        "PC833-SECOND-MESSAGE",
                },
            )
        )

        self.assertEqual(
            result["messages"],
            [second.id],
        )

        result = self._ok(
            self._history(
                self.task.id,
                {"limit": 1},
            )
        )

        self.assertEqual(
            result["messages"],
            [second.id],
        )

        result = self._ok(
            self._history(
                self.task.id,
                {"before": second.id},
            )
        )

        self.assertIn(
            self.message.id,
            result["messages"],
        )

        for fetch_params in (
            {"around": self.other_message.id},
            {"before": self.foreign_message.id},
            {"limit": 10000},
            {"limit": True},
            {"domain": []},
            {"thread": False},
        ):

            with self.subTest(
                params=fetch_params
            ):

                self._denied(
                    self._history(
                        self.task.id,
                        fetch_params,
                    )
                )

    def test_04_nonmember_history_denied(self):

        for user in (
            self.outsider,
            self.owner,
            self.admin,
            self.foreign_user,
        ):

            with self.subTest(user=user.login):

                self._login(user)

                self._denied(
                    self._history(
                        self.task.id
                    )
                )

    def test_05_active_client_denied(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "PC833 client test",
        )

        project.action_activate_member(
            self.client.id,
            "PC833 client activation",
        )

        self._login(self.client)

        self._denied(
            self._history(
                self.task.id
            )
        )

        self._denied(
            self._post(
                self.task.id
            )
        )

    def test_06_missing_and_invalid_task_ids(self):

        self._login(self.member)

        for task_id in (
            2147483647,
            0,
            -1,
            True,
            "not-an-id",
        ):

            with self.subTest(
                task_id=task_id
            ):

                self._denied(
                    self._history(
                        task_id
                    )
                )

                self._denied(
                    self._post(
                        task_id
                    )
                )

    # --------------------------------------------------
    # Native HTTP posting
    # --------------------------------------------------

    def test_07_authorized_http_post(self):

        for user in (
            self.manager,
            self.member,
        ):

            with self.subTest(user=user.login):

                self._login(user)

                result = self._ok(
                    self._post(
                        self.task.id,
                        {
                            "body":
                                "<p>Task "
                                "<strong>posting</strong>"
                                "</p>",
                        },
                    )
                )

                message = self.env[
                    "mail.message"
                ].sudo().browse(
                    result["message_id"]
                )

                self.assertTrue(
                    message.exists()
                )

                self.assertEqual(
                    message.model,
                    "project.task.item",
                )

                self.assertEqual(
                    message.res_id,
                    self.task.id,
                )

                self.assertEqual(
                    message.pc_workspace_id,
                    self.project_a,
                )

                self.assertEqual(
                    message.author_id,
                    user.partner_id,
                )

                self.assertEqual(
                    message.message_type,
                    "comment",
                )

                self.assertIn(
                    "Task posting",
                    message.body,
                )

                self.assertNotIn(
                    "<strong>",
                    message.body,
                )

                self.assertFalse(
                    message.attachment_ids
                )

    def test_08_reply_isolation(self):

        self._login(self.member)

        result = self._ok(
            self._post(
                self.task.id,
                {
                    "parent_id": self.message.id,
                    "body": "<p>Authorized reply</p>",
                },
            )
        )

        reply = self.env[
            "mail.message"
        ].sudo().browse(
            result["message_id"]
        )

        self.assertEqual(
            reply.parent_id,
            self.message,
        )

        for parent in (
            self.other_message,
            self.foreign_message,
        ):

            self._denied(
                self._post(
                    self.task.id,
                    {"parent_id": parent.id},
                )
            )

    def test_09_malicious_post_payload_denied(self):

        self._login(self.member)

        payloads = (
            {
                "author_id":
                    self.manager.partner_id.id,
            },
            {
                "partner_ids": [
                    self.outsider.partner_id.id,
                ],
            },
            {
                "partner_emails": [
                    "outside@example.com",
                ],
            },
            {"attachment_ids": [1]},
            {"role_ids": [1]},
            {"pc_workspace_id": self.project_b.id},
            {"message_type": "notification"},
            {"subtype_xmlid": "mail.mt_note"},
            {"body": "<script>alert(1)</script>"},
            {"body": '<img src="external-image"/>'},
            {
                "body":
                    '<a href="https://example.com">'
                    'Link</a>',
            },
            {"body": ""},
            {"body": "x" * 10001},
        )

        for payload in payloads:

            with self.subTest(
                payload=list(payload)
            ):

                self._denied(
                    self._post(
                        self.task.id,
                        payload,
                    )
                )

        self._denied(
            self._post(
                self.task.id,
                context={
                    "allowed_company_ids": [
                        self.company_b.id,
                    ],
                },
            )
        )

    def test_10_nonmember_and_guest_post_denied(self):

        for user in (
            self.outsider,
            self.owner,
            self.admin,
            self.foreign_user,
            None,
        ):

            self._login(user)

            self._denied(
                self._post(
                    self.task.id
                )
            )

    # --------------------------------------------------
    # Revocation and direct RPC attacks
    # --------------------------------------------------

    def test_11_removed_member_same_session(self):

        self._login(self.member)

        self._ok(
            self._history(
                self.task.id
            )
        )

        self._ok(
            self._post(
                self.task.id
            )
        )

        manager_project = self._as_user(
            self.project_a,
            self.manager,
        )

        manager_project.action_remove_member(
            self.member.id,
            "PC833 same-session revocation",
        )

        self._denied(
            self._history(
                self.task.id
            )
        )

        self._denied(
            self._post(
                self.task.id
            )
        )

        self._denied(
            self._rpc(
                "mail.message",
                "read",
                [[self.message.id]],
                {"fields": ["body"]},
            )
        )

        self.assertTrue(
            self.message.sudo().exists()
        )

    def test_12_direct_rpc_security(self):

        self._login(self.member)

        result = self._ok(
            self._rpc(
                "mail.message",
                "read",
                [[self.message.id]],
                {
                    "fields": [
                        "id",
                        "body",
                        "res_id",
                    ],
                },
            )
        )

        self.assertEqual(
            result[0]["id"],
            self.message.id,
        )

        self._denied(
            self._rpc(
                "mail.message",
                "create",
                [{
                    "model": "project.task.item",
                    "res_id": self.task.id,
                    "body": "Unauthorized direct create",
                    "message_type": "comment",
                }],
                {
                    "context": {
                        "_pc_task_post": [
                            "forged-token",
                            self.member.id,
                            self.task.id,
                        ],
                    },
                },
            )
        )

        self._denied(
            self._rpc(
                "mail.message",
                "write",
                [
                    [self.message.id],
                    {"body": "Modified"},
                ],
            )
        )

        self._denied(
            self._rpc(
                "mail.message",
                "unlink",
                [[self.message.id]],
            )
        )

        self._login(self.outsider)

        self._denied(
            self._rpc(
                "mail.message",
                "read",
                [[self.message.id]],
                {"fields": ["body"]},
            )
        )

        result = self._ok(
            self._rpc(
                "mail.message",
                "search",
                [[
                    (
                        "id",
                        "=",
                        self.message.id,
                    ),
                ]],
            )
        )

        self.assertEqual(result, [])

        self._denied(
            self._rpc(
                "project.task.item",
                "message_post",
                [[self.task.id]],
                {
                    "body": "Unauthorized RPC post",
                    "message_type": "comment",
                },
            )
        )

    def test_13_terminal_task_history_only(self):

        self._as_user(
            self.task,
            self.manager,
        ).action_transition(
            "cancelled"
        )

        self._login(self.member)

        result = self._ok(
            self._history(
                self.task.id
            )
        )

        self.assertIn(
            self.message.id,
            result["messages"],
        )

        self._denied(
            self._post(
                self.task.id
            )
        )

    def test_14_disabled_operations_and_delivery(self):

        self._login(self.member)

        result = self._ok(
            self._post(
                self.task.id
            )
        )

        message_id = result["message_id"]

        self._denied(
            self._json(
                "/mail/message/update_content",
                {
                    "message_id": message_id,
                    "update_data": {
                        "body": "Modified content",
                    },
                },
            )
        )

        self._denied(
            self._json(
                "/mail/message/reaction",
                {
                    "message_id": message_id,
                    "content": "+1",
                    "action": "add",
                },
            )
        )

        self._denied(
            self._json(
                "/mail/thread/recipients",
                {
                    "thread_model":
                        "project.task.item",
                    "thread_id": self.task.id,
                },
            )
        )

        self._denied(
            self._json(
                "/mail/thread/subscribe",
                {
                    "res_model":
                        "project.task.item",
                    "res_id": self.task.id,
                    "partner_ids": [
                        self.member.partner_id.id,
                    ],
                },
            )
        )

        self._denied(
            self._rpc(
                "ir.attachment",
                "create",
                [{
                    "name": "Protected attachment",
                    "res_model": "project.task.item",
                    "res_id": self.task.id,
                }],
            )
        )

        for model in (
            "mail.notification",
            "mail.mail",
            "mail.message.schedule",
        ):

            with self.subTest(model=model):

                self.assertEqual(
                    self.env[model].sudo().search_count([
                        (
                            "mail_message_id",
                            "=",
                            message_id,
                        ),
                    ]),
                    0,
                )