"""Salary Structure Assignment extension: statutory employer heads in CTC.

A Salary Structure formula cannot read Statutory Settings, so the employer rows
evaluate to 0. HRMS calls `apply_regional_ctc_components` after evaluating the
structure, for the CTC on the assignment and for the Employee CTC Break-up report.
"""

import frappe
from frappe.utils import flt

from saral_hrms import statutory
from saral_hrms.validators import _uses_daily_rates


class StatutoryAssignment:
	def apply_regional_ctc_components(self, rows_by_type, data):
		earnings = {
			row.salary_component: flt(row.default_amount)
			for row in rows_by_type["earnings"]
			if not row.statistical_component
		}
		amounts = statutory.calculate(
			frappe.get_cached_doc("Statutory Settings"),
			self.from_date,
			basic_da=earnings.get(statutory.BASIC, 0) + earnings.get(statutory.DEARNESS, 0),
			gross=sum(earnings.values()),
			gender=frappe.db.get_value("Employee", self.employee, "gender"),
			pf_category=self.get("custom_pf_category"),
			esi_applicable=self.get("custom_esi_applicable"),
			bonus_choice=self.get("custom_bonus_applicable"),
			is_worker=_uses_daily_rates(self.salary_structure),
		)
		for head in statutory.EMPLOYER:
			self.upsert_employer_contribution(rows_by_type, data, head, amounts.get(head, 0))
