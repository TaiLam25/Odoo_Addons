# -*- coding: utf-8 -*-
import re
import unicodedata


def clean_stuck_words(text):
    if not text:
        return ""
    lower_chars = r"a-zàáâãèéêìíòóôõùúýỳỹỷọỏõóòọổỗốồộửữứừựảãáàạđêếềệểễâấầậẩẫăắằặẳẵôốồộổỗơớờợởỡ"
    upper_chars = r"A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝỲỸỶỌỎÕÓÒỌỔỖỐỒỘỬỮỨỪỰẢÃÁÀẠĐÊẾỀỆỂỄÂẤẦẬẨẪĂẮẰẶẲẴÔỐỒỘỔỖƠỚỜỢỞỠ"

    # 1. Tách chữ thường đi liền với chữ hoa (nghệPhần -> nghệ Phần)
    text = re.sub(rf"([{lower_chars}])([{upper_chars}])", r"\1 \2", text)

    # 2. Tách các cụm từ dính chữ phổ biến của Odoo HRM và tiếng Việt
    stuck_patterns = [
        (r"\bKỹsư\b", "Kỹ sư"),
        (r"\bKỹnăng\b", "Kỹ năng"),
        (r"\bCôngnghệ\b", "Công nghệ"),
        (r"\bPhầnmềm\b", "Phần mềm"),
        (r"\bGiớitính\b", "Giới tính"),
        (r"\bNgônngữ\b", "Ngôn ngữ"),
        (r"\blậptrình\b", "lập trình"),
        (r"\bngônngữ\b", "ngôn ngữ"),
        (r"\bnghềnghiệp\b", "nghề nghiệp"),
        (r"\bSinhviên\b", "Sinh viên"),
        (r"\bĐạihọc\b", "Đại học"),
        (r"\bTrườngĐạihọc\b", "Trường Đại học"),
        (r"\bthựctập\b", "thực tập"),
        (r"\bchuyênmôn\b", "chuyên môn"),
        (r"\bpháttriển\b", "phát triển"),
        (r"\bkinhnghiệm\b", "kinh nghiệm"),
        (r"dựán", "dự án"),
        (r"sửdụng", "sử dụng"),
        (r"vịtrí", "vị trí"),
        (r"đểáp", "để áp"),
        (r"Khảnăng", "Khả năng"),
        (r"ngữlập", "ngữ lập"),
        (r"trịcơ", "trị cơ"),
        (r"địnhhướng", "định hướng"),
        (r"bằngAI", "bằng AI"),
    ]
    for pattern, replacement in stuck_patterns:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    # 3. Tách chữ hoa đi liền chữ thường (ví dụ: THỊMAI -> THỊ MAI)
    text = re.sub(
        r"\b(THỊ|VĂN|MINH|HOÀNG|HỮU|ĐỨC|QUỐC|ANH|MẠNH|XUÂN|THÀNH|NGỌC|TIẾN|HẢI|PHƯƠNG|THUÝ|THU|HÀ)([A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝỲỸỶỌỎÕÓÒỌỔỖỐỒỘỬỮỨỪỰẢÃÁÀẠĐÊẾỀỆỂỄÂẤẦẬẨẪĂẮẰẶẲẴÔỐỒỘỔỖƠỚỜỢỞỠ]{2,})\b",
        r"\1 \2",
        text,
    )

    # 4. Phục hồi các từ công nghệ tiếng Anh viết dạng CamelCase bị tách nhầm
    tech_restores = [
        ("Git Hub", "GitHub"),
        ("My SQL", "MySQL"),
        ("Java Script", "JavaScript"),
        ("Web Socket", "WebSocket"),
        ("Chat GPT", "ChatGPT"),
        ("Post Man", "Postman"),
        ("React JS", "ReactJS"),
        ("ASP.NET", "ASP.NET"),
    ]
    for incorrect, correct in tech_restores:
        text = text.replace(incorrect, correct)

    return text


def remove_vietnamese_accents(text):
    """
    Loại bỏ toàn bộ dấu tiếng Việt và chuẩn hóa chuỗi để so sánh tên:
    - Xử lý 'đ'/'Đ' -> 'd'/'D'
    - Phân tách unicode NFD và loại bỏ combining diacritics
    - Chuyển thành lowercase, bỏ khoảng trắng thừa
    Ví dụ: 'Nguyễn Văn An' -> 'nguyen van an'
           'Nguyen Van An' -> 'nguyen van an'
           'LÂM ĐỨC TÀI'  -> 'lam duc tai'
           'Lam Duc Tai'  -> 'lam duc tai'
    """
    if not text:
        return ""
    text = str(text)
    # Xử lý đ và Đ vì NFD không tách nét gạch của đ
    text = text.replace("đ", "d").replace("Đ", "d")
    # Tách dấu bằng NFD
    nfd = unicodedata.normalize("NFD", text)
    # Bỏ các ký tự dấu
    text = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    # Chuẩn hóa khoảng trắng và chuyển chữ thường
    return re.sub(r"\s+", " ", text).strip().lower()


def normalize_phone_number(phone):
    """
    Chuẩn hóa số điện thoại phục vụ so sánh duplicate:
    - Chỉ giữ lại các chữ số
    - Chuyển đổi đầu số quốc tế (+84, 84, 840) thành đầu số 0 chuẩn Việt Nam
    - Bỏ qua chuỗi có độ dài < 7 số
    Ví dụ: '+84 345 607 142' -> '0345607142'
           '0345.607.142'     -> '0345607142'
           '84345607142'      -> '0345607142'
    """
    if not phone:
        return ""
    digits = re.sub(r"\D", "", str(phone))
    if digits.startswith("840") and len(digits) >= 12:
        digits = digits[2:]
    elif digits.startswith("84") and len(digits) >= 11:
        digits = "0" + digits[2:]
    return digits if len(digits) >= 7 else ""


def normalize_email(email):
    """
    Chuẩn hóa địa chỉ email:
    - Strip khoảng trắng
    - Chuyển sang chữ thường
    """
    if not email:
        return ""
    return str(email).strip().lower()
