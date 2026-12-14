"""Guards around the assignment-driven component amounts.

Nothing here computes pay. Frappe's formula engine does that: a Currency field on
Salary Structure Assignment resolves inside a Salary Structure formula by its bare
name. These hooks only stop the three ways that setup can go wrong silently.
"""

import frappe
from frappe import _
from frappe.utils import flt

from saral_hrms.install import COMPONENTS, FIELD_NAMES

AMOUNT_FIELDS = [f for f in FIELD_NAMES if not f.endswith("_rate")]
RATE_FIELDS = [f for f in FIELD_NAMES if f.endswith("_rate")]


def validate_assignment(doc, method=None):
	"""1. same-named field elsewhere shadows the assignment
	2. component total disagrees with base
	3. values typed into the daily-rate fields of a monthly assignment (or vice versa)
	"""
	_guard_shadow_fields()
	_check_total_vs_base(doc)


def _guard_shadow_fields():
	"""A Currency field with the same fieldname on Employee or Salary Slip is merged
	into the formula context AFTER the assignment and silently wins. Detect it early."""
	clashes = frappe.get_all(
		"Custom Field",
		filters={"dt": ("in", ["Employee", "Salary Slip"]), "fieldname": ("in", FIELD_NAMES)},
		fields=["dt", "fieldname"],
		limit=10,
	)
	if clashes:
		detail = ", ".join(f"{c.dt}.{c.fieldname}" for c in clashes)
		frappe.throw(
			_("These fields also exist on other doctypes and would override the assignment "
			  "values inside salary formulas: {0}. Delete them, the values must live only on "
			  "Salary Structure Assignment.").format(detail),
			title=_("Component field clash"),
		)


def _check_total_vs_base(doc):
	# the same head must not be filled in both regimes
	for monthly, daily in (("custom_basic", "custom_basic_rate"),
	                       ("custom_da", "custom_da_rate")):
		if flt(doc.get(monthly)) and flt(doc.get(daily)):
			frappe.throw(
				_("{0} and {1} are both filled in. A head is either a monthly amount "
				  "or a daily rate on one assignment, not both.").format(
					frappe.bold(monthly), frappe.bold(daily)),
				title=_("Mixed pay regime"),
			)

	rates = sum(flt(doc.get(f)) for f in RATE_FIELDS)
	if rates:
		# daily-rated: the monthly gross depends on days paid, so base cannot be
		# compared against the component total here
		return

	total = sum(flt(doc.get(f)) for f in AMOUNT_FIELDS)
	base = flt(doc.base)
	if base and total and abs(total - base) > 1:
		frappe.msgprint(
			_("Component amounts add up to {0} but Base is {1} (difference {2}). Base is used by "
			  "CTC, gratuity and tax reports, so keep them in step.").format(
				frappe.bold(f"{total:,.2f}"), frappe.bold(f"{base:,.2f}"),
				frappe.bold(f"{total - base:,.2f}")),
			title=_("Base and components disagree"),
			indicator="orange",
		)


def guard_salary_slip(doc, method=None):
	"""If a structure is driven by assignment fields but the assignment carries no
	values, Fail loudly instead of paying zero."""
	if not doc.get("salary_structure") or doc.docstatus == 2:
		return

	uses_custom = frappe.db.sql(
		"""select 1 from `tabSalary Detail`
		   where parent = %s and parenttype = 'Salary Structure'
		     and (formula like '%%custom\\_%%' or formula like '%%custom%%') limit 1""",
		(doc.salary_structure,),
	)
	if not uses_custom:
		return

	assignment = doc.get("salary_structure_assignment")
	if not assignment:
		return

	values = frappe.db.get_value("Salary Structure Assignment", assignment,
	                             AMOUNT_FIELDS + RATE_FIELDS, as_dict=True) or {}
	filled = sum(flt(values.get(f)) for f in AMOUNT_FIELDS + RATE_FIELDS)

	if not filled and flt(doc.payment_days) > 0:
		frappe.throw(
			_("Structure {0} is driven by the assignment's component fields, but assignment {1} "
			  "has none of them filled in. The slip would pay zero. Fill the components on the "
			  "assignment first.").format(frappe.bold(doc.salary_structure),
			                              frappe.bold(assignment)),
			title=_("Pay components missing"),
		)


@frappe.whitelist()
def check_setup():
	"""Admins: verify the installation is consistent."""
	frappe.only_for(("System Manager", "HR Manager"))
	missing = [c[0] for c in COMPONENTS
	           if not frappe.db.exists("Custom Field",
	                                   {"dt": "Salary Structure Assignment", "fieldname": c[0]})]
	clashes = frappe.get_all("Custom Field",
	                         filters={"dt": ("in", ["Employee", "Salary Slip"]),
	                                  "fieldname": ("in", FIELD_NAMES)},
	                         fields=["dt", "fieldname"])
	missing_components = [c[2] for c in COMPONENTS if not frappe.db.exists("Salary Component", c[2])]
	return {
		"missing_fields": missing,
		"shadow_fields": [f"{c.dt}.{c.fieldname}" for c in clashes],
		"missing_components": missing_components,
		"ok": not (missing or clashes or missing_components),
	}
