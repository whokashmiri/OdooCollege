
from odoo.tests import HttpCase, tagged

from .membership_common import (
    MembershipFixtureMixin,
)


@tagged(
    "post_install",
    "-at_install",
    "pc_discussion_http",
)
class TestDiscussionHttp(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Channel = cls.env[
            "discuss.channel"
        ]

        cls.Message = cls.env[
            "mail.message"
        ]

        cls.project_a.sudo() \
            ._sync_project_discussion_members()

        cls.project_b.sudo() \
            ._sync_project_discussion_members()

        cls.channel = cls.Channel.sudo().search([
            (
                "workspace_id",
                "=",
                cls.project_a.id,
            ),
        ], limit=1)

        cls.other_channel = (
            cls.Channel.sudo().search([
                (
                    "workspace_id",
                    "=",
                    cls.project_b.id,
                ),
            ], limit=1)
        )

        cls.secret = (
            "PC-HTTP-PROTECTED-MESSAGE-84921"
        )

        cls.message = cls._as_user(
            cls.channel,
            cls.member,
        ).message_post(
            body=cls.secret,
            message_type="comment",
        )

        cls.other_message = cls._as_user(
            cls.other_channel,
            cls.second_manager,
        ).message_post(
            body="Other project confidential message",
            message_type="comment",
        )

    def _login_as(self, user):
        self.authenticate(
            user.login,
            "pc4-test-password",
        )

        self.assertEqual(
            self.session.uid,
            user.id,
        )

    def _request(self, route, params):
        payload = self.build_rpc_payload(
            params
        )

        response = self.url_open(
            route,
            json=payload,
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()

    def _assert_success(self, response):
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

    def _assert_denied(self, response):
        self.assertIn(
            "error",
            response,
            response,
        )

        error_name = response["error"].get(
            "data",
            {},
        ).get("name")

        self.assertIn(
            error_name,
            (
                "odoo.exceptions.AccessError",
                "werkzeug.exceptions.NotFound",
            ),
            response,
        )

    def _history(self, channel=None):
        channel = channel or self.channel

        return self._request(
            "/discuss/channel/messages",
            {
                "channel_id": channel.id,
            },
        )

    def _post(
        self,
        body,
        channel=None,
        **extra,
    ):
        channel = channel or self.channel

        post_data = {
            "body": body,
            "message_type": "comment",
            "subtype_xmlid": "mail.mt_comment",
            **extra,
        }

        return self._request(
            "/mail/message/post",
            {
                "thread_model": "discuss.channel",
                "thread_id": channel.id,
                "post_data": post_data,
            },
        )

    def _message_count(self):
        return self.Message.sudo().search_count([
            (
                "model",
                "=",
                "discuss.channel",
            ),
            (
                "res_id",
                "=",
                self.channel.id,
            ),
        ])

    def test_01_member_reads_history(self):
        self._login_as(self.member)

        result = self._assert_success(
            self._history()
        )

        self.assertIn(
            self.message.id,
            result["messages"],
        )

    def test_02_outsider_history_denied(self):
        self._login_as(self.outsider)

        response = self._history()

        self._assert_denied(response)

        self.assertNotIn(
            self.secret,
            str(response),
        )

    def test_03_owner_history_denied(self):
        self._login_as(self.owner)

        response = self._history()

        self._assert_denied(response)

        self.assertNotIn(
            self.secret,
            str(response),
        )

    def test_04_public_history_denied(self):
        self.authenticate(None, None)

        response = self._history()

        self._assert_denied(response)

        self.assertNotIn(
            self.secret,
            str(response),
        )

    def test_05_member_posts_message(self):
        self._login_as(self.member)

        before = self._message_count()

        result = self._assert_success(
            self._post(
                "Valid HTTP project message"
            )
        )

        self.env.invalidate_all()

        message = self.Message.sudo().browse(
            result["message_id"]
        ).exists()

        self.assertTrue(message)

        self.assertEqual(
            message.author_id,
            self.member.partner_id,
        )

        self.assertEqual(
            message.pc_workspace_id,
            self.project_a,
        )

        self.assertEqual(
            message.model,
            "discuss.channel",
        )

        self.assertEqual(
            message.res_id,
            self.channel.id,
        )

        self.assertEqual(
            self._message_count(),
            before + 1,
        )

    def test_06_outsider_post_denied(self):
        self._login_as(self.outsider)

        before = self._message_count()

        self._assert_denied(
            self._post(
                "Unauthorized HTTP message"
            )
        )

        self.assertEqual(
            self._message_count(),
            before,
        )

    def test_07_forged_author(self):
        self._login_as(self.member)

        before = self._message_count()

        response = self._post(
            "Forged HTTP author",
            author_id=self.manager.partner_id.id,
        )

        if "error" in response:
            self._assert_denied(response)

            self.assertEqual(
                self._message_count(),
                before,
            )

        else:
            result = self._assert_success(
                response
            )

            self.env.invalidate_all()

            message = self.Message.sudo().browse(
                result["message_id"]
            ).exists()

            self.assertTrue(message)

            self.assertEqual(
                message.author_id,
                self.member.partner_id,
            )

            self.assertEqual(
                message.pc_workspace_id,
                self.project_a,
            )

    def test_08_cross_project_reply_denied(self):
        self._login_as(self.member)

        before = self._message_count()

        self._assert_denied(
            self._post(
                "Unauthorized cross-project reply",
                parent_id=self.other_message.id,
            )
        )

        self.assertEqual(
            self._message_count(),
            before,
        )

    def test_09_message_edit_denied(self):
        self._login_as(self.member)

        original = self.message.sudo().body

        response = self._request(
            "/mail/message/update_content",
            {
                "message_id": self.message.id,
                "update_data": {
                    "body": "Unauthorized edit",
                },
            },
        )

        self._assert_denied(response)

        self.env.invalidate_all()

        self.assertEqual(
            self.message.sudo().body,
            original,
        )

    def test_10_message_reaction_denied(self):
        self._login_as(self.member)

        response = self._request(
            "/mail/message/reaction",
            {
                "message_id": self.message.id,
                "content": "\U0001F44D",
                "action": "add",
            },
        )

        self._assert_denied(response)

    def test_11_revoked_session_denied(self):
        self._login_as(self.member)

        self._assert_success(
            self._history()
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_suspend_member(
            self.member.id,
            "HTTP security revocation test",
        )

        self.env.invalidate_all()

        self._assert_denied(
            self._history()
        )

        self._assert_denied(
            self._post(
                "Message after revocation"
            )
        )

        self.assertTrue(
            self.message.sudo().exists()
        )

    def test_12_unrelated_native_discuss(self):
        channel = self._as_user(
            self.Channel,
            self.manager,
        )._create_group(
            self.member.partner_id.ids,
            name="Unrelated HTTP discussion",
        )

        self._login_as(self.manager)

        result = self._assert_success(
            self._post(
                "Unrelated native HTTP message",
                channel=channel,
            )
        )

        self.env.invalidate_all()

        message = self.Message.sudo().browse(
            result["message_id"]
        ).exists()

        self.assertTrue(message)

        self.assertFalse(
            message.pc_workspace_id
        )

        history = self._assert_success(
            self._history(channel)
        )

        self.assertIn(
            message.id,
            history["messages"],
        )
