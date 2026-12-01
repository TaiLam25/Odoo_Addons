{
    'name': 'Gearea CRM Stage Age (Xanh / Vàng / Đỏ)',
    'version': '19.0.1.2.0',
    'category': 'Sales/CRM',
    'summary': 'Tô màu deal theo số ngày nằm ở stage hiện tại, '
               'dựa trên lịch sử của gearea_crm_stage_history',
    'author': 'SGT',
    'depends': ['crm', 'gearea_crm_stage_history'],
    'data': [
        'data/config_data.xml',
        'data/ir_cron.xml',
        'views/crm_stage_views.xml',
        'views/res_config_settings_views.xml',
        'views/crm_lead_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'gearea_crm_stage_age/static/src/scss/stage_age.scss',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
