# -*- coding: utf-8 -*-
from odoo import fields, models


class _SgtAttachmentMetadataMixin:
    """Avoid expensive metadata capability probes for attachment-backed fields.

    Odoo 19 asks every field whether it is groupable/sortable while building
    ``fields_get()`` metadata. Attachment-backed fields are not SQL columns and
    the generic probe may enter ``ir.attachment`` search/access filtering.

    These SGT document fields are never meaningful Group By or Order By
    dimensions, so returning False is both semantically correct and much
    cheaper. This changes metadata only; attachment ACLs and normal CRUD remain
    untouched.
    """

    def _description_groupable(self, env):
        return False

    def _description_sortable(self, env):
        return False


class SgtAttachmentMany2many(_SgtAttachmentMetadataMixin, fields.Many2many):
    """Fast and access-safe Many2many to ``ir.attachment`` on Odoo 19.

    ``ir.attachment`` overrides ``_search`` because attachment visibility
    depends on the linked business record.  A normal Many2many read therefore
    asks ``ir.attachment`` for *all* readable attachments first and only then
    joins the relation table.  On a large SGT database this turns one empty
    employee document field into a scan/access-check of tens of thousands of
    attachments.

    Odoo 19's Many2many implementation has a dedicated optimization for this
    case: when ``bypass_search_access`` is true and the comodel overrides
    ``_search``, it joins the relation table first and then applies
    ``_filtered_access('read')`` only to the actually linked records.  Security
    is therefore preserved while avoiding the global attachment scan.
    """

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("bypass_search_access", True)
        super().__init__(*args, **kwargs)


class SgtAttachmentBinary(_SgtAttachmentMetadataMixin, fields.Binary):
    """Attachment-backed Binary with cheap Odoo 19 metadata."""


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    # -------------------------------------------------------------------------
    # SGT HR - employment information
    # Field strings intentionally follow the current ir.model.fields labels.
    # The employee form view may override the visible label to match the UI.
    # -------------------------------------------------------------------------
    x_emp_code = fields.Char(string="x_emp_code", copy=True)
    x_join_date = fields.Date(string="x_join_date", copy=True)
    x_probation_pass_date = fields.Date(string="x_probation_pass_date", copy=True)
    x_leave_date = fields.Date(string="x_leave_date", copy=True)

    x_current_status = fields.Char(string="x_current_status", copy=True)
    x_current_status_list = fields.Selection(
        selection=[
            ("active", "Active"),
            ("nghiviec", "Nghỉ việc"),
            ("fail", "Fail"),
            ("khongnhanviec", "Không nhận việc"),
            ("hdctv", "HĐCTV"),
            ("hdld", "HĐLĐ"),
            ("choreview", "Chờ review"),
            ("done", "Done"),
            ("taikihdld", "Tái kí HĐLĐ"),
        ],
        string="Current Status",
        copy=True,
    )

    x_headcount = fields.Char(string="x_headcount", copy=True)
    x_headcount_list = fields.Selection(
        selection=[
            ("fulltime", "Fulltime"),
            ("parttime", "Parttime"),
            ("tts_fulltime", "TTS - Fulltime"),
            ("tts_parttime", "TTS - Parttime"),
            ("partnership", "Partnership"),
            ("ctv", "CTV"),
        ],
        string="Headcount",
        copy=True,
    )

    x_ctv_lp_status = fields.Selection(
        selection=[
            ("cv", "1.CV"),
            ("training", "2.Training"),
            ("phongvan", "3.Phỏng vấn"),
            ("hocviec", "4.Học việc (2 ca)"),
            ("ready", "5.Ready"),
            ("activefirst", "6.Tham gia meeting"),
        ],
        string="Trạng thái CTV LP",
        copy=True,
    )

    x_hrd_responsible = fields.Char(string="x_hrd_responsible", copy=True)

    # -------------------------------------------------------------------------
    # Personal information
    # -------------------------------------------------------------------------
    x_private_email = fields.Char(string="x_private_email", copy=True)
    x_hometown = fields.Char(string="x_hometown", copy=True)
    x_id_issue_place = fields.Char(string="x_id_issue_place", copy=True)
    x_permanent_address = fields.Text(string="x_permanent_address", copy=True)
    x_temporary_address = fields.Text(string="x_temporary_address", copy=True)

    x_household_book_no = fields.Char(string="x_household_book_no", copy=True)
    x_household_head_name = fields.Char(string="x_household_head_name", copy=True)
    # This field is visible in the supplied Personal/Family layout. Its technical
    # name was not visible in the field-list screenshot, so this is the canonical
    # name used by this addon.
    x_household_head_birthday = fields.Date(string="x_household_head_birthday", copy=True)

    x_tncn_tax_code = fields.Char(string="x_tncn_tax_code", copy=True)
    x_disc = fields.Char(string="x_disc", copy=True)
    x_eq = fields.Float(string="x_eq", copy=True)

    # -------------------------------------------------------------------------
    # TTS / emergency contacts
    # -------------------------------------------------------------------------
    x_tts_contact_status = fields.Selection(
        selection=[
            ("dalienhe", "Đã liên hệ"),
            ("chualienhe", "Chưa liên hệ"),
            ("kolienlacdc", "Không liên lạc được"),
        ],
        string="TTS trạng thái liên hệ phụ huynh",
        copy=True,
    )

    x_tts_contact1_name = fields.Char(string="Người liên hệ 1", copy=True)
    x_tts_contact1_relationship = fields.Selection(
        selection=[
            ("bo", "Bố"),
            ("me", "Mẹ"),
            ("ong", "Ông"),
            ("ba", "Bà"),
            ("anh", "Anh"),
            ("chi", "Chị"),
            ("khac", "Khác"),
        ],
        string="Mối quan hệ 1",
        copy=True,
    )
    x_tts_contact1_sdt = fields.Char(string="SĐT 1", copy=True)

    x_tts_contact2_name = fields.Char(string="Người liên hệ 2", copy=True)
    x_tts_contact2_relationship = fields.Selection(
        selection=[
            ("bo", "Bố"),
            ("me", "Mẹ"),
            ("ong", "Ông"),
            ("ba", "Bà"),
            ("anh", "Anh"),
            ("chi", "Chị"),
            ("khac", "Khác"),
        ],
        string="Mối quan hệ 2",
        copy=True,
    )
    x_tts_contact2_sdt = fields.Char(string="SĐT 2", copy=True)

    # -------------------------------------------------------------------------
    # HR documents - many2many attachments
    # Explicit relation names are required because several fields use the same
    # ir.attachment comodel.
    # -------------------------------------------------------------------------
    x_doc_employee_info_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_employee_info_rel",
        "employee_id",
        "attachment_id",
        string="Phiếu thông tin nhân viên (2 mặt)",
        copy=True,
    )
    x_doc_cv_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_cv_rel",
        "employee_id",
        "attachment_id",
        string="CV",
        copy=True,
    )
    x_doc_cccd_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_cccd_rel",
        "employee_id",
        "attachment_id",
        string="CCCD (2 mặt)",
        copy=True,
    )
    x_doc_student_card_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_student_card_rel",
        "employee_id",
        "attachment_id",
        string="Thẻ sinh viên",
        copy=True,
    )
    x_doc_syll_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_syll_rel",
        "employee_id",
        "attachment_id",
        string="Sơ yếu lý lịch (2 mặt)",
        copy=True,
    )
    x_doc_handover_minutes_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_handover_rel",
        "employee_id",
        "attachment_id",
        string="Biên Bản bàn giao hồ sơ",
        copy=True,
    )
    x_doc_intern_contract_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_intern_contract_rel",
        "employee_id",
        "attachment_id",
        string="Hợp đồng học việc (2 mặt)",
        copy=True,
    )
    x_doc_asset_request_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_asset_request_rel",
        "employee_id",
        "attachment_id",
        string="Phiếu yêu cầu tài sản",
        copy=True,
    )
    x_doc_asset_grant_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_asset_grant_rel",
        "employee_id",
        "attachment_id",
        string="Phiếu cấp tài sản",
        copy=True,
    )
    x_doc_nda_files = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_doc_nda_rel",
        "employee_id",
        "attachment_id",
        string="Thỏa thuận bảo mật thông tin (2 mặt)",
        copy=True,
    )

    # -------------------------------------------------------------------------
    # Portrait
    # -------------------------------------------------------------------------
    x_portrait_image = SgtAttachmentBinary(
        string="Hình chân dung",
        attachment=True,
        copy=True,
    )
    x_portrait_image_name = fields.Char(string="Tên file hình chân dung", copy=True)
    x_portrait_photos = SgtAttachmentMany2many(
        "ir.attachment",
        "sgt_hr_emp_portrait_photos_rel",
        "employee_id",
        "attachment_id",
        string="Hình chân dung (nhiều ảnh)",
        copy=True,
    )
