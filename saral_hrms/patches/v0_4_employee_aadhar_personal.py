"""Add the read-only Aadhar Number below Marital Status on the Personal Details tab.

Frappe renders a field in one place, so the copy in Personal Details is a second,
read-only field that `validate_employee` keeps equal to the one under Status.
"""

import frappe

from saral_hrms.install import create_employee_fields


def execute():
	create_employee_fields()
	frappe.clear_cache(doctype="Employee")
