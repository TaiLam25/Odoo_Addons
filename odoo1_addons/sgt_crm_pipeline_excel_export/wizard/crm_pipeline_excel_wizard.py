# -*- coding: utf-8 -*-
import base64
import io
import os
from datetime import datetime
from odoo import api, fields, models, _
from odoo.exceptions import UserError
import xlsxwriter


class CrmPipelineExcelWizard(models.TransientModel):
    _name = 'crm.pipeline.excel.wizard'
    _description = 'Wizard Xuất Pipeline Bán Hàng CRM Ra Excel (XLSX)'

    name = fields.Char(string='Tên báo cáo', default='Báo Cáo Pipeline Bán Hàng SaigonTrade')
    
    # 1. Bộ lọc thời gian
    date_filter_type = fields.Selection([
        ('create_date', 'Ngày Tạo Cơ Hội (Create Date)'),
        ('date_deadline', 'Ngày Dự Kiến Đóng (Expected Close Date)'),
    ], string='Tiêu chí lọc thời gian', default='create_date', required=True)

    date_from = fields.Date(string='Từ ngày')
    date_to = fields.Date(string='Đến ngày')

    # 2. Bộ lọc phân khúc CRM
    team_ids = fields.Many2many(
        'crm.team',
        'crm_pipeline_wizard_team_rel',
        'wizard_id', 'team_id',
        string='Đội ngũ bán hàng (Sales Teams)'
    )
    user_ids = fields.Many2many(
        'res.users',
        'crm_pipeline_wizard_user_rel',
        'wizard_id', 'user_id',
        string='Nhân viên phụ trách (Salespersons)',
        domain="[('share', '=', False)]"
    )
    stage_ids = fields.Many2many(
        'crm.stage',
        'crm_pipeline_wizard_stage_rel',
        'wizard_id', 'stage_id',
        string='Giai đoạn cơ hội (Stages)'
    )
    source_ids = fields.Many2many(
        'utm.source',
        'crm_pipeline_wizard_source_rel',
        'wizard_id', 'source_id',
        string='Nguồn cơ hội (Lead Sources)'
    )

    # 3. Tùy chọn nâng cao
    include_won = fields.Boolean(string='Bao gồm cơ hội Đã thắng (Won)', default=True)
    include_lost = fields.Boolean(string='Bao gồm cơ hội Thất bại (Lost)', default=False)
    include_chart = fields.Boolean(string='Tạo biểu đồ trực quan trong Excel (Charts)', default=True)
    brand_style = fields.Selection([
        ('sgt_red', 'SaigonTrade Classic Red (#C0392B)'),
        ('corporate_navy', 'Corporate Navy Blue (#1A252F)'),
    ], string='Phong cách màu sắc thương hiệu', default='sgt_red', required=True)

    # 4. Quản lý xuất file
    state = fields.Selection([
        ('choose', 'Chọn điều kiện lọc'),
        ('get', 'Tải file hoàn tất'),
    ], default='choose', string='Trạng thái')

    file_data = fields.Binary(string='Dữ liệu File Excel', readonly=True)
    file_name = fields.Char(string='Tên File', readonly=True)
    total_leads_exported = fields.Integer(string='Tổng số cơ hội xuất', readonly=True)
    total_amount_exported = fields.Float(string='Tổng doanh thu kỳ vọng', readonly=True)

    def _get_domain(self):
        """Xây dựng domain tìm kiếm crm.lead dựa trên các tiêu chí lọc của wizard."""
        domain = []

        # Nếu mở wizard từ một danh sách record được chọn sẵn
        active_ids = self.env.context.get('active_ids')
        active_model = self.env.context.get('active_model')
        if active_model == 'crm.lead' and active_ids:
            return [('id', 'in', active_ids)]

        # Lọc trạng thái Active / Lost / Won
        if self.include_lost:
            # Cho phép cả record active và lost
            domain.append(('active', 'in', [True, False]))
        else:
            domain.append(('active', '=', True))

        if not self.include_won:
            domain.append(('stage_id.is_won', '=', False))

        # Lọc theo thời gian
        if self.date_from:
            domain.append((self.date_filter_type, '>=', self.date_from))
        if self.date_to:
            domain.append((self.date_filter_type, '<=', self.date_to))

        # Lọc theo Team, User, Stage, Source
        if self.team_ids:
            domain.append(('team_id', 'in', self.team_ids.ids))
        if self.user_ids:
            domain.append(('user_id', 'in', self.user_ids.ids))
        if self.stage_ids:
            domain.append(('stage_id', 'in', self.stage_ids.ids))
        if self.source_ids:
            domain.append(('source_id', 'in', self.source_ids.ids))

        return domain

    def action_export_excel(self):
        """Xử lý truy vấn dữ liệu và khởi tạo file Excel chuyên nghiệp với xlsxwriter."""
        self.ensure_one()
        domain = self._get_domain()
        leads = self.env['crm.lead'].search(domain, order='stage_id, expected_revenue desc')

        if not leads:
            raise UserError(_('Không tìm thấy cơ hội CRM nào thỏa mãn điều kiện lọc đã chọn!'))

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})

        # Palette màu nhận diện SaigonTrade
        primary_color = '#C0392B' if self.brand_style == 'sgt_red' else '#1A252F'
        secondary_color = '#962D22' if self.brand_style == 'sgt_red' else '#2C3E50'
        header_text_color = '#FFFFFF'
        kpi_bg = '#FDEDEC' if self.brand_style == 'sgt_red' else '#EBF5FB'
        border_color = '#CBD5E1'

        # Định dạng styles
        fmt_title = workbook.add_format({
            'bold': True, 'font_size': 16, 'font_name': 'Segoe UI',
            'font_color': primary_color, 'align': 'left', 'valign': 'vcenter'
        })
        fmt_subtitle = workbook.add_format({
            'italic': True, 'font_size': 9, 'font_name': 'Segoe UI',
            'font_color': '#64748B', 'align': 'left'
        })
        fmt_meta = workbook.add_format({
            'font_size': 9, 'font_name': 'Segoe UI', 'font_color': '#334155'
        })
        fmt_meta_bold = workbook.add_format({
            'bold': True, 'font_size': 9, 'font_name': 'Segoe UI', 'font_color': '#0F172A'
        })

        fmt_tbl_header = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_name': 'Segoe UI',
            'bg_color': primary_color, 'font_color': header_text_color,
            'align': 'center', 'valign': 'vcenter', 'border': 1,
            'border_color': primary_color, 'text_wrap': True
        })
        fmt_tbl_header_left = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_name': 'Segoe UI',
            'bg_color': primary_color, 'font_color': header_text_color,
            'align': 'left', 'valign': 'vcenter', 'border': 1,
            'border_color': primary_color, 'text_wrap': True
        })
        fmt_tbl_header_right = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_name': 'Segoe UI',
            'bg_color': primary_color, 'font_color': header_text_color,
            'align': 'right', 'valign': 'vcenter', 'border': 1,
            'border_color': primary_color, 'text_wrap': True
        })

        fmt_kpi_box = workbook.add_format({
            'border': 1, 'border_color': border_color, 'bg_color': kpi_bg,
            'align': 'center', 'valign': 'vcenter'
        })
        fmt_kpi_label = workbook.add_format({
            'bold': True, 'font_size': 9, 'font_name': 'Segoe UI',
            'font_color': primary_color, 'align': 'center', 'valign': 'vcenter'
        })
        fmt_kpi_num = workbook.add_format({
            'bold': True, 'font_size': 14, 'font_name': 'Segoe UI',
            'font_color': '#0F172A', 'align': 'center', 'valign': 'vcenter',
            'num_format': '#,##0'
        })
        fmt_kpi_curr = workbook.add_format({
            'bold': True, 'font_size': 13, 'font_name': 'Segoe UI',
            'font_color': primary_color, 'align': 'center', 'valign': 'vcenter',
            'num_format': '#,##0 "₫"'
        })

        # Định dạng ô dữ liệu
        fmt_cell = workbook.add_format({
            'font_size': 9.5, 'font_name': 'Segoe UI', 'border': 1,
            'border_color': border_color, 'valign': 'vcenter'
        })
        fmt_cell_center = workbook.add_format({
            'font_size': 9.5, 'font_name': 'Segoe UI', 'border': 1,
            'border_color': border_color, 'align': 'center', 'valign': 'vcenter'
        })
        fmt_cell_date = workbook.add_format({
            'font_size': 9.5, 'font_name': 'Segoe UI', 'border': 1,
            'border_color': border_color, 'align': 'center', 'valign': 'vcenter',
            'num_format': 'dd/mm/yyyy'
        })
        fmt_cell_curr = workbook.add_format({
            'font_size': 9.5, 'font_name': 'Segoe UI', 'border': 1,
            'border_color': border_color, 'align': 'right', 'valign': 'vcenter',
            'num_format': '#,##0 "₫"'
        })
        fmt_cell_pct = workbook.add_format({
            'font_size': 9.5, 'font_name': 'Segoe UI', 'border': 1,
            'border_color': border_color, 'align': 'center', 'valign': 'vcenter',
            'num_format': '0.0%'
        })

        # Ô tổng cộng
        fmt_total_lbl = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_name': 'Segoe UI',
            'border': 1, 'top': 1, 'bottom': 6, 'border_color': '#94A3B8',
            'bg_color': '#F1F5F9', 'align': 'center', 'valign': 'vcenter'
        })
        fmt_total_curr = workbook.add_format({
            'bold': True, 'font_size': 10.5, 'font_name': 'Segoe UI',
            'border': 1, 'top': 1, 'bottom': 6, 'border_color': '#94A3B8',
            'bg_color': '#F1F5F9', 'align': 'right', 'valign': 'vcenter',
            'num_format': '#,##0 "₫"', 'font_color': primary_color
        })
        fmt_total_num = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_name': 'Segoe UI',
            'border': 1, 'top': 1, 'bottom': 6, 'border_color': '#94A3B8',
            'bg_color': '#F1F5F9', 'align': 'center', 'valign': 'vcenter',
            'num_format': '#,##0'
        })

        # -----------------------------------------------------------------
        # SHEET 1: TỔNG QUAN PIPELINE (SUMMARY & CHARTS)
        # -----------------------------------------------------------------
        ws_sum = workbook.add_worksheet('Tổng Quan Pipeline')
        ws_sum.set_tab_color(primary_color)
        ws_sum.set_margins(0.5, 0.5, 0.5, 0.5)

        # Cột rộng
        ws_sum.set_column('A:A', 4)
        ws_sum.set_column('B:B', 24)
        ws_sum.set_column('C:C', 16)
        ws_sum.set_column('D:D', 22)
        ws_sum.set_column('E:E', 18)
        ws_sum.set_column('F:F', 18)
        ws_sum.set_column('G:K', 16)

        # Chèn logo công ty nếu có
        logo_path = os.path.join(
            os.path.dirname(__file__), '..', 'static', 'description', 'logo.png'
        )
        if os.path.exists(logo_path):
            try:
                ws_sum.insert_image('B1', logo_path, {'x_scale': 0.45, 'y_scale': 0.45, 'x_offset': 5, 'y_offset': 5})
            except Exception:
                pass

        ws_sum.write('C1', 'CÔNG TY CỔ PHẦN THƯƠNG MẠI SAIGONTRADE', fmt_title)
        ws_sum.write('C2', 'BÁO CÁO PHÂN TÍCH TỔNG QUAN PIPELINE BÁN HÀNG CRM', fmt_subtitle)

        # Thông tin bộ lọc
        now_str = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
        ws_sum.write('B4', 'Thời điểm xuất:', fmt_meta)
        ws_sum.write('C4', now_str, fmt_meta_bold)
        ws_sum.write('D4', 'Người lập:', fmt_meta)
        ws_sum.write('E4', self.env.user.name, fmt_meta_bold)

        filter_time_str = f"{self.date_from.strftime('%d/%m/%Y') if self.date_from else 'Đầu kỳ'} → {self.date_to.strftime('%d/%m/%Y') if self.date_to else 'Hiện tại'}"
        ws_sum.write('B5', 'Khoảng thời gian:', fmt_meta)
        ws_sum.write('C5', filter_time_str, fmt_meta_bold)

        # TÍNH TOÁN DỮ LIỆU TỔNG QUAN
        total_leads_cnt = len(leads)
        total_revenue = sum(l.expected_revenue or 0.0 for l in leads)
        won_leads = leads.filtered(lambda l: l.stage_id.is_won)
        won_revenue = sum(l.expected_revenue or 0.0 for l in won_leads)
        win_rate = (len(won_leads) / total_leads_cnt * 100.0) if total_leads_cnt > 0 else 0.0

        # KPI CARDS (B7:E8)
        ws_sum.write('B7', 'TỔNG SỐ CƠ HỘI', fmt_kpi_label)
        ws_sum.write('B8', total_leads_cnt, fmt_kpi_num)

        ws_sum.write('C7', 'DOANH SỐ KỲ VỌNG', fmt_kpi_label)
        ws_sum.write('C8', total_revenue, fmt_kpi_curr)

        ws_sum.write('D7', 'DOANH SỐ ĐÃ THẮNG', fmt_kpi_label)
        ws_sum.write('D8', won_revenue, fmt_kpi_curr)

        ws_sum.write('E7', 'TỶ LỆ CHỐT THẮNG (%)', fmt_kpi_label)
        ws_sum.write('E8', f"{win_rate:.1f}%", fmt_kpi_num)

        # BẢNG 1: PHÂN TÍCH THEO GIAI ĐOẠN (PIPELINE BY STAGE)
        r_stage_start = 10
        ws_sum.write(r_stage_start, 1, 'PHÂN TÍCH DOANH THU THEO GIAI ĐOẠN (STAGE)', fmt_title)
        
        headers_stage = ['Giai đoạn', 'Số lượng Deal', 'Doanh thu kỳ vọng', 'Tỷ trọng (%)', 'Xác suất TB (%)']
        for col_idx, h_text in enumerate(headers_stage, 1):
            ws_sum.write(r_stage_start + 1, col_idx, h_text, fmt_tbl_header)

        # Gom nhóm theo stage
        stages_data = {}
        for l in leads:
            s_name = l.stage_id.name or 'Chưa phân giai đoạn'
            if s_name not in stages_data:
                stages_data[s_name] = {'count': 0, 'revenue': 0.0, 'prob_sum': 0.0}
            stages_data[s_name]['count'] += 1
            stages_data[s_name]['revenue'] += (l.expected_revenue or 0.0)
            stages_data[s_name]['prob_sum'] += (l.probability or 0.0)

        cur_r = r_stage_start + 2
        stage_row_first = cur_r
        for s_name, s_info in stages_data.items():
            ws_sum.write(cur_r, 1, s_name, fmt_cell)
            ws_sum.write(cur_r, 2, s_info['count'], fmt_cell_center)
            ws_sum.write(cur_r, 3, s_info['revenue'], fmt_cell_curr)
            # Tỷ trọng formula
            pct = (s_info['revenue'] / total_revenue) if total_revenue > 0 else 0.0
            ws_sum.write(cur_r, 4, pct, fmt_cell_pct)
            avg_prob = (s_info['prob_sum'] / s_info['count']) if s_info['count'] > 0 else 0.0
            ws_sum.write(cur_r, 5, f"{avg_prob:.1f}%", fmt_cell_center)
            cur_r += 1

        stage_row_last = cur_r - 1
        # Dòng tổng cộng bảng Stage
        ws_sum.write(cur_r, 1, 'TỔNG CỘNG', fmt_total_lbl)
        ws_sum.write_formula(cur_r, 2, f"=SUM(C{stage_row_first+1}:C{stage_row_last+1})", fmt_total_num)
        ws_sum.write_formula(cur_r, 3, f"=SUM(D{stage_row_first+1}:D{stage_row_last+1})", fmt_total_curr)
        ws_sum.write(cur_r, 4, '100.0%', fmt_total_lbl)
        ws_sum.write(cur_r, 5, '-', fmt_total_lbl)

        # BẢNG 2: PHÂN TÍCH THEO NHÂN VIÊN (PIPELINE BY SALESPERSON)
        r_user_start = cur_r + 3
        ws_sum.write(r_user_start, 1, 'PHÂN TÍCH DOANH THU THEO NHÂN VIÊN PHỤ TRÁCH', fmt_title)

        headers_user = ['Nhân viên', 'Số lượng Deal', 'Doanh thu kỳ vọng', 'Số Deal Won', 'Doanh số Won', 'Tỷ lệ thắng']
        for col_idx, h_text in enumerate(headers_user, 1):
            ws_sum.write(r_user_start + 1, col_idx, h_text, fmt_tbl_header)

        users_data = {}
        for l in leads:
            u_name = l.user_id.name or 'Chưa phân bổ'
            if u_name not in users_data:
                users_data[u_name] = {'count': 0, 'revenue': 0.0, 'won_count': 0, 'won_rev': 0.0}
            users_data[u_name]['count'] += 1
            users_data[u_name]['revenue'] += (l.expected_revenue or 0.0)
            if l.stage_id.is_won:
                users_data[u_name]['won_count'] += 1
                users_data[u_name]['won_rev'] += (l.expected_revenue or 0.0)

        cur_u_r = r_user_start + 2
        user_row_first = cur_u_r
        for u_name, u_info in sorted(users_data.items(), key=lambda x: x[1]['revenue'], reverse=True):
            ws_sum.write(cur_u_r, 1, u_name, fmt_cell)
            ws_sum.write(cur_u_r, 2, u_info['count'], fmt_cell_center)
            ws_sum.write(cur_u_r, 3, u_info['revenue'], fmt_cell_curr)
            ws_sum.write(cur_u_r, 4, u_info['won_count'], fmt_cell_center)
            ws_sum.write(cur_u_r, 5, u_info['won_rev'], fmt_cell_curr)
            win_u_rate = (u_info['won_count'] / u_info['count']) if u_info['count'] > 0 else 0.0
            ws_sum.write(cur_u_r, 6, win_u_rate, fmt_cell_pct)
            cur_u_r += 1

        user_row_last = cur_u_r - 1
        ws_sum.write(cur_u_r, 1, 'TỔNG CỘNG', fmt_total_lbl)
        ws_sum.write_formula(cur_u_r, 2, f"=SUM(C{user_row_first+1}:C{user_row_last+1})", fmt_total_num)
        ws_sum.write_formula(cur_u_r, 3, f"=SUM(D{user_row_first+1}:D{user_row_last+1})", fmt_total_curr)
        ws_sum.write_formula(cur_u_r, 4, f"=SUM(E{user_row_first+1}:E{user_row_last+1})", fmt_total_num)
        ws_sum.write_formula(cur_u_r, 5, f"=SUM(F{user_row_first+1}:F{user_row_last+1})", fmt_total_curr)
        ws_sum.write(cur_u_r, 6, '-', fmt_total_lbl)

        # VẼ BIỂU ĐỒ (CHARTS) NẾU ĐƯỢC CHỌN
        if self.include_chart and stage_row_last >= stage_row_first:
            try:
                # Chart 1: Biểu đồ cột Doanh thu theo Giai đoạn
                chart_stage = workbook.add_chart({'type': 'column'})
                chart_stage.add_series({
                    'name': 'Doanh thu kỳ vọng (VND)',
                    'categories': ['Tổng Quan Pipeline', stage_row_first, 1, stage_row_last, 1],
                    'values': ['Tổng Quan Pipeline', stage_row_first, 3, stage_row_last, 3],
                    'fill': {'color': primary_color},
                })
                chart_stage.set_title({'name': 'Biểu Đồ Doanh Thu Kỳ Vọng Theo Giai Đoạn (VND)'})
                chart_stage.set_x_axis({'name': 'Giai đoạn'})
                chart_stage.set_y_axis({'name': 'Doanh thu (VNĐ)', 'major_gridlines': {'visible': True}})
                chart_stage.set_legend({'position': 'none'})
                chart_stage.set_size({'width': 580, 'height': 300})
                ws_sum.insert_chart('G10', chart_stage)

                # Chart 2: Biểu đồ tròn Phân bổ Số lượng Deal theo Nhân viên
                if user_row_last >= user_row_first:
                    chart_user = workbook.add_chart({'type': 'doughnut'})
                    chart_user.add_series({
                        'name': 'Phân bổ cơ hội',
                        'categories': ['Tổng Quan Pipeline', user_row_first, 1, user_row_last, 1],
                        'values': ['Tổng Quan Pipeline', user_row_first, 2, user_row_last, 2],
                    })
                    chart_user.set_title({'name': 'Cơ Cấu Phân Bổ Cơ Hội Theo Nhân Viên'})
                    chart_user.set_size({'width': 580, 'height': 300})
                    ws_sum.insert_chart(f'G{r_user_start}', chart_user)
            except Exception as e:
                pass

        # -----------------------------------------------------------------
        # SHEET 2: CHI TIẾT CƠ HỘI (PIPELINE DETAIL)
        # -----------------------------------------------------------------
        ws_det = workbook.add_worksheet('Chi Tiết Cơ Hội')
        ws_det.set_tab_color(secondary_color)
        ws_det.set_margins(0.5, 0.5, 0.5, 0.5)

        ws_det.write('A1', 'CÔNG TY CỔ PHẦN THƯƠNG MẠI SAIGONTRADE', fmt_title)
        ws_det.write('A2', 'DANH SÁCH CHI TIẾT CÁC CƠ HỘI PIPELINE BÁN HÀNG CRM', fmt_subtitle)
        ws_det.write('A3', f"Thời điểm xuất: {now_str} | Số lượng cơ hội: {total_leads_cnt} | Tổng doanh số: {total_revenue:,.0f} ₫", fmt_meta)

        headers_detail = [
            ('STT', 6, fmt_tbl_header),
            ('Tên Cơ Hội / Deal', 34, fmt_tbl_header_left),
            ('Khách Hàng / Đối Tác', 28, fmt_tbl_header_left),
            ('Giai Đoạn (Stage)', 18, fmt_tbl_header),
            ('Đội Ngũ Bán Hàng', 18, fmt_tbl_header),
            ('Nhân Viên Phụ Trách', 20, fmt_tbl_header),
            ('Doanh Thu Kỳ Vọng', 20, fmt_tbl_header_right),
            ('Xác Suất (%)', 13, fmt_tbl_header),
            ('Doanh Thu Dự Tính', 20, fmt_tbl_header_right),
            ('Nguồn Cơ Hội', 16, fmt_tbl_header),
            ('Sự Kiện / Địa Điểm', 20, fmt_tbl_header),
            ('Ngày Tạo', 14, fmt_tbl_header),
            ('Ngày Đóng Dự Kiến', 16, fmt_tbl_header),
            ('Mức Ưu Tiên', 13, fmt_tbl_header),
            ('Trạng Thái', 16, fmt_tbl_header),
        ]

        r_det_header = 4
        for c_idx, (h_title, c_width, h_fmt) in enumerate(headers_detail):
            ws_det.set_column(c_idx, c_idx, c_width)
            ws_det.write(r_det_header, c_idx, h_title, h_fmt)

        row_det_start = r_det_header + 1
        cur_det_r = row_det_start
        for idx, lead in enumerate(leads, 1):
            exp_rev = lead.expected_revenue or 0.0
            prob = lead.probability or 0.0
            weighted_rev = exp_rev * prob / 100.0
            create_d = lead.create_date.strftime('%d/%m/%Y') if lead.create_date else ''
            close_d = lead.date_deadline.strftime('%d/%m/%Y') if lead.date_deadline else ''
            
            prio_label = 'Bình thường'
            if lead.priority == '3':
                prio_label = 'Rất Cao ★★★'
            elif lead.priority == '2':
                prio_label = 'Cao ★★'
            elif lead.priority == '1':
                prio_label = 'Thấp ★'

            status_label = 'Đang tiến hành'
            if lead.stage_id.is_won:
                status_label = 'Đã Thắng (Won)'
            elif not lead.active:
                status_label = 'Thất Bại (Lost)'

            event_loc = lead.event_location if hasattr(lead, 'event_location') and lead.event_location else (
                getattr(lead, 'x_event_location', '') or ''
            )

            ws_det.write(cur_det_r, 0, idx, fmt_cell_center)
            ws_det.write(cur_det_r, 1, lead.name or '', fmt_cell)
            ws_det.write(cur_det_r, 2, lead.partner_id.name or '', fmt_cell)
            ws_det.write(cur_det_r, 3, lead.stage_id.name or '', fmt_cell)
            ws_det.write(cur_det_r, 4, lead.team_id.name or '', fmt_cell)
            ws_det.write(cur_det_r, 5, lead.user_id.name or 'Chưa phân bổ', fmt_cell)
            ws_det.write(cur_det_r, 6, exp_rev, fmt_cell_curr)
            ws_det.write(cur_det_r, 7, prob / 100.0, fmt_cell_pct)
            ws_det.write(cur_det_r, 8, weighted_rev, fmt_cell_curr)
            ws_det.write(cur_det_r, 9, lead.source_id.name or '-', fmt_cell_center)
            ws_det.write(cur_det_r, 10, event_loc or '-', fmt_cell)
            ws_det.write(cur_det_r, 11, create_d, fmt_cell_center)
            ws_det.write(cur_det_r, 12, close_d, fmt_cell_center)
            ws_det.write(cur_det_r, 13, prio_label, fmt_cell_center)
            ws_det.write(cur_det_r, 14, status_label, fmt_cell_center)
            cur_det_r += 1

        row_det_last = cur_det_r - 1

        # DÒNG TỔNG CỘNG Ở CUỐI FILE EXCEL
        ws_det.write(cur_det_r, 0, 'TỔNG', fmt_total_lbl)
        ws_det.write(cur_det_r, 1, f"Tổng cộng {total_leads_cnt} cơ hội kinh doanh", fmt_total_lbl)
        ws_det.write(cur_det_r, 2, '', fmt_total_lbl)
        ws_det.write(cur_det_r, 3, '', fmt_total_lbl)
        ws_det.write(cur_det_r, 4, '', fmt_total_lbl)
        ws_det.write(cur_det_r, 5, '', fmt_total_lbl)
        ws_det.write_formula(cur_det_r, 6, f"=SUM(G{row_det_start+1}:G{row_det_last+1})", fmt_total_curr)
        ws_det.write(cur_det_r, 7, '-', fmt_total_lbl)
        ws_det.write_formula(cur_det_r, 8, f"=SUM(I{row_det_start+1}:I{row_det_last+1})", fmt_total_curr)
        for c in range(9, 15):
            ws_det.write(cur_det_r, c, '', fmt_total_lbl)

        # Bật Autofilter
        ws_det.autofilter(r_det_header, 0, row_det_last, len(headers_detail) - 1)

        workbook.close()
        file_bytes = output.getvalue()

        filename = f"CRM_Pipeline_SaigonTrade_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        self.write({
            'file_data': base64.b64encode(file_bytes),
            'file_name': filename,
            'state': 'get',
            'total_leads_exported': total_leads_cnt,
            'total_amount_exported': total_revenue,
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'crm.pipeline.excel.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_direct_download(self):
        """Action tải file trực tiếp qua URL."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model=crm.pipeline.excel.wizard&id={self.id}&field=file_data&filename_field=file_name&download=true',
            'target': 'self',
        }

    def action_back(self):
        """Quay lại màn hình chọn điều kiện lọc."""
        self.ensure_one()
        self.write({'state': 'choose'})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'crm.pipeline.excel.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
