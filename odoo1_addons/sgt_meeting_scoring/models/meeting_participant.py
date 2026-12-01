# -*- coding: utf-8 -*-
from odoo import models, fields, api


class SgtMeetingParticipant(models.Model):
    _name = 'sgt.meeting.participant'
    _description = 'Nhân sự tham gia cuộc họp B2B'
    _order = 'id asc'

    audit_id = fields.Many2one(
        'sgt.meeting.audit',
        string='Phiếu chấm điểm',
        ondelete='cascade',
        index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Nhân viên',
        required=True,
        index=True,
    )
    staff_id = fields.Many2one(
        'res.users',
        string='Tài khoản liên kết',
    )
    matched_name = fields.Char(
        string='Tên hiển thị Google Meet',
    )
    cropped_image = fields.Binary(
        string='Khung hình ô video',
        attachment=True,
    )
    cropped_box_info = fields.Char(
        string='Tọa độ ô video',
    )
    total_score = fields.Float(
        string='Điểm tác phong',
        digits=(5, 2),
        default=0.0,
    )
    grade = fields.Selection([
        ('excellent', 'Xuất sắc (100)'),
        ('pass', 'Đạt chuẩn (75 - 99)'),
        ('warning', 'Cần cải thiện (50 - 74)'),
        ('violation', 'Vi phạm tác phong (< 50)'),
    ], string='Xếp loại', default='violation')

    has_polo = fields.Boolean(string='Áo Polo đỏ', default=False)
    has_badge = fields.Boolean(string='Thẻ đeo', default=False)
    has_logo = fields.Boolean(string='Logo SGT', default=False)
    has_background = fields.Boolean(string='Virtual BG', default=False)
    camera_time = fields.Char(string='Thời điểm bật cam', default='Đầu video')
    notes = fields.Text(string='Chi tiết nhận diện')
