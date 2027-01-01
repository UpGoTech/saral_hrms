"""Bulk helpers: build the default structures, load many assignments at once."""

import json

import frappe
from frappe import _
from frappe.utils import flt

from saral_hrms import statutory

STAFF_NAME = "Staff - Monthly"
WORKER_NAME = "Workers - Daily"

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
]

WORKER_EARNINGS = [
	("Basic", "custom_basic"),
	("Dearness Allowance", "custom_da"),
	("House Rent Allowance", "custom_hra"),
	("Conveyance Allowance", "custom_conv"),
	("Medical Allowance", "custom_med"),
	("Heat Allowance", "custom_heat"),
	("Attendance Allowance", "custom_att"),
	("Washing Allowance", "custom_wash"),
	("Leading Head Allowance", "custom_lh"),
	("CNC Allowance", "custom_cnc"),
	("Seniority Allowance", "custom_sen"),
	("Other Allowance", "custom_oth"),
	("Setter Allowance", "custom_setter"),
]

DEDUCTIONS = [
	("Provident Fund", "custom_pf"),
	("Employee State Insurance", "custom_esi"),
	("Professional Tax", "custom_pt"),
	("Labour Welfare Fund", "custom_lwf"),
	("Income Tax", "custom_it"),
]

# employer side — carried on the slip's employer_contributions table, never in net pay
EMPLOYER = [
	("Employer PF", "custom_er_pf"),
	("Employer EPS", "custom_er_eps"),
	("Employer EDLI", "custom_er_edli"),
	("Employer PF Admin", "custom_er_admin"),
	("Employer ESIC", "custom_er_esi"),
	("Employer Labour Welfare Fund", "custom_er_lwf"),
	("Employer Gratuity", "custom_er_gratuity"),
	("Employer Bonus", "custom_er_bonus"),
]

# Education and Variable Pay stay staff-only, so HRMS can still prorate them
# from depends_on_payment_days. Every other head is shared with the worker
# structure, whose formulas already multiply by payment_days.
STAFF_PRORATED_BY_HRMS = {"Education Allowance", "Variable Pay"}
# amounts come from Statutory Settings when the slip is calculated (salary_slip.py)
STATUTORY_FORMULA = "0"
STAFF_UNPRORATED = {"Employee State Insurance"} | {c for c, _f in EMPLOYER}


def _row(component, formula):
	if component in statutory.DEDUCTIONS or component in statutory.EMPLOYER:
		formula = STATUTORY_FORMULA
	return {
		"salary_component": component,
		"amount_based_on_formula": 1,
		"formula": formula,
	}


def _staff_formula(component, fieldname):
	if component in STAFF_PRORATED_BY_HRMS or component in STAFF_UNPRORATED:
		return fieldname
	return f"{fieldname} * payment_days / total_working_days if total_working_days else 0"


def _worker_formula(fieldname):
	return f"{fieldname} * payment_days"


def _needs_explicit_name(doctype):
	"""Salary Structure is autonamed by naming series on some sites and by prompt on others."""
	return frappe.get_meta(doctype).autoname not in ("naming_series:", "hash")


def _structure(company, earnings, formula_for):
	return frappe.get_doc({
		"doctype": "Salary Structure",
		"company": company,
		"currency": frappe.db.get_value("Company", company, "default_currency") or "INR",
		"payroll_frequency": "Monthly",
		"is_active": "Yes",
		"is_default": "No",
		"earnings": [_row(c, formula_for(c, f)) for c, f in earnings],
		"deductions": [_row(c, formula_for(c, f)) for c, f in DEDUCTIONS],
		"employer_contributions": [_row(c, formula_for(c, f)) for c, f in EMPLOYER],
	})


def _staff_structure(company):
	return _structure(company, STAFF_EARNINGS, _staff_formula)


def _worker_structure(company):
	return _structure(company, WORKER_EARNINGS, lambda _c, f: _worker_formula(f))


def _kind_for(structure):
	if structure == WORKER_NAME or structure.startswith(f"{WORKER_NAME} - "):
		return "worker"
	return "staff"


def _builder(kind):
	return _worker_structure if kind == "worker" else _staff_structure


def structure_name(base, company):
	abbr = frappe.db.get_value("Company", company, "abbr")
	if not abbr:
		frappe.throw(_("Company {0} has no abbreviation.").format(frappe.bold(company)))
	return f"{base} - {abbr}"


def _ensure_structure(company, base, kind):
	name = structure_name(base, company)
	if frappe.db.exists("Salary Structure", {"name": name, "company": company}):
		return {"structure": name, "action": "exists"}

	# first version of this helper used the base name with no company abbreviation
	if frappe.db.exists("Salary Structure", {"name": base, "company": company}):
		frappe.rename_doc("Salary Structure", base, name, force=True)
		return {"structure": name, "action": "renamed"}

	doc = _builder(kind)(company)
	if _needs_explicit_name("Salary Structure"):
		doc.name = name
	doc.insert()
	doc.submit()
	return {
		"structure": doc.name,
		"action": "created",
		"earnings": len(doc.earnings),
		"deductions": len(doc.deductions),
	}


def create_structures_for_company(company):
	return [
		_ensure_structure(company, STAFF_NAME, "staff"),
		_ensure_structure(company, WORKER_NAME, "worker"),
	]


@frappe.whitelist(methods=["POST"])
def create_default_structures(
	company: str,
	staff_name: str = STAFF_NAME,
	worker_name: str = WORKER_NAME,
):
	"""Create the staff monthly and workers daily structures for a company."""
	frappe.only_for(("System Manager", "HR Manager"))
	if not frappe.db.exists("Company", company):
		frappe.throw(_("Company {0} does not exist.").format(frappe.bold(company)))

	return [
		_ensure_structure(company, staff_name, "staff"),
		_ensure_structure(company, worker_name, "worker"),
	]


@frappe.whitelist(methods=["POST"])
def rebuild_structure(structure: str, company: str):
	"""Delete and recreate a default structure (after a definition change)."""
	frappe.only_for(("System Manager", "HR Manager"))
	if frappe.db.exists("Salary Structure", structure):
		frappe.delete_doc("Salary Structure", structure, force=1)
	doc = _builder(_kind_for(structure))(company)
	if _needs_explicit_name("Salary Structure"):
		doc.name = structure
	doc.insert()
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
