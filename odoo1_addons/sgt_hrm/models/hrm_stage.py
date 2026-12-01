# -*- coding: utf-8 -*-
from odoo import models, fields


class HrmStage(models.Model):
    _name = 'hrm.stage'
    _description = 'HRM Stage'
    _order = 'sequence, id'

    name = fields.Char(string='Stage Name', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    is_loss = fields.Boolean(
        string='Is Loss Stage',
        default=False,
        help='Mark this stage as Loss stage to allow free transition from any stage.'
    )
    fold = fields.Boolean(
        string='Folded in Statusbar',
        default=False,
        help='Fold this stage in the statusbar of the Form view.'
    )
    color_hex = fields.Char(
        string='Hex Color Code',
        default='#64748b',
        help='Hex color code used to visually color the stage (e.g. #ef4444).'
    )
    description = fields.Text(string='Description')
