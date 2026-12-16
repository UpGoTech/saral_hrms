"""Move the two grids into one "Earning and Deduction" segment, side by side.

Before: two stacked sections — Earnings, then Deductions (Employee Share) — each
with a six-column grid. After: a single section holding both grids in two columns
(Component · Amount · % of Total), each with a total directly beneath it.

Only layout is touched: no child rows, no amounts, no component fields.
"""

import frappe

from saral_hrms.install import (
	OBSOLETE_FIELDS,
	apply_field_order,
	create_fields,
	create_grid_doctypes,
	sync_grid_columns,
)

DT = "Salary Structure Assignment"


def execute():
	create_grid_doctypes()
	sync_grid_columns()

	# creates the HTML total fields + the Column Break, relabels the section and
	# repoints custom_deductions / custom_employer_section to the new chain
	create_fields()

	for fieldname in OBSOLETE_FIELDS:
		name = f"{DT}-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)

	apply_field_order()
	frappe.clear_cache(doctype=DT)
