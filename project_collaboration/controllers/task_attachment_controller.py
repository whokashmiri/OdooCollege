from werkzeug.exceptions import (
    BadRequest,
    NotFound,
)

from odoo import http

from odoo.http import (
    request,
    content_disposition,
)

from odoo.exceptions import (
    AccessError,
    MissingError,
    ValidationError,
)

from odoo.addons.project_collaboration.models.task_attachment_security import (
    MAX_FILE_SIZE,
)

from .discussion_security import (
    _authorized_task_thread,
)


class ProjectTaskAttachmentController(http.Controller):

    # --------------------------------------------------
    # Authorized task attachment upload
    # --------------------------------------------------

    @http.route(
        "/project_collaboration/task/<int:task_id>/attachment/upload",
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
        readonly=False,
    )
    def task_attachment_upload(
        self,
        task_id,
        ufile=None,
        caption="",
        **kwargs,
    ):

        task = _authorized_task_thread(
            task_id,
            posting=True,
        )

        files = (
            request.httprequest.files
            .getlist("ufile")
        )

        if (
            len(files) != 1
            or len(request.httprequest.files) != 1
            or set(request.httprequest.args)
            or set(request.httprequest.form) - {
                "csrf_token",
                "caption",
            }
        ):

            raise BadRequest(
                "Exactly one file is required."
            )

        uploaded_file = files[0]

        content = uploaded_file.read(
            MAX_FILE_SIZE + 1
        )

        if (
            not content
            or len(content) > MAX_FILE_SIZE
        ):

            raise BadRequest(
                "Invalid attachment size."
            )

        try:

            metadata = task._pc_post_task_attachment(
                filename=uploaded_file.filename,
                content=content,
                caption=caption,
            )

        except (
            AccessError,
            MissingError,
        ):

            raise NotFound() from None

        except ValidationError:

            raise BadRequest(
                "Invalid or unsupported attachment."
            ) from None

        response = request.make_json_response({

            "success": True,

            "attachment": metadata,

        })

        response.headers["Cache-Control"] = (
            "private, no-store, max-age=0"
        )

        return response

    # --------------------------------------------------
    # Authorized task attachment download
    # --------------------------------------------------

    @http.route(
        "/project_collaboration/task/<int:task_id>/attachment/<int:attachment_id>/download",
        type="http",
        auth="user",
        methods=["GET"],
        readonly=True,
    )
    def task_attachment_download(
        self,
        task_id,
        attachment_id,
        **kwargs,
    ):

        if kwargs:

            raise NotFound()

        task = _authorized_task_thread(
            task_id,
            posting=False,
        )

        try:

            filename, content = task.env[
                "ir.attachment"
            ]._pc_download_task_file(
                task.id,
                attachment_id,
            )

        except (
            AccessError,
            MissingError,
        ):

            raise NotFound() from None

        return request.make_response(
            content,
            headers=[

                (
                    "Content-Type",
                    "application/octet-stream",
                ),

                (
                    "Content-Disposition",
                    content_disposition(filename),
                ),

                (
                    "Cache-Control",
                    "private, no-store, max-age=0",
                ),

                (
                    "Pragma",
                    "no-cache",
                ),

                (
                    "X-Content-Type-Options",
                    "nosniff",
                ),

                (
                    "Content-Security-Policy",
                    "default-src 'none'; sandbox",
                ),

            ],
        )