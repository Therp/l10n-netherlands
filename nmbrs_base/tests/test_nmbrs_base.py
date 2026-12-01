# Copyright 2026 Therp BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0)

from unittest.mock import patch

import zeep

from odoo.exceptions import UserError

from odoo.addons.base.tests.common import BaseCommon

ZEEP_CLIENT = "odoo.addons.nmbrs_base.models.nmbrs_config_mixin.zeep.Client"


class TestNmbrsBase(BaseCommon):
    _test_user_groups = ("base.group_system", "nmbrs_base.group_manager")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write(
            {
                "nmbrs_base_api_domain": "acme.nmbrs.nl",
                "nmbrs_base_api_username": "api@example.com",
                "nmbrs_base_api_key": "secret",
            }
        )

    def test_domain_is_normalized(self):
        self.assertEqual(self.company.nmbrs_base_api_domain, "acme")

    def test_get_client(self):
        with patch(ZEEP_CLIENT) as client_class:
            client = self.company._nmbrs_base_get_client("CompanyService")
        client_class.assert_called_once_with(
            "https://api-sandbox.nmbrs.nl/soap/v3/CompanyService.asmx?WSDL"
        )
        client.set_default_soapheaders.assert_called_once_with(
            {
                "AuthHeaderWithDomain": {
                    "Username": "api@example.com",
                    "Token": "secret",
                    "Domain": "acme",
                }
            }
        )
        self.company.nmbrs_base_api_sandbox = False
        with patch(ZEEP_CLIENT) as client_class:
            self.company._nmbrs_base_get_client("EmployeeService")
        client_class.assert_called_once_with(
            "https://api.nmbrs.nl/soap/v3/EmployeeService.asmx?WSDL"
        )

    def test_fetch_master_data(self):
        with patch(ZEEP_CLIENT) as client_class:
            service = client_class.return_value.service
            service.List_GetAll.return_value = [
                {"ID": 1, "Name": "Company One"},
                {"ID": 2, "Name": "Company Two"},
            ]
            action = self.company.action_nmbrs_base_fetch_master_data()
            nmbrs_companies = self.env["nmbrs.company"].search(action["domain"])
            self.assertEqual(
                sorted(nmbrs_companies.mapped("nmbrs_id")), [1, 2], "Both created"
            )
            self.assertEqual(nmbrs_companies.company_id, self.company)

            service.List_GetAll.return_value = [{"ID": 1, "Name": "Renamed"}]
            self.company.action_nmbrs_base_fetch_master_data()
        updated = self.env["nmbrs.company"].search([("nmbrs_id", "=", 1)])
        self.assertEqual(len(updated), 1, "Existing company is updated, not duplicated")
        self.assertEqual(updated.name, "Renamed")

    def test_fault_raises_user_error(self):
        with patch(ZEEP_CLIENT) as client_class:
            client_class.return_value.service.List_GetAll.side_effect = (
                zeep.exceptions.Fault("2004: Unauthorized access")
            )
            with self.assertRaisesRegex(UserError, "Unauthorized access"):
                self.company.action_nmbrs_base_fetch_master_data()

    def test_settings(self):
        settings = self.env["res.config.settings"].create({})
        self.assertEqual(settings.nmbrs_base_api_domain, "acme")
        with patch(ZEEP_CLIENT) as client_class:
            client_class.return_value.service.List_GetAll.return_value = []
            action = settings.action_nmbrs_base_fetch_master_data()
        self.assertEqual(action["res_model"], "nmbrs.company")
