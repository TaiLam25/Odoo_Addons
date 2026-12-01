# SGT Odoo Task 9 - Batch Create Deal from Contacts

Module cho phép người dùng chọn nhiều Contact trong danh sách Contact (`res.partner`) và sử dụng Action **Tạo CRM Deal hàng loạt** để tạo các Deal/Cơ hội tương ứng trên CRM.

## Tính Năng Chính
1. **Action trên Contact list view**: Tích hợp Action *"Tạo CRM Deal hàng loạt"* khi chọn một hoặc nhiều Contact.
2. **Wizard linh hoạt**:
   - `Deal Name`: Tên Deal (bắt buộc)
   - `Amount`: Doanh thu dự kiến (`expected_revenue`)
   - `Event`: Chọn sự kiện liên kết (`event.event`)
   - `Event Location`: Tự động điền theo địa điểm của sự kiện hoặc người dùng nhập tùy chỉnh
   - `Notes`: Ghi chú chi tiết cho Deal
   - `Contacts`: Hiển thị danh sách các Contact đang được chọn
3. **Kiểm tra chống trùng lặp (Duplicate Validation)**:
   - **Trường hợp có Event**: Kiểm tra `partner_id + event_id`. Nếu Contact đã có Deal với cùng Event này thì không tạo thêm.
   - **Trường hợp không có Event**: Kiểm tra `partner_id + event_id=False + name`. Nếu Contact đã có Deal cùng tên thì không tạo thêm.
4. **Thông báo và Điều hướng trực quan**:
   - Nếu có Deal mới được tạo: Tự động mở danh sách hiển thị duy nhất các Deal vừa tạo trong lần chạy đó.
   - Nếu có Contact bị trùng: Hiển thị thông báo chi tiết số lượng và tên các Contact bị bỏ qua vì trùng lặp.
   - Nếu tất cả Contact đều bị trùng: Hiển thị cảnh báo rõ ràng, không tạo record thừa và không gây lỗi hệ thống.

## Cài Đặt và Cập Nhật
Sau khi copy module vào thư mục addons, thực hiện Update Apps List và cài đặt module `sgt_odoo_task9`.