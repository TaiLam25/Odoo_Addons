{
    'name': 'Gearea CRM Stage History',
    'version': '19.0.1.2.0',
    'category': 'Sales/CRM',
    'summary': 'Lưu vết lịch sử thay đổi stage của deal CRM',
    'author': 'SGT',
    'depends': ['crm'],
    'data': [
        'security/ir.model.access.csv',
        'views/crm_lead_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
