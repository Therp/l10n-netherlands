# Copyright 2026 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0)

from odoo import fields, models
from odoo.fields import Domain


class NmbrsAccountMatchMixin(models.AbstractModel):
    _name = "nmbrs.account.match.mixin"
    _description = "A mixin to match account to Nmbrs account"

    nmbrs_code = fields.Char(
        help="Fill in the code(s) of Nmbrs accounts you want to match with this"
        " account. Separate with spaces"
    )

    def _find_from_nmbrs_code(
        self, code, nmbrs_record, journal_line_node, extra_domain=None
    ):
        company = nmbrs_record.company_id
        # account.account is multi-company and its code is company dependent
        model = self.with_company(company)
        extra_domain = Domain.AND(
            [Domain(extra_domain or []), model._check_company_domain(company)]
        )
        return (
            model.search(extra_domain & Domain("nmbrs_code", "=", code), limit=1)
            or model.search(
                extra_domain
                & (
                    Domain("nmbrs_code", "=like", f"{code} %")
                    | Domain("nmbrs_code", "=like", f"% {code}")
                    | Domain("nmbrs_code", "=like", f"% {code} %")
                ),
                limit=1,
            )
            or model.search(extra_domain & Domain("code", "=", code))
        )
