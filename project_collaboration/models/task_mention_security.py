from odoo import models
from odoo.exceptions import AccessError, MissingError


MAX_MENTION_RECIPIENTS = 10
MAX_MENTION_RESULTS = 20
MAX_MENTION_SEARCH_LENGTH = 100


class ProjectTaskMentionSecurity(models.Model):
    _inherit = "project.task.item"

    def _pc_mention_candidates(self):
        """Return eligible project mention identities."""

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=False,
        )

        workspace = task.sudo().workspace_id

        security = task.env[
            "project.communication.security"
        ]

        eligible_users = security._eligible_users(
            workspace,
        )

        result = []

        for user in eligible_users:

            partner = user.partner_id

            if (
                not user.active
                or user.share
                or not partner
                or not partner.active
                or workspace.company_id
                    not in user.company_ids
            ):
                continue

            candidate_task = task.with_user(
                user.id,
            ).with_context(
                allowed_company_ids=[
                    workspace.company_id.id,
                ],
            )

            try:

                candidate_task.check_access("read")

            except (AccessError, MissingError):

                continue

            result.append({
                "id": partner.id,
                "name": partner.name or "",
            })

        return sorted(
            result,
            key=lambda item: (
                item["name"].casefold(),
                item["id"],
            ),
        )

    def _pc_search_task_mentions(
        self,
        search="",
        limit=8,
    ):
        """Project-restricted autocomplete."""

        task = self.sudo(False)

        task._pc_require_task_communication_access(
            posting=True,
        )

        if (
            not isinstance(search, str)
            or len(search) > MAX_MENTION_SEARCH_LENGTH
            or type(limit) is not int
            or not 1 <= limit <= MAX_MENTION_RESULTS
        ):
            raise AccessError(
                self.env._(
                    "Invalid mention search parameters."
                )
            )

        term = search.strip().removeprefix(
            "@",
        ).strip().casefold()

        candidates = task._pc_mention_candidates()

        matches = [
            candidate
            for candidate in candidates
            if term in candidate["name"].casefold()
        ]

        return matches[:limit]

    def _pc_resolve_task_mentions(
        self,
        partner_ids,
    ):
        """Validate selected identities at posting time."""

        task = self.sudo(False)

        error = self.env._(
            "One or more mention recipients "
            "are not authorized for this task."
        )

        if (
            not isinstance(partner_ids, list)
            or len(partner_ids) > MAX_MENTION_RECIPIENTS
        ):
            raise AccessError(error)

        if any(
            type(partner_id) is not int
            or partner_id <= 0
            or partner_id > 2147483647
            for partner_id in partner_ids
        ):
            raise AccessError(error)

        if len(set(partner_ids)) != len(partner_ids):
            raise AccessError(error)

        task._pc_require_task_communication_access(
            posting=True,
        )

        if not partner_ids:
            return []

        candidates = {
            candidate["id"]: candidate
            for candidate in task._pc_mention_candidates()
        }

        if not set(partner_ids).issubset(candidates):
            raise AccessError(error)

        return [
            candidates[partner_id]
            for partner_id in partner_ids
        ]