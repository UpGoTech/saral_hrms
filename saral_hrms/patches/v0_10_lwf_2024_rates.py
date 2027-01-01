"""Add the flat Maharashtra LWF rows (Act 25 of 2024) to sites seeded before them."""

from saral_hrms.install import seed_statutory_settings


def execute():
	seed_statutory_settings()
