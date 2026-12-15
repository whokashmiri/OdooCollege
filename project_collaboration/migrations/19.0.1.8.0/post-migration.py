from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    if not version:
        return

    env = api.Environment(
        cr,
        SUPERUSER_ID,
        {},
    )

    workspaces = env[
        "project.workspace"
    ].with_context(
        active_test=False,
    ).search([])

    workspaces._sync_project_discussion_members()