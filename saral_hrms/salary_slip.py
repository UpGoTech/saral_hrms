"""Salary Slip extension: sets the statutory heads from Statutory Settings.

A Salary Structure formula cannot read a settings page, so the structure keeps the
statutory rows with a formula of 0 and these hooks replace the amounts. HRMS calls
both hooks before it totals the slip, so net pay already includes them.
"""

import frappe
from frappe.utils import flt

from saral_hrms import statutory
from saral_hrms.validators import WORKER_DAYS_PER_MONTH, _uses_daily_rates


class StatutorySalarySlip:
	def get_working_days_details(self, lwp=None, for_preview=0, lwp_days_corrected=None):
		super().get_working_days_details(lwp, for_preview, lwp_days_corrected)
		if for_preview and _uses_daily_rates(self.salary_structure):
			self.payment_days = WORKER_DAYS_PER_MONTH

	def apply_regional_deductions(self):
		self._set_statutory("deductions", statutory.DEDUCTIONS)

	def apply_regional_employer_contributions(self):
		self._set_statutory("employer_contributions", statutory.EMPLOYER)

	def _set_statutory(self, table, heads):
		if not self.salary_structure:
			return

		amounts = self._statutory_amounts()
		self.set(table, [row for row in self.get(table) if row.salary_component not in heads])
		for head in heads:
			if amounts.get(head):
				component = frappe.get_cached_doc("Salary Component", head).as_dict()
				component["abbr"] = component.salary_component_abbr
				self.update_component_row(component, amounts[head], table)

	def _statutory_amounts(self):
		assignment = self._get_ssa_doc()
		basic_da = sum(
			flt(row.amount)
			for row in self.earnings
			if row.salary_component in (statutory.BASIC, statutory.DEARNESS)
		)
		return statutory.calculate(
			frappe.get_cached_doc("Statutory Settings"),
			self.end_date,
			basic_da=basic_da,
			gross=self.gross_pay,
			gender=frappe.db.get_value("Employee", self.employee, "gender"),
			pf_category=assignment.get("custom_pf_category"),
			esi_applicable=assignment.get("custom_esi_applicable"),
			bonus_choice=assignment.get("custom_bonus_applicable"),
			is_worker=_uses_daily_rates(self.salary_structure),
		)
