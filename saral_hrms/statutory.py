"""PF, ESI, Professional Tax and Labour Welfare Fund rules.

`calculate` takes the settings and the numbers of one slip and returns the amount
of each statutory head. It reads no slip and writes nothing, so a rule is tested
without a payroll run. Rates come from `Statutory Settings`: every row carries an
`effective_from` date and a slip uses the latest date on or before its end date.
"""

from math import ceil

import frappe
from frappe import _
from frappe.utils import flt, getdate, rounded

BASIC = "Basic"
DEARNESS = "Dearness Allowance"

PF = "Provident Fund"
ESI = "Employee State Insurance"
PT = "Professional Tax"
LWF = "Labour Welfare Fund"
ER_PF = "Employer PF"
ER_EPS = "Employer EPS"
ER_EDLI = "Employer EDLI"
ER_ADMIN = "Employer PF Admin"
ER_ESI = "Employer ESIC"
ER_LWF = "Employer Labour Welfare Fund"
ER_BONUS = "Employer Bonus"
ER_GRATUITY = "Employer Gratuity"

DEDUCTIONS = (PF, ESI, PT, LWF)
EMPLOYER = (ER_PF, ER_EPS, ER_EDLI, ER_ADMIN, ER_ESI, ER_LWF, ER_BONUS, ER_GRATUITY)

NO_PF, LIMITED_PF, FULL_PF = "No PF", "Limited PF", "Full PF"


def effective_rows(rows, on):
	"""The rows that share the latest effective_from on or before `on`."""
	on = getdate(on)
	dated = [r for r in rows if getdate(r.effective_from) <= on]
	if not dated:
		return []
	latest = max(getdate(r.effective_from) for r in dated)
	return [r for r in dated if getdate(r.effective_from) == latest]


def _required(rows, on, label):
	found = effective_rows(rows, on)
	if not found:
		frappe.throw(
			_("Statutory Settings has no {0} effective on {1}.").format(label, frappe.bold(on)),
			title=_("Statutory rate missing"),
		)
	return found[0]


def _slab(rows, gross):
	return next(
		(
			r for r in rows
			if gross > flt(r.from_amount) and (not flt(r.to_amount) or gross <= flt(r.to_amount))
		),
		None,
	)


def _pf(settings, on, basic_da, category):
	rate = _required(settings.pf_rates, on, _("PF rate"))
	ceiling = flt(rate.wage_ceiling)
	pf_wage = min(basic_da, ceiling) if category == LIMITED_PF else basic_da

	employee = rounded(pf_wage * flt(rate.employee_rate) / 100)
	eps = rounded(min(basic_da, ceiling) * flt(rate.eps_rate) / 100)
	return {
		PF: employee,
		ER_EPS: eps,
		ER_PF: max(employee - eps, 0),
		ER_EDLI: rounded(pf_wage * flt(rate.edli_rate) / 100),
		ER_ADMIN: rounded(pf_wage * flt(rate.admin_rate) / 100),
	}


def _esi(settings, on, gross):
	rate = _required(settings.esi_rates, on, _("ESI rate"))
	if gross > flt(rate.wage_threshold):
		return {}
	# flt first: 20000 * 0.75 / 100 is 150.00000000000003 and would round up to 151
	return {
		ESI: ceil(flt(gross * flt(rate.employee_rate) / 100, 2)),
		ER_ESI: ceil(flt(gross * flt(rate.employer_rate) / 100, 2)),
	}


def _pt(settings, on, gross, gender):
	rows = effective_rows(settings.pt_slabs, on)
	# a slab for the employee's gender wins over a slab for everyone
	slab = _slab([r for r in rows if r.gender == gender], gross) or _slab(
		[r for r in rows if not r.gender], gross
	)
	if not slab:
		return {}
	february = getdate(on).month == 2
	return {PT: flt(slab.february_amount if february else slab.monthly_amount)}


def _lwf(settings, on, gross):
	month = getdate(on).strftime("%B")
	rows = [r for r in effective_rows(settings.lwf_slabs, on) if r.month == month]
	slab = _slab(rows, gross)
	if not slab:
		return {}
	return {LWF: flt(slab.employee_amount), ER_LWF: flt(slab.employer_amount)}


def _bonus(settings, on, basic_da, is_worker):
	rate = _required(settings.bonus_rates, on, _("bonus rate"))
	if is_worker:
		return {ER_BONUS: rounded(basic_da * flt(rate.worker_rate) / 100)}
	return {ER_BONUS: flt(rate.staff_amount)}


def _gratuity(settings, on, basic_da):
	rate = _required(settings.gratuity_rates, on, _("gratuity rate"))
	return {ER_GRATUITY: rounded(basic_da / flt(rate.divisor) * flt(rate.days))}


def bonus_applies(choice, is_worker):
	"""A blank choice follows the structure: workers get bonus, staff do not."""
	return choice == "Yes" or (not choice and is_worker)


def calculate(
	settings, on, *, basic_da, gross, gender, pf_category, esi_applicable,
	bonus_choice="", is_worker=False,
):
	"""Amount of each statutory head for a slip ending on `on`. Zero heads are left out."""
	amounts = {}
	amounts.update(_gratuity(settings, on, flt(basic_da)))
	if bonus_applies(bonus_choice, is_worker):
		amounts.update(_bonus(settings, on, flt(basic_da), is_worker))
	if pf_category in (LIMITED_PF, FULL_PF):
		amounts.update(_pf(settings, on, flt(basic_da), pf_category))
	if esi_applicable:
		amounts.update(_esi(settings, on, flt(gross)))
	amounts.update(_pt(settings, on, flt(gross), gender))
	amounts.update(_lwf(settings, on, flt(gross)))
	return {head: amount for head, amount in amounts.items() if amount}
