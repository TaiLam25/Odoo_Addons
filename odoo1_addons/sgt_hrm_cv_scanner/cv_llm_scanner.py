#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import json
import base64
import xmlrpc.client

# Import required libraries with friendly install instructions
try:
    import fitz  # PyMuPDF
except ImportError:
    print("Error: PyMuPDF is not installed. Please run: pip install pymupdf")
    sys.exit(1)

try:
    import ollama
except ImportError:
    print("Error: ollama python library is not installed. Please run: pip install ollama")
    sys.exit(1)


# Odoo Connection Configuration
ODOO_URL = "http://localhost:8069"
ODOO_DB = "test"
ODOO_USER = "admin"
ODOO_PASSWORD = "admin_01"  # Adjust if using a different password

# Try loading from odoo.conf dynamically
import configparser
config_paths = [
    os.path.join(os.path.dirname(__file__), 'config', 'odoo.conf'),
    os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'odoo.conf'),
    '/etc/odoo/odoo.conf',
    '/etc/odoo.conf'
]
for path in config_paths:
    if os.path.exists(path):
        try:
            config = configparser.ConfigParser()
            config.read(path)
            if 'options' in config:
                options = config['options']
                ODOO_URL = options.get('cv_scanner_url', ODOO_URL)
                ODOO_DB = options.get('cv_scanner_db', ODOO_DB)
                ODOO_USER = options.get('cv_scanner_user', ODOO_USER)
                ODOO_PASSWORD = options.get('cv_scanner_password', ODOO_PASSWORD)
                print(f"Loaded connection configuration from {path}")
                break
        except Exception as e:
            print(f"Warning: Failed to load config from {path}: {e}")


def extract_text_from_file(file_path):
    """Reads a PDF, TXT, or Image file and extracts raw text."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"The file at path '{file_path}' does not exist.")
    
    file_lower = file_path.lower()
    raw_text = ""
    
    if file_lower.endswith('.pdf'):
        print(f"Reading PDF CV from: {file_path}...")
        doc = fitz.open(file_path)
        text_content = []
        for page in doc:
            text_content.append(page.get_text())
        raw_text = "\n".join(text_content).strip()
    elif file_lower.endswith(('.png', '.jpg', '.jpeg', '.tiff', '.bmp')):
        print(f"Reading Image CV using pytesseract OCR from: {file_path}...")
        try:
            from PIL import Image
            import pytesseract
            image = Image.open(file_path)
            raw_text = pytesseract.image_to_string(image, lang='vie+eng').strip()
        except ImportError:
            raise ImportError("Please install Pillow and pytesseract: pip install Pillow pytesseract")
    elif file_lower.endswith('.txt'):
        print(f"Reading TXT CV from: {file_path}...")
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            raw_text = f.read().strip()
    else:
        raise ValueError("Unsupported file format (only PDF, TXT, or Images are supported).")
        
    if not raw_text:
        raise ValueError("The file appears to be empty or contains non-extractable text.")
    
    def clean_stuck_words(text):
        if not text:
            return ""
        import re
        lower_chars = r"a-zàáâãèéêìíòóôõùúýỳỹỷọỏõóòọổỗốồộửữứừựảãáàạđêếềệểễâấầậẩẫăắằặẳẵôốồộổỗơớờợởỡ"
        upper_chars = r"A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝỲỸỶỌỎÕÓÒỌỔỖỐỒỘỬỮỨỪỰẢÃÁÀẠĐÊẾỀỆỂỄÂẤẦẬẨẪĂẮẰẶẲẴÔỐỒỘỔỖƠỚỜỢỞỠ"
        
        # 1. Tách chữ thường đi liền với chữ hoa (nghệPhần -> nghệ Phần)
        text = re.sub(rf"([{lower_chars}])([{upper_chars}])", r"\1 \2", text)
        
        # 2. Tách các cụm từ dính chữ phổ biến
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
        text = re.sub(r"\b(THỊ|VĂN|MINH|HOÀNG|HỮU|ĐỨC|QUỐC|ANH|MẠNH|XUÂN|THÀNH|NGỌC|TIẾN|HẢI|PHƯƠNG|THUÝ|THU|HÀ)([A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝỲỸỶỌỎÕÓÒỌỔỖỐỒỘỬỮỨỪỰẢÃÁÀẠĐÊẾỀỆỂỄÂẤẦẬẨẪĂẮẰẶẲẴÔỐỒỘỔỖƠỚỜỢỞỠ]{2,})\b", r"\1 \2", text)
        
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

    raw_text = clean_stuck_words(raw_text)

    print("\n--- [DEBUG] Raw Extracted Text ---")
    print(raw_text)
    print("----------------------------------\n")
        
    return raw_text


def parse_cv_with_llm(raw_text, model_name="qwen"):
    """Sends the raw text to Ollama local LLM to extract candidate profile details in JSON format."""
    print(f"Sending raw text to local LLM (Ollama model: '{model_name}')...")
    
    system_prompt = """
    You are an expert HR data extraction assistant. Extract the candidate details from the provided raw CV text and format them STRICTLY as a single JSON object.

    CRITICAL RULES:
    1. If a field is explicitly not found, set its value to null. Do NOT make up information.
    2. Read the entire document carefully. Information might be scattered.
    3. AUTO-TRANSLATE TO VIETNAMESE: If the CV is written in English or any language other than Vietnamese, you MUST automatically translate the values of these fields into professional Vietnamese: 'school' (Trường học), 'job_position' (Vị trí ứng tuyển), 'skills' (Kỹ năng), 'experience' (Kinh nghiệm), 'temporary_address' (Địa chỉ tạm trú) and 'permanent_address' (Địa chỉ thường trú). For example: 'Sai Gon University' -> 'Trường Đại học Sài Gòn', 'Ho Chi Minh City' -> 'TP. Hồ Chí Minh', 'Backend Developer' -> 'Lập trình viên Backend'.

    JSON fields to extract:
    - name (Full Name)
    - employee_code (Employee Code, usually null for new candidates)
    - birthday (Date of Birth in YYYY-MM-DD. If only year is found, extract it)
    - gender ('male', 'female', or 'other'. Infer from text if not explicit, otherwise null)
    - identification_id (Citizen ID number)
    - id_issue_date (Citizen ID Issue Date in YYYY-MM-DD format)
    - id_issue_place (Citizen ID Issue Place)
    - phone (Phone number. Look for numbers that may contain spaces, hyphens, or dots, e.g., '038-310-2079')
    - email (Email address)
    - temporary_address (Look for city names like 'TP. Hồ Chí Minh', 'Hà Nội' or full addresses)
    - permanent_address (Look for home town/address)
    - job_position (The exact role the candidate is applying for or targeting, e.g., 'Backend Developer', 'Fresher', 'Intern')
    - job_title (Current or previous job title. Set to null if the candidate is a student/fresher with no clear prior title)
    - skills (Extract programming languages, frameworks, tools, and soft skills)
    - experience (Summarize project or work experience in 1-2 sentences)
    - school (Candidate's school/university name)
    """

    try:
        response = ollama.chat(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Extract details from this CV text:\n\n{raw_text}"}
            ],
            options={"temperature": 0.0},  # Low temperature for deterministic output
            format="json"
        )
        
        parsed_data = json.loads(response['message']['content'])
        return parsed_data
    except Exception as e:
        print(f"Failed to communicate with Ollama or parse response: {e}")
        print("Make sure Ollama is running ('ollama serve') and the model is pulled ('ollama pull qwen' or 'ollama pull llama3').")
        sys.exit(1)


def push_to_odoo(cv_path, candidate_data):
    """Connects to Odoo via XML-RPC and populates the CV Scanner form."""
    print("Connecting to Odoo server...")
    try:
        common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
        uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_PASSWORD, {})
        if not uid:
            print("Authentication failed. Please check Odoo DB/User/Password credentials.")
            return False
        
        models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
        
        # Prepare file attachment data
        with open(cv_path, 'rb') as f:
            file_bytes = f.read()
            encoded_file = base64.b64encode(file_bytes).decode('utf-8')
            
        filename = os.path.basename(cv_path)
        
        # Build create values dictionary, mapping null/None to False for Odoo compatibility
        create_vals = {
            'cv_file': encoded_file,
            'cv_filename': filename,
            'state': 'scanned', # Auto set to scanned since we just parsed it
        }
        
        for field, value in candidate_data.items():
            # Map Python None/null to False (Odoo representation of empty/null field)
            create_vals[field] = value if value is not None else False
            
        print("Creating record in Odoo 'hrm.cv.scan' model...")
        new_record_id = models.execute_kw(
            ODOO_DB, uid, ODOO_PASSWORD,
            'hrm.cv.scan', 'create',
            [create_vals]
        )
        
        print(f"Success! Created CV Scan record ID: {new_record_id}")
        print(f"You can now view this candidate's details in Odoo HRM -> CV Scanner.")
        return new_record_id
    except Exception as e:
        print(f"Failed to connect or write to Odoo via XML-RPC: {e}")
        return False


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 cv_llm_scanner.py <path_to_pdf_cv> [ollama_model_name]")
        print("Example: python3 cv_llm_scanner.py /home/user/CV_Nguyen_Van_A.pdf qwen")
        sys.exit(1)
        
    file_path = sys.argv[1]
    model_name = sys.argv[2] if len(sys.argv) > 2 else "qwen"
    
    # Step 1: Extract Text using PyMuPDF / pytesseract OCR / txt
    try:
        raw_text = extract_text_from_file(file_path)
        print(f"Successfully extracted {len(raw_text)} characters of raw text.")
    except FileNotFoundError as e:
        print(f"Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error extracting file: {e}")
        sys.exit(1)
        
    # Step 2: Extract details using Ollama LLM
    candidate_data = parse_cv_with_llm(raw_text, model_name=model_name)
    
    print("\n--- Extracted Candidate Profile Details ---")
    print(json.dumps(candidate_data, indent=4, ensure_ascii=False))
    print("-------------------------------------------\n")
    
    # Step 3: Connect to Odoo and populate the form
    push_to_odoo(file_path, candidate_data)


if __name__ == "__main__":
    main()
