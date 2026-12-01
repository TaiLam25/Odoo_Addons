from datetime import timedelta

from odoo import api, fields, models

PARAM_PREFIX = 'gearea_crm_stage_age.'
DEFAULTS = {'yellow_days': 5, 'red_days': 14, 'grace_minutes': 60}
SORT_ORDER = {'red': 1, 'yellow': 2, 'green': 3, 'done': 9}

# CẤU HÌNH ĐƠN VỊ ĐẾM TUỔI DEAL CRM:
# - TEST: AGE_UNIT = 'minutes' (Quy đổi: 1 ngày đếm tương đương 1 phút để test)
# - CHẠY THẬT: AGE_UNIT = 'days' (Đếm theo số ngày thực tế)
AGE_UNIT = 'minutes'  # 'minutes' hoặc 'days'


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    age_stage_entered_at = fields.Datetime(
        string='Vào stage hiện tại lúc',
        compute='_compute_age_stage_entered_at',
        store=True, copy=False,
        help='Lấy từ lịch sử gearea.crm.stage.history: lần gần nhất deal vào '
             'stage hiện tại (bỏ qua các lần kéo nhầm rồi kéo về trong thời gian ân hạn).',
    )
    age_days_in_stage = fields.Integer(
        string='Số ngày ở stage',
        compute='_compute_age_state', store=True, copy=False,
    )
    age_state = fields.Selection(
        [('green', 'Xanh'), ('yellow', 'Vàng'), ('red', 'Đỏ'), ('done', 'Đã kết thúc')],
        string='Màu tồn đọng',
        compute='_compute_age_state', store=True, copy=False, index=True,
    )
    age_sort = fields.Integer(
        string='Thứ tự màu',
        compute='_compute_age_state', store=True, copy=False,
    )
    age_total_days = fields.Integer(
        string='Số lượng (phút/ngày) từ lúc tạo',
        compute='_compute_age_state', store=True, copy=False,
    )
    age_unit = fields.Char(
        string='Đơn vị tính tuổi deal',
        compute='_compute_age_state', store=True, copy=False,
    )
    age_display = fields.Char(
        string='Tuổi hiển thị',
        compute='_compute_age_state', store=True, copy=False,
    )
    age_won_at = fields.Datetime(
        string='Thời điểm Won',
        compute='_compute_age_won', store=True, copy=False,
    )
    age_won_hours = fields.Float(
        string='Thời gian từ tạo đến Won (giờ)',
        compute='_compute_age_won', store=True, copy=False,
        aggregator='avg',
    )
    age_won_label = fields.Char(
        string='Thời gian đến Won',
        compute='_compute_age_won', store=True, copy=False,
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def _age_unit(self):
        val = self.env['ir.config_parameter'].sudo().get_param(PARAM_PREFIX + 'unit')
        return val or AGE_UNIT

    @api.model
    def _age_param(self, key):
        value = self.env['ir.config_parameter'].sudo().get_param(PARAM_PREFIX + key)
        try:
            return int(value)
        except (TypeError, ValueError):
            return DEFAULTS[key]

    def _age_is_closed(self):
        self.ensure_one()
        return (
            not self.active
            or self.won_status in ('won', 'lost')
            or bool(self.stage_id.is_won)
            or bool(getattr(self.stage_id, 'is_lost', False))
        )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends(
        'stage_id',
        'date_last_stage_update',
        'gearea_history_ids.stage_to_id',
        'gearea_history_ids.changed_at',
    )
    def _compute_age_stage_entered_at(self):
        grace = timedelta(minutes=self._age_param('grace_minutes'))
        for lead in self:
            fallback = lead.date_last_stage_update or lead.create_date
            if not lead.stage_id:
                lead.age_stage_entered_at = fallback
                continue

            history = lead.sudo().gearea_history_ids.filtered('changed_at').sorted(
                key=lambda h: (h.changed_at, h.id))
            seq = [(h.stage_to_id.id, h.changed_at) for h in history]
            current = lead.stage_id.id

            idx = max((i for i, (stage, _dt) in enumerate(seq) if stage == current), default=None)
            if idx is None:
                lead.age_stage_entered_at = fallback
                continue

            # Kéo nhầm: A -> B -> A trong thời gian ân hạn thì coi như chưa rời A
            while (
                idx >= 2
                and seq[idx - 2][0] == current
                and seq[idx][1] - seq[idx - 1][1] < grace
            ):
                idx -= 2
            entered = seq[idx][1]

            # Lịch sử chưa kịp ghi lần chuyển mới nhất -> dùng mốc của CRM chuẩn
            last_logged = seq[-1][1]
            if lead.date_last_stage_update and lead.date_last_stage_update > last_logged + timedelta(seconds=5):
                entered = lead.date_last_stage_update

            lead.age_stage_entered_at = entered

    @api.depends('create_date', 'stage_id', 'stage_id.is_won', 'stage_id.is_lost', 'active', 'won_status')
    def _compute_age_state(self):
        yellow = self._age_param('yellow_days')
        red = self._age_param('red_days')
        unit = self._age_unit()
        now = fields.Datetime.now()
        for lead in self:
            created = lead.create_date or now
            if unit == 'minutes':
                elapsed = max(0, int((now - created).total_seconds() // 60))
                display = f"{elapsed}m"
            else:
                elapsed = max(0, (now - created).days)
                display = f"{elapsed}d"

            lead.age_total_days = elapsed
            lead.age_days_in_stage = elapsed
            lead.age_unit = unit
            lead.age_display = display

            if lead._age_is_closed():
                lead.age_state = 'done'
                lead.age_sort = SORT_ORDER['done']
                continue

            if elapsed >= red:
                state = 'red'
            elif elapsed >= yellow:
                state = 'yellow'
            else:
                state = 'green'
            lead.age_state = state
            lead.age_sort = SORT_ORDER[state]

    @api.depends(
        'stage_id', 'stage_id.is_won', 'won_status', 'date_closed', 'create_date',
        'gearea_history_ids.stage_to_id', 'gearea_history_ids.changed_at',
    )
    def _compute_age_won(self):
        for lead in self:
            is_won = lead.stage_id.is_won or lead.won_status == 'won'
            if not is_won or not lead.create_date:
                lead.age_won_at = False
                lead.age_won_hours = 0.0
                lead.age_won_label = False
                continue

            won_entries = lead.sudo().gearea_history_ids.filtered(
                lambda h: h.changed_at and h.stage_to_id.is_won)
            if won_entries:
                won_at = max(won_entries.mapped('changed_at'))
            else:
                won_at = lead.date_closed or lead.date_last_stage_update or fields.Datetime.now()

            seconds = max(0, (won_at - lead.create_date).total_seconds())
            hours = int(seconds // 3600)
            days, rem_hours = divmod(hours, 24)
            if hours < 1:
                label = '< 1h'
            elif days == 0:
                label = f'{hours}h'
            else:
                label = f'{days}d {rem_hours}h'

            lead.age_won_at = won_at
            lead.age_won_hours = round(seconds / 3600, 2)
            lead.age_won_label = label

    # ------------------------------------------------------------------
    # Cron: số ngày tăng theo thời gian nên phải tính lại định kỳ
    # ------------------------------------------------------------------
    @api.model
    def _cron_refresh_stage_age(self, batch_size=2000):
        leads = self.search([('age_state', '!=', 'done')])
        for start in range(0, len(leads), batch_size):
            batch = leads[start:start + batch_size]
            batch._compute_age_state()
            fnames = ['age_days_in_stage', 'age_state', 'age_sort', 'age_total_days', 'age_unit', 'age_display']
            batch.flush_recordset(fnames)
        return True

    # ------------------------------------------------------------------
    # Cập nhật thời gian thực khi người dùng mở hoặc làm mới Pipeline/Kanban
    # ------------------------------------------------------------------
    @api.model
    def web_search_read(self, domain=None, specification=None, offset=0, limit=None, order=None, count_limit=None):
        self._refresh_realtime_age()
        return super().web_search_read(
            domain=domain, specification=specification, offset=offset,
            limit=limit, order=order, count_limit=count_limit,
        )

    @api.model
    def web_read_group(self, *args, **kwargs):
        self._refresh_realtime_age()
        return super().web_read_group(*args, **kwargs)

    @api.model
    def _refresh_realtime_age(self):
        """Tự động cập nhật lại phút/ngày và màu sắc ngay khi tải dữ liệu Kanban/Form"""
        try:
            with self.env.cr.savepoint():
                open_leads = self.search([('age_state', '!=', 'done')])
                if open_leads:
                    open_leads._compute_age_state()
                    fnames = ['age_days_in_stage', 'age_state', 'age_sort', 'age_total_days', 'age_unit', 'age_display']
                    open_leads.flush_recordset(fnames)
        except Exception:
            pass

