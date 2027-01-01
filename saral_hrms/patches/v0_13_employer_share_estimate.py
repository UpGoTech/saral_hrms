import frappe

from saral_hrms.validators import set_employer_estimate


def execute():
	"""Fill the Employer Share grid of submitted assignments, which validate no longer reaches."""
	for name in frappe.get_all("Salary Structure Assignment", {"docstatus": 1}, pluck="name"):
		doc = frappe.get_doc("Salary Structure Assignment", name)
		set_employer_estimate(doc)
		frappe.db.delete("Salary Assignment Employer", {"parent": name})
		for row in doc.custom_employer_share:
			row.parent, row.parenttype, row.parentfield = name, doc.doctype, "custom_employer_share"
			row.db_insert()
