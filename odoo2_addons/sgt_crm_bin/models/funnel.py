from odoo import fields, models


class Crm002FunnelBinRestore(models.Model):
    _inherit = 'sgt.crm002.funnel'

    group_key = fields.Selection(
        selection_add=[('bin_restore', 'Bin')],
        ondelete={'bin_restore': 'cascade'},
    )

    def _sgt_ensure_default_stages(self):
        other = self.filtered(lambda f: f.group_key != 'bin_restore')
        if other:
            super(Crm002FunnelBinRestore, other)._sgt_ensure_default_stages()
