import json
import re

from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_attachment_http",
)
class TestTaskAttachmentHTTP(
    MembershipFixtureMixin,
    HttpCase,
):

    FILE_CONTENT = b"PC834-PRIVATE-HTTP-FILE"

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.task = cls._as_user(

            cls.env["project.task.item"],

            cls.manager,

        ).create({

            "name": "PC834 HTTP Attachment Task",

            "workspace_id": cls.project_a.id,

        })

    def _login(self, user):

        self.authenticate(

            user.login,

            "pc4-test-password",

        )

        self.assertEqual(
            self.session.uid,
            user.id,
        )

    def _csrf_token(self):

        response = self.url_open(
            "/odoo"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        match = re.search(

            r"""csrf_token\s*[:=]\s*["']([^"']+)["']""",

            response.text,

        )

        self.assertTrue(

            match,

            "Native web client CSRF token not found.",

        )

        return match.group(1)

    def _upload(

        self,

        filename="inspection.txt",

        content=None,

        csrf=True,

    ):

        if content is None:

            content = self.FILE_CONTENT

        data = {

            "caption": "Protected HTTP attachment",

        }

        if csrf:

            data["csrf_token"] = (
                self._csrf_token()
            )

        return self.url_open(

            f"/project_collaboration/task/"
            f"{self.task.id}/attachment/upload",

            data=data,

            files={

                "ufile": (

                    filename,

                    content,

                    "application/octet-stream",

                ),

            },

        )

    def _upload_ok(self):

        response = self._upload()

        self.assertEqual(

            response.status_code,

            200,

            response.text,

        )

        result = response.json()

        self.assertTrue(
            result["success"]
        )

        return result["attachment"]

    def _download(self, attachment_id):

        return self.url_open(

            f"/project_collaboration/task/"
            f"{self.task.id}/attachment/"
            f"{attachment_id}/download"

        )

    def _server_upload(self):

        return self._as_user(

            self.task,

            self.manager,

        )._pc_post_task_attachment(

            "inspection.txt",

            self.FILE_CONTENT,

            "Protected server attachment",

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

    # --------------------------------------------------
    # Test 01 - Authorized upload and download
    # --------------------------------------------------

    def test_01_member_upload_download(self):

        self._login(
            self.member
        )

        metadata = self._upload_ok()

        for user in (
            self.member,
            self.manager,
        ):

            with self.subTest(
                user=user.login
            ):

                self._login(user)

                response = self._download(
                    metadata["id"]
                )

                self.assertEqual(
                    response.status_code,
                    200,
                )

                self.assertEqual(
                    response.content,
                    self.FILE_CONTENT,
                )

                self.assertIn(

                    "attachment",

                    response.headers.get(
                        "Content-Disposition",
                        "",
                    ),

                )

                self.assertIn(

                    "no-store",

                    response.headers.get(
                        "Cache-Control",
                        "",
                    ),

                )

                self.assertEqual(

                    response.headers.get(
                        "X-Content-Type-Options"
                    ),

                    "nosniff",

                )

        attachment = self.env[
            "ir.attachment"
        ].sudo().browse(
            metadata["id"]
        )

        self.assertEqual(
            attachment.create_uid,
            self.member,
        )

        self.assertEqual(
            attachment.pc_task_id,
            self.task,
        )

    # --------------------------------------------------
    # Test 02 - Unauthorized HTTP access
    # --------------------------------------------------

    def test_02_nonmember_upload_and_download_denied(self):

        metadata = self._server_upload()

        for user in (

            self.owner,

            self.admin,

            self.outsider,

            self.foreign_user,

        ):

            with self.subTest(
                user=user.login
            ):

                self._login(user)

                response = self._download(
                    metadata["id"]
                )

                self.assertEqual(
                    response.status_code,
                    404,
                )

                self.assertNotIn(
                    self.FILE_CONTENT,
                    response.content,
                )

        self._login(
            self.outsider
        )

        response = self._upload()

        self.assertEqual(
            response.status_code,
            404,
        )

    # --------------------------------------------------
    # Test 03 - Same-session access revocation
    # --------------------------------------------------

    def test_03_existing_session_revocation(self):

        self._login(
            self.member
        )

        metadata = self._upload_ok()

        before = self._download(
            metadata["id"]
        )

        self.assertEqual(
            before.status_code,
            200,
        )

        self._as_user(

            self.project_a,

            self.manager,

        ).action_remove_member(

            self.member.id,

            "HTTP attachment revocation",

        )

        # Deliberately retain the existing session.

        self.assertEqual(
            self.session.uid,
            self.member.id,
        )

        after = self._download(
            metadata["id"]
        )

        self.assertEqual(
            after.status_code,
            404,
        )

        self.assertNotIn(
            self.FILE_CONTENT,
            after.content,
        )

        self.assertEqual(
            self._upload().status_code,
            404,
        )

        self.assertTrue(

            self.env["ir.attachment"]
            .sudo()
            .browse(metadata["id"])
            .exists()

        )

    # --------------------------------------------------
    # Test 04 - Generic native download bypasses
    # --------------------------------------------------

    def test_04_native_attachment_endpoints_denied(self):

        metadata = self._server_upload()

        attachment_id = metadata["id"]

        self._login(
            self.manager
        )

        urls = [

            (
                f"/web/content/{attachment_id}"
                "?download=true"
            ),

            (
                f"/web/content/{attachment_id}"
                "?download=true"
                "&access_token=untrusted-token"
            ),

            (
                f"/web/image/{attachment_id}"
            ),

            (
                f"/mail/attachment/pdf_first_page/"
                f"{attachment_id}"
            ),

        ]

        for url in urls:

            with self.subTest(url=url):

                response = self.url_open(
                    url
                )

                # Native image routes may return a
                # placeholder instead of an HTTP error.

                self.assertNotEqual(

                    response.content,

                    self.FILE_CONTENT,

                )

                self.assertNotIn(

                    self.FILE_CONTENT,

                    response.content,

                )

        response = self.url_open(

            "/mail/attachment/zip",

            data={

                "file_ids": str(attachment_id),

                "zip_name": "protected.zip",

                "csrf_token": self._csrf_token(),

            },

        )

        self.assertGreaterEqual(
            response.status_code,
            400,
        )

        result = self._json(

            "/mail/attachment/delete",

            {

                "attachment_id": attachment_id,

                "access_token": "untrusted-token",

            },

        )

        self.assertIn(
            "error",
            result,
        )

        self.assertTrue(

            self.env["ir.attachment"]
            .sudo()
            .browse(attachment_id)
            .exists()

        )

    # --------------------------------------------------
    # Test 05 - Invalid upload and CSRF protection
    # --------------------------------------------------

    def test_05_invalid_upload_and_csrf_denied(self):

        self._login(
            self.manager
        )

        Attachment = self.env[
            "ir.attachment"
        ].sudo()

        before = Attachment.search_count([

            ("pc_task_id", "=", self.task.id),

        ])

        invalid_file = self._upload(

            filename="bad.exe",

            content=b"MZ",

        )

        self.assertEqual(
            invalid_file.status_code,
            400,
        )

        missing_csrf = self._upload(
            csrf=False
        )

        self.assertEqual(
            missing_csrf.status_code,
            400,
        )

        self.assertEqual(

            Attachment.search_count([

                ("pc_task_id", "=", self.task.id),

            ]),

            before,

        )

    # --------------------------------------------------
    # Test 06 - Native history and direct RPC protection
    # --------------------------------------------------

    def test_06_history_and_direct_rpc_restrictions(self):

        metadata = self._server_upload()

        self._login(
            self.member
        )

        result = self._json(

            "/mail/thread/messages",

            {

                "thread_model": "project.task.item",

                "thread_id": self.task.id,

                "fetch_params": {},

            },

        )

        self.assertNotIn(
            "error",
            result,
            result,
        )

        history = result["result"]

        files = history["task_attachments"][
            str(metadata["message_id"])
        ]

        self.assertEqual(
            files[0]["id"],
            metadata["id"],
        )

        self.assertNotIn(

            self.FILE_CONTENT.decode(),

            json.dumps(history),

        )

        self.assertNotIn(
            "access_token",
            files[0],
        )

        direct_read = self._json(

            "/web/dataset/call_kw",

            {

                "model": "ir.attachment",

                "method": "read",

                "args": [
                    [metadata["id"]],
                    ["name", "raw", "datas"],
                ],

                "kwargs": {},

            },

        )

        self.assertIn(
            "error",
            direct_read,
        )

        direct_search = self._json(

            "/web/dataset/call_kw",

            {

                "model": "ir.attachment",

                "method": "search_read",

                "args": [

                    [
                        ("id", "=", metadata["id"]),
                    ],

                ],

                "kwargs": {

                    "fields": ["name"],

                },

            },

        )

        self.assertNotIn(
            "error",
            direct_search,
            direct_search,
        )

        self.assertEqual(

            direct_search["result"],

            [],

        )