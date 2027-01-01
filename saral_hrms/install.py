"""Install / uninstall hooks. Idempotent: running it twice changes nothing.

Layout on Salary Structure Assignment
-------------------------------------
The user sees three grids — Earnings, Deductions (Employee Share), Employer Share —
the way a payroll clerk expects a salary sheet to look. Each row carries an amount.

Those rows are mirrored into flat Currency fields (`custom_basic`, `custom_pf`, ...)
by the validate hook, because a Salary Structure formula can only read a top-level
field of the assignment, not a child table. The flat fields are hidden on the form:
the grids are the single place a user edits.

`depends_on_payment_days` is fetched from the Salary Component into every structure
row, so a row cannot override it.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint

EARN = "Salary Assignment Earning"
DED = "Salary Assignment Deduction"
ER = "Salary Assignment Employer"

# ---------------------------------------------------------------- component seed
#
# One JSON file drives every component this app owns: `data/salary_components.json`.
# Adding a head is appending one object there — no Python change. Each entry is
# created on install, and again on every company creation/save, and is skipped
# when a Salary Component of that name already exists — the same shape HRMS uses
# in `make_salary_components()`. An entry may declare the flat Currency
# `fieldname` it mirrors into; that field is created and registered here too.

DATA_FILE = "data/salary_components.json"

# components treated as non-taxable when an entry does not say
NON_TAXABLE = {
	"Conveyance Allowance", "Medical Allowance", "Washing Allowance", "Heat Allowance",
	"Leading Head Allowance",
}


def load_component_defs() -> list:
	path = frappe.get_app_path("saral_hrms", *DATA_FILE.split("/"))
	with open(path) as handle:
		seed = json.load(handle)

	defs = []
	for entry in seed:
		name = entry["salary_component"]
		typ = entry.get("type", "Earning")
		defs.append({
			"salary_component": name,
			"salary_component_abbr": entry["salary_component_abbr"],
			"type": typ,
			"depends_on_payment_days": cint(entry.get("depends_on_payment_days")),
			"is_tax_applicable": cint(
				entry.get(
					"is_tax_applicable",
					1 if (typ == "Earning" and name not in NON_TAXABLE) else 0,
				)
			),
			"fieldname": entry.get("fieldname"),
			"label": entry.get("label") or name,
		})
	return defs


COMPONENT_DEFS = load_component_defs()

# plain tuples, for callers that only want the names
COMPONENTS = [
	(d["salary_component"], d["type"], d["depends_on_payment_days"], d["salary_component_abbr"])
	for d in COMPONENT_DEFS
]

# component -> flat field on the assignment (the formulas read these)
COMPONENT_FIELD = {d["salary_component"]: d["fieldname"] for d in COMPONENT_DEFS if d["fieldname"]}

# (fieldname, label) — flat mirrors, in the order the seed file first mentions them
FIELDS = []
_seen_fields = set()
for _def in COMPONENT_DEFS:
	if _def["fieldname"] and _def["fieldname"] not in _seen_fields:
		FIELDS.append((_def["fieldname"], _def["label"]))
		_seen_fields.add(_def["fieldname"])

FIELD_NAMES = [f for f, _label in FIELDS]

GRIDS = [
	(EARN, "Salary Assignment Earning", "% of Total"),
	(DED, "Salary Assignment Deduction", "% of Total"),
	(ER, "Salary Assignment Employer", "% of Total Earning"),
]


# ---------------------------------------------------------------- child tables

def grid_fields(percent_label="% of Total"):
	return [
		{"fieldname": "salary_component", "label": "Component", "fieldtype": "Link",
		 "options": "Salary Component", "reqd": 1, "in_list_view": 1, "columns": 4},
		{"fieldname": "abbr", "label": "Abbr", "fieldtype": "Data", "read_only": 1,
		 "fetch_from": "salary_component.salary_component_abbr"},
		{"fieldname": "amount", "label": "Amount", "fieldtype": "Currency",
		 "in_list_view": 1, "columns": 3},
		{"fieldname": "percent_of_total", "label": percent_label, "fieldtype": "Percent",
		 "read_only": 1, "in_list_view": 1, "columns": 3},
		{"fieldname": "depends_on_payment_days", "label": "Depends on payment days",
		 "fieldtype": "Check", "read_only": 1,
		 "fetch_from": "salary_component.depends_on_payment_days"},
		{"fieldname": "do_not_include_in_total", "label": "Do not include in total",
		 "fieldtype": "Check"},
	]


def create_grid_doctypes():
	for name, label, percent_label in GRIDS:
		if frappe.db.exists("DocType", name):
			continue
		fields = grid_fields(percent_label)
		frappe.get_doc({
			"doctype": "DocType",
			"name": name,
			"module": "Saral HRMS",
			"custom": 1,
			"istable": 1,
			"editable_grid": 1,
			"engine": "InnoDB",
			"field_order": [f["fieldname"] for f in fields],
			"fields": fields,
			"permissions": [],
		}).insert(ignore_permissions=True)


def sync_grid_columns():
	"""Keep an existing grid to the three columns the form has room for:
	Component · Amount · % of Total. Everything else stays on the row as data."""
	for name, _label, percent_label in GRIDS:
		if not frappe.db.exists("DocType", name):
			continue
		wanted = {f["fieldname"]: f for f in grid_fields(percent_label)}
		doc = frappe.get_doc("DocType", name)
		changed = False
		for df in doc.fields:
			spec = wanted.get(df.fieldname)
			if not spec:
				continue
			in_list_view = cint(spec.get("in_list_view", 0))
			columns = cint(spec.get("columns", 0))
			if cint(df.in_list_view) != in_list_view or cint(df.columns) != columns:
				df.in_list_view = in_list_view
				df.columns = columns
				changed = True
		if changed:
			doc.save(ignore_permissions=True)
			frappe.clear_cache(doctype=name)


# ---------------------------------------------------------------- Employee fields

# One field on Employee, placed right below the Status field in the Details tab
# (column_break1 holds date_of_joining, image, status), plus a read-only mirror
# below Marital Status in the Personal Details tab: Frappe renders a field once,
# so the same number cannot be shown in two places without a second field.
EMPLOYEE_FIELDS = [
	{
		"fieldname": "custom_aadhar_number",
		"label": "Aadhar Number",
		"fieldtype": "Data",
		"insert_after": "status",
		"in_standard_filter": 0,
		"search_index": 1,
		"description": "12-digit Aadhaar number (UIDAI), shown and stored as 1234 5678 9012.",
	},
	{
		"fieldname": "custom_aadhar_number_personal",
		"label": "Aadhar Number",
		"fieldtype": "Data",
		"insert_after": "marital_status",
		"read_only": 1,
		"no_copy": 1,
		"print_hide": 0,
		"description": "Mirror of the Aadhar Number in the Details tab; edited there. Format 1234 5678 9012.",
	},
]


def create_employee_fields():
	"""Add the Employee-level fields this app owns (idempotent)."""
	create_custom_fields({"Employee": [dict(f) for f in EMPLOYEE_FIELDS]}, ignore_validate=True)


# ---------------------------------------------------------------- custom fields

# The form layout. One segment — "Earning and Deduction" — holds both grids side
# by side (a Column Break splits the section), each followed by an HTML field that
# the desk script fills with the running total. A grid in two columns has no room
# for Abbr / Depends on payment days / Do not include in total, so those stay on
# the row as data (see grid_fields) and only three columns are listed.
LAYOUT_FIELDS = [
	{"fieldname": "custom_statutory_section", "label": "Statutory",
	 "fieldtype": "Section Break", "insert_after": "base"},
	{"fieldname": "custom_pf_category", "label": "PF Category", "fieldtype": "Select",
	 "options": "No PF\nLimited PF\nFull PF", "default": "No PF",
	 "insert_after": "custom_statutory_section",
	 "description": "Limited PF: 12% of Basic + DA up to the wage ceiling. Full PF: 12% of all Basic + DA."},
	{"fieldname": "custom_statutory_column", "fieldtype": "Column Break",
	 "insert_after": "custom_pf_category"},
	{"fieldname": "custom_esi_applicable", "label": "ESI Applicable", "fieldtype": "Check",
	 "insert_after": "custom_statutory_column",
	 "description": "ESI is deducted while gross is within the ESI wage threshold."},
	{"fieldname": "custom_bonus_applicable", "label": "Bonus Applicable", "fieldtype": "Select",
	 "options": "\nYes\nNo", "insert_after": "custom_esi_applicable",
	 "description": "Blank: Yes for a daily-rate worker structure, No for a monthly staff structure."},
	{"fieldname": "custom_earnings_section", "label": "Earning and Deduction",
	 "fieldtype": "Section Break", "insert_after": "custom_bonus_applicable"},
	{"fieldname": "custom_earnings", "label": "Earnings", "fieldtype": "Table",
	 "options": EARN, "insert_after": "custom_earnings_section"},
	{"fieldname": "custom_earnings_total", "fieldtype": "HTML",
	 "insert_after": "custom_earnings"},
	{"fieldname": "custom_ed_column", "fieldtype": "Column Break",
	 "insert_after": "custom_earnings_total"},
	{"fieldname": "custom_deductions", "label": "Deductions (Employee Share)",
	 "fieldtype": "Table", "options": DED, "insert_after": "custom_ed_column"},
	{"fieldname": "custom_deductions_total", "fieldtype": "HTML",
	 "insert_after": "custom_deductions"},
	{"fieldname": "custom_employer_section", "label": "Employer Share",
	 "fieldtype": "Section Break", "insert_after": "custom_deductions_total",
	 "collapsible": 1,
	 "description": "Employer statutory contributions — EPF, EPS, EDLI, admin charges, "
	                "Employer ESIC, gratuity, bonus. These do not affect net pay."},
	{"fieldname": "custom_employer_share", "label": "Employer Share",
	 "fieldtype": "Table", "options": ER, "insert_after": "custom_employer_section"},
]

# sections that the first layout replaced; a patch removes them from live sites
OBSOLETE_FIELDS = ["custom_deductions_section"]


def field_defs():
	fields = [dict(f) for f in LAYOUT_FIELDS]
	after = fields[-1]["fieldname"]

	# flat mirrors, hidden: the grids are the only place a user edits
	for fieldname, label in FIELDS:
		fields.append({
			"fieldname": fieldname, "label": label, "fieldtype": "Currency",
			"insert_after": after, "hidden": 1, "read_only": 1, "no_copy": 1,
			"description": "Mirror of the grid row; read by the Salary Structure formula",
		})
		after = fieldname

	return {"Salary Structure Assignment": fields}


def apply_field_order():
	"""Custom Fields are appended to the form in `idx` order, not by `insert_after`
	(that only sets idx at creation time), so renumber the whole block explicitly."""
	order = [f["fieldname"] for f in LAYOUT_FIELDS] + FIELD_NAMES
	for idx, fieldname in enumerate(order, start=1):
		name = f"Salary Structure Assignment-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.db.set_value("Custom Field", name, "idx", idx, update_modified=False)
	frappe.clear_cache(doctype="Salary Structure Assignment")


SEED_SINCE = "2000-01-01"


def _slab(**row):
	return {"effective_from": SEED_SINCE, "from_amount": 0, "to_amount": 0, **row}


SEED_ROWS = {
	"pf_rates": [
		{"effective_from": "2014-09-01", "wage_ceiling": 15000, "employee_rate": 12,
		 "eps_rate": 8.33, "edli_rate": 0.5, "admin_rate": 0.5},
		{"effective_from": "2026-09-17", "wage_ceiling": 25000, "employee_rate": 12,
		 "eps_rate": 8.33, "edli_rate": 0.5, "admin_rate": 0.5},
	],
	"esi_rates": [
		{"effective_from": "2019-07-01", "wage_threshold": 21000,
		 "employee_rate": 0.75, "employer_rate": 3.25},
	],
	"pt_slabs": [
		_slab(gender="Male", to_amount=7500, monthly_amount=0, february_amount=0),
		_slab(gender="Male", from_amount=7500, to_amount=10000, monthly_amount=175, february_amount=175),
		_slab(gender="Male", from_amount=10000, monthly_amount=200, february_amount=300),
		_slab(gender="Female", to_amount=25000, monthly_amount=0, february_amount=0),
		_slab(gender="Female", from_amount=25000, monthly_amount=200, february_amount=300),
	],
	# Maharashtra Act 25 of 2024: flat half-yearly amount, whatever the wage. The
	# 2000 set is what applied before and keeps older slips right.
	"bonus_rates": [
		{"effective_from": SEED_SINCE, "staff_amount": 3900, "worker_rate": 20},
	],
	"gratuity_rates": [
		{"effective_from": SEED_SINCE, "divisor": 312, "days": 15},
	],
	"lwf_slabs": [
		*[
			_slab(month=month, **amounts)
			for month in ("June", "December")
			for amounts in (
				{"to_amount": 3000, "employee_amount": 6, "employer_amount": 18},
				{"from_amount": 3000, "employee_amount": 12, "employer_amount": 36},
			)
		],
		*[
			_slab(effective_from="2024-03-18", month=month, employee_amount=25, employer_amount=75)
			for month in ("June", "December")
		],
	],
}


def seed_statutory_settings():
	"""Add the seed rows whose effective date a table does not have yet, so rates a
	user has entered or edited are never touched."""
	# A fresh site has no Gender records until the setup wizard runs, and the
	# professional tax slabs link to them.
	for gender in ("Male", "Female"):
		if not frappe.db.exists("Gender", gender):
			frappe.get_doc({"doctype": "Gender", "gender": gender}).insert(ignore_permissions=True)

	settings = frappe.get_doc("Statutory Settings")
	for table, rows in SEED_ROWS.items():
		have = {str(row.effective_from) for row in settings.get(table)}
		for row in rows:
			if row["effective_from"] not in have:
				settings.append(table, row)
	settings.save(ignore_permissions=True)


def after_install():
	create_grid_doctypes()
	sync_grid_columns()
	create_fields()
	apply_field_order()
	create_employee_fields()
	create_components()
	seed_statutory_settings()
	add_settings_to_payroll_sidebar()
	frappe.db.commit()
	print("saral_hrms: grids, fields and components ready")


def make_components_for_company(doc=None, method=None):
	"""Seed the components for a new company — `Company` after_insert / on_update.

	Salary Component is global, not company-scoped, so on the second company of a
	site every entry is already there and nothing is created. The exists() sweep
	keeps a company save cheap: the field/component work only runs when the seed
	file has an entry the site does not have yet.
	"""
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return

	missing = [
		d
		for d in COMPONENT_DEFS
		if not frappe.db.exists("Salary Component", d["salary_component"])
	]
	if not missing:
		return

	create_fields()
	apply_field_order()
	create_components()

def create_fields():
	create_custom_fields(field_defs(), ignore_validate=True)


def create_components():
	"""Create the components listed in `salary_components.json`; skip ones that exist.

	An existing component is left alone except for its proration flag, which
	lives on the component and is fetched into every structure row, so the
	file stays authoritative for it.
	"""
	for definition in COMPONENT_DEFS:
		name = definition["salary_component"]
		proration = definition["depends_on_payment_days"]

		if frappe.db.exists("Salary Component", name):
			current = frappe.db.get_value("Salary Component", name, "depends_on_payment_days")
			if int(current or 0) != proration:
				frappe.db.set_value("Salary Component", name, "depends_on_payment_days", proration)
			continue

		doc = {
			"doctype": "Salary Component",
			"salary_component": name,
			"salary_component_abbr": definition["salary_component_abbr"],
			"type": definition["type"],
			"depends_on_payment_days": proration,
			"is_tax_applicable": definition["is_tax_applicable"],
		}
		try:
			frappe.get_doc(doc).insert(ignore_permissions=True)
		except Exception:
			# abbreviation clash — retry with a derived one
			frappe.clear_last_message()
			doc["salary_component_abbr"] = (definition["salary_component_abbr"] or name[:3].upper()) + "X"
			frappe.get_doc(doc).insert(ignore_permissions=True)


def before_uninstall():
	frappe.msgprint(
		"The Currency fields and grids on Salary Structure Assignment are left in place "
		"because they carry live salary amounts. Remove them manually if you really want "
		"them gone.",
		title="Saral HRMS",
		indicator="orange",
	)


# ---------------------------------------------------------------- Payroll sidebar

def add_settings_to_payroll_sidebar():
	"""Put Statutory Settings in the Payroll sidebar, in Setup below Salary Structure.

	The Payroll sidebar belongs to HRMS, so this is a site-wide customization layer
	rather than an edit of HRMS's file. Idempotent, and run after every migrate in
	case the layer was reset.
	"""
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import (
		get_site_sidebar_layer,
		save_site_sidebar,
	)

	if not frappe.db.exists("Sidebar", "Payroll"):
		return

	items = get_site_sidebar_layer("Payroll")
	if any(item.get("link_to") == "Statutory Settings" for item in items):
		return

	anchor = next((i for i, item in enumerate(items) if item.get("link_to") == "Salary Structure"), None)
	if anchor is None:
		return

	added = {
		"added": 1, "type": "Link", "link_type": "DocType", "link_to": "Statutory Settings",
		"label": "Statutory Settings", "child": 1,
	}
	items.insert(anchor + 1, added)
	save_site_sidebar(module="Payroll", items=json.dumps(items))
