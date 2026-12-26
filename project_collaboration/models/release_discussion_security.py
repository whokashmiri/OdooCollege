from odoo import api, models
from odoo.exceptions import AccessError


def _is_protected_discussion_target(
    env,
    model_name,
    record_id,
):
    """
    Classify a native mail operation's target.

    Elevated access is used only to determine whether
    the target belongs to a protected discussion.
    """

    if model_name not in (
        "discuss.channel",
        "mail.message",
    ):
        return False

    if not record_id:
        return False

    try:
        record_id = int(record_id)
    except (TypeError, ValueError, OverflowError):
        raise AccessError(
            env._("Invalid discussion reference.")
        ) from None

    if model_name == "discuss.channel":

        channel = env[
            "discuss.channel"
        ].sudo().browse(record_id).exists()

        return bool(channel.workspace_id)

    message = env[
        "mail.message"
    ].sudo().browse(record_id).exists()

    if not message:
        return False

    if message.model != "discuss.channel":
        return False

    if message.pc_workspace_id:
        return True

    # Also classify legacy messages by their
    # actual channel rather than trusting a marker.
    channel = env[
        "discuss.channel"
    ].sudo().browse(
        message.res_id
    ).exists()

    return bool(channel.workspace_id)


class DiscussChannelReleaseSecurity(models.Model):

    _inherit = "discuss.channel"

    def _check_access(self, operation):

        result = super()._check_access(operation)

        if self.env.su or not self:
            return result

        Security = self.env[
            "project.communication.security"
        ]

        forbidden = self.browse()

        for channel in self:

            workspace = channel.sudo().workspace_id

            if not workspace:
                continue

            if not Security._has_access(workspace):

                forbidden |= channel

        if not forbidden:
            return result

        if result:
            forbidden |= result[0]

        error_message = self.env._(
            "Access to this protected project "
            "discussion has been denied."
        )

        return (
            forbidden,
            lambda: AccessError(error_message),
        )


class IrAttachmentDiscussionReleaseSecurity(models.Model):

    _inherit = "ir.attachment"

    @api.model
    def _pc_is_task_attachment_target(
        self,
        model_name,
        record_id,
    ):

        if _is_protected_discussion_target(
            self.env,
            model_name,
            record_id,
        ):
            return True

        return super()._pc_is_task_attachment_target(
            model_name,
            record_id,
        )


class MailFollowersDiscussionReleaseSecurity(models.Model):

    _inherit = "mail.followers"

    @api.model
    def _pc_check_discussion_follower_target(
        self,
        model_name,
        record_id,
    ):

        if _is_protected_discussion_target(
            self.env,
            model_name,
            record_id,
        ):
            raise AccessError(
                self.env._(
                    "Protected project discussions "
                    "use project membership instead "
                    "of native mail followers."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):

        defaults = self.default_get([
            "res_model",
            "res_id",
        ])

        for vals in vals_list:

            effective = {
                **defaults,
                **vals,
            }

            self._pc_check_discussion_follower_target(
                effective.get("res_model"),
                effective.get("res_id"),
            )

        return super().create(vals_list)

    def write(self, vals):

        for follower in self.sudo():

            # Check the original target.
            self._pc_check_discussion_follower_target(
                follower.res_model,
                follower.res_id,
            )

            # Check the proposed destination.
            self._pc_check_discussion_follower_target(
                vals.get(
                    "res_model",
                    follower.res_model,
                ),
                vals.get(
                    "res_id",
                    follower.res_id,
                ),
            )

        return super().write(vals)