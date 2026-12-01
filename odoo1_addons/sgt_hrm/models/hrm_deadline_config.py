# -*- coding: utf-8 -*-
from odoo import models, fields


class HrmDeadlineConfig(models.Model):
    _name = 'hrm.deadline.config'
    _description = 'HRM Deadline Configuration'

    name = fields.Char(string='Config Name', default='Default', required=True)

    warn_days = fields.Integer(
        string='Warning Threshold (days)',
        default=3,
        help='Cards older than this many days will turn the warning color.'
    )
    danger_days = fields.Integer(
        string='Danger Threshold (days)',
        default=5,
        help='Cards older than this many days will turn the danger color.'
    )
    color_ok = fields.Char(
        string='OK Color (hex)',
        default='#22c55e',
        help='Border color for candidates within the warning threshold.'
    )
    color_warn = fields.Char(
        string='Warning Color (hex)',
        default='#f59e0b',
        help='Border color for candidates past the warning threshold.'
    )
    color_danger = fields.Char(
        string='Danger Color (hex)',
        default='#ef4444',
        help='Border color for candidates past the danger threshold.'
    )
