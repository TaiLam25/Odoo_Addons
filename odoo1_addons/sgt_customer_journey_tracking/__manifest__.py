# -*- coding: utf-8 -*-
{
    'name': 'Customer Journey Tracking',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Theo dõi hành trình khách hàng toàn diện từ Lead đến Repeat Purchase, Timeline và Phân tích Bottleneck',
    'author': 'Saigon Trade',
    'website': 'https://saigontrade.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'crm',
        'sale',
        'account',
        'mail',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/journey_event_views.xml',
        'views/journey_transition_views.xml',
        'views/res_partner_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
