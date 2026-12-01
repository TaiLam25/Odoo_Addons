from unittest.mock import patch, MagicMock
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError
from ..models.odoo2_client import Odoo2Client, Odoo2ConnectionError, Odoo2AuthError


class TestContactSync(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Lead = self.env['crm.lead']
        self.Partner = self.env['res.partner']
        self.RemoteConfig = self.env['sgt.remote.odoo']

        # Ensure active config exists
        self.config = self.RemoteConfig.search([('active', '=', True)], limit=1)
        if not self.config:
            self.config = self.RemoteConfig.create({
                'name': 'Test Remote Odoo 2',
                'url': 'http://host.docker.internal:8071',
                'database': 'sgt_odoo_02',
                'username': 'ethan@saigontrade.vn',
                'password': 'test_password',
                'active': True,
                'timeout': 15,
            })

    def test_01_prepare_local_partner_values(self):
        lead = self.Lead.create({
            'name': 'Opportunity Alpha',
            'contact_name': 'John Doe',
            'x_firstname': 'John',
            'x_lastname': 'Doe',
            'email_from': 'johndoe@example.com',
            'phone': '+84901234567',
            'function': 'Manager',
            'website': 'https://example.com',
            'description': '<p>Customer notes</p>',
        })
        values = lead._prepare_local_partner_values()
        self.assertEqual(values['name'], 'John Doe')
        self.assertEqual(values['email'], 'johndoe@example.com')
        self.assertEqual(values['phone'], '+84901234567')
        self.assertEqual(values['function'], 'Manager')
        self.assertEqual(values['comment'], '<p>Customer notes</p>')

    def test_02_create_or_update_local_partner_by_phone(self):
        # Task 6 requirement: tìm Contact theo phone
        existing_partner = self.Partner.create({
            'name': 'Jane Existing',
            'phone': '+84901234568',
            'email': 'existing@example.com',
        })
        lead = self.Lead.create({
            'name': 'Opportunity Beta',
            'contact_name': 'Jane Updated',
            'phone': '+84901234568',
            'email_from': 'jane_new@example.com',
        })
        partner = lead._create_or_update_local_partner()
        self.assertEqual(partner.id, existing_partner.id)
        self.assertEqual(partner.name, 'Jane Updated')

    def test_03_validate_mapping_rules_and_optional_fields(self):
        source_meta = self.Lead.fields_get()
        target_meta = self.Partner.fields_get()

        # Task 7 requirement: required field missing breaks, optional missing does not break
        rules = [
            {'name': 'Contact Name', 'source_field': 'contact_name', 'target_field': 'name', 'required': True},
            {'name': 'Email', 'source_field': 'email_from', 'target_field': 'email', 'required': False},
            {'name': 'Optional Missing Field', 'source_field': 'x_not_exist', 'target_field': 'x_remote_not_exist', 'required': False},
        ]
        is_valid, valid_mappings, errors, missing = Odoo2Client.validate_mapping(source_meta, target_meta, rules)
        # Optional field missing should NOT make is_valid False
        self.assertTrue(is_valid)
        self.assertEqual(len(errors), 0)
        self.assertEqual(len(missing), 1)

        # Required field missing should make is_valid False
        invalid_rule = [{'name': 'Required Missing', 'source_field': 'phone', 'target_field': 'x_missing_required', 'required': True}]
        is_valid, valid_mappings, errors, missing = Odoo2Client.validate_mapping(source_meta, target_meta, invalid_rule)
        self.assertFalse(is_valid)
        self.assertTrue(any('x_missing_required' in e for e in errors))

    def test_04_missing_name_error(self):
        lead = self.Lead.create({
            'name': '',
            'contact_name': False,
            'partner_name': False,
            'x_firstname': False,
            'x_lastname': False,
        })
        with self.assertRaises(UserError):
            lead.action_sync_contact_odoo12()

    def test_05_custom_fields_mapping_defined(self):
        lead = self.Lead.create({
            'name': 'Lead Custom Test',
            'x_firstname': 'Alice',
            'x_lastname': 'Smith',
            'x_mobilephone': '0909000111',
            'x_jobtitle': 'Software Engineer',
            'x_notes': 'VIP Customer',
            'BD': 'EXPO 2026',
        })
        rules = lead._get_sync_mapping_rules()
        custom_rule_targets = [r['target_field'] for r in rules]
        self.assertIn('x_custome_fields_firstname', custom_rule_targets)
        self.assertIn('x_custome_fields_lastname', custom_rule_targets)
        self.assertIn('x_custome_fields_mobilephone', custom_rule_targets)
        self.assertIn('x_expo', custom_rule_targets)

    def test_06_all_20_custom_fields_declared(self):
        expected_20_targets = [
            'x_custome_fields_firstname',
            'x_custome_fields_lastname',
            'x_custome_fields_mobilephone',
            'x_custome_fields_jobtitle',
            'x_website',
            'x_custome_fields_salutation',
            'x_custome_fields_sgt_country',
            'x_id',
            'x_custome_fields_notes',
            'x_custome_fields_product_category',
            'x_custome_fields_product_details',
            'x_custome_fields_fb_industry',
            'x_custome_fields_url_zalo_group',
            'x_custome_fields_url_whatsapp_group',
            'x_custome_fields_url_fb_profile',
            'x_custome_fields_type_contact',
            'x_expo',
            'x_custome_fields_event',
            'x_custome_fields_event_location',
            'x_custome_fields_email_report',
        ]
        rules = self.Lead._get_sync_mapping_rules()
        targets = [r['target_field'] for r in rules]
        for expected in expected_20_targets:
            self.assertIn(expected, targets, f"Field {expected} missing in mapping rules")

    def test_07_prepare_remote_values_with_custom_fields(self):
        lead = self.Lead.create({
            'name': 'Lead Full 20 Custom Test',
            'contact_name': 'Tester Bob',
            'x_firstname': 'Bob',
            'x_lastname': 'Smith',
            'x_mobilephone': '0912345678',
            'x_jobtitle': 'CTO',
            'x_salutation': 'Mr.',
            'x_country': 'Vietnam',
            'x_getfly_id': 'GET-1234',
            'x_notes': 'Custom note text',
            'x_product_category': 'Category A',
            'x_product_details': 'Detail B',
            'x_fb_industry': 'Tech',
            'x_url_zalo_group': 'https://zalo.me/group1',
            'x_url_whatsapp_group': 'https://whatsapp.com/group1',
            'x_url_fb_profile': 'https://facebook.com/profile1',
            'x_type_contact': 'Partner',
            'BD': 'EXPO 2026',
            'x_event': 'Annual Meet',
            'x_event_location': 'Da Nang',
            'x_email_report': 'reports@test.com',
        })
        mock_client = MagicMock()
        mock_client.fields_get.return_value = {
            'name': {'type': 'char'},
            'phone': {'type': 'char'},
            'email': {'type': 'char'},
            'x_custome_fields_firstname': {'type': 'char'},
            'x_custome_fields_lastname': {'type': 'char'},
            'x_custome_fields_mobilephone': {'type': 'char'},
            'x_custome_fields_jobtitle': {'type': 'char'},
            'x_website': {'type': 'char'},
            'x_custome_fields_salutation': {'type': 'char'},
            'x_custome_fields_sgt_country': {'type': 'char'},
            'x_id': {'type': 'char'},
            'x_custome_fields_notes': {'type': 'text'},
            'x_custome_fields_product_category': {'type': 'char'},
            'x_custome_fields_product_details': {'type': 'text'},
            'x_custome_fields_fb_industry': {'type': 'char'},
            'x_custome_fields_url_zalo_group': {'type': 'char'},
            'x_custome_fields_url_whatsapp_group': {'type': 'char'},
            'x_custome_fields_url_fb_profile': {'type': 'char'},
            'x_custome_fields_type_contact': {'type': 'char'},
            'x_expo': {'type': 'char'},
            'x_custome_fields_event': {'type': 'char'},
            'x_custome_fields_event_location': {'type': 'char'},
            'x_custome_fields_email_report': {'type': 'char'},
        }
        values = lead._prepare_remote_partner_values(mock_client)
        self.assertEqual(values['x_custome_fields_firstname'], 'Bob')
        self.assertEqual(values['x_custome_fields_lastname'], 'Smith')
        self.assertEqual(values['x_custome_fields_mobilephone'], '0912345678')
        self.assertEqual(values['x_id'], 'GET-1234')
        self.assertEqual(values['x_expo'], 'EXPO 2026')
        self.assertEqual(values['x_custome_fields_event_location'], 'Da Nang')
        self.assertEqual(values['x_custome_fields_url_zalo_group'], 'https://zalo.me/group1')

    def test_08_retry_action_delegation(self):
        lead = self.Lead.create({
            'name': 'Retry Test Lead',
            'contact_name': 'Retry Contact',
        })
        with patch.object(lead.__class__, 'action_sync_contact_odoo12') as mock_sync:
            lead.action_retry_sync_contact()
            mock_sync.assert_called_once()

    def test_09_cron_retry_failed_leads(self):
        lead_failed = self.Lead.create({
            'name': 'Failed Lead for Cron Retry',
            'contact_name': 'Failed Contact',
            'sync_status': 'failed',
        })
        with patch.object(lead_failed.__class__, 'action_sync_contact_odoo12') as mock_sync:
            self.Lead.cron_retry_failed_contact_sync()
            mock_sync.assert_called()


