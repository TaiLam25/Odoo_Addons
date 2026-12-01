# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SgtMeetingAuditLine(models.Model):
    _name = 'sgt.meeting.audit.line'
    _description = 'Chi Tiết Tiêu Chí Chấm Điểm Cuộc Họp'
    _order = 'criteria_id ASC, id ASC'

    audit_id = fields.Many2one(
        'sgt.meeting.audit',
        string='Phiếu chấm điểm',
        required=True,
        ondelete='cascade',
        index=True,
    )
    criteria_id = fields.Many2one(
        'sgt.meeting.criteria',
        string='Tiêu chí',
        required=True,
        ondelete='restrict',
    )
    criteria_code = fields.Char(
        string='Mã tiêu chí',
        related='criteria_id.code',
        store=True,
    )
    name = fields.Char(
        string='Tên tiêu chí',
        related='criteria_id.name',
        readonly=True,
    )
    max_score = fields.Float(
        string='Điểm tối đa',
        related='criteria_id.max_score',
        readonly=True,
    )
    is_passed = fields.Boolean(
        string='Đạt chuẩn',
        default=False,
    )
    score = fields.Float(
        string='Điểm đạt',
        default=0.0,
    )
    notes = fields.Text(
        string='Nhận xét / Bằng chứng nhận diện',
    )

    @api.onchange('is_passed')
    def _onchange_is_passed(self):
        for line in self:
            if line.is_passed:
                line.score = line.max_score
            else:
                line.score = 0.0

    @api.onchange('score')
    def _onchange_score(self):
        for line in self:
            if line.score >= line.max_score:
                line.is_passed = True
            elif line.score <= 0.0:
                line.is_passed = False
