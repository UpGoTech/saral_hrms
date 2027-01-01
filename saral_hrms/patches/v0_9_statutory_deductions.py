"""Add the PF Category / ESI Applicable fields, the Labour Welfare Fund components
and the first Statutory Settings rows. Idempotent."""

from saral_hrms.install import (
	apply_field_order,
	create_components,
	create_fields,
	seed_statutory_settings,
)


def execute():
	create_fields()
	apply_field_order()
	create_components()
	seed_statutory_settings()
