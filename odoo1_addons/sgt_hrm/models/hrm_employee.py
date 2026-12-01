# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import date


MARITAL_SELECTION = [
    ('single', 'Single'),
    ('married', 'Married'),
    ('cohabitant', 'Legal Cohabitant'),
    ('widower', 'Widower'),
    ('divorced', 'Divorced'),
]

CERTIFICATE_SELECTION = [
    ('graduate', 'Graduate'),
    ('bachelor', 'Bachelor'),
    ('master', 'Master'),
    ('doctor', 'Doctor'),
    ('other', 'Other'),
]


class HrmEmployee(models.Model):
    _name = 'hrm.employee'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'HRM Employee'
    _order = 'id desc'

    name = fields.Char(string='Full Name', required=True, tracking=True)
    employee_code = fields.Char(string='Employee Code', tracking=True)
    birthday = fields.Date(string='Date of Birth', tracking=True)
    phone = fields.Char(string='Phone', tracking=True)
    email = fields.Char(string='Email', tracking=True)
    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other')
    ], string='Gender', tracking=True)
    department = fields.Char(string='Department', tracking=True)
    job_position = fields.Char(string='Job Position', tracking=True)
    job_title = fields.Char(string='Job Title', tracking=True)
    probation_date = fields.Date(string='Probation Date', tracking=True)
    temporary_address = fields.Char(string='Temporary Address')
    permanent_address = fields.Char(string='Permanent Address')
    address = fields.Char(string='Address (Deprecated)')
    identification_id = fields.Char(string='Citizen ID', tracking=True)
    id_issue_date = fields.Date(string='ID Issue Date')
    id_issue_place = fields.Char(string='ID Issue Place')
    resignation_date = fields.Date(string='Resignation Date', tracking=True)
    applied_date = fields.Date(
        string='Applied Date',
        default=fields.Date.today,
        tracking=True,
        help='The date this candidate was registered.'
    )
    stage_change_date = fields.Date(
        string='Stage Change Date',
        default=fields.Date.today,
        tracking=True,
        help='The date when the candidate entered the current stage.'
    )
    days_elapsed = fields.Integer(
        string='Days Elapsed',
        compute='_compute_days_elapsed',
        store=False,
        help='Number of days since entering the current stage.'
    )
    urgency_color = fields.Char(
        string='Urgency Color',
        compute='_compute_urgency_color',
        store=False,
        help='Kanban card border color based on deadline config thresholds.'
    )

    stage_id = fields.Many2one(
        comodel_name='hrm.stage',
        string='Stage',
        default=lambda self: self._default_stage_id(),
        group_expand='_read_group_stage_ids',
        tracking=True,
        index=True
    )

    is_loss = fields.Boolean(string='Is Loss Stage', compute='_compute_is_loss', store=True)
    stage_color = fields.Char(string='Stage Color', compute='_compute_stage_color', store=True)
    active = fields.Boolean(string='Active', default=True)
    loss_reason = fields.Text(string='Loss Reason', help='Reason for transitioning to the Loss stage')

    hr_employee_id = fields.Many2one('hr.employee', string='Related HR Employee', readonly=True)
    show_create_employee_btn = fields.Boolean(compute='_compute_show_create_employee_btn')
    employee_id_num = fields.Integer(string='Employee ID', readonly=True)
    school = fields.Char(string='School / University', tracking=True)
    stage_history = fields.Text(string='Stage History JSON', default='{}')

    # =========================================================================
    # EMPLOYEE STANDARD TAB FIELDS
    # =========================================================================

    # 1. PRIVATE / LEGAL
    legal_name = fields.Char(string='Legal Name', tracking=True)
    private_email = fields.Char(string='Private Email')
    private_phone = fields.Char(string='Private Phone')
    place_of_birth = fields.Char(string='Place of Birth')
    country_of_birth = fields.Many2one('res.country', string='Country of Birth')
    country_id = fields.Many2one('res.country', string='Nationality (Country)')
    ssnid = fields.Char(string='SSN No')
    passport_id = fields.Char(string='Passport No')

    # 2. FAMILY / EDUCATION
    marital = fields.Selection(MARITAL_SELECTION, string='Marital Status')
    spouse_complete_name = fields.Char(string='Spouse Complete Name')
    spouse_birthdate = fields.Date(string='Spouse Birthdate')
    children = fields.Integer(string='Dependent Children', default=0)
    certificate = fields.Selection(CERTIFICATE_SELECTION, string='Certificate Level')
    study_field = fields.Char(string='Field of Study')
    study_school = fields.Char(
        string='School',
        compute='_compute_study_school',
        inverse='_inverse_study_school',
        store=True,
    )
    skills = fields.Text(string='Skills')
    experience = fields.Text(string='Work Experience')
    work_experience = fields.Text(
        string='Work Experience',
        compute='_compute_work_experience',
        inverse='_inverse_work_experience',
        store=True,
    )

    # 3. EMERGENCY / PERMIT
    emergency_contact = fields.Char(string='Emergency Contact')
    emergency_phone = fields.Char(string='Emergency Phone')
    visa_no = fields.Char(string='Visa No')
    permit_no = fields.Char(string='Work Permit No')
    visa_expire = fields.Date(string='Visa Expiration Date')
    work_permit_expiration_date = fields.Date(string='Work Permit Expiration Date')

    # 4. PRIVATE ADDRESS
    private_street = fields.Char(string='Private Street')
    private_street2 = fields.Char(string='Private Street 2')
    private_city = fields.Char(string='Private City')
    private_state_id = fields.Many2one('res.country.state', string='Private State')
    private_zip = fields.Char(string='Private ZIP')
    private_country_id = fields.Many2one('res.country', string='Private Country')
    km_home_work = fields.Integer(string='Home-Work Distance', default=0)

    @api.depends('school')
    def _compute_study_school(self):
        for record in self:
            record.study_school = record.school

    def _inverse_study_school(self):
        for record in self:
            record.school = record.study_school

    @api.depends('experience')
    def _compute_work_experience(self):
        for record in self:
            record.work_experience = record.experience

    def _inverse_work_experience(self):
        for record in self:
            record.experience = record.work_experience

    @api.depends('stage_change_date')
    def _compute_days_elapsed(self):
        today = date.today()
        for record in self:
            if record.stage_change_date:
                record.days_elapsed = (today - record.stage_change_date).days
            else:
                record.days_elapsed = 0

    def _compute_urgency_color(self):
        config = self.env['hrm.deadline.config'].search([], limit=1)
        if config:
            warn_days = config.warn_days
            danger_days = config.danger_days
            color_ok = config.color_ok or '#22c55e'
            color_warn = config.color_warn or '#f59e0b'
            color_danger = config.color_danger or '#ef4444'
        else:
            warn_days, danger_days = 3, 5
            color_ok, color_warn, color_danger = '#22c55e', '#f59e0b', '#ef4444'

        for record in self:
            elapsed = record.days_elapsed
            if elapsed >= danger_days:
                record.urgency_color = color_danger
            elif elapsed >= warn_days:
                record.urgency_color = color_warn
            else:
                record.urgency_color = color_ok

    @api.depends('stage_id')
    def _compute_is_loss(self):
        for record in self:
            record.is_loss = record.stage_id.is_loss if record.stage_id else False

    @api.depends('stage_id.color_hex')
    def _compute_stage_color(self):
        for record in self:
            record.stage_color = record.stage_id.color_hex if record.stage_id and record.stage_id.color_hex else '#cbd5e1'

    @api.depends('stage_id', 'hr_employee_id')
    def _compute_show_create_employee_btn(self):
        pass_interview_stage = self.env.ref('sgt_hrm.hrm_stage_pass_interview', raise_if_not_found=False)
        for record in self:
            record.show_create_employee_btn = bool(
                pass_interview_stage
                and record.stage_id == pass_interview_stage
                and not record.hr_employee_id
            )

    def action_create_hr_employee(self):
        self.ensure_one()
        if self.hr_employee_id:
            raise ValidationError("This candidate already has a related Employee ID.")

        vals = {
            'name': self.name,
            'work_phone': self.phone,
            'work_email': self.email,
            'job_title': self.job_position,
        }
        hr_emp_model = self.env['hr.employee']
        sync_field_names = [
            'legal_name', 'private_email', 'private_phone', 'place_of_birth',
            'country_of_birth', 'country_id', 'ssnid', 'passport_id',
            'marital', 'spouse_complete_name', 'spouse_birthdate', 'children',
            'certificate', 'study_field', 'study_school',
            'emergency_contact', 'emergency_phone', 'visa_no', 'permit_no',
            'visa_expire', 'work_permit_expiration_date',
            'private_street', 'private_street2', 'private_city', 'private_state_id',
            'private_zip', 'private_country_id', 'km_home_work'
        ]
        for f in sync_field_names:
            if f in hr_emp_model._fields and hasattr(self, f):
                val = getattr(self, f)
                if val:
                    vals[f] = val.id if hasattr(val, 'id') and not isinstance(val, bool) else val

        hr_employee = hr_emp_model.create(vals)
        self.hr_employee_id = hr_employee.id
        self.employee_id_num = hr_employee.id

        return {
            'name': 'Employee Profile',
            'type': 'ir.actions.act_window',
            'res_model': 'hr.employee',
            'res_id': hr_employee.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.model
    def _default_stage_id(self):
        """Default to the first stage with the lowest sequence"""
        stage = self.env['hrm.stage'].search([], order='sequence, id', limit=1)
        return stage.id if stage else False

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        """Ensure all stages are shown as columns in Kanban view even if they have no records"""
        return self.env['hrm.stage'].search([], order='sequence, id')

    def write(self, vals):
        import json
        # Bắt sự kiện nếu người dùng chuyển stage (trường stage_id thay đổi)
        if 'stage_id' in vals:
            new_stage_id = vals.get('stage_id')
            new_stage = self.env['hrm.stage'].browse(new_stage_id)
            
            for record in self:
                # Load current stage history
                history = {}
                if record.stage_history:
                    try:
                        history = json.loads(record.stage_history)
                    except Exception:
                        history = {}
                
                old_stage_id_str = str(record.stage_id.id) if record.stage_id else False
                new_stage_id_str = str(new_stage_id)
                
                # Check if we are moving back to a stage that we visited before
                # and retrieve its previous stage_change_date
                restored_date = False
                if new_stage_id_str in history:
                    restored_date = history[new_stage_id_str]
                    
                # Save the current stage's change date to history before we overwrite it
                if old_stage_id_str and record.stage_change_date:
                    history[old_stage_id_str] = fields.Date.to_string(record.stage_change_date)
                    
                # Update history for this record
                record_vals = vals.copy()
                record_vals['stage_history'] = json.dumps(history)
                
                if restored_date:
                    record_vals['stage_change_date'] = fields.Date.to_date(restored_date)
                else:
                    record_vals['stage_change_date'] = fields.Date.today()
                
                print(f"Ứng viên {record.name} chuyển từ {record.stage_id.name} sang {new_stage.name} (Ngày cập nhật: {record_vals.get('stage_change_date')})")
                super(HrmEmployee, record).write(record_vals)
                
            return True
            
        return super(HrmEmployee, self).write(vals)
