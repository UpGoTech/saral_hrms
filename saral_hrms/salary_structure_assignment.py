"""Salary Structure Assignment extension: statutory employer heads in CTC.

A Salary Structure formula cannot read Statutory Settings, so the employer rows
evaluate to 0. HRMS calls `apply_regional_ctc_components` after evaluating the
structure, for the CTC on the assignment and for the Employee CTC Break-up report.
"""

import frappe
from frappe.utils import flt

from saral_hrms import statutory
from saral_hrms.validators import WORKER_DAYS_PER_MONTH, _uses_daily_rates


class StatutoryAssignment:
	def _get_component_eval_context(self):
		data = super()._get_component_eval_context()
		if _uses_daily_rates(self.salary_structure):
			data.payment_days = WORKER_DAYS_PER_MONTH
		return data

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
		for head in statutory.DEDUCTIONS:
			self._upsert_deduction(rows_by_type["deductions"], data, head, amounts.get(head, 0))

	def _upsert_deduction(self, rows, data, head, amount):
		"""Set a statutory deduction row, or add it when the structure has none."""
		row = next((r for r in rows if r.salary_component == head), None)
		if row is None:
			if not flt(amount):
				return
			# borrow the flags of a sibling row: every row carries the same set of keys
			component = frappe.db.get_value(
				"Salary Component", head, ["salary_component_abbr", "depends_on_payment_days"],
				as_dict=True,
			)
			row = frappe._dict(
				salary_component=head, abbr=component.salary_component_abbr,
				depends_on_payment_days=component.depends_on_payment_days,
				condition=None, condition_met=True, formula=None, amount_based_on_formula=0,
				statistical_component=0, do_not_include_in_total=0,
				precision=frappe.get_precision("Salary Detail", "amount"),
			)
			rows.append(row)
		row.formula = None
		row.amount_based_on_formula = 0
		row.default_amount = row.amount = flt(amount, row.precision)
		if row.abbr:
			data[row.abbr] = row.default_amount
