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
row, so a row cannot override it. Heads that a worker structure multiplies by
`payment_days` therefore need their own component with proration OFF — otherwise
the formula result is prorated a second time.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint

EARN = "Salary Assignment Earning"
DED = "Salary Assignment Deduction"
ER = "Salary Assignment Employer"

# (component name, type, depends_on_payment_days, abbr)
COMPONENTS = [
	("Basic - Monthly", "Earning", 1, "B"),
	("Basic - Daily", "Earning", 0, "BD"),
	("DA - Monthly", "Earning", 1, "DA"),
	("DA - Daily", "Earning", 0, "DAD"),
	("House Rent Allowance", "Earning", 1, "HRA"),
	("Conveyance Allowance", "Earning", 1, "CONV"),
	("Medical Allowance", "Earning", 1, "MED"),
	("Telephone Allowance", "Earning", 1, "TEL"),
	("Education Allowance", "Earning", 1, "EDU"),
	("Attendance Allowance", "Earning", 1, "ATT"),
	("Washing Allowance", "Earning", 1, "WASH"),
	("Other Allowance", "Earning", 1, "OTH"),
	("Heat Allowance", "Earning", 1, "HEAT"),
	("CNC Allowance", "Earning", 1, "CNC"),
	("Special Allowance", "Earning", 1, "SPL"),
	("LH Allowance", "Earning", 1, "LH"),
	# daily variants — multiplied by payment_days in the worker structure
	("Washing - Daily", "Earning", 0, "WASHD"),
	("Heat - Daily", "Earning", 0, "HEATD"),
	("Education - Daily", "Earning", 0, "EDUD"),
	("Special - Daily", "Earning", 0, "SPLD"),
	("LH - Daily", "Earning", 0, "LHD"),
	("Other - Daily", "Earning", 0, "OTHD"),
	("CNC - Daily", "Earning", 0, "CNCD"),
	# employee-side statutory
	("Provident Fund", "Deduction", 0, "PF"),
	("Employee State Insurance", "Deduction", 0, "ESI"),
	("Professional Tax", "Deduction", 0, "PT"),
	("Income Tax", "Deduction", 0, "IT"),
	# employer-side statutory — informational, never touches net pay
	("Employer PF", "Deduction", 0, "EMPR-PF"),
	("Employer EPS", "Deduction", 0, "EMPR-EPS"),
	("Employer EDLI", "Deduction", 0, "EMPR-EDLI"),
	("Employer PF Admin", "Deduction", 0, "EMPR-PFADM"),
	("Employer ESIC", "Deduction", 0, "EMPR-ESI"),
	("Employer Gratuity", "Deduction", 0, "EMPR-GRAT"),
	("Employer Bonus", "Deduction", 0, "EMPR-BONUS"),
]

NON_TAXABLE = {
	"Conveyance Allowance", "Medical Allowance", "Washing Allowance", "Heat Allowance",
	"LH Allowance", "Washing - Daily", "Heat - Daily", "LH - Daily",
}

# component -> flat field on the assignment (the formulas read these)
COMPONENT_FIELD = {
	"Basic - Monthly": "custom_basic",
	"Basic - Daily": "custom_basic_rate",
	"DA - Monthly": "custom_da",
	"DA - Daily": "custom_da_rate",
	"House Rent Allowance": "custom_hra",
	"Conveyance Allowance": "custom_conv",
	"Medical Allowance": "custom_med",
	"Telephone Allowance": "custom_tel",
	"Education Allowance": "custom_edu",
	"Education - Daily": "custom_edu",
	"Attendance Allowance": "custom_att",
	"Washing Allowance": "custom_wash",
	"Washing - Daily": "custom_wash",
	"Other Allowance": "custom_oth",
	"Other - Daily": "custom_oth",
	"Heat Allowance": "custom_heat",
	"Heat - Daily": "custom_heat",
	"CNC Allowance": "custom_cnc",
	"CNC - Daily": "custom_cnc",
	"Special Allowance": "custom_spl",
	"Special - Daily": "custom_spl",
	"LH Allowance": "custom_lh",
	"LH - Daily": "custom_lh",
	"Provident Fund": "custom_pf",
	"Employee State Insurance": "custom_esi",
	"Professional Tax": "custom_pt",
	"Income Tax": "custom_it",
	"Employer PF": "custom_er_pf",
	"Employer EPS": "custom_er_eps",
	"Employer EDLI": "custom_er_edli",
	"Employer PF Admin": "custom_er_admin",
	"Employer ESIC": "custom_er_esi",
	"Employer Gratuity": "custom_er_gratuity",
	"Employer Bonus": "custom_er_bonus",
}

# (fieldname, label) — flat mirrors, in grid order
FIELDS = [
	("custom_basic", "Basic"), ("custom_basic_rate", "Daily Basic Rate"),
	("custom_da", "Dearness Allowance"), ("custom_da_rate", "Daily DA Rate"),
	("custom_hra", "House Rent Allowance"), ("custom_conv", "Conveyance Allowance"),
	("custom_med", "Medical Allowance"), ("custom_tel", "Telephone Allowance"),
	("custom_edu", "Education Allowance"), ("custom_att", "Attendance Allowance"),
	("custom_wash", "Washing Allowance"), ("custom_oth", "Other Allowance"),
	("custom_heat", "Heat Allowance"), ("custom_cnc", "CNC Allowance"),
	("custom_spl", "Special Allowance"), ("custom_lh", "LH Allowance"),
	("custom_pf", "Provident Fund"), ("custom_esi", "Employee State Insurance"),
	("custom_pt", "Professional Tax"), ("custom_it", "Income Tax"),
	("custom_er_pf", "Employer PF"), ("custom_er_eps", "Employer EPS"),
	("custom_er_edli", "Employer EDLI"), ("custom_er_admin", "Employer PF Admin"),
	("custom_er_esi", "Employer ESIC"), ("custom_er_gratuity", "Employer Gratuity"),
	("custom_er_bonus", "Employer Bonus"),
]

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
	{"fieldname": "custom_earnings_section", "label": "Earning and Deduction",
	 "fieldtype": "Section Break", "insert_after": "base"},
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


def after_install():
	create_grid_doctypes()
	sync_grid_columns()
	create_fields()
	apply_field_order()
	create_employee_fields()
	create_components()
	frappe.db.commit()
	print("saral_hrms: grids, fields and components ready")


def create_fields():
	create_custom_fields(field_defs(), ignore_validate=True)


def create_components():
	for name, typ, proration, abbr in COMPONENTS:
		if frappe.db.exists("Salary Component", name):
			# proration lives on the component and is fetched into every row,
			# so keep it authoritative even for pre-existing components
			current = frappe.db.get_value("Salary Component", name, "depends_on_payment_days")
			if int(current or 0) != proration:
				frappe.db.set_value("Salary Component", name, "depends_on_payment_days", proration)
			continue
		doc = {
			"doctype": "Salary Component",
			"salary_component": name,
			"salary_component_abbr": abbr,
			"type": typ,
			"depends_on_payment_days": proration,
			"is_tax_applicable": 1 if (typ == "Earning" and name not in NON_TAXABLE) else 0,
		}
		try:
			frappe.get_doc(doc).insert(ignore_permissions=True)
		except Exception:
			# abbreviation clash — retry with a derived one
			frappe.clear_last_message()
			doc["salary_component_abbr"] = name[:3].upper() + "X"
			frappe.get_doc(doc).insert(ignore_permissions=True)


def before_uninstall():
	frappe.msgprint(
		"The Currency fields and grids on Salary Structure Assignment are left in place "
		"because they carry live salary amounts. Remove them manually if you really want "
		"them gone.",
		title="Saral HRMS",
		indicator="orange",
	)
