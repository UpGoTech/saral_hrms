import frappe
from frappe.tests import IntegrationTestCase

from saral_hrms import statutory
from saral_hrms.install import SEED_ROWS


def _settings(**tables):
	rows = {name: [frappe._dict(r) for r in SEED_ROWS[name]] for name in SEED_ROWS}
	rows.update({name: [frappe._dict(r) for r in value] for name, value in tables.items()})
	return frappe._dict(rows)


def _calc(on="2026-09-30", **kw):
	args = dict(basic_da=30000, gross=40000, gender="Male", pf_category="No PF", esi_applicable=0)
	args.update(kw)
	return statutory.calculate(_settings(), on, **args)


class TestStatutory(IntegrationTestCase):
	def test_no_pf_has_no_pf_rows(self):
		amounts = _calc(pf_category="No PF")
		self.assertFalse(set(amounts) & {statutory.PF, statutory.ER_PF, statutory.ER_EPS})

	def test_limited_pf_caps_at_the_ceiling_on_each_side_of_17_sep_2026(self):
		self.assertEqual(_calc("2026-08-31", pf_category="Limited PF")[statutory.PF], 1800)
		self.assertEqual(_calc("2026-09-30", pf_category="Limited PF")[statutory.PF], 3000)

	def test_full_pf_uses_all_basic_and_da(self):
		amounts = _calc(pf_category="Full PF", basic_da=40000)
		self.assertEqual(amounts[statutory.PF], 4800)
		# EPS stays on the ceiling, the rest of the 12% is Employer PF
		self.assertEqual(amounts[statutory.ER_EPS], round(25000 * 0.0833))
		self.assertEqual(amounts[statutory.ER_PF], 4800 - amounts[statutory.ER_EPS])

	def test_new_effective_date_row_is_all_it_takes_to_change_a_rate(self):
		new = [
			{"effective_from": "2026-09-17", "wage_ceiling": 25000, "employee_rate": 12,
			 "eps_rate": 8.33, "edli_rate": 0.5, "admin_rate": 0.5},
			{"effective_from": "2027-04-01", "wage_ceiling": 30000, "employee_rate": 12,
			 "eps_rate": 8.33, "edli_rate": 0.5, "admin_rate": 0.5},
		]
		settings = _settings(pf_rates=new)
		args = dict(basic_da=40000, gross=40000, gender="Male", pf_category="Limited PF", esi_applicable=0)
		self.assertEqual(statutory.calculate(settings, "2027-03-31", **args)[statutory.PF], 3000)
		self.assertEqual(statutory.calculate(settings, "2027-04-30", **args)[statutory.PF], 3600)

	def test_esi_rounds_up_and_stops_above_the_threshold(self):
		amounts = _calc(esi_applicable=1, basic_da=20000)
		self.assertEqual(amounts[statutory.ESI], 150)
		self.assertEqual(amounts[statutory.ER_ESI], 650)
		self.assertNotIn(statutory.ESI, _calc(esi_applicable=1, basic_da=21001))
		self.assertNotIn(statutory.ESI, _calc(esi_applicable=0, basic_da=20000))

	def test_maharashtra_pt_by_gender_and_february(self):
		self.assertNotIn(statutory.PT, _calc(gross=7500))
		self.assertEqual(_calc(gross=9000)[statutory.PT], 175)
		self.assertEqual(_calc("2026-05-31", gross=40000)[statutory.PT], 200)
		self.assertEqual(_calc("2027-02-28", gross=40000)[statutory.PT], 300)
		self.assertNotIn(statutory.PT, _calc(gross=20000, gender="Female"))
		self.assertEqual(_calc(gross=30000, gender="Female")[statutory.PT], 200)

	def test_lwf_is_flat_25_and_75_in_june_and_december_only(self):
		for gross in (2500, 40000):
			june = _calc("2026-06-30", gross=gross)
			self.assertEqual((june[statutory.LWF], june[statutory.ER_LWF]), (25, 75))
		self.assertNotIn(statutory.LWF, _calc("2026-07-31", gross=40000))
		self.assertIn(statutory.LWF, _calc("2026-12-31", gross=40000))

	def test_lwf_before_the_2024_act_uses_the_old_slab(self):
		self.assertEqual(_calc("2023-06-30", gross=40000)[statutory.LWF], 12)


	def test_gratuity_is_basic_da_over_312_times_15(self):
		self.assertEqual(_calc(basic_da=30000)[statutory.ER_GRATUITY], 1442)

	def test_staff_bonus_is_fixed_only_when_yes(self):
		self.assertNotIn(statutory.ER_BONUS, _calc())
		self.assertNotIn(statutory.ER_BONUS, _calc(bonus_choice="No"))
		self.assertEqual(_calc(bonus_choice="Yes")[statutory.ER_BONUS], 3900)

	def test_worker_bonus_defaults_to_yes_at_20_percent_of_basic_da(self):
		self.assertEqual(_calc(is_worker=True)[statutory.ER_BONUS], 6000)
		self.assertNotIn(statutory.ER_BONUS, _calc(is_worker=True, bonus_choice="No"))
