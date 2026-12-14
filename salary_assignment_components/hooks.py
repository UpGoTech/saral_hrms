app_name = "salary_assignment_components"
app_title = "Salary Assignment Components"
app_publisher = "UpGo Technologies"
app_description = "Per-employee salary component amounts carried on the Salary Structure Assignment"
app_email = "info@upgo.co"
app_license = "MIT"

# ---------------------------------------------------------------------------
# Server side only. No desk JS, no overrides of payroll internals.
# The amounts are resolved by Frappe's own formula engine: a custom field on
# Salary Structure Assignment is visible inside a Salary Structure formula by
# its bare name (e.g. Basic = custom_basic).
# ---------------------------------------------------------------------------

doc_events = {
	"Salary Structure Assignment": {
		"validate": "salary_assignment_components.validators.validate_assignment",
	},
	"Salary Slip": {
		"validate": "salary_assignment_components.validators.guard_salary_slip",
	},
}

after_install = "salary_assignment_components.install.after_install"
before_uninstall = "salary_assignment_components.install.before_uninstall"

fixtures = []

# keep patch log empty; this app carries no schema of its own
