"""Bulk helpers: build the two structures, load many assignments at once."""

import json

import frappe
from frappe import _
from frappe.utils import flt

from salary_assignment_components.install import COMPONENTS

COMPONENT_NAME = {c[0]: c[2] for c in COMPONENTS}

# staff: every head is a monthly amount
STAFF_EARNINGS = [
	"custom_basic", "custom_da", "custom_hra", "custom_conv", "custom_med",
	"custom_tel", "custom_edu", "custom_att", "custom_wash", "custom_oth",
	"custom_heat", "custom_cnc", "custom_spl", "custom_lh",
]

# worker: rates are multiplied by days paid; conveyance/medical/telephone/attendance
# stay monthly flats on these rows
WORKER_EARNINGS = [
	("custom_basic_rate", True), ("custom_da_rate", True),
	("custom_conv", False), ("custom_med", False),
	("custom_tel", False), ("custom_att", False),
	("custom_wash", True), ("custom_heat", True), ("custom_edu", True),
	("custom_spl", True), ("custom_lh", True), ("custom_oth", True),
	("custom_cnc", True),
]

DEDUCTIONS = ["custom_pf", "custom_esi", "custom_pt", "custom_it"]


def _row(fieldname, daily=False):
	formula = f"{fieldname} * payment_days" if daily else fieldname
	return {
		"salary_component": COMPONENT_NAME[fieldname],
		"amount_based_on_formula": 1,
		"formula": formula,
		"depends_on_payment_days": 0,
	}


def _needs_explicit_name(doctype):
	"""Salary Structure is autonamed by naming series on some sites and by prompt on others."""
	return frappe.get_meta(doctype).autoname not in ("naming_series:", "hash")


@frappe.whitelist()
def create_default_structures(company, staff_name="Staff - Monthly", worker_name="Worker - Daily"):
	"""Create the two structures that take every amount from the assignment."""
	frappe.only_for(("System Manager", "HR Manager"))
	result = []
	currency = frappe.db.get_value("Company", company, "default_currency") or "INR"

	plans = [
		(staff_name, [_row(f) for f in STAFF_EARNINGS], [_row(f) for f in DEDUCTIONS]),
		(worker_name, [_row(f, daily) for f, daily in WORKER_EARNINGS],
		 [_row(f) for f in DEDUCTIONS]),
	]

	for name, earnings, deductions in plans:
		if frappe.db.exists("Salary Structure", name):
			result.append({"structure": name, "action": "exists"})
			continue
		doc = frappe.get_doc({
			"doctype": "Salary Structure",
			"company": company,
			"currency": currency,
			"payroll_frequency": "Monthly",
			"is_active": "Yes",
			"is_default": "No",
			"earnings": earnings,
			"deductions": deductions,
		})
		if _needs_explicit_name("Salary Structure"):
			doc.name = name
		doc.insert(ignore_permissions=True)
		doc.submit()
		result.append({"structure": doc.name, "action": "created",
		               "earnings": len(earnings), "deductions": len(deductions)})

	frappe.db.commit()
	return result


@frappe.whitelist()
def bulk_set_components(rows):
	"""rows: JSON list of
	{employee, from_date, salary_structure, base, components: {custom_x: amount}}

	Creates one submitted Salary Structure Assignment per row; skips an employee who
	already has a submitted assignment from the same date.
	"""
	frappe.only_for(("System Manager", "HR Manager"))
	if isinstance(rows, str):
		rows = json.loads(rows)

	out = []
	for row in rows:
		employee, from_date = row.get("employee"), row.get("from_date")
		if not employee or not from_date:
			out.append({"employee": employee, "error": "employee and from_date are required"})
			continue
		if frappe.db.exists("Salary Structure Assignment",
		                    {"employee": employee, "from_date": from_date, "docstatus": 1}):
			out.append({"employee": employee, "action": "skipped (assignment exists)"})
			continue
		try:
			doc = frappe.get_doc({
				"doctype": "Salary Structure Assignment",
				"employee": employee,
				"salary_structure": row.get("salary_structure"),
				"from_date": from_date,
				"base": flt(row.get("base")),
				"company": row.get("company")
				           or frappe.db.get_value("Employee", employee, "company"),
				**(row.get("components") or {}),
			})
			doc.insert(ignore_permissions=True)
			doc.submit()
			out.append({"employee": employee, "assignment": doc.name, "action": "created"})
		except Exception as exc:
			out.append({"employee": employee, "error": str(exc)[:300]})

	frappe.db.commit()
	return out
