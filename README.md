# Odoo 19 Custom Addons - Saigon Trade

Kho lưu trữ tổng hợp các phân hệ (addons) Odoo 19 được nghiên cứu, phát triển và tùy chỉnh trong kỳ Thực tập Tốt nghiệp tại **Công ty TNHH Sài Gòn Trade**.

- **Sinh viên thực hiện:** Lâm Đức Tài (MSSV: 2351010186 - Lớp DH23SE01C)
- **Đơn vị thực tập:** Ban Công Nghệ - Công ty TNHH Sài Gòn Trade
- **Thời gian thực tập:** 21/09/2026 - 29/11/2026
- **Nền tảng:** Odoo 19 Community, Python, PostgreSQL 16, Docker Compose

## Cấu trúc thư mục

- `odoo1_addons/`: Các phân hệ triển khai trên cụm vận hành chính **Odoo 1** (`sgt_odoo_01`, cổng 8070) phục vụ CRM, HRM, phân quyền đa tầng, chấm điểm cuộc họp B2B, KPI/hoa hồng và đồng bộ liên hệ thống.
- `odoo2_addons/`: Các phân hệ triển khai trên cụm dự án **Odoo 2** (cổng 8071 - Xinyang) gồm thùng rác đa phễu `sgt_crm_bin` và các module nền phụ thuộc (`sgt_crm_deal_timing`, `sgt_crm_campaign`).

## Danh sách phân hệ

### 1. Cụm Odoo 1 (`odoo1_addons/` - 24 phân hệ)

| Mã phân hệ | Tên hiển thị | Phiên bản | Phụ thuộc |
| :--- | :--- | :--- | :--- |
| `gearea_crm_stage_age` | Gearea CRM Stage Age (Xanh / Vàng / Đỏ) | `19.0.1.2.0` | `crm`, `gearea_crm_stage_history` |
| `gearea_crm_stage_history` | Gearea CRM Stage History | `19.0.1.2.0` | `crm` |
| `sgt_crm_lost_recycle` | SGT CRM Lost Recycle | `19.0.1.7.0` | `crm` |
| `sgt_crm_pipeline_aging` | SGT CRM Sales Pipeline Aging Report | `19.0.1.0.0` | `base`, `crm`, `mail` |
| `sgt_crm_pipeline_excel_export` | SGT CRM Pipeline Export to Excel (XLSX) | `19.0.1.0.0` | `base`, `crm`, `utm` |
| `sgt_customer_journey_tracking` | Customer Journey Tracking | `19.0.1.0.0` | `base`, `crm`, `sale`, `account`, `mail` |
| `sgt_hr_employee_profile` | SGT HR Employee Profile | `19.0.1.2.0` | `hr` |
| `sgt_hr_employee_view_fix` | SGT HR Employee View Fix | `19.0.1.0.0` | `hr` |
| `sgt_hrm` | HRM Employee Management | `19.0.1.0.0` | `base`, `mail`, `hr` |
| `sgt_hrm_cv_scanner` | SGT HRM CV Scanner | `19.0.2.1.0` | `base`, `mail`, `sgt_hrm`, `sgt_hr_employee_profile` |
| `sgt_lead_source_tracking` | SGT Lead Source Tracking | `19.0.1.0.0` | `base`, `crm`, `utm`, `event`, `web` |
| `sgt_meeting_scoring` | SaigonTrade - Chấm Điểm Cuộc Họp B2B (Meeting Quality Scoring) | `19.0.1.0.0` | `base`, `calendar`, `crm`, `hr`, `mail` |
| `sgt_odoo_contact_sync` | SGT Odoo Contact Sync | `1.0.0` | `crm`, `contacts` |
| `sgt_odoo_deal_sync` | SGT Odoo Deal Sync | `19.0.1.0.0` | `crm`, `base_setup` |
| `sgt_odoo_department_access` | SGT Odoo Department Access Control | `19.0.1.0.0` | `base`, `web`, `hr`, `crm`, `sgt_hrm` |
| `sgt_odoo_hubspot_contact_sync` | SGT Odoo HubSpot Contact Sync | `1.1` | `base`, `contacts`, `mail` |
| `sgt_odoo_hubspot_deal_sync` | SGT Odoo HubSpot Deal Sync | `19.0.1.0.0` | `crm`, `mail` |
| `sgt_odoo_matchmaking` | SGT Odoo Matchmaking | `1.0` | `base`, `contacts`, `mail` |
| `sgt_odoo_matchmaking_recommendation` | SGT Odoo Match Making Recommendation | `1.0` | `base`, `contacts`, `event` |
| `sgt_odoo_social_crm` | SGT Social CRM Deal | `19.0.1.0.0` | `crm`, `contacts` |
| `sgt_odoo_task9` | SGT Odoo Task 9 - Batch Create Deal from Contacts | `1.0.0` | `crm`, `contacts`, `event_crm` |
| `sgt_sales_commission` | SGT Sales Commission Management | `19.0.1.0.0` | `base`, `sale`, `crm`, `account`, `sgt_odoo_department_access` |
| `sgt_sales_kpi` | SGT Sales KPI Management | `19.0.1.0.0` | `base`, `web`, `crm`, `sale`, `sales_team`, `mail` |
| `sgt_sales_quotation_advanced` | SGT Advanced Sales Quotation PDF (SaigonTrade) | `19.0.1.0.0` | `base`, `sale` |

### 2. Cụm Odoo 2 (`odoo2_addons/` - 3 phân hệ)

| Mã phân hệ | Tên hiển thị | Phiên bản | Phụ thuộc |
| :--- | :--- | :--- | :--- |
| `sgt_crm_bin` | SGT CRM-010 / Bin | `19.0.1.0.0` | `sgt_crm_campaign`, `sgt_crm_deal_timing` |
| `sgt_crm_campaign` | SGT CRM-002 - CRM Campaign & Salesperson | `19.0.1.26.0` | `crm`, `hr`, `web`, `sales_team` |
| `sgt_crm_deal_timing` | SGT CRM-001 - Deal Stage & Total Age | `19.0.2.1.0` | `crm` |

## Lưu ý triển khai

1. Gắn hai thư mục `odoo1_addons` và `odoo2_addons` vào tham số `--addons-path` của từng cụm Odoo 19 tương ứng trong `odoo.conf` / `docker-compose.yml`.
2. Cập nhật danh sách ứng dụng (`Update Apps List`) với chế độ nhà phát triển và cài đặt theo thứ tự phụ thuộc.
3. Các khóa API tích hợp ngoài (ví dụ Gemini API trong `sgt_hrm_cv_scanner`) cần được cấu hình qua biến môi trường hoặc tham số hệ thống (`ir.config_parameter`) trước khi kích hoạt.
