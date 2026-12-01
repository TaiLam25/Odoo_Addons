# -*- coding: utf-8 -*-
import base64
import json
import logging
import mimetypes
import re

import requests

from .date_parser import parse_date
from .text_cleaner import clean_stuck_words
from .text_extractor import extract_text_from_data

_logger = logging.getLogger(__name__)


DEFAULT_SCAN_FIELDS = [
    # Existing SGT HRM core fields
    'name', 'employee_code', 'birthday', 'phone', 'email', 'gender', 'department',
    'job_position', 'job_title', 'probation_date', 'temporary_address',
    'permanent_address', 'identification_id', 'id_issue_date', 'id_issue_place',
    'resignation_date', 'school', 'skills', 'experience',

    # Standard Odoo Employee mirrors in crossmap
    'private_email', 'private_phone', 'legal_name', 'place_of_birth', 'country_of_birth',
    'country_id', 'ssnid', 'passport_id', 'marital', 'spouse_complete_name',
    'spouse_birthdate', 'children', 'certificate', 'study_field', 'study_school',
    'emergency_contact', 'emergency_phone', 'visa_no', 'permit_no', 'visa_expire',
    'work_permit_expiration_date', 'private_street', 'private_street2', 'private_city',
    'private_state_id', 'private_zip', 'private_country_id', 'km_home_work',

    # SGT custom employee fields
    'x_emp_code', 'x_join_date', 'x_probation_pass_date', 'x_leave_date',
    'x_current_status', 'x_current_status_list', 'x_headcount', 'x_headcount_list',
    'x_ctv_lp_status', 'x_hrd_responsible', 'x_private_email', 'x_hometown',
    'x_id_issue_place', 'x_permanent_address', 'x_temporary_address',
    'x_household_book_no', 'x_household_head_name', 'x_household_head_birthday',
    'x_tncn_tax_code', 'x_disc', 'x_eq', 'x_tts_contact_status',
    'x_tts_contact1_name', 'x_tts_contact1_relationship', 'x_tts_contact1_sdt',
    'x_tts_contact2_name', 'x_tts_contact2_relationship', 'x_tts_contact2_sdt',
]

ALLOWED_FIELD_TYPES = {
    'char', 'text', 'date', 'datetime', 'integer', 'float', 'boolean', 'selection', 'many2one'
}

SOURCE_RULES = """
SOURCE AUTHORITY / CONFLICT RULES
- Identity/legal facts (full legal name, birthday, gender, citizen ID, nationality, place of birth):
  CCCD/CMND/Passport > Employee Information Form > Personal History > CV > Other.
- Contact and current private address:
  Employee Information Form > CV > Personal History > CCCD > Other.
- Permanent address, hometown, household and family/emergency contacts:
  Employee Information Form > Personal History > CCCD > CV > Other.
- Employment/internal HR facts (join date, probation pass date, headcount, employee status,
  CTV LP status, tax code, HR responsible):
  Contract / Employee Information Form > Personal History > Other > CV.
  NEVER infer internal HR status/headcount merely from wording in a CV.
- School, desired job position, skills and experience:
  CV > Employee Information Form > Personal History > Education certificates > Other.
- If sources conflict, choose the value from the most authoritative source for that FIELD,
  but record every meaningful conflict in `conflicts`.
- Prefer an exact, complete value over an abbreviated value when authority is otherwise equal.
""".strip()

DEFAULT_EMPLOYEE_SCAN_PROMPT = r"""
Bạn là hệ thống AI chuyên đọc và chuẩn hóa hồ sơ nhân sự cho Odoo 19.

NHIỆM VỤ
Đọc TOÀN BỘ các tài liệu được cung cấp, có thể gồm CV/Resume, Phiếu thông tin nhân viên,
Sơ yếu lý lịch, CCCD/CMND/Passport, Hợp đồng, Thẻ sinh viên, Bằng cấp/Chứng chỉ,
Thỏa thuận bảo mật và các hồ sơ nhân sự khác. Hãy tổng hợp chúng thành MỘT hồ sơ ứng viên duy nhất.

{{SOURCE_RULES}}

QUY TẮC BẮT BUỘC
1. Đọc toàn bộ mọi trang và mọi nguồn. Không dừng ở trang đầu.
2. Chỉ lấy thông tin thực sự xuất hiện trong tài liệu. Không thấy thì trả null. KHÔNG tự bịa.
3. Nếu nhiều nguồn có cùng field, áp dụng SOURCE AUTHORITY bên trên và ghi xung đột.
4. Date: YYYY-MM-DD. Phone Việt Nam: 0xxxxxxxxx, chỉ chữ số; +84 đổi thành 0.
5. Giữ nguyên tên riêng, email, số điện thoại. Dịch mô tả kỹ năng/kinh nghiệm/chức danh sang tiếng Việt tự nhiên.
6. KHÔNG tự tạo mã nhân viên, ngày vào, ngày nghỉ, Headcount, trạng thái nhân viên, trạng thái CTV, DISC, EQ nếu không có chứng cứ rõ ràng.
7. Selection: BẮT BUỘC trả TECHNICAL VALUE nằm trong Allowed Values của schema, không trả label.
8. Many2one: trả tên hiển thị hoặc mã/code rõ ràng của record, không tự bịa database ID.
9. Binary/attachment/x2many/system fields không có trong schema thì không trả.
10. Không đổi technical field name và không thêm field ngoài FIELD_SCHEMA.

FIELD_SCHEMA
{{FIELD_SCHEMA}}

OUTPUT FORMAT
Chỉ trả về DUY NHẤT một JSON object hợp lệ theo cấu trúc:
{
  "values": {
    "technical_field_name": value_or_null
  },
  "evidence": {
    "technical_field_name": {
      "source_id": "source_001",
      "source_type": "cv",
      "source_name": "filename.pdf",
      "confidence": 0.0
    }
  },
  "conflicts": [
    {
      "field": "technical_field_name",
      "chosen": "value",
      "alternatives": ["other value"],
      "reason": "source authority / completeness"
    }
  ],
  "summary": "Tóm tắt ngắn về mức độ đầy đủ của hồ sơ"
}

Không Markdown. Không giải thích bên ngoài JSON.
""".strip()


def _get_param(env, key, default=''):
    if not env:
        return default
    return env['ir.config_parameter'].sudo().get_param(key, default) or default


def get_gemini_api_keys_list(env=None):
    raw = _get_param(env, 'sgt_hrm_cv_scanner.gemini_api_key', '')
    if not raw:
        raw = _get_param(env, 'hrm_cv_scanner.gemini_api_key', '')
    return [item.strip() for item in (raw or '').split(',') if item.strip()]


def get_gemini_model(env=None):
    model = _get_param(env, 'sgt_hrm_cv_scanner.gemini_model', 'gemini-1.5-flash').strip()
    if not model:
        model = 'gemini-1.5-flash'
    if model.startswith('models/'):
        model = model[7:]
    return model


def get_employee_scan_prompt(env=None):
    prompt = _get_param(env, 'sgt_hrm_cv_scanner.employee_scan_prompt', '').strip()
    return prompt or DEFAULT_EMPLOYEE_SCAN_PROMPT


def get_thinking_budget(env=None):
    raw = _get_param(env, 'sgt_hrm_cv_scanner.thinking_budget', '0')
    try:
        return int(raw)
    except Exception:
        return 0


def get_scan_field_names(env=None, target_model='hrm.employee'):
    if not env or target_model not in env:
        return list(DEFAULT_SCAN_FIELDS)

    model = env[target_model]
    raw = _get_param(env, 'sgt_hrm_cv_scanner.scan_fields', '').strip()
    if raw:
        candidates = [x.strip() for x in re.split(r'[,;\n]+', raw) if x.strip()]
    else:
        # Default + any scalar custom x_* fields added later.
        candidates = list(DEFAULT_SCAN_FIELDS)
        candidates.extend(name for name in model._fields if name.startswith('x_'))

    result = []
    seen = set()
    for name in candidates:
        if name in seen:
            continue
        field = model._fields.get(name)
        if not field or field.type not in ALLOWED_FIELD_TYPES:
            continue
        if getattr(field, 'compute', False) and not getattr(field, 'inverse', None):
            continue
        # Do not scan attachments/binaries through scalar schema even when custom modules add them.
        if name.startswith('x_doc_') or name.startswith('x_portrait_'):
            continue
        seen.add(name)
        result.append(name)
    return result


def _selection_description(field, env):
    try:
        return field._description_selection(env)
    except Exception:
        selection = field.selection
        if callable(selection):
            try:
                return selection(env[field.model_name])
            except Exception:
                return []
        return selection or []


def build_field_schema(env, target_model='hrm.employee'):
    if not env or target_model not in env:
        return '\n'.join(f'- {name}: scalar field' for name in DEFAULT_SCAN_FIELDS)

    model = env[target_model]
    lines = []
    for name in get_scan_field_names(env, target_model):
        field = model._fields[name]
        line = f'- {name} | label="{field.string}" | type={field.type}'
        if field.type == 'selection':
            opts = _selection_description(field, env)
            line += ' | Allowed Values: ' + '; '.join(f'{k}={v}' for k, v in opts)
        elif field.type == 'many2one':
            line += f' | related_model={field.comodel_name} | return existing display name/code, not numeric ID'
        elif field.type == 'date':
            line += ' | format=YYYY-MM-DD'
        elif field.type == 'boolean':
            line += ' | allowed=true,false,null'
        lines.append(line)
    return '\n'.join(lines)


def _mime_for_file(filename):
    name = (filename or '').lower()
    if name.endswith('.pdf'):
        return 'application/pdf'
    if name.endswith('.png'):
        return 'image/png'
    if name.endswith(('.jpg', '.jpeg')):
        return 'image/jpeg'
    if name.endswith('.webp'):
        return 'image/webp'
    if name.endswith('.gif'):
        return 'image/gif'
    if name.endswith(('.txt', '.csv')):
        return 'text/plain'
    guessed = mimetypes.guess_type(filename or '')[0]
    return guessed


def _clean_json_text(text):
    text = (text or '').strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.I)
        text = re.sub(r'\s*```$', '', text)
    return text.strip()


def _local_fallback(sources):
    chunks = []
    first_filename = None
    for src in sources:
        data = src.get('data') or b''
        filename = src.get('filename') or 'document'
        first_filename = first_filename or filename
        try:
            text = extract_text_from_data(data, filename)
            text = clean_stuck_words(text or '')
        except Exception as exc:
            _logger.warning('Local extraction failed for %s: %s', filename, exc)
            text = ''
        if text.strip():
            chunks.append(f"\n--- {src.get('source_type')} | {filename} ---\n{text}")
    text = '\n'.join(chunks)

    # Nếu không có text trích xuất từ nội dung (PDF scan/vector outline), trích xuất từ metadata và filename
    if not text.strip():
        values = {}
        first = first_filename or (sources[0].get('filename') if sources else '') or 'New Candidate'
        clean_fn = re.sub(r'(?i)\.(pdf|png|jpg|jpeg|webp|docx|doc|txt)$', '', first)

        # Trích xuất số điện thoại nếu có trong tên file
        phone_m = re.search(r'\b(?:\+?84|0)[35789]\d{8}\b', clean_fn)
        if phone_m:
            values['phone'] = phone_m.group(0)
            clean_fn = clean_fn.replace(phone_m.group(0), ' ')

        # Trích xuất email nếu có trong tên file
        email_m = re.search(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', clean_fn)
        if email_m:
            values['email'] = email_m.group(0)
            clean_fn = clean_fn.replace(email_m.group(0), ' ')

        # Tách các phần bằng dấu _ hoặc -
        parts = [p.strip() for p in re.split(r'[_\-]+', clean_fn) if p.strip()]
        name_candidates = []
        job_candidates = []
        for p in parts:
            p_lower = p.lower()
            if p_lower in ('cv', 'resume', 'curriculum vitae', 'profile', 'hosonhanvien', 'hoso'):
                continue
            if any(term in p_lower for term in ('tts', 'intern', 'fresher', 'junior', 'senior', 'lap trinh', 'lập trình', 'dev', 'developer', 'ky su', 'kỹ sư', 'nhan vien', 'nhân viên', 'it', 'marketing', 'sales', 'hr', 'ke toan', 'kế toán')):
                job_candidates.append(p)
            elif not re.search(r'^\d+$', p) and len(p) >= 2:
                name_candidates.append(p)

        if name_candidates:
            values['name'] = ' '.join(name_candidates).strip()
        else:
            values['name'] = re.sub(r'[_\-]+', ' ', clean_fn).strip() or 'New Candidate'

        if job_candidates:
            values['job_position'] = ' '.join(job_candidates).strip()

        return {
            'values': values,
            'evidence': {},
            'conflicts': [],
            'summary': 'Tài liệu không chứa text thuần (dạng scan/hình ảnh/vector). Đã trích xuất thông tin cơ bản từ tên tệp và metadata.',
            'parser_method': 'Local Fallback (Filename / Metadata)',
        }

    clean = re.sub(r'(\d)\s+(\d)', r'\1\2', text)
    values = {}
    email = re.search(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', clean)
    if email:
        values['email'] = email.group(0)
    phone = re.search(r'\b(?:\+?84|0)[35789][0-9.\-\s]{7,11}\b', clean)
    if phone:
        digits = re.sub(r'\D', '', phone.group(0))
        if digits.startswith('84'):
            digits = '0' + digits[2:]
        values['phone'] = digits
    cid = re.search(r'\b\d{12}\b|\b\d{9}\b', clean)
    if cid:
        values['identification_id'] = cid.group(0)
    dob = re.search(r'(?:ngày sinh|date of birth|birthday)\s*[:.\-]?\s*([0-9./-]{8,12})', clean, re.I)
    if dob:
        values['birthday'] = parse_date(dob.group(1)) or None
    gender = re.search(r'(?:giới tính|gender|sex)\s*[:.\-]?\s*(nam|nữ|male|female)', clean, re.I)
    if gender:
        g = gender.group(1).lower()
        values['gender'] = 'female' if g in ('nữ', 'female') else 'male'

    # Name from explicit labels first.
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    for idx, line in enumerate(lines):
        m = re.search(r'(?:họ và tên|họ tên|full name|candidate name)\s*[:.\-]?\s*(.+)$', line, re.I)
        if m and 2 < len(m.group(1).strip()) < 80:
            values['name'] = m.group(1).strip()
            break
        if re.fullmatch(r'(?:họ và tên|họ tên|full name|candidate name)\s*[:.\-]?', line, re.I) and idx + 1 < len(lines):
            values['name'] = lines[idx + 1][:80]
            break

    # If no name found by labels, take the first non-trivial line
    if not values.get('name') and lines:
        for line in lines[:5]:
            if len(line) < 50 and not re.search(r'(?:curriculum|resume|cv|hồ sơ|thông tin)', line, re.I) and not re.search(r'@|\d{7,}', line):
                values['name'] = line.strip()
                break

    school = re.search(r'([^\n]*(?:đại học|học viện|cao đẳng|university|college|academy)[^\n]*)', text, re.I)
    if school:
        values['school'] = school.group(1).strip()[:160]

    job_pos = re.search(r'(?:vị trí ứng tuyển|vị trí|ứng tuyển|job position|applied position)\s*[:.\-]?\s*([^\n]{3,80})', text, re.I)
    if job_pos:
        values['job_position'] = job_pos.group(1).strip()

    addr = re.search(r'(?:địa chỉ tạm trú|tạm trú|địa chỉ hiện tại|current address)\s*[:.\-]?\s*([^\n]{5,150})', text, re.I)
    if addr:
        values['temporary_address'] = addr.group(1).strip()

    perm_addr = re.search(r'(?:địa chỉ thường trú|thường trú|permanent address)\s*[:.\-]?\s*([^\n]{5,150})', text, re.I)
    if perm_addr:
        values['permanent_address'] = perm_addr.group(1).strip()

    return {
        'values': values,
        'evidence': {},
        'conflicts': [],
        'summary': 'Trích xuất dữ liệu thành công từ tài liệu bằng Local OCR / Regex.',
        'parser_method': 'Local OCR / Regex Fallback',
    }


def parse_cv_file_via_vision(file_data=None, filename=None, additional_attachments=None, env=None, sources=None):
    """Multi-source Gemini parser with source-aware merging and local fallback.

    Backward compatible with the old signature. New code should pass `sources`, each item:
    {source_id, source_type, source_label, priority, filename, data, note}.
    """
    if sources is None:
        sources = []
        if file_data:
            sources.append({
                'source_id': 'source_001', 'source_type': 'cv', 'source_label': 'CV / Resume',
                'priority': 75, 'filename': filename or 'cv.pdf', 'data': file_data, 'note': ''
            })
        for idx, pair in enumerate(additional_attachments or [], start=2):
            att_data, att_name = pair
            sources.append({
                'source_id': f'source_{idx:03d}', 'source_type': 'other', 'source_label': 'Additional Document',
                'priority': 20, 'filename': att_name, 'data': att_data, 'note': ''
            })

    sources = [s for s in (sources or []) if s.get('data')]
    if not sources:
        return {
            'values': {}, 'evidence': {}, 'conflicts': [],
            'summary': 'No readable source document.', 'parser_method': 'No Source'
        }

    schema = build_field_schema(env, 'hrm.employee')
    prompt = get_employee_scan_prompt(env)
    prompt = prompt.replace('{{FIELD_SCHEMA}}', schema).replace('{{SOURCE_RULES}}', SOURCE_RULES)
    if '{{FIELD_SCHEMA}}' not in get_employee_scan_prompt(env) and 'FIELD_SCHEMA' not in prompt:
        prompt += '\n\nFIELD_SCHEMA\n' + schema
    if '{{SOURCE_RULES}}' not in get_employee_scan_prompt(env) and 'SOURCE AUTHORITY' not in prompt:
        prompt += '\n\n' + SOURCE_RULES

    api_keys = get_gemini_api_keys_list(env)
    model = get_gemini_model(env)
    thinking_budget = get_thinking_budget(env)

    if api_keys:
        parts = []
        for src in sorted(sources, key=lambda x: (-int(x.get('priority') or 0), x.get('source_id') or '')):
            meta = (
                f"SOURCE_METADATA\n"
                f"source_id={src.get('source_id')}\n"
                f"source_type={src.get('source_type')}\n"
                f"source_label={src.get('source_label')}\n"
                f"priority={src.get('priority')}\n"
                f"filename={src.get('filename')}\n"
                f"note={src.get('note') or ''}\n"
            )
            parts.append({'text': meta})
            mime = _mime_for_file(src.get('filename'))
            if mime == 'text/plain':
                try:
                    txt = src['data'].decode('utf-8', errors='ignore')
                except Exception:
                    txt = ''
                parts.append({'text': txt})
            elif mime in ('application/pdf',) or (mime and mime.startswith('image/')):
                parts.append({
                    'inlineData': {
                        'mimeType': mime,
                        'data': base64.b64encode(src['data']).decode('utf-8'),
                    }
                })
            else:
                # Với các định dạng văn phòng như DOCX, CSV... trích xuất text trước khi gửi Gemini
                try:
                    txt = extract_text_from_data(src['data'], src.get('filename'), env=env)
                except Exception:
                    txt = ''
                if txt.strip():
                    parts.append({'text': f"DOCUMENT CONTENT ({src.get('filename')}):\n{txt}"})
        parts.append({'text': prompt})

        generation = {
            'responseMimeType': 'application/json',
            'temperature': 0.0,
        }
        if model.startswith('gemini-2.5'):
            generation['thinkingConfig'] = {'thinkingBudget': thinking_budget}

        payload = {'contents': [{'parts': parts}], 'generationConfig': generation}

        for key_idx, api_key in enumerate(api_keys):
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
            headers = {'Content-Type': 'application/json', 'x-goog-api-key': api_key}
            try:
                _logger.info('Gemini multi-source scan %s, key %s/%s, sources=%s', model, key_idx + 1, len(api_keys), len(sources))
                response = requests.post(url, json=payload, headers=headers, timeout=90)
                if response.status_code == 200:
                    result = response.json()
                    content = result['candidates'][0]['content']['parts'][0]['text']
                    parsed = json.loads(_clean_json_text(content))
                    if 'values' not in parsed:
                        parsed = {'values': parsed, 'evidence': {}, 'conflicts': [], 'summary': ''}
                    parsed.setdefault('evidence', {})
                    parsed.setdefault('conflicts', [])
                    parsed.setdefault('summary', '')
                    parsed['parser_method'] = f'Google Gemini API / Multi-source ({model}, Key {key_idx + 1}/{len(api_keys)})'
                    return parsed
                if response.status_code == 429:
                    _logger.warning('Gemini key %s/%s quota exceeded (429); rotating key.', key_idx + 1, len(api_keys))
                    continue
                _logger.error('Gemini error status=%s body=%s', response.status_code, response.text[:1500])
            except Exception as exc:
                _logger.exception('Gemini multi-source request failed: %s', exc)

    return _local_fallback(sources)
