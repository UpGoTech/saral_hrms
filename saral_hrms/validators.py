"""Guards and grid sync around the assignment-driven component amounts.

Nothing here computes pay. Frappe's formula engine does that: a Currency field on
Salary Structure Assignment resolves inside a Salary Structure formula by its bare
name. These hooks keep the three grids the user edits and those flat fields in step,
and stop the ways the setup can go wrong silently.
"""

import re

import frappe
from frappe import _
from frappe.utils import flt

from saral_hrms.install import COMPONENTS, COMPONENT_FIELD, EARN, DED, ER, FIELDS, FIELD_NAMES

AMOUNT_FIELDS = [f for f in FIELD_NAMES if not f.endswith("_rate")]
RATE_FIELDS = [f for f in FIELD_NAMES if f.endswith("_rate")]

CHILD = {"custom_earnings": EARN, "custom_deductions": DED, "custom_employer_share": ER}
SOURCE = {"custom_earnings": "earnings", "custom_deductions": "deductions",
          "custom_employer_share": "employer_contributions"}


def validate_assignment(doc, method=None):
	"""1. same-named field elsewhere shadows the assignment
	2. grid rows and flat fields must agree
	3. component total disagrees with base
	4. values typed into the daily-rate fields of a monthly assignment (or vice versa)
	"""
	_guard_shadow_fields()
	sync_grids(doc)
	_check_total_vs_base(doc)


# ---------------------------------------------------------------- grid <-> fields

def sync_grids(doc):
	"""The grids are what the user edits; the flat fields are what formulas read."""
	rows = (doc.get("custom_earnings") or []) + (doc.get("custom_deductions") or []) \
	       + (doc.get("custom_employer_share") or [])

	if not rows:
		# no grids (a script or the REST API wrote the flat fields directly):
		# build the grids from the structure so the form shows them
		populate_from_fields(doc)
		return

	filled, cache = set(), {}
	for row in rows:
		component = row.get("salary_component")
		if not component:
			continue
		fieldname = COMPONENT_FIELD.get(component)
		if fieldname:
			doc.set(fieldname, flt(row.get("amount")))
			filled.add(fieldname)
		if not row.get("abbr"):
			meta = _meta(component, cache)
			row.abbr = meta.get("salary_component_abbr")
			row.depends_on_payment_days = flt(meta.get("depends_on_payment_days"))

	for fieldname in set(COMPONENT_FIELD.values()) - filled:
		doc.set(fieldname, 0)

	recalc_percent(doc)


def _meta(component, cache):
	if component not in cache:
		cache[component] = frappe.db.get_value(
			"Salary Component", component,
			["salary_component_abbr", "depends_on_payment_days"], as_dict=True) or {}
	return cache[component]


def _grid_row(doctype, component, amount, cache):
	meta = _meta(component, cache)
	return {
		"doctype": doctype,
		"salary_component": component,
		"amount": flt(amount),
		"abbr": meta.get("salary_component_abbr"),
		"depends_on_payment_days": flt(meta.get("depends_on_payment_days")),
	}


def populate_from_fields(doc):
	if not doc.get("salary_structure"):
		return
	try:
		structure = frappe.get_doc("Salary Structure", doc.salary_structure)
	except frappe.DoesNotExistError:
		return

	cache = {}
	for table, source in SOURCE.items():
		if source == "employer_contributions":
			# a structure in use cannot be edited, so its employer rows are
			# usually empty; the seven statutory heads come from the app
			components = [component for component, _f in EMPLOYER_ROWS]
		else:
			components = [src.salary_component for src in structure.get(source) or []]

		rows = []
		for component in components:
			fieldname = COMPONENT_FIELD.get(component)
			rows.append(_grid_row(CHILD[table], component,
			                      doc.get(fieldname) if fieldname else 0, cache))
		doc.set(table, rows)

	recalc_percent(doc)


def recalc_percent(doc):
	total = sum(flt(r.get("amount")) for r in (doc.get("custom_earnings") or [])
	            if not r.get("do_not_include_in_total"))

	for table in CHILD:
		for row in doc.get(table) or []:
			row.percent_of_total = round(flt(row.get("amount")) / total * 100, 4) if total else 0


# ---------------------------------------------------------------- guards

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
	values, fail loudly instead of paying zero."""
	if not doc.get("salary_structure") or doc.docstatus == 2:
		return

	uses_custom = frappe.db.sql(
		"""select 1 from `tabSalary Detail`
		   where parent = %s and parenttype = 'Salary Structure'
		     and formula like '%%custom%%' limit 1""",
		(doc.salary_structure,),
	)
	if not uses_custom:
		return

	assignment = _assignment_for(doc)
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


EMPLOYER_ROWS = [
	("Employer PF", "custom_er_pf"),
	("Employer EPS", "custom_er_eps"),
	("Employer EDLI", "custom_er_edli"),
	("Employer PF Admin", "custom_er_admin"),
	("Employer ESIC", "custom_er_esi"),
	("Employer Gratuity", "custom_er_gratuity"),
	("Employer Bonus", "custom_er_bonus"),
]


def _assignment_for(doc):
	"""Salary Slip has no salary_structure_assignment field — resolve it by date."""
	name = doc.get("salary_structure_assignment")
	if name:
		return name
	if not doc.get("employee") or not doc.get("start_date"):
		return None
	return frappe.db.get_value(
		"Salary Structure Assignment",
		{"employee": doc.employee, "docstatus": 1, "from_date": ("<=", doc.start_date)},
		"name", order_by="from_date desc",
	)


def build_employer_contributions(doc, method=None):
	"""Carry the assignment's Employer Share onto the slip.

	A Salary Structure cannot be cancelled once an assignment links to it, so the
	employer rows cannot be added to a structure that is already in use. They are
	read straight from the assignment instead.
	"""
	assignment = _assignment_for(doc)
	if not assignment:
		return

	fields = [fieldname for _comp, fieldname in EMPLOYER_ROWS]
	values = frappe.db.get_value("Salary Structure Assignment", assignment, fields,
	                             as_dict=True) or {}

	rows = []
	for component, fieldname in EMPLOYER_ROWS:
		amount = flt(values.get(fieldname))
		if not amount:
			continue
		rows.append({
			"doctype": "Salary Detail",
			"salary_component": component,
			"amount": amount,
			"abbr": frappe.db.get_value("Salary Component", component, "salary_component_abbr"),
			"depends_on_payment_days": 0,
		})

	if rows:
		doc.set("employer_contributions", rows)


AADHAR_FORMAT = "#### #### ####"


def aadhar_digits(value):
	"""Just the digits: what a person types, or what an import brings in."""
	return re.sub(r"[^0-9]", "", value or "")


def format_aadhar(value):
	"""Group the digits four at a time, as on the card: 1234 5678 9012."""
	digits = aadhar_digits(value)
	return " ".join(digits[i : i + 4] for i in range(0, len(digits), 4))


def validate_employee(doc, method=None):
	"""Aadhar Number is stored grouped as #### #### #### (public/js/employee.js
	formats it as it is typed, this is the guard for imports and API writes). It
	must be 12 digits, and the read-only copy on the Personal Details tab follows."""
	number = (doc.get("custom_aadhar_number") or "").strip()
	mirror = (doc.get("custom_aadhar_number_personal") or "").strip()
	# a bulk import may fill either field; the Details tab wins when both are set
	number = number or mirror

	digits = aadhar_digits(number)
	if not digits:
		doc.custom_aadhar_number = ""
		doc.custom_aadhar_number_personal = ""
		return

	if len(digits) != 12:
		frappe.throw(
			_("Aadhar Number must be 12 digits ({0}), {1} has {2}.").format(
				frappe.bold(AADHAR_FORMAT), frappe.bold(number), len(digits)
			),
			title=_("Invalid Aadhar Number"),
		)

	grouped = format_aadhar(digits)
	doc.custom_aadhar_number = grouped
	doc.custom_aadhar_number_personal = grouped


@frappe.whitelist()
def check_setup():
	"""Admins: verify the installation is consistent."""
	frappe.only_for(("System Manager", "HR Manager"))
	missing = [f for f, _label in FIELDS
	           if not frappe.db.exists("Custom Field",
	                                   {"dt": "Salary Structure Assignment", "fieldname": f})]
	missing_grids = [g[0] for g in (("Salary Assignment Earning",), ("Salary Assignment Deduction",),
	                                ("Salary Assignment Employer",))
	                 if not frappe.db.exists("DocType", g[0])]
	clashes = frappe.get_all("Custom Field",
	                         filters={"dt": ("in", ["Employee", "Salary Slip"]),
	                                  "fieldname": ("in", FIELD_NAMES)},
	                         fields=["dt", "fieldname"])
	missing_components = [c[0] for c in COMPONENTS
	                      if not frappe.db.exists("Salary Component", c[0])]
	return {
		"missing_fields": missing,
		"missing_grids": missing_grids,
		"shadow_fields": [f"{c.dt}.{c.fieldname}" for c in clashes],
		"missing_components": missing_components,
		"ok": not (missing or missing_grids or clashes or missing_components),
	}
