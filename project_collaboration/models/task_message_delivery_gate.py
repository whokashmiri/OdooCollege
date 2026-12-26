from odoo import api, models
from odoo.exceptions import AccessError


TASK_MODEL = "project.task.item"


def _deny_task_delivery(env, message_id):

    if not message_id:
        return

    message = env[
        "mail.message"
    ].sudo().browse(
        message_id,
    ).exists()

    if not message:
        return

    protected = bool(
        message.pc_workspace_id
        or message.model == TASK_MODEL
    )

    # Protect legacy channel messages even if
    # their ownership marker is missing.
    if (
        not protected
        and message.model == "discuss.channel"
        and message.res_id
    ):

        channel = env[
            "discuss.channel"
        ].sudo().browse(
            message.res_id
        ).exists()

        protected = bool(channel.workspace_id)

    if protected:

        raise AccessError(
            env._(
                "Native delivery of protected project "
                "messages is not permitted through "
                "this operation."
            )
        )


def _check_delivery_create(records, vals_list):

    defaults = records.default_get([
        "mail_message_id",
    ])

    for vals in vals_list:

        effective = {
            **defaults,
            **vals,
        }

        _deny_task_delivery(
            records.env,
            effective.get("mail_message_id"),
        )


def _check_delivery_write(records, vals):

    for record in records.sudo():

        _deny_task_delivery(
            records.env,
            record.mail_message_id.id,
        )

    if "mail_message_id" in vals:

        _deny_task_delivery(
            records.env,
            vals["mail_message_id"],
        )


class MailNotificationTaskDeliveryGate(models.Model):

    _inherit = "mail.notification"

    @api.model_create_multi
    def create(self, vals_list):

        _check_delivery_create(
            self,
            vals_list,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_delivery_write(
            self,
            vals,
        )

        return super().write(vals)


class MailMailTaskDeliveryGate(models.Model):

    _inherit = "mail.mail"

    @api.model_create_multi
    def create(self, vals_list):

        _check_delivery_create(
            self,
            vals_list,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_delivery_write(
            self,
            vals,
        )

        return super().write(vals)

    def send(self, *args, **kwargs):

        _check_delivery_write(
            self,
            {},
        )

        return super().send(
            *args,
            **kwargs,
        )


class MailMessageScheduleTaskDeliveryGate(models.Model):

    _inherit = "mail.message.schedule"

    @api.model_create_multi
    def create(self, vals_list):

        _check_delivery_create(
            self,
            vals_list,
        )

        return super().create(vals_list)

    def write(self, vals):

        _check_delivery_write(
            self,
            vals,
        )

        return super().write(vals)