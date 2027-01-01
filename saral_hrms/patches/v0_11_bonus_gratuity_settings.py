"""Add the Bonus Applicable field and the Bonus and Gratuity settings rows."""

from saral_hrms.install import apply_field_order, create_fields, seed_statutory_settings


def execute():
	create_fields()
	apply_field_order()
	seed_statutory_settings()
