"""Turn off HRMS payment-day proration on heads the worker structure uses.

Those formulas already multiply by payment_days. The flag lives on the Salary
Component and is copied into every structure row, so the seed file stays
authoritative.
"""

from saral_hrms.install import create_components


def execute():
	create_components()
