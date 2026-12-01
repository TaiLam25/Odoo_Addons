# -*- coding: utf-8 -*-
"""Installation helpers for adopting existing manual x_ fields.

The current SGT database already contains a number of fields created from the
Odoo technical Fields UI.  When this module is installed on that database we
want the Python definitions to take ownership of the same columns instead of
creating parallel data structures.

For scalar fields the database columns already have the same technical names.
For many2many attachment fields we preserve the existing rows by renaming the
manual relation table (and relation columns when necessary) to the canonical
names used by this addon before Odoo initializes the Python fields.
"""

from collections import Counter

from psycopg2 import sql as psql

from odoo.exceptions import UserError


EXPECTED_TYPES = {
    "x_ctv_lp_status": "selection",
    "x_current_status": "char",
    "x_current_status_list": "selection",
    "x_disc": "char",
    "x_doc_asset_grant_files": "many2many",
    "x_doc_asset_request_files": "many2many",
    "x_doc_cccd_files": "many2many",
    "x_doc_cv_files": "many2many",
    "x_doc_employee_info_files": "many2many",
    "x_doc_handover_minutes_files": "many2many",
    "x_doc_intern_contract_files": "many2many",
    "x_doc_nda_files": "many2many",
    "x_doc_student_card_files": "many2many",
    "x_doc_syll_files": "many2many",
    "x_emp_code": "char",
    "x_eq": "float",
    "x_headcount": "char",
    "x_headcount_list": "selection",
    "x_hometown": "char",
    "x_household_book_no": "char",
    "x_household_head_name": "char",
    "x_household_head_birthday": "date",
    "x_hrd_responsible": "char",
    "x_id_issue_place": "char",
    "x_join_date": "date",
    "x_leave_date": "date",
    "x_permanent_address": "text",
    "x_portrait_image": "binary",
    "x_portrait_image_name": "char",
    "x_portrait_photos": "many2many",
    "x_private_email": "char",
    "x_probation_pass_date": "date",
    "x_temporary_address": "text",
    "x_tncn_tax_code": "char",
    "x_tts_contact1_name": "char",
    "x_tts_contact1_relationship": "selection",
    "x_tts_contact1_sdt": "char",
    "x_tts_contact2_name": "char",
    "x_tts_contact2_relationship": "selection",
    "x_tts_contact2_sdt": "char",
    "x_tts_contact_status": "selection",
}

M2M_TARGETS = {
    "x_doc_employee_info_files": ("sgt_hr_emp_doc_employee_info_rel", "employee_id", "attachment_id"),
    "x_doc_cv_files": ("sgt_hr_emp_doc_cv_rel", "employee_id", "attachment_id"),
    "x_doc_cccd_files": ("sgt_hr_emp_doc_cccd_rel", "employee_id", "attachment_id"),
    "x_doc_student_card_files": ("sgt_hr_emp_doc_student_card_rel", "employee_id", "attachment_id"),
    "x_doc_syll_files": ("sgt_hr_emp_doc_syll_rel", "employee_id", "attachment_id"),
    "x_doc_handover_minutes_files": ("sgt_hr_emp_doc_handover_rel", "employee_id", "attachment_id"),
    "x_doc_intern_contract_files": ("sgt_hr_emp_doc_intern_contract_rel", "employee_id", "attachment_id"),
    "x_doc_asset_request_files": ("sgt_hr_emp_doc_asset_request_rel", "employee_id", "attachment_id"),
    "x_doc_asset_grant_files": ("sgt_hr_emp_doc_asset_grant_rel", "employee_id", "attachment_id"),
    "x_doc_nda_files": ("sgt_hr_emp_doc_nda_rel", "employee_id", "attachment_id"),
    "x_portrait_photos": ("sgt_hr_emp_portrait_photos_rel", "employee_id", "attachment_id"),
}

DEFAULT_MANUAL_M2M = (
    "x_hr_employee_ir_attachment_rel",
    "hr_employee_id",
    "ir_attachment_id",
)


def _table_exists(cr, table):
    cr.execute("SELECT to_regclass(%s)", (table,))
    return bool(cr.fetchone()[0])


def _column_exists(cr, table, column):
    cr.execute(
        """
        SELECT 1
          FROM information_schema.columns
         WHERE table_schema = current_schema()
           AND table_name = %s
           AND column_name = %s
         LIMIT 1
        """,
        (table, column),
    )
    return bool(cr.fetchone())


def _rename_table(cr, old_table, new_table):
    cr.execute(
        psql.SQL("ALTER TABLE {} RENAME TO {}").format(
            psql.Identifier(old_table),
            psql.Identifier(new_table),
        )
    )


def _rename_column(cr, table, old_column, new_column):
    if old_column == new_column:
        return
    if not _column_exists(cr, table, old_column):
        return
    if _column_exists(cr, table, new_column):
        return
    cr.execute(
        psql.SQL("ALTER TABLE {} RENAME COLUMN {} TO {}").format(
            psql.Identifier(table),
            psql.Identifier(old_column),
            psql.Identifier(new_column),
        )
    )


def _merge_relation_rows(cr, source_table, source_col1, source_col2, target_table, target_col1, target_col2):
    if not (
        _column_exists(cr, source_table, source_col1)
        and _column_exists(cr, source_table, source_col2)
        and _column_exists(cr, target_table, target_col1)
        and _column_exists(cr, target_table, target_col2)
    ):
        return

    query = psql.SQL(
        """
        INSERT INTO {target} ({tc1}, {tc2})
        SELECT DISTINCT s.{sc1}, s.{sc2}
          FROM {source} s
         WHERE NOT EXISTS (
               SELECT 1
                 FROM {target} t
                WHERE t.{tc1} = s.{sc1}
                  AND t.{tc2} = s.{sc2}
         )
        """
    ).format(
        target=psql.Identifier(target_table),
        tc1=psql.Identifier(target_col1),
        tc2=psql.Identifier(target_col2),
        source=psql.Identifier(source_table),
        sc1=psql.Identifier(source_col1),
        sc2=psql.Identifier(source_col2),
    )
    cr.execute(query)


def _migrate_many2many_tables(env, existing_rows):
    # Compute the source relation used by each existing manual field.
    sources = {}
    for row in existing_rows:
        if row["name"] not in M2M_TARGETS or row["ttype"] != "many2many":
            continue
        sources[row["name"]] = (
            row["relation_table"] or DEFAULT_MANUAL_M2M[0],
            row["column1"] or DEFAULT_MANUAL_M2M[1],
            row["column2"] or DEFAULT_MANUAL_M2M[2],
        )

    # If several manual fields point to one non-empty relation table, their rows
    # cannot be separated reliably. Refuse to guess instead of mixing documents.
    source_counts = Counter(source[0] for source in sources.values())
    for source_table, count in source_counts.items():
        if count <= 1 or not _table_exists(env.cr, source_table):
            continue
        env.cr.execute(psql.SQL("SELECT COUNT(*) FROM {}").format(psql.Identifier(source_table)))
        row_count = env.cr.fetchone()[0]
        if row_count:
            names = sorted(name for name, source in sources.items() if source[0] == source_table)
            raise UserError(
                "Không thể tự động chuyển các trường tài liệu vì nhiều field đang dùng chung "
                f"relation table '{source_table}' có dữ liệu: {', '.join(names)}. "
                "Hãy backup DB và tách relation table trước khi cài addon."
            )

    for field_name, source in sources.items():
        source_table, source_col1, source_col2 = source
        target_table, target_col1, target_col2 = M2M_TARGETS[field_name]

        if not _table_exists(env.cr, source_table):
            continue

        if source_table != target_table:
            if not _table_exists(env.cr, target_table):
                _rename_table(env.cr, source_table, target_table)
                source_table = target_table
            else:
                _merge_relation_rows(
                    env.cr,
                    source_table,
                    source_col1,
                    source_col2,
                    target_table,
                    target_col1,
                    target_col2,
                )
                # Leave the old source table untouched as a safety backup.
                continue

        _rename_column(env.cr, source_table, source_col1, target_col1)
        _rename_column(env.cr, source_table, source_col2, target_col2)


def pre_init_hook(env):
    names = tuple(EXPECTED_TYPES)
    env.cr.execute(
        """
        SELECT name, ttype, state, relation_table, column1, column2
          FROM ir_model_fields
         WHERE model = 'hr.employee'
           AND name IN %s
        """,
        (names,),
    )
    rows = env.cr.dictfetchall()

    wrong_types = [
        f"{row['name']}: DB={row['ttype']} / addon={EXPECTED_TYPES[row['name']]}"
        for row in rows
        if row["ttype"] != EXPECTED_TYPES[row["name"]]
    ]
    if wrong_types:
        raise UserError(
            "Không thể cài SGT HR Employee Profile vì có field cùng tên nhưng khác kiểu dữ liệu:\n- "
            + "\n- ".join(wrong_types)
        )

    # Do not silently take ownership of a field that is already provided by a
    # different Python addon. Existing SGT screenshots show these target fields
    # as Custom Field (manual), so a base field here signals a name collision.
    base_conflicts = [row["name"] for row in rows if row["state"] == "base"]
    if base_conflicts:
        raise UserError(
            "Các field sau đã là Base Field từ addon khác: "
            + ", ".join(sorted(base_conflicts))
            + ". Hãy kiểm tra addon cũ trước khi cài để tránh khai báo trùng."
        )

    manual_rows = [row for row in rows if row["state"] == "manual"]
    _migrate_many2many_tables(env, manual_rows)

    if manual_rows:
        env.cr.execute(
            """
            UPDATE ir_model_fields
               SET state = 'base'
             WHERE model = 'hr.employee'
               AND name IN %s
               AND state = 'manual'
            """,
            (tuple(row["name"] for row in manual_rows),),
        )
