# Copyright 2026 Therp BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0)

from unittest.mock import MagicMock, patch

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

ZEEP_CLIENT = "odoo.addons.nmbrs_base.models.nmbrs_config_mixin.zeep.Client"

JOURNAL_XML = b"""<journal>
    <transaction>
        <header><date>20260131</date></header>
        <lines>
            <line>
                <dim1>NM400</dim1>
                <description>Gross wages</description>
                <value>1000.00</value>
                <debitcredit>debit</debitcredit>
            </line>
            <line>
                <dim1>NM160</dim1>
                <description>Wage tax</description>
                <value>1000.00</value>
                <debitcredit>credit</debitcredit>
            </line>
        </lines>
    </transaction>
</journal>"""

RUN = {
    "ID": 7,
    "Description": "January",
    "Number": 1,
    "Year": 2026,
    "PeriodStart": 1,
    "PeriodEnd": 1,
    "RunAt": "2026-01-25",
    "IsLocked": True,
}


class TestNmbrsAccount(AccountTestInvoicingCommon):
    @classmethod
    def get_default_groups(cls):
        return super().get_default_groups() | cls.env.ref("nmbrs_base.group_manager")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.nmbrs_company = cls.env["nmbrs.company"].create(
            {"nmbrs_id": 42, "name": "ACME", "company_id": cls.env.company.id}
        )
        cls.nmbrs_run = cls.env["nmbrs.run"]._create_from_nmbrs(RUN, cls.nmbrs_company)
        cls.account_wages = cls.company_data["default_account_expense"].copy(
            {"code": "400900"}
        )
        cls.account_wages.nmbrs_code = "NM400"
        cls.account_tax = cls.company_data["default_account_expense"].copy(
            {"code": "160900"}
        )
        cls.account_tax.nmbrs_code = "NM150 NM160 NM170"

    def test_fetch_costcenters(self):
        with patch(ZEEP_CLIENT) as client_class:
            service = client_class.return_value.service
            service.List_GetAll.return_value = [{"ID": 42, "Name": "ACME"}]
            service.CostCenter_GetList.return_value = [
                {"Id": 5, "Code": "CC5", "Description": "Sales"}
            ]
            self.env.company.action_nmbrs_base_fetch_master_data()
            service.CostCenter_GetList.return_value = [
                {"Id": 5, "Code": "CC5", "Description": "Sales NL"}
            ]
            self.env.company.action_nmbrs_base_fetch_master_data()
        costcenter = self.nmbrs_company.nmbrs_costcenter_ids
        self.assertEqual(len(costcenter), 1)
        self.assertEqual(costcenter.name, "Sales NL")
        self.assertEqual(costcenter.nmbrs_code, "CC5")

    def test_import_runs(self):
        client = MagicMock()
        client.service.Run_GetList.return_value = [
            dict(RUN, Description="January (corrected)"),
            dict(RUN, ID=8, Number=2, Description="February", IsLocked=False),
        ]
        wizard = self.env["nmbrs.run.import.wizard"].create(
            {"nmbrs_company_id": self.nmbrs_company.id, "year": 2026}
        )
        wizard.action_import(client=client)
        client.service.Run_GetList.assert_called_once_with(CompanyId=42, Year=2026)
        runs = self.nmbrs_company.nmbrs_run_ids
        self.assertEqual(len(runs), 2)
        self.assertEqual(self.nmbrs_run.name, "January (corrected)")
        self.assertFalse(runs.filtered(lambda r: r.nmbrs_id == 8).nmbrs_is_locked)

    def test_match_account(self):
        Account = self.env["account.account"]
        self.assertEqual(
            Account._find_from_nmbrs_code("NM400", self.nmbrs_run, None),
            self.account_wages,
        )
        for code in ("NM150", "NM160", "NM170"):
            self.assertEqual(
                Account._find_from_nmbrs_code(code, self.nmbrs_run, None),
                self.account_tax,
            )
        self.assertEqual(
            Account._find_from_nmbrs_code("400900", self.nmbrs_run, None),
            self.account_wages,
            "Falls back to the account code",
        )
        self.assertFalse(Account._find_from_nmbrs_code("NM16", self.nmbrs_run, None))

    def test_match_account_other_company(self):
        other = self.setup_other_company()["company"]
        account = self.company_data["default_account_expense"].copy(
            {"code": "999900", "company_ids": [other.id]}
        )
        account.with_company(other).nmbrs_code = "NM999"
        self.assertFalse(
            self.env["account.account"]._find_from_nmbrs_code(
                "NM999", self.nmbrs_run, None
            )
        )

    def test_match_analytic_account(self):
        plan = self.env["account.analytic.plan"].create({"name": "Nmbrs"})
        analytic = self.env["account.analytic.account"].create(
            {"name": "Sales", "plan_id": plan.id, "nmbrs_code": "CC5"}
        )
        self.assertEqual(
            self.env["account.analytic.account"]._find_from_nmbrs_code(
                "CC5", self.nmbrs_run, None
            ),
            analytic,
        )

    def test_import_move(self):
        client = MagicMock()
        client.service.Journals_GetByRunCompany.return_value = JOURNAL_XML
        self.nmbrs_run.action_import_move(client=client)
        client.service.Journals_GetByRunCompany.assert_called_once_with(
            CompanyId=42, RunId=7
        )
        move = self.nmbrs_run.move_id
        self.assertEqual(move.state, "posted")
        self.assertEqual(str(move.date), "2026-01-31")
        self.assertRecordValues(
            move.line_ids.sorted("debit", reverse=True),
            [
                {
                    "account_id": self.account_wages.id,
                    "name": "Gross wages",
                    "debit": 1000.0,
                    "credit": 0.0,
                },
                {
                    "account_id": self.account_tax.id,
                    "name": "Wage tax",
                    "debit": 0.0,
                    "credit": 1000.0,
                },
            ],
        )
