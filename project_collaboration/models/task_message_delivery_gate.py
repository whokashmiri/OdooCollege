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

    if message and message.model == TASK_MODEL:

        raise AccessError(
            env._(
                "Task message delivery is "
                "not enabled for this operation."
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