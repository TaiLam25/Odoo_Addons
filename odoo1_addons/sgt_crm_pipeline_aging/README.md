# SGT CRM Sales Pipeline Aging Report (Task 29)

Addon Odoo 19 phục vụ theo dõi, báo cáo tuổi thọ của Deal trong phễu bán hàng (Sales Pipeline) và tự động cảnh báo Deal bị "ngâm" quá lâu tại một giai đoạn (stage) vượt hạn mức SLA.

---

## 1. TÍNH NĂNG CHÍNH

1. **Lưu vết thời điểm vào giai đoạn (`entered_stage_date`)**:
   - Tự động ghi nhận mốc ngày giờ khi Deal chuyển sang giai đoạn mới hoặc khi vừa được tạo.
   - Hỗ trợ thời gian ân hạn (Grace Period 60 phút): Nếu người dùng kéo nhầm stage rồi kéo lại stage cũ trong vòng 60 phút thì giữ nguyên mốc thời gian ban đầu.

2. **Cấu hình hạn mức SLA theo từng Giai đoạn (`crm.stage.max_days`)**:
   - Mỗi giai đoạn kinh doanh có thể đặt số ngày tối đa cho phép (ví dụ: Mới: 3 ngày, Đủ điều kiện: 7 ngày, Đề xuất: 10 ngày).
   - Cho phép chỉ định riêng Quản lý phụ trách nhận cảnh báo (`alert_manager_id`) cho từng giai đoạn.

3. **Tính toán tuổi thọ & Trạng thái quá hạn (`crm.lead`)**:
   - `stage_age_days`: Số ngày thực tế Deal đã nằm tại giai đoạn hiện tại.
   - `is_stage_overdue`: Đánh dấu tự động khi `stage_age_days > max_days`.
   - `overdue_days`: Số ngày quá hạn.
   - `aging_bracket`: Phân loại nhóm tuổi (0-7 ngày, 8-14 ngày, 15-30 ngày, Trên 30 ngày) phục vụ phân tích.
   - `stage_status_label`: Nhãn trạng thái hiển thị in đậm (QUÁ HẠN / TRONG HẠN / ĐÃ KẾT THÚC).

4. **Báo cáo đa chiều (CRM > Báo cáo > Báo cáo tuổi thọ Pipeline)**:
   - **Pivot View**: Ma trận phân tích 2 chiều giữa Giai đoạn và Nhân viên kinh doanh, phân nhóm theo Khoảng tuổi và tổng hợp Doanh thu kỳ vọng.
   - **Graph View**: Biểu đồ cột chồng (Stacked Bar) biểu diễn trực quan phân bổ tuổi thọ và số lượng deal quá hạn theo từng giai đoạn.
   - **List View**: Danh sách chi tiết hỗ trợ gom nhóm và lọc nhanh các deal quá hạn, hiển thị màu đỏ cảnh báo (`decoration-danger`).

5. **Tính năng nâng cao: Scheduled Action & Cảnh báo tự động**:
   - Tự động chạy hàng ngày (06:00 sáng).
   - Tự động quét các Deal bị quá hạn SLA và sinh hoạt động `mail.activity` (To-Do) giao cho Quản lý kinh doanh (Sales Manager).
   - Chống tạo trùng lặp cảnh báo trong cùng một ngày.

6. **Tuân thủ quy tắc giao diện**:
   - Giao diện chuẩn Odoo 19 gốc.
   - Không sử dụng icon FontAwesome (`fa-*`).
   - Không sử dụng chữ in nghiêng (`italic`, `<i>`, `<em>`).
   - Các thông tin quan trọng được in đậm (`bold="1"`, `fw-bold`, `<b>`).

---

## 2. HƯỚNG DẪN CÀI ĐẶT

### Bước 1: Cài đặt module qua dòng lệnh
```bash
docker exec odoo19_01-odoo-1 odoo -i sgt_crm_pipeline_aging -d sgt_odoo_01 --stop-after-init
```

### Bước 2: Khởi động lại container Odoo
```bash
docker compose restart odoo
```

---

## 3. HƯỚNG DẪN SỬ DỤNG

1. **Cấu hình SLA cho Stage**:
   - Vào **CRM > Cấu hình > Giai đoạn (Stages)**.
   - Mở một giai đoạn (ví dụ: *Qualified*).
   - Nhập **Số ngày tối đa (SLA)** (ví dụ: 7) và chọn **Quản lý nhận cảnh báo** nếu muốn.

2. **Xem Báo cáo tuổi thọ Pipeline**:
   - Vào **CRM > Báo cáo > Báo cáo tuổi thọ Pipeline**.
   - Chuyển đổi giữa các chế độ xem: **Bảng Pivot**, **Biểu đồ Cột**, **Danh sách Chi tiết**.
   - Dùng bộ lọc nhanh: **Deal quá hạn**, **Deal trong hạn**, hoặc lọc theo **Khoảng tuổi**.

3. **Chạy thủ công Scheduled Action**:
   - Vào **Thiết lập > Kỹ thuật > Tự động hóa > Hành động định kỳ (Scheduled Actions)**.
   - Tìm job: **CRM: Cập nhật tuổi thọ Pipeline và Cảnh báo quá hạn**.
   - Bấm **Chạy thủ công (Run Manually)** để hệ thống quét và sinh hoạt động cảnh báo ngay lập tức.
