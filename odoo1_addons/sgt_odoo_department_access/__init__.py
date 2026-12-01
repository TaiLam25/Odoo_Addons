# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """
    Khởi tạo 4 phòng ban chuẩn: IT, MARKETING, HR, SALE.
    Khởi tạo các Chính sách Phân quyền Phòng ban mặc định,
    đồng bộ tự động các Chức năng lớn & Tab nhỏ từ hệ thống,
    và tạo sẵn các Mẫu phân quyền theo Chức vụ.
    """
    Dept = env["hr.department"]

    # 1. Đảm bảo 4 phòng ban chuẩn: IT, MARKETING, HR, SALE
    dept_it = Dept.search([("name", "=", "IT")], limit=1) or Dept.create({"name": "IT", "active": True})
    dept_mkt = Dept.search([("name", "=", "MARKETING")], limit=1) or Dept.create({"name": "MARKETING", "active": True})
    dept_hr = Dept.search([("name", "=", "HR")], limit=1) or Dept.create({"name": "HR", "active": True})
    dept_sale = Dept.search([("name", "=", "SALE")], limit=1) or Dept.create({"name": "SALE", "active": True})

    valid_dept_ids = [dept_it.id, dept_mkt.id, dept_hr.id, dept_sale.id]
    Dept.browse(valid_dept_ids).write({"parent_id": False, "active": True})

    # Lưu trữ các phòng ban khác không nằm trong 4 phòng ban chuẩn
    other_depts = Dept.with_context(active_test=False).search([("id", "not in", valid_dept_ids)])
    for od in other_depts:
        od.write({"active": False, "parent_id": False})

    policy_obj = env["sgt.department.policy"]

    # Nhóm quyền HR
    grp_hr_user = env.ref("hr.group_hr_user", raise_if_not_found=False)
    grp_hr_mgr = env.ref("hr.group_hr_manager", raise_if_not_found=False)

    # Nhóm quyền Sales
    grp_sale_user = env.ref("sales_team.group_sale_salesman", raise_if_not_found=False)
    grp_sale_all = env.ref("sales_team.group_sale_salesman_all_leads", raise_if_not_found=False)
    grp_sale_mgr = env.ref("sales_team.group_sale_manager", raise_if_not_found=False)
    grp_crm_lead = env.ref("crm.group_use_lead", raise_if_not_found=False)

    # A. Chính sách HR - Chuyên viên Nhân sự
    p_hr_staff = policy_obj.search([("code", "=", "POL_HR_STAFF")], limit=1)
    if not p_hr_staff:
        p_hr_staff = policy_obj.create({
            "name": "Nhân sự - Chuyên viên HR",
            "code": "POL_HR_STAFF",
            "department_type": "hr",
            "role_type": "staff",
            "department_id": dept_hr.id,
            "description": "Chỉ xem và quản lý ứng dụng Nhân sự (HRM & Employees). Không có quyền truy cập CRM.",
            "grant_group_ids": [(4, grp_hr_user.id)] if grp_hr_user else [],
            "revoke_group_ids": [(4, g.id) for g in (grp_sale_user, grp_sale_all, grp_sale_mgr, grp_crm_lead) if g],
        })
    else:
        p_hr_staff.write({"department_id": dept_hr.id})

    # B. Chính sách HR - Trưởng phòng Nhân sự
    p_hr_mgr = policy_obj.search([("code", "=", "POL_HR_MANAGER")], limit=1)
    if not p_hr_mgr:
        p_hr_mgr = policy_obj.create({
            "name": "Nhân sự - Trưởng phòng HR",
            "code": "POL_HR_MANAGER",
            "department_type": "hr",
            "role_type": "manager",
            "department_id": dept_hr.id,
            "description": "Toàn quyền quản trị phân hệ Nhân sự (HR Administrator). Không có quyền truy cập CRM.",
            "grant_group_ids": [(4, g.id) for g in (grp_hr_mgr, grp_hr_user) if g],
            "revoke_group_ids": [(4, g.id) for g in (grp_sale_user, grp_sale_all, grp_sale_mgr, grp_crm_lead) if g],
        })
    else:
        p_hr_mgr.write({"department_id": dept_hr.id})

    # C. Chính sách Sales - Nhân viên Kinh doanh
    p_sale_staff = policy_obj.search([("code", "=", "POL_SALES_STAFF")], limit=1)
    if not p_sale_staff:
        p_sale_staff = policy_obj.create({
            "name": "Kinh doanh - Nhân viên Sales",
            "code": "POL_SALES_STAFF",
            "department_type": "sales",
            "role_type": "staff",
            "department_id": dept_sale.id,
            "description": "Chỉ xem và quản lý Leads/Cơ hội CRM của chính mình. Bị chặn hoàn toàn truy cập dữ liệu nhân sự HR.",
            "grant_group_ids": [(4, g.id) for g in (grp_sale_user, grp_crm_lead) if g],
            "revoke_group_ids": [(4, g.id) for g in (grp_hr_user, grp_hr_mgr) if g],
        })
    else:
        p_sale_staff.write({"department_id": dept_sale.id})

    # D. Chính sách Sales - Trưởng phòng Kinh doanh
    p_sale_mgr = policy_obj.search([("code", "=", "POL_SALES_MANAGER")], limit=1)
    if not p_sale_mgr:
        p_sale_mgr = policy_obj.create({
            "name": "Kinh doanh - Trưởng phòng Sales",
            "code": "POL_SALES_MANAGER",
            "department_type": "sales",
            "role_type": "manager",
            "department_id": dept_sale.id,
            "description": "Quản lý toàn bộ CRM và đội ngũ bán hàng. Bị chặn truy cập dữ liệu nhân sự HR.",
            "grant_group_ids": [(4, g.id) for g in (grp_sale_mgr, grp_sale_all, grp_sale_user, grp_crm_lead) if g],
            "revoke_group_ids": [(4, g.id) for g in (grp_hr_user, grp_hr_mgr) if g],
        })
    else:
        p_sale_mgr.write({"department_id": dept_sale.id})

    # 2. Đảm bảo 3 chức vụ chuẩn duy nhất: Trưởng phòng, Phó phòng, Staff
    Job = env["hr.job"].with_context(active_test=False)
    job_tp = Job.search([("name", "=", "Trưởng phòng")], limit=1) or Job.create({"name": "Trưởng phòng", "active": True})
    job_pp = Job.search([("name", "=", "Phó phòng")], limit=1) or Job.create({"name": "Phó phòng", "active": True})
    job_staff = Job.search([("name", "=", "Staff")], limit=1) or Job.create({"name": "Staff", "active": True})

    valid_job_ids = [job_tp.id, job_pp.id, job_staff.id]
    Job.browse(valid_job_ids).write({"active": True, "department_id": False})

    # Lưu trữ các chức vụ khác không nằm trong 3 chức vụ chuẩn
    other_jobs = Job.search([("id", "not in", valid_job_ids)])
    for oj in other_jobs:
        oj.write({"active": False})

    # 3. Tự động đồng bộ các Chức năng và Tab từ hệ thống Odoo
    env["sgt.app.feature"].action_sync_system_features_and_tabs()

    # 4. Tạo các Mẫu phân quyền theo Chức vụ chuẩn (Job Role Templates)
    Template = env["sgt.job.role.template"]
    Feature = env["sgt.app.feature"]
    Tab = env["sgt.app.tab"]

    # CRM Features & Tabs
    f_crm = Feature.search([("code", "in", ("CRM", "SOCIAL_CRM", "CONTACTS", "CALENDAR", "DISCUSS"))])
    t_crm_all = Tab.search([("feature_id", "in", f_crm.ids)])
    t_crm_staff = Tab.search([
        ("feature_id", "in", f_crm.ids),
        ("name", "not ilike", "cấu hình"),
        ("name", "not ilike", "báo cáo"),
        ("name", "not ilike", "configuration"),
        ("name", "not ilike", "reporting")
    ])

    # HR Features & Tabs
    f_hr = Feature.search([("code", "in", ("HRM", "EMPLOYEES", "CONTACTS", "CALENDAR", "DISCUSS"))])
    t_hr_all = Tab.search([("feature_id", "in", f_hr.ids)])
    t_hr_staff = Tab.search([
        ("feature_id", "in", f_hr.ids),
        ("name", "not ilike", "cấu hình"),
        ("name", "not ilike", "báo cáo"),
        ("name", "not ilike", "configuration"),
        ("name", "not ilike", "reporting")
    ])

    # Mẫu SALE - Staff
    tpl_s_staff = Template.search([("name", "=", "SALE - Staff")], limit=1)
    s_staff_vals = {
        "name": "SALE - Staff",
        "department_id": dept_sale.id,
        "job_id": job_staff.id,
        "description": "Dành cho nhân viên kinh doanh (Sales Staff): CRM, Leads, Khách hàng, Thảo luận.",
        "allowed_feature_ids": [(6, 0, f_crm.ids)],
        "allowed_tab_ids": [(6, 0, (t_crm_staff or t_crm_all).ids)],
    }
    if not tpl_s_staff:
        tpl_s_staff = Template.create(s_staff_vals)
    else:
        tpl_s_staff.write(s_staff_vals)

    # Mẫu SALE - Trưởng phòng
    tpl_s_tp = Template.search([("name", "=", "SALE - Trưởng phòng")], limit=1)
    s_tp_vals = {
        "name": "SALE - Trưởng phòng",
        "department_id": dept_sale.id,
        "job_id": job_tp.id,
        "description": "Dành cho Trưởng phòng Kinh doanh: Toàn quyền CRM, Leads, Báo cáo, Đội ngũ.",
        "allowed_feature_ids": [(6, 0, f_crm.ids)],
        "allowed_tab_ids": [(6, 0, t_crm_all.ids)],
    }
    if not tpl_s_tp:
        tpl_s_tp = Template.create(s_tp_vals)
    else:
        tpl_s_tp.write(s_tp_vals)

    # Mẫu SALE - Phó phòng
    tpl_s_pp = Template.search([("name", "=", "SALE - Phó phòng")], limit=1)
    s_pp_vals = {
        "name": "SALE - Phó phòng",
        "department_id": dept_sale.id,
        "job_id": job_pp.id,
        "description": "Dành cho Phó phòng Kinh doanh: Quản lý Leads, Cơ hội và Bán hàng.",
        "allowed_feature_ids": [(6, 0, f_crm.ids)],
        "allowed_tab_ids": [(6, 0, t_crm_all.ids)],
    }
    if not tpl_s_pp:
        tpl_s_pp = Template.create(s_pp_vals)
    else:
        tpl_s_pp.write(s_pp_vals)

    # Mẫu HR - Staff
    tpl_h_staff = Template.search([("name", "=", "HR - Staff")], limit=1)
    h_staff_vals = {
        "name": "HR - Staff",
        "department_id": dept_hr.id,
        "job_id": job_staff.id,
        "description": "Dành cho chuyên viên nhân sự (HR Staff): HRM, Tuyển dụng, Nhân viên.",
        "allowed_feature_ids": [(6, 0, f_hr.ids)],
        "allowed_tab_ids": [(6, 0, (t_hr_staff or t_hr_all).ids)],
    }
    if not tpl_h_staff:
        tpl_h_staff = Template.create(h_staff_vals)
    else:
        tpl_h_staff.write(h_staff_vals)

    # Mẫu HR - Trưởng phòng
    tpl_h_tp = Template.search([("name", "=", "HR - Trưởng phòng")], limit=1)
    h_tp_vals = {
        "name": "HR - Trưởng phòng",
        "department_id": dept_hr.id,
        "job_id": job_tp.id,
        "description": "Dành cho Trưởng phòng Nhân sự: Toàn quyền HRM, Quản lý Nhân sự, Cấu hình, Báo cáo.",
        "allowed_feature_ids": [(6, 0, f_hr.ids)],
        "allowed_tab_ids": [(6, 0, t_hr_all.ids)],
    }
    if not tpl_h_tp:
        tpl_h_tp = Template.create(h_tp_vals)
    else:
        tpl_h_tp.write(h_tp_vals)

    # Mẫu HR - Phó phòng
    tpl_h_pp = Template.search([("name", "=", "HR - Phó phòng")], limit=1)
    h_pp_vals = {
        "name": "HR - Phó phòng",
        "department_id": dept_hr.id,
        "job_id": job_pp.id,
        "description": "Dành cho Phó phòng Nhân sự: Hỗ trợ quản lý HRM và Nhân sự.",
        "allowed_feature_ids": [(6, 0, f_hr.ids)],
        "allowed_tab_ids": [(6, 0, t_hr_all.ids)],
    }
    if not tpl_h_pp:
        tpl_h_pp = Template.create(h_pp_vals)
    else:
        tpl_h_pp.write(h_pp_vals)
