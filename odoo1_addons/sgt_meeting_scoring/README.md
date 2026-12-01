# Module SaigonTrade: Chấm Điểm Cuộc Họp B2B (Meeting Quality & Compliance Scoring)

## 1. Giới thiệu
Module `sgt_meeting_scoring` được phát triển trên nền tảng Odoo 19 phục vụ việc chuẩn hóa tác phong, nâng cao tính chuyên nghiệp và tính tuân thủ nhận diện thương hiệu của nhân sự SaigonTrade (SGT) trong các buổi làm việc, kết nối kinh doanh (B2B Business Matching) trực tuyến với khách hàng và đối tác trong nước/quốc tế.

## 2. Tính năng nổi bật
* **Nhúng Video trực tiếp:** Cho phép nhúng URL YouTube (iframe) hoặc liên kết video cuộc họp trực tiếp trên giao diện Odoo để vừa xem vừa chấm điểm.
* **Tự động trích xuất bằng chứng (Auto Snapshot):** Tự động bóc tách ảnh đại diện/khung hình từ video để lưu trữ bằng chứng minh bạch.
* **4 Tiêu chuẩn tác phong cốt lõi (Thang điểm 100):**
  1. **Đồng phục công ty (25đ):** Mặc đúng áo polo màu đỏ thương hiệu SaigonTrade có phối sọc trắng ở cổ/tay áo và logo SGT thêu ngực trái.
  2. **Thẻ đeo nhân sự (25đ):** Đeo dây thẻ đỏ SGT và phôi thẻ nhân viên có in logo SGT hiển thị trước ngực.
  3. **Logo công ty (25đ):** Logo SaigonTrade hiển thị rõ ràng trên màn hình.
  4. **Background công ty (25đ):** Bật đúng hình nền ảo (Virtual Background) nhận diện thương hiệu màu đỏ có hình ảnh Landmark 81, Bitexco TP.HCM và biểu tượng SGT.
* **Chấm điểm tự động bằng AI (AI Vision Engine):**
  - Nhận diện phân tích thị giác 4 tiêu chuẩn chỉ với 1 cú click chuột.
  - Tự động cộng điểm, xếp loại và đưa ra lời giải thích chi tiết.
* **Quy trình duyệt và Cảnh báo:**
  - Tự động tạo nhắc nhở (Activity) nếu điểm đánh giá dưới 70 để nhân sự kịp thời rút kinh nghiệm.
* **Báo cáo đa chiều:** Graph view và Pivot view phân tích tỷ lệ tuân thủ tác phong của nhân sự theo tháng/quý.

## 3. Cài đặt & Cập nhật
```bash
docker exec odoo19_01-odoo-1 odoo -c /etc/odoo/odoo.conf -d sgt_odoo_01 -i sgt_meeting_scoring --stop-after-init
```
