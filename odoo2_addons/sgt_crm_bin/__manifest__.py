{
    'name': 'SGT CRM-010 | Bin',
    'summary': 'Bin for CRM Campaign with all funnels and stages, auto-moving deals after 14 days via queue and supporting restore',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'author': 'SGT',
    'license': 'LGPL-3',
    'depends': ['sgt_crm_campaign', 'sgt_crm_deal_timing'],
    'data': [
        'security/ir.model.access.csv',
        'data/bin_data.xml',
        'data/ir_cron.xml',
        'views/bin_views.xml',
        'views/menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sgt_crm_bin/static/src/js/bin_sidebar.js',
            'sgt_crm_bin/static/src/xml/bin_sidebar.xml',
            'sgt_crm_bin/static/src/scss/bin.scss',
        ],
    },
    'application': False,
    'installable': True,
}
