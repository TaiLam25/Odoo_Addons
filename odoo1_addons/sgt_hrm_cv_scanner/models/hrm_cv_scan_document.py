# -*- coding: utf-8 -*-
from odoo import api, fields, models


DOCUMENT_TYPES = [
    ('cv', 'CV / Resume'),
    ('employee_info', 'Phiếu thông tin nhân viên'),
    ('personal_history', 'Sơ yếu lý lịch'),
    ('cccd', 'CCCD / CMND / Passport'),
    ('student_card', 'Thẻ sinh viên'),
    ('contract', 'Hợp đồng / Học việc'),
    ('education', 'Bằng cấp / Chứng chỉ'),
    ('nda', 'Thỏa thuận bảo mật'),
    ('handover', 'Biên bản bàn giao hồ sơ'),
    ('asset_request', 'Phiếu yêu cầu tài sản'),
    ('asset_grant', 'Phiếu cấp tài sản'),
    ('portrait', 'Hình chân dung'),
    ('other', 'Tài liệu khác'),
]

DEFAULT_PRIORITY = {
    'cccd': 100,
    'employee_info': 95,
    'personal_history': 90,
    'contract': 85,
    'cv': 75,
    'education': 65,
    'student_card': 60,
    'nda': 50,
    'handover': 45,
    'asset_request': 40,
    'asset_grant': 40,
    'portrait': 30,
    'other': 20,
}


class HrmCvScanDocument(models.Model):
    _name = 'hrm.cv.scan.document'
    _description = 'HRM CV Scan Source Document'
    _order = 'priority desc, sequence, id'

    scan_id = fields.Many2one('hrm.cv.scan', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    document_type = fields.Selection(DOCUMENT_TYPES, string='Source Type', required=True, default='cv', index=True)
    priority = fields.Integer(string='Priority', default=75, help='Higher value means stronger source authority when sources conflict.')
    filename = fields.Char(string='File Name', required=True)
    file_data = fields.Binary(string='File', required=True, attachment=True)
    note = fields.Char(string='Source Note')
    active = fields.Boolean(default=True)

    @api.onchange('document_type')
    def _onchange_document_type(self):
        for rec in self:
            rec.priority = DEFAULT_PRIORITY.get(rec.document_type, 20)
