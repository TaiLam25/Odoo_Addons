# CUSTOMER JOURNEY TRACKING ADDON (`sgt_customer_journey_tracking`)

Module theo dõi toàn diện hành trình khách hàng trên nền tảng Odoo 19 Enterprise/Community: từ giai đoạn phát sinh Lead, tạo hồ sơ Contact, quản lý Cơ hội (Deal), xác nhận Đơn bán hàng (Sale), phát hành Hóa đơn (Invoice) đến Mua hàng lặp lại (Repeat Purchase). Đồng thời cung cấp dòng thời gian (Timeline) trên hồ sơ khách hàng và báo cáo phân tích thời gian chuyển đổi, nhận diện điểm nghẽn (Bottlenecks) tự động.

---

## 1. Mục tiêu và Phạm vi

- **Công nghệ**: Odoo 19, Python, XML Views.
- **Mô hình hành trình**: `Lead → Contact → Deal → Sale → Invoice → Repeat Purchase`.
- **Mục tiêu chính**:
  1. Tự động ghi nhận lịch sử sự kiện theo thời gian thực (Events) phát sinh từ các nghiệp vụ chuẩn Odoo (`crm.lead`, `res.partner`, `sale.order`, `account.move`).
  2. Hiển thị dòng thời gian (Timeline) trực quan ngay trên hồ sơ khách hàng (`res.partner`) với đầy đủ mốc thời gian, loại sự kiện, người thực hiện và nút mở trực tiếp bản ghi nghiệp vụ nguồn.
  3. Đo lường thời gian chuyển đổi trung bình (theo Giờ và Ngày) giữa các bước hành trình của từng giao dịch.
  4. Tự động phân tích và chỉ điểm **Điểm nghẽn (Bottlenecks)** – giai đoạn tiêu tốn nhiều thời gian chờ nhất trong phễu bán hàng.

---

## 2. Danh sách Phụ thuộc (Dependencies)

Module chỉ sử dụng các phụ thuộc bắt buộc đã có sẵn trong hệ thống:
- `base`: Quản trị đối tác (`res.partner`), người dùng và phân quyền.
- `crm`: Quản trị Lead và Cơ hội kinh doanh (`crm.lead`).
- `sale`: Quản trị Đơn bán hàng và Báo giá (`sale.order`).
- `account`: Quản trị Hóa đơn bán hàng (`account.move`).
- `mail`: Quản lý thông báo và giao tiếp.

---

## 3. Cấu trúc Mô hình Dữ liệu (Models & Fields)

### 3.1. Model Sự kiện Hành trình: `sgt.customer.journey.event`
Lưu trữ toàn bộ dòng lịch sử sự kiện của khách hàng:
- `customer_id` (`res.partner`): Khách hàng liên quan.
- `stage`: Giai đoạn hành trình (`lead`, `contact`, `deal`, `sale`, `invoice`, `repeat_purchase`).
- `event_type`: Loại sự kiện nghiệp vụ (`lead_created`, `contact_linked`, `contact_created`, `deal_created`, `deal_stage_changed`, `deal_won`, `deal_lost`, `quotation_created`, `sale_confirmed`, `repeat_sale_confirmed`, `invoice_created`, `invoice_posted`, `invoice_paid`, `order_cancelled`).
- `name`: Tên chi tiết sự kiện hiển thị trên timeline.
- `record_model` & `record_id`: Cặp tham chiếu động đến bản ghi nguồn thực tế (Dynamic Reference).
- `record_ref`: Tên hiển thị thân thiện của bản ghi nguồn.
- `datetime`: Mốc thời gian thực tế sự kiện xảy ra.
- `user_id` (`res.users`): Người thực hiện thao tác.
- `lead_id` (`crm.lead`) & `order_id` (`sale.order`): Trường kỹ thuật liên kết giao dịch để tính toán chuỗi chuyển đổi chuẩn xác.
- Phương thức `action_open_record()`: Mở bản ghi nguồn an toàn, có cảnh báo nếu bản ghi đã bị xóa.

### 3.2. Model Chuyển đổi & Bottleneck: `sgt.customer.journey.transition`
Phục vụ báo cáo thời gian trung bình và nhận diện điểm nghẽn:
- `customer_id` (`res.partner`): Khách hàng.
- `transition_type`: Bước chuyển đổi:
  - `lead_to_contact`: 1. Lead → Contact
  - `contact_to_deal`: 2. Contact → Deal
  - `deal_to_sale`: 3. Deal → Sale (Chốt đơn)
  - `sale_to_invoice`: 4. Sale → Invoice (Hóa đơn)
  - `invoice_to_repeat`: 5. Invoice → Repeat Purchase (Tái mua)
- `from_stage` & `to_stage`: Giai đoạn bắt đầu và kết thúc.
- `start_datetime` & `end_datetime`: Hai mốc thời gian thực tế để tính khoảng cách.
- `duration_hours`: Thời gian chuyển đổi tính bằng Giờ (`group_operator="avg"`).
- `duration_days`: Thời gian chuyển đổi tính bằng Ngày (`group_operator="avg"`).
- `is_bottleneck`: Đánh dấu `True` nếu bước này có thời gian chờ trung bình kéo dài nhất toàn hệ thống.

---

## 4. Cơ chế Tự động Ghi nhận Event & Chống trùng lặp

1. **Ghi nhận tự động**:
   - Khi tạo Lead / Deal: ghi nhận sự kiện `lead_created` hoặc `deal_created`.
   - Khi gắn Contact vào Lead: ghi nhận `contact_linked`.
   - Khi Deal chuyển sang Won hoặc Lost: ghi nhận `deal_won` hoặc `deal_lost`.
   - Khi tạo Báo giá: ghi nhận `quotation_created`.
   - Khi Đơn hàng được xác nhận (`state='sale'`):
     - Nếu là đơn đầu tiên của khách: ghi nhận `sale_confirmed`.
     - Nếu khách hàng đã từng có đơn thành công trước đó: tự động phân loại thành `repeat_sale_confirmed` (Repeat Purchase).
   - Khi Hóa đơn vào sổ (`posted`): ghi nhận `invoice_posted`.
   - Khi Hóa đơn được thanh toán: ghi nhận `invoice_paid`.
2. **Nguyên tắc chống trùng lặp (Deduplication)**:
   - Các sự kiện mang tính trạng thái cuối (như `deal_won`, `sale_confirmed`, `invoice_posted`) chỉ được tạo một lần duy nhất cho mỗi bản ghi nguồn.
   - Thao tác cập nhật các trường không liên quan (như số điện thoại, ghi chú nội bộ) hoàn toàn không kích hoạt tạo event mới.
   - Nếu một thao tác gọi `write()` nhiều lần trong cùng một phiên xử lý, hàm `log_event()` tự động phát hiện và ngăn chặn trùng lặp trong phạm vi 60 giây.

---

## 5. Hướng dẫn Sử dụng Giao diện

### 5.1. Xem Timeline trên Hồ sơ Contact (`res.partner`)
1. Mở bất kỳ hồ sơ khách hàng nào trong **Liên hệ (Contacts)** hoặc từ CRM.
2. Tại form Contact, bấm vào tab **Hành trình khách hàng (Journey)**:
   - Thanh cảnh báo đầu trang hiển thị **Giai đoạn hành trình hiện tại** và huy hiệu **Khách hàng Thân thiết (Đã Mua lại)** nếu có.
   - Bảng **Dòng Thời Gian Sự Kiện**: hiển thị toàn bộ sự kiện theo thứ tự thời gian giảm dần với màu sắc trực quan (Lead màu xám, Contact màu xanh nhạt, Deal màu cam, Sale/Invoice màu xanh dương/xanh lá).
   - Nút **Xem bản ghi** (icon `fa-external-link`) trên từng dòng cho phép nhảy thẳng đến Lead, Đơn hàng hoặc Hóa đơn tương ứng.
   - Bảng **Thời Gian Chuyển Đổi Từng Giai Đoạn**: thống kê số ngày/giờ của từng bước chuyển đổi cho khách hàng này.

### 5.2. Xem Báo cáo Thời gian Trung bình & Điểm nghẽn (Bottlenecks)
1. Truy cập menu **CRM > Hành trình khách hàng > Báo cáo Chuyển đổi & Bottleneck** (hoặc trong mục **Báo cáo chung của CRM**).
2. Mặc định hệ thống mở dạng **Biểu đồ Cột (Graph Bar)**:
   - Trục hoành là 5 bước chuyển đổi hành trình.
   - Trục tung là Số ngày chuyển đổi trung bình. Cột cao nhất hiển thị rõ ràng đâu là **Điểm nghẽn lớn nhất (Bottleneck)** của doanh nghiệp.
3. Chuyển sang dạng **Ma trận (Pivot View)**:
   - Xem chi tiết thời gian trung bình (Giờ và Ngày) và số lượng giao dịch đã hoàn tất qua từng bước.
4. Chuyển sang dạng **Danh sách (List View)**:
   - Bật bộ lọc **"Điểm nghẽn (Bottlenecks)"** để xem danh sách toàn bộ các giao dịch đang bị tắc nghẽn ở bước kéo dài nhất.

---

## 6. Khởi tạo Lịch sử từ Dữ liệu Thực tế Sẵn có

Để đồng bộ toàn bộ dữ liệu lịch sử từ các Lead, Đơn hàng và Hóa đơn hiện có trong cơ sở dữ liệu:
1. Vào menu **CRM > Hành trình khách hàng > Lịch sử sự kiện (Events)**.
2. Bấm vào menu **Hành động (Action)** ở đầu trang > chọn **Đồng bộ Lịch sử Hành trình từ CRM & Bán hàng**.
3. Hệ thống sẽ quét toàn bộ dữ liệu thực tế trong DB và tự động tạo các event và mốc chuyển đổi chính xác tương ứng.

---

## 7. Các Giới hạn Kỹ thuật đã Xác định

- Nếu một Lead hoặc Đơn hàng không có thông tin khách hàng (`partner_id`), hệ thống sẽ không tạo event để tránh gán nhầm hành trình khách hàng.
- Mua hàng lặp lại (Repeat Purchase) yêu cầu tối thiểu 2 đơn bán hàng được xác nhận (`state='sale'`) cho cùng một khách hàng.
- Các bước chuyển đổi chỉ được tính toán khi có đủ cả hai mốc sự kiện bắt đầu và kết thúc với mốc kết thúc sau mốc bắt đầu.
