import io
import unicodedata
from pathlib import PurePath

from PIL import Image

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .communication_security import (
    _TASK_ATTACHMENT_CREATE_TOKEN,
)


TASK_MODEL = "project.task.item"

MAX_FILE_SIZE = 10 * 1024 * 1024

MAX_IMAGE_PIXELS = 20_000_000

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".txt": "text/plain",
}


def _deny_attachment(env):

    raise AccessError(
        env._(
            "This task attachment operation "
            "is not authorized."
        )
    )


def _validate_file(env, filename, content):

    # --------------------------------------------------
    # Filename validation
    # --------------------------------------------------

    if not isinstance(filename, str):

        raise ValidationError(
            env._("Invalid filename.")
        )

    filename = unicodedata.normalize(
        "NFC",
        filename,
    ).strip()

    if (
        not filename
        or len(filename) > 200
        or filename in (".", "..")
        or "/" in filename
        or "\\" in filename
        or ":" in filename
        or any(
            unicodedata.category(character)
            .startswith("C")
            for character in filename
        )
    ):

        raise ValidationError(
            env._("Invalid filename.")
        )

    # --------------------------------------------------
    # Binary validation
    # --------------------------------------------------

    if (
        not isinstance(content, bytes)
        or not content
    ):

        raise ValidationError(
            env._("An uploaded file is required.")
        )

    if len(content) > MAX_FILE_SIZE:

        raise ValidationError(
            env._(
                "The file exceeds the "
                "10 MiB attachment limit."
            )
        )

    extension = (
        PurePath(filename)
        .suffix.lower()
    )

    mimetype = ALLOWED_EXTENSIONS.get(
        extension
    )

    if not mimetype:

        raise ValidationError(
            env._(
                "This file format is not supported."
            )
        )

    # --------------------------------------------------
    # PDF signature validation
    # --------------------------------------------------

    if extension == ".pdf":

        if (
            not content.startswith(b"%PDF-")
            or b"%%EOF" not in content[-2048:]
        ):

            raise ValidationError(
                env._("Invalid PDF file.")
            )

    # --------------------------------------------------
    # Image format and dimension validation
    # --------------------------------------------------

    elif extension in (
        ".jpg",
        ".jpeg",
        ".png",
    ):

        expected_format = (
            "PNG"
            if extension == ".png"
            else "JPEG"
        )

        try:

            with Image.open(
                io.BytesIO(content)
            ) as image:

                if image.format != expected_format:

                    raise ValueError(
                        "Image format mismatch"
                    )

                width, height = image.size

                if (
                    width <= 0
                    or height <= 0
                    or width * height
                        > MAX_IMAGE_PIXELS
                ):

                    raise ValueError(
                        "Invalid image dimensions"
                    )

                image.verify()

        except (
            OSError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
        ):

            raise ValidationError(
                env._("Invalid or unsupported image.")
            ) from None

    # --------------------------------------------------
    # Plain text validation
    # --------------------------------------------------

    elif extension == ".txt":

        try:

            text = content.decode(
                "utf-8-sig"
            )

        except UnicodeDecodeError:

            raise ValidationError(
                env._(
                    "Text files must use UTF-8 encoding."
                )
            ) from None

        if any(
            unicodedata.category(character) == "Cc"
            and character not in "\t\r\n"
            for character in text
        ):

            raise ValidationError(
                env._("Invalid text file content.")
            )

        if text.lstrip().lower().startswith((
            "<!doctype html",
            "<html",
            "<script",
            "<svg",
            "<?xml",
        )):

            raise ValidationError(
                env._(
                    "Active markup files are not supported."
                )
            )

    return filename, mimetype


class IrAttachmentTaskSecurity(models.Model):

    _inherit = "ir.attachment"

    # --------------------------------------------------
    # Protected task ownership
    # --------------------------------------------------

    pc_task_id = fields.Many2one(
        comodel_name=TASK_MODEL,
        string="Protected Project Task",
        index=True,
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    # --------------------------------------------------
    # Classify protected attachment targets
    # --------------------------------------------------

    @api.model
    def _pc_is_task_attachment_target(
        self,
        model_name,
        record_id,
    ):

        if model_name == TASK_MODEL:

            return True

        if (
            model_name == "mail.message"
            and record_id
        ):

            try:

                record_id = int(record_id)

            except (
                TypeError,
                ValueError,
                OverflowError,
            ):

                return True

            message = self.env[
                "mail.message"
            ].sudo().browse(
                record_id
            ).exists()

            return bool(
                message
                and message.model == TASK_MODEL
            )

        return False

    def _pc_protected_task_attachments(self):

        return self.sudo().exists().filtered(

            lambda attachment: bool(

                attachment.pc_task_id

                or self._pc_is_task_attachment_target(
                    attachment.res_model,
                    attachment.res_id,
                )

            )

        )

    # --------------------------------------------------
    # Validate the attachment's persistent ownership
    # --------------------------------------------------

    def _pc_check_file_binding(
        self,
        task,
        message,
    ):

        self.ensure_one()

        attachment = self.sudo()

        task_su = task.sudo()

        message_su = message.sudo()

        if (
            not attachment.pc_task_id
            or attachment.pc_task_id.id != task.id

            or attachment.res_model != "mail.message"
            or attachment.res_id != message.id

            or message_su.model != TASK_MODEL
            or message_su.res_id != task.id

            or message_su.pc_workspace_id.id
                != task_su.workspace_id.id

            or attachment.company_id.id
                != task_su.company_id.id

            or attachment.public
            or attachment.access_token
            or attachment.url
            or attachment.res_field
            or attachment.type != "binary"
        ):

            _deny_attachment(self.env)

    # --------------------------------------------------
    # Authorized native attachment creation
    # --------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):

        defaults = self.default_get([
            "res_model",
            "res_id",
            "pc_task_id",
        ])

        grant = self.env.context.get(
            "_pc_task_attachment_create"
        )

        for incoming in vals_list:

            effective = {
                **defaults,
                **incoming,
            }

            is_protected = bool(

                effective.get("pc_task_id")

                or self._pc_is_task_attachment_target(
                    effective.get("res_model"),
                    effective.get("res_id"),
                )

            )

            if not is_protected:

                continue

            if not (
                self.env.su

                and isinstance(grant, tuple)

                and len(grant) == 4

                and grant[0]
                    is _TASK_ATTACHMENT_CREATE_TOKEN

                and grant[1] == self.env.uid

                and grant[2]
                    == effective.get("pc_task_id")

                and grant[3]
                    == effective.get("res_id")

                and effective.get("res_model")
                    == "mail.message"
            ):

                _deny_attachment(self.env)

            allowed_fields = {

                "name",
                "raw",
                "mimetype",
                "type",
                "res_model",
                "res_id",
                "company_id",
                "pc_task_id",
                "public",
                "access_token",
                "url",
                "res_field",
            }

            if set(incoming) - allowed_fields:

                _deny_attachment(self.env)

            caller_env = self.sudo(False).env

            task = caller_env[
                TASK_MODEL
            ].browse(
                grant[2]
            )

            task._pc_require_task_communication_access(
                posting=True,
            )

            message = caller_env[
                "mail.message"
            ].browse(
                grant[3]
            ).exists()

            if not message:

                _deny_attachment(self.env)

            message.check_access("read")

            if (
                message.model != TASK_MODEL
                or message.res_id != task.id

                or message.pc_workspace_id.id
                    != task.sudo().workspace_id.id

                or message.author_id.id
                    != caller_env.user.partner_id.id

                or message.message_type != "comment"

                or effective.get("company_id")
                    != task.sudo().company_id.id

                or effective.get("public")

                or effective.get("access_token")

                or effective.get("url")

                or effective.get("res_field")

                or effective.get("type") != "binary"
            ):

                _deny_attachment(self.env)

            filename, mimetype = _validate_file(
                self.env,
                incoming.get("name"),
                incoming.get("raw"),
            )

            if (
                filename != incoming.get("name")
                or mimetype != incoming.get("mimetype")
            ):

                _deny_attachment(self.env)

        return super().create(vals_list)

    # --------------------------------------------------
    # Prevent mutation and reassignments
    # --------------------------------------------------

    def write(self, vals):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        if "pc_task_id" in vals:

            _deny_attachment(self.env)

        for attachment in self.sudo():

            if self._pc_is_task_attachment_target(

                vals.get(
                    "res_model",
                    attachment.res_model,
                ),

                vals.get(
                    "res_id",
                    attachment.res_id,
                ),

            ):

                _deny_attachment(self.env)

        return super().write(vals)

    def unlink(self):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        return super().unlink()

    def copy(self, *args, **kwargs):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        return super().copy(
            *args,
            **kwargs,
        )

    def copy_data(self, *args, **kwargs):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        return super().copy_data(
            *args,
            **kwargs,
        )

    # --------------------------------------------------
    # Generic ORM access restriction
    # --------------------------------------------------

    def _check_access(self, operation):

        result = super()._check_access(
            operation
        )

        if self.env.su or not self:

            return result

        forbidden = (
            self._pc_protected_task_attachments()
            .sudo(False)
        )

        if not forbidden:

            return result

        if result:

            forbidden |= result[0]

        return (

            forbidden,

            lambda: AccessError(
                self.env._(
                    "Use the protected task "
                    "attachment operation."
                )
            ),

        )

    def read(self, fields=None, load="_classic_read"):

        if (
            not self.env.su
            and self._pc_protected_task_attachments()
        ):

            _deny_attachment(self.env)

        return super().read(
            fields=fields,
            load=load,
        )

    # --------------------------------------------------
    # Generic native token and streaming restrictions
    # --------------------------------------------------

    def _can_return_content(
        self,
        field,
        access_token=None,
    ):

        if self._pc_protected_task_attachments():

            return False

        return super()._can_return_content(
            field,
            access_token,
        )

    def _has_attachments_ownership(
        self,
        *args,
        **kwargs,
    ):

        if self._pc_protected_task_attachments():

            return False

        return super()._has_attachments_ownership(
            *args,
            **kwargs,
        )

    def generate_access_token(
        self,
        *args,
        **kwargs,
    ):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        return super().generate_access_token(
            *args,
            **kwargs,
        )

    def _to_http_stream(
        self,
        *args,
        **kwargs,
    ):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        return super()._to_http_stream(
            *args,
            **kwargs,
        )

    def _to_store(
        self,
        store,
        fields,
        **kwargs,
    ):

        if self._pc_protected_task_attachments():

            _deny_attachment(self.env)

        native = getattr(
            super(),
            "_to_store",
            None,
        )

        if native:

            return native(
                store,
                fields,
                **kwargs,
            )

        return store.add_records_fields(
            self,
            fields,
        )

    # --------------------------------------------------
    # Restricted metadata representation
    # --------------------------------------------------

    def _pc_file_metadata(self):

        self.ensure_one()

        attachment = self.sudo()

        return {

            "id": attachment.id,

            "message_id": attachment.res_id,

            "name": attachment.name,

            "mimetype": attachment.mimetype,

            "size": attachment.file_size,

        }

    # --------------------------------------------------
    # Authorized file retrieval
    # --------------------------------------------------

    @api.model
    def _pc_download_task_file(
        self,
        task_id,
        attachment_id,
    ):

        caller = self.sudo(False)

        if (
            type(task_id) is not int
            or task_id <= 0

            or type(attachment_id) is not int
            or attachment_id <= 0
        ):

            _deny_attachment(self.env)

        task = caller.env[
            TASK_MODEL
        ].browse(
            task_id
        )

        task._pc_require_task_communication_access(
            posting=False,
        )

        attachment = caller.sudo().browse(
            attachment_id
        ).exists()

        if (
            not attachment
            or not attachment.pc_task_id
            or attachment.pc_task_id.id != task.id
        ):

            _deny_attachment(self.env)

        message = caller.env[
            "mail.message"
        ].browse(
            attachment.res_id
        ).exists()

        if not message:

            _deny_attachment(self.env)

        message.check_access("read")

        attachment._pc_check_file_binding(
            task,
            message,
        )

        content = attachment.raw

        if (
            not isinstance(content, bytes)
            or not content
            or len(content) > MAX_FILE_SIZE
        ):

            _deny_attachment(self.env)

        return attachment.name, content

    # --------------------------------------------------
    # Authorized attachment metadata for message history
    # --------------------------------------------------

    @api.model
    def _pc_history_files(
        self,
        task,
        messages,
    ):

        caller = self.sudo(False)

        task = task.with_env(
            caller.env
        )

        messages = messages.with_env(
            caller.env
        )

        task._pc_require_task_communication_access(
            posting=False,
        )

        messages.check_access("read")

        if not messages:

            return {}

        attachments = caller.sudo().search([

            ("pc_task_id", "=", task.id),

            ("res_model", "=", "mail.message"),

            ("res_id", "in", messages.ids),

        ], order="id")

        messages_by_id = {

            message.id: message

            for message in messages

        }

        result = {}

        for attachment in attachments:

            message = messages_by_id[
                attachment.res_id
            ]

            attachment._pc_check_file_binding(
                task,
                message,
            )

            result.setdefault(
                str(message.id),
                [],
            ).append(
                attachment._pc_file_metadata()
            )

        return result


class ProjectTaskAttachmentPosting(models.Model):

    _inherit = TASK_MODEL

    def _pc_post_task_attachment(
        self,
        filename,
        content,
        caption="",
    ):

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        filename, mimetype = _validate_file(
            task.env,
            filename,
            content,
        )

        if (
            not isinstance(caption, str)
            or len(caption) > 10000
        ):

            raise ValidationError(
                task.env._(
                    "Invalid attachment caption."
                )
            )

        body = caption.strip() or (
            task.env._("Attachment: %s", filename)
        )

        # Both the message and its file must succeed.
        # The savepoint also protects callers that catch
        # an exception inside the same transaction.

        with task.env.cr.savepoint():

            message = task.message_post(

                body=body,

                message_type="comment",

                subtype_xmlid="mail.mt_comment",

            )

            grant = (

                _TASK_ATTACHMENT_CREATE_TOKEN,

                task.env.uid,

                task.id,

                message.id,

            )

            attachment = task.env[
                "ir.attachment"
            ].with_context({

                "allowed_company_ids":
                    task.env.companies.ids,

                "_pc_task_attachment_create":
                    grant,

            }).sudo().create({

                "name": filename,

                "raw": content,

                "mimetype": mimetype,

                "type": "binary",

                "res_model": "mail.message",

                "res_id": message.id,

                "pc_task_id": task.id,

                "company_id":
                    task.sudo().company_id.id,

                "public": False,

                "access_token": False,

                "url": False,

                "res_field": False,

            })

            attachment._pc_check_file_binding(
                task,
                message,
            )

            return attachment._pc_file_metadata()


class IrBinaryTaskAttachmentSecurity(models.AbstractModel):

    _inherit = "ir.binary"

    def _find_record(
        self,
        *args,
        **kwargs,
    ):

        record = super()._find_record(
            *args,
            **kwargs,
        )

        if (
            record._name == "ir.attachment"
            and record._pc_protected_task_attachments()
        ):

            _deny_attachment(self.env)

        return record


# ------------------------------------------------------
# Prevent protected attachments being linked through
# unrelated native mail operations.
# ------------------------------------------------------

def _check_attachment_values(
    model,
    values_list,
    *,
    creating=False,
):

    if "attachment_ids" not in model._fields:

        return

    defaults = {}

    if creating and any(
        "attachment_ids" not in values
        for values in values_list
    ):

        defaults = model.default_get([
            "attachment_ids",
        ])

    attachment_ids = set()

    for values in values_list:

        commands = values.get(
            "attachment_ids",
            defaults.get("attachment_ids", []),
        )

        if not commands:

            continue

        for command in commands:

            if type(command) is int:

                attachment_ids.add(command)

                continue

            if not isinstance(
                command,
                (list, tuple),
            ) or not command:

                continue

            operation = command[0]

            if (
                operation in (1, 2, 3, 4)
                and len(command) >= 2
                and type(command[1]) is int
            ):

                attachment_ids.add(
                    command[1]
                )

            elif (
                operation == 6
                and len(command) >= 3
            ):

                attachment_ids.update(

                    attachment_id

                    for attachment_id in command[2]

                    if type(attachment_id) is int

                )

    if not attachment_ids:

        return

    attachments = model.env[
        "ir.attachment"
    ].sudo().browse(
        list(attachment_ids)
    ).exists()

    if attachments._pc_protected_task_attachments():

        _deny_attachment(model.env)


class MailMessageTaskAttachmentBoundary(models.Model):

    _inherit = "mail.message"

    @api.model_create_multi
    def create(self, vals_list):

        _check_attachment_values(
            self,
            vals_list,
            creating=True,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_attachment_values(
            self,
            [vals],
        )

        return super().write(vals)


class MailMailTaskAttachmentBoundary(models.Model):

    _inherit = "mail.mail"

    @api.model_create_multi
    def create(self, vals_list):

        _check_attachment_values(
            self,
            vals_list,
            creating=True,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_attachment_values(
            self,
            [vals],
        )

        return super().write(vals)


class MailActivityTaskAttachmentBoundary(models.Model):

    _inherit = "mail.activity"

    @api.model_create_multi
    def create(self, vals_list):

        _check_attachment_values(
            self,
            vals_list,
            creating=True,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_attachment_values(
            self,
            [vals],
        )

        return super().write(vals)


class MailTemplateTaskAttachmentBoundary(models.Model):

    _inherit = "mail.template"

    @api.model_create_multi
    def create(self, vals_list):

        _check_attachment_values(
            self,
            vals_list,
            creating=True,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_attachment_values(
            self,
            [vals],
        )

        return super().write(vals)


class MailComposeTaskAttachmentBoundary(models.TransientModel):

    _inherit = "mail.compose.message"

    @api.model_create_multi
    def create(self, vals_list):

        _check_attachment_values(
            self,
            vals_list,
            creating=True,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_attachment_values(
            self,
            [vals],
        )

        return super().write(vals)