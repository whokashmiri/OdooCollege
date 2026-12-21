from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_attachment_security",
)
class TestTaskAttachmentSecurity(
    MembershipFixtureMixin,
    TransactionCase,
):

    FILE_CONTENT = (
        b"PC834-PROTECTED-FILE-CONTENT"
    )

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        Task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        )

        cls.task = Task.create({

            "name": "PC834 Attachment Task",

            "workspace_id": cls.project_a.id,

        })

        cls.other_task = Task.create({

            "name": "PC834 Other Task",

            "workspace_id": cls.project_a.id,

        })

    def _upload(
        self,
        user,
        task=None,
        filename="inspection.txt",
        content=None,
    ):

        if task is None:

            task = self.task

        if content is None:

            content = self.FILE_CONTENT

        return self._as_user(
            task,
            user,
        )._pc_post_task_attachment(

            filename=filename,

            content=content,

            caption="Protected attachment",

        )

    def _download(
        self,
        user,
        attachment_id,
        task=None,
    ):

        if task is None:

            task = self.task

        return self._as_user(

            self.env["ir.attachment"],

            user,

        )._pc_download_task_file(

            task.id,

            attachment_id,

        )

    def _attachment(self, metadata):

        return self.env[
            "ir.attachment"
        ].sudo().browse(
            metadata["id"]
        )

    def _message(self, metadata):

        return self.env[
            "mail.message"
        ].sudo().browse(
            metadata["message_id"]
        )

    def test_01_manager_upload(self):

        metadata = self._upload(
            self.manager
        )

        attachment = self._attachment(
            metadata
        )

        message = self._message(
            metadata
        )

        self.assertEqual(
            attachment.pc_task_id,
            self.task,
        )

        self.assertEqual(
            attachment.res_model,
            "mail.message",
        )

        self.assertEqual(
            attachment.res_id,
            message.id,
        )

        self.assertEqual(
            attachment.company_id,
            self.company_a,
        )

        self.assertEqual(
            attachment.create_uid,
            self.manager,
        )

        self.assertEqual(
            message.author_id,
            self.manager.partner_id,
        )

        self.assertEqual(
            message.pc_workspace_id,
            self.project_a,
        )

        self.assertEqual(
            attachment.raw,
            self.FILE_CONTENT,
        )

        self.assertFalse(
            attachment.public
        )

        self.assertFalse(
            attachment.access_token
        )

        self.assertFalse(
            message.attachment_ids
        )

    def test_02_member_upload_and_shared_download(self):

        self.assertNotIn(
            self.member,
            self.task.assigned_user_ids,
        )

        metadata = self._upload(
            self.member
        )

        for user in (
            self.manager,
            self.member,
        ):

            with self.subTest(
                user=user.login
            ):

                filename, content = self._download(
                    user,
                    metadata["id"],
                )

                self.assertEqual(
                    filename,
                    "inspection.txt",
                )

                self.assertEqual(
                    content,
                    self.FILE_CONTENT,
                )

    def test_03_unauthorized_users_denied(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "Attachment client test",
        )

        project.action_activate_member(
            self.client.id,
            "Attachment client activation",
        )

        metadata = self._upload(
            self.manager
        )

        for user in (
            self.owner,
            self.admin,
            self.outsider,
            self.foreign_user,
            self.client,
        ):

            with self.subTest(
                user=user.login
            ):

                with self.assertRaises(AccessError):

                    self._upload(user)

                with self.assertRaises(AccessError):

                    self._download(
                        user,
                        metadata["id"],
                    )

    def test_04_membership_removal_revokes_access(self):

        metadata = self._upload(
            self.member
        )

        self._download(
            self.member,
            metadata["id"],
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(

            self.member.id,

            "Task attachment revocation",

        )

        with self.assertRaises(AccessError):

            self._download(
                self.member,
                metadata["id"],
            )

        with self.assertRaises(AccessError):

            self._upload(
                self.member
            )

        self.assertTrue(
            self._attachment(
                metadata
            ).exists()
        )

        self._download(
            self.manager,
            metadata["id"],
        )

    def test_05_terminal_task_history_only(self):

        metadata = self._upload(
            self.manager
        )

        self._as_user(
            self.task,
            self.manager,
        ).action_transition(
            "cancelled"
        )

        with self.assertRaises(AccessError):

            self._upload(
                self.manager
            )

        self._download(
            self.member,
            metadata["id"],
        )

    def test_06_invalid_files_denied(self):

        samples = [

            (
                "../private.txt",
                b"Invalid filename",
            ),

            (
                "program.exe",
                b"MZ",
            ),

            (
                "file.svg",
                b"<svg></svg>",
            ),

            (
                "file.html",
                b"<html></html>",
            ),

            (
                "fake.pdf",
                b"Not a PDF",
            ),

            (
                "fake.png",
                b"Not an image",
            ),

            (
                "fake.jpg",
                b"Not an image",
            ),

            (
                "text.txt",
                b"\xff\xfe",
            ),

            (
                "oversized.txt",
                b"x" * (10 * 1024 * 1024 + 1),
            ),

        ]

        for filename, content in samples:

            with self.subTest(filename=filename):

                with self.assertRaises(
                    ValidationError
                ):

                    self._upload(

                        self.manager,

                        filename=filename,

                        content=content,

                    )

    def test_07_direct_creation_and_forged_grant_denied(self):

        metadata = self._upload(
            self.manager
        )

        Attachment = self._as_user(

            self.env["ir.attachment"],

            self.manager,

        ).sudo()

        vals = {

            "name": "Forbidden.txt",

            "raw": b"Forbidden",

            "type": "binary",

            "res_model": "mail.message",

            "res_id": metadata["message_id"],

            "pc_task_id": self.task.id,

            "company_id": self.company_a.id,

            "public": False,

        }

        with self.assertRaises(AccessError):

            Attachment.create(vals)

        with self.assertRaises(AccessError):

            Attachment.with_context(

                _pc_task_attachment_create=(
                    "forged-token",
                    self.manager.id,
                    self.task.id,
                    metadata["message_id"],
                ),

            ).create(vals)

        with self.assertRaises(AccessError):

            Attachment.create({

                "name": "Direct task file",

                "raw": b"Forbidden",

                "res_model": "project.task.item",

                "res_id": self.task.id,

            })

    def test_08_generic_reads_and_tokens_denied(self):

        metadata = self._upload(
            self.manager
        )

        attachment = self._attachment(
            metadata
        )

        Attachment = self._as_user(

            self.env["ir.attachment"],

            self.member,

        )

        self.assertFalse(

            Attachment.search([
                ("id", "=", attachment.id),
            ])

        )

        with self.assertRaises(AccessError):

            Attachment.browse(
                attachment.id
            ).read([
                "name",
                "raw",
            ])

        with self.assertRaises(AccessError):

            attachment.generate_access_token()

        self.assertFalse(

            attachment._has_attachments_ownership([
                "untrusted-token",
            ])

        )

        with self.assertRaises(AccessError):

            attachment._to_http_stream()

    def test_09_immutability_and_retention(self):

        attachment = self._attachment(

            self._upload(
                self.manager
            )

        )

        for vals in (

            {"public": True},

            {"access_token": "unauthorized"},

            {"raw": b"Modified"},

            {"name": "Modified.txt"},

            {"pc_task_id": self.other_task.id},

            {"res_model": "res.partner"},

            {"res_id": self.other_task.id},

        ):

            with self.subTest(vals=vals):

                with self.assertRaises(AccessError):

                    attachment.write(vals)

        with self.assertRaises(AccessError):

            attachment.unlink()

        with self.assertRaises(AccessError):

            attachment.copy()

        with self.assertRaises(AccessError):

            attachment.copy_data()

    def test_10_cross_task_download_and_linking_denied(self):

        metadata = self._upload(
            self.manager
        )

        with self.assertRaises(AccessError):

            self._download(

                self.manager,

                metadata["id"],

                task=self.other_task,

            )

        with self.assertRaises(AccessError):

            self.env["mail.message"].sudo().create({

                "body": "Unrelated message",

                "message_type": "comment",

                "attachment_ids": [
                    Command.link(metadata["id"]),
                ],

            })

        with self.assertRaises(AccessError):

            self._as_user(

                self.other_task,

                self.manager,

            ).message_post(

                body="Cross-task attachment",

                attachment_ids=[
                    metadata["id"],
                ],

            )

    def test_11_authorized_history_metadata(self):

        metadata = self._upload(
            self.manager
        )

        other_metadata = self._upload(
            self.manager,
            task=self.other_task,
        )

        result = self._as_user(

            self.env["mail.message"],

            self.member,

        )._pc_fetch_task_history(
            self.task.id,
            fetch_params={},
        )

        files = result["task_attachments"]

        self.assertIn(
            str(metadata["message_id"]),
            files,
        )

        self.assertNotIn(
            str(other_metadata["message_id"]),
            files,
        )

        row = files[
            str(metadata["message_id"])
        ][0]

        self.assertEqual(
            row["id"],
            metadata["id"],
        )

        self.assertNotIn(
            "access_token",
            row,
        )

        self.assertNotIn(
            "raw",
            row,
        )

    def test_12_atomic_upload_rollback(self):

        Message = self.env[
            "mail.message"
        ].sudo()

        domain = [

            ("model", "=", "project.task.item"),

            ("res_id", "=", self.task.id),

        ]

        before = Message.search_count(
            domain
        )

        AttachmentClass = type(
            self.env["ir.attachment"]
        )

        with patch.object(

            AttachmentClass,

            "create",

            side_effect=AccessError(
                "Simulated attachment creation failure"
            ),

        ):

            with self.assertRaises(AccessError):

                self._upload(
                    self.manager
                )

        self.assertEqual(

            Message.search_count(domain),

            before,

        )