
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
    'website': 'https://config-llc.com',
    'license': 'LGPL-3',
    'sequence': 1,
    'depends': ['base'],
    'data': [
            "views/college_student.xml",
            "views/college_erp_menus.xml",
            ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
