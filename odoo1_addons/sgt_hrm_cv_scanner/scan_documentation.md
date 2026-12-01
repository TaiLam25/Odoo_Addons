# TÀI LIỆU CÔNG NGHỆ VÀ QUY TRÌNH QUÉT HỒ SƠ (SCANNING PIPELINE)
## Module: `hrm_cv_scanner`

Tài liệu này mô tả chi tiết các công nghệ được sử dụng, kiến trúc hệ thống và quy trình kỹ thuật để thực hiện quét trực tiếp, nhận diện ký tự quang học (OCR) và trích xuất thông tin tự động từ CV (Hồ sơ xin việc) và CCCD (Căn cước công dân) trong module `hrm_cv_scanner` trên hệ thống Odoo.

---

## I. CÁC CÔNG NGHỆ SỬ DỤNG (TECHNOLOGY STACK)

Hệ thống kết hợp linh hoạt giữa các công nghệ Trí tuệ nhân tạo đám mây (Cloud AI), Trí tuệ nhân tạo cục bộ (Local LLM) và các giải thuật biểu thức chính quy truyền thống (Regex + Heuristics) để đảm bảo độ chính xác tối đa và khả năng hoạt động liên tục (ngay cả khi ngoại tuyến hoặc hết hạn mức API).

### 1. Xử lý Tập tin và Hình ảnh
* **Định dạng MIME tự động**: Xác định chính xác MIME type của tệp tải lên (`application/pdf`, `image/png`, `image/jpeg`, `image/webp`, `image/gif`) để truyền trực tiếp byte dữ liệu sang Google Gemini API.
* **PyMuPDF (Thư viện `fitz`)**: Được sử dụng để đọc cấu trúc tập tin PDF phục vụ cho bộ trích xuất văn bản thô ngoại tuyến hoặc bộ OCR cục bộ (trong luồng Regex/Tesseract fallback).
* **Pillow (`PIL`) & `io`**: Xử lý dữ liệu hình ảnh thô (đọc định dạng ảnh JPEG, PNG, WEBP, HEIC...) trước khi đưa vào các bộ nhận diện ký tự quang học.

### 2. Nhận dạng ký tự quang học và đọc tài liệu (OCR / Direct Document API)
Hệ thống hỗ trợ 2 tầng xử lý từ cao đến thấp:
* **Tầng 1 (Ưu tiên): Google Gemini API (`gemini-2.5-flash`)**
  * Sử dụng tính năng **Multimodal (Đa phương thức)** để phân tích trực tiếp tập tin gốc bao gồm cả file PDF (`application/pdf`) và hình ảnh (`image/png`, `image/jpeg`, `image/webp`) thông qua dữ liệu Base64 `inlineData`. 
  * Điều này giúp Gemini đọc cấu trúc text gốc trực tiếp của file PDF với độ chính xác 100%, đồng thời đọc ảnh chụp CCCD/CMND trực quan không cần thông qua bước render trung gian gây tốn tài nguyên máy chủ.
* **Tầng 2 (Dự phòng ngoại tuyến): Local OCR & Regex Fallback**
  * **Trích xuất Text**: Trích xuất văn bản thô từ tài liệu (PDF sử dụng PyMuPDF, hình ảnh sử dụng Tesseract OCR `pytesseract`).
  * **Phân tích Heuristics**: Áp dụng bộ lọc biểu thức chính quy tiếng Việt cục bộ và bộ dịch từ điển offline tự động để chuẩn hóa dữ liệu đầu ra.

### 3. Phân tích và Trích xuất thông tin (Parsing Engine)
* **Structured JSON Schema (Google Gemini)**: Cấu hình Gemini trả về cấu trúc JSON chuẩn với các trường thông tin nhân sự được định nghĩa trước (ngoại trừ trường phòng ban được bỏ qua để nhân sự chọn thủ công).
* **Local Regex Heuristics Engine**: Công cụ nội bộ tự biên soạn bằng biểu thức chính quy (Regular Expressions) để phân tích cú pháp tiếng Việt, định dạng số điện thoại, email, ngày tháng năm sinh, và địa chỉ dựa trên các từ khóa đặc trưng.
* **MRZ Name Alignments & Diacritics Recovery (Thuật toán khôi phục dấu)**

---

## II. CHI TIẾT QUY TRÌNH QUÉT HỒ SƠ (SCANNING PIPELINE)

Quy trình hoạt động được biểu diễn trực quan qua sơ đồ dưới đây:

```mermaid
flowchart TD
    A([Bắt đầu: Tải file lên Odoo]) --> B{Kiểm tra định dạng file}
    B -- Phân tích trực tiếp --> C{Kiểm tra Gemini API Key?}
    
    %% Nhánh Gemini
    C -- Có Key --> D[Gửi trực tiếp PDF/Ảnh gốc qua inlineData kèm MIME type phù hợp]
    D --> E[Gemini phân tích & trả về JSON thông tin sạch]
    
    %% Nhánh Fallback
    C -- Không có Key / Hết Quota 429 --> F[Kích hoạt Local Fallback ngoại tuyến]
    F --> G[Trích xuất text thô: PDF bằng PyMuPDF, Ảnh bằng Tesseract OCR]
    G --> H[Chạy bộ phân tích Regex & từ điển dịch offline cục bộ]
    H --> I[Khôi phục dấu tên qua dòng MRZ & Dọn rác địa chỉ thường trú/tạm trú]
    
    %% Nhánh Database Write
    E --> J[Dữ liệu các trường thông tin]
    I --> J
    
    J --> K{Kiểm tra dữ liệu cũ trên Form?}
    K -- Quét bổ sung (Sequential) --> L[Thực hiện Incremental Merge: Chỉ bổ sung trường trống, giữ nguyên trường đã có]
    K -- Quét mới hoàn toàn --> M[Ghi đè tất cả các trường]
    
    L & M --> N[Hiển thị lên Form xác nhận Odoo]
    N --> O([Kết thúc: Nhân sự chọn thủ công phòng ban và bấm Import sang HRM])
```

---

## III. CHI TIẾT TỪNG BƯỚC THỰC HIỆN TRONG SOURCE CODE

Quy trình quét được chia thành các giai đoạn cụ thể tương ứng với các tệp nguồn trong thư mục `addons/hrm_cv_scanner/utils/` và `addons/hrm_cv_scanner/models/`:

### Bước 1: Chuẩn bị payload và gửi trực tiếp qua Gemini API
* **Tệp thực hiện**: [cv_parser.py](/addons/hrm_cv_scanner/utils/cv_parser.py)
* **Hàm xử lý**: `parse_cv_file_via_vision(file_data, filename, additional_attachments=None, env=None)`
* **Chi tiết kỹ thuật**:
  1. Đọc dữ liệu tập tin chính và các tập tin bổ sung (`additional_attachments`).
  2. Dựa vào phần mở rộng của file để map với MIME type tương ứng (ví dụ: `.pdf` -> `application/pdf`, `.png` -> `image/png`).
  3. Mã hóa Base64 và truyền dữ liệu trong phần `inlineData` của đối tượng `parts` gửi sang Google Gemini API.
  4. Trực tiếp thu nhận và giải mã JSON phản hồi từ Gemini. Ghi nhận công cụ quét cụ thể lên Chatter của bản ghi.

### Bước 2: Ngoại tuyến Fallback (Local OCR & Regex)
* **Tệp thực hiện**: [text_extractor.py](/addons/hrm_cv_scanner/utils/text_extractor.py) và [cv_parser.py](/addons/hrm_cv_scanner/utils/cv_parser.py)
* **Chi tiết kỹ thuật**:
  1. Nếu Gemini API báo lỗi quota (429) ở tất cả các khóa cấu hình, hệ thống chuyển sang trích xuất văn bản thô cục bộ.
  2. Sử dụng PyMuPDF để bóc tách text thô từ PDF hoặc render PDF sang ảnh để chạy qua PyTesseract OCR.
  3. Dùng Regex lọc tìm email, số điện thoại, số CCCD, ngày cấp, ngày sinh, và địa chỉ.
  4. Áp dụng thuật toán khôi phục dấu của thẻ căn cước và dọn dẹp chuỗi địa chỉ thường trú/tạm trú trước khi trả về form.

### Bước 3: Lưu trữ và Trộn dữ liệu tăng dần (Incremental Merge)
* **Tệp thực hiện**: [hrm_cv_scan.py](/addons/hrm_cv_scanner/models/hrm_cv_scan.py)
* **Hàm xử lý**: `action_scan_cv(self)`
* **Chi tiết kỹ thuật**:
  1. Khi nhận kết quả phân tích, hệ thống kiểm tra dữ liệu đã có từ trước của bản ghi (phòng trường hợp nhân sự quét bổ sung thêm tài liệu).
  2. Duyệt qua từng trường, nếu trường hiện tại trên Odoo đã có dữ liệu và kết quả quét mới trả về giá trị rỗng, hệ thống sẽ **giữ nguyên dữ liệu cũ** thay vì ghi đè bằng giá trị rỗng.
