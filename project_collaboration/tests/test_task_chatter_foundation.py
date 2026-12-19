from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_chatter_foundation",
)
class TestTaskChatterFoundation(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        Task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        )

        cls.task = Task.create({
            "name": "PC83 Chatter Foundation Task",
            "workspace_id": cls.project_a.id,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

    def _assert_no_task_communication(self):

        messages = self.env[
            "mail.message"
        ].sudo().search_count([
            ("model", "=", "project.task.item"),
            ("res_id", "=", self.task.id),
        ])

        followers = self.env[
            "mail.followers"
        ].sudo().search_count([
            ("res_model", "=", "project.task.item"),
            ("res_id", "=", self.task.id),
        ])

        self.assertEqual(messages, 0)

        self.assertEqual(followers, 0)

    def test_01_native_mail_thread_fields(self):

        Task = self.env["project.task.item"]

        expected_fields = {
            "message_ids",
            "message_follower_ids",
            "message_partner_ids",
            "message_is_follower",
        }

        self.assertTrue(
            expected_fields.issubset(
                Task._fields
            )
        )

    def test_02_task_create_does_not_generate_mail(self):

        self._assert_no_task_communication()

    def test_03_task_write_and_workflow_do_not_generate_mail(self):

        task = self._as_user(
            self.task,
            self.manager,
        )

        task.write({
            "name": "Updated chatter foundation task",
        })

        task.action_transition("to_do")

        self.assertEqual(
            task.state,
            "to_do",
        )

        self._assert_no_task_communication()

    def test_04_membership_revocation_does_not_generate_mail(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_suspend_member(
            self.member.id,
            "PC83 chatter foundation regression",
        )

        self.assertNotIn(
            self.member.id,
            self.task.sudo().assigned_user_ids.ids,
        )

        self._assert_no_task_communication()

    def test_05_native_message_post_denied_for_nonmembers(self):

        for user in (
            self.outsider,
            self.owner,
        ):

            task = self._as_user(
                self.task,
                    user,
            )

            with self.subTest(user=user.id):

                with self.assertRaises(AccessError):

                        task.message_post(
                        body="Unauthorized test message",
                        message_type="comment",
                    )

                        
    def test_06_direct_message_creation_disabled(self):

        Message = self.env["mail.message"].sudo()

        with self.assertRaises(AccessError):

            Message.create({
                "model": "project.task.item",
                "res_id": self.task.id,
                "body": "Direct message",
            })

        with self.assertRaises(AccessError):

            Message.with_context(
                default_model="project.task.item",
                default_res_id=self.task.id,
            ).create({
                "body": "Default-based message",
            })

        self._assert_no_task_communication()

    def test_07_follower_creation_disabled(self):

        with self.assertRaises(AccessError):

            self.env["mail.followers"].sudo().create({
                "res_model": "project.task.item",
                "res_id": self.task.id,
                "partner_id": self.member.partner_id.id,
            })

        task = self._as_user(
            self.task,
            self.manager,
        )

        with self.assertRaises(AccessError):

            task.message_subscribe(
                partner_ids=[
                    self.member.partner_id.id,
                ],
            )

    def test_08_attachment_creation_disabled(self):

        with self.assertRaises(AccessError):

            self.env["ir.attachment"].sudo().create({
                "name": "Task attachment.txt",
                "raw": b"Protected test content",
                "res_model": "project.task.item",
                "res_id": self.task.id,
                "public": True,
            })

    def test_09_activity_creation_disabled(self):

        task_model = self.env[
            "ir.model"
        ]._get("project.task.item")

        with self.assertRaises(AccessError):

            self.env["mail.activity"].sudo().create({
                "res_model_id": task_model.id,
                "res_id": self.task.id,
                "user_id": self.member.id,
            })

    def test_10_native_thread_lookup_disabled(self):

        Task = self._as_user(
            self.env["project.task.item"],
            self.manager,
        )

        thread = Task._get_thread_with_access(
            self.task.id,
            mode="read",
        )

        self.assertFalse(thread)

        with self.assertRaises(AccessError):

            self.env["mail.message"]._message_fetch(
                domain=None,
                thread=thread,
            )