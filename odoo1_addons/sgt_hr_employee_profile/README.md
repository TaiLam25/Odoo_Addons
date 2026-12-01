# SGT HR Employee Profile — Odoo 19 Community

Technical name: `sgt_hr_employee_profile`

## Version 19.0.1.1.0 — Employee form metadata performance fix

This build keeps the existing Employee fields, document relation tables, UI, and
attachment security unchanged.

### Why this build exists

Odoo 19 `fields_get()` computes field metadata such as `groupable` and
`sortable`. For a non-column Many2many to `ir.attachment`, the default
`groupable` probe can build a read-group/search query against `ir.attachment`.
Because attachment access is record-dependent, that probe may trigger broad
attachment access filtering and make `hr.employee/get_views` extremely slow.

### Fix

The SGT attachment fields now use small dedicated subclasses
(`SgtAttachmentMany2many` and `SgtAttachmentBinary`) which report:

- `groupable = False`
- `sortable = False`

These document fields were never meaningful Group By / Order By dimensions.
Normal upload, download, read, write, relation-table data, ACLs, record rules,
and `ir.attachment` security are untouched.

### Fields covered

- `x_doc_employee_info_files`
- `x_doc_cv_files`
- `x_doc_cccd_files`
- `x_doc_student_card_files`
- `x_doc_syll_files`
- `x_doc_handover_minutes_files`
- `x_doc_intern_contract_files`
- `x_doc_asset_request_files`
- `x_doc_asset_grant_files`
- `x_doc_nda_files`
- `x_portrait_photos`
- `x_portrait_image` (attachment-backed Binary)

## Existing behavior preserved

The addon still defines SGT HR master data, personal information, TTS contact
fields, document attachments, portrait fields, and the Work/Personal layout.
The pre-init migration hook is unchanged so existing manual `x_` fields and
many2many relation data remain protected during first installation.

## Upgrade notes

For an already-installed database, replace the addon folder with this build,
restart Odoo at an appropriate maintenance moment, then upgrade
`sgt_hr_employee_profile` from Apps. No manual DB migration is required for this
performance-only field-class change.

After upgrade, profile `hr.employee/get_views` again. The previous expensive
`ir.attachment._filtered_access()` branch under `fields_get -> groupable` should
no longer be caused by these SGT document fields.


## 19.0.1.1.1 - Odoo 19 view compatibility

Removed inherited-view XPath targets for the optional legacy `id_card` and
`driving_license` nodes. Some Odoo 19 HR form variants do not contain those
nodes, which caused module installation to fail before the performance fix could
load. The SGT document fields and their layout remain unchanged.


## Performance fix 19.0.1.2.0

The SGT document fields are Many2many relations to `ir.attachment`. On Odoo 19,
a normal Many2many read can make the overridden `ir.attachment._search()` filter
a very large attachment set before the relation table is joined.

This version sets `bypass_search_access=True` only on the SGT attachment
Many2many fields. Odoo 19 then joins the employee relation table first and runs
`_filtered_access('read')` only on attachments actually linked to the employee.
This keeps the final attachment access check in place; it does not use `sudo()`
to expose document contents and does not bypass record security in the returned
field value.

The previous metadata optimization (`groupable=False`, `sortable=False`) is kept
to avoid expensive attachment capability probes in `fields_get()`.
