"""Install / uninstall hooks.

Everything here is idempotent: running it twice changes nothing.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# (fieldname, label, component name, component type, proration)
COMPONENTS = [
	("custom_basic", "Basic", "Basic - Monthly", "Earning", 1),
	("custom_basic_rate", "Daily Basic Rate", "Basic - Daily", "Earning", 0),
	("custom_da", "Dearness Allowance", "DA - Monthly", "Earning", 1),
	("custom_da_rate", "Daily DA Rate", "DA - Daily", "Earning", 0),
	("custom_hra", "House Rent Allowance", "House Rent Allowance", "Earning", 1),
	("custom_conv", "Conveyance Allowance", "Conveyance Allowance", "Earning", 1),
	("custom_med", "Medical Allowance", "Medical Allowance", "Earning", 1),
	("custom_tel", "Telephone Allowance", "Telephone Allowance", "Earning", 1),
	("custom_edu", "Education Allowance", "Education Allowance", "Earning", 1),
	("custom_att", "Attendance Allowance", "Attendance Allowance", "Earning", 1),
	("custom_wash", "Washing Allowance", "Washing Allowance", "Earning", 1),
	("custom_oth", "Other Allowance", "Other Allowance", "Earning", 1),
	("custom_heat", "Heat Allowance", "Heat Allowance", "Earning", 1),
	("custom_cnc", "CNC Allowance", "CNC Allowance", "Earning", 1),
	("custom_spl", "Special Allowance", "Special Allowance", "Earning", 1),
	("custom_lh", "LH Allowance", "LH Allowance", "Earning", 1),
	("custom_pf", "Provident Fund", "Provident Fund", "Deduction", 0),
	("custom_esi", "Employee State Insurance", "Employee State Insurance", "Deduction", 0),
	("custom_pt", "Professional Tax", "Professional Tax", "Deduction", 0),
	("custom_it", "Income Tax", "Income Tax", "Deduction", 0),
]

FIELD_NAMES = [c[0] for c in COMPONENTS]

ABBR = {
	"Basic - Monthly": "B", "Basic - Daily": "BD", "DA - Monthly": "DA", "DA - Daily": "DAD",
	"House Rent Allowance": "HRA", "Conveyance Allowance": "CONV", "Medical Allowance": "MED",
	"Telephone Allowance": "TEL", "Education Allowance": "EDU", "Attendance Allowance": "ATT",
	"Washing Allowance": "WASH", "Other Allowance": "OTH", "Heat Allowance": "HEAT",
	"CNC Allowance": "CNC", "Special Allowance": "SPL", "LH Allowance": "LH",
	"Provident Fund": "PF", "Employee State Insurance": "ESI", "Professional Tax": "PT",
	"Income Tax": "IT",
}


def field_defs():
	fields = []
	after = "base"
	for fieldname, label, _comp, _type, _pr in COMPONENTS:
		fields.append({
			"fieldname": fieldname,
			"label": label,
			"fieldtype": "Currency",
			"insert_after": after,
			"read_only": 0,
			"no_copy": 0,
			"in_list_view": 0,
			"description": "Feeds the Salary Structure formula of the same head",
		})
		after = fieldname
	return {"Salary Structure Assignment": fields}


def after_install():
	create_fields()
	create_components()
	frappe.db.commit()
	print("salary_assignment_components: fields and components ready")


def create_fields():
	create_custom_fields(field_defs(), ignore_validate=True)


def create_components():
	for fieldname, _label, name, typ, proration in COMPONENTS:
		if frappe.db.exists("Salary Component", name):
			continue
		abbr = ABBR.get(name) or name[:4].upper()
		try:
			doc = frappe.get_doc({
				"doctype": "Salary Component",
				"salary_component": name,
				"salary_component_abbr": abbr,
				"type": typ,
				"depends_on_payment_days": proration,
				"is_tax_applicable": 1 if typ == "Earning" and name not in (
					"Conveyance Allowance", "Medical Allowance", "Washing Allowance",
					"Heat Allowance", "LH Allowance") else 0,
			})
			doc.insert(ignore_permissions=True)
		except Exception:
			# abbreviation clash - retry with a derived one
			frappe.clear_last_message()
			doc = frappe.get_doc({
				"doctype": "Salary Component",
				"salary_component": name,
				"salary_component_abbr": (name[:3].upper() + "X"),
				"type": typ,
				"depends_on_payment_days": proration,
			})
			doc.insert(ignore_permissions=True)


def before_uninstall():
	"""Leave the custom fields in place (they hold live pay data) and say so."""
	frappe.msgprint(
		"The 20 Currency fields on Salary Structure Assignment are left in place because they "
		"carry live salary amounts. Remove them manually if you really want them gone.",
		title="Salary Assignment Components",
		indicator="orange",
	)
