"""Seed the salary components listed in `saral_hrms/data/salary_components.json`.

Needed once on sites that already exist: `after_install` only runs when the app is
installed, so a head appended to the seed file later would otherwise wait for the
next company creation. Idempotent — existing components are skipped.
"""

from saral_hrms.install import apply_field_order, create_components, create_fields


def execute():
	create_fields()
	apply_field_order()
	create_components()
