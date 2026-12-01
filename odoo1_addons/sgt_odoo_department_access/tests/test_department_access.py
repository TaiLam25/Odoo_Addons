# -*- coding: utf-8 -*-
"""
BỘ KIỂM THỬ TOÀN DIỆN CHO MODULE PHÂN QUYỀN PHÒNG BAN & CHỨC NĂNG SGT_ODOO_DEPARTMENT_ACCESS
Môi trường: Odoo 19 Community | Database sgt_odoo_01
"""
from odoo.exceptions import UserError, AccessError
import traceback

passed = 0
failed = 0
errors = []

def run_test(num, name, func):
    global passed, failed, errors
    print(f"\n{'='*75}")
    print(f"[TEST {num:02d}] {name}")
    print(f"{'='*75}")
    try:
        func()
        print(f"--> RESULT: PASSED [OK]")
        passed += 1
    except Exception as e:
        print(f"--> RESULT: FAILED [ERROR]: {e}")
        traceback.print_exc()
        failed += 1
        errors.append((num, name, str(e)))

# TEST 1: Kiểm tra Module sgt_odoo_department_access đã cài đặt thành công
def test_01_module_installed():
    mod = env['ir.module.module'].search([('name', '=', 'sgt_odoo_department_access')])
    assert mod and mod.state == 'installed', f"Module chưa cài đặt (hiện tại: {mod.state if mod else 'None'})"
    print(f"Module '{mod.shortdesc}' đang ở trạng thái: {mod.state}")

# TEST 2: Kiểm tra các chính sách phân quyền mặc định cho HR và Sales
def test_02_default_policies():
    policy_obj = env['sgt.department.policy']
    p_hr = policy_obj.search([('code', '=', 'POL_HR_STAFF')], limit=1)
    p_sales = policy_obj.search([('code', '=', 'POL_SALES_STAFF')], limit=1)
    
    assert p_hr, "Chưa tạo chính sách POL_HR_STAFF"
    assert p_sales, "Chưa tạo chính sách POL_SALES_STAFF"
    
    grp_hr_user = env.ref('hr.group_hr_user')
    grp_sale_user = env.ref('sales_team.group_sale_salesman')
    
    assert grp_hr_user in p_hr.grant_group_ids, "Chính sách HR Staff phải cấp hr.group_hr_user"
    assert grp_sale_user in p_hr.revoke_group_ids, "Chính sách HR Staff phải thu hồi quyền Sales"
    assert grp_sale_user in p_sales.grant_group_ids, "Chính sách Sales Staff phải cấp sales_team.group_sale_salesman"
    assert grp_hr_user in p_sales.revoke_group_ids, "Chính sách Sales Staff phải thu hồi quyền HR"
    print("Xác nhận: Các chính sách chuẩn cho HR và Sales đã được cấu hình chính xác.")

# TEST 3: BẢO VỆ ADMIN: Thử áp dụng chính sách lên tài khoản Admin -> Bị chặn
def test_03_admin_protection():
    admin = env.ref('base.user_admin')
    policy = env['sgt.department.policy'].search([('code', '=', 'POL_SALES_STAFF')], limit=1)
    admin_groups_before = set(admin.group_ids.ids)
    
    blocked = False
    try:
        admin.department_policy_id = policy.id
        admin.action_apply_department_policy()
    except UserError as e:
        blocked = True
        print(f"Bảo vệ Admin thành công: {e}")
            
    assert blocked, "Hệ thống KHÔNG chặn khi áp dụng chính sách lên tài khoản Admin!"
    admin_groups_after = set(admin.group_ids.ids)
    assert admin_groups_before == admin_groups_after, "Các nhóm quyền của Admin đã bị thay đổi trái phép!"
    assert admin.has_group('base.group_system'), "Admin bị mất quyền base.group_system!"
    print("Xác nhận: Quyền Admin được bảo vệ an toàn 100%, không bị tước bất kỳ quyền nào.")

# TEST 4: Phân quyền cho Người dùng HR: Cấp quyền HR/HRM, Chặn quyền Sales/CRM với thông báo rõ ràng
def test_04_hr_user_permissions():
    user = env['res.users'].with_context(active_test=False).search([('login', '=', 'test_hr@sgt.vn')], limit=1)
    assert user, "User test_hr@sgt.vn không tồn tại"
    
    assert user.has_group('hr.group_hr_user'), "User HR chưa được cấp hr.group_hr_user"
    assert not user.has_group('sales_team.group_sale_salesman'), "User HR không được có nhóm sales_team.group_sale_salesman"
    
    # HR đọc được hr.employee
    env['hr.employee'].with_user(user).check_access('read')
    
    # HR bị CHẶN truy cập crm.lead với thông báo rõ ràng
    crm_blocked = False
    error_msg = ""
    try:
        env['crm.lead'].with_user(user).check_access('read')
    except AccessError as e:
        crm_blocked = True
        error_msg = str(e)
        
    assert crm_blocked, "LỖ HỔNG: User HR vẫn đọc được crm.lead trong khi không được cấp quyền!"
    assert "CRM" in error_msg or "allowed" in error_msg, f"Thông báo lỗi chưa phù hợp: {error_msg}"
    print(f"Xác nhận: User HR bị chặn CRM an toàn với thông báo: {error_msg}")

# TEST 5: Phân quyền cho Người dùng Sales: Cấp quyền CRM, Chặn quyền HRM với thông báo rõ ràng
def test_05_sales_user_permissions():
    user = env['res.users'].with_context(active_test=False).search([('login', '=', 'test_sales@sgt.vn')], limit=1)
    assert user, "User test_sales@sgt.vn không tồn tại"
    
    assert user.has_group('sales_team.group_sale_salesman'), "User Sales chưa được cấp sales_team.group_sale_salesman"
    assert not user.has_group('hr.group_hr_user'), "User Sales không được có nhóm hr.group_hr_user"
    
    # Sales đọc được crm.lead
    env['crm.lead'].with_user(user).check_access('read')
    
    # Sales bị CHẶN truy cập hrm.employee với thông báo rõ ràng
    hrm_blocked = False
    error_msg = ""
    try:
        env['hrm.employee'].with_user(user).check_access('read')
    except AccessError as e:
        hrm_blocked = True
        error_msg = str(e)
        
    assert hrm_blocked, "LỖ HỔNG: User Sales vẫn đọc được hrm.employee trong khi không được cấp quyền HR!"
    assert "HRM" in error_msg or "allowed" in error_msg, f"Thông báo lỗi chưa phù hợp: {error_msg}"
    print(f"Xác nhận: User Sales bị chặn HRM an toàn với thông báo: {error_msg}")

# TEST 6: Chuyển đổi Phòng ban / Chính sách (Policy Transition)
def test_06_policy_transition():
    user = env['res.users'].search([('login', '=', 'test_hr@sgt.vn')], limit=1)
    assert user, "User test_hr không tồn tại"
    
    policy_sales = env['sgt.department.policy'].search([('code', '=', 'POL_SALES_STAFF')], limit=1)
    policy_hr = env['sgt.department.policy'].search([('code', '=', 'POL_HR_STAFF')], limit=1)
    
    # Chuyển từ HR sang Sales
    user.department_policy_id = policy_sales.id
    user.action_apply_department_policy()
    
    assert not user.has_group('hr.group_hr_user'), "Sau khi chuyển sang Sales, quyền HR chưa bị thu hồi!"
    assert user.has_group('sales_team.group_sale_salesman'), "Sau khi chuyển sang Sales, chưa được cấp quyền Sales!"
    
    # Chuyển lại về HR cho tài khoản này
    user.department_policy_id = policy_hr.id
    user.action_apply_department_policy()
    assert user.has_group('hr.group_hr_user'), "Sau khi chuyển lại về HR, chưa được cấp quyền HR!"
    print("Xác nhận: Chuyển đổi chính sách phòng ban hoạt động chính xác (thu hồi quyền cũ, cấp quyền mới).")

# TEST 7: Kiểm tra Tính Không phá hủy Nhóm quyền ngoài phạm vi (Non-destructive)
def test_07_non_destructive_groups():
    user = env['res.users'].search([('login', '=', 'test_sales@sgt.vn')], limit=1)
    grp_partner_mgr = env.ref('base.group_partner_manager', raise_if_not_found=False)
    
    if grp_partner_mgr:
        user.write({'group_ids': [(4, grp_partner_mgr.id)]})
        assert user.has_group('base.group_partner_manager'), "Chưa gán được nhóm Creation"
        
        policy_sales = env['sgt.department.policy'].search([('code', '=', 'POL_SALES_STAFF')], limit=1)
        user._apply_policy_permissions(policy_sales)
        
        assert user.has_group('base.group_partner_manager'), "Nhóm quyền ngoài phạm vi bị ghi đè trái phép!"
    print("Xác nhận: Module chỉ quản lý các nhóm thuộc chính sách, không ghi đè quyền ngoài phạm vi.")

# TEST 8: Áp dụng Hàng loạt từ Chính sách (Bulk Application)
def test_08_bulk_policy_apply():
    policy_sales = env['sgt.department.policy'].search([('code', '=', 'POL_SALES_STAFF')], limit=1)
    res = policy_sales.action_apply_to_policy_users()
    assert res and res.get('params', {}).get('type') == 'success', f"Thao tác hàng loạt thất bại: {res}"
    print(f"Áp dụng hàng loạt: {res['params']['message']}")

# TEST 9: Kiểm tra Nhật ký Kiểm toán (Audit Logs)
def test_09_audit_logs():
    logs = env['sgt.department.access.log'].search([])
    assert len(logs) >= 3, f"Số lượng log chưa đủ (hiện có: {len(logs)})"
    
    skip_log = env['sgt.department.access.log'].search([('action_type', '=', 'skip_admin')], limit=1)
    assert skip_log, "Không tìm thấy log bảo vệ Admin"
    
    apply_log = env['sgt.department.access.log'].search([('action_type', '=', 'apply')], limit=1)
    assert apply_log, "Không tìm thấy log áp dụng chính sách"
    print(f"Xác nhận: Đã ghi nhận {len(logs)} bản ghi nhật ký kiểm toán phân quyền chi tiết.")

# TEST 10: KIỂM TRA TRỰC TIẾP ẨN CÁC CHỨC NĂNG & TAB KHÔNG CÓ QUYỀN (load_menus)
def test_10_hidden_unauthorized_menus():
    env.registry.clear_cache()
    admin = env.ref('base.user_admin')
    u_hr = env['res.users'].search([('login', '=', 'test_hr@sgt.vn')], limit=1)
    u_sales = env['res.users'].search([('login', '=', 'test_sales@sgt.vn')], limit=1)
    
    admin_menus = env['ir.ui.menu'].with_user(admin).load_menus(False)
    hr_menus = env['ir.ui.menu'].with_user(u_hr).load_menus(False)
    sales_menus = env['ir.ui.menu'].with_user(u_sales).load_menus(False)
    
    admin_root_children = set(admin_menus['root']['children'])
    hr_root_children = set(hr_menus['root']['children'])
    sales_root_children = set(sales_menus['root']['children'])
    
    crm_menu = env.ref('crm.crm_menu_root')
    hrm_menu = env.ref('sgt_hrm.menu_hrm_root')
    settings_menu = env.ref('base.menu_administration', raise_if_not_found=False)
    
    # 1. Admin thấy đầy đủ
    assert crm_menu.id in admin_root_children, "Admin phải thấy CRM"
    assert hrm_menu.id in admin_root_children, "Admin phải thấy HRM"
    if settings_menu:
        assert settings_menu.id in admin_root_children, "Admin phải thấy Settings"
        
    # 2. Sales: Thấy CRM, nhưng TRỰC TIẾP ẨN HRM và Settings
    assert crm_menu.id in sales_root_children, "Sales phải thấy CRM"
    assert hrm_menu.id not in sales_root_children, "LỖ HỔNG: Menu HRM không được xuất hiện trên giao diện Sales (phải ẩn trực tiếp)!"
    if settings_menu:
        assert settings_menu.id not in sales_root_children, "LỖ HỔNG: Menu Settings không được xuất hiện trên giao diện Sales!"
        
    # 3. HR: Thấy HRM, nhưng TRỰC TIẾP ẨN CRM và Settings
    assert hrm_menu.id in hr_root_children, "HR phải thấy HRM"
    assert crm_menu.id not in hr_root_children, "LỖ HỔNG: Menu CRM không được xuất hiện trên giao diện HR (phải ẩn trực tiếp)!"
    if settings_menu:
        assert settings_menu.id not in hr_root_children, "LỖ HỔNG: Menu Settings không được xuất hiện trên giao diện HR!"
        
    print(f"Xác nhận: Menu đã được ẩn trực tiếp theo phân quyền! Sales ({len(sales_root_children)} apps), HR ({len(hr_root_children)} apps), Admin ({len(admin_root_children)} apps).")

# TEST 11: KIỂM TRA QUẢN LÝ CHỨC NĂNG LỚN & TAB NHỎ (sgt.app.feature & sgt.app.tab)
def test_11_features_and_tabs_management():
    features = env['sgt.app.feature'].search([])
    tabs = env['sgt.app.tab'].search([])
    
    assert len(features) >= 10, f"Số lượng Chức năng chưa đủ (hiện có: {len(features)})"
    assert len(tabs) >= 50, f"Số lượng Tab nhỏ chưa đủ (hiện có: {len(tabs)})"
    
    crm_f = env['sgt.app.feature'].search([('code', '=', 'CRM')], limit=1)
    hrm_f = env['sgt.app.feature'].search([('code', '=', 'HRM')], limit=1)
    
    assert crm_f and crm_f.tab_count >= 5, "Chức năng CRM chưa có đủ danh sách tab nhỏ"
    assert hrm_f and hrm_f.tab_count >= 3, "Chức năng HRM chưa có đủ danh sách tab nhỏ"
    print(f"Xác nhận: Hệ thống đã quản lý tự động {len(features)} Chức năng lớn và {len(tabs)} Tab nhỏ.")

# TEST 12: KIỂM TRA THÔNG TIN MẶC ĐỊNH CỦA USER (Phòng ban, Chức vụ) & MẪU PHÂN QUYỀN
def test_12_user_defaults_and_role_templates():
    u_sales = env['res.users'].search([('login', '=', 'test_sales@sgt.vn')], limit=1)
    u_hr = env['res.users'].search([('login', '=', 'test_hr@sgt.vn')], limit=1)
    
    assert u_sales.department_id, "User Sales chưa có Phòng ban"
    assert u_sales.job_id or u_sales.job_title, "User Sales chưa có Chức vụ / Vị trí"
    assert u_sales.allowed_feature_count >= 3, "User Sales chưa được gán các Chức năng được phép"
    assert u_sales.allowed_tab_count >= 10, "User Sales chưa được gán các Tab nhỏ được phép"
    
    assert u_hr.department_id, "User HR chưa có Phòng ban"
    assert u_hr.job_id or u_hr.job_title, "User HR chưa có Chức vụ / Vị trí"
    assert u_hr.allowed_feature_count >= 3, "User HR chưa được gán các Chức năng được phép"
    assert u_hr.allowed_tab_count >= 10, "User HR chưa được gán các Tab nhỏ được phép"
    
    # Kiểm tra Mẫu phân quyền
    templates = env['sgt.job.role.template'].search([])
    assert len(templates) >= 2, "Chưa tạo đủ các Mẫu phân quyền theo Chức vụ"
    print("Xác nhận: Thông tin mặc định của User (Phòng ban, Chức vụ) và Mẫu phân quyền đã hoạt động chính xác.")

# TEST 13: KIỂM TRA PHÂN QUYỀN TAB NHỎ CÓ CHỌN LỌC (Granular Tab Security)
def test_13_granular_tab_selection():
    u_sales = env['res.users'].search([('login', '=', 'test_sales@sgt.vn')], limit=1)
    crm_f = env['sgt.app.feature'].search([('code', '=', 'CRM')], limit=1)
    
    # Lấy các tab của CRM
    crm_tabs = env['sgt.app.tab'].search([('feature_id', '=', crm_f.id)])
    assert len(crm_tabs) >= 2, "CRM cần có ít nhất 2 tabs để thử nghiệm"
    
    tab_pipeline = crm_tabs[0]
    tab_other = crm_tabs[1]
    
    # Chỉ cấp quyền tab_pipeline, bỏ tab_other
    u_sales.write({
        'allowed_feature_ids': [(6, 0, [crm_f.id])],
        'allowed_tab_ids': [(6, 0, [tab_pipeline.id])],
    })
    
    assert tab_pipeline.id in u_sales.allowed_tab_ids.ids, "Tab Pipeline phải có trong danh sách được cấp"
    assert tab_other.id not in u_sales.allowed_tab_ids.ids, "Tab Other không được có trong danh sách được cấp"
    print(f"Xác nhận: Có thể chọn lọc từng Tab nhỏ độc lập (Được cấp: '{tab_pipeline.name}', Bị hạn chế: '{tab_other.name}').")

# TEST 14: LƯU TRỮ VÀ KHÔI PHỤC ĐẦY ĐỦ QUYỀN CHO 2 TÀI KHOẢN TEST
def test_14_prepare_final_accounts():
    Feature = env['sgt.app.feature']
    Tab = env['sgt.app.tab']
    
    f_sales = Feature.search([('code', 'in', ('CRM', 'CONTACTS', 'CALENDAR', 'DISCUSS'))])
    t_sales = Tab.search([('feature_id', 'in', f_sales.ids)])
    
    f_hr = Feature.search([('code', 'in', ('HRM', 'EMPLOYEES', 'CONTACTS', 'CALENDAR', 'DISCUSS'))])
    t_hr = Tab.search([('feature_id', 'in', f_hr.ids)])
    
    u_sales = env['res.users'].search([('login', '=', 'test_sales@sgt.vn')], limit=1)
    u_sales.write({
        'password': 'a246789@@',
        'allowed_feature_ids': [(6, 0, f_sales.ids)],
        'allowed_tab_ids': [(6, 0, t_sales.ids)],
        'active': True,
    })
    
    u_hr = env['res.users'].search([('login', '=', 'test_hr@sgt.vn')], limit=1)
    u_hr.write({
        'password': 'a246789@@',
        'allowed_feature_ids': [(6, 0, f_hr.ids)],
        'allowed_tab_ids': [(6, 0, t_hr.ids)],
        'active': True,
    })
    
    env.cr.commit()
    print("Xác nhận: Đã hoàn tất lưu trữ cấu hình Chức năng và Tab cho 2 tài khoản kiểm thử.")

# THỰC THI KIỂM THỬ
print("\n" + "="*75)
print("BẮT ĐẦU CHẠY BỘ KIỂM THỬ PHÂN QUYỀN CHỨC NĂNG & TAB SGT_ODOO_DEPARTMENT_ACCESS")
print("="*75)

run_test(1, "Kiểm tra Module sgt_odoo_department_access đã cài đặt", test_01_module_installed)
run_test(2, "Kiểm tra Các chính sách phân quyền mặc định HR và Sales", test_02_default_policies)
run_test(3, "Bảo vệ Admin: Chặn áp dụng chính sách hạn chế lên Admin", test_03_admin_protection)
run_test(4, "Phân quyền Người dùng HR: Cấp quyền HR/HRM, Chặn quyền Sales/CRM", test_04_hr_user_permissions)
run_test(5, "Phân quyền Người dùng Sales: Cấp quyền CRM, Chặn quyền HRM", test_05_sales_user_permissions)
run_test(6, "Chuyển đổi Chính sách Phòng ban (Thu hồi cũ, Cấp mới)", test_06_policy_transition)
run_test(7, "Tính Không phá hủy Nhóm quyền Ngoài phạm vi", test_07_non_destructive_groups)
run_test(8, "Áp dụng Hàng loạt từ Chính sách (Bulk Application)", test_08_bulk_policy_apply)
run_test(9, "Kiểm tra Nhật ký Kiểm toán (Audit Logs)", test_09_audit_logs)
run_test(10, "Kiểm tra Trực tiếp ẨN các Chức năng & Tab không có quyền (load_menus)", test_10_hidden_unauthorized_menus)
run_test(11, "Kiểm tra Quản lý Chức năng lớn & Tab nhỏ (Features & Tabs)", test_11_features_and_tabs_management)
run_test(12, "Kiểm tra Thông tin mặc định User & Mẫu phân quyền Chức vụ", test_12_user_defaults_and_role_templates)
run_test(13, "Kiểm tra Phân quyền Tab nhỏ có chọn lọc (Granular Tab Security)", test_13_granular_tab_selection)
run_test(14, "Lưu trữ và chuẩn bị 2 tài khoản kiểm thử sẵn sàng", test_14_prepare_final_accounts)

print("\n" + "="*75)
print(f"KẾT QUẢ TỔNG HỢP: {passed}/14 PASS ({round(passed/(passed+failed)*100)}%) | {failed} FAIL")
print("="*75)

if failed == 0:
    print("\n>>> TẤT CẢ 14 BÀI KIỂM THỬ ĐẠT 100% HOÀN HẢO! <<<\n")
else:
    print(f"\n>>> CÓ {failed} BÀI KIỂM THỬ THẤT BẠI: {errors} <<<\n")
