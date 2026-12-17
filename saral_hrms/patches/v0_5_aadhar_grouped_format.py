"""Store Aadhar Number grouped as #### #### ####.

Re-spaces any number already saved (11 digits stay untouched and are left for HR to
fix — the field has a validator that refuses them on save). Also refreshes the field
descriptions.
"""

import frappe

from saral_hrms.install import create_employee_fields
from saral_hrms.validators import aadhar_digits, format_aadhar


def execute():
	create_employee_fields()

	rows = frappe.get_all(
		"Employee",
		filters={"custom_aadhar_number": ("is", "set")},
		fields=["name", "custom_aadhar_number"],
	)
	for row in rows:
		digits = aadhar_digits(row.custom_aadhar_number)
		if len(digits) != 12:
			continue
		grouped = format_aadhar(digits)
		if grouped == row.custom_aadhar_number:
			continue
		frappe.db.set_value(
			"Employee",
			row.name,
			{
				"custom_aadhar_number": grouped,
				"custom_aadhar_number_personal": grouped,
			},
			update_modified=False,
		)

	frappe.clear_cache(doctype="Employee")
