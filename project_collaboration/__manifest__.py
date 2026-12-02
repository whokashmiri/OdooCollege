
{
    "name": "Project Collaboration",
    "version": "19.0.1.1.1",
    "summary": "Secure multi-company project management and collaboration",
    "description": """
        Project Collaboration
        =====================

        A multi-company project management and collaboration
        application for Odoo 19 Community Edition.
    """,
    "category": "Services/Project",
    "license": "LGPL-3",
    "sequence": 1,
    "depends": [
        "base",
    ],
    "data": [
        "security/project_security.xml",
        "views/company_views.xml",
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
}
