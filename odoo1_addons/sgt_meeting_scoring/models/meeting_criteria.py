# -*- coding: utf-8 -*-
from odoo import fields, models


class SgtMeetingCriteria(models.Model):
    _name = 'sgt.meeting.criteria'
    _description = 'Tiêu Chí Chấm Điểm Cuộc Họp'
    _order = 'sequence ASC, id ASC'

    name = fields.Char(string='Tên tiêu chí', required=True, translate=True)
    code = fields.Char(string='Mã định danh', required=True, index=True)
    sequence = fields.Integer(string='Thứ tự', default=10)
    max_score = fields.Float(string='Điểm tối đa', default=25.0, required=True)
    description = fields.Text(string='Mô tả tiêu chuẩn')
    ai_instruction = fields.Text(
        string='Chỉ dẫn nhận diện (AI Prompt)',
        help='Mô tả đặc trưng thị giác để AI phân tích kiểm tra trong video/ảnh'
    )
    active = fields.Boolean(string='Có hiệu lực', default=True)
