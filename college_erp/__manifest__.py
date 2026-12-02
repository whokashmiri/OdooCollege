
{
    'name': 'College ERP',
    'version': '19.0.1.0',
    'category': 'Education',
    'summary': 'College management system',
    'description': """
        College ERP
        Covers all aspects of college administration.
    """,
    'author': 'Config LLC',
    'maintainer': 'Aaqib Mir',
    'website': 'https://configllc.com',
    'license': 'LGPL-3',
    'sequence': 0,
    'depends': ['base'],
    'data': [
        "security/college.erp.security.xml",
        "security/ir.model.access.csv",
        "views/college_student_views.xml",
        "views/college_erp_menus_views.xml",
        ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
