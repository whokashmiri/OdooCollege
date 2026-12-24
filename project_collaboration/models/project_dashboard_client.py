from odoo import _, api, fields, models
from odoo.exceptions import (
    AccessError,
    ValidationError,
)


MEMBERSHIP_MODEL = "project.workspace.member"

SNAPSHOT_MODEL = (
    "project.client.progress.snapshot"
)

WORKSPACE_MODEL = "project.workspace"


class ProjectDashboardClient(models.AbstractModel):

    _inherit = "project.dashboard.service"

    # ==================================================
    # SECTION 1
    # Publication authorization
    # ==================================================

    @api.model
    def _pc_publication_workspace(
        self,
        workspace_id,
    ):

        self._require_scope("managed")

        if (
            type(workspace_id) is not int
            or workspace_id <= 0
        ):

            raise AccessError(
                _("Invalid publication project.")
            )

        workspace_ids = (
            self._pc_participation_workspace_ids(
                "managed"
            )
        )

        if workspace_id not in workspace_ids:

            raise AccessError(
                _("Unauthorized publication project.")
            )

        workspace = self.env[
            WORKSPACE_MODEL
        ].search([
            ("id", "=", workspace_id),
            ("active", "=", True),
        ], limit=1)

        if not workspace:

            raise AccessError(
                _("Unauthorized publication project.")
            )

        if not workspace.company_id.active:

            raise AccessError(
                _("The project company is inactive.")
            )

        workspace._check_project_manager_authority()

        return workspace

    # ==================================================
    # SECTION 2
    # Eligible client membership lookup
    # ==================================================

    @api.model
    def _pc_publication_memberships(
        self,
        workspace,
        membership_id=None,
    ):

        domain = [
            ("workspace_id", "=", workspace.id),

            (
                "company_id",
                "=",
                workspace.company_id.id,
            ),

            ("state", "=", "active"),

            ("role", "=", "client"),
        ]

        if membership_id is not None:

            if (
                type(membership_id) is not int
                or membership_id <= 0
            ):

                raise AccessError(
                    _("Invalid client membership.")
                )

            domain.append((
                "id",
                "=",
                membership_id,
            ))

        Membership = self.env[
            MEMBERSHIP_MODEL
        ].sudo()

        memberships = Membership.search(domain)

        eligible = Membership.browse()

        for membership in memberships:

            user = membership.user_id

            try:

                Membership._check_user_eligibility(
                    workspace,
                    user,
                    "client",
                )

            except ValidationError:

                continue

            if user.share:

                continue

            eligible |= membership

        return eligible

    @api.model
    def _pc_require_client_membership(
        self,
        workspace,
        membership_id,
    ):

        if (
            type(membership_id) is not int
            or membership_id <= 0
        ):

            raise AccessError(
                _("Invalid client membership.")
            )

        membership = (
            self._pc_publication_memberships(
                workspace,
                membership_id,
            )
        )

        if len(membership) != 1:

            raise AccessError(
                _("Unauthorized client membership.")
            )

        return membership

    # ==================================================
    # SECTION 3
    # Authorized publication candidate list
    # ==================================================

    @api.model
    def pc_get_client_publication_candidates(
        self,
        workspace_id,
    ):

        service = self._pc_reporting_service()

        workspace = (
            service._pc_publication_workspace(
                workspace_id
            )
        )

        memberships = (
            service._pc_publication_memberships(
                workspace
            )
        )

        snapshots = service.env[
            SNAPSHOT_MODEL
        ].sudo().search([
            (
                "membership_id",
                "in",
                memberships.ids,
            ),
            ("revoked_at", "=", False),
        ])

        published = {
            snapshot.membership_id.id: snapshot
            for snapshot in snapshots
        }

        result = []

        for membership in memberships:

            snapshot = published.get(
                membership.id
            )

            result.append({
                "membership_id": membership.id,

                "client_name": membership.user_id.name,

                "published": bool(snapshot),

                "published_at": (
                    fields.Datetime.to_string(
                        snapshot.published_at
                    )
                    if snapshot
                    else None
                ),
            })

        return result

    # ==================================================
    # SECTION 4
    # Publish progress
    # ==================================================

    @api.model
    def pc_publish_client_progress(
        self,
        workspace_id,
        membership_id,
    ):

        service = self._pc_reporting_service()

        service._require_scope("managed")

        service.env[
            "project.security.guard"
        ]._acquire()

        workspace = (
            service._pc_publication_workspace(
                workspace_id
            )
        )

        membership = (
            service._pc_require_client_membership(
                workspace,
                membership_id,
            )
        )

        # Calculate progress using the manager's
        # ordinary authorized reporting environment.

        progress_data = service._progress_summary([
            ("workspace_id", "=", workspace.id),
            ("workspace_id.active", "=", True),
        ])

        progress = progress_data["progress"]

        values = {
            "project_name": workspace.name,

            "progress": progress,

            "published_by_id": service.env.uid,

            "published_at": fields.Datetime.now(),

            "revoked_at": False,
        }

        Snapshot = service.env[
            SNAPSHOT_MODEL
        ].sudo()

        snapshot = Snapshot.search([
            ("membership_id", "=", membership.id),
        ], limit=1)

        if snapshot:

            snapshot.write(values)

        else:

            snapshot = Snapshot.create({
                **values,
                "membership_id": membership.id,
            })

        return {
            "published": True,

            "membership_id": membership.id,

            "progress": snapshot.progress,

            "published_at": (
                fields.Datetime.to_string(
                    snapshot.published_at
                )
            ),
        }

    # ==================================================
    # SECTION 5
    # Explicit publication revocation
    # ==================================================

    @api.model
    def pc_revoke_client_progress(
        self,
        workspace_id,
        membership_id,
    ):

        service = self._pc_reporting_service()

        service._require_scope("managed")

        service.env[
            "project.security.guard"
        ]._acquire()

        workspace = (
            service._pc_publication_workspace(
                workspace_id
            )
        )

        membership = (
            service._pc_require_client_membership(
                workspace,
                membership_id,
            )
        )

        snapshots = service.env[
            SNAPSHOT_MODEL
        ].sudo().search([
            ("membership_id", "=", membership.id),
            ("revoked_at", "=", False),
        ])

        if snapshots:

            snapshots.write({
                "revoked_at": fields.Datetime.now(),
            })

        return {
            "published": False,
        }

    # ==================================================
    # SECTION 6
    # Secure read-only client dashboard
    # ==================================================

    @api.model
    def _client_dashboard(self):

        self._require_scope("client")

        memberships = self.env[
            MEMBERSHIP_MODEL
        ].search([
            ("user_id", "=", self.env.uid),

            ("state", "=", "active"),

            ("role", "=", "client"),

            (
                "company_id",
                "in",
                self.env.companies.ids,
            ),
        ])

        if not memberships:

            return super()._client_dashboard()

        snapshots = self.env[
            SNAPSHOT_MODEL
        ].sudo().search([
            (
                "membership_id",
                "in",
                memberships.ids,
            ),

            ("revoked_at", "=", False),
        ])

        projects = []

        for snapshot in snapshots:

            membership = snapshot.membership_id

            # Re-check the exact publication boundary.
            # Elevated access here is classification,
            # not live private project reporting.

            if (
                membership.user_id.id != self.env.uid

                or membership.state != "active"

                or membership.role != "client"

                or membership.company_id.id not in (
                    self.env.companies.ids
                )

                or not membership.company_id.active

                or not membership.workspace_id.active
            ):

                continue

            projects.append({
                "project_name": snapshot.project_name,

                "progress": snapshot.progress,

                "published_at": (
                    fields.Datetime.to_string(
                        snapshot.published_at
                    )
                ),
            })

        if not projects:

            # Preserve the existing Lesson 10.1
            # fail-closed response and regression test.

            return super()._client_dashboard()

        return {
            "available": True,

            "projects": projects,
        }


class ProjectMembershipPublicationSecurity(models.Model):

    _inherit = "project.workspace.member"

    def write(self, vals):

        result = super().write(vals)

        if not {"state", "role"}.intersection(vals):

            return result

        invalid_memberships = self.filtered(
            lambda membership: (
                membership.state != "active"
                or membership.role != "client"
            )
        )

        if invalid_memberships:

            snapshots = self.env[
                SNAPSHOT_MODEL
            ].sudo().search([
                (
                    "membership_id",
                    "in",
                    invalid_memberships.ids,
                ),

                ("revoked_at", "=", False),
            ])

            if snapshots:

                snapshots.write({
                    "revoked_at": (
                        fields.Datetime.now()
                    ),
                })

        return result