"""Bulk helpers: build the two structures, load many assignments at once."""

import json

import frappe
from frappe import _
from frappe.utils import flt

# (component, fieldname on the assignment, multiply by payment_days)
STAFF_EARNINGS = [
	("Basic - Monthly", "custom_basic", False),
	("DA - Monthly", "custom_da", False),
	("House Rent Allowance", "custom_hra", False),
	("Conveyance Allowance", "custom_conv", False),
	("Medical Allowance", "custom_med", False),
	("Telephone Allowance", "custom_tel", False),
	("Education Allowance", "custom_edu", False),
	("Attendance Allowance", "custom_att", False),
	("Washing Allowance", "custom_wash", False),
	("Other Allowance", "custom_oth", False),
	("Heat Allowance", "custom_heat", False),
	("CNC Allowance", "custom_cnc", False),
	("Special Allowance", "custom_spl", False),
	("LH Allowance", "custom_lh", False),
]

# conveyance / medical / telephone / attendance stay monthly flats even for a
# daily-rated worker; every other head here is a per-day rate
WORKER_EARNINGS = [
	("Basic - Daily", "custom_basic_rate", True),
	("DA - Daily", "custom_da_rate", True),
	("Conveyance Allowance", "custom_conv", False),
	("Medical Allowance", "custom_med", False),
	("Telephone Allowance", "custom_tel", False),
	("Attendance Allowance", "custom_att", False),
	("Washing - Daily", "custom_wash", True),
	("Heat - Daily", "custom_heat", True),
	("Education - Daily", "custom_edu", True),
	("Special - Daily", "custom_spl", True),
	("LH - Daily", "custom_lh", True),
	("Other - Daily", "custom_oth", True),
	("CNC - Daily", "custom_cnc", True),
]

DEDUCTIONS = [
	("Provident Fund", "custom_pf"),
	("Employee State Insurance", "custom_esi"),
	("Professional Tax", "custom_pt"),
	("Income Tax", "custom_it"),
]

# employer side — carried on the slip's employer_contributions table, never in net pay
EMPLOYER = [
	("Employer PF", "custom_er_pf"),
	("Employer EPS", "custom_er_eps"),
	("Employer EDLI", "custom_er_edli"),
	("Employer PF Admin", "custom_er_admin"),
	("Employer ESIC", "custom_er_esi"),
	("Employer Gratuity", "custom_er_gratuity"),
	("Employer Bonus", "custom_er_bonus"),
]


def _row(component, fieldname, daily=False):
	return {
		"salary_component": component,
		"amount_based_on_formula": 1,
		"formula": f"{fieldname} * payment_days" if daily else fieldname,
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
		(staff_name, [_row(c, f) for c, f, _d in STAFF_EARNINGS],
		 [_row(c, f) for c, f in DEDUCTIONS]),
		(worker_name, [_row(c, f, d) for c, f, d in WORKER_EARNINGS],
		 [_row(c, f) for c, f in DEDUCTIONS]),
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
			"employer_contributions": [_row(c, f) for c, f in EMPLOYER],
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
def rebuild_structure(structure, company, worker=False):
	"""Delete and recreate one of the default structures (after a definition change)."""
	frappe.only_for(("System Manager", "HR Manager"))
	if frappe.db.exists("Salary Structure", structure):
		frappe.delete_doc("Salary Structure", structure, force=1, ignore_permissions=True)
	plans = {False: [_row(c, f) for c, f, _d in STAFF_EARNINGS],
	         True: [_row(c, f, d) for c, f, d in WORKER_EARNINGS]}
	doc = frappe.get_doc({
		"doctype": "Salary Structure", "company": company,
		"currency": frappe.db.get_value("Company", company, "default_currency") or "INR",
		"payroll_frequency": "Monthly", "is_active": "Yes", "is_default": "No",
		"earnings": plans[bool(worker)],
		"deductions": [_row(c, f) for c, f in DEDUCTIONS],
		"employer_contributions": [_row(c, f) for c, f in EMPLOYER],
	})
	if _needs_explicit_name("Salary Structure"):
		doc.name = structure
	doc.insert(ignore_permissions=True)
	doc.submit()
	frappe.db.commit()
	return {"structure": doc.name, "action": "rebuilt"}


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
