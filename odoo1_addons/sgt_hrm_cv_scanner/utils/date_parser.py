# -*- coding: utf-8 -*-
import re

def parse_date(date_str):
    if not date_str:
        return False
    # Clean string
    date_str = date_str.strip()

    def _valid(y, m, d):
        try:
            y, m, d = int(y), int(m), int(d)
        except (TypeError, ValueError):
            return None
        # Basic sanity checks to avoid writing garbage/impossible dates
        if not (1 <= m <= 12):
            return None
        if not (1 <= d <= 31):
            return None
        if not (1900 <= y <= 2100):
            return None
        # Reject day counts that are impossible for the given month (leap year aware)
        days_in_month = [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28,
                          31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        if d > days_in_month[m - 1]:
            return None
        return f"{y:04d}-{m:02d}-{d:02d}"

    # dd/mm/yyyy or dd-mm-yyyy
    match = re.search(r'(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})', date_str)
    if match:
        d, m, y = match.groups()
        result = _valid(y, m, d)
        if result:
            return result
    # yyyy-mm-dd
    match_iso = re.search(r'(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})', date_str)
    if match_iso:
        y, m, d = match_iso.groups()
        result = _valid(y, m, d)
        if result:
            return result
    return False
