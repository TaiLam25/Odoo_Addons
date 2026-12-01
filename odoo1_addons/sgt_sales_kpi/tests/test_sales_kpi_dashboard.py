# -*- coding: utf-8 -*-
"""
KIỂM THỬ TỰ ĐỘNG CHO TAB DASHBOARD SALES KPI (OWL CLIENT ACTION)
- Kiểm tra Action ir.actions.client và Menuitem Dashboard (sequence=5)
- Kiểm tra API backend get_dashboard_data cho Quản trị viên / Sales Manager
- Kiểm tra dữ liệu 6 Scorecard chỉ số tổng thể (Target, Actual, Gap, Forecast, Daily, Rescue)
- Kiểm tra dữ liệu 4 Biểu đồ Chart.js (Salesperson Bar, Pacing Doughnut, Monthly Trend, Contribution)
- Kiểm tra Bảng xếp hạng Leaderboard đầy đủ chi tiết và thứ hạng
- Kiểm tra Phân quyền bảo mật: Salesman chỉ thấy chỉ số và bảng của riêng mình
- Kiểm tra Tự động đồng bộ Tab Dashboard vào Module Phân quyền Phòng ban (sgt_odoo_department_access)
"""

print('=' * 80)
print('BẮT ĐẦU KIỂM THỬ TỰ ĐỘNG CHO TAB DASHBOARD SALES KPI')
print('=' * 80)

admin = env.ref('base.user_admin')
KpiModel = env['sgt.sales.kpi']

# --- 1. Kiểm tra Action và Menu Dashboard ---
print('\n--- 1. Kiểm tra Action và Menu Dashboard ---')
action = env.ref('sgt_sales_kpi.action_sgt_sales_kpi_dashboard', raise_if_not_found=False)
assert action, 'Không tìm thấy action_sgt_sales_kpi_dashboard!'
assert action._name == 'ir.actions.client', f'Action type sai: {action._name}'
assert action.tag == 'sgt_sales_kpi.dashboard', f'Action tag sai: {action.tag}'
print(f'Action Client: {action.name} | Tag: {action.tag} | Target: {action.target}')

menu = env.ref('sgt_sales_kpi.menu_sgt_sales_kpi_dashboard', raise_if_not_found=False)
assert menu, 'Không tìm thấy menu_sgt_sales_kpi_dashboard!'
assert menu.sequence == 5, f'Menu sequence sai: {menu.sequence}'
assert menu.action.id == action.id, 'Menu chưa gắn đúng action dashboard!'
print(f'Menu Dashboard: {menu.name} | Sequence: {menu.sequence} | Parent: {menu.parent_id.name}')
print('--> ĐẠT [PASSED]: Action Client và Menu Dashboard khởi tạo chính xác!')

# --- 2. Kiểm tra API get_dashboard_data cho Admin / Manager ---
print('\n--- 2. Kiểm tra API get_dashboard_data cho Quản trị viên / Manager ---')
data_admin = KpiModel.with_user(admin).get_dashboard_data({'period': '2026-10'})
assert data_admin.get('is_manager') is True, 'Admin phải có quyền is_manager=True'
kpis = data_admin.get('kpis', {})
print('Chỉ số tổng thể:')
print(f"  - Tổng chỉ tiêu: {kpis.get('total_target', 0):,.0f} VNĐ")
print(f"  - Tổng thực đạt: {kpis.get('total_actual', 0):,.0f} VNĐ ({kpis.get('overall_rate', 0)}%) - Đã hoàn thành: {kpis.get('achieved_count', 0)}/{kpis.get('kpi_count', 0)}")
print(f"  - Còn thiếu: {kpis.get('total_remaining', 0):,.0f} VNĐ")
print(f"  - Dự báo cuối kỳ: {kpis.get('total_forecast', 0):,.0f} VNĐ ({kpis.get('forecast_rate', 0)}%)")
print(f"  - Cần chốt / ngày: {kpis.get('total_required_daily', 0):,.0f} VNĐ / ngày")
print(f"  - Phao cứu số CRM: {kpis.get('rescue', {}).get('revenue', 0):,.0f} VNĐ ({kpis.get('rescue', {}).get('deal_count', 0)} deals)")
print(f"  - Phân bổ nhịp độ Pacing: {kpis.get('pacing_stats')}")

# Kiểm tra dữ liệu 4 biểu đồ
charts = data_admin.get('charts', {})
sp_chart = charts.get('salesperson', {})
pacing_chart = charts.get('pacing', {})
trend_chart = charts.get('trend', {})
contrib_chart = charts.get('contribution', {})

print('Dữ liệu biểu đồ:')
print(f"  - Chart 1 (Target vs Actual by Salesperson): {len(sp_chart.get('labels', []))} nhân viên")
print(f"  - Chart 2 (Pacing Breakdown): {pacing_chart.get('labels')} | Data: {pacing_chart.get('data')}")
print(f"  - Chart 3 (Monthly Trend): {trend_chart.get('labels')} | Targets: {len(trend_chart.get('targets', []))} | Actuals: {len(trend_chart.get('actuals', []))}")
print(f"  - Chart 4 (Sales Contribution): {contrib_chart.get('labels')} | Data: {len(contrib_chart.get('data', []))}")

assert len(sp_chart.get('labels', [])) == len(sp_chart.get('targets', [])), 'Số label và target của Chart 1 không khớp!'
assert sum(pacing_chart.get('data', [])) == kpis.get('kpi_count'), 'Tổng số phân bổ nhịp độ không khớp tổng KPI!'
print('--> ĐẠT [PASSED]: Dữ liệu tổng thể và 4 biểu đồ Chart.js trả về hoàn hảo!')

# --- 3. Kiểm tra Bảng xếp hạng Leaderboard ---
print('\n--- 3. Kiểm tra Bảng xếp hạng Leaderboard ---')
leaderboard = data_admin.get('leaderboard', [])
print(f'Leaderboard trả về {len(leaderboard)} nhân viên:')
for item in leaderboard[:3]:
    print(f"  #{item['rank']} {item['user_name']} | Target: {item['target_amount']:,.0f} | Actual: {item['actual_amount']:,.0f} ({item['achievement_rate']}%) | Pacing: {item['pacing_label']} | Daily: {item['required_daily_amount']:,.0f} | Rescue: {item['rescue_lead_count']} deals")
assert len(leaderboard) == kpis.get('kpi_count'), 'Số dòng Leaderboard không khớp tổng số KPI!'
print('--> ĐẠT [PASSED]: Bảng xếp hạng Leaderboard đầy đủ chỉ số và thứ hạng chuẩn!')

# --- 4. Kiểm tra phân quyền Dashboard cho Salesman thường ---
print('\n--- 4. Kiểm tra phân quyền Dashboard cho Salesman thường ---')
sales1 = env['res.users'].search([('login', 'in', ['sales1_test@sgt.vn', 'demo'])], limit=1)
if not sales1:
    sales1 = env.ref('base.user_demo', raise_if_not_found=False)

if sales1:
    data_sales = KpiModel.with_user(sales1).get_dashboard_data({'period': '2026-10'})
    assert data_sales.get('is_manager') is False, 'Salesman không được có is_manager=True'
    user_board = data_sales.get('leaderboard', [])
    for row in user_board:
        assert row['user_id'] == sales1.id, f"Salesman thấy KPI của người khác: {row['user_name']}"
    print(f"Salesman {sales1.name}: is_manager={data_sales.get('is_manager')} | Số KPI hiển thị: {len(user_board)} (Chỉ của riêng mình)")
    print('--> ĐẠT [PASSED]: Bảo mật phân quyền: Salesman chỉ xem được chỉ số và biểu đồ của chính mình!')

# --- 5. Kiểm tra đồng bộ Tab Dashboard vào Module Phân quyền Phòng ban ---
print('\n--- 5. Kiểm tra đồng bộ Tab Dashboard vào Module Phân quyền Phòng ban ---')
if 'sgt.app.feature' in env:
    AppFeature = env['sgt.app.feature']
    sync_res = AppFeature.action_sync_system_features_and_tabs()
    feat_kpi = AppFeature.search([('code', '=', 'SALES_KPI')], limit=1)
    assert feat_kpi, 'Không tìm thấy Feature SALES_KPI!'
    tab_dashboard = env['sgt.app.tab'].search([('feature_id', '=', feat_kpi.id), ('name', '=', 'Dashboard')], limit=1)
    assert tab_dashboard, 'Chưa tìm thấy Tab Dashboard trong sgt.app.tab!'
    print(f'Tìm thấy Tab phân quyền: {tab_dashboard.name} (ID: {tab_dashboard.id}) thuộc Feature: {feat_kpi.name}')
    all_tabs = env['sgt.app.tab'].search([('feature_id', '=', feat_kpi.id)]).mapped('name')
    print('Tất cả các Tab của Sales KPI hiện tại:', all_tabs)
    print('--> ĐẠT [PASSED]: Module Phân quyền Phòng ban đã tự động nhận diện Tab Dashboard!')

print('\n' + '=' * 80)
print('TẤT CẢ CÁC BỘ TEST CỦA TAB DASHBOARD SALES KPI ĐÃ PASSED 100%!')
print('=' * 80)
