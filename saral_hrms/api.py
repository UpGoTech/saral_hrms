"""Bulk helpers: build the default structure, load many assignments at once."""

import json

import frappe
from frappe import _
from frappe.utils import flt

# (component, fieldname on the assignment)
STAFF_EARNINGS = [
	("Basic", "custom_basic"),
	("Dearness Allowance", "custom_da"),
	("House Rent Allowance", "custom_hra"),
	("Conveyance Allowance", "custom_conv"),
	("Medical Allowance", "custom_med"),
	("Other Allowance", "custom_oth"),
	("Education Allowance", "custom_edu"),
	("Variable Pay", "custom_vp"),
	("Heat Allowance", "custom_heat"),
	("Attendance Allowance", "custom_att"),
	("Washing Allowance", "custom_wash"),
	("Leading Head Allowance", "custom_lh"),
	("CNC Allowance", "custom_cnc"),
	("Seniority Allowance", "custom_sen"),
	("Setter Allowance", "custom_setter"),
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


def _row(component, fieldname):
	return {
		"salary_component": component,
		"amount_based_on_formula": 1,
		"formula": fieldname,
	}


def _needs_explicit_name(doctype):
	"""Salary Structure is autonamed by naming series on some sites and by prompt on others."""
	return frappe.get_meta(doctype).autoname not in ("naming_series:", "hash")


def _structure(company):
	return frappe.get_doc({
		"doctype": "Salary Structure",
		"company": company,
		"currency": frappe.db.get_value("Company", company, "default_currency") or "INR",
		"payroll_frequency": "Monthly",
		"is_active": "Yes",
		"is_default": "No",
		"earnings": [_row(c, f) for c, f in STAFF_EARNINGS],
		"deductions": [_row(c, f) for c, f in DEDUCTIONS],
		"employer_contributions": [_row(c, f) for c, f in EMPLOYER],
	})


@frappe.whitelist(methods=["POST"])
def create_default_structures(company: str, staff_name: str = "Staff - Monthly"):
	"""Create the structure that takes every amount from the assignment."""
	frappe.only_for(("System Manager", "HR Manager"))
	if frappe.db.exists("Salary Structure", staff_name):
		return [{"structure": staff_name, "action": "exists"}]

	doc = _structure(company)
	if _needs_explicit_name("Salary Structure"):
		doc.name = staff_name
	doc.insert(ignore_permissions=True)
	doc.submit()
	return [{"structure": doc.name, "action": "created",
	         "earnings": len(doc.earnings), "deductions": len(doc.deductions)}]


@frappe.whitelist(methods=["POST"])
def rebuild_structure(structure: str, company: str):
	"""Delete and recreate the default structure (after a definition change)."""
	frappe.only_for(("System Manager", "HR Manager"))
	if frappe.db.exists("Salary Structure", structure):
		frappe.delete_doc("Salary Structure", structure, force=1, ignore_permissions=True)
	doc = _structure(company)
	if _needs_explicit_name("Salary Structure"):
		doc.name = structure
	doc.insert(ignore_permissions=True)
	doc.submit()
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
