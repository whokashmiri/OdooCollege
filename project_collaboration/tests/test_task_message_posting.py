from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_message_posting",
)
class TestTaskMessagePosting(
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
            "name": "PC83 Protected Task",
            "workspace_id": cls.project_a.id,
        })

        cls.other_task = Task.create({
            "name": "PC83 Other Task",
            "workspace_id": cls.project_a.id,
        })

        OtherTask = cls._as_user(
            cls.env["project.task.item"],
            cls.second_manager,
        )

        cls.project_b_task = OtherTask.create({
            "name": "PC83 Project B Task",
            "workspace_id": cls.project_b.id,
        })

    def _post(
        self,
        user,
        task=None,
        **kwargs,
    ):

        if task is None:

            task = self.task

        return self._as_user(
            task,
            user,
        ).message_post(
            body="PC83 protected task message",
            **kwargs,
        )

    def test_01_manager_post_ownership_and_author(self):

        message = self._post(
            self.manager,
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
            message.pc_workspace_id.id,
            self.project_a.id,
        )

        self.assertEqual(
            message.author_id.id,
            self.manager.partner_id.id,
        )

        self.assertEqual(
            message.message_type,
            "comment",
        )

        self.assertTrue(message.date)

        self.assertFalse(message.env.su)

    def test_02_unassigned_member_can_post(self):

        self.assertNotIn(
            self.member.id,
            self.task.sudo().assigned_user_ids.ids,
        )

        message = self._post(
            self.member,
        )

        self.assertEqual(
            message.author_id.id,
            self.member.partner_id.id,
        )

        task = self._as_user(
            self.task,
            self.member,
        )

        with self.assertRaises(AccessError):

            task.write({
                "actual_hours": 1.0,
            })

    def test_03_same_task_reply(self):

        parent = self._post(
            self.manager,
        )

        reply = self._post(
            self.member,
            parent_id=parent.id,
        )

        self.assertEqual(
            reply.parent_id.id,
            parent.id,
        )

        self.assertEqual(
            reply.res_id,
            self.task.id,
        )

    def test_04_cross_task_and_project_replies_denied(self):

        parent = self._post(
            self.manager,
            task=self.other_task,
        )

        with self.assertRaises(AccessError):

            self._post(
                self.member,
                parent_id=parent.id,
            )

        foreign_parent = self._post(
            self.second_manager,
            task=self.project_b_task,
        )

        with self.assertRaises(AccessError):

            self._post(
                self.member,
                parent_id=foreign_parent.id,
            )

    def test_05_nonmember_post_search_and_read_denied(self):

        message = self._post(
            self.manager,
        )

        for user in (
            self.outsider,
            self.owner,
            self.admin,
            self.foreign_user,
        ):

            with self.subTest(user=user.id):

                with self.assertRaises(AccessError):

                    self._post(user)

                Message = self._as_user(
                    self.env["mail.message"],
                    user,
                )

                self.assertFalse(
                    Message.search([
                        ("id", "=", message.id),
                    ])
                )

                with self.assertRaises(AccessError):

                    Message.browse(
                        message.id,
                    ).read([
                        "body",
                    ])

    def test_06_active_client_cannot_participate(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "PC83 client invitation",
        )

        project.action_activate_member(
            self.client.id,
            "PC83 client activation",
        )

        message = self._post(
            self.manager,
        )

        # Client cannot post messages.
        with self.assertRaises(AccessError):

            self._post(
                self.client,
            )

        Message = self._as_user(
            self.env["mail.message"],
            self.client,
        )

        # Protected messages cannot appear in client searches.
        self.assertFalse(
            Message.search([
                ("id", "=", message.id),
            ])
        )

        # Client cannot read a protected message directly.
        with self.assertRaises(AccessError):

            Message.browse(
                message.id,
            ).read([
                "body",
            ])

        task = self._as_user(
            self.task,
            self.client,
        )

        # Client cannot access messages through the task record.
        with self.assertRaises(AccessError):

            task.read([
                "message_ids",
            ])

    def test_07_removed_member_loses_history(self):

        message = self._post(
            self.member,
        )

        member_message = self._as_user(
            message,
            self.member,
        )

        self.assertTrue(
            member_message.read([
                "body",
            ])
        )

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "PC83 membership removal",
        )

        with self.assertRaises(AccessError):

            member_message.read([
                "body",
            ])

        with self.assertRaises(AccessError):

            self._post(
                self.member,
            )

        self.assertTrue(
            message.sudo().exists()
        )

    def test_08_cancelled_task_history_read_only(self):

        message = self._post(
            self.manager,
        )

        task = self._as_user(
            self.task,
            self.manager,
        )

        task.action_transition(
            "cancelled",
        )

        self.assertTrue(
            message.read([
                "body",
            ])
        )

        with self.assertRaises(AccessError):

            self._post(
                self.manager,
            )

    def test_09_forged_posting_grant_denied(self):

        Message = self._as_user(
            self.env["mail.message"],
            self.manager,
        ).sudo()

        vals = {
            "model": "project.task.item",
            "res_id": self.task.id,
            "body": "Forged task message",
        }

        with self.assertRaises(AccessError):

            Message.create(vals)

        with self.assertRaises(AccessError):

            Message.with_context(
                _pc_task_post=(
                    "forged-token",
                    self.manager.id,
                    self.task.id,
                ),
            ).create(vals)

    def test_10_unsupported_parameters_and_safe_text(self):

        task = self._as_user(
            self.task,
            self.manager,
        )

        for kwargs in (
            {
                "author_id":
                    self.member.partner_id.id,
            },
            {
                "partner_ids": [
                    self.outsider.partner_id.id,
                ],
            },
            {
                "body_is_html": True,
            },
            {
                "attachments": [
                    ("test.txt", b"private"),
                ],
            },
        ):

            with self.subTest(kwargs=kwargs):

                with self.assertRaises(AccessError):

                    task.message_post(
                        body="Unsupported parameters",
                        **kwargs,
                    )

        message = task.message_post(
            body='<img src="data:image/png;base64,AAAA">',
        )

        self.assertNotIn(
            "<img",
            str(message.body).lower(),
        )

        self.assertFalse(
            message.attachment_ids,
        )

    def test_11_task_message_is_immutable(self):

        message = self._post(
            self.manager,
        )

        with self.assertRaises(AccessError):

            message.sudo().write({
                "body": "Changed message",
            })

        with self.assertRaises(AccessError):

            message.sudo().unlink()

        with self.assertRaises(AccessError):

            self.env[
                "mail.message.reaction"
            ].sudo().create({
                "message_id": message.id,
                "partner_id":
                    self.manager.partner_id.id,
                "content": "👍",
            })

    def test_12_unapproved_delivery_and_attachments_denied(self):

        message = self._post(
            self.manager,
        )

        for model_name in (
            "mail.notification",
            "mail.mail",
            "mail.message.schedule",
        ):

            Model = self.env[
                model_name
            ].sudo()

            self.assertFalse(
                Model.search([
                    (
                        "mail_message_id",
                        "=",
                        message.id,
                    ),
                ])
            )

            with self.subTest(
                model=model_name,
            ):

                with self.assertRaises(AccessError):

                    Model.create({
                        "mail_message_id":
                            message.id,
                    })

        with self.assertRaises(AccessError):

            self.env[
                "ir.attachment"
            ].sudo().create({
                "name": "Forbidden attachment",
                "raw": b"test",
                "res_model": "mail.message",
                "res_id": message.id,
            })

        self.assertFalse(
            self.env["mail.followers"].sudo().search([
                (
                    "res_model",
                    "=",
                    "project.task.item",
                ),
                (
                    "res_id",
                    "=",
                    self.task.id,
                ),
            ])
        )

    def test_13_suspended_member_loses_same_session_access(self):

        message = self._post(
            self.manager,
        )

        member_message = self._as_user(
            message,
            self.member,
        )

        self.assertTrue(
            member_message.read([
                "body",
            ])
        )

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_suspend_member(
            self.member.id,
            "PC83 membership suspension",
        )

        with self.assertRaises(AccessError):

            member_message.read([
                "body",
            ])

        with self.assertRaises(AccessError):

            self._post(
                self.member,
            )

    def test_14_authorized_history_and_company_isolation(self):

        message = self._post(
            self.manager,
        )

        Message = self._as_user(
            self.env["mail.message"],
            self.member,
        )

        history = Message.search([
            ("model", "=", "project.task.item"),
            ("res_id", "=", self.task.id),
        ])

        self.assertIn(
            message.id,
            history.ids,
        )

        self.assertTrue(
            history.read([
                "body",
            ])
        )

        WrongCompany = self._as_user(
            self.env["mail.message"],
            self.member,
            companies=self.company_b,
        )

        self.assertFalse(
            WrongCompany.search([
                ("id", "=", message.id),
            ])
        )