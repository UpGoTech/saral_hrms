"""Add the Aadhar Number field to Employee.

Placed with `insert_after = status`, which puts it in the right-hand column of the
Details tab, directly under Status. Frappe honours `insert_after` for custom fields
when it sorts the form (Meta.sort_fields), so no manual layout work is needed.
"""

import frappe

from saral_hrms.install import create_employee_fields


def execute():
	create_employee_fields()
	frappe.clear_cache(doctype="Employee")
