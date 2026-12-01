from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


class TestTask9CreateDeal(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Partner = self.env["res.partner"]
        self.Lead = self.env["crm.lead"]
        self.Wizard = self.env["crm.create.deal.wizard"]
        self.Event = self.env["event.event"]

        # Create test contacts
        self.contact1 = self.Partner.create({
            "name": "Task 9 Test Contact 1",
            "email": "task9_c1@example.com",
            "phone": "+84901000001",
        })
        self.contact2 = self.Partner.create({
            "name": "Task 9 Test Contact 2",
            "email": "task9_c2@example.com",
            "phone": "+84901000002",
        })
        self.contact3 = self.Partner.create({
            "name": "Task 9 Test Contact 3",
            "email": "task9_c3@example.com",
            "phone": "+84901000003",
        })

        # Ensure an event exists
        self.test_event = self.Event.search([], limit=1)
        if not self.test_event:
            self.test_event = self.Event.create({
                "name": "Tech Expo 2026",
                "date_begin": "2026-10-01 09:00:00",
                "date_end": "2026-10-02 18:00:00",
            })

    def test_01_create_deals_success(self):
        """TEST 1: Chọn 3 Contact -> tạo 3 Deal."""
        wizard = self.Wizard.create({
            "name": "Deal Trien Khai Odoo",
            "expected_revenue": 50000000.0,
            "description": "<p>Ghi chu goi enterprise</p>",
            "event_id": self.test_event.id,
            "event_location": "Trung tam hoi nghi Q1",
            "partner_ids": [(6, 0, [self.contact1.id, self.contact2.id, self.contact3.id])],
        })

        action = wizard.action_create_deals()
        self.assertEqual(action.get("type"), "ir.actions.act_window")
        domain_ids = action.get("domain", [("id", "in", [])])[0][2]
        self.assertEqual(len(domain_ids), 3)

        deals = self.Lead.browse(domain_ids)
        self.assertEqual(len(deals), 3)
        self.assertEqual(set(deals.mapped("partner_id")), {self.contact1, self.contact2, self.contact3})
        for deal in deals:
            self.assertEqual(deal.name, "Deal Trien Khai Odoo")
            self.assertEqual(deal.expected_revenue, 50000000.0)
            self.assertEqual(deal.event_id, self.test_event)
            self.assertEqual(deal.event_location, "Trung tam hoi nghi Q1")
            self.assertTrue(deal.description)

    def test_02_duplicate_prevention_all(self):
        """TEST 2: Chạy lại cùng 3 Contact + cùng Event -> không tạo Deal duplicate."""
        # Lan 1: Tao 3 deal
        wizard1 = self.Wizard.create({
            "name": "Deal Khoa 1",
            "expected_revenue": 10000000.0,
            "event_id": self.test_event.id,
            "partner_ids": [(6, 0, [self.contact1.id, self.contact2.id, self.contact3.id])],
        })
        wizard1.action_create_deals()

        total_deals_before = self.Lead.search_count([("event_id", "=", self.test_event.id)])

        # Lan 2: Chay lai cung 3 contact va cung event
        wizard2 = self.Wizard.create({
            "name": "Deal Khoa 1 Lan 2",
            "expected_revenue": 12000000.0,
            "event_id": self.test_event.id,
            "partner_ids": [(6, 0, [self.contact1.id, self.contact2.id, self.contact3.id])],
        })
        res = wizard2.action_create_deals()

        total_deals_after = self.Lead.search_count([("event_id", "=", self.test_event.id)])
        self.assertEqual(total_deals_before, total_deals_after, "Khong duoc tao duplicate Deal cho cung Contact + Event")
        self.assertEqual(res.get("type"), "ir.actions.client")
        self.assertEqual(res.get("tag"), "display_notification")
        self.assertEqual(res["params"]["type"], "warning")

    def test_03_partial_duplicate(self):
        """TEST 3: Chọn 3 Contact, trong đó 1 Contact đã có Deal cùng Event -> tạo 2 Deal mới, bỏ qua 1."""
        # Contact 1 da co deal voi event nay
        self.Lead.create({
            "name": "Existing Deal for Contact 1",
            "partner_id": self.contact1.id,
            "event_id": self.test_event.id,
        })

        wizard = self.Wizard.create({
            "name": "Batch Deal Mix",
            "expected_revenue": 20000000.0,
            "event_id": self.test_event.id,
            "partner_ids": [(6, 0, [self.contact1.id, self.contact2.id, self.contact3.id])],
        })

        action = wizard.action_create_deals()
        # Tra ve notification co chua next action
        self.assertEqual(action.get("type"), "ir.actions.client")
        next_action = action["params"].get("next")
        self.assertTrue(next_action)
        created_ids = next_action["domain"][0][2]
        self.assertEqual(len(created_ids), 2, "Chi duoc tao 2 deal moi cho Contact 2 va Contact 3")

        deals = self.Lead.browse(created_ids)
        self.assertEqual(set(deals.mapped("partner_id")), {self.contact2, self.contact3})

    def test_04_no_contact_selected(self):
        """TEST 4: Không chọn Contact -> báo lỗi rõ ràng."""
        wizard = self.Wizard.create({
            "name": "Deal Empty Contact",
            "partner_ids": False,
        })
        with self.assertRaises(UserError):
            wizard.action_create_deals()

    def test_05_amount_zero(self):
        """TEST 5: Amount = 0 -> xử lý đúng theo thiết kế."""
        wizard = self.Wizard.create({
            "name": "Deal Mien Phi",
            "expected_revenue": 0.0,
            "event_id": self.test_event.id,
            "partner_ids": [(6, 0, [self.contact1.id])],
        })
        action = wizard.action_create_deals()
        created_id = action["domain"][0][2][0]
        deal = self.Lead.browse(created_id)
        self.assertEqual(deal.expected_revenue, 0.0)

    def test_06_empty_event(self):
        """TEST 6: Event rỗng -> xử lý theo validation đã thiết kế (partner_id + event_id=False + name)."""
        # Lan 1: Tao deal khong co event
        wizard1 = self.Wizard.create({
            "name": "Deal Khong Co Event",
            "event_id": False,
            "partner_ids": [(6, 0, [self.contact1.id])],
        })
        action = wizard1.action_create_deals()
        created_id = action["domain"][0][2][0]
        deal = self.Lead.browse(created_id)
        self.assertFalse(deal.event_id)

        # Lan 2: Cung contact va cung ten deal khi event rong -> duplicate
        wizard2 = self.Wizard.create({
            "name": "Deal Khong Co Event",
            "event_id": False,
            "partner_ids": [(6, 0, [self.contact1.id])],
        })
        res = wizard2.action_create_deals()
        self.assertEqual(res.get("type"), "ir.actions.client")
        self.assertEqual(res["params"]["type"], "warning")

    def test_07_empty_notes(self):
        """TEST 7: Notes rỗng -> vẫn tạo Deal bình thường."""
        wizard = self.Wizard.create({
            "name": "Deal Khong Ghi Chu",
            "description": False,
            "event_id": self.test_event.id,
            "partner_ids": [(6, 0, [self.contact1.id])],
        })
        action = wizard.action_create_deals()
        created_id = action["domain"][0][2][0]
        deal = self.Lead.browse(created_id)
        self.assertFalse(deal.description)
        self.assertEqual(deal.name, "Deal Khong Ghi Chu")