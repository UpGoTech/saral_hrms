"""Install / uninstall hooks. Idempotent: running it twice changes nothing.

Note: `depends_on_payment_days` is fetched from the Salary Component into every
structure row, so a row cannot override it. Heads that a worker structure
multiplies by `payment_days` therefore need their own component with proration
OFF — otherwise the formula result is prorated a second time.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# (fieldname on Salary Structure Assignment, label)
FIELDS = [
	("custom_basic", "Basic"),
	("custom_basic_rate", "Daily Basic Rate"),
	("custom_da", "Dearness Allowance"),
	("custom_da_rate", "Daily DA Rate"),
	("custom_hra", "House Rent Allowance"),
	("custom_conv", "Conveyance Allowance"),
	("custom_med", "Medical Allowance"),
	("custom_tel", "Telephone Allowance"),
	("custom_edu", "Education Allowance"),
	("custom_att", "Attendance Allowance"),
	("custom_wash", "Washing Allowance"),
	("custom_oth", "Other Allowance"),
	("custom_heat", "Heat Allowance"),
	("custom_cnc", "CNC Allowance"),
	("custom_spl", "Special Allowance"),
	("custom_lh", "LH Allowance"),
	("custom_pf", "Provident Fund"),
	("custom_esi", "Employee State Insurance"),
	("custom_pt", "Professional Tax"),
	("custom_it", "Income Tax"),
]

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
	("Provident Fund", "Deduction", 0, "PF"),
	("Employee State Insurance", "Deduction", 0, "ESI"),
	("Professional Tax", "Deduction", 0, "PT"),
	("Income Tax", "Deduction", 0, "IT"),
]

FIELD_NAMES = [f for f, _label in FIELDS]

NON_TAXABLE = {
	"Conveyance Allowance", "Medical Allowance", "Washing Allowance", "Heat Allowance",
	"LH Allowance", "Washing - Daily", "Heat - Daily", "LH - Daily",
}


def field_defs():
	fields, after = [], "base"
	for fieldname, label in FIELDS:
		fields.append({
			"fieldname": fieldname,
			"label": label,
			"fieldtype": "Currency",
			"insert_after": after,
			"description": "Feeds the Salary Structure formula of the same head",
		})
		after = fieldname
	return {"Salary Structure Assignment": fields}


def after_install():
	create_fields()
	create_components()
	frappe.db.commit()
	print("saral_hrms: fields and components ready")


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
		try:
			frappe.get_doc({
				"doctype": "Salary Component",
				"salary_component": name,
				"salary_component_abbr": abbr,
				"type": typ,
				"depends_on_payment_days": proration,
				"is_tax_applicable": 1 if (typ == "Earning" and name not in NON_TAXABLE) else 0,
			}).insert(ignore_permissions=True)
		except Exception:
			# abbreviation clash — retry with a derived one
			frappe.clear_last_message()
			frappe.get_doc({
				"doctype": "Salary Component",
				"salary_component": name,
				"salary_component_abbr": (name[:3].upper() + "X"),
				"type": typ,
				"depends_on_payment_days": proration,
			}).insert(ignore_permissions=True)


def before_uninstall():
	frappe.msgprint(
		"The 20 Currency fields on Salary Structure Assignment are left in place because they "
		"carry live salary amounts. Remove them manually if you really want them gone.",
		title="Saral HRMS",
		indicator="orange",
	)
