app_name = "saral_hrms"
app_title = "Saral HRMS"
app_publisher = "UpGo Technologies"
app_description = "Per-employee salary component amounts carried on the Salary Structure Assignment"
app_email = "info@upgo.co"
app_license = "MIT"

# ---------------------------------------------------------------------------
# The amounts are resolved by Frappe's own formula engine: a custom field on
# Salary Structure Assignment is visible inside a Salary Structure formula by
# its bare name (e.g. Basic = custom_basic).
#
# The form shows three grids (Earnings / Deductions / Employer Share); the
# validate hook mirrors the rows into those flat fields.
# ---------------------------------------------------------------------------

doc_events = {
	"Salary Structure Assignment": {
		"validate": "saral_hrms.validators.validate_assignment",
	},
	"Salary Slip": {
		"validate": "saral_hrms.validators.guard_salary_slip",
	},
	"Employee": {
		"validate": "saral_hrms.validators.validate_employee",
	},
	# seed the app's salary components for a new company, skipping the ones that
	# already exist — the same shape HRMS uses for its own components
	"Company": {
		"after_insert": "saral_hrms.install.make_components_for_company",
		"on_update": "saral_hrms.install.make_components_for_company",
	},
}

# the statutory heads are set from Statutory Settings when the slip is calculated
extend_doctype_class = {
	"Salary Slip": ["saral_hrms.salary_slip.StatutorySalarySlip"],
	"Salary Structure Assignment": [
		"saral_hrms.salary_structure_assignment.StatutoryAssignment"
	],
}

# picking a Salary Structure fills the grids with that structure's components
doctype_js = {
	"Salary Structure Assignment": "public/js/salary_structure_assignment.js",
	"Employee": "public/js/employee.js",
}

doctype_list_js = {
	"Salary Structure": "public/js/salary_structure_list.js",
}

after_install = "saral_hrms.install.after_install"
after_migrate = "saral_hrms.install.add_settings_to_payroll_sidebar"
before_uninstall = "saral_hrms.install.before_uninstall"

fixtures = []

# keep patch log empty; this app carries no schema of its own
