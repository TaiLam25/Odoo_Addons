# -*- coding: utf-8 -*-
import base64
import hashlib
import json
import logging
import re

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from ..utils import (
    get_scan_field_names,
    parse_cv_file_via_vision,
    parse_date,
    remove_vietnamese_accents,
    normalize_phone_number,
    normalize_email,
)
from .hrm_cv_scan_document import DOCUMENT_TYPES

_logger = logging.getLogger(__name__)

CURRENT_STATUS_SELECTION = [
    ('active', 'Active'), ('nghiviec', 'Nghỉ việc'), ('fail', 'Fail'),
    ('khongnhanviec', 'Không nhận việc'), ('hdctv', 'HĐCTV'), ('hdld', 'HĐLĐ'),
    ('choreview', 'Chờ review'), ('done', 'Done'), ('taikihdld', 'Tái kí HĐLĐ')]
HEADCOUNT_SELECTION = [
    ('fulltime', 'Fulltime'), ('parttime', 'Parttime'), ('tts_fulltime', 'TTS - Fulltime'),
    ('tts_parttime', 'TTS - Parttime'), ('partnership', 'Partnership'), ('ctv', 'CTV')]
CTV_LP_SELECTION = [
    ('cv', '1.CV'), ('training', '2.Training'), ('phongvan', '3.Phỏng vấn'),
    ('hocviec', '4.Học việc (2 ca)'), ('ready', '5.Ready'), ('activefirst', '6.Tham gia meeting')]
CONTACT_STATUS_SELECTION = [('dalienhe', 'Đã liên hệ'), ('chualienhe', 'Chưa liên hệ'), ('kolienlacdc', 'Không liên lạc được')]
RELATIONSHIP_SELECTION = [('bo', 'Bố'), ('me', 'Mẹ'), ('ong', 'Ông'), ('ba', 'Bà'), ('anh', 'Anh'), ('chi', 'Chị'), ('khac', 'Khác')]
MARITAL_SELECTION = [('single','Single'),('married','Married'),('cohabitant','Legal Cohabitant'),('widower','Widower'),('divorced','Divorced')]
CERTIFICATE_SELECTION = [('graduate','Graduate'),('bachelor','Bachelor'),('master','Master'),('doctor','Doctor'),('other','Other')]

DOC_TO_HRM_FIELD = {
    'employee_info': 'x_doc_employee_info_files',
    'cv': 'x_doc_cv_files',
    'cccd': 'x_doc_cccd_files',
    'student_card': 'x_doc_student_card_files',
    'personal_history': 'x_doc_syll_files',
    'handover': 'x_doc_handover_minutes_files',
    'contract': 'x_doc_intern_contract_files',
    'asset_request': 'x_doc_asset_request_files',
    'asset_grant': 'x_doc_asset_grant_files',
    'nda': 'x_doc_nda_files',
    'portrait': 'x_portrait_photos',
}


class HrmCvScan(models.Model):
    _name = 'hrm.cv.scan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'HRM CV Scan'
    _order = 'id desc'

    # Legacy/core scan fields retained for compatibility.
    name = fields.Char(string='Candidate Name', tracking=True)
    employee_code = fields.Char(string='Employee Code', tracking=True)
    birthday = fields.Date(string='Date of Birth', tracking=True)
    phone = fields.Char(string='Phone Number', tracking=True)
    email = fields.Char(string='Email Address', tracking=True)
    gender = fields.Selection([('male','Male'),('female','Female'),('other','Other')], string='Gender', tracking=True)
    department = fields.Char(string='Department', tracking=True)
    job_position = fields.Char(string='Job Position', tracking=True)
    job_title = fields.Char(string='Job Title', tracking=True)
    probation_date = fields.Date(string='Probation Date', tracking=True)
    temporary_address = fields.Char(string='Temporary Address')
    permanent_address = fields.Char(string='Permanent Address')
    identification_id = fields.Char(string='Citizen ID', tracking=True)
    id_issue_date = fields.Date(string='ID Issue Date')
    id_issue_place = fields.Char(string='ID Issue Place')
    resignation_date = fields.Date(string='Resignation Date', tracking=True)
    skills = fields.Text(string='Skills')
    experience = fields.Text(string='Work Experience')
    school = fields.Char(string='School / University', tracking=True)

    cv_file = fields.Binary(string='Primary / Legacy CV File')
    cv_filename = fields.Char(string='CV File Name')
    attachment_ids = fields.Many2many('ir.attachment', string='Legacy Additional Documents')
    document_ids = fields.One2many('hrm.cv.scan.document', 'scan_id', string='Source Documents')

    state = fields.Selection([('draft','Draft'),('scanned','Scanned'),('imported','Imported')], default='draft', readonly=True, index=True)
    hrm_employee_id = fields.Many2one('hrm.employee', string='Linked HRM Candidate', readonly=True)

    # Duplicate tracking fields
    is_duplicate = fields.Boolean(
        string='Phát hiện trùng lặp',
        readonly=True,
        copy=False,
        help='Đánh dấu nếu ứng viên này bị trùng lặp với một nhân viên/ứng viên đã có trong hệ thống.'
    )
    duplicate_reason = fields.Char(
        string='Lý do trùng lặp',
        readonly=True,
        copy=False,
        help='Lý do phát hiện trùng lặp: Trùng SĐT hoặc Trùng tên (có/không dấu) và Email.'
    )
    duplicate_employee_id = fields.Many2one(
        'hrm.employee',
        string='Employee bị trùng',
        readonly=True,
        copy=False,
        help='Bản ghi HRM Employee đã tồn tại bị trùng lặp.'
    )

    # Scan audit / explainability
    scan_engine = fields.Char(string='Scan Engine', readonly=True)
    scan_summary = fields.Text(string='Scan Summary', readonly=True)
    scan_conflicts = fields.Text(string='Detected Conflicts', readonly=True)
    scan_evidence = fields.Text(string='Field Evidence JSON', readonly=True)
    scan_raw_json = fields.Text(string='Raw Scan JSON', readonly=True)
    scan_value_fields = fields.Text(string='Fields Found JSON', readonly=True)

    # Standard Employee mirrors
    private_email = fields.Char(string='Private Email')
    private_phone = fields.Char(string='Private Phone')
    legal_name = fields.Char(string='Legal Name')
    place_of_birth = fields.Char(string='Place of Birth')
    country_of_birth = fields.Many2one('res.country', string='Country of Birth')
    country_id = fields.Many2one('res.country', string='Nationality (Country)')
    ssnid = fields.Char(string='SSN No')
    passport_id = fields.Char(string='Passport No')
    marital = fields.Selection(MARITAL_SELECTION, string='Marital Status')
    spouse_complete_name = fields.Char(string='Spouse Complete Name')
    spouse_birthdate = fields.Date(string='Spouse Birthdate')
    children = fields.Integer(string='Dependent Children')
    certificate = fields.Selection(CERTIFICATE_SELECTION, string='Certificate Level')
    study_field = fields.Char(string='Field of Study')
    study_school = fields.Char(string='School')
    emergency_contact = fields.Char(string='Emergency Contact')
    emergency_phone = fields.Char(string='Emergency Phone')
    visa_no = fields.Char(string='Visa No')
    permit_no = fields.Char(string='Work Permit No')
    visa_expire = fields.Date(string='Visa Expiration Date')
    work_permit_expiration_date = fields.Date(string='Work Permit Expiration Date')
    private_street = fields.Char(string='Private Street')
    private_street2 = fields.Char(string='Private Street 2')
    private_city = fields.Char(string='Private City')
    private_state_id = fields.Many2one('res.country.state', string='Private State')
    private_zip = fields.Char(string='Private ZIP')
    private_country_id = fields.Many2one('res.country', string='Private Country')
    km_home_work = fields.Integer(string='Home-Work Distance')

    # SGT custom mirrors
    x_emp_code = fields.Char(string='Mã NV')
    x_join_date = fields.Date(string='Ngày vào')
    x_probation_pass_date = fields.Date(string='Ngày pass thử việc')
    x_leave_date = fields.Date(string='Ngày thôi việc (SGT)')
    x_current_status = fields.Char(string='Current Status (raw)')
    x_current_status_list = fields.Selection(CURRENT_STATUS_SELECTION, string='Trạng thái hiện tại')
    x_headcount = fields.Char(string='Headcount (raw)')
    x_headcount_list = fields.Selection(HEADCOUNT_SELECTION, string='Headcount')
    x_ctv_lp_status = fields.Selection(CTV_LP_SELECTION, string='Trạng thái CTV LP')
    x_hrd_responsible = fields.Char(string='HRD Responsible')
    x_private_email = fields.Char(string='Email cá nhân (SGT)')
    x_hometown = fields.Char(string='Quê quán (SGT)')
    x_id_issue_place = fields.Char(string='Nơi cấp CMND/CCCD (SGT)')
    x_permanent_address = fields.Text(string='Địa chỉ thường trú (SGT)')
    x_temporary_address = fields.Text(string='Địa chỉ tạm trú (SGT)')
    x_household_book_no = fields.Char(string='Sổ hộ khẩu (SGT)')
    x_household_head_name = fields.Char(string='Chủ hộ (SGT)')
    x_household_head_birthday = fields.Date(string='Sinh nhật chủ hộ (SGT)')
    x_tncn_tax_code = fields.Char(string='Mã số thuế TNCN (SGT)')
    x_disc = fields.Char(string='DISC (SGT)')
    x_eq = fields.Float(string='EQ (SGT)')
    x_tts_contact_status = fields.Selection(CONTACT_STATUS_SELECTION, string='TTS trạng thái liên hệ phụ huynh')
    x_tts_contact1_name = fields.Char(string='Người liên hệ 1')
    x_tts_contact1_relationship = fields.Selection(RELATIONSHIP_SELECTION, string='Mối quan hệ 1')
    x_tts_contact1_sdt = fields.Char(string='SĐT 1')
    x_tts_contact2_name = fields.Char(string='Người liên hệ 2')
    x_tts_contact2_relationship = fields.Selection(RELATIONSHIP_SELECTION, string='Mối quan hệ 2')
    x_tts_contact2_sdt = fields.Char(string='SĐT 2')

    def _param_bool(self, key, default=False):
        raw = self.env['ir.config_parameter'].sudo().get_param(key)
        if raw is None:
            return default
        return str(raw).strip().lower() in ('1','true','yes','y','on')

    def _build_sources(self):
        self.ensure_one()
        sources = []
        seq = 1
        if self.cv_file:
            sources.append({
                'source_id': f'source_{seq:03d}', 'source_type': 'cv', 'source_label': 'CV / Resume',
                'priority': 75, 'filename': self.cv_filename or 'cv.pdf',
                'data': base64.b64decode(self.cv_file), 'note': 'Legacy primary CV field'})
            seq += 1

        labels = dict(DOCUMENT_TYPES)
        for doc in self.document_ids.filtered('active').sorted(key=lambda d: (-d.priority, d.sequence, d.id)):
            sources.append({
                'source_id': f'source_{seq:03d}', 'source_type': doc.document_type,
                'source_label': labels.get(doc.document_type, doc.document_type), 'priority': doc.priority,
                'filename': doc.filename, 'data': base64.b64decode(doc.file_data), 'note': doc.note or ''})
            seq += 1

        for att in self.attachment_ids:
            if not att.datas:
                continue
            sources.append({
                'source_id': f'source_{seq:03d}', 'source_type': 'other', 'source_label': 'Legacy Additional Document',
                'priority': 20, 'filename': att.name or f'attachment_{att.id}',
                'data': base64.b64decode(att.datas), 'note': ''})
            seq += 1

        # Avoid paying Gemini twice for identical files accidentally uploaded in two places.
        deduped = []
        seen = set()
        for src in sources:
            digest = hashlib.sha1(src['data']).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            deduped.append(src)
        return deduped

    def _selection_key(self, field, value):
        if value in (None, False, ''):
            return False
        value_s = str(value).strip()
        try:
            options = field._description_selection(self.env)
        except Exception:
            options = field.selection if isinstance(field.selection, (list, tuple)) else []
        keys = {str(k): k for k, _ in options}
        if value_s in keys:
            return keys[value_s]
        norm = lambda s: re.sub(r'\s+', ' ', str(s or '').strip().casefold())
        by_label = {norm(label): key for key, label in options}
        return by_label.get(norm(value_s), False)

    def _resolve_many2one(self, field, value):
        if value in (None, False, ''):
            return False
        if isinstance(value, int):
            rec = self.env[field.comodel_name].browse(value).exists()
            return rec.id if rec else False
        if isinstance(value, dict):
            value = value.get('name') or value.get('code') or value.get('value')
        text = str(value or '').strip()
        if not text:
            return False
        model = self.env[field.comodel_name]
        domain = [('name', '=ilike', text)] if 'name' in model._fields else []
        rec = model.search(domain, limit=1) if domain else model.browse()
        if not rec and 'code' in model._fields:
            rec = model.search([('code', '=ilike', text)], limit=1)
        if not rec and 'name' in model._fields:
            rec = model.search([('name', 'ilike', text)], limit=1)
        return rec.id if rec else False

    def _coerce_value(self, field_name, value):
        field = self._fields.get(field_name)
        if not field or value is None:
            return None
        if field.type == 'selection':
            return self._selection_key(field, value) or None
        if field.type == 'date':
            if hasattr(value, 'isoformat') and not isinstance(value, str):
                return value
            return parse_date(str(value)) or None
        if field.type == 'datetime':
            return value
        if field.type == 'many2one':
            return self._resolve_many2one(field, value) or None
        if field.type == 'integer':
            try:
                return int(float(value))
            except Exception:
                return None
        if field.type == 'float':
            try:
                return float(value)
            except Exception:
                return None
        if field.type == 'boolean':
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in ('1','true','yes','y','có','co')
        if field.type in ('char','text'):
            if isinstance(value, (dict, list)):
                return json.dumps(value, ensure_ascii=False)
            return str(value).strip()
        return value

    def action_scan_cv(self):
        self.ensure_one()
        sources = self._build_sources()
        if not sources:
            raise UserError(_('Please upload at least one source document.'))

        result = parse_cv_file_via_vision(sources=sources, env=self.env)
        values = result.get('values') or {}
        overwrite = self._param_bool('sgt_hrm_cv_scanner.overwrite_existing', False)

        present_fields = [name for name, raw in values.items() if raw not in (None, False, '') or isinstance(raw, (int, float))]
        vals = {
            'state': 'scanned',
            'scan_engine': result.get('parser_method') or 'Unknown',
            'scan_summary': result.get('summary') or '',
            'scan_conflicts': json.dumps(result.get('conflicts') or [], ensure_ascii=False, indent=2),
            'scan_evidence': json.dumps(result.get('evidence') or {}, ensure_ascii=False, indent=2),
            'scan_raw_json': json.dumps(result, ensure_ascii=False, indent=2, default=str),
            'scan_value_fields': json.dumps(present_fields, ensure_ascii=False),
        }

        allowed = set(get_scan_field_names(self.env, 'hrm.employee'))
        for field_name, raw_value in values.items():
            if raw_value is None:
                continue
            if field_name not in allowed or field_name not in self._fields:
                continue
            field = self._fields[field_name]
            if field.type not in ('char','text','date','datetime','integer','float','boolean','selection','many2one'):
                continue
            new_value = self._coerce_value(field_name, raw_value)
            current = self[field_name]
            current_empty = not current if field.type not in ('integer','float') else current in (False, None, 0, 0.0)
            new_nonempty = new_value not in (False, None, '') or (field.type in ('integer','float') and new_value == 0)
            if overwrite:
                if new_nonempty:
                    vals[field_name] = new_value
            elif current_empty and new_nonempty:
                vals[field_name] = new_value

        if not vals.get('name') and not self.name:
            # Friendly fallback, but only if Gemini/local parser found no name.
            first = sources[0].get('filename') or 'New Candidate'
            fallback = re.sub(r'(?i)\.(pdf|png|jpg|jpeg|webp|txt)$', '', first)
            fallback = re.sub(r'[_-]+', ' ', fallback).strip()
            vals['name'] = fallback or 'New Candidate'

        self.write(vals)
        self._update_duplicate_status()
        self.message_post(body=_(
            '<b>[CV Scanner] Multi-source scan completed</b><br/>'
            '<b>Engine:</b> %s<br/>'
            '<b>Sources:</b> %s<br/>'
            '<b>Conflicts:</b> %s'
        ) % (vals['scan_engine'], len(sources), len(result.get('conflicts') or [])))
        return True

    def action_batch_scan_cv(self):
        """
        Quét AI hàng loạt cho các bản ghi CV Scan được chọn.
        """
        success_count = 0
        error_count = 0
        for scan in self:
            if scan.state == 'imported':
                continue
            try:
                scan.action_scan_cv()
                success_count += 1
            except Exception as e:
                error_count += 1
                _logger.warning("Lỗi quét AI bản ghi CV scan #%s: %s", scan.id, e)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Kết quả quét AI hàng loạt'),
                'message': _('Đã quét thành công %s CV. Bỏ qua / Lỗi: %s.') % (success_count, error_count),
                'type': 'success' if error_count == 0 else 'warning',
                'sticky': False,
            }
        }

    def _scan_field_values_for_hrm(self):
        self.ensure_one()
        target = self.env['hrm.employee']
        vals = {}
        try:
            present_fields = set(json.loads(self.scan_value_fields or '[]'))
        except Exception:
            present_fields = set()
        for name in get_scan_field_names(self.env, 'hrm.employee'):
            if name not in self._fields or name not in target._fields:
                continue
            source_field = self._fields[name]
            target_field = target._fields[name]
            value = self[name]
            if source_field.type == 'many2one':
                if value:
                    vals[name] = value.id
            elif source_field.type in ('many2many','one2many'):
                if value:
                    vals[name] = [(6,0,value.ids)]
            elif source_field.type in ('integer','float'):
                # Numeric zero is allowed only when it was actually present in scan/raw data.
                if value or name in present_fields:
                    vals[name] = value
            elif value not in (False, None, ''):
                vals[name] = value
        vals['name'] = self.name or vals.get('name') or 'New Candidate'
        return vals

    def _attach_sources_to_hrm(self, hrm_employee):
        grouped = {}

        def create_attachment(name, datas, doc_type=None):
            att = self.env['ir.attachment'].create({
                'name': name or 'HR Document', 'type': 'binary', 'datas': datas,
                'res_model': 'hrm.employee', 'res_id': hrm_employee.id,
            })
            if doc_type in DOC_TO_HRM_FIELD:
                grouped.setdefault(DOC_TO_HRM_FIELD[doc_type], []).append(att.id)
            return att

        if self.cv_file:
            create_attachment(self.cv_filename or 'CV_File', self.cv_file, 'cv')

        for doc in self.document_ids.filtered('active'):
            att = create_attachment(doc.filename, doc.file_data, doc.document_type)
            if doc.document_type == 'portrait' and 'x_portrait_image' in hrm_employee._fields and not hrm_employee.x_portrait_image:
                hrm_employee.write({'x_portrait_image': doc.file_data, 'x_portrait_image_name': doc.filename})

        for att in self.attachment_ids:
            if att.datas:
                att.copy({'res_model': 'hrm.employee', 'res_id': hrm_employee.id})

        doc_vals = {}
        for field_name, ids in grouped.items():
            if field_name in hrm_employee._fields and ids:
                doc_vals[field_name] = [(6, 0, ids)]
        if doc_vals:
            hrm_employee.write(doc_vals)

    # =========================================================================
    # DUPLICATE DETECTION & MERGE LOGIC
    # =========================================================================

    IDENTITY_FIELDS = {'name', 'legal_name', 'phone', 'private_phone', 'email', 'private_email', 'x_private_email'}

    def _matches_record(self, other_rec, is_employee, norm_name, norm_email, norm_phone):
        """
        So sánh candidate hiện tại với một bản ghi khác (hrm.employee hoặc hrm.cv.scan):
        Quy tắc:
        1. Trùng SĐT (>= 7 chữ số sau chuẩn hóa)
        2. HOẶC Trùng Tên (bỏ dấu tiếng Việt, không phân biệt hoa thường) VÀ Trùng Email
        """
        label = "Employee" if is_employee else "CV Scan"
        rec_id = other_rec.id
        rec_name = getattr(other_rec, 'name', '') or getattr(other_rec, 'legal_name', '') or f'#{rec_id}'

        # 1. Trùng SĐT
        if norm_phone:
            phones = []
            if getattr(other_rec, 'phone', False):
                phones.append(normalize_phone_number(other_rec.phone))
            if hasattr(other_rec, 'private_phone') and getattr(other_rec, 'private_phone', False):
                phones.append(normalize_phone_number(other_rec.private_phone))
            if hasattr(other_rec, 'x_tts_contact1_sdt') and getattr(other_rec, 'x_tts_contact1_sdt', False):
                phones.append(normalize_phone_number(other_rec.x_tts_contact1_sdt))

            for p in phones:
                if p and p == norm_phone:
                    cand_phone = self.phone or self.private_phone or norm_phone
                    return True, 'phone', _("Trùng số điện thoại: %s (chuẩn hóa: %s) với %s '%s' (#%s)") % (
                        cand_phone, norm_phone, label, rec_name, rec_id
                    )

        # 2. Trùng Tên (bỏ dấu) VÀ Trùng Email
        if norm_name and norm_email:
            names = []
            if getattr(other_rec, 'name', False):
                names.append(remove_vietnamese_accents(other_rec.name))
            if hasattr(other_rec, 'legal_name') and getattr(other_rec, 'legal_name', False):
                names.append(remove_vietnamese_accents(other_rec.legal_name))

            emails = []
            if getattr(other_rec, 'email', False):
                emails.append(normalize_email(other_rec.email))
            if hasattr(other_rec, 'private_email') and getattr(other_rec, 'private_email', False):
                emails.append(normalize_email(other_rec.private_email))
            if hasattr(other_rec, 'x_private_email') and getattr(other_rec, 'x_private_email', False):
                emails.append(normalize_email(other_rec.x_private_email))

            name_matched = any(n and n == norm_name for n in names)
            email_matched = any(e and e == norm_email for e in emails)

            if name_matched and email_matched:
                cand_display_name = self.name or norm_name
                return True, 'name_and_email', _("Trùng tên '%s' (không dấu: '%s') và email '%s' với %s '%s' (#%s)") % (
                    cand_display_name, norm_name, norm_email, label, rec_name, rec_id
                )

        return False, None, None

    def _find_duplicate_candidate(self, existing_in_batch=None, check_scans=True):
        """
        Tìm kiếm bản ghi trùng lặp:
        1. Trong danh sách employee đang xử lý theo batch (nếu có)
        2. Trong toàn bộ hrm.employee
        3. Trong các bản ghi hrm.cv.scan khác (nếu check_scans=True)
        """
        self.ensure_one()
        cand_name = self.name or self.legal_name or ''
        cand_email = self.email or self.private_email or self.x_private_email or ''
        cand_phone = self.phone or self.private_phone or ''

        norm_name = remove_vietnamese_accents(cand_name)
        norm_email = normalize_email(cand_email)
        norm_phone = normalize_phone_number(cand_phone)

        if not norm_phone and not (norm_name and norm_email):
            return None, None, None, None

        # 1. Kiểm tra đối với các employee đã xử lý trong cùng batch
        if existing_in_batch:
            for emp in existing_in_batch:
                is_dup, match_type, reason = self._matches_record(emp, True, norm_name, norm_email, norm_phone)
                if is_dup:
                    return 'batch', emp, match_type, reason

        # 2. Tìm kiếm trong hrm.employee
        HrmEmployee = self.env['hrm.employee']
        domain = []
        if norm_phone:
            short_phone = norm_phone[-7:] if len(norm_phone) >= 7 else norm_phone
            domain.append(('phone', 'like', short_phone))
            if 'private_phone' in HrmEmployee._fields:
                domain.append(('private_phone', 'like', short_phone))

        if norm_email:
            domain.append(('email', '=ilike', norm_email))
            if 'private_email' in HrmEmployee._fields:
                domain.append(('private_email', '=ilike', norm_email))
            if 'x_private_email' in HrmEmployee._fields:
                domain.append(('x_private_email', '=ilike', norm_email))

        if domain:
            or_domain = ['|'] * (len(domain) - 1) + domain if len(domain) > 1 else domain
            candidates = HrmEmployee.search(or_domain)
            for emp in candidates:
                is_dup, match_type, reason = self._matches_record(emp, True, norm_name, norm_email, norm_phone)
                if is_dup:
                    return 'employee', emp, match_type, reason

        # Quét toàn bộ hrm.employee nếu số lượng <= 2000
        if HrmEmployee.search_count([]) <= 2000:
            for emp in HrmEmployee.search([]):
                is_dup, match_type, reason = self._matches_record(emp, True, norm_name, norm_email, norm_phone)
                if is_dup:
                    return 'employee', emp, match_type, reason

        # 3. Tìm kiếm trong các hrm.cv.scan khác
        if check_scans:
            other_scans = self.search([('id', '!=', self.id)])
            for oscan in other_scans:
                is_dup, match_type, reason = self._matches_record(oscan, False, norm_name, norm_email, norm_phone)
                if is_dup:
                    return 'scan', oscan, match_type, reason

        return None, None, None, None

    def _update_duplicate_status(self):
        """
        Cập nhật trạng thái duplicate (is_duplicate, duplicate_reason, duplicate_employee_id)
        cho các bản ghi trong self.
        """
        for rec in self:
            target_type, target_rec, match_type, reason = rec._find_duplicate_candidate(check_scans=True)
            if target_type:
                vals = {
                    'is_duplicate': True,
                    'duplicate_reason': reason,
                }
                if target_type in ('employee', 'batch'):
                    vals['duplicate_employee_id'] = target_rec.id
                elif target_type == 'scan' and target_rec.hrm_employee_id:
                    vals['duplicate_employee_id'] = target_rec.hrm_employee_id.id
                else:
                    vals['duplicate_employee_id'] = False

                super(HrmCvScan, rec).write(vals)

                # Nếu trùng với một CV scan khác và scan đó chưa đánh dấu, cập nhật cho scan đó luôn
                if target_type == 'scan' and not target_rec.is_duplicate:
                    target_rec._update_duplicate_status()
            else:
                if rec.is_duplicate:
                    super(HrmCvScan, rec).write({
                        'is_duplicate': False,
                        'duplicate_reason': False,
                        'duplicate_employee_id': False,
                    })

    def _find_duplicate_employee(self, existing_in_batch=None):
        """
        Tìm kiếm Employee trùng lặp (chỉ tìm trong employee, dùng khi import).
        """
        target_type, target_rec, match_type, reason = self._find_duplicate_candidate(
            existing_in_batch=existing_in_batch, check_scans=False
        )
        if target_type in ('employee', 'batch'):
            return target_rec, match_type, reason

        # Nếu không thấy employee trực tiếp, nhưng trùng với 1 scan khác ĐÃ ĐƯỢC IMPORT thành employee
        t_type, t_rec, m_type, r_reason = self._find_duplicate_candidate(check_scans=True)
        if t_type == 'scan' and t_rec.hrm_employee_id:
            return t_rec.hrm_employee_id, m_type, _("Trùng lặp với CV Scan #%s (đã import thành Employee '%s')") % (t_rec.id, t_rec.hrm_employee_id.name)

        return None, None, None

    @api.model
    def check_duplicate_candidate_vals(self, vals):
        """
        Kiểm tra trực tiếp từ dictionary vals xem ứng viên có bị trùng lặp
        với hrm.employee hoặc hrm.cv.scan hay không.
        Dùng cho Extension hoặc API bên ngoài trước khi tạo record.
        """
        cand_name = vals.get('name') or vals.get('legal_name') or ''
        cand_email = vals.get('email') or vals.get('private_email') or vals.get('x_private_email') or ''
        cand_phone = vals.get('phone') or vals.get('private_phone') or ''

        norm_name = remove_vietnamese_accents(cand_name)
        norm_email = normalize_email(cand_email)
        norm_phone = normalize_phone_number(cand_phone)

        if not norm_phone and not (norm_name and norm_email):
            return {'is_duplicate': False}

        # Tạo dummy record để so khớp
        dummy = self.new({'name': cand_name, 'email': cand_email, 'phone': cand_phone})

        # 1. Kiểm tra trong hrm.employee
        HrmEmployee = self.env['hrm.employee']
        domain = []
        if norm_phone:
            short_phone = norm_phone[-7:] if len(norm_phone) >= 7 else norm_phone
            domain.append(('phone', 'like', short_phone))
            if 'private_phone' in HrmEmployee._fields:
                domain.append(('private_phone', 'like', short_phone))

        if norm_email:
            domain.append(('email', '=ilike', norm_email))
            if 'private_email' in HrmEmployee._fields:
                domain.append(('private_email', '=ilike', norm_email))
            if 'x_private_email' in HrmEmployee._fields:
                domain.append(('x_private_email', '=ilike', norm_email))

        if domain:
            candidates = HrmEmployee.search(['|'] * (len(domain) - 1) + domain if len(domain) > 1 else domain)
            for emp in candidates:
                is_dup, match_type, reason = dummy._matches_record(emp, True, norm_name, norm_email, norm_phone)
                if is_dup:
                    return {
                        'is_duplicate': True,
                        'matched_type': 'employee',
                        'matched_id': emp.id,
                        'matched_name': emp.name,
                        'reason': reason
                    }

        # Quét toàn bộ employee nếu <= 2000
        if HrmEmployee.search_count([]) <= 2000:
            for emp in HrmEmployee.search([]):
                is_dup, match_type, reason = dummy._matches_record(emp, True, norm_name, norm_email, norm_phone)
                if is_dup:
                    return {
                        'is_duplicate': True,
                        'matched_type': 'employee',
                        'matched_id': emp.id,
                        'matched_name': emp.name,
                        'reason': reason
                    }

        # 2. Kiểm tra trong hrm.cv.scan
        for oscan in self.search([]):
            is_dup, match_type, reason = dummy._matches_record(oscan, False, norm_name, norm_email, norm_phone)
            if is_dup:
                return {
                    'is_duplicate': True,
                    'matched_type': 'scan',
                    'matched_id': oscan.id,
                    'matched_name': oscan.name,
                    'reason': reason
                }

        return {'is_duplicate': False}

    def action_check_duplicates(self):
        """
        Kiểm tra trạng thái trùng lặp hàng loạt cho các bản ghi CV Scan được chọn.
        """
        records_to_check = self if self else self.search([])
        duplicate_count = 0
        for rec in records_to_check:
            rec._update_duplicate_status()
            if rec.is_duplicate:
                duplicate_count += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Kiểm tra trùng lặp hoàn tất'),
                'message': _('Đã kiểm tra %s bản ghi. Phát hiện %s hồ sơ trùng lặp.') % (len(records_to_check), duplicate_count),
                'type': 'warning' if duplicate_count > 0 else 'success',
                'sticky': False,
            }
        }

    def _merge_into_hrm_employee(self, hrm_employee):
        """
        Cập nhật/gộp thông tin từ scan vào hrm_employee đã tồn tại:
        - Điền vào các trường còn trống (hoặc ghi đè nếu bật overwrite_existing)
        - Đính kèm thêm tài liệu/CV mới vào employee
        """
        self.ensure_one()
        overwrite = self._param_bool('sgt_hrm_cv_scanner.overwrite_existing', False)
        scan_vals = self._scan_field_values_for_hrm()
        vals_to_update = {}

        for field_name, new_val in scan_vals.items():
            if field_name in ('id', 'create_date', 'write_date', 'create_uid', 'write_uid'):
                continue
            if field_name not in hrm_employee._fields:
                continue

            current_val = hrm_employee[field_name]
            field_obj = hrm_employee._fields[field_name]

            if field_obj.type in ('integer', 'float'):
                current_empty = current_val in (False, None, 0, 0.0)
            elif field_obj.type in ('many2one',):
                current_empty = not current_val
            elif field_obj.type in ('many2many', 'one2many'):
                current_empty = not current_val
            else:
                current_empty = current_val in (False, None, '')

            new_has_val = new_val not in (False, None, '')

            if overwrite:
                if new_has_val:
                    vals_to_update[field_name] = new_val
            else:
                if current_empty and new_has_val:
                    vals_to_update[field_name] = new_val

        if vals_to_update:
            hrm_employee.write(vals_to_update)

        # Đính kèm thêm tài liệu vào Employee
        self._attach_sources_to_hrm(hrm_employee)

    # =========================================================================
    # IMPORT TO HRM METHOD (SINGLE & BATCH)
    # =========================================================================

    def action_import_to_hrm(self, duplicate_action=None):
        """
        Import các bản ghi CV Scan sang HRM Employee:
        - Hỗ trợ chạy đơn lẻ (form view) lẫn hàng loạt nhiều record (list view).
        - Xử lý Duplicate: Trùng SĐT HOẶC Trùng Tên (bỏ dấu) & Email.
        - Chế độ duplicate_action: 'update' (gộp thông tin) hoặc 'skip' (bỏ qua).
        """
        if not duplicate_action:
            duplicate_action = self.env['ir.config_parameter'].sudo().get_param(
                'sgt_hrm_cv_scanner.duplicate_action', 'update'
            )

        created_employees = self.env['hrm.employee'].browse()
        updated_employees = self.env['hrm.employee'].browse()
        skipped_scans = self.env['hrm.cv.scan'].browse()
        batch_processed_employees = []

        for scan in self:
            if scan.hrm_employee_id:
                # Đã import trước đó
                continue

            if scan.state != 'scanned':
                # Nếu đang ở draft nhưng có tài liệu, tự động quét trước khi import
                if scan.document_ids or scan.cv_file or scan.attachment_ids:
                    try:
                        scan.action_scan_cv()
                    except Exception as e:
                        _logger.warning("Không thể tự động quét scan #%s: %s", scan.id, e)
                        skipped_scans |= scan
                        continue
                else:
                    skipped_scans |= scan
                    continue

            # Kiểm tra trùng lặp
            existing_emp, match_type, reason = scan._find_duplicate_employee(
                existing_in_batch=batch_processed_employees
            )

            if existing_emp:
                # Xử lý khi phát hiện trùng lặp
                scan.write({
                    'is_duplicate': True,
                    'duplicate_reason': reason,
                    'duplicate_employee_id': existing_emp.id,
                })

                if duplicate_action == 'update':
                    # Cập nhật thông tin vào employee cũ
                    scan._merge_into_hrm_employee(existing_emp)
                    scan.write({
                        'hrm_employee_id': existing_emp.id,
                        'state': 'imported',
                    })
                    updated_employees |= existing_emp
                    batch_processed_employees.append(existing_emp)

                    # Ghi nhận vào Chatter
                    scan.message_post(body=_(
                        "<b>[CV Scanner - Trùng lặp]</b> Đã phát hiện trùng lặp:<br/>"
                        "<i>%s</i><br/>"
                        "Đã gộp và cập nhật dữ liệu vào Employee <b>%s</b> (#%s)."
                    ) % (reason, existing_emp.name, existing_emp.id))

                    existing_emp.message_post(body=_(
                        "<b>[CV Scanner]</b> Đã gộp thông tin từ CV Scan <b>#%s (%s)</b>.<br/>"
                        "Lý do trùng lặp: <i>%s</i>"
                    ) % (scan.id, scan.name, reason))

                else:  # skip
                    scan.message_post(body=_(
                        "<b>[CV Scanner - Trùng lặp (Bỏ qua)]</b> Phát hiện trùng lặp:<br/>"
                        "<i>%s</i><br/>"
                        "Bỏ qua không tạo mới theo cấu hình."
                    ) % reason)
                    skipped_scans |= scan

            else:
                # Không trùng lặp: Tạo mới HRM Employee
                vals = scan._scan_field_values_for_hrm()
                new_emp = self.env['hrm.employee'].create(vals)
                scan._attach_sources_to_hrm(new_emp)
                scan.write({
                    'hrm_employee_id': new_emp.id,
                    'is_duplicate': False,
                    'duplicate_reason': False,
                    'duplicate_employee_id': False,
                    'state': 'imported',
                })
                created_employees |= new_emp
                batch_processed_employees.append(new_emp)

                scan.message_post(body=_(
                    "<b>[CV Scanner]</b> Đã tạo mới thành công HRM Employee <b>%s</b> (#%s)."
                ) % (new_emp.name, new_emp.id))

        # Nếu chỉ xử lý 1 record từ form view
        if len(self) == 1:
            target_emp = created_employees or updated_employees
            if target_emp:
                return {
                    'name': _('Hồ sơ ứng viên / Nhân viên'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'hrm.employee',
                    'res_id': target_emp.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
            elif skipped_scans:
                raise UserError(_(
                    "Không thể import scan này.\n"
                    "Lý do: Bản ghi chưa được quét hoặc phát hiện trùng lặp (chế độ bỏ qua)."
                ))

        # Nếu xử lý nhiều records (Batch)
        msg_parts = []
        if created_employees:
            msg_parts.append(_("Tạo mới thành công: %s ứng viên.") % len(created_employees))
        if updated_employees:
            msg_parts.append(_("Trùng lặp (đã cập nhật vào hồ sơ cũ): %s ứng viên.") % len(updated_employees))
        if skipped_scans:
            msg_parts.append(_("Bỏ qua / Chưa sẵn sàng: %s ứng viên.") % len(skipped_scans))

        notification_msg = "\n".join(msg_parts) if msg_parts else _("Không có bản ghi nào được xử lý.")

        # Cập nhật lại trạng thái duplicate cho các scan chưa import trong hệ thống
        remaining_scans = self.search([('id', 'not in', self.ids), ('state', '!=', 'imported')])
        for s in remaining_scans:
            s._update_duplicate_status()

        all_affected_emps = created_employees | updated_employees
        if all_affected_emps:
            return {
                'name': _('Danh sách Ứng viên / Nhân viên đã Import'),
                'type': 'ir.actions.act_window',
                'res_model': 'hrm.employee',
                'view_mode': 'list,form',
                'domain': [('id', 'in', all_affected_emps.ids)],
                'target': 'current',
                'context': {
                    'notification': {
                        'title': _('Kết quả Import nhiều vào HRM'),
                        'message': notification_msg,
                        'type': 'success',
                        'sticky': True,
                    }
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Kết quả Import vào HRM'),
                    'message': notification_msg,
                    'type': 'warning',
                    'sticky': True,
                }
            }

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('skip_if_duplicate') or self.env.context.get('from_extension'):
            filtered_vals = []
            for v in vals_list:
                chk = self.check_duplicate_candidate_vals(v)
                if not chk.get('is_duplicate'):
                    filtered_vals.append(v)
                else:
                    _logger.warning("[CV Scanner] Bỏ qua tạo bản ghi '%s' do phát hiện trùng lặp: %s", v.get('name'), chk.get('reason'))
            if not filtered_vals:
                return self.browse()
            vals_list = filtered_vals

        records = super().create(vals_list)
        for rec in records:
            if rec.name or rec.phone or rec.email:
                rec._update_duplicate_status()
        return records

    def write(self, vals):
        source_fields = {'cv_file', 'cv_filename', 'attachment_ids', 'document_ids'}
        if source_fields.intersection(vals) and vals.get('state') != 'imported':
            vals['state'] = 'draft'
        res = super().write(vals)
        if any(f in vals for f in self.IDENTITY_FIELDS):
            for rec in self:
                rec._update_duplicate_status()
        return res
