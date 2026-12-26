"""Move existing sites onto the trimmed component list.

HRMS already ships `Basic` and `Dearness Allowance`, so the app's own copies were
created as `Basic - Monthly` / `DA - Monthly` with clashing abbreviations (`B_1`,
`DA_1`). Merging them into the HRMS components keeps every structure, assignment
and slip row linked. `LH Allowance` is only renamed, keeping its `LH` abbreviation.

Heads dropped from the list (daily rates, Telephone, Special) are left in place:
they may still be linked from submitted slips.
"""

import frappe

from saral_hrms.install import apply_field_order, create_components, create_fields

RENAMED = {
	"Basic - Monthly": "Basic",
	"DA - Monthly": "Dearness Allowance",
	"LH Allowance": "Leading Head Allowance",
}


def execute():
	for old, new in RENAMED.items():
		if not frappe.db.exists("Salary Component", old):
			continue
		merge = bool(frappe.db.exists("Salary Component", new))
		frappe.rename_doc("Salary Component", old, new, merge=merge, force=True)

	create_fields()
	apply_field_order()
	create_components()
