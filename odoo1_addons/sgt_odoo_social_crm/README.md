# SGT Social CRM Deal - API Documentation

Addon REST API cho phép tiếp nhận thông tin khách hàng tiềm năng từ các nền tảng mạng xã hội (**Facebook** & **TikTok**) và tự động tạo hoặc cập nhật CRM Deal (`crm.lead`) trong Odoo 19.

---

## 1. Giao diện Tài liệu & Công cụ Kiểm thử Trực tiếp (Live Interactive Docs)

Bạn có thể mở giao diện tài liệu tương tác trực tiếp bằng trình duyệt tại:
```text
http://localhost:8070/social_deal/docs
```
Tính năng của trang Docs:
* Xem đầy đủ đặc tả Header, Request Body, Response Code.
* Công cụ **Live API Tester**: Cho phép nhập API Key, chỉnh sửa JSON payload và bấm **"Gửi Request"** để test trực tiếp mà không cần cài đặt thêm phần mềm.
* Mã mẫu sẵn có cho cURL, PowerShell, Python và JavaScript.

---

## 2. Thông tin Kết nối & Xác thực

| Thuộc tính | Giá trị |
| :--- | :--- |
| **Base URL** | `http://localhost:8070` |
| **Endpoint** | `/social_deal/create` |
| **HTTP Method** | `POST` (và `OPTIONS` cho CORS) |
| **Content-Type** | `application/json` |
| **Header Xác thực** | `X-API-Key: SGT-SOCIAL-2026-SECRET` |
| **CORS Origins** | `http://localhost:3000`, `http://localhost:5173`, `http://localhost:8070` |

> [!NOTE]
> Khóa API được quản lý trong Odoo tại `ir.config_parameter` với key `sgt_social_crm.api_key`.

---

## 3. Cấu trúc Request Body (JSON Schema)

| Trường (Field) | Kiểu | Bắt buộc | Mô tả |
| :--- | :--- | :---: | :--- |
| `x_social_platform` | string | **Bắt buộc** | Nền tảng: `"facebook"` hoặc `"tiktok"` |
| `x_social_profile_name` | string | **Bắt buộc** | Tên hiển thị của khách trên MXH |
| `x_social_external_id` | string | *Khuyên dùng* | ID duy nhất từ MXH (dùng để chống tạo trùng / cập nhật Deal) |
| `customer_name` | string | Tùy chọn | Họ và tên khách hàng (mặc định lấy `x_social_profile_name`) |
| `email` | string | Tùy chọn | Địa chỉ email (dùng để tìm/tạo `res.partner`) |
| `phone` | string | Tùy chọn | Số điện thoại liên hệ |
| `x_social_post_text` | string | Tùy chọn | Nội dung tin nhắn, bình luận hoặc bài viết |
| `x_social_profile_url` | string | Tùy chọn | Link trang cá nhân của khách |
| `x_social_post_url` | string | Tùy chọn | Link bài viết tương tác |
| `x_social_page_url` | string | Tùy chọn | Link Fanpage / Kênh mạng xã hội |

---

## 4. Các Quy tắc Xử lý Nghiệp vụ

1. **Chống trùng lặp (Idempotency):**
   * Nếu có `x_social_external_id` và đã tồn tại Deal tương ứng với `x_social_platform`, hệ thống sẽ cập nhật Deal đó (`"action": "update"`).
   * Nếu chưa có, hệ thống tạo mới một Deal (`"action": "create"`).
2. **Khách hàng (Contact):**
   * Tự động tìm kiếm Contact (`res.partner`) theo `email` hoặc `phone`. Nếu chưa tồn tại, tự động tạo mới Contact.
3. **Nhật ký tương tác (Social Interactions Log):**
   * Mỗi lần gọi API đều tự động ghi nhận một bản ghi log vào `sgt.social.log` và liên kết với CRM Deal tương ứng.

---

## 5. Mã Mẫu Gọi API

### PowerShell
```powershell
$headers = @{
    "X-API-Key" = "SGT-SOCIAL-2026-SECRET"
}
$body = @{
    x_social_platform     = "facebook"
    x_social_profile_name = "Nguyen Van A"
    x_social_profile_url  = "https://facebook.com/nguyenvana"
    x_social_post_url     = "https://facebook.com/example/posts/123"
    x_social_page_url     = "https://facebook.com/congtyabc"
    x_social_post_text    = "Toi muon hoi gia san pham A"
    x_social_external_id  = "FB-10001"
    customer_name         = "Nguyen Van A"
    email                 = "nguyenvana@example.com"
    phone                 = "0900000000"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8070/social_deal/create" `
    -Method POST -Headers $headers `
    -ContentType "application/json" `
    -Body $body
```

### cURL
```bash
curl -X POST "http://localhost:8070/social_deal/create" \
     -H "Content-Type: application/json" \
     -H "X-API-Key: SGT-SOCIAL-2026-SECRET" \
     -d '{
       "x_social_platform": "facebook",
       "x_social_profile_name": "Nguyen Van A",
       "x_social_profile_url": "https://facebook.com/nguyenvana",
       "x_social_post_url": "https://facebook.com/example/posts/123",
       "x_social_page_url": "https://facebook.com/congtyabc",
       "x_social_post_text": "Toi muon hoi gia san pham A",
       "x_social_external_id": "FB-10001",
       "customer_name": "Nguyen Van A",
       "email": "nguyenvana@example.com",
       "phone": "0900000000"
     }'
```

---

## 6. Định dạng Response

### Thành công (HTTP 200)
```json
{
  "success": true,
  "message": "Social Deal processed successfully.",
  "action": "create",
  "crm_lead_id": 158,
  "crm_lead_name": "Nguyen Van A - Facebook",
  "partner_id": 190,
  "social_platform": "facebook"
}
```

### Lỗi xác thực (HTTP 401)
```json
{
  "success": false,
  "error": "Missing X-API-Key header."
}
```
hoặc:
```json
{
  "success": false,
  "error": "Invalid API key."
}
```
