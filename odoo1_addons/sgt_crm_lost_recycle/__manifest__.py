{
    'name': 'SGT CRM Lost Recycle',
    'version': '19.0.1.7.0',
    'category': 'Sales/CRM',
    'summary': 'Tự động tái tạo deal từ Mark Lost (Đủ dữ liệu) vào stage được chỉ định',
    'author': 'SGT',
    'depends': ['crm'],
    'data': [
        'data/lost_reason_data.xml',
        'data/ir_cron.xml',
        'views/res_config_settings_views.xml',
        'views/crm_lead_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sgt_crm_lost_recycle/static/src/scss/lost_reason.scss',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
