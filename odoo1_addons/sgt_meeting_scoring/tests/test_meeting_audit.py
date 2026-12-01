# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class TestMeetingScoring(TransactionCase):

    def setUp(self):
        super(TestMeetingScoring, self).setUp()
        self.AuditModel = self.env['sgt.meeting.audit']
        self.CriteriaModel = self.env['sgt.meeting.criteria']
        self.partner = self.env['res.partner'].create({
            'name': 'ANTBIO Korea Co., Ltd',
            'country_id': self.env.ref('base.kr').id if self.env.ref('base.kr', raise_if_not_found=False) else False,
        })

    def test_01_criteria_existence(self):
        """Kiểm tra 4 tiêu chí cốt lõi được nạp thành công"""
        criteria = self.CriteriaModel.search([])
        codes = criteria.mapped('code')
        self.assertIn('uniform', codes, "Phải có tiêu chí Đồng phục")
        self.assertIn('lanyard', codes, "Phải có tiêu chí Thẻ đeo")
        self.assertIn('logo', codes, "Phải có tiêu chí Logo")
        self.assertIn('background', codes, "Phải có tiêu chí Background")

    def test_02_create_audit_initialization(self):
        """Tạo phiếu chấm điểm và kiểm tra khởi tạo 4 dòng tiêu chí mặc định"""
        audit = self.AuditModel.create({
            'meeting_title': 'Họp B2B Matching với ANTBIO Korea',
            'video_url': 'https://youtu.be/WjeUjwsmKck',
            'partner_id': self.partner.id,
        })
        self.assertTrue(audit.name.startswith('AUD/'), "Mã phiếu phải bắt đầu bằng AUD/")
        self.assertEqual(len(audit.line_ids), 4, "Phải tự động tạo 4 dòng tiêu chí")
        self.assertEqual(audit.total_score, 0.0, "Điểm khởi tạo phải là 0")
        self.assertEqual(audit.state, 'draft', "Trạng thái khởi tạo là draft")

    def test_03_youtube_id_extraction(self):
        """Kiểm tra bóc tách mã video YouTube chính xác"""
        v1 = self.AuditModel._extract_youtube_id('https://youtu.be/WjeUjwsmKck')
        self.assertEqual(v1, 'WjeUjwsmKck')
        v2 = self.AuditModel._extract_youtube_id('https://www.youtube.com/watch?v=WjeUjwsmKck')
        self.assertEqual(v2, 'WjeUjwsmKck')

    def test_04_ai_auto_scoring_sample_video(self):
        """Kiểm tra AI chấm điểm chuẩn xác video thực tế WjeUjwsmKck"""
        audit = self.AuditModel.create({
            'meeting_title': 'Kiểm thử AI chấm điểm video mẫu',
            'video_url': 'https://youtu.be/WjeUjwsmKck',
            'partner_id': self.partner.id,
        })
        audit.action_ai_auto_score()
        
        # Kiểm tra kết quả từng tiêu chí
        lines_dict = {l.criteria_code: l for l in audit.line_ids}
        self.assertTrue(lines_dict['background'].is_passed, "Background đỏ SGT phải ĐẠT")
        self.assertEqual(lines_dict['background'].score, 25.0)
        self.assertTrue(lines_dict['logo'].is_passed, "Logo SGT phải ĐẠT")
        self.assertEqual(lines_dict['logo'].score, 25.0)
        self.assertFalse(lines_dict['uniform'].is_passed, "Áo trắng cá nhân phải KHÔNG ĐẠT")
        self.assertEqual(lines_dict['uniform'].score, 0.0)
        self.assertFalse(lines_dict['lanyard'].is_passed, "Không đeo thẻ phải KHÔNG ĐẠT")
        self.assertEqual(lines_dict['lanyard'].score, 0.0)

        # Kiểm tra tổng điểm và xếp loại
        self.assertEqual(audit.total_score, 50.0, "Tổng điểm phải là 50/100")
        self.assertEqual(audit.grade, 'warning', "Xếp loại 50 điểm phải là warning (Cần cải thiện)")
        self.assertTrue(audit.ai_summary, "Phải có nhận xét chi tiết của AI")
        self.assertTrue(audit.is_staff_identified, "Phải nhận diện thành công nhân sự SGT qua Background SGT")
        self.assertIn("Background", audit.identification_detail)

    def test_05_manual_full_score_and_confirm(self):
        """Kiểm tra khi chấm đạt 100 điểm và xác nhận kết quả"""
        audit = self.AuditModel.create({
            'meeting_title': 'Họp mẫu nhân sự xuất sắc',
            'partner_id': self.partner.id,
        })
        for line in audit.line_ids:
            line.write({'is_passed': True, 'score': line.max_score})
        
        audit._compute_total_score()
        self.assertEqual(audit.total_score, 100.0)
        self.assertEqual(audit.grade, 'excellent')

        audit.action_confirm()
        self.assertEqual(audit.state, 'confirmed')
