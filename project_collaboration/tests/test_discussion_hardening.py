
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_discussion_hardening",
)
class TestDiscussionHardening(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Channel = cls.env[
            "discuss.channel"
        ]

        cls.ChannelMember = cls.env[
            "discuss.channel.member"
        ]

        cls.Message = cls.env[
            "mail.message"
        ]

        cls.Security = cls.env[
            "project.communication.security"
        ]

        cls.project_a.sudo() \
            ._sync_project_discussion_members()

        cls.channel = cls.Channel.sudo().search([
            (
                "workspace_id",
                "=",
                cls.project_a.id,
            ),
        ], limit=1)

        cls.native_member = (
            cls.ChannelMember.sudo().search([
                (
                    "channel_id",
                    "=",
                    cls.channel.id,
                ),
                (
                    "partner_id",
                    "=",
                    cls.member.partner_id.id,
                ),
            ], limit=1)
        )

        assert cls.channel.exists()
        assert cls.native_member.exists()

    def _reject(self, operation):
        with self.assertRaises(AccessError):
            with self.env.cr.savepoint():
                operation()

    def _post(self, user, body, **kwargs):
        channel = self._as_user(
            self.channel,
            user,
        )

        return channel.message_post(
            body=body,
            message_type="comment",
            **kwargs,
        )

    def test_01_active_member_channel_search(self):
        Channel = self._as_user(
            self.Channel,
            self.member,
        )

        self.assertEqual(
            Channel.search([
                ("id", "=", self.channel.id),
            ]).ids,
            [self.channel.id],
        )

    def test_02_outsider_channel_search_count(self):
        Channel = self._as_user(
            self.Channel,
            self.outsider,
        )

        self.assertEqual(
            Channel.search_count([
                ("id", "=", self.channel.id),
            ]),
            0,
        )

    def test_03_outsider_direct_channel_read(self):
        channel = self._as_user(
            self.channel,
            self.outsider,
        )

        self._reject(
            lambda: channel.read(["name"])
        )

    def test_04_outsider_member_search(self):
        Member = self._as_user(
            self.ChannelMember,
            self.outsider,
        )

        self.assertFalse(
            Member.search([
                (
                    "channel_id",
                    "=",
                    self.channel.id,
                ),
            ])
        )

    def test_05_outsider_direct_member_read(self):
        member = self._as_user(
            self.native_member,
            self.outsider,
        )

        self._reject(
            lambda: member.read([
                "partner_id",
                "channel_id",
            ])
        )

    def test_06_active_member_thread_helper(self):
        Channel = self._as_user(
            self.Channel,
            self.member,
        )

        thread = Channel._get_thread_with_access(
            self.channel.id,
            mode="read",
        )

        self.assertEqual(
            thread.ids,
            [self.channel.id],
        )

    def test_07_outsider_thread_helper(self):
        Channel = self._as_user(
            self.Channel,
            self.outsider,
        )

        thread = Channel._get_thread_with_access(
            self.channel.id,
            mode="read",
        )

        self.assertFalse(thread)

    def test_08_owner_thread_helper_denied(self):
        Channel = self._as_user(
            self.Channel,
            self.owner,
        )

        thread = Channel._get_thread_with_access(
            self.channel.id,
            mode="read",
        )

        self.assertFalse(thread)

    def test_09_forged_author_denied(self):
        self._reject(
            lambda: self._post(
                self.member,
                "Forged author test",
                author_id=(
                    self.manager.partner_id.id
                ),
            )
        )

    def test_10_protected_message_edit_denied(self):
        message = self._post(
            self.member,
            "Original protected content",
        )

        channel = self._as_user(
            self.channel,
            self.member,
        )

        message = self._as_user(
            message,
            self.member,
        )

        self._reject(
            lambda: channel._message_update_content(
                message,
                body="Modified content",
            )
        )

        self.assertIn(
            "Original protected content",
            message.sudo().body,
        )

    def test_11_protected_rtc_denied(self):
        member = self._as_user(
            self.native_member,
            self.member,
        )

        self._reject(
            lambda: member._rtc_join_call()
        )

    def test_12_unrelated_native_discuss(self):
        Channel = self._as_user(
            self.Channel,
            self.manager,
        )

        native_channel = Channel._create_group(
            self.member.partner_id.ids,
            name="Unrelated native discussion",
        )

        self.assertFalse(
            native_channel.sudo().workspace_id
        )

        message = native_channel.message_post(
            body="Unrelated native message",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        self.assertTrue(message.exists())

        self.assertFalse(
            message.sudo().pc_workspace_id
        )

        self.assertIn(
            native_channel.id,
            Channel.search([
                ("id", "=", native_channel.id),
            ]).ids,
        )
