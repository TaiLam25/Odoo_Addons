from datetime import timedelta
import logging

from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError
from markupsafe import Markup

_logger = logging.getLogger(__name__)



class CrmLead(models.Model):
    _inherit = 'crm.lead'

    recycle_lost_date = fields.Datetime(
        string='Thời điểm vào Mark Lost',
        copy=False,
        help='Thời điểm deal được Mark Lost với lý do Đủ dữ liệu',
    )
    recycle_seconds_count = fields.Integer(
        string='Số giây trong Lost',
        compute='_compute_recycle_time',
        help='Số giây đã trôi qua kể từ khi deal được đưa vào Mark Lost',
    )
    recycle_time_display = fields.Char(
        string='Thời gian đếm',
        compute='_compute_recycle_time',
        help='Chuỗi hiển thị thời gian đã trôi qua và thời gian còn lại',
    )
    recycle_lost_elapsed_str = fields.Char(
        string='Thời gian từ lúc vô Lost',
        compute='_compute_recycle_time',
        help='Thời gian đã trôi qua kể từ khi deal được đưa vào Mark Lost (giây hoặc ngày)',
    )
    stage_before_lost_id = fields.Many2one(
        'crm.stage',
        string='Stage trước khi Lost',
        readonly=True,
        copy=False,
        help='Công đoạn của Deal trước khi được đưa vào Mark Lost.',
    )
    is_recycle_ready = fields.Boolean(
        string='Đã đủ thời gian tái sinh',
        compute='_compute_recycle_time',
        help='Đánh dấu deal đã vượt qua ngưỡng thời gian quy định',
    )

    @api.model
    def _get_recycle_config(self):
        """Lấy cấu hình thời gian tái sinh từ Settings (CRM Lost Recycle):
        - unit: 'seconds', 'minutes' hoặc 'days' (mặc định 'seconds' để test)
        - value: số lượng (mặc định 28)
        - seconds: tổng số giây quy đổi
        """
        get_param = self.env['ir.config_parameter'].sudo().get_param
        unit = get_param('sgt_crm_lost_recycle.recycle_unit', 'seconds')
        try:
            val = int(get_param('sgt_crm_lost_recycle.recycle_value', 28))
        except (ValueError, TypeError):
            val = 28
        if val <= 0:
            val = 28

        if unit == 'seconds':
            total_seconds = val
            unit_label = 's'
        elif unit == 'minutes':
            total_seconds = val * 60
            unit_label = 'm'
        else:
            unit = 'days'
            total_seconds = val * 86400
            unit_label = ' ngày'

        return {
            'unit': unit,
            'value': val,
            'seconds': total_seconds,
            'unit_label': unit_label,
        }

    @api.depends('recycle_lost_date', 'date_closed', 'active', 'won_status', 'lost_reason_id')
    def _compute_recycle_time(self):
        config = self._get_recycle_config()
        unit = config['unit']
        recycle_val = config['value']
        recycle_sec = config['seconds']
        unit_label = config['unit_label']

        now = fields.Datetime.now()
        for lead in self:
            lost_dt = lead.recycle_lost_date or lead.date_closed or (not lead.active and lead.write_date)
            if not lead.active and lead.won_status == 'lost' and lost_dt and lead._is_recycle_eligible():
                elapsed_sec = max(0, int((now - lost_dt).total_seconds()))
                lead.recycle_seconds_count = elapsed_sec

                if unit == 'seconds':
                    elapsed_disp = elapsed_sec
                    lead.recycle_lost_elapsed_str = f"{elapsed_sec}s"
                elif unit == 'minutes':
                    elapsed_disp = elapsed_sec // 60
                    lead.recycle_lost_elapsed_str = f"{elapsed_disp}m"
                else:
                    elapsed_disp = elapsed_sec // 86400
                    lead.recycle_lost_elapsed_str = f"{elapsed_disp} ngày"

                remaining_disp = max(0, recycle_val - elapsed_disp)
                if elapsed_sec >= recycle_sec:
                    lead.recycle_time_display = f"{elapsed_disp}{unit_label} / {recycle_val}{unit_label} (Đã đủ {recycle_val}{unit_label} - Chờ tái sinh)"
                    lead.is_recycle_ready = True
                else:
                    lead.recycle_time_display = f"{elapsed_disp}{unit_label} / {recycle_val}{unit_label} (Còn {remaining_disp}{unit_label})"
                    lead.is_recycle_ready = False
            else:
                lead.recycle_seconds_count = 0
                lead.recycle_lost_elapsed_str = False
                lead.recycle_time_display = False
                lead.is_recycle_ready = False

    def _is_recycle_eligible(self):
        """Kiểm tra deal có lý do Lost là 'Đủ dữ liệu' hay không"""
        self.ensure_one()
        if not self.lost_reason_id:
            return False
        rec_reason = self.env.ref('sgt_crm_lost_recycle.lost_reason_du_du_lieu', raise_if_not_found=False)
        if rec_reason and self.lost_reason_id.id == rec_reason.id:
            return True
        r_name = (self.lost_reason_id.name or '').strip().lower()
        return ('đủ dữ liệu' in r_name or 'du du lieu' in r_name) and ('không' not in r_name and 'khong' not in r_name)

    def action_set_lost(self, **additional_values):
        reason_id = additional_values.get('lost_reason_id')
        now = fields.Datetime.now()
        is_du_du_lieu = False
        if reason_id:
            reason = self.env['crm.lost.reason'].browse(reason_id)
            rec_reason = self.env.ref('sgt_crm_lost_recycle.lost_reason_du_du_lieu', raise_if_not_found=False)
            if rec_reason and reason.id == rec_reason.id:
                is_du_du_lieu = True
            else:
                r_name = (reason.name or '').strip().lower()
                is_du_du_lieu = ('đủ dữ liệu' in r_name or 'du du lieu' in r_name) and ('không' not in r_name and 'khong' not in r_name)

        if is_du_du_lieu:
            additional_values['recycle_lost_date'] = now

        res = super().action_set_lost(**additional_values)

        subtype_lost = self.env.ref('crm.mt_lead_lost', raise_if_not_found=False)
        for lead in self.with_context(active_test=False):
            if lead._is_recycle_eligible():
                if not lead.recycle_lost_date:
                    lead.recycle_lost_date = now
                if lead.stage_id:
                    lead.stage_before_lost_id = lead.stage_id

                # Ghi chú rõ Stage trước khi Mark Lost vào message Lost trong Chatter
                stage_name = lead.stage_before_lost_id.name or lead.stage_id.name or _('Chưa có stage')
                lost_stage_note = _("<p>Stage trước khi Mark Lost: %s</p>", stage_name)
                if subtype_lost:
                    lost_msgs = self.env['mail.message'].sudo().search([
                        ('model', '=', 'crm.lead'),
                        ('res_id', '=', lead.id),
                        ('subtype_id', '=', subtype_lost.id),
                    ], order='id desc', limit=1)
                    for m in lost_msgs:
                        if 'Stage trước khi Mark Lost' not in (m.body or ''):
                            m.body = Markup((m.body or '') + lost_stage_note)

                _logger.info("Deal [%s] '%s' marked as Lost with 'Đủ dữ liệu' (Stage: %s). Recycle clock started at %s.",
                             lead.id, lead.name, lead.stage_id.name, now)
        return True if res is None else res

    def write(self, vals):
        res = super().write(vals)
        if 'lost_reason_id' in vals or ('active' in vals and not vals['active']):
            now = fields.Datetime.now()
            for lead in self.with_context(active_test=False):
                if not lead.active and lead.won_status == 'lost' and lead._is_recycle_eligible():
                    if not lead.recycle_lost_date:
                        lead.recycle_lost_date = now
                    if lead.stage_id:
                        lead.stage_before_lost_id = lead.stage_id
        return res

    def _find_or_create_recycle_stage(self, old_stage=None):
        """Tìm hoặc tự động tạo stage tiếp nhận deal tái sinh:
        - Định dạng cột cố định: "[Stage trước khi Lost] Lost" (ví dụ: 'New Lost', 'Proposition Lost', 'Qualified Lost').
        - Nếu cột này đã tồn tại: sử dụng cột đã có, KHÔNG tạo mới.
        - Nếu cột này chưa tồn tại (ví dụ người dùng đã xóa đi): tự động tạo cột mới tương ứng.
        """
        Stage = self.env['crm.stage'].sudo()

        # 1. Xác định stage trước khi lost
        if not old_stage:
            old_stage = getattr(self, 'stage_before_lost_id', False) or getattr(self, 'stage_id', False)

        # 2. Xác định tên stage đích dạng "[Stage trước khi lost] Lost"
        if old_stage and old_stage.name:
            base_name = old_stage.name.strip()
            # Tránh lặp đuôi Lost nếu stage cũ vốn đã kết thúc bằng Lost
            if base_name.lower().endswith('lost'):
                target_name = base_name
            else:
                target_name = f"{base_name} Lost"
        else:
            target_name = "New Lost"

        # 3. Tìm kiếm stage đã tồn tại (không phân biệt chữ hoa, chữ thường)
        stage = Stage.search([('name', '=ilike', target_name)], limit=1)

        # 4. Nếu chưa có, tự động tạo mới stage
        if not stage:
            max_seq = max(Stage.search([]).mapped('sequence') or [0])
            vals = {
                'name': target_name,
                'sequence': max_seq + 1,
                'is_won': False,
                'fold': False,
            }
            if old_stage and old_stage.team_ids:
                vals['team_ids'] = [Command.set(old_stage.team_ids.ids)]
            stage = Stage.create(vals)
            _logger.info("Auto-created recycle CRM stage '%s' (id: %s, sequence: %s)", stage.name, stage.id, stage.sequence)

        return stage

    def _find_new_lost_stage(self, old_stage=None):
        """Hàm tương thích ngược gọi đến _find_or_create_recycle_stage"""
        return self._find_or_create_recycle_stage(old_stage)

    def _transfer_chatter_to_new_lead(self, new_lead):
        """Hàm tương thích ngược (không cần dùng nữa vì chuyển sang cập nhật trực tiếp)"""
        pass

    def _execute_recycle(self, is_auto=True):
        """Thực hiện tái sinh deal trực tiếp:
        - Giữ nguyên ID gốc, bảo tồn toàn bộ báo giá, đơn hàng, hoạt động, lịch hẹn.
        - Cập nhật stage_id sang cột đích '<Stage trước khi Lost> Lost' (tự tạo nếu chưa có, dùng lại nếu đã có).
        - Kích hoạt lại deal (active=True, won_status='pending', probability=10.0, lost_reason_id=False).
        - Ghi log Chatter với tracking chuẩn Odoo.
        """
        self.ensure_one()
        old_stage = self.stage_before_lost_id or self.stage_id
        target_stage = self._find_or_create_recycle_stage(old_stage)
        if not target_stage:
            return False

        old_id = self.id
        old_stage_name = old_stage.name if old_stage else _('Chưa có stage')
        old_lost_reason = self.lost_reason_id
        elapsed_str = self.recycle_lost_elapsed_str
        config = self._get_recycle_config()
        now = fields.Datetime.now()

        # 1. Đảm bảo message 'Opportunity lost' có ghi chú Stage trước khi Lost
        subtype_lost = self.env.ref('crm.mt_lead_lost', raise_if_not_found=False)
        subtype_stage = self.env.ref('crm.mt_lead_stage', raise_if_not_found=False)
        Tracking = self.env['mail.tracking.value']
        fields_get = self.fields_get(['won_status', 'lost_reason_id', 'active', 'stage_id'])

        lost_stage_note = _("<p>Stage trước khi Mark Lost: %s</p>", old_stage_name)
        if subtype_lost:
            lost_msgs = self.env['mail.message'].sudo().search([
                ('model', '=', 'crm.lead'),
                ('res_id', '=', self.id),
                ('subtype_id', '=', subtype_lost.id),
            ], order='id desc', limit=1)
            for m in lost_msgs:
                if 'Stage trước khi Mark Lost' not in (m.body or ''):
                    m.body = Markup((m.body or '') + lost_stage_note)

        # 2. Cập nhật trực tiếp deal hiện tại (không copy, không unlink)
        vals = {
            'stage_id': target_stage.id,
            'stage_before_lost_id': old_stage.id if old_stage else False,
            'active': True,
            'won_status': 'pending',
            'probability': 10.0,
            'lost_reason_id': False,
            'recycle_lost_date': False,
            'date_closed': False,
            'date_last_stage_update': now,
        }
        self.write(vals)

        # 3. Reset create_date về thời điểm tái sinh để tuổi deal reset về 0, chuyển màu xanh (green) và tăng giá trị từ mốc này
        self.env.cr.execute("UPDATE crm_lead SET create_date = %s, date_last_stage_update = %s WHERE id = %s", (now, now, self.id))
        self.invalidate_recordset(['create_date', 'date_last_stage_update'])

        # 4. Tính toán lại ngay lập tức tuổi và màu sắc (gearea_crm_stage_age)
        if hasattr(self, '_compute_age_state'):
            self._compute_age_state()
            fnames = [f for f in ['age_days_in_stage', 'age_state', 'age_sort', 'age_total_days', 'age_unit', 'age_display'] if f in self._fields]
            if fnames:
                self.flush_recordset(fnames)

        # 3. Tạo message 'Stage changed' cho tiến trình tái sinh với tracking values chuẩn Odoo
        recycle_tracks = [
            Command.create(Tracking._create_tracking_values(old_stage, target_stage, 'stage_id', fields_get['stage_id'], self)),
            Command.create(Tracking._create_tracking_values('lost', 'pending', 'won_status', fields_get['won_status'], self)),
            Command.create(Tracking._create_tracking_values(old_lost_reason, False, 'lost_reason_id', fields_get['lost_reason_id'], self)),
            Command.create(Tracking._create_tracking_values(False, True, 'active', fields_get['active'], self)),
        ]

        if is_auto:
            time_str = elapsed_str or f"{config['value']}{config['unit_label']}"
            body = _("Deal được hệ thống tự động tái sinh sang stage '%s' sau %s lưu trong Mark Lost (Đủ dữ liệu). Stage trước khi Lost: %s.",
                     target_stage.name, time_str, old_stage_name)
        else:
            body = _("Deal được tái sinh thủ công sang stage '%s'. Stage trước khi Lost: %s.",
                     target_stage.name, old_stage_name)

        self.message_post(
            body=body,
            subtype_id=subtype_stage.id if subtype_stage else False,
            tracking_value_ids=recycle_tracks,
        )

        _logger.info("Recycled deal [%s] '%s' into stage '%s' (Stage before lost: %s).",
                     self.id, self.name, target_stage.name, old_stage_name)
        return True

    def action_recycle_now(self):
        """Action thủ công: Tái sinh deal ngay sang cột tiếp nhận"""
        self.ensure_one()
        if not self._is_recycle_eligible():
            raise UserError(_("Deal này không có lý do Mark Lost là 'Đủ dữ liệu'!"))

        success = self._execute_recycle(is_auto=False)
        if not success:
            raise UserError(_("Không thể xác định hoặc tạo stage tiếp nhận deal tái sinh!"))

        return {
            'name': _('Cơ hội tái sinh'),
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'current',
        }

    @api.model
    def _cron_recycle_lost_deals(self, seconds_threshold=None):
        """Quét và tái sinh các deal trong Mark Lost (Đủ dữ liệu) đã đủ thời gian quy định sang stage tiếp nhận"""
        config = self._get_recycle_config()
        if seconds_threshold is None:
            seconds_threshold = config['seconds']

        now = fields.Datetime.now()
        threshold_dt = now - timedelta(seconds=seconds_threshold)

        # Tìm các deal đã Lost có lý do Đủ dữ liệu và đủ ngưỡng thời gian
        lost_leads = self.with_context(active_test=False).search([
            ('active', '=', False),
            ('won_status', '=', 'lost'),
            '|',
            ('recycle_lost_date', '<=', threshold_dt),
            '&',
            ('recycle_lost_date', '=', False),
            ('date_closed', '<=', threshold_dt),
        ])

        eligible_leads = lost_leads.filtered(lambda l: l._is_recycle_eligible())
        _logger.info("Recycle lost deals check: Found %s deals eligible for recycle (>= %s seconds).",
                     len(eligible_leads), seconds_threshold)

        recycled_count = 0
        for lead in eligible_leads:
            try:
                with self.env.cr.savepoint():
                    if lead._execute_recycle(is_auto=True):
                        recycled_count += 1
            except Exception as e:
                _logger.error("Failed to recycle lost lead [%s]: %s", lead.id, str(e))

        if recycled_count:
            _logger.info("Successfully recycled %s leads.", recycled_count)
        return True

    @api.model
    def web_read_group(self, *args, **kwargs):
        """Tự động kiểm tra và tái sinh các deal đủ điều kiện khi mở Kanban view"""
        try:
            with self.env.cr.savepoint():
                self._cron_recycle_lost_deals()
        except Exception as e:
            _logger.warning("Error running auto-recycle in web_read_group: %s", e)
        return super().web_read_group(*args, **kwargs)
