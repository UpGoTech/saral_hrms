# Saral HRMS — salary components on the assignment

Carry the per-employee **amount of every salary head on the Salary Structure
Assignment**, so two Salary Structures (Staff, Worker) are enough for a whole
company — instead of one structure per employee.

## Why this works without patching payroll

Frappe builds the Salary Slip's formula context from the Salary Structure
Assignment as well as the slip. A Currency custom field on the assignment is
therefore visible to a Salary Structure formula **by its bare field name**:

```
Salary Structure          Salary Structure Assignment
Basic     = custom_basic   custom_basic = 13,000
```

Verified on Frappe HR v15:

| Assignment | Slip |
|---|---|
| Dec-2026 `custom_basic` 13,000 / `custom_da` 1,000 | Dec slip → 13,000 / 1,000 |
| Jan-2027 `custom_basic` 15,000 / `custom_da` 1,200 (raise) | Jan slip → 15,000 / 1,200 |
| the Jan assignment now exists | **Dec slip regenerated → still 13,000 / 1,000** |
| `custom_basic_rate` 124.23 with `custom_basic_rate * payment_days` | 30 paid days → 3,726.90 |

So effective dating, revisions and history come for free — the slip resolves the
assignment valid on its `start_date`.

The app does **not** override `calculate_net_pay`, `Salary Slip` row population or
any payroll method. It adds fields, guards against silent misconfiguration, and
provides a bulk loader.

## The one rule

The component fields must exist **only** on `Salary Structure Assignment`.

If a field with the same name also exists on `Employee` or `Salary Slip`, it is
merged into the formula context and silently wins — producing payslips where one
row uses the assignment value and the next uses the other document's. The app
detects this and refuses to save the assignment.

## What gets installed

- 20 Currency fields on Salary Structure Assignment:
  `custom_basic`, `custom_basic_rate`, `custom_da`, `custom_da_rate`,
  `custom_hra`, `custom_conv`, `custom_med`, `custom_tel`, `custom_edu`,
  `custom_att`, `custom_wash`, `custom_oth`, `custom_heat`, `custom_cnc`,
  `custom_spl`, `custom_lh`, `custom_pf`, `custom_esi`, `custom_pt`, `custom_it`
- The matching Salary Components (`Basic - Monthly`, `Basic - Daily`,
  `DA - Monthly`, `DA - Daily`, and the rest), idempotently.
- Validation on the assignment: shadow-field clash, mixed daily/monthly regime,
  component total vs `base`.
- Guard on the slip: if a structure is driven by these fields but the assignment
  is empty, the slip fails loudly instead of paying zero.

## Install

```bash
# the app name is saral_hrms (underscore); the repository is saral-hrms (hyphen).
# clone with an explicit target so the folder matches the app name
cd ~/frappe-bench/apps
git clone https://github.com/UpGoTech/saral-hrms saral_hrms

cd ~/frappe-bench
bench --site <site> install-app saral_hrms
bench --site <site> clear-cache
```

`bench install-app saral-hrms` (with a hyphen) does not work: an app name is a
Python package name, and hyphens are not valid in Python identifiers.

Re-running the install is safe: fields and components are created only if missing.

## After install

```python
# 1. build the two structures for a company
frappe.call("saral_hrms.api.create_default_structures",
            company="Your Company")

# 2. load assignments in bulk (values land on the assignment, not the structure)
frappe.call("saral_hrms.api.bulk_set_components", rows=[
    {"employee": "HR-EMP-00001", "from_date": "2026-12-01",
     "salary_structure": "Staff - Monthly", "base": 21500,
     "components": {"custom_basic": 13000, "custom_da": 1000,
                    "custom_hra": 5000, "custom_conv": 1600, "custom_pt": 200}},
])

# 3. sanity check the install
frappe.call("saral_hrms.validators.check_setup")
```

## Daily-rated workers

`Basic - Daily` and `DA - Daily` use `custom_basic_rate * payment_days`, with
`depends_on_payment_days = 0` on the component. That combination is exact —
leaving payment-day proration **on** double-prorates the formula result
(31/30 inflation was observed during testing).

## Notes for upgrades

- Nothing depends on private Frappe/HRMS methods; the feature is a documented
  behaviour of the formula engine (the standard `Salary Structure Assignment`
  exposes `base` the same way).
- The slip guard is the tripwire: if a future version stops exposing custom
  fields to formulas, payroll fails with a clear message instead of paying zero.
- Uninstalling leaves the 20 fields in place on purpose — they hold live pay data.
