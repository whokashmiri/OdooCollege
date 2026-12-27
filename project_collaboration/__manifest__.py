{
    "name": "Project Collaboration",
    "author": "WhoKashmiri@ConfigLLC",
    "version": "19.0.1.8.0",
    "summary": (
        "Secure multi-company project management "
        "and collaboration"
    ),
    "description": """
        Project Collaboration
        =====================
        A multi-company project management and
        collaboration application for Odoo 19
        Community Edition.
    """,
    "category": "Services/Project",
    "license": "LGPL-3",
    "sequence": 1,
    "depends": [
        "base",
        "web",
        "mail"
    ],

    "data": [
        "data/project_security_guard.xml",

        "security/project_security.xml",
        "security/ir.model.access.csv",
        "security/project_record_rules.xml",
        "security/project_workspace_rules.xml",
        "security/project_task_rules.xml",
        "security/project_discussion_rules.xml",
        "security/task_chatter_foundation_rules.xml",
        "security/task_attachment_rules.xml",
        "security/project_notification_rules.xml",
        "security/client_progress_rules.xml",

        "data/project_sequence.xml",
        "data/project_task_sequence.xml",
        "data/project_notification_cron.xml",

        "views/company_admin_views.xml",
        "views/company_views.xml",

        "wizard/company_config_wizard_views.xml",
        "wizard/my_access_wizard_views.xml",
        "wizard/membership_management_wizard_views.xml",

        "views/project_registration_views.xml",
        "views/project_views.xml",
        "views/project_membership_views.xml",
        "views/project_audit_views.xml",

        "views/task_views.xml",
        "views/task_tag_views.xml",

        "views/project_kanban_views.xml",
        "views/task_kanban_views.xml",
        "views/task_calendar_views.xml",

        "views/workspace_actions.xml",

        "views/project_menus.xml",
        
        "views/project_notification_views.xml",

        "views/project_dashboard_views.xml",
    ],

    "assets": {

    "web.assets_backend": [
        "project_collaboration/static/src/task_chatter/task_chatter.js",
        "project_collaboration/static/src/task_chatter/task_chatter.xml",
        "project_collaboration/static/src/task_mentions/task_mentions.js",
        "project_collaboration/static/src/task_mentions/task_mentions.xml",
        "project_collaboration/static/src/task_activity/task_activity.js",
        "project_collaboration/static/src/task_activity/task_activity.xml",
        "project_collaboration/static/src/notification_center/notification_center.js",
        "project_collaboration/static/src/notification_center/notification_center.xml",
        "project_collaboration/static/src/dashboard/dashboard.js",
        "project_collaboration/static/src/dashboard/dashboard.xml",
        "project_collaboration/static/src/dashboard/dashboard.scss",
        ],

    },

    "installable": True,
    "application": True,
    "auto_install": False,
}
