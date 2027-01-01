import math

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, get_first_day, get_last_day, getdate, today

from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip

from saral_hrms.api import STAFF_NAME, WORKER_NAME, create_default_structures, structure_name
from saral_hrms.install import create_components


COMPANY = "Bajaj Steel Industries Limited"


class TestDefaultStructures(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		create_components()
		cls.company = COMPANY if frappe.db.exists("Company", COMPANY) else frappe.get_all(
			"Company", pluck="name", limit=1
		)[0]
		_ensure_holiday_list(cls.company)
		_ensure_gender()
		cls.staff = structure_name(STAFF_NAME, cls.company)
		cls.worker = structure_name(WORKER_NAME, cls.company)
		_drop_payroll_docs(cls.company)

	def test_creates_staff_and_worker_structures(self):
		_drop_payroll_docs(self.company)
		result = create_default_structures(self.company)

		self.assertEqual([row["action"] for row in result], ["created", "created"])
		self.assertEqual(result[0]["structure"], self.staff)
		self.assertEqual(result[1]["structure"], self.worker)
		staff = frappe.get_doc("Salary Structure", self.staff)
		worker = frappe.get_doc("Salary Structure", self.worker)

		self.assertEqual(staff.payroll_frequency, "Monthly")
		self.assertEqual(worker.payroll_frequency, "Monthly")
		self.assertEqual(
			[row.salary_component for row in staff.earnings],
			[
				"Basic",
				"Dearness Allowance",
				"House Rent Allowance",
				"Conveyance Allowance",
				"Medical Allowance",
				"Other Allowance",
				"Education Allowance",
				"Variable Pay",
			],
		)
		self.assertEqual(
			[row.salary_component for row in worker.earnings],
			[
				"Basic",
				"Dearness Allowance",
				"House Rent Allowance",
				"Conveyance Allowance",
				"Medical Allowance",
				"Heat Allowance",
				"Attendance Allowance",
				"Washing Allowance",
				"Leading Head Allowance",
				"CNC Allowance",
				"Seniority Allowance",
				"Other Allowance",
				"Setter Allowance",
			],
		)
		self.assertEqual(staff.earnings[0].formula, "custom_basic * payment_days / total_working_days if total_working_days else 0")
		self.assertEqual(worker.earnings[0].formula, "custom_basic * payment_days")
		self.assertEqual(staff.deductions[1].formula, "0")
		self.assertEqual(worker.deductions[0].formula, "0")
		self.assertEqual(
			[row.salary_component for row in staff.deductions],
			[
				"Provident Fund",
				"Employee State Insurance",
				"Professional Tax",
				"Labour Welfare Fund",
				"Income Tax",
			],
		)

		again = create_default_structures(self.company)
		self.assertEqual([row["action"] for row in again], ["exists", "exists"])

	def test_renames_legacy_names_to_include_company_abbr(self):
		_drop_payroll_docs(self.company)
		from saral_hrms.api import _staff_structure, _worker_structure

		for name, builder in ((STAFF_NAME, _staff_structure), (WORKER_NAME, _worker_structure)):
			doc = builder(self.company)
			doc.name = name
			doc.insert()
			doc.submit()

		result = create_default_structures(self.company)
		self.assertEqual([row["action"] for row in result], ["renamed", "renamed"])
		self.assertEqual(result[0]["structure"], self.staff)
		self.assertEqual(result[1]["structure"], self.worker)
		self.assertFalse(frappe.db.exists("Salary Structure", STAFF_NAME))
		self.assertTrue(frappe.db.exists("Salary Structure", self.staff))

	def test_staff_full_month_and_esi(self):
		create_default_structures(self.company)
		employee = _make_employee("Staff Pay", self.company)
		_assign(
			employee,
			self.staff,
			self.company,
			base=13200,
			custom_basic=13000,
			custom_esi_applicable=1,
		)
		slip = _slip(employee, self.staff)

		self.assertEqual(slip.earnings[0].amount, 13000)
		esi = next(row.amount for row in slip.deductions if row.salary_component == "Employee State Insurance")
		self.assertEqual(esi, 98)
		pt = next(row.amount for row in slip.deductions if row.salary_component == "Professional Tax")
		self.assertEqual(pt, 200)
		self.assertFalse(
			any(row.salary_component == "Provident Fund" for row in slip.deductions)
		)

	def test_worker_daily_rate_times_payment_days(self):
		create_default_structures(self.company)
		employee = _make_employee("Worker Pay", self.company)
		_assign(
			employee,
			self.worker,
			self.company,
			base=540,
			custom_basic=500,
			custom_pf_category="Full PF",
		)
		slip = _slip(employee, self.worker)

		basic = 500 * slip.payment_days
		self.assertEqual(slip.earnings[0].amount, basic)
		pf = next(row.amount for row in slip.deductions if row.salary_component == "Provident Fund")
		self.assertEqual(pf, round(basic * 0.12))
		employer = {row.salary_component: row.amount for row in slip.employer_contributions}
		self.assertIn("Employer PF", employer)
		self.assertEqual(employer["Employer Bonus"], round(basic * 0.2))
		self.assertEqual(employer["Employer Gratuity"], round(basic / 312 * 15))

	def test_staff_esi_follows_earned_gross_when_days_are_unpaid(self):
		create_default_structures(self.company)
		employee = _make_employee("Staff Lwp", self.company)
		_assign(
			employee,
			self.staff,
			self.company,
			base=13200,
			custom_basic=13000,
			custom_esi_applicable=1,
		)
		_mark_unpaid_day(employee, self.company)
		slip = _slip(employee, self.staff)

		self.assertLess(slip.payment_days, slip.total_working_days)
		earned = flt(13000 * slip.payment_days / slip.total_working_days, 2)
		self.assertEqual(flt(slip.earnings[0].amount, 2), earned)
		esi = next(row.amount for row in slip.deductions if row.salary_component == "Employee State Insurance")
		self.assertEqual(esi, math.ceil(flt(earned * 0.0075, 2)))

	def test_assignment_ctc_includes_employer_heads(self):
		create_default_structures(self.company)
		employee = _make_employee("Staff Ctc", self.company)
		_assign(
			employee,
			self.staff,
			self.company,
			base=20000,
			custom_basic=15000,
			custom_da=5000,
			custom_pf_category="Limited PF",
			custom_esi_applicable=1,
		)
		heads = {
			row.salary_component: row.default_amount
			for row in frappe.get_doc("Salary Structure Assignment", {"employee": employee})
			.get_evaluated_components()
			.employer_contributions
		}
		self.assertEqual(heads["Employer ESIC"], 650)
		self.assertEqual(heads["Employer Gratuity"], round(20000 / 312 * 15))
		self.assertGreater(heads["Employer PF"], 0)

		deductions = {
			row.salary_component: row.default_amount
			for row in frappe.get_doc("Salary Structure Assignment", {"employee": employee})
			.get_evaluated_components()
			.deductions
		}
		self.assertEqual(deductions["Employee State Insurance"], 150)
		self.assertEqual(deductions["Provident Fund"], round(15000 * 0.12 + 5000 * 0.12))
		self.assertEqual(deductions["Professional Tax"], 200)


def _drop_payroll_docs(company):
	employees = frappe.get_all(
		"Employee",
		filters={"first_name": ("in", ["Staff Pay", "Worker Pay", "Staff Lwp"])},
		pluck="name",
	)
	for doctype in ("Salary Slip", "Salary Structure Assignment"):
		for name in frappe.get_all(doctype, filters={"employee": ("in", employees or [""])}, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc(doctype, name, force=1)

	names = [
		STAFF_NAME,
		WORKER_NAME,
		structure_name(STAFF_NAME, company),
		structure_name(WORKER_NAME, company),
	]
	for name in names:
		if not frappe.db.exists("Salary Structure", name):
			continue
		if frappe.db.exists("Salary Structure Assignment", {"salary_structure": name, "docstatus": 1}):
			continue
		doc = frappe.get_doc("Salary Structure", name)
		if doc.docstatus == 1:
			doc.cancel()
		frappe.delete_doc("Salary Structure", name, force=1)


def _ensure_gender():
	if not frappe.db.exists("Gender", "Male"):
		frappe.get_doc({"doctype": "Gender", "gender": "Male"}).insert()


def _ensure_holiday_list(company):
	year = getdate(today()).year
	name = f"Saral Test Holidays {year}"
	if not frappe.db.exists("Holiday List", name):
		doc = frappe.get_doc({
			"doctype": "Holiday List",
			"holiday_list_name": name,
			"from_date": f"{year}-01-01",
			"to_date": f"{year}-12-31",
		})
		doc.insert()
	if not frappe.db.exists(
		"Holiday List Assignment",
		{"applicable_for": "Company", "assigned_to": company, "holiday_list": name, "docstatus": 1},
	):
		assignment = frappe.get_doc({
			"doctype": "Holiday List Assignment",
			"naming_series": "HR-HLA-.YYYY.-",
			"applicable_for": "Company",
			"assigned_to": company,
			"holiday_list": name,
			"from_date": f"{year}-01-01",
		})
		assignment.insert()
		assignment.submit()


def _make_employee(first_name, company):
	existing = frappe.db.get_value("Employee", {"first_name": first_name, "company": company})
	if existing:
		return existing
	doc = frappe.get_doc({
		"doctype": "Employee",
		"first_name": first_name,
		"company": company,
		"gender": "Male",
		"date_of_birth": "1990-01-01",
		"date_of_joining": "2020-01-01",
		"status": "Active",
	})
	doc.insert()
	return doc.name


def _assign(employee, structure, company, base, **components):
	start = get_first_day(today())
	if frappe.db.exists(
		"Salary Structure Assignment",
		{"employee": employee, "from_date": start, "docstatus": 1},
	):
		return
	doc = frappe.get_doc({
		"doctype": "Salary Structure Assignment",
		"employee": employee,
		"salary_structure": structure,
		"from_date": start,
		"company": company,
		"base": base,
		**components,
	})
	doc.insert()
	doc.submit()


def _slip(employee, structure):
	start = get_first_day(today())
	end = get_last_day(today())
	existing = frappe.db.get_value(
		"Salary Slip",
		{"employee": employee, "start_date": start, "end_date": end, "docstatus": ("<", 2)},
	)
	if existing:
		frappe.delete_doc("Salary Slip", existing, force=1)
	slip = make_salary_slip(structure, employee=employee)
	slip.start_date = start
	slip.end_date = end
	slip.insert()
	return slip


def _mark_unpaid_day(employee, company):
	leave_type = "Leave Without Pay"
	if not frappe.db.exists("Leave Type", leave_type):
		frappe.get_doc({
			"doctype": "Leave Type",
			"leave_type_name": leave_type,
			"is_lwp": 1,
		}).insert()

	day = get_first_day(today())
	if frappe.db.exists("Leave Application", {"employee": employee, "from_date": day, "docstatus": 1}):
		return

	leave = frappe.get_doc({
		"doctype": "Leave Application",
		"naming_series": "HR-LAP-.YYYY.-",
		"employee": employee,
		"leave_type": leave_type,
		"from_date": day,
		"to_date": day,
		"company": company,
		"status": "Approved",
	})
	leave.insert()
	leave.submit()
