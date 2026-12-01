# -*- coding: utf-8 -*-
from odoo import api, fields, models
from ..utils.cv_parser import DEFAULT_EMPLOYEE_SCAN_PROMPT


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cv_scanner_gemini_api_key = fields.Char(
        string='Gemini API Key(s)',
        config_parameter='sgt_hrm_cv_scanner.gemini_api_key',
        help='One or multiple Gemini API keys separated by commas.')
    cv_scanner_gemini_model = fields.Char(
        string='Gemini Model',
        config_parameter='sgt_hrm_cv_scanner.gemini_model',
        default='gemini-1.5-flash')
    cv_scanner_employee_scan_prompt = fields.Text(
        string='Employee Scan Prompt',
        help='Supports placeholders {{FIELD_SCHEMA}} and {{SOURCE_RULES}}.')
    cv_scanner_scan_fields = fields.Text(
        string='Scan Fields',
        help='Optional comma/newline list of technical field names. Empty = built-in fields + scalar custom x_* fields.')
    cv_scanner_thinking_budget = fields.Integer(
        string='Thinking Budget',
        config_parameter='sgt_hrm_cv_scanner.thinking_budget',
        default=0,
        help='For Gemini 2.5. 0 disables thinking for fast deterministic extraction.')
    cv_scanner_overwrite_existing = fields.Boolean(
        string='Overwrite Existing Scan Values',
        config_parameter='sgt_hrm_cv_scanner.overwrite_existing',
        default=False,
        help='Off = incremental merge: a new scan only fills empty fields. On = non-empty new values replace existing values.')
    cv_scanner_duplicate_action = fields.Selection(
        [
            ('update', 'Cập nhật vào Employee đã có (Merge/Update)'),
            ('skip', 'Bỏ qua (Giữ nguyên Employee cũ)'),
        ],
        string='Xử lý Duplicate khi Import',
        config_parameter='sgt_hrm_cv_scanner.duplicate_action',
        default='update',
        help='Hành động khi phát hiện ứng viên trùng lặp (trùng tên và mail, hoặc trùng SĐT).')

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        params = self.env['ir.config_parameter'].sudo()
        prompt = params.get_param('sgt_hrm_cv_scanner.employee_scan_prompt') or DEFAULT_EMPLOYEE_SCAN_PROMPT
        scan_fields = params.get_param('sgt_hrm_cv_scanner.scan_fields') or ''
        res.update(
            cv_scanner_employee_scan_prompt=prompt,
            cv_scanner_scan_fields=scan_fields,
        )
        return res

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('sgt_hrm_cv_scanner.employee_scan_prompt', self.cv_scanner_employee_scan_prompt or '')
        params.set_param('sgt_hrm_cv_scanner.scan_fields', self.cv_scanner_scan_fields or '')
