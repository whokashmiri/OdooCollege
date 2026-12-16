
from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_discussion",
)
class TestDiscussionSecurity(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Channel = cls.env["discuss.channel"]
        cls.ChannelMember = cls.env[
            "discuss.channel.member"
        ]
        cls.Message = cls.env["mail.message"]

        cls.project_a.sudo() \
            ._sync_project_discussion_members()

        cls.channel = cls.Channel.sudo().search([
            ("workspace_id", "=", cls.project_a.id),
        ], limit=1)

    def _reject(self, operation):
        with self.assertRaises(AccessError):
            with self.env.cr.savepoint():
                operation()

    def _post(self, user, body="Protected message"):
        channel = self._as_user(
            self.channel,
            user,
        )

        return channel.message_post(
            body=body,
            message_type="comment",
        )

    def test_01_unique_project_channel(self):
        self.assertTrue(self.channel)

        self.project_a.sudo() \
            ._sync_project_discussion_members()

        count = self.Channel.sudo().search_count([
            ("workspace_id", "=", self.project_a.id),
        ])

        self.assertEqual(count, 1)

    def test_02_membership_reconciliation(self):
        members = self.ChannelMember.sudo().search([
            ("channel_id", "=", self.channel.id),
        ])

        self.assertEqual(
            set(members.partner_id.ids),
            {
                self.manager.partner_id.id,
                self.member.partner_id.id,
            },
        )

        self.assertFalse(members.guest_id)

    def test_03_active_member_channel_read(self):
        channel = self._as_user(
            self.channel,
            self.member,
        )

        result = channel.read(["name"])

        self.assertEqual(
            result[0]["id"],
            self.channel.id,
        )

    def test_04_outsider_channel_denied(self):
        channel = self._as_user(
            self.channel,
            self.outsider,
        )

        self._reject(
            lambda: channel.read(["name"])
        )

        Channel = self._as_user(
            self.Channel,
            self.outsider,
        )

        self.assertFalse(
            Channel.search([
                ("id", "=", self.channel.id),
            ])
        )

    def test_05_owner_without_membership_denied(self):
        channel = self._as_user(
            self.channel,
            self.owner,
        )

        self._reject(
            lambda: channel.read(["name"])
        )

    def test_06_native_invitation_denied(self):
        channel = self._as_user(
            self.channel,
            self.manager,
        )

        self._reject(
            lambda: channel.add_members(
                partner_ids=[
                    self.outsider.partner_id.id,
                ],
            )
        )

    def test_07_forged_member_creation_denied(self):
        Member = self._as_user(
            self.ChannelMember,
            self.outsider,
        )

        self._reject(
            lambda: Member.create({
                "channel_id": self.channel.id,
                "partner_id":
                    self.outsider.partner_id.id,
            })
        )

    def test_08_active_member_posts_message(self):
        message = self._post(
            self.member,
            "PC8-TEST-PRIVATE-CONTENT",
        )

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

        self.assertIn(
            "PC8-TEST-PRIVATE-CONTENT",
            message.body,
        )

    def test_09_outsider_cannot_post(self):
        self._reject(
            lambda: self._post(
                self.outsider
            )
        )


    def test_10_revoked_author_loses_history(self):
        message = self._post(
            self.member,
            "Former author private message",
        )

        manager_project = self._as_user(
            self.project_a,
            self.manager,
        )

        manager_project.action_suspend_member(
            self.member.id,
            "Communication revocation test",
        )

        membership = self.env[
            "project.workspace.member"
        ].sudo().search([
            ("workspace_id", "=", self.project_a.id),
            ("user_id", "=", self.member.id),
        ], limit=1)

        self.assertTrue(membership)

        self.assertEqual(
            membership.state,
            "suspended",
        )

        Security = self.env[
            "project.communication.security"
        ]

        eligible_users = Security._eligible_users(
            self.project_a
        )

        self.assertNotIn(
            self.member.id,
            eligible_users.ids,
        )

        self.assertFalse(
            self.ChannelMember.sudo().search([
                ("channel_id", "=", self.channel.id),
                (
                    "partner_id",
                    "=",
                    self.member.partner_id.id,
                ),
            ])
        )

        self.assertTrue(
            message.sudo().exists()
        )


        revoked_message = self._as_user(
            message,
            self.member,
        )

        self._reject(
            lambda: revoked_message.read(["body"])
        )

        Message = self._as_user(
            self.Message,
            self.member,
        )

        self.assertFalse(
            Message.search([
                ("id", "=", message.id),
            ])
        )


        Channel = self._as_user(
            self.Channel,
            self.member,
        )

        self.assertFalse(
            Channel.search([
                ("id", "=", self.channel.id),
            ])
        )

        revoked_channel = self._as_user(
            self.channel,
            self.member,
        )

        self._reject(
            lambda: revoked_channel.read(["name"])
        )

        self._reject(
            lambda: self._post(
                self.member,
                "Unauthorized message after suspension",
            )
        )

        manager_message = self._as_user(
            message,
            self.manager,
        )

        self.assertIn(
            "Former author private message",
            manager_message.read(["body"])[0]["body"],
        )


    def test_11_message_owner_forgery_denied(self):
        Message = self._as_user(
            self.Message,
            self.member,
        )

        self._reject(
            lambda: Message.create({
                "model": "discuss.channel",
                "res_id": self.channel.id,
                "body": "Forged native message",
                "pc_workspace_id": self.project_a.id,
            })
        )

    def test_12_forged_context_token_denied(self):
        Member = self._as_user(
            self.ChannelMember,
            self.outsider,
        ).with_context(
            _pc_discussion_sync=True,
        )

        self._reject(
            lambda: Member.create({
                "channel_id": self.channel.id,
                "partner_id":
                    self.outsider.partner_id.id,
            })
        )
