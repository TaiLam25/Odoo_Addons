# SGT Lead Source Tracking (Task 27 — Odoo 19)

Addon chuyên biệt theo dõi nguồn khách hàng (Facebook, TikTok, Website, Event, HubSpot, Referral), đo lường hiệu quả từng nguồn, quản lý chi phí chiến dịch tiếp thị và tự động tính toán chỉ số **CAC** (Customer Acquisition Cost) và **ROI** (Return on Investment) trên nền tảng Odoo 19.

---

## 1. Mục tiêu & Bối cảnh

- **Mục tiêu**: Theo dõi nguồn khách hàng từ các kênh đa dạng (Facebook, TikTok, Website, Event, HubSpot, Referral); đo lường chính xác hiệu quả chuyển đổi và doanh thu của từng nguồn khách hàng.
- **Công nghệ**: Odoo 19 CRM, Python 3, XML, JavaScript (OWL), Chart.js (`web.chartjs_lib`).
- **Nguồn dữ liệu**: Model `crm.lead` và `utm.campaign`, `utm.source`.
- **Đầu ra**: Dashboard phân tích tương tác, Báo cáo Pivot Report đa chiều, Graph views và quản lý chi phí chiến dịch.

---

## 2. Đáp ứng chi tiết các yêu cầu

### 2.1. Tracking nguồn và chiến dịch (Yêu cầu bắt buộc 2.1)
- **Tận dụng chuẩn Odoo 19**: `crm.lead` đã kế thừa `utm.mixin` nên đã có sẵn các trường `source_id` (`utm.source`), `campaign_id` (`utm.campaign`), `medium_id` (`utm.medium`). Module **không tạo trường trùng chức năng**, đảm bảo tính toàn vẹn và chuẩn mực của hệ thống.
- **Nguồn chuẩn cài sẵn**: Module nạp sẵn dữ liệu ban đầu (`data/utm_source_data.xml`) cho 6 nguồn chính:
  1. `Facebook`
  2. `TikTok`
  3. `Website`
  4. `Event`
  5. `HubSpot`
  6. `Referral`
- **Bổ sung trường Sự kiện**: Bổ sung trường `event_id` (`event.event`) trên `crm.lead` dành riêng cho các cơ hội tiếp cận qua sự kiện/hội thảo.
- **Giao diện thân thiện**: Kế thừa Form view, List view và Search view của CRM Lead để hiển thị rõ ràng Source, Campaign, Event, hỗ trợ bộ lọc nhanh và nhóm theo Nguồn/Chiến dịch.

### 2.2. Tổng hợp số liệu từ dữ liệu thực tế (Yêu cầu bắt buộc 2.2)
Tất cả các chỉ số được tính toán thời gian thực từ dữ liệu cơ hội trong hệ thống, không dùng dữ liệu giả lập:
- `source`: Nguồn tiếp thị của cơ hội.
- `campaign`: Chiến dịch tiếp thị liên kết.
- `leads`: Tổng số lượng Lead trong kỳ hoặc theo bộ lọc (`total_leads = len(leads)`).
- `won`: Số lượng Deal thành công có giai đoạn `stage_id.is_won = True`.
- `revenue`: Tổng doanh thu thực tế ghi nhận từ các Deal Won (`expected_revenue` của các cơ hội đã Won).
- `conversion_rate`: Tỷ lệ chuyển đổi = `(won / leads) * 100` (%).

### 2.3. Bộ lọc linh hoạt (Yêu cầu bắt buộc 2.3)
- **Lọc theo Thời gian**:
  - Các khoảng thời gian nhanh (Presets): *Hôm nay, Tuần này, Tháng này, Tháng trước, Quý này, Năm nay, Toàn bộ thời gian*.
  - Khoảng ngày tùy chọn (*Từ ngày* — *Đến ngày*).
- **Lọc theo Salesperson**: Cho phép quản lý lọc phân tích hiệu quả theo từng nhân viên kinh doanh cụ thể. Đối với nhân viên bán hàng thông thường, hệ thống tự động giới hạn hiển thị theo phân quyền Odoo.

### 2.4. Tính CAC và ROI khi có chi phí chiến dịch (Yêu cầu nâng cao 3)
- **Dữ liệu đầu vào**:
  - `cost`: Chi phí thực tế đầu tư cho chiến dịch được nhập trực tiếp trên `utm.campaign`.
  - `revenue`: Doanh thu thực tế từ các Deal Won liên kết với chiến dịch đó.
  - `won`: Số lượng Deal Won liên kết với chiến dịch đó.
- **Công thức tính toán**:
  - **CAC (Customer Acquisition Cost)**:
    $$\text{CAC} = \frac{\text{Chi phí chiến dịch (Cost)}}{\text{Số Deal Won}}$$
    *(Nếu chưa có Deal Won nào hoặc chi phí bằng 0, CAC = 0).*
  - **ROI (Return on Investment)**:
    $$\text{ROI} (\%) = \frac{\text{Doanh thu Won} - \text{Chi phí (Cost)}}{\text{Chi phí (Cost)}} \times 100$$
    *(Chỉ tính khi Chi phí > 0).*

---

## 3. Cấu trúc Addon

```
addons/sgt_lead_source_tracking/
├── __init__.py
├── __manifest__.py
├── README.md
├── data/
│   └── utm_source_data.xml               # Dữ liệu nguồn: Facebook, TikTok, Website, Event, HubSpot, Referral
├── models/
│   ├── __init__.py
│   ├── crm_lead.py                       # Kế thừa crm.lead (bổ sung event_id, helper)
│   ├── utm_campaign.py                   # Kế thừa utm.campaign (cost, cac, roi, metrics)
│   ├── lead_source_report.py             # Model SQL View crm.lead.source.report cho Pivot/Graph
│   └── lead_source_dashboard.py          # TransientModel tính toán KPI, bộ lọc, CAC/ROI cho Dashboard
├── security/
│   ├── ir.model.access.csv               # Phân quyền truy cập ACL chuẩn
│   └── lead_source_security.xml          # Record rules đa công ty & phân quyền nhân viên
├── static/
│   └── src/
│       ├── js/
│       │   └── lead_source_dashboard.js  # OWL Component Dashboard tương tác
│       ├── xml/
│       │   └── lead_source_dashboard.xml # OWL Template giao diện thẻ KPI, biểu đồ, bảng số liệu
│       └── scss/
│           └── lead_source_dashboard.scss# Định kiểu Scoped chuẩn Odoo 19
├── views/
│   ├── crm_lead_views.xml                # Form/List/Search views crm.lead
│   ├── utm_campaign_views.xml            # List/Form views utm.campaign (chi phí, CAC, ROI)
│   ├── lead_source_report_views.xml      # Pivot view, Graph view, Search view báo cáo
│   ├── dashboard_action.xml              # Actions (Client & Window actions)
│   └── menus.xml                         # Hệ thống Menu CRM -> Lead Source Tracking
└── tests/
    ├── __init__.py
    └── test_lead_source_tracking.py      # Bộ kiểm thử tự động Odoo
```

---

## 4. Hướng dẫn Cài đặt

### Cách 1: Cài đặt qua giao diện Odoo Backend
1. Đảm bảo thư mục `sgt_lead_source_tracking` nằm trong thư mục `addons` đã khai báo trong file cấu hình `odoo.conf`.
2. Đăng nhập Odoo với quyền Quản trị viên (Administrator).
3. Bật chế độ Nhà phát triển (Developer Mode) trong menu *Settings*.
4. Vào menu **Apps** -> Nhấn nút **Update Apps List** trên thanh điều hướng.
5. Tìm kiếm từ khóa: `sgt_lead_source_tracking` hoặc `SGT Lead Source Tracking`.
6. Nhấn nút **Activate** (Cài đặt).

### Cách 2: Cài đặt/Nâng cấp qua Docker CLI
```bash
# Nâng cấp module trên container Odoo
docker compose exec odoo odoo -u sgt_lead_source_tracking -d sgt_odoo_01 --stop-after-init
```

---

## 5. Hướng dẫn Sử dụng

Sau khi cài đặt thành công, vào ứng dụng **CRM**, bạn sẽ thấy nhóm menu mới **Lead Source Tracking** bao gồm 4 mục:

### 5.1. Dashboard Nguồn Khách Hàng (Client Action)
- **Menu**: `CRM` -> `Lead Source Tracking` -> `Dashboard Nguồn Khách Hàng`.
- **Chức năng**:
  - 6 thẻ KPI tổng quan: *Tổng số Leads, Deal Thành Công, Tỷ lệ Chuyển đổi (%), Doanh Thu Won, Chi Phí Chiến Dịch, CAC & ROI*.
  - Thanh bộ lọc tương tác: Chọn nhanh khoảng thời gian, từ ngày - đến ngày, lọc theo Salesperson, Source, Campaign.
  - 4 Biểu đồ Chart.js:
    1. So sánh Lead & Won theo Nguồn (Bar chart).
    2. Cơ cấu Tỷ trọng Leads theo Nguồn (Doughnut chart).
    3. Doanh thu Won theo Nguồn (Bar chart).
    4. Tỷ lệ Chuyển đổi (%) theo Nguồn (Bar chart).
  - Bảng tổng hợp hiệu quả từng nguồn (Facebook, TikTok, Website, Event, HubSpot, Referral) với nút mở nhanh danh sách Leads.
  - Bảng đánh giá chiến dịch với chi phí, CAC và ROI.

### 5.2. Báo cáo Nguồn & Chiến dịch (Pivot & Graph Report)
- **Menu**: `CRM` -> `Lead Source Tracking` -> `Báo cáo Nguồn & Chiến dịch`.
- **Chức năng**:
  - Mở trực tiếp giao diện **Pivot Table** chuẩn của Odoo:
    - Hàng (Rows): Nguồn (`source_id`), Chiến dịch (`campaign_id`).
    - Cột (Columns): Tháng tạo (`date_create:month`).
    - Chỉ số đo lường (Measures): Số lượng Leads, Số Deal Won, Doanh thu Won, Doanh thu dự kiến, Chi phí chiến dịch.
  - Chuyển đổi sang giao diện **Graph View** (Biểu đồ cột, đường xu hướng, biểu đồ tròn).
  - Hỗ trợ xuất dữ liệu ra Excel (nút Download XLSX chuẩn của Odoo).

### 5.3. Chiến dịch & Chi phí (CAC/ROI)
- **Menu**: `CRM` -> `Lead Source Tracking` -> `Chiến dịch & Chi phí (CAC/ROI)`.
- **Chức năng**:
  - Quản lý danh sách các chiến dịch (`utm.campaign`).
  - Cho phép người dùng nhập trực tiếp trường **Chi phí chiến dịch (Cost)** trên danh sách (editable list) hoặc trên form chiến dịch.
  - Hệ thống tự động tính toán và hiển thị: *Leads, Won, Tỷ lệ chuyển đổi (%), Doanh thu Won, CAC, ROI* tương ứng.
  - Smart buttons trên Form chiến dịch: xem nhanh các Leads hoặc các Deal Won thuộc chiến dịch đó.

### 5.4. Cơ hội CRM theo Nguồn
- **Menu**: `CRM` -> `Lead Source Tracking` -> `Cơ hội CRM theo Nguồn`.
- **Chức năng**: Xem danh sách toàn bộ cơ hội CRM được tự động nhóm sẵn theo Nguồn (`source_id`), dễ dàng theo dõi tình trạng xử lý của từng kênh.

---

## 6. Kiểm thử và Đối chiếu Nghiệm thu (Task 27)

| STT | Tiêu chí nghiệm thu theo Task 27 | Trạng thái | Chi tiết triển khai |
| :---: | :--- | :---: | :--- |
| 1 | **Theo dõi nguồn (source) & chiến dịch (campaign)** | ĐÃ HOÀN THÀNH | Sử dụng `source_id`, `campaign_id` từ `utm.mixin` trên `crm.lead`. Có sẵn 6 nguồn: Facebook, TikTok, Website, Event, HubSpot, Referral. |
| 2 | **Không tạo trường trùng lặp trong Odoo 19** | ĐÃ HOÀN THÀNH | Kiểm tra và tái sử dụng 100% các trường chuẩn của Odoo (`source_id`, `campaign_id`, `medium_id`), chỉ bổ sung `event_id` cho sự kiện. |
| 3 | **Tổng hợp chỉ số Leads, Won, Revenue, Conversion Rate** | ĐÃ HOÀN THÀNH | Tính trực tiếp từ dữ liệu thực tế trong `crm.lead` (`active_test=False`), không dùng số liệu giả lập hay nhập tay. |
| 4 | **Bộ lọc Thời gian & Salesperson** | ĐÃ HOÀN THÀNH | Hỗ trợ 7 preset thời gian, khoảng ngày tùy chỉnh, bộ lọc theo nhân viên kinh doanh với kiểm tra phân quyền. |
| 5 | **Yêu cầu nâng cao: Tính CAC & ROI khi có chi phí** | ĐÃ HOÀN THÀNH | Thêm trường `cost` trên `utm.campaign`. Tính đúng $\text{CAC} = \text{Cost} / \text{Won}$ và $\text{ROI} = ((\text{Revenue} - \text{Cost}) / \text{Cost}) \times 100$. Xử lý an toàn mẫu số = 0. |
| 6 | **Dashboard theo dõi nguồn khách hàng** | ĐÃ HOÀN THÀNH | Xây dựng bằng OWL Component chuẩn Odoo 19, 6 KPI cards, 4 biểu đồ Chart.js, bảng phân tích nguồn và chiến dịch. |
| 7 | **Báo cáo Pivot Report** | ĐÃ HOÀN THÀNH | Model SQL View `crm.lead.source.report` hỗ trợ Pivot đa chiều, Graph views (Bar, Line, Pie), Search view. |
| 8 | **Đồng nhất giao diện Backend Odoo 19** | ĐÃ HOÀN THÀNH | Sử dụng font, màu sắc, breadcrumb, XML views, Bootstrap, SCSS scoped `.o_lead_source_dashboard`, không sửa core Odoo. |
| 9 | **Addon độc lập & có thể cài đặt/nâng cấp** | ĐÃ HOÀN THÀNH | Thư mục `sgt_lead_source_tracking`, đầy đủ manifest, dependencies, security, data, views, static assets. |
