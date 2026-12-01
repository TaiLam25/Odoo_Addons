# SGT HRM CV Scanner 19.0.2.0.0

## What changed

- Multi-source scan: CV, Phiếu thông tin nhân viên, Sơ yếu lý lịch, CCCD/CMND/Passport,
  contracts, education files, NDA, asset forms, portraits and other documents.
- Each source has a type and priority. Gemini receives metadata + the original PDF/image.
- The prompt has field-specific source authority rules and returns `values`, `evidence`,
  `conflicts` and `summary`.
- Field schema is generated dynamically from `hrm.employee`, including Selection technical values.
- Prompt is editable from **HRM > Configuration > CV Scanner Settings** and stored in
  `ir.config_parameter` as `sgt_hrm_cv_scanner.employee_scan_prompt`.
- API keys, model, scan field whitelist, thinking budget and merge mode are also system parameters.
- Default is incremental merge: new scans fill empty values instead of erasing HR edits.
- Import copies classified source documents into the matching HRM document fields.

## Parameters

- `sgt_hrm_cv_scanner.gemini_api_key`
- `sgt_hrm_cv_scanner.gemini_model`
- `sgt_hrm_cv_scanner.employee_scan_prompt`
- `sgt_hrm_cv_scanner.scan_fields`
- `sgt_hrm_cv_scanner.thinking_budget`
- `sgt_hrm_cv_scanner.overwrite_existing`

## Install order

1. `sgt_hr_employee_profile` (existing stable addon)
2. `sgt_hrm_employee_crossmap`
3. upgrade/install `sgt_hrm_cv_scanner`

The scanner keeps the old `cv_file` and `attachment_ids` fields for compatibility.
