# -*- coding: utf-8 -*-
{
    'name': 'HRM Employee Management',
    'version': '19.0.1.0.0',
    'category': 'Human Resources',
    'summary': 'Manage employees through a 16-stage pipeline',
    'description': """
HRM Module helps manage the lifecycle of employees from recruitment/interview to onboarding and work.
Key Features:
- 16-stage visual pipeline (Kanban view).
- Custom stage configurations.
- Dynamic drag-and-drop.
    """,
    'author': 'mtr',
    'depends': ['base', 'mail', 'hr'],
    'data': [
        'security/ir.model.access.csv',
        'data/hrm_stage_data.xml',
        'data/hrm_employee_demo.xml',
        'data/hrm_deadline_config_data.xml',
        'views/hrm_deadline_config_views.xml',
        'views/hrm_employee_views.xml',
        'views/hrm_menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sgt_hrm/static/src/css/hrm_kanban.css',
            'sgt_hrm/static/src/js/hrm_search_panel.js',
            'sgt_hrm/static/src/xml/hrm_search_panel.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
