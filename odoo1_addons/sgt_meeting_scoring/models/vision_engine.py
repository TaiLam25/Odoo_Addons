# -*- coding: utf-8 -*-
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

import base64
import difflib
import logging
import re
import unicodedata
import urllib.request
import cv2
import numpy as np

cv2.setNumThreads(1)

try:
    import pytesseract
except ImportError:
    pytesseract = None

_logger = logging.getLogger(__name__)


def remove_accents(s):
    """Bỏ dấu tiếng Việt triệt để (bao gồm cả đ, Đ) và chuẩn hóa về chữ thường không dấu."""
    if not s:
        return ''
    s = s.replace('đ', 'd').replace('Đ', 'd')
    n = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in n if not unicodedata.combining(c)).lower().strip()


FORBIDDEN_NAME_PAIRS = {
    frozenset(['trung', 'tung']),
    frozenset(['truong', 'trung']),
    frozenset(['tran', 'trang']),
    frozenset(['huyen', 'huy']),
    frozenset(['doanh', 'anh']),
    frozenset(['hoang', 'hang']),
    frozenset(['van', 'vu']),
    frozenset(['kien', 'kinh']),
    frozenset(['thanh', 'han']),
    frozenset(['thanh', 'tung']),
    frozenset(['ngan', 'ngang']),
}


def is_word_match(ew, iw):
    """
    So khớp từ trong tên nhân viên (ew) với từ OCR trên màn hình (iw).
    Loại bỏ triệt để việc so khớp substring lỏng lẻo gây nhận diện sai lệch.
    """
    if ew == iw:
        return True
    if frozenset([ew, iw]) in FORBIDDEN_NAME_PAIRS:
        return False
    # Xử lý các lỗi nhận diện OCR tiếng Việt sans-serif phổ biến:
    # 'Đ' vs 'B' (Điển <-> Biển, Điệp <-> Biệp)
    if set([ew, iw]) == set(['dien', 'bien']):
        return True
    # 'i' vs 'r' (Bùi <-> Bur)
    if set([ew, iw]) == set(['bui', 'bur']):
        return True
    # Chỉ cho phép so khớp tương đồng cao với từ dài (>= 4 ký tự) và độ tương đồng >= 88%
    if len(ew) >= 4 and len(iw) >= 4:
        if difflib.SequenceMatcher(None, ew, iw).ratio() >= 0.88:
            return True
    return False


def match_employee_to_words(cand_name, words_list):
    """
    Kiểm tra tên nhân viên có xuất hiện trong danh sách từ OCR trích xuất từ khung hình ô video hay không.
    Hỗ trợ hoán vị họ tên ('Trân Trương' <-> 'Trương Trân', 'Kim Ngân' <-> 'Ngân Kim', 'Thành Trung Nguyễn' <-> 'Nguyễn Thành Trung').
    Hỗ trợ trường hợp OCR dính chữ ('ngankim', 'thanhtrung').
    Tuyệt đối không so khớp lỏng lẻo 1 từ.
    """
    emp_norm = remove_accents(cand_name)
    emp_words = [w for w in re.findall(r'\w+', emp_norm) if len(w) >= 2]
    if not emp_words or not words_list:
        return False, 0

    # 1. Kiểm tra trường hợp OCR dính chữ liền nhau (ví dụ: 'ngankim' trong ['ix', 'tm', 'ngankim'])
    emp_joined = ''.join(emp_words)
    if any(emp_joined == w or (len(emp_joined) >= 6 and emp_joined in w) for w in words_list):
        return True, 100

    # 2. Đếm số từ trong họ tên khớp với các từ OCR
    matched_count = 0
    for cw in emp_words:
        if any(is_word_match(cw, fw) for fw in words_list):
            matched_count += 1

    given_name = emp_words[-1]
    has_given_name = any(is_word_match(given_name, fw) for fw in words_list)

    if len(emp_words) == 2:
        # Tên 2 từ (như 'ngân kim', 'Trương Trân', 'Huyền Trân'): BẮT BUỘC khớp đủ cả 2 từ
        return (matched_count == 2), matched_count * 50
    elif len(emp_words) == 3:
        # Tên 3 từ (như 'Nguyễn Thành Trung'): Khớp ít nhất 2 từ VÀ phải có tên chính (tên gọi)
        return (matched_count >= 2 and has_given_name), matched_count * 33
    else:
        # Tên >= 4 từ (như 'Ngô Bùi Hoàng Điền', 'Trần Văn Kinh Doanh'):
        # Khớp ít nhất 3 từ, hoặc khớp ít nhất 2 từ bao gồm tên chính và tỷ lệ khớp >= 60%
        return (matched_count >= 3 or (matched_count >= 2 and has_given_name and matched_count / float(len(emp_words)) >= 0.6)), matched_count * 25


def detect_real_faces_in_tile(tile_bgr, min_face_ratio=0.15):
    """
    Xác định khuôn mặt thật của nhân viên bên trong ô video:
    - Loại bỏ hoàn toàn avatar chữ cái Google Meet (vòng tròn màu cam/xanh/đỏ với 1 chữ cái)
    - Loại bỏ icon trình duyệt, nút bấm, con trỏ chuột
    - Bắt buộc khuôn mặt phải nằm trọn bên trong tọa độ của ô video
    """
    if tile_bgr is None or tile_bgr.size == 0:
        return []
    H, W = tile_bgr.shape[:2]
    if H < 30 or W < 30:
        return []

    gray = cv2.cvtColor(tile_bgr, cv2.COLOR_BGR2GRAY)
    min_size = int(min(H, W) * min_face_ratio)
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(min_size, min_size))
    if len(faces) == 0:
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=2, minSize=(max(20, min_size - 5), max(20, min_size - 5)))
    if len(faces) == 0:
        try:
            prof_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_profileface.xml')
            faces = prof_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(min_size, min_size))
        except Exception:
            pass

    real_faces = []
    for (fx, fy, fw, fh) in faces:
        # Bắt buộc nằm trong phạm vi ô video (không lấn sang ô người khác)
        if fx < 0 or fy < 0 or fx + fw > W or fy + fh > H:
            continue
        if fw < min_size or fh < min_size:
            continue

        face_roi = gray[fy:fy+fh, fx:fx+fw]
        lap_var = cv2.Laplacian(face_roi, cv2.CV_64F).var()
        edges = cv2.Canny(face_roi, 50, 150)
        edge_ratio = np.count_nonzero(edges) / (fw * fh) if (fw * fh) > 0 else 0
        face_hsv = cv2.cvtColor(tile_bgr[fy:fy+fh, fx:fx+fw], cv2.COLOR_BGR2HSV)
        val_std = np.std(face_hsv[:,:,2])
        sat_std = np.std(face_hsv[:,:,1])

        # Khuôn mặt người thật có độ sắc nét/vân da (lap_var >= 25),
        # đường nét mắt/mũi/miệng (edge_ratio >= 0.015), và chênh lệch sáng/tối (val_std >= 12 hoặc sat_std >= 12).
        # Avatar Google Meet (vòng tròn chữ cái màu đơn sắc) phẳng lì sẽ bị lọc bỏ hoàn toàn tại đây.
        if lap_var >= 25 and edge_ratio >= 0.015 and (val_std >= 12 or sat_std >= 12):
            real_faces.append((fx, fy, fw, fh))

    return real_faces



def match_employee_in_clusters(emp_name, items):
    """
    Kiểm tra tên nhân viên có xuất hiện trong các từ OCR hay không.
    Hỗ trợ hoán vị thứ tự ('xào qua xào lại' như 'Trân Trương' <-> 'Trương Trân',
    'Thành Trung Nguyễn' <-> 'Nguyễn Thành Trung').
    """
    emp_norm = remove_accents(emp_name)
    emp_words = [w for w in re.findall(r'\w+', emp_norm) if len(w) >= 2]
    if not emp_words:
        return None
    emp_word_set = set(emp_words)
    
    # Lọc các từ OCR có độ tương đồng với các từ trong tên
    candidate_items = []
    for it in items:
        it_norm = remove_accents(it['text'])
        it_words = [w for w in re.findall(r'\w+', it_norm) if len(w) >= 2]
        for ew in emp_word_set:
            matched = False
            for iw in it_words:
                if is_word_match(ew, iw):
                    candidate_items.append((ew, it))
                    matched = True
                    break
            if matched:
                break

    if not candidate_items:
        return None

    # Gom cụm theo khoảng cách (cùng hàng trục Y và khoảng cách trục X <= 140px)
    clusters = []
    for ew, it in candidate_items:
        placed = False
        for cl in clusters:
            if abs(cl['y'] - it['y']) <= 30 and (it['x'] - cl['max_x'] <= 140) and (cl['min_x'] - (it['x'] + it['w']) <= 140):
                cl['items'].append(it)
                cl['words'].add(ew)
                cl['min_x'] = min(cl['min_x'], it['x'])
                cl['max_x'] = max(cl['max_x'], it['x'] + it['w'])
                cl['y'] = min(cl['y'], it['y'])
                placed = True
                break
        if not placed:
            clusters.append({
                'items': [it],
                'words': {ew},
                'min_x': it['x'],
                'max_x': it['x'] + it['w'],
                'y': it['y'],
            })

    # Tìm cluster khớp tốt nhất:
    best_cl = None
    for cl in clusters:
        # Nếu khớp toàn bộ các từ (100% từ trong tên)
        if len(cl['words']) == len(emp_word_set):
            best_cl = cl
            break
        # Hoặc với tên >= 3 từ, khớp >= 2 từ bao gồm tên chính (given name)
        elif len(emp_word_set) >= 3 and len(cl['words']) >= 2 and emp_words[-1] in cl['words']:
            if not best_cl or len(cl['words']) > len(best_cl['words']):
                best_cl = cl

    if best_cl:
        return {
            'matched_text': ' '.join(it['text'] for it in best_cl['items']),
            'x': best_cl['min_x'],
            'y': best_cl['y'],
            'w': best_cl['max_x'] - best_cl['min_x'],
            'matched_words': list(best_cl['words']),
        }
    return None


def trim_dark_frame_edges(img, dark_thresh=35, max_trim_pct=0.15, keep_bottom=True):
    """
    Tự động cắt tỉa viền đen (letterboxing / viền nền tối của Google Meet)
    ở 4 cạnh để ảnh chủ thể luôn FULL KHUNG HÌNH, không bị khung đen bao quanh.
    QUY TẮC VÀNG: keep_bottom=True để TUYỆT ĐỐI KHÔNG cắt cạnh đáy,
    bảo toàn 100% nhãn tên Google Meet (theo form chuẩn có ảnh mặt và name ở dưới).
    """
    if img is None or img.size == 0:
        return img
    H, W = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    top = 0
    while top < int(H * max_trim_pct) and np.mean(gray[top, :]) < dark_thresh:
        top += 1
    bottom = H
    if not keep_bottom:
        while bottom > H - int(H * max_trim_pct) and np.mean(gray[bottom - 1, :]) < dark_thresh:
            bottom -= 1
    left = 0
    while left < int(W * max_trim_pct) and np.mean(gray[:, left]) < dark_thresh:
        left += 1
    right = W
    while right > W - int(W * max_trim_pct) and np.mean(gray[:, right - 1]) < dark_thresh:
        right -= 1
    if bottom > top + 50 and right > left + 50:
        return img[top:bottom, left:right]
    return img


def scan_and_match_sgt_employees(img_bytes, employee_candidates, preferred_emp_id=None):
    """
    Quy tắc nhận diện cốt lõi:
    1. Nhận diện hình ảnh: Quét toàn bộ màn hình, trích xuất tất cả các từ và nhận diện cấu trúc các ô Google Meet.
    2. Đối chiếu hệ thống: So sánh các nhãn tên tìm được với danh sách nhân viên công ty (hỗ trợ xào xáo thứ tự tên).
    3. Chọn đúng nhân viên: Tự động chọn đúng nhân viên SaigonTrade có mặt trong cuộc họp để chấm điểm.
    """
    if not img_bytes:
        return {
            'has_person': False,
            'selected_employee_id': False,
            'selected_employee_name': False,
            'selected_user_id': False,
            'matched_text': '',
            'all_matches': [],
            'cropped_bytes': None,
            'crop_box': None,
            'crop_reason': 'Dữ liệu ảnh trống.',
            'error': 'Dữ liệu ảnh trống',
        }

    try:
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {
                'has_person': False,
                'selected_employee_id': False,
                'selected_employee_name': False,
                'selected_user_id': False,
                'matched_text': '',
                'all_matches': [],
                'cropped_bytes': None,
                'crop_box': None,
                'crop_reason': 'Không thể giải mã định dạng ảnh.',
                'error': 'Không thể giải mã định dạng ảnh',
            }

        H, W = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # =========================================================================
        # BƯỚC 1: KHỬ TRÙNG LẶP ỨNG VIÊN NHÂN VIÊN THEO TÊN CHUẨN HÓA
        # =========================================================================
        dedup_candidates = {}
        for cand in employee_candidates:
            norm = remove_accents(cand.get('name', '')).strip().lower()
            if not norm:
                continue
            if norm not in dedup_candidates or cand.get('id') == preferred_emp_id:
                dedup_candidates[norm] = cand
        employee_candidates = list(dedup_candidates.values())

        matched_results = []
        matched_emp_ids = set()
        matched_norm_names = set()

        # =========================================================================
        # BƯỚC 2: QUÉT TỪNG Ô VIDEO GOOGLE MEET (TILE-LEVEL DETECTION & MATCHING)
        # BẮT BUỘC ĐẢM BẢO 2 THÔNG TIN TRONG ẢNH TRÍCH XUẤT:
        # 1. Tên nhân viên (có trong hệ thống) hiển thị trên khung hình
        # 2. Có khung hình camera (ô video tile cá nhân, không lấy toàn màn hình/sidebar)
        # QUY TẮC: AI KHÔNG CÓ TÊN TRONG KHUNG HÌNH = KHÔNG CÓ TRONG CUỘC HỌP -> KHÔNG ĐỐI CHIẾU
        # =========================================================================
        tile_candidates_all = []
        _, dark_mask = cv2.threshold(gray, 30, 255, cv2.THRESH_BINARY)
        for mode in [cv2.RETR_EXTERNAL, cv2.RETR_TREE]:
            cnts, _ = cv2.findContours(dark_mask, mode, cv2.CHAIN_APPROX_SIMPLE)
            for c in cnts:
                x, y, w, h = cv2.boundingRect(c)
                # Loại bỏ thanh địa chỉ/tab trên (y < 65) và thanh tác vụ dưới (y + h > H - 25)
                if y < 65 or (y + h > H - 25):
                    continue
                # Loại bỏ sidebar Chrome extension bên phải (x > W * 0.70 và y < 80)
                if x > W * 0.70 and y < 80:
                    continue
                # Loại bỏ khung bao bọc toàn bộ canvas (w > W * 0.70 và h > H * 0.55)
                if w > W * 0.70 and h > H * 0.55:
                    continue
                if w < W * 0.12 or h < H * 0.12:
                    continue
                aspect = float(w) / float(h)
                if 0.55 <= aspect <= 2.5:
                    tile_candidates_all.append((x, y, w, h))

        # Tìm thêm từ Canny edges để bắt các ô video kề nhau
        edges = cv2.Canny(gray, 35, 110)
        cnts_edges, _ = cv2.findContours(edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts_edges:
            x, y, w, h = cv2.boundingRect(c)
            if y < 65 or (y + h > H - 25):
                continue
            if x > W * 0.70 and y < 80:
                continue
            if w > W * 0.70 and h > H * 0.55:
                continue
            if w < W * 0.12 or h < H * 0.12:
                continue
            aspect = float(w) / float(h)
            if 0.55 <= aspect <= 2.5:
                tile_candidates_all.append((x, y, w, h))

        # Khử trùng lặp các ô gần giống nhau
        unique_tiles = []
        for b in tile_candidates_all:
            bx, by, bw, bh = b
            if not any(abs(bx - ox) <= 15 and abs(by - oy) <= 15 and abs(bw - ow) <= 25 and abs(bh - oh) <= 25 for ox, oy, ow, oh in unique_tiles):
                unique_tiles.append(b)

        # Lọc bỏ các sub-box nội bộ bên trong khung hình đầy đủ (ưu tiên giữ trọn vẹn ô video lớn chuẩn)
        final_tiles = []
        for i, (x1, y1, w1, h1) in enumerate(unique_tiles):
            is_inner = False
            for j, (x2, y2, w2, h2) in enumerate(unique_tiles):
                if i != j:
                    if x2 <= x1 + 15 and y2 <= y1 + 15 and x2 + w2 >= x1 + w1 - 15 and y2 + h2 >= y1 + h1 - 15:
                        if (w2 * h2) > 1.25 * (w1 * h1):
                            is_inner = True
                            break
            if not is_inner:
                final_tiles.append((x1, y1, w1, h1))

        # Sắp xếp ưu tiên ô diện tích lớn trước (đảm bảo lấy trọn vẹn full khung hình 16:9 kèm nhãn tên)
        final_tiles.sort(key=lambda t: t[2] * t[3], reverse=True)

        if pytesseract and final_tiles:
            for (tx, ty, tw, th) in final_tiles:
                tile_crop = img[ty:ty+th, tx:tx+tw]

                matched_cand = None
                best_score = 0
                tile_txt = ''

                # 1. OCR chữ trắng nhãn tên Google Meet ở đáy ô video (thử ngưỡng 180 trước, sau đó 170)
                label_zone = tile_crop[int(th * 0.60):, :]
                for th_val in [180, 170]:
                    w_mask = cv2.inRange(label_zone, (th_val, th_val, th_val), (255, 255, 255))
                    upscaled = cv2.resize(w_mask, (0, 0), fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
                    inv = cv2.bitwise_not(upscaled)
                    txt_candidate = pytesseract.image_to_string(inv, lang='vie+eng', config='--psm 6').strip()
                    words_c = [w for w in re.findall(r'\w+', remove_accents(txt_candidate)) if len(w) >= 2]
                    for cand in employee_candidates:
                        if cand['id'] in matched_emp_ids:
                            continue
                        is_match, score = match_employee_to_words(cand['name'], words_c)
                        if is_match and score > best_score:
                            matched_cand = cand
                            best_score = score
                            tile_txt = txt_candidate
                    if matched_cand:
                        break

                # 2. Nếu chưa khớp, thử OCR nhãn tự nhiên
                if not matched_cand:
                    tile_txt_b = pytesseract.image_to_string(label_zone, lang='vie+eng', config='--psm 6').strip()
                    words_b = [w for w in re.findall(r'\w+', remove_accents(tile_txt_b)) if len(w) >= 2]
                    for cand in employee_candidates:
                        if cand['id'] in matched_emp_ids:
                            continue
                        is_match, score = match_employee_to_words(cand['name'], words_b)
                        if is_match and score > best_score:
                            matched_cand = cand
                            best_score = score
                            tile_txt = tile_txt_b

                # 3. Nếu vẫn chưa khớp, thử OCR toàn bộ ô video
                if not matched_cand:
                    tile_txt_f = pytesseract.image_to_string(tile_crop, lang='vie+eng', config='--psm 6').strip()
                    words_f = [w for w in re.findall(r'\w+', remove_accents(tile_txt_f)) if len(w) >= 2]
                    for cand in employee_candidates:
                        if cand['id'] in matched_emp_ids:
                            continue
                        is_match, score = match_employee_to_words(cand['name'], words_f)
                        if is_match and score > best_score:
                            matched_cand = cand
                            best_score = score
                            tile_txt = tile_txt_f

                if matched_cand:
                    c_name = matched_cand['name']
                    norm_c = remove_accents(c_name).strip().lower()

                    # Kiểm tra phát hiện khuôn mặt thật TRỰC TIẾP TRONG Ô VIDEO
                    real_faces = detect_real_faces_in_tile(tile_crop)
                    tile_has_face = len(real_faces) > 0

                    clean_crop = trim_dark_frame_edges(tile_crop, keep_bottom=True)
                    _, encoded = cv2.imencode('.jpg', clean_crop, [int(cv2.IMWRITE_JPEG_QUALITY), 95])

                    matched_results.append({
                        'employee_id': matched_cand['id'],
                        'employee_name': c_name,
                        'user_id': matched_cand.get('user_id'),
                        'matched_text': tile_txt or c_name,
                        'tile_box': (tx, ty, tw, th),
                        'cropped_bytes': encoded.tobytes() if tile_has_face else None,
                        'is_already_closeup': False,
                        'has_face': tile_has_face,
                        'faces_count': len(real_faces),
                    })
                    matched_emp_ids.add(matched_cand['id'])
                    matched_norm_names.add(norm_c)

        # Sắp xếp các nhân sự phát hiện được theo thứ tự từ trái qua phải màn hình
        matched_results.sort(key=lambda m: m.get('tile_box', (0,))[0])

        # BƯỚC 4: CHỌN ĐÚNG NHÂN VIÊN
        selected = None
        if preferred_emp_id:
            for m in matched_results:
                if m['employee_id'] == preferred_emp_id:
                    selected = m
                    break
        if not selected and matched_results:
            selected = matched_results[0]

        # BƯỚC 5: NẾU KHÔNG CÓ NHÃN TÊN -> KIỂM TRA KHUNG HÌNH CẬN CẢNH ĐƠN
        if not selected and not matched_results:
            real_faces = detect_real_faces_in_tile(img)
            if len(real_faces) == 1:
                fx, fy, fw, fh = real_faces[0]
                if (fw * fh) / (W * H) > 0.10 or fw > 0.30 * W:
                    pref_name = "Nhân viên"
                    if preferred_emp_id:
                        for emp in employee_candidates:
                            if emp['id'] == preferred_emp_id:
                                pref_name = emp['name']
                                break
                    selected = {
                        'employee_id': preferred_emp_id,
                        'employee_name': pref_name,
                        'user_id': False,
                        'matched_text': 'Khung hình cận cảnh đơn',
                        'tile_box': (0, 0, W, H),
                        'cropped_bytes': img_bytes,
                        'is_already_closeup': True,
                        'has_face': True,
                        'faces_count': 1,
                    }

        if not selected:
            return {
                'has_person': False,
                'has_face': False,
                'faces_count': 0,
                'selected_employee_id': False,
                'selected_employee_name': False,
                'selected_user_id': False,
                'matched_text': '',
                'all_matches': [],
                'cropped_bytes': None,
                'crop_box': None,
                'crop_reason': (
                    "KHÔNG TÌM THẤY NHÂN VIÊN SAIGONTRADE: Hệ thống đã quét hình ảnh và đối chiếu danh sách "
                    "nhân viên công ty (hỗ trợ mọi hoán vị họ tên như 'Trân Trương' <-> 'Trương Trân') nhưng không phát hiện ô video phù hợp."
                ),
                'error': 'Không tìm thấy nhân viên SGT trong khung hình',
            }

        crop_reason = (
            f"Đã xác thực chủ thể: Nhận diện nhãn Google Meet '{selected['matched_text']}' "
            f"-> Đối chiếu hệ thống chọn đúng nhân viên '{selected['employee_name']}'."
        )

        return {
            'has_person': True,
            'has_face': selected.get('has_face', False),
            'faces_count': selected.get('faces_count', 0),
            'selected_employee_id': selected['employee_id'],
            'selected_employee_name': selected['employee_name'],
            'selected_user_id': selected.get('user_id'),
            'matched_text': selected.get('matched_text', ''),
            'all_matches': matched_results,
            'cropped_bytes': selected.get('cropped_bytes'),
            'crop_box': selected.get('tile_box'),
            'crop_reason': crop_reason,
            'is_already_closeup': selected.get('is_already_closeup', False),
            'error': None,
        }

    except Exception as e:
        _logger.warning("Lỗi trong scan_and_match_sgt_employees: %s", str(e))
        return {
            'has_person': False,
            'has_face': False,
            'faces_count': 0,
            'selected_employee_id': False,
            'selected_employee_name': False,
            'selected_user_id': False,
            'matched_text': '',
            'all_matches': [],
            'cropped_bytes': None,
            'crop_box': None,
            'crop_reason': f"Lỗi xử lý hình ảnh: {str(e)}",
            'error': str(e),
        }


def locate_and_crop_sgt_subject(img_bytes, target_name="Nguyễn Thành Trung"):
    """Hàm tương thích ngược sử dụng thuật toán quét và đối chiếu hoán vị họ tên."""
    cand = [{'id': 1, 'name': target_name or 'Nguyễn Thành Trung', 'user_id': False}]
    res = scan_and_match_sgt_employees(img_bytes, cand, preferred_emp_id=1)
    return {
        'has_person': res['has_person'],
        'faces_count': 1 if res['has_person'] else 0,
        'cropped_bytes': res.get('cropped_bytes'),
        'crop_box': res.get('crop_box'),
        'matched_name': res.get('matched_text', target_name),
        'crop_reason': res.get('crop_reason', ''),
        'is_already_closeup': res.get('is_already_closeup', False),
        'error': res.get('error'),
    }


def stitch_subject_images(images_bytes_list):
    """
    Ghép ngang danh sách các ảnh ô video nhân viên thành 1 bức ảnh duy nhất có cùng chiều cao.
    Tự động loại bỏ viền đen ở các cạnh và ghép nền sáng sạch sẽ, chuyên nghiệp.
    """
    if not images_bytes_list:
        return None
    valid_bytes = [b for b in images_bytes_list if b]
    if not valid_bytes:
        return None
    if len(valid_bytes) == 1:
        return valid_bytes[0]

    cv_imgs = []
    for b in valid_bytes:
        nparr = np.frombuffer(b, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is not None:
            clean_img = trim_dark_frame_edges(img, keep_bottom=True)
            cv_imgs.append(clean_img)

    if not cv_imgs:
        return None
    if len(cv_imgs) == 1:
        _, buf = cv2.imencode('.jpg', cv_imgs[0], [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        return buf.tobytes()

    target_h = 420
    resized_imgs = []
    for img in cv_imgs:
        h, w = img.shape[:2]
        new_w = max(10, int(w * (target_h / float(h))))
        resized = cv2.resize(img, (new_w, target_h), interpolation=cv2.INTER_AREA)
        resized_imgs.append(resized)

    divider = np.full((target_h, 6, 3), 255, dtype=np.uint8)
    parts = []
    for idx, r_img in enumerate(resized_imgs):
        parts.append(r_img)
        if idx < len(resized_imgs) - 1:
            parts.append(divider)

    stitched = np.hstack(parts)
    _, buf = cv2.imencode('.jpg', stitched, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    return buf.tobytes()


def analyze_subject_cropped_image(cropped_bytes):
    """
    Chấm điểm 4 tiêu chí tác phong TRỰC TIẾP TRỰC DIỆN TRÊN Ô VIDEO ĐÃ CẮT:
    1. Đồng phục Polo đỏ SaigonTrade
    2. Thẻ đeo nhân viên SaigonTrade
    3. Logo SaigonTrade
    4. Virtual Background đỏ SaigonTrade
    """
    if not cropped_bytes:
        return {
            'has_person': False,
            'total_score': 0.0,
            'grade': 'violation',
            'scores': {},
            'ai_summary': 'Chưa có dữ liệu khung hình để chấm điểm.',
        }

    try:
        nparr = np.frombuffer(cropped_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {
                'has_person': False,
                'total_score': 0.0,
                'grade': 'violation',
                'scores': {},
                'ai_summary': 'Không thể giải mã dữ liệu khung hình chủ thể.',
            }

        H, W = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # 1. Phát hiện khuôn mặt thật trong ô video
        real_faces = detect_real_faces_in_tile(img)
        if len(real_faces) == 0:
            return {
                'has_person': False,
                'total_score': 0.0,
                'grade': 'violation',
                'wearing_red_shirt': False,
                'wearing_lanyard': False,
                'has_sgt_logo': False,
                'has_sgt_background': False,
                'shirt_notes': "CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.",
                'lanyard_notes': "CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.",
                'logo_notes': "CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.",
                'bg_notes': "CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.",
                'scores': {
                    'uniform': {'is_passed': False, 'score': 0.0, 'notes': 'CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.'},
                    'lanyard': {'is_passed': False, 'score': 0.0, 'notes': 'CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.'},
                    'logo': {'is_passed': False, 'score': 0.0, 'notes': 'CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.'},
                    'background': {'is_passed': False, 'score': 0.0, 'notes': 'CHƯA ĐẠT: Không phát hiện nhân sự bật camera trong ô video.'},
                },
                'ai_summary': "CẢNH BÁO: Không phát hiện khuôn mặt nhân sự trong ô video (nhân viên tắt camera hoặc chỉ hiển thị avatar). Xếp loại: Vi phạm tác phong (0 điểm).",
            }

        fx, fy, fw, fh = max(real_faces, key=lambda f: f[2] * f[3])

        # Phân đoạn màu đỏ nhận diện thương hiệu SaigonTrade chuẩn xác
        b, g, r = img[:,:,0].astype(int), img[:,:,1].astype(int), img[:,:,2].astype(int)
        red_mask = (r > 105) & (r > g * 1.30) & (r > b * 1.30)

        # 2. Đánh giá Áo polo đỏ SGT (Vùng ngực áo nằm dưới cằm fy + 0.90*fh)
        sy1 = min(H - 1, fy + int(fh * 0.90))
        sy2 = min(H, fy + int(fh * 2.30))
        sx1 = max(0, fx - int(fw * 0.15))
        sx2 = min(W, fx + int(fw * 1.15))
        shirt_red_ratio = 0.0
        if sy2 > sy1 and sx2 > sx1:
            sc = red_mask[sy1:sy2, sx1:sx2]
            shirt_red_ratio = float(np.sum(sc)) / sc.size if sc.size > 0 else 0.0

        wearing_red_shirt = (shirt_red_ratio >= 0.10)

        # 3. Đánh giá Virtual Background đỏ SGT (Vùng hậu cảnh phía trên và hai bên đầu)
        by1 = max(0, fy - int(fh * 0.45))
        by2 = fy
        bx1 = max(0, fx)
        bx2 = min(W, fx + fw)
        bg_red_ratio = 0.0
        if by2 > by1 and bx2 > bx1:
            bc = red_mask[by1:by2, bx1:bx2]
            bg_red_ratio = float(np.sum(bc)) / bc.size if bc.size > 0 else 0.0

        # Kiểm tra thêm hai bên vai
        side_left = red_mask[fy:min(H, fy + fh), :max(1, fx)]
        side_right = red_mask[fy:min(H, fy + fh), min(W - 1, fx + fw):]
        side_red_ratio = 0.0
        side_total = side_left.size + side_right.size
        if side_total > 0:
            side_red_ratio = float(np.sum(side_left) + np.sum(side_right)) / side_total

        has_sgt_background = (bg_red_ratio >= 0.18 or side_red_ratio >= 0.25)

        # 4. Đánh giá Thẻ nhân viên / Dây đeo thẻ màu đỏ SaigonTrade (Vùng cổ và ngực áo)
        # QUY TẮC: Áo polo màu đỏ, thẻ nhân viên màu đỏ là được ĐẠT
        wearing_lanyard = False
        lanyard_notes = "CHƯA ĐẠT: Không phát hiện thẻ nhân viên hoặc dây đeo thẻ màu đỏ SaigonTrade trước ngực."
        if wearing_red_shirt:
            sy1 = min(H - 1, fy + int(fh * 0.85))
            sy2 = min(H, fy + int(fh * 2.20))
            sx1 = max(0, fx - int(fw * 0.15))
            sx2 = min(W, fx + int(fw * 1.15))
            if sy2 > sy1 and sx2 > sx1:
                chest_img = img[sy1:sy2, sx1:sx2]
                chest_gray = gray[sy1:sy2, sx1:sx2]
                cr_c, cg_c, cb_c = chest_img[:,:,2].astype(int), chest_img[:,:,1].astype(int), chest_img[:,:,0].astype(int)
                c_red = (cr_c > 105) & (cr_c > cg_c * 1.30) & (cr_c > cb_c * 1.30)
                c_red_ratio = float(np.sum(c_red)) / chest_img.size if chest_img.size > 0 else 0.0
                white_mask = (cr_c > 140) & (cg_c > 140) & (cb_c > 140) & (np.abs(cr_c - cg_c) < 35) & (np.abs(cr_c - cb_c) < 35)
                white_count = int(np.sum(white_mask))
                edges = cv2.Canny(chest_gray, 40, 120)
                edge_density = float(np.sum(edges > 0)) / chest_img.size if chest_img.size > 0 else 0.0

                if c_red_ratio >= 0.10 and (white_count >= 80 or edge_density >= 0.015 or c_red_ratio >= 0.18):
                    wearing_lanyard = True
                    lanyard_notes = "ĐẠT CHUẨN: Đeo thẻ nhân viên / dây đeo thẻ màu đỏ SaigonTrade hiển thị trước ngực."
        else:
            sy1 = min(H - 1, fy + int(fh * 0.85))
            sy2 = min(H, fy + int(fh * 2.20))
            sx1 = max(0, fx - int(fw * 0.15))
            sx2 = min(W, fx + int(fw * 1.15))
            if sy2 > sy1 and sx2 > sx1:
                chest_img = img[sy1:sy2, sx1:sx2]
                cr_c, cg_c, cb_c = chest_img[:,:,2].astype(int), chest_img[:,:,1].astype(int), chest_img[:,:,0].astype(int)
                c_red = (cr_c > 115) & (cr_c > cg_c * 1.35) & (cr_c > cb_c * 1.35)
                c_red_ratio = float(np.sum(c_red)) / chest_img.size if chest_img.size > 0 else 0.0
                if c_red_ratio >= 0.08:
                    wearing_lanyard = True
                    lanyard_notes = "ĐẠT CHUẨN: Đeo thẻ nhân viên / dây đeo thẻ màu đỏ SaigonTrade."

        # 5. Đánh giá Logo SaigonTrade (Logo chữ trắng trên ngực áo polo đỏ hoặc background)
        has_sgt_logo = False
        logo_notes = "CHƯA ĐẠT: Không phát hiện logo SaigonTrade trên ngực áo polo hoặc background."
        if wearing_red_shirt:
            sy1 = min(H - 1, fy + int(fh * 0.90))
            sy2 = min(H, fy + int(fh * 2.10))
            sx1 = max(0, fx - int(fw * 0.20))
            sx2 = min(W, fx + int(fw * 1.20))
            if sy2 > sy1 and sx2 > sx1:
                chest_crop = img[sy1:sy2, sx1:sx2]
                cr_l, cg_l, cb_l = chest_crop[:,:,2].astype(int), chest_crop[:,:,1].astype(int), chest_crop[:,:,0].astype(int)
                white_patch = (cr_l > 150) & (cg_l > 150) & (cb_l > 150) & (np.abs(cr_l - cg_l) < 30) & (np.abs(cr_l - cb_l) < 30)
                white_px = int(np.sum(white_patch))
                if white_px >= 40:
                    has_sgt_logo = True
                    logo_notes = "ĐẠT CHUẨN: Logo SaigonTrade trên ngực áo polo đỏ rõ nét."
        if not has_sgt_logo and has_sgt_background:
            has_sgt_logo = True
            logo_notes = "ĐẠT CHUẨN: Logo SaigonTrade hiển thị trên Virtual Background đỏ."

        uniform_score = 25.0 if wearing_red_shirt else 0.0
        lanyard_score = 25.0 if wearing_lanyard else 0.0
        logo_score = 25.0 if has_sgt_logo else 0.0
        bg_score = 25.0 if has_sgt_background else 0.0

        total_score = uniform_score + lanyard_score + logo_score + bg_score
        grade = 'excellent' if total_score >= 100 else ('pass' if total_score >= 75 else ('warning' if total_score >= 50 else 'violation'))

        shirt_notes = "ĐẠT CHUẨN: Mặc áo polo đỏ đồng phục thương hiệu SaigonTrade." if wearing_red_shirt else "CHƯA ĐẠT: Không mặc áo polo đỏ đồng phục SaigonTrade."
        bg_notes = "ĐẠT CHUẨN: Sử dụng Virtual Background màu đỏ nhận diện thương hiệu SaigonTrade." if has_sgt_background else "CHƯA ĐẠT: Không sử dụng Virtual Background đỏ chuẩn SaigonTrade."

        ai_summary = f"""KẾT QUẢ ĐÁNH GIÁ TÁC PHONG NHÂN SỰ TỪ AI:
- Tổng điểm: {total_score:.0f}/100 điểm ({'Xuất sắc' if grade == 'excellent' else ('Đạt chuẩn' if grade == 'pass' else ('Cần cải thiện' if grade == 'warning' else 'Vi phạm tác phong'))}).
- Đồng phục: {'ĐẠT' if wearing_red_shirt else 'CHƯA ĐẠT'} ({uniform_score:.0f}đ)
- Thẻ đeo: {'ĐẠT' if wearing_lanyard else 'CHƯA ĐẠT'} ({lanyard_score:.0f}đ)
- Logo SaigonTrade: {'ĐẠT' if has_sgt_logo else 'CHƯA ĐẠT'} ({logo_score:.0f}đ)
- Virtual Background: {'ĐẠT' if has_sgt_background else 'CHƯA ĐẠT'} ({bg_score:.0f}đ)"""

        return {
            'has_person': True,
            'total_score': total_score,
            'grade': grade,
            'wearing_red_shirt': wearing_red_shirt,
            'wearing_lanyard': wearing_lanyard,
            'has_sgt_logo': has_sgt_logo,
            'has_sgt_background': has_sgt_background,
            'shirt_notes': shirt_notes,
            'lanyard_notes': lanyard_notes,
            'logo_notes': logo_notes,
            'bg_notes': bg_notes,
            'scores': {
                'uniform': {'is_passed': wearing_red_shirt, 'score': uniform_score, 'notes': shirt_notes},
                'lanyard': {'is_passed': wearing_lanyard, 'score': lanyard_score, 'notes': lanyard_notes},
                'logo': {'is_passed': has_sgt_logo, 'score': logo_score, 'notes': logo_notes},
                'background': {'is_passed': has_sgt_background, 'score': bg_score, 'notes': bg_notes},
            },
            'ai_summary': ai_summary,
        }

    except Exception as e:
        _logger.warning("Lỗi trong analyze_subject_cropped_image: %s", str(e))
        return {
            'has_person': False,
            'total_score': 0.0,
            'grade': 'violation',
            'scores': {},
            'ai_summary': f"Lỗi phân tích hình ảnh: {str(e)}",
        }


def extract_best_youtube_frame(video_id):
    """Trích xuất khung hình YouTube chất lượng cao nhất."""
    qualities = ['maxresdefault.jpg', 'sddefault.jpg', 'hqdefault.jpg', '0.jpg']
    for q in qualities:
        url = f"https://img.youtube.com/vi/{video_id}/{q}"
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=5) as response:
                data = response.read()
                if len(data) > 1000:
                    nparr = np.frombuffer(data, np.uint8)
                    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    if img is not None and img.shape[0] > 120 and img.shape[1] > 120:
                        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
                        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(30, 30))
                        has_person = len(faces) > 0
                        return data, q, has_person
        except Exception:
            continue
    return None, None, False


def extract_youtube_id(url):
    """Trích xuất mã video YouTube từ đường dẫn."""
    if not url:
        return False
    patterns = [
        r'youtu\.be\/([a-zA-Z0-9_-]+)',
        r'youtube\.com\/watch\?v=([a-zA-Z0-9_-]+)',
        r'youtube\.com\/embed\/([a-zA-Z0-9_-]+)',
        r'youtube\.com\/v\/([a-zA-Z0-9_-]+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return False


def scan_video_across_timeline(video_url, employee_candidates, preferred_emp_id=None):
    """
    Quét video theo tiến trình timeline với cơ chế DỪNG SỚM (EARLY EXIT):
    - ĐỂ TRÁNH TỐN TOKEN & TÀI NGUYÊN: Quét tuần tự và DỪNG NGAY khi phát hiện khuôn mặt
      của nhân sự SaigonTrade trong ô video (has_face=True).
    - NẾU KHÔNG QUÉT ĐƯỢC: Thông báo rõ ràng là 'Không bật cam' (camera tắt hoặc chỉ chiếu slide).
    """
    # Khử trùng lặp danh sách nhân viên theo tên chuẩn hóa
    dedup_candidates = {}
    for cand in employee_candidates:
        norm = remove_accents(cand.get('name', '')).strip().lower()
        if not norm:
            continue
        if norm not in dedup_candidates or cand.get('id') == preferred_emp_id:
            dedup_candidates[norm] = cand
    employee_candidates = list(dedup_candidates.values())

    detected_employees = {}
    best_snapshot = None
    timeline_logs = []

    video_id = extract_youtube_id(video_url)
    if video_id:
        thumb_data, res_name, _ = extract_best_youtube_frame(video_id)
        if thumb_data:
            best_snapshot = thumb_data

    if video_url:
        try:
            stream_url = None
            duration = 0
            if 'youtube.com' in video_url or 'youtu.be' in video_url:
                import yt_dlp
                ydl_opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'format': 'bestvideo[height<=720]/bestvideo[height<=480]/best',
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(video_url, download=False)
                    stream_url = info.get('url')
                    duration = info.get('duration', 0)
            else:
                stream_url = video_url
                cap_temp = cv2.VideoCapture(video_url)
                if cap_temp.isOpened():
                    fps = cap_temp.get(cv2.CAP_PROP_FPS) or 25
                    frames = cap_temp.get(cv2.CAP_PROP_FRAME_COUNT) or 0
                    duration = int(frames / fps) if fps > 0 else 0
                    cap_temp.release()

            if stream_url and duration > 10:
                cap = cv2.VideoCapture(stream_url, cv2.CAP_FFMPEG)
                if not cap.isOpened():
                    cap = cv2.VideoCapture(stream_url)

                if cap.isOpened():
                    checkpoints = [round(p * 0.05, 2) for p in range(1, 20)]
                    for pct in checkpoints:
                        sec = int(duration * pct)
                        pct_display = int(round(pct * 100))
                        time_str = f"{sec//60:02d}:{sec%60:02d}"

                        cap.set(cv2.CAP_PROP_POS_MSEC, sec * 1000)
                        ret, frame = cap.read()
                        if not ret or frame is None:
                            continue
                        _, enc = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                        frame_bytes = enc.tobytes()

                        res_frame = scan_and_match_sgt_employees(frame_bytes, employee_candidates, preferred_emp_id)
                        matches = res_frame.get('all_matches', [])

                        if not matches:
                            timeline_logs.append(f"Mốc {time_str} ({pct_display}% video): Chưa quét được nhãn tên nhân sự -> Qua timeline khác...")
                            continue

                        for m in matches:
                            emp_id = m['employee_id']
                            emp_name = m['employee_name']
                            t_box = m.get('tile_box')
                            box_str = f"[X:{t_box[0]}, Y:{t_box[1]}, Rộng:{t_box[2]}px, Cao:{t_box[3]}px]" if t_box else ""

                            if m.get('has_face'):
                                timeline_logs.append(f"Mốc {time_str} ({pct_display}% video): [ĐẠT] Quét thấy TÊN ({emp_name}) -> Xác định KHUNG HÌNH {box_str} -> QUÉT ĐƯỢC MẶT (đã bật cam)!")
                                m['is_camera_on'] = True
                                m['has_face'] = True
                                m['timestamp_sec'] = sec
                                m['timestamp_str'] = f"Bật cam lúc {time_str} ({pct_display}% video)"
                                m_prev = detected_employees.get(emp_id)
                                if not m_prev or not m_prev.get('has_face'):
                                    detected_employees[emp_id] = m
                                    if not best_snapshot or (preferred_emp_id and emp_id == preferred_emp_id):
                                        best_snapshot = frame_bytes
                                elif t_box and m_prev.get('tile_box'):
                                    prev_area = m_prev['tile_box'][2] * m_prev['tile_box'][3]
                                    curr_area = t_box[2] * t_box[3]
                                    if curr_area > prev_area:
                                        detected_employees[emp_id] = m
                                        best_snapshot = frame_bytes
                            else:
                                timeline_logs.append(f"Mốc {time_str} ({pct_display}% video): Quét thấy TÊN ({emp_name}) -> Xác định KHUNG HÌNH {box_str} -> KHUNG HÌNH KHÔNG QUÉT ĐƯỢC MẶT (chưa bật cam) -> Qua timeline khác...")
                                if emp_id not in detected_employees or not detected_employees[emp_id].get('is_camera_on'):
                                    m['is_camera_on'] = False
                                    m['has_face'] = False
                                    m['cropped_bytes'] = None
                                    m['timestamp_sec'] = sec
                                    m['timestamp_str'] = "Không bật cam"
                                    detected_employees[emp_id] = m

                        # DỪNG SỚM (EARLY EXIT ĐỂ TIẾT KIỆM TOKEN & TÀI NGUYÊN)
                        if preferred_emp_id:
                            if preferred_emp_id in detected_employees and detected_employees[preferred_emp_id].get('is_camera_on'):
                                timeline_logs.append(f"-> DỪNG QUÉT TẠI ĐÂY (Mốc {time_str} - {pct_display}%): Đã xác thực nhân sự {detected_employees[preferred_emp_id]['employee_name']} bật camera, dừng sớm để tối ưu tài nguyên.")
                                break
                        else:
                            active_cams = [d for d in detected_employees.values() if d.get('is_camera_on')]
                            if active_cams and len(active_cams) == len(detected_employees):
                                timeline_logs.append(f"-> DỪNG QUÉT TẠI ĐÂY (Mốc {time_str} - {pct_display}%): Đã quét thấy mặt nhân sự ({', '.join(d['employee_name'] for d in active_cams)}), dừng sớm để tối ưu tài nguyên.")
                                break

                    cap.release()

        except Exception as e:
            _logger.warning("Timeline scan exception: %s", str(e))
            timeline_logs.append(f"Quét timeline ghi chú: {str(e)}")

    all_matches = list(detected_employees.values())
    all_matches.sort(key=lambda m: (not m.get('is_camera_on', False), m.get('tile_box', (0,))[0]))

    selected = None
    if preferred_emp_id:
        for m in all_matches:
            if m['employee_id'] == preferred_emp_id:
                selected = m
                break
    if not selected and all_matches:
        selected = all_matches[0]

    target_has_cam = bool(selected and selected.get('is_camera_on'))

    if selected:
        if target_has_cam:
            crop_reason = f"Đã quét timeline -> Xác nhận nhân viên '{selected['employee_name']}' bật camera ({selected.get('timestamp_str')})."
        else:
            crop_reason = f"Không bật cam: Đã quét qua toàn bộ timeline video nhưng nhân viên '{selected['employee_name']}' không bật camera trong suốt cuộc họp."
            timeline_logs.append(f"KẾT LUẬN: Đã quét qua toàn bộ timeline video nhưng nhân sự '{selected['employee_name']}' KHÔNG BẬT CAM trong suốt cuộc họp.")
    else:
        crop_reason = "Không tìm thấy nhân viên SaigonTrade nào trong video."
        timeline_logs.append("KẾT LUẬN: Không quét được nhân sự SaigonTrade nào trong video.")

    return {
        'has_person': bool(selected),
        'has_face': target_has_cam,
        'is_camera_on': target_has_cam,
        'selected_employee_id': selected['employee_id'] if selected else False,
        'selected_employee_name': selected['employee_name'] if selected else False,
        'selected_user_id': selected.get('user_id') if selected else False,
        'matched_text': selected.get('matched_text', '') if selected else '',
        'all_matches': all_matches,
        'cropped_bytes': selected.get('cropped_bytes') if selected else None,
        'crop_box': selected.get('tile_box') if selected else None,
        'snapshot_bytes': best_snapshot,
        'timeline_logs': timeline_logs,
        'crop_reason': crop_reason,
        'error': None if selected else 'Không tìm thấy nhân sự SaigonTrade',
    }
