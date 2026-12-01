# Copyright 2026 Therp BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0)

from unittest.mock import MagicMock

import zeep

from odoo.exceptions import UserError

from odoo.addons.base.tests.common import BaseCommon


class TestNmbrsHr(BaseCommon):
    _test_user_groups = (
        "base.group_user",
        "hr.group_hr_user",
        "nmbrs_base.group_manager",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.nmbrs_company = cls.env["nmbrs.company"].create(
            {"nmbrs_id": 42, "name": "ACME", "company_id": cls.env.company.id}
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Jan de Vries",
                "work_email": "jan@example.com",
                "nmbrs_start_date": "2026-01-01",
                "marital": "married",
                "sex": "male",
                "country_id": cls.env.ref("base.nl").id,
                "identification_id": "123456789",
            }
        )

    def _client(self, nmbrs_id=555):
        client = MagicMock()
        client.service.Employee_Insert.return_value = nmbrs_id
        return client

    def test_start_date_mandatory(self):
        self.employee.nmbrs_start_date = False
        with self.assertRaisesRegex(UserError, "Start date is mandatory"):
            self.employee._nmbrs_hr_push(client=self._client())

    def test_push_inserts_once(self):
        client = self._client()
        self.employee._nmbrs_hr_push(client=client)
        self.employee._nmbrs_hr_push(client=client)
        client.service.Employee_Insert.assert_called_once()
        self.assertEqual(client.service.PersonalInfo_UpdateCurrent.call_count, 2)
        self.assertEqual(self.employee.nmbrs_id, 555)
        kwargs = client.service.Employee_Insert.call_args.kwargs
        self.assertEqual(kwargs["CompanyId"], 42, "Default Nmbrs company is used")
        self.assertEqual(kwargs["FirstName"], "Jan de")
        self.assertEqual(kwargs["LastName"], "Vries")

    def test_explicit_nmbrs_company(self):
        other = self.env["nmbrs.company"].create({"nmbrs_id": 43, "name": "Other"})
        self.employee.nmbrs_company_id = other
        client = self._client()
        self.employee._nmbrs_hr_push(client=client)
        self.assertEqual(
            client.service.Employee_Insert.call_args.kwargs["CompanyId"], 43
        )

    def test_single_name(self):
        self.employee.name = "Cher"
        kwargs = self.employee._nmbrs_hr_to_employee_insert_kwargs()
        self.assertEqual((kwargs["FirstName"], kwargs["LastName"]), ("", "Cher"))

    def test_personal_info(self):
        client = self._client()
        self.employee._nmbrs_hr_push(client=client)
        info = client.service.PersonalInfo_UpdateCurrent.call_args.kwargs[
            "PersonalInfo"
        ]
        self.assertEqual(info["Id"], 555)
        self.assertEqual(info["EmailWork"], "jan@example.com")
        self.assertEqual(info["BurgerlijkeStaat"], "Gehuwd")
        self.assertEqual(info["Gender"], "male")
        self.assertEqual(info["NationalityCode"], 1)
        self.assertEqual(info["IdentificationType"], "10")
        self.assertEqual(info["IdentificationNumber"], "123456789")

    def test_personal_info_defaults(self):
        self.employee.write({"sex": False, "identification_id": False})
        info = self.employee._nmbrs_hr_to_personal_info()
        self.assertEqual(info["Gender"], "unknown")
        self.assertEqual(info["IdentificationType"], "0")
        self.assertIsNone(info["IdentificationNumber"])

    def test_fault_raises_user_error(self):
        client = self._client()
        client.service.Employee_Insert.side_effect = zeep.exceptions.Fault(
            "Employee already exists"
        )
        with self.assertRaisesRegex(UserError, "Employee already exists"):
            self.employee._nmbrs_hr_push(client=client)
        self.assertFalse(self.employee.nmbrs_id)
