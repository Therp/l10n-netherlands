# Copyright 2026 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0)

from odoo import models


class ResCompany(models.Model):
    _inherit = ("res.company", "nmbrs.config.mixin")
    _name = "res.company"

    def action_nmbrs_base_fetch_master_data(self):
        return super(
            ResCompany, self.with_context(default_company_id=self.id)
        ).action_nmbrs_base_fetch_master_data()
