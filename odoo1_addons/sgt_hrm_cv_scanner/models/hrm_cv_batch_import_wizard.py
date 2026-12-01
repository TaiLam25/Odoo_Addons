# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class HrmCvBatchImportWizard(models.TransientModel):
    _name = 'hrm.cv.batch.import.wizard'
    _description = 'Wizard Import Nhanh Nhiều CV / Employee'

    attachment_ids = fields.Many2many(
        'ir.attachment',
        string='Chọn nhiều tệp CV (PDF, Ảnh...)',
        required=True,
        help='Tải lên nhiều tệp CV cùng lúc để hệ thống tự động xử lý.'
    )
    auto_scan = fields.Boolean(
        string='Tự động quét AI sau khi tải lên',
        default=True,
        help='Sử dụng Gemini AI để trích xuất thông tin tự động từ các tệp CV.'
    )
    auto_import = fields.Boolean(
        string='Tự động Import vào HRM sau khi quét',
        default=True,
        help='Tự động tạo hoặc cập nhật hồ sơ vào HRM Employee.'
    )
    duplicate_action = fields.Selection(
        [
            ('update', 'Cập nhật vào Employee đã có (Merge/Update)'),
            ('skip', 'Bỏ qua (Giữ nguyên Employee cũ)'),
        ],
        string='Xử lý khi trùng lặp',
        default='update',
        required=True,
        help='Hành động khi phát hiện ứng viên trùng lặp (trùng SĐT hoặc trùng Tên và Email).'
    )

    def action_start_batch_import(self):
        self.ensure_one()
        if not self.attachment_ids:
            raise UserError(_('Vui lòng chọn ít nhất một tệp CV để tải lên.'))

        ScanModel = self.env['hrm.cv.scan']
        DocModel = self.env['hrm.cv.scan.document']
        created_scans = ScanModel.browse()

        for att in self.attachment_ids:
            if not att.datas:
                continue

            clean_name = att.name.rsplit('.', 1)[0] if '.' in (att.name or '') else (att.name or 'New Candidate')
            scan = ScanModel.create({
                'name': clean_name,
                'cv_file': att.datas,
                'cv_filename': att.name,
                'state': 'draft',
            })
            DocModel.create({
                'scan_id': scan.id,
                'document_type': 'cv',
                'filename': att.name,
                'file_data': att.datas,
                'priority': 75,
            })
            created_scans |= scan

        if not created_scans:
            raise UserError(_('Không thể tạo bản ghi từ các tệp đã chọn.'))

        scan_success = 0
        scan_errors = 0
        if self.auto_scan:
            for scan in created_scans:
                try:
                    scan.action_scan_cv()
                    scan_success += 1
                except Exception as e:
                    scan_errors += 1
                    _logger.warning("Lỗi tự động quét AI cho scan #%s: %s", scan.id, e)

        if self.auto_import:
            # Thực hiện import hàng loạt với duplicate handling
            return created_scans.action_import_to_hrm(duplicate_action=self.duplicate_action)

        # Nếu chỉ tải lên và quét mà chưa auto-import
        return {
            'name': _('Danh sách CV vừa tải lên'),
            'type': 'ir.actions.act_window',
            'res_model': 'hrm.cv.scan',
            'view_mode': 'list,form',
            'domain': [('id', 'in', created_scans.ids)],
            'target': 'current',
            'context': {
                'notification': {
                    'title': _('Tải lên CV hoàn tất'),
                    'message': _('Đã tạo %s bản ghi CV Scanner. Quét thành công: %s, Lỗi: %s.') % (
                        len(created_scans), scan_success, scan_errors
                    ),
                    'type': 'success',
                }
            }
        }
