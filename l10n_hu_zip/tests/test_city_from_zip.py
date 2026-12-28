# ©  2026 Terrabit
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCityFromZip(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hungary = cls.env.ref("base.hu")
        cls.budapest = cls.env.ref("l10n_hu_city.BU")

    def _hu_city(self, zip_code, name):
        return self.env["res.city"].search(
            [("country_id", "=", self.hungary.id), ("zipcode", "=", zip_code), ("name", "=", name)]
        )

    def test_budapest_district(self):
        for zip_code, name in (("1025", "Budapest II"), ("1061", "Budapest VI"), ("1124", "Budapest XII")):
            city, state = self.env["res.partner"]._l10n_hu_city_from_zip(zip_code, "Budapest")
            self.assertEqual(city, self._hu_city(zip_code, name))
            self.assertEqual(state, self.budapest)

    def test_shared_zip(self):
        # 1007 is both "Budapest" and "Budapest Margitsziget": only the county is known
        city, state = self.env["res.partner"]._l10n_hu_city_from_zip("1007")
        self.assertFalse(city)
        self.assertEqual(state, self.budapest)
        # the city name picks the locality
        city, state = self.env["res.partner"]._l10n_hu_city_from_zip("1007", "budapest margitsziget")
        self.assertEqual(city, self._hu_city("1007", "Budapest Margitsziget"))
        # punctuation and the main locality: 1221 is "Budapest XXII" and "Budapest XXII - Budafok"
        city, state = self.env["res.partner"]._l10n_hu_city_from_zip("1221", "Budapest, XXII.")
        self.assertEqual(city, self._hu_city("1221", "Budapest XXII"))
        city, state = self.env["res.partner"]._l10n_hu_city_from_zip("1221", "Budapest")
        self.assertEqual(city, self._hu_city("1221", "Budapest XXII"))

    def test_onchange_zip(self):
        # not saved: other modules may make more fields required on the contact form
        partner_form = Form(self.env["res.partner"])
        partner_form.name = "Kánya Zoltán"
        partner_form.country_id = self.hungary
        partner_form.zip = "1124"
        self.assertEqual(partner_form.city_id, self._hu_city("1124", "Budapest XII"))
        self.assertEqual(partner_form.city, "Budapest XII")
        self.assertEqual(partner_form.state_id, self.budapest)

    def test_fix_wrong_city(self):
        district_1 = self._hu_city("1011", "Budapest I")
        partner = self.env["res.partner"].create(
            {
                "name": "Kánya Zoltán",
                "country_id": self.hungary.id,
                "city_id": district_1.id,
                "city": district_1.name,
                "state_id": self.budapest.id,
                "zip": "1124",
            }
        )
        self.assertEqual(partner.l10n_hu_fix_city_from_zip(), partner)
        self.assertEqual(partner.city_id, self._hu_city("1124", "Budapest XII"))
        self.assertEqual(partner.city, "Budapest XII")
        # nothing left to fix
        self.assertFalse(partner.l10n_hu_fix_city_from_zip())

    def test_other_country_untouched(self):
        partner = self.env["res.partner"].create(
            {"name": "Test RO", "country_id": self.env.ref("base.ro").id, "zip": "1124", "city": "Oradea"}
        )
        self.assertFalse(partner.l10n_hu_fix_city_from_zip())
        self.assertFalse(partner.city_id)

    def test_relink_batch(self):
        district_1 = self._hu_city("1011", "Budapest I")
        partners = self.env["res.partner"].create(
            [
                {"name": f"Partner {zip_code}", "country_id": self.hungary.id, "city_id": district_1.id, "zip": zip_code}
                for zip_code in ("1124", "1124", "1061")
            ]
        )
        last_id, count = self.env["res.partner"]._l10n_hu_relink_batch(partners[0].id - 1)
        self.assertGreaterEqual(count, 3)
        self.assertGreaterEqual(last_id, partners[-1].id)
        self.assertEqual(partners[:2].city_id, self._hu_city("1124", "Budapest XII"))
        self.assertEqual(partners[2].city_id, self._hu_city("1061", "Budapest VI"))

    def test_unlink_old_cities(self):
        City = self.env["res.city"]
        old_used = City.create({"name": "Budapest, I. kerület", "country_id": self.hungary.id})
        old_unused = City.create({"name": "Budapest, II. kerület", "country_id": self.hungary.id})
        self.env["res.partner"].create({"name": "Old", "country_id": self.hungary.id, "city_id": old_used.id})

        deleted = City._l10n_hu_unlink_old_cities()

        self.assertIn(old_unused, deleted)
        self.assertTrue(old_used.exists())
        self.assertTrue(self._hu_city("1124", "Budapest XII").exists())

    def test_county_matching(self):
        from odoo.addons.l10n_hu_city.hooks import _matches

        self.assertTrue(_matches("Csongrád", "Csongrád-Csanád"))
        self.assertTrue(_matches("Bacs-Kiskun", "Bács-Kiskun"))
        self.assertTrue(_matches("Pest", "Pest"))
        self.assertFalse(_matches("Heves", "Békés"))
        self.assertFalse(_matches("Pest", "Budapest"))

    def test_relink_batch_without_tracking(self):
        if "message_ids" not in self.env["res.partner"]._fields:
            self.skipTest("mail is not installed: base_address_extended no longer depends on it")
        district_1 = self._hu_city("1011", "Budapest I")
        partner = self.env["res.partner"].create(
            {"name": "Tracked", "country_id": self.hungary.id, "city_id": district_1.id, "zip": "1124"}
        )
        messages = len(partner.message_ids)
        self.env["res.partner"]._l10n_hu_relink_batch(partner.id - 1)
        self.env.flush_all()
        self.assertEqual(partner.city_id, self._hu_city("1124", "Budapest XII"))
        self.assertEqual(len(partner.message_ids), messages)

    def test_relink_skips_contact_that_cannot_be_written(self):
        from unittest.mock import patch

        district_1 = self._hu_city("1011", "Budapest I")
        good, bad = self.env["res.partner"].create(
            [
                {"name": name, "country_id": self.hungary.id, "city_id": district_1.id, "zip": "1124"}
                for name in ("Good", "Bad")
            ]
        )
        Partner = type(self.env["res.partner"])
        write = Partner.write

        def failing_write(records, vals):
            if bad in records:
                raise ValueError("constraint of another module")
            return write(records, vals)

        with patch.object(Partner, "write", failing_write), self.assertLogs(
            "odoo.addons.l10n_hu_zip.models.res_partner", "WARNING"
        ):
            fixed = (good | bad).l10n_hu_fix_city_from_zip()
        self.assertEqual(fixed, good)
        self.assertEqual(good.city_id, self._hu_city("1124", "Budapest XII"))
        self.assertEqual(bad.city_id, district_1)

    def test_relink_batch_through_parent(self):
        district_1 = self._hu_city("1011", "Budapest I")
        address = {"country_id": self.hungary.id, "city_id": district_1.id, "city": district_1.name, "zip": "1124", "street": "Fő utca 1"}
        parent = self.env["res.partner"].create({"name": "Parent Kft", **address})
        child = self.env["res.partner"].create({"name": "Child", "parent_id": parent.id, "type": "contact"})
        other = self.env["res.partner"].create(
            {"name": "Other", "parent_id": parent.id, "type": "contact"}
        )
        # a contact holding another address than its parent (inconsistent data): written
        # directly, it would copy its address on the parent
        other.sudo()._write({"zip": "1061", "street": "Andrássy út 2"})
        self.env["res.partner"]._l10n_hu_relink_batch(parent.id - 1)
        self.assertEqual(parent.city_id, self._hu_city("1124", "Budapest XII"))
        self.assertEqual(child.city_id, parent.city_id, "relinked through its parent")
        self.assertEqual(parent.zip, "1124", "the parent keeps its own address")
        self.assertEqual(parent.street, "Fő utca 1")
        # standard downstream sync: a contact of type "contact" takes the parent's address
        self.assertEqual(other.zip, "1124")

    def test_relink_batch_wrong_vat(self):
        # a VAT entered wrong before must not stop the relink, which only changes the address
        district_1 = self._hu_city("1011", "Budapest I")
        parent = self.env["res.partner"].with_context(no_vat_validation=True).create(
            {"name": "Csaba", "country_id": self.hungary.id, "vat": "200713583660243", "city_id": district_1.id, "zip": "1124"}
        )
        self.env["res.partner"].with_context(no_vat_validation=True).create(
            {"name": "Csaba delivery", "parent_id": parent.id, "type": "delivery", "country_id": self.hungary.id, "zip": "1061"}
        )
        self.env["res.partner"]._l10n_hu_relink_batch(parent.id - 1)
        self.assertEqual(parent.city_id, self._hu_city("1124", "Budapest XII"))

    def test_cron_resumes_and_finishes(self):
        from unittest.mock import patch

        from odoo.addons.l10n_hu_zip.models.res_partner import RELINK_PARAM

        params = self.env["ir.config_parameter"].sudo()
        district_1 = self._hu_city("1011", "Budapest I")
        partner = self.env["res.partner"].create(
            {"name": "Cron", "country_id": self.hungary.id, "city_id": district_1.id, "zip": "1124"}
        )
        params.set_int(RELINK_PARAM, partner.id - 1)
        Cron = type(self.env["ir.cron"])
        # no time left: the position is saved for the next run
        with patch.object(Cron, "_commit_progress", return_value=0):
            self.env["res.partner"]._cron_l10n_hu_relink_partners()
        self.assertEqual(partner.city_id, self._hu_city("1124", "Budapest XII"))
        self.assertGreaterEqual(params.get_int(RELINK_PARAM), partner.id)
        # nothing left: the position is reset and the cron is deactivated
        with patch.object(Cron, "_commit_progress", return_value=float("inf")) as progress:
            self.env["res.partner"]._cron_l10n_hu_relink_partners()
        self.assertEqual(params.get_int(RELINK_PARAM), 0)
        progress.assert_called_with(remaining=0, deactivate=True)

    def test_relink_concurrency_error_is_raised(self):
        from unittest.mock import patch

        from psycopg2.errors import SerializationFailure

        partner = self.env["res.partner"].create({"name": "Busy", "country_id": self.hungary.id, "zip": "1124"})
        with (
            patch.object(type(partner), "write", side_effect=SerializationFailure()),
            self.assertRaises(SerializationFailure),
        ):
            partner.l10n_hu_fix_city_from_zip()
