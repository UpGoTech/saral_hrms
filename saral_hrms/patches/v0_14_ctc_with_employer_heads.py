import frappe


def execute():
	"""Recompute CTC on submitted assignments so it includes the statutory employer heads."""
	for name in frappe.get_all("Salary Structure Assignment", {"docstatus": 1}, pluck="name"):
		doc = frappe.get_doc("Salary Structure Assignment", name)
		doc.calculate_ctc_and_gross()
		doc.db_set({"ctc": doc.ctc, "annual_gross_earning": doc.annual_gross_earning}, update_modified=False)
