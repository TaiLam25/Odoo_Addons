# -*- coding: utf-8 -*-
import base64
import json
import logging
import re
import urllib.request
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from . import vision_engine

_logger = logging.getLogger(__name__)


class SgtMeetingAudit(models.Model):
    _name = 'sgt.meeting.audit'
    _description = 'Phiếu Chấm Điểm Tác Phong Cuộc Họp B2B'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date DESC, id DESC'

    name = fields.Char(
        string='Mã phiếu chấm',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('Mới'),
        index=True,
    )
    meeting_title = fields.Char(
        string='Tiêu đề cuộc họp',
        required=True,
        tracking=True,
        default='B2B Matching Online Meeting',
    )
    video_url = fields.Char(
        string='Đường dẫn video cuộc họp',
        help='Nhập URL YouTube (ví dụ: https://youtu.be/WjeUjwsmKck) hoặc link video Google Drive / Meet',
        tracking=True,
    )
    frame_source = fields.Selection(
        selection=[
            ('auto', 'Tự động quét khung hình có người'),
            ('hqdefault', 'Ảnh đại diện video (Thumbnail)'),
            ('1', 'Khung hình 25% thời lượng'),
            ('2', 'Khung hình 50% thời lượng'),
            ('3', 'Khung hình 75% thời lượng'),
            ('custom', 'Ảnh tải lên thủ công'),
        ],
        string='Nguồn khung hình',
        default='auto',
        required=True,
    )
    video_embed_html = fields.Html(
        string='Khung phát video',
        compute='_compute_video_embed_html',
        sanitize=False,
    )
    snapshot_image = fields.Binary(
        string='Ảnh bằng chứng cuộc họp',
        attachment=True,
    )
    snapshot_filename = fields.Char(
        string='Tên file ảnh',
        default='meeting_snapshot.jpg',
    )
    meeting_date = fields.Datetime(
        string='Thời điểm họp',
        default=fields.Datetime.now,
        required=True,
        index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Nhân viên cần chấm điểm',
        index=True,
        tracking=True,
        help='Nhân viên SaigonTrade cần đánh giá. Có thể để trống để AI tự động nhận diện từ hình ảnh video và đối chiếu chọn đúng nhân viên.',
    )
    staff_id = fields.Many2one(
        'res.users',
        string='Tài khoản liên kết',
        default=lambda self: self.env.user,
        required=True,
        index=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Khách hàng / Đối tác',
        index=True,
        tracking=True,
    )
    lead_id = fields.Many2one(
        'crm.lead',
        string='Cơ hội CRM liên quan',
        index=True,
    )
    calendar_event_id = fields.Many2one(
        'calendar.event',
        string='Lịch họp liên kết',
        index=True,
    )
    auditor_id = fields.Many2one(
        'res.users',
        string='Người chấm / Duyệt',
        default=lambda self: self.env.user,
        readonly=True,
    )
    line_ids = fields.One2many(
        'sgt.meeting.audit.line',
        'audit_id',
        string='Chi tiết tiêu chí đánh giá',
        copy=True,
    )
    total_score = fields.Float(
        string='Tổng điểm đạt được',
        compute='_compute_total_score',
        store=True,
        index=True,
        tracking=True,
    )
    grade = fields.Selection(
        selection=[
            ('excellent', 'Xuất sắc (100)'),
            ('pass', 'Đạt chuẩn (75 - 99)'),
            ('warning', 'Cần cải thiện (50 - 74)'),
            ('violation', 'Vi phạm tác phong (< 50)'),
        ],
        string='Xếp loại tác phong',
        compute='_compute_total_score',
        store=True,
        index=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Dự thảo'),
            ('scoring', 'Đang chấm điểm'),
            ('confirmed', 'Đã duyệt'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái',
        default='draft',
        required=True,
        index=True,
        tracking=True,
    )
    ai_summary = fields.Text(
        string='Đánh giá tổng quan từ AI',
        tracking=True,
    )
    participant_ids = fields.One2many(
        'sgt.meeting.participant',
        'audit_id',
        string='Nhân sự tham gia cuộc họp',
    )
    participant_count = fields.Integer(
        string='Số nhân viên phát hiện',
        compute='_compute_participant_count',
        store=True,
    )
    subject_cards_html = fields.Html(
        string='Khung hình các chủ thể tham gia',
        compute='_compute_subject_cards_html',
    )
    cropped_subject_image = fields.Binary(
        string='Khung hình chủ thể đã cắt (Cropped Subject)',
        attachment=True,
    )
    has_cropped_subject = fields.Boolean(
        string='Đã cắt khung hình chủ thể',
        compute='_compute_has_cropped_subject',
        store=True,
    )
    cropped_box_info = fields.Char(
        string='Tọa độ khung hình đã cắt',
        readonly=True,
    )
    subject_shirt_ratio = fields.Float(
        string='Tỷ lệ nhận diện Áo đỏ SGT (%)',
        readonly=True,
    )
    subject_bg_ratio = fields.Float(
        string='Tỷ lệ nhận diện Background SGT (%)',
        readonly=True,
    )
    subject_crop_reason = fields.Char(
        string='Căn cứ chỉ đích chủ thể',
        readonly=True,
    )
    has_human_subject = fields.Boolean(
        string='Xác thực chủ thể người',
        default=False,
        tracking=True,
    )
    detected_faces_count = fields.Integer(
        string='Số lượng người phát hiện',
        default=0,
    )
    is_staff_identified = fields.Boolean(
        string='Đã nhận diện nhân sự SGT',
        default=False,
        tracking=True,
    )
    identification_method = fields.Selection(
        selection=[
            ('name', 'Nhận diện qua Tên Google Meet'),
            ('background', 'Nhận diện qua Background SaigonTrade'),
            ('polo', 'Nhận diện qua Áo Polo đỏ & Logo SGT (Không có background)'),
            ('none', 'Chưa nhận diện được nhân sự SGT'),
            ('manual', 'Chỉ định thủ công'),
        ],
        string='Phương thức định danh',
        default='name',
        required=True,
    )
    identification_detail = fields.Char(
        string='Chi tiết định danh nhân sự',
        default='Chờ quét hình ảnh cuộc họp...',
    )

    @api.depends('cropped_subject_image')
    def _compute_has_cropped_subject(self):
        for record in self:
            record.has_cropped_subject = bool(record.cropped_subject_image)

    @api.depends('participant_ids')
    def _compute_participant_count(self):
        for record in self:
            record.participant_count = len(record.participant_ids)

    @api.depends('participant_ids', 'participant_ids.total_score', 'participant_ids.grade', 'cropped_subject_image')
    def _compute_subject_cards_html(self):
        for record in self:
            participants = record.participant_ids
            if not participants and record.cropped_subject_image:
                emp_name = record.employee_id.name or "Nhân viên"
                score = record.total_score
                grade = record.grade or 'violation'
                grade_label = 'Đạt chuẩn' if grade in ['excellent', 'pass'] else ('Cần cải thiện' if grade == 'warning' else 'Vi phạm tác phong')
                grade_bg = '#198754' if grade in ['excellent', 'pass'] else ('#ffc107' if grade == 'warning' else '#dc3545')
                grade_color = '#fff' if grade != 'warning' else '#000'

                rec_raw = record.with_context(bin_size=False).cropped_subject_image
                img_data = rec_raw.decode('utf-8') if isinstance(rec_raw, bytes) else str(rec_raw or '')
                record.subject_cards_html = f"""
                <div class="row justify-content-center pt-2">
                    <div class="col-12 col-md-8 col-lg-7 text-center mb-3">
                        <div class="card p-3 shadow-sm" style="border: 1px solid #cbd5e1; background: #fff; border-radius: 10px;">
                            <div class="d-flex justify-content-between align-items-center mb-2 pb-2 border-bottom">
                                <b style="font-size: 16px; color: #0f172a;">{emp_name}</b>
                                <span class="badge" style="background-color: {grade_bg}; color: {grade_color}; font-size: 13px; font-weight: 600;">{score:.0f}/100 - {grade_label}</span>
                            </div>
                            <div style="display: flex; justify-content: center; align-items: center; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; max-height: 440px; margin-bottom: 8px; padding: 6px;">
                                <img src="data:image/jpeg;base64,{img_data}" style="max-height: 420px; max-width: 100%; width: auto; height: auto; object-fit: contain; border-radius: 6px; display: block;" />
                            </div>
                            <div class="mt-2 text-muted small">
                                <b>Tọa độ &amp; Trích xuất:</b> {record.cropped_box_info or 'Toàn cảnh'}
                            </div>
                        </div>
                    </div>
                </div>
                """
                continue

            if not participants:
                reason = record.subject_crop_reason or record.identification_detail or ''
                if 'Không bật cam' in reason or 'không bật cam' in reason:
                    record.subject_cards_html = f"""
                    <div class="p-4 text-center border rounded my-3" style="background-color: #fff3f3; border-color: #f5c2c7 !important;">
                        <div class="text-danger mb-2" style="font-size: 36px;">📷❌</div>
                        <h4 class="text-danger fw-bold mb-2">CẢNH BÁO: NHÂN VIÊN KHÔNG BẬT CAMERA</h4>
                        <p class="text-muted mb-2" style="font-size: 14px;">{reason}</p>
                        <div class="mt-2">
                            <span class="badge bg-danger p-2" style="font-size: 13px;">Xếp loại: Vi phạm tác phong (0 điểm)</span>
                        </div>
                    </div>
                    """
                else:
                    record.subject_cards_html = """
                    <div class="p-4 text-center text-muted border rounded bg-light my-3">
                        <b>Chưa có khung hình chủ thể.</b><br/>
                        Vui lòng bấm 'Chấm điểm bằng AI' hoặc 'Trích xuất ảnh từ Video' để quét và hiển thị khung hình nhân sự.
                    </div>
                    """
                continue

            col_class = "col-12 col-md-6" if len(participants) == 2 else ("col-12 col-md-4" if len(participants) >= 3 else "col-12 col-md-8 col-lg-6")

            cards_html = []
            for p in participants:
                p_emp_name = p.employee_id.name or "Nhân viên"
                p_meet = p.matched_name or ""
                p_score = p.total_score or 0.0
                p_grade = p.grade or 'violation'
                p_grade_label = 'Đạt chuẩn' if p_grade in ['excellent', 'pass'] else ('Cần cải thiện' if p_grade == 'warning' else 'Vi phạm tác phong')
                p_grade_bg = '#198754' if p_grade in ['excellent', 'pass'] else ('#ffc107' if p_grade == 'warning' else '#dc3545')
                p_grade_color = '#fff' if p_grade != 'warning' else '#000'

                p_raw = p.with_context(bin_size=False).cropped_image
                p_img = p_raw.decode('utf-8') if isinstance(p_raw, bytes) else str(p_raw or '')

                # QUY TẮC: TẤM ẢNH NÀO KHÔNG CÓ THÌ KHÔNG HIỆN
                # Có ảnh mặt thật và nhãn tên ở dưới -> Hiển thị khung ô video Google Meet chuẩn
                # Không có ảnh (tắt camera hoặc chỉ có avatar) -> Không hiện ảnh, hiển thị khung cảnh báo vi phạm
                if p_img:
                    img_block = f"""
                    <div style="display: flex; justify-content: center; align-items: center; background: #000; border: 1px solid #cbd5e1; border-radius: 8px; overflow: hidden; height: 380px; margin-bottom: 8px; padding: 4px;">
                        <img src="data:image/jpeg;base64,{p_img}" style="max-height: 100%; max-width: 100%; width: auto; height: auto; object-fit: contain; border-radius: 6px; display: block;" />
                    </div>
                    """
                else:
                    img_block = """
                    <div style="display: flex; flex-direction: column; justify-content: center; align-items: center; background: #fff5f5; border: 1px dashed #feb2b2; border-radius: 8px; height: 380px; margin-bottom: 8px; padding: 16px; text-align: center;">
                        <div style="font-size: 48px; margin-bottom: 8px;">📷❌</div>
                        <div style="font-size: 15px; font-weight: 700; color: #dc3545; margin-bottom: 6px;">KHÔNG BẬT CAMERA</div>
                        <div style="font-size: 12px; color: #6c757d; max-width: 240px; line-height: 1.4;">
                            Nhân viên có tên trong cuộc họp nhưng không bật camera trong suốt cuộc họp.
                        </div>
                        <div class="mt-3">
                            <span class="badge bg-danger py-1 px-2" style="font-size: 11px;">Vi phạm tác phong (0 điểm)</span>
                        </div>
                    </div>
                    """

                polo_badge = '<span class="badge bg-success me-1">Polo đỏ: Đạt</span>' if p.has_polo else '<span class="badge bg-danger me-1">Polo đỏ: Chưa</span>'
                badge_badge = '<span class="badge bg-success me-1">Thẻ đeo: Đạt</span>' if p.has_badge else '<span class="badge bg-danger me-1">Thẻ đeo: Chưa</span>'
                logo_badge = '<span class="badge bg-success me-1">Logo SGT: Đạt</span>' if p.has_logo else '<span class="badge bg-danger me-1">Logo SGT: Chưa</span>'
                bg_badge = '<span class="badge bg-success me-1">Virtual BG: Đạt</span>' if p.has_background else '<span class="badge bg-danger me-1">Virtual BG: Chưa</span>'

                cam_badge = f'<span class="badge bg-secondary text-white ms-1" style="font-size: 11px;">⏱️ {p.camera_time or "Đầu video"}</span>'
                card = f"""
                <div class="{col_class} mb-3">
                    <div class="card p-3 shadow-sm h-100" style="border: 1px solid #cbd5e1; background: #fff; border-radius: 10px;">
                        <div class="d-flex justify-content-between align-items-center mb-2 pb-2 border-bottom">
                            <div>
                                <b style="font-size: 16px; color: #0f172a;">{p_emp_name}</b>
                                <div class="text-muted small">Google Meet: <span class="fw-semibold text-primary">{p_meet}</span> {cam_badge}</div>
                            </div>
                            <span class="badge" style="background-color: {p_grade_bg}; color: {p_grade_color}; font-size: 13px; font-weight: 600;">
                                {p_score:.0f}/100 - {p_grade_label}
                            </span>
                        </div>
                        {img_block}
                        <div class="mb-2 text-center py-1 bg-light rounded">
                            {polo_badge} {badge_badge} {logo_badge} {bg_badge}
                        </div>
                        <div class="d-flex justify-content-between text-muted" style="font-size: 12px;">
                            <span><b>Tọa độ ô:</b> {p.cropped_box_info or 'Toàn cảnh'}</span>
                            <span class="text-secondary fw-semibold">⏱️ {p.camera_time or 'Đầu video'}</span>
                        </div>
                    </div>
                </div>
                """
                cards_html.append(card)

            inner_cards = "\n".join(cards_html)
            active_cam_count = len([p for p in participants if p.cropped_image])
            header_alert = ""
            if len(participants) > 1:
                if active_cam_count == len(participants):
                    header_alert = f"""
                    <div class="alert alert-info py-2 px-3 mb-3 text-center border-0 shadow-sm" style="background-color: #e8f4fd; color: #0d6efd;">
                        <b>ĐÃ PHÁT HIỆN ĐỦ {len(participants)} NHÂN VIÊN SAIGONTRADE BẬT CAMERA TRONG KHUNG HÌNH CUỘC HỌP</b>
                    </div>
                    """
                else:
                    header_alert = f"""
                    <div class="alert alert-warning py-2 px-3 mb-3 text-center border-0 shadow-sm" style="background-color: #fff8e1; color: #b78103;">
                        <b>PHÁT HIỆN {len(participants)} NHÂN SỰ SAIGONTRADE ({active_cam_count} người bật camera, {len(participants) - active_cam_count} người tắt camera)</b>
                    </div>
                    """
            elif len(participants) == 1:
                if active_cam_count == 1:
                    header_alert = """
                    <div class="alert alert-info py-2 px-3 mb-3 text-center border-0 shadow-sm" style="background-color: #e8f4fd; color: #0d6efd;">
                        <b>ĐÃ PHÁT HIỆN 1 NHÂN VIÊN SAIGONTRADE BẬT CAMERA TRONG KHUNG HÌNH CUỘC HỌP</b>
                    </div>
                    """
                else:
                    header_alert = """
                    <div class="alert alert-danger py-2 px-3 mb-3 text-center border-0 shadow-sm" style="background-color: #fff3f3; color: #dc3545;">
                        <b>NHÂN SỰ SAIGONTRADE CÓ MẶT NHƯNG KHÔNG BẬT CAMERA TRONG CUỘC HỌP</b>
                    </div>
                    """
            record.subject_cards_html = f"""
            <div class="container-fluid pt-2">
                {header_alert}
                <div class="row justify-content-center">
                    {inner_cards}
                </div>
            </div>
            """

    @api.depends('video_url')
    def _compute_video_embed_html(self):
        for record in self:
            video_id = self._extract_youtube_id(record.video_url)
            if video_id:
                record.video_embed_html = f"""
                <div style="position: relative; width: 100%; aspect-ratio: 16/9; border-radius: 8px; overflow: hidden; background: #000; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.15);">
                    <iframe src="https://www.youtube.com/embed/{video_id}?rel=0" 
                            style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: 0;" 
                            allowfullscreen="1" 
                            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture">
                    </iframe>
                </div>
                """
            elif record.video_url:
                record.video_embed_html = f"""
                <div style="padding: 18px; border: 1px solid #dee2e6; border-radius: 8px; background: #f8f9fa;">
                    <b>Link video cuộc họp:</b> <a href="{record.video_url}" target="_blank" rel="noopener">{record.video_url}</a>
                </div>
                """
            else:
                record.video_embed_html = """
                <div style="padding: 24px; text-align: center; border: 2px dashed #ced4da; border-radius: 8px; background: #fdfdfd; color: #6c757d;">
                    <b>Chưa có video được nhúng.</b><br/>
                    Vui lòng nhập đường dẫn YouTube hoặc video cuộc họp vào ô bên dưới.
                </div>
                """

    @api.depends('line_ids.score', 'line_ids.is_passed')
    def _compute_total_score(self):
        for record in self:
            score = sum(line.score for line in record.line_ids)
            record.total_score = min(score, 100.0)
            if record.total_score >= 100.0:
                record.grade = 'excellent'
            elif record.total_score >= 75.0:
                record.grade = 'pass'
            elif record.total_score >= 50.0:
                record.grade = 'warning'
            else:
                record.grade = 'violation'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('Mới')) == _('Mới'):
                vals['name'] = self.env['ir.sequence'].next_by_code('sgt.meeting.audit') or _('Mới')
        records = super(SgtMeetingAudit, self).create(vals_list)
        for record in records:
            if not record.line_ids:
                record._init_default_criteria_lines()
            if record.video_url and not record.snapshot_image:
                record.action_fetch_thumbnail()
        return records

    def _init_default_criteria_lines(self):
        self.ensure_one()
        criteria_list = self.env['sgt.meeting.criteria'].search([('active', '=', True)], order='sequence ASC, id ASC')
        lines = []
        for crit in criteria_list:
            lines.append((0, 0, {
                'criteria_id': crit.id,
                'score': 0.0,
                'is_passed': False,
                'notes': crit.description or '',
            }))
        if lines:
            self.write({'line_ids': lines})

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if self.employee_id and self.employee_id.user_id:
            self.staff_id = self.employee_id.user_id

    @api.onchange('video_url')
    def _onchange_video_url(self):
        # Không gọi action_fetch_thumbnail trong onchange để tránh làm đơ giao diện
        # và tránh lỗi sai lệch snapshot One2many ('int' object has no attribute 'origin').
        # Người dùng bấm nút 'Trích xuất ảnh từ Video' hoặc 'Chấm điểm bằng AI' khi sẵn sàng.
        pass

    def action_fetch_thumbnail(self):
        """
        Trích xuất hình ảnh bằng chứng cuộc họp từ Video hoặc Snapshot:
        - Quét snapshot có sẵn trước để nhận diện nhân sự đang bật camera.
        - Quét video timeline để tìm khung hình đại diện tốt nhất và mốc bật cam.
        - Đồng bộ danh sách người tham gia (Tab 2) và khung hình chủ thể (Tab 1).
        """
        for record in self:
            preferred_id = record.employee_id.id if record.employee_id else None
            # Khử trùng lặp danh sách nhân sự công ty theo họ tên chuẩn hóa
            seen_names = {}
            for emp in self.env['hr.employee'].search([('active', '=', True)]):
                norm = vision_engine.remove_accents(emp.name).strip().lower()
                if not norm:
                    continue
                if norm not in seen_names or emp.id == preferred_id:
                    seen_names[norm] = {
                        'id': emp.id,
                        'name': emp.name,
                        'user_id': emp.user_id.id if emp.user_id else False,
                    }
            employees_data = list(seen_names.values())

            # 1. Quét snapshot có sẵn trên phiếu trước
            snapshot_matches = []
            snapshot_crop_res = None
            if record.snapshot_image:
                try:
                    snap_bytes = base64.b64decode(record.snapshot_image)
                    snapshot_crop_res = vision_engine.scan_and_match_sgt_employees(
                        snap_bytes,
                        employee_candidates=employees_data,
                        preferred_emp_id=preferred_id,
                    )
                    snapshot_matches = snapshot_crop_res.get('all_matches', [])
                except Exception as ex:
                    _logger.warning("Lỗi quét snapshot_image có sẵn: %s", str(ex))

            # 2. Quét video timeline nếu có URL
            video_matches = []
            video_crop_res = None
            if record.video_url:
                try:
                    video_crop_res = vision_engine.scan_video_across_timeline(
                        record.video_url,
                        employee_candidates=employees_data,
                        preferred_emp_id=preferred_id,
                    )
                    video_matches = video_crop_res.get('all_matches', [])
                    if video_crop_res.get('snapshot_bytes') and not record.snapshot_image:
                        record.snapshot_image = base64.b64encode(video_crop_res['snapshot_bytes'])
                except Exception as ex:
                    _logger.warning("Lỗi quét video timeline: %s", str(ex))

            # 3. Hợp nhất bằng chứng: Ưu tiên người bật cam từ snapshot hoặc video
            merged_by_name = {}
            for sm in snapshot_matches:
                norm_name = vision_engine.remove_accents(sm.get('employee_name', '')).strip().lower()
                sm['is_camera_on'] = sm.get('has_face', False)
                sm['timestamp_str'] = "Ảnh chụp bằng chứng"
                merged_by_name[norm_name] = sm

            for vm in video_matches:
                norm_name = vision_engine.remove_accents(vm.get('employee_name', '')).strip().lower()
                if norm_name in merged_by_name:
                    if vm.get('is_camera_on'):
                        merged_by_name[norm_name]['is_camera_on'] = True
                        merged_by_name[norm_name]['has_face'] = True
                        if vm.get('cropped_bytes'):
                            prev_box = merged_by_name[norm_name].get('tile_box')
                            vm_box = vm.get('tile_box')
                            if not prev_box or not merged_by_name[norm_name].get('cropped_bytes') or (vm_box and (vm_box[2] * vm_box[3]) > (prev_box[2] * prev_box[3])):
                                merged_by_name[norm_name]['cropped_bytes'] = vm['cropped_bytes']
                                merged_by_name[norm_name]['tile_box'] = vm_box
                                merged_by_name[norm_name]['timestamp_str'] = vm.get('timestamp_str')
                else:
                    merged_by_name[norm_name] = vm

            all_m = list(merged_by_name.values())
            all_m.sort(key=lambda m: (not m.get('is_camera_on', False), m.get('tile_box', (0,))[0]))

            active_m = [m for m in all_m if m.get('is_camera_on') and m.get('cropped_bytes')]
            record.has_human_subject = bool(active_m)
            record.detected_faces_count = len(active_m)

            if all_m:
                record.participant_ids.unlink()
                for m in all_m:
                    m_has_cam = m.get('is_camera_on', False)
                    if m_has_cam and m.get('cropped_bytes'):
                        m_analysis = vision_engine.analyze_subject_cropped_image(m['cropped_bytes'])
                        p_score = m_analysis.get('total_score', 0.0)
                        p_grade = 'excellent' if p_score >= 100 else ('pass' if p_score >= 75 else ('warning' if p_score >= 50 else 'violation'))
                        has_polo = m_analysis.get('wearing_red_shirt', False)
                        has_badge = m_analysis.get('wearing_lanyard', False)
                        has_logo = m_analysis.get('has_sgt_logo', False)
                        has_bg = m_analysis.get('has_sgt_background', False)
                        notes_str = f"Polo: {'Đạt' if has_polo else 'Chưa'} | Thẻ: {'Đạt' if has_badge else 'Chưa'} | Logo: {'Đạt' if has_logo else 'Chưa'} | BG: {'Đạt' if has_bg else 'Chưa'}"
                    else:
                        p_score = 0.0
                        p_grade = 'violation'
                        has_polo = False
                        has_badge = False
                        has_logo = False
                        has_bg = False
                        notes_str = "Vi phạm tác phong: Nhân viên có mặt trong meeting nhưng không bật camera trong suốt cuộc họp."

                    self.env['sgt.meeting.participant'].create({
                        'audit_id': record.id,
                        'employee_id': m['employee_id'],
                        'staff_id': m.get('user_id'),
                        'matched_name': m.get('matched_text'),
                        'cropped_image': base64.b64encode(m['cropped_bytes']) if (m_has_cam and m.get('cropped_bytes')) else False,
                        'cropped_box_info': f"X: {m['tile_box'][0]}, Y: {m['tile_box'][1]} | Rộng: {m['tile_box'][2]}px, Cao: {m['tile_box'][3]}px" if (m_has_cam and m.get('tile_box')) else "Không bật camera",
                        'camera_time': m.get('timestamp_str', 'Đầu video') if m_has_cam else "Không bật cam",
                        'total_score': p_score,
                        'grade': p_grade,
                        'has_polo': has_polo,
                        'has_badge': has_badge,
                        'has_logo': has_logo,
                        'has_background': has_bg,
                        'notes': notes_str,
                    })

                primary_m = None
                if preferred_id:
                    for m in all_m:
                        if m['employee_id'] == preferred_id:
                            primary_m = m
                            break
                if not primary_m:
                    for m in all_m:
                        if m.get('is_camera_on'):
                            primary_m = m
                            break
                if not primary_m and all_m:
                    primary_m = all_m[0]

                if len(active_m) > 1:
                    stitched = vision_engine.stitch_subject_images([m['cropped_bytes'] for m in active_m])
                    record.cropped_subject_image = base64.b64encode(stitched) if stitched else (base64.b64encode(active_m[0]['cropped_bytes']) if active_m else False)
                    record.cropped_box_info = f"Đa nhân sự ({len(active_m)} người bật cam): " + ", ".join(m['employee_name'] for m in active_m)
                elif active_m:
                    record.cropped_subject_image = base64.b64encode(active_m[0]['cropped_bytes'])
                    box = active_m[0].get('tile_box')
                    if active_m[0].get('is_already_closeup'):
                        record.cropped_box_info = "Khung hình cận cảnh đơn"
                    elif box:
                        record.cropped_box_info = f"X: {box[0]}, Y: {box[1]} | Rộng: {box[2]}px, Cao: {box[3]}px"
                    else:
                        record.cropped_box_info = "Ô video chủ thể"
                else:
                    record.cropped_subject_image = False
                    record.cropped_box_info = False

                if active_m:
                    crop_reason_str = f"Đã xác thực {len(active_m)} nhân sự SaigonTrade bật camera: " + ", ".join(m['employee_name'] for m in active_m)
                else:
                    crop_reason_str = "Không bật cam: Đã quét qua video và ảnh bằng chứng nhưng nhân viên không bật camera."
                record.subject_crop_reason = crop_reason_str
                record.identification_method = 'name'

                matched_emp = self.env['hr.employee'].browse(primary_m['employee_id'])
                record.employee_id = matched_emp.id
                if matched_emp.user_id:
                    record.staff_id = matched_emp.user_id.id

                if len(all_m) == 1:
                    time_badge = f" [{primary_m.get('timestamp_str', 'Đầu video')}]"
                    record.identification_detail = f"Quét nhận diện: '{primary_m.get('matched_text')}' -> '{matched_emp.name}'{time_badge}"
                else:
                    names_str = ", ".join(f"{m['employee_name']} ({m.get('timestamp_str', 'Đầu video')})" for m in all_m)
                    record.identification_detail = f"Quét đa nhân sự ({len(all_m)} người): {names_str}"
            else:
                record.participant_ids.unlink()
                record.cropped_subject_image = False
                record.cropped_box_info = False
                reason_msg = "Không tìm thấy nhân viên SaigonTrade nào trong video hoặc ảnh chụp bằng chứng."
                record.subject_crop_reason = reason_msg
                record.identification_detail = reason_msg
                record.identification_detail = f"Không bật cam: {reason_msg}"

    def action_start_scoring(self):
        for record in self:
            if not record.line_ids:
                record._init_default_criteria_lines()
            record.write({'state': 'scoring'})

    def action_confirm(self):
        for record in self:
            record.write({
                'state': 'confirmed',
                'auditor_id': self.env.user.id,
            })
            if record.total_score < 70 and record.staff_id:
                self.env['mail.activity'].create({
                    'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                    'summary': f'Cần cải thiện tác phong cuộc họp: {record.name} ({record.total_score:.0f}/100)',
                    'note': record.ai_summary or f'Buổi họp {record.meeting_title} chưa đạt chuẩn tác phong (chỉ đạt {record.total_score:.0f} điểm). Vui lòng lưu ý mặc đúng đồng phục polo đỏ và đeo thẻ nhân viên SGT.',
                    'user_id': record.staff_id.id,
                    'res_id': record.id,
                    'res_model_id': self.env['ir.model']._get_id('sgt.meeting.audit'),
                    'date_deadline': fields.Date.today(),
                })

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_ai_auto_score(self):
        """
        AI Vision Engine: Chấm điểm tự động tích hợp OCR và OpenCV thị giác máy tính:
        - RULE: Nhận diện hình ảnh trước, sau đó đối chiếu hệ thống chọn đúng nhân viên.
        - Tên có thể xào qua xào lại (hoán vị tự do như 'Trương Trân' <-> 'Trân Trương').
        - HỖ TRỢ QUÉT 1 HOẶC NHIỀU NHÂN VIÊN:
          * Nếu phát hiện 1 nhân viên: Cắt ô video & chấm điểm cho nhân viên đó.
          * Nếu phát hiện nhiều nhân viên: Chấm điểm độc lập cho tất cả nhân sự tham gia,
            đồng thời đồng bộ bảng người tham gia và tự động tạo/cập nhật phiếu tương ứng.
        """
        for record in self:
            if not record.line_ids:
                record._init_default_criteria_lines()

            # =========================================================================
            # BƯỚC 1: RULE NHẬN DIỆN HÌNH ẢNH TRƯỚC -> ĐỐI CHIẾU HỆ THỐNG CHỌN ĐÚNG NHÂN VIÊN
            # (Hỗ trợ quét 1 hoặc nhiều nhân viên, quét qua toàn bộ timeline video)
            # =========================================================================
            preferred_id = record.employee_id.id if record.employee_id else None
            # Khử trùng lặp danh sách nhân sự công ty theo họ tên chuẩn hóa
            seen_names = {}
            for emp in self.env['hr.employee'].search([('active', '=', True)]):
                norm = vision_engine.remove_accents(emp.name).strip().lower()
                if not norm:
                    continue
                if norm not in seen_names or emp.id == preferred_id:
                    seen_names[norm] = {
                        'id': emp.id,
                        'name': emp.name,
                        'user_id': emp.user_id.id if emp.user_id else False,
                    }
            employees_data = list(seen_names.values())

            # BƯỚC 1: QUÉT HÌNH ẢNH SNAPSHOT HIỆN CÓ TRÊN PHIẾU (NẾU CÓ)
            snapshot_matches = []
            snapshot_crop_res = None
            if record.snapshot_image:
                try:
                    snap_bytes = base64.b64decode(record.snapshot_image)
                    snapshot_crop_res = vision_engine.scan_and_match_sgt_employees(
                        snap_bytes,
                        employee_candidates=employees_data,
                        preferred_emp_id=preferred_id,
                    )
                    snapshot_matches = snapshot_crop_res.get('all_matches', [])
                except Exception as ex:
                    _logger.warning("Lỗi quét snapshot_image có sẵn: %s", str(ex))

            # BƯỚC 2: QUÉT TIMELINE VIDEO (NẾU CÓ VIDEO_URL)
            video_matches = []
            video_crop_res = None
            timeline_logs = []
            if record.video_url:
                try:
                    video_crop_res = vision_engine.scan_video_across_timeline(
                        record.video_url,
                        employee_candidates=employees_data,
                        preferred_emp_id=preferred_id,
                    )
                    video_matches = video_crop_res.get('all_matches', [])
                    timeline_logs = video_crop_res.get('timeline_logs', [])
                    if video_crop_res.get('snapshot_bytes') and not record.snapshot_image:
                        record.snapshot_image = base64.b64encode(video_crop_res['snapshot_bytes'])
                except Exception as ex:
                    _logger.warning("Lỗi quét video timeline: %s", str(ex))
                    timeline_logs.append(f"Quét video: {str(ex)}")

            # BƯỚC 3: HỢP NHẤT DỮ LIỆU TỪ SNAPSHOT & VIDEO TIMELINE
            # Nguyên tắc cốt lõi: Nếu snapshot hiển thị nhân viên bật cam, giữ nguyên trạng thái bật cam!
            merged_by_name = {}
            for sm in snapshot_matches:
                norm_name = vision_engine.remove_accents(sm.get('employee_name', '')).strip().lower()
                sm['is_camera_on'] = sm.get('has_face', False)
                sm['timestamp_str'] = "Ảnh chụp bằng chứng"
                merged_by_name[norm_name] = sm

            for vm in video_matches:
                norm_name = vision_engine.remove_accents(vm.get('employee_name', '')).strip().lower()
                if norm_name in merged_by_name:
                    if vm.get('is_camera_on'):
                        merged_by_name[norm_name]['is_camera_on'] = True
                        merged_by_name[norm_name]['has_face'] = True
                        if vm.get('cropped_bytes'):
                            prev_box = merged_by_name[norm_name].get('tile_box')
                            vm_box = vm.get('tile_box')
                            if not prev_box or not merged_by_name[norm_name].get('cropped_bytes') or (vm_box and (vm_box[2] * vm_box[3]) > (prev_box[2] * prev_box[3])):
                                merged_by_name[norm_name]['cropped_bytes'] = vm['cropped_bytes']
                                merged_by_name[norm_name]['tile_box'] = vm_box
                                merged_by_name[norm_name]['timestamp_str'] = vm.get('timestamp_str')
                else:
                    merged_by_name[norm_name] = vm

            all_m = list(merged_by_name.values())
            all_m.sort(key=lambda m: (not m.get('is_camera_on', False), m.get('tile_box', (0,))[0]))

            if not all_m:
                reason_msg = "Không tìm thấy nhân viên SaigonTrade nào trong video hoặc ảnh chụp bằng chứng."
                if video_crop_res and video_crop_res.get('crop_reason'):
                    reason_msg = video_crop_res['crop_reason']
                elif snapshot_crop_res and snapshot_crop_res.get('crop_reason'):
                    reason_msg = snapshot_crop_res['crop_reason']
                record.participant_ids.unlink()
                record.write({
                    'has_human_subject': False,
                    'detected_faces_count': 0,
                    'is_staff_identified': False,
                    'identification_method': 'none',
                    'cropped_subject_image': False,
                    'cropped_box_info': False,
                    'total_score': 0.0,
                    'grade': 'violation',
                    'subject_crop_reason': reason_msg,
                    'identification_detail': reason_msg,
                    'ai_summary': f"KHÔNG TÌM THẤY NHÂN SỰ SAIGONTRADE:\n• Chi tiết: {reason_msg}",
                    'state': 'scoring',
                })
                for line in record.line_ids:
                    line.write({
                        'is_passed': False,
                        'score': 0.0,
                        'notes': reason_msg,
                    })
                record._compute_total_score()
                continue

            # =========================================================================
            # BƯỚC 4: ĐỒNG BỘ DANH SÁCH TẤT CẢ NHÂN SỰ THAM GIA (TAB 2: NGƯỜI THAM GIA)
            # =========================================================================
            record.participant_ids.unlink()
            participants_data = []
            for m in all_m:
                m_has_cam = m.get('is_camera_on', False)
                if m_has_cam and m.get('cropped_bytes'):
                    m_analysis = vision_engine.analyze_subject_cropped_image(m['cropped_bytes'])
                    p_score = m_analysis.get('total_score', 0.0)
                    p_grade = 'excellent' if p_score >= 100 else ('pass' if p_score >= 75 else ('warning' if p_score >= 50 else 'violation'))
                    has_polo = m_analysis.get('wearing_red_shirt', False)
                    has_badge = m_analysis.get('wearing_lanyard', False)
                    has_logo = m_analysis.get('has_sgt_logo', False)
                    has_bg = m_analysis.get('has_sgt_background', False)
                    notes_str = f"Polo: {'Đạt' if has_polo else 'Chưa'} | Thẻ: {'Đạt' if has_badge else 'Chưa'} | Logo: {'Đạt' if has_logo else 'Chưa'} | BG: {'Đạt' if has_bg else 'Chưa'}"
                else:
                    m_analysis = None
                    p_score = 0.0
                    p_grade = 'violation'
                    has_polo = False
                    has_badge = False
                    has_logo = False
                    has_bg = False
                    notes_str = "Vi phạm tác phong: Nhân viên có mặt trong meeting nhưng không bật camera trong suốt cuộc họp."

                part = self.env['sgt.meeting.participant'].create({
                    'audit_id': record.id,
                    'employee_id': m['employee_id'],
                    'staff_id': m.get('user_id'),
                    'matched_name': m.get('matched_text'),
                    'cropped_image': base64.b64encode(m['cropped_bytes']) if (m_has_cam and m.get('cropped_bytes')) else False,
                    'cropped_box_info': f"X: {m['tile_box'][0]}, Y: {m['tile_box'][1]} | Rộng: {m['tile_box'][2]}px, Cao: {m['tile_box'][3]}px" if (m_has_cam and m.get('tile_box')) else "Không bật camera",
                    'camera_time': m.get('timestamp_str', 'Đầu video') if m_has_cam else "Không bật cam",
                    'total_score': p_score,
                    'grade': p_grade,
                    'has_polo': has_polo,
                    'has_badge': has_badge,
                    'has_logo': has_logo,
                    'has_background': has_bg,
                    'notes': notes_str,
                })
                participants_data.append((m, m_analysis, part))

            # Chọn nhân sự chính cho phiếu này
            primary_m = None
            if preferred_id:
                for m in all_m:
                    if m['employee_id'] == preferred_id:
                        primary_m = m
                        break
            if not primary_m:
                for m in all_m:
                    if m.get('is_camera_on'):
                        primary_m = m
                        break
            if not primary_m and all_m:
                primary_m = all_m[0]

            matched_emp = self.env['hr.employee'].browse(primary_m['employee_id'])
            record.employee_id = matched_emp.id
            if matched_emp.user_id:
                record.staff_id = matched_emp.user_id.id

            cropped_bytes = primary_m.get('cropped_bytes') if primary_m.get('is_camera_on') else None
            box = primary_m.get('tile_box')
            box_info = "Khung hình cận cảnh đơn" if primary_m.get('is_already_closeup') else (
                f"X: {box[0]}, Y: {box[1]} | Rộng: {box[2]}px, Cao: {box[3]}px" if (box and primary_m.get('is_camera_on')) else ""
            )

            # Ghép ảnh nếu có nhiều nhân sự bật cam
            active_m = [m for m in all_m if m.get('is_camera_on') and m.get('cropped_bytes')]
            if len(active_m) > 1:
                stitched_bytes = vision_engine.stitch_subject_images([m['cropped_bytes'] for m in active_m])
                saved_cropped = base64.b64encode(stitched_bytes) if stitched_bytes else (base64.b64encode(active_m[0]['cropped_bytes']) if active_m else False)
                box_info = f"Đa nhân sự ({len(active_m)} người bật cam): " + ", ".join(m['employee_name'] for m in active_m)
            elif active_m:
                saved_cropped = base64.b64encode(active_m[0]['cropped_bytes'])
                tbox = active_m[0].get('tile_box')
                box_info = f"X: {tbox[0]}, Y: {tbox[1]} | Rộng: {tbox[2]}px, Cao: {tbox[3]}px" if tbox else "Ô video chủ thể"
            else:
                saved_cropped = False
                box_info = False

            if len(all_m) == 1:
                time_badge = f" [{primary_m.get('timestamp_str', 'Đầu video')}]"
                detail = f"Quét timeline: Nhận diện '{primary_m.get('matched_text')}' -> Nhân viên '{record.employee_id.name}'{time_badge}"
            else:
                detail = f"Quét timeline đa nhân sự ({len(all_m)} người): " + ", ".join(f"{m['employee_name']} ({m.get('timestamp_str', 'Đầu video')})" for m in all_m)

            primary_has_cam = primary_m.get('is_camera_on', False)

            timeline_summary = ""
            if timeline_logs:
                timeline_summary = "LỊCH TRÌNH QUÉT TIMELINE VIDEO (TEMPORAL SCANNING):\n" + "\n".join(f"• {log}" for log in timeline_logs) + "\n\n"

            crop_reason_text = (video_crop_res and video_crop_res.get('crop_reason')) or (snapshot_crop_res and snapshot_crop_res.get('crop_reason')) or "Đã xác thực chủ thể cuộc họp."

            if primary_has_cam and cropped_bytes:
                # =====================================================================
                # BƯỚC 3A: ĐÁNH GIÁ 4 TIÊU CHÍ KHI NHÂN VIÊN CHÍNH ĐÃ BẬT CAMERA
                # =====================================================================
                primary_analysis = None
                for m, m_analysis, _part_rec in participants_data:
                    if m['employee_id'] == primary_m['employee_id']:
                        primary_analysis = m_analysis
                        break
                if not primary_analysis:
                    primary_analysis = vision_engine.analyze_subject_cropped_image(cropped_bytes)

                scores_map = primary_analysis.get('scores', {})
                for line in record.line_ids:
                    code = line.criteria_code
                    if code in scores_map:
                        item = scores_map[code]
                        line.write({
                            'is_passed': item['is_passed'],
                            'score': item['score'],
                            'notes': item['notes'],
                        })

                record.write({
                    'has_human_subject': True,
                    'detected_faces_count': len(active_m),
                    'is_staff_identified': True,
                    'cropped_subject_image': saved_cropped,
                    'cropped_box_info': box_info,
                    'subject_crop_reason': crop_reason_text,
                    'identification_method': 'name',
                    'identification_detail': detail,
                    'ai_summary': timeline_summary + primary_analysis.get('ai_summary', ''),
                    'state': 'scoring',
                })
                record._compute_total_score()

            else:
                # =====================================================================
                # BƯỚC 3B: NHÂN VIÊN CHÍNH KHÔNG BẬT CAMERA (VI PHẠM TÁC PHONG: 0 ĐIỂM)
                # =====================================================================
                reason_msg = f"Không bật cam: Nhân viên {primary_m['employee_name']} không bật camera trong suốt cuộc họp."
                record.write({
                    'has_human_subject': bool(active_m),
                    'detected_faces_count': len(active_m),
                    'is_staff_identified': True,
                    'cropped_subject_image': saved_cropped,
                    'cropped_box_info': box_info,
                    'subject_crop_reason': reason_msg,
                    'identification_method': 'name',
                    'identification_detail': f"Không bật cam: {detail}",
                    'total_score': 0.0,
                    'grade': 'violation',
                    'ai_summary': (
                        f"CẢNH BÁO VI PHẠM TÁC PHONG CUỘC HỌP:\n"
                        f"• Tình trạng: KHÔNG BẬT CAM (CAMERA TẮT)\n"
                        f"• Nhân sự: {primary_m['employee_name']}\n"
                        f"• Chi tiết: {reason_msg}\n"
                        f"• Đánh giá: Vi phạm quy định tác phong cuộc họp B2B (bắt buộc bật camera làm việc với đối tác/khách hàng).\n\n"
                        f"{timeline_summary}"
                        f"KẾT QUẢ ĐÁNH GIÁ TÁC PHONG TỪ AI:\n"
                        f"- Tổng điểm: 0/100 điểm (Vi phạm tác phong nghiêm trọng).\n"
                        f"- Đồng phục: 0đ (Không bật cam để kiểm tra)\n"
                        f"- Thẻ đeo: 0đ (Không bật cam để kiểm tra)\n"
                        f"- Logo SaigonTrade: 0đ (Không bật cam để kiểm tra)\n"
                        f"- Virtual Background: 0đ (Không bật cam để kiểm tra)\n"
                    ),
                    'state': 'scoring',
                })
                for line in record.line_ids:
                    line.write({
                        'is_passed': False,
                        'score': 0.0,
                        'notes': f"Chưa đạt: {primary_m['employee_name']} không bật camera trong cuộc họp.",
                    })
                record._compute_total_score()

            # =========================================================================
            # BƯỚC 4: NẾU QUÉT ĐƯỢC NHIỀU NHÂN VIÊN -> TỰ ĐỘNG ĐỒNG BỘ PHIẾU RIÊNG CHO ĐỒNG NGHIỆP
            # =========================================================================
            if len(all_m) > 1 and record.video_url:
                for m_other, a_other, _part_rec in participants_data:
                    if m_other['employee_id'] == record.employee_id.id:
                        continue
                    sibling = self.search([
                        ('video_url', '=', record.video_url),
                        ('employee_id', '=', m_other['employee_id']),
                        ('id', '!=', record.id),
                    ], limit=1)
                    if not sibling:
                        sibling = self.create({
                            'meeting_title': f"{record.meeting_title} ({m_other['employee_name']})",
                            'video_url': record.video_url,
                            'employee_id': m_other['employee_id'],
                            'staff_id': m_other.get('user_id') or record.staff_id.id,
                            'partner_id': record.partner_id.id if record.partner_id else False,
                            'lead_id': record.lead_id.id if record.lead_id else False,
                            'snapshot_image': record.snapshot_image,
                            'cropped_subject_image': base64.b64encode(m_other['cropped_bytes']) if (m_other.get('is_camera_on') and m_other.get('cropped_bytes')) else False,
                            'cropped_box_info': f"X: {m_other['tile_box'][0]}, Y: {m_other['tile_box'][1]} | Rộng: {m_other['tile_box'][2]}px, Cao: {m_other['tile_box'][3]}px" if (m_other.get('is_camera_on') and m_other.get('tile_box')) else "Không bật camera",
                            'has_human_subject': m_other.get('is_camera_on', False),
                            'detected_faces_count': len(active_m),
                            'is_staff_identified': True,
                            'identification_method': 'name',
                            'identification_detail': f"Quét đa nhân sự cùng buổi họp với {record.employee_id.name}",
                            'state': 'scoring',
                        })
                    else:
                        sibling.write({
                            'cropped_subject_image': base64.b64encode(m_other['cropped_bytes']) if (m_other.get('is_camera_on') and m_other.get('cropped_bytes')) else False,
                            'cropped_box_info': f"X: {m_other['tile_box'][0]}, Y: {m_other['tile_box'][1]} | Rộng: {m_other['tile_box'][2]}px, Cao: {m_other['tile_box'][3]}px" if (m_other.get('is_camera_on') and m_other.get('tile_box')) else "Không bật camera",
                            'has_human_subject': m_other.get('is_camera_on', False),
                            'is_staff_identified': True,
                            'state': 'scoring',
                        })
                    if not sibling.line_ids:
                        sibling._init_default_criteria_lines()
                    if a_other:
                        s_scores = a_other.get('scores', {})
                        for sline in sibling.line_ids:
                            if sline.criteria_code in s_scores:
                                sline.write({
                                    'is_passed': s_scores[sline.criteria_code]['is_passed'],
                                    'score': s_scores[sline.criteria_code]['score'],
                                    'notes': s_scores[sline.criteria_code]['notes'],
                                })
                        sibling._compute_total_score()
                        sibling.write({'ai_summary': a_other.get('ai_summary', '')})
                    else:
                        for sline in sibling.line_ids:
                            sline.write({
                                'is_passed': False,
                                'score': 0.0,
                                'notes': f"Chưa đạt: {m_other['employee_name']} không bật camera trong cuộc họp.",
                            })
                        sibling._compute_total_score()
                        sibling.write({
                            'total_score': 0.0,
                            'grade': 'violation',
                            'ai_summary': f"CẢNH BÁO VI PHẠM TÁC PHONG CUỘC HỌP:\n• Tình trạng: KHÔNG BẬT CAM\n• Nhân sự: {m_other['employee_name']}\n• Xếp loại: Vi phạm tác phong (0 điểm)",
                        })

        return True

    @staticmethod
    def _extract_youtube_id(url):
        if not url:
            return False
        patterns = [
            r'youtu\.be\/([a-zA-Z0-9_-]+)',
            r'youtube\.com\/watch\?v=([a-zA-Z0-9_-]+)',
            r'youtube\.com\/embed\/([a-zA-Z0-9_-]+)',
            r'youtube\.com\/v\/([a-zA-Z0-9_-]+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return False
