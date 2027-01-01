# Saral HRMS — salary components on the assignment

Carry the per-employee **amount of every salary head on the Salary Structure
Assignment**, so one Salary Structure is enough for a whole company — instead of
one structure per employee.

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

- One hidden Currency field on Salary Structure Assignment per entry in
  `saral_hrms/data/salary_components.json`.
- The matching Salary Components, idempotently. Earnings: Basic, Dearness
  Allowance, House Rent Allowance, Conveyance Allowance, Medical Allowance, Other
  Allowance, Education Allowance, Variable Pay, Heat Allowance, Attendance
  Allowance, Washing Allowance, Leading Head Allowance, CNC Allowance, Seniority
  Allowance, Setter Allowance. Plus the employee deductions (PF, ESI, Professional
  Tax, Income Tax) and the employer share heads.
- PF, ESI, Professional Tax (Maharashtra) and Labour Welfare Fund (Maharashtra)
  are calculated on each slip from `Statutory Settings`. Add a row with a new
  `Effective From` date to change a rate. The PF category and the ESI checkbox
  are on the assignment. See `spec/statutory-deductions.md`.
- Validation on the assignment: shadow-field clash, component total vs `base`.
- Guard on the slip: if a structure is driven by these fields but the assignment
  is empty, the slip fails loudly instead of paying zero.

## Adding a salary component

One file drives it: `saral_hrms/data/salary_components.json`. Append an object —
no Python change:

```json
{
  "salary_component": "Shift Allowance",
  "salary_component_abbr": "SHIFT",
  "type": "Earning",
  "depends_on_payment_days": 0,
  "is_tax_applicable": 1,
  "fieldname": "custom_shift",
  "label": "Shift Allowance"
}
```

`fieldname` / `label` are optional and only for a head that needs **its own
amount per employee**: they create the Currency field on Salary Structure
Assignment that the formula reads. A head whose amount is derived from other
heads (bonus %, gratuity) leaves them out — its formula references the fields
that already exist.

Every entry in `salary_components.json` defines a head, optionally the field it
mirrors into, and is created automatically if it does not already exist.

Creation is skipped when a Salary Component of that name already exists, the same
shape HRMS uses in `make_salary_components()`. It runs on install, on every
company creation or save, and once on an existing site through
`patches/v0_6_salary_component_seed` (which `bench migrate` applies).

`depends_on_payment_days` must be `0` for a head whose formula already multiplies
by `payment_days`, else the day count is applied twice. It is fetched from the
component into every structure row, so it cannot be fixed per row.

Removing an entry stops the app from creating it on new sites. It does not delete
the component or its field on an existing site, because submitted slips may link
to it.

Do not use `fixtures = ["Salary Component"]`: it would re-import all components
on every migrate and overwrite flags someone changed on the site.

## Install

```bash
cd ~/frappe-bench
bench get-app https://github.com/UpGoTech/saral_hrms
bench --site <site> install-app saral_hrms
bench --site <site> clear-cache
```

Repository and app are both `saral_hrms`, so `get-app` works with no extra
arguments. An app name is a Python package name — a hyphen (`saral-hrms`) is not
a valid identifier, so the underscore is required.

Re-running the install is safe: fields and components are created only if missing.

## After install

On the Salary Structure list, **Create Default Structures** asks for the company
and creates `Staff - Monthly - BSIL` and `Workers - Daily - BSIL` when the
company abbreviation is `BSIL`. Both are monthly payroll. Staff assignment
amounts are monthly. Worker assignment amounts are daily rates. Each worker
formula multiplies by `payment_days`.

```python
# 1. build the default structures for a company
frappe.call("saral_hrms.api.create_default_structures",
            company="Your Company")

# 2. load assignments in bulk (values land on the assignment, not the structure)
frappe.call("saral_hrms.api.bulk_set_components", rows=[
    {"employee": "HR-EMP-00001", "from_date": "2026-12-01",
     "salary_structure": "Staff - Monthly - BSIL", "base": 21500,
     "components": {"custom_basic": 13000, "custom_da": 1000,
                    "custom_hra": 5000, "custom_conv": 1600, "custom_pt": 200}},
])

# 3. sanity check the install
frappe.call("saral_hrms.validators.check_setup")
```

## Employee fields

`custom_aadhar_number` ("Aadhar Number") is added to **Employee** with
`insert_after = status`, so it renders in the right-hand column of the Details tab
directly under Status.

It is stored grouped as `#### #### ####` — `1234 5678 9012`. The field accepts
whatever is typed or pasted (digits, spaces, dashes), groups it as you type
(`bind_aadhar_input` keeps the caret in place) and refuses anything that is not 12
digits; `validate_employee` re-groups on save so an import or API write ends up in
the same form.

A second, read-only field `custom_aadhar_number_personal` sits under Marital Status
on the Personal Details tab and shows the same number — Frappe renders a field in
one place only, so showing it twice needs two fields. `validate_employee` copies the
value into the mirror on every save (and accepts an import that fills only the
mirror), while `public/js/employee.js` keeps it in step as the user types.

The Employee **Profile** tab is an HRMS Vue island (`hrms.page.employee-profile`)
whose "Personal details" card prints a fixed row list in the HRMS source — date of
birth, gender, blood group, marital status. To show Aadhar there without forking
HRMS, `public/js/employee.js` clones the "Marital status" row, relabels it, swaps
the icon for `lucide-id-card` and re-inserts it on every re-render (MutationObserver).
Desk mounts islands inside a shadow root (`div.frappe-island` + `attachShadow`), so
the script walks into every shadow root under the field wrapper before looking for
the row; a plain `querySelector` from the form sees nothing there.

It is display only: the value comes from the Employee record, nothing is stored
twice, and if HRMS changes that card's markup the row stops appearing rather than
breaking the page.

## Form layout

One segment, **Earning and Deduction**, holds both grids side by side: a Column
Break splits the section, so Earnings sits left and Deductions (Employee Share)
right, each followed by a running total that the desk script keeps in step with
the rows. A grid that is half a form wide only has room for three columns —
Component, Amount, % of Total — so `abbr`, `depends_on_payment_days` and
`do_not_include_in_total` stay on the row as data without a visible column.
Employer Share keeps its own full-width section below.

New sites get this from `install.py`. An existing site is migrated by
`saral_hrms.patches.v0_2_earning_deduction_layout`, which relabels the section,
deletes the old separate Deductions section, trims the child doctypes to the
three list columns and renumbers the Custom Field `idx` values (Frappe renders
custom fields in `idx` order — `insert_after` only sets `idx` when a field is
first created).

## Notes for upgrades

- Nothing depends on private Frappe/HRMS methods; the feature is a documented
  behaviour of the formula engine (the standard `Salary Structure Assignment`
  exposes `base` the same way).
- The slip guard is the tripwire: if a future version stops exposing custom
  fields to formulas, payroll fails with a clear message instead of paying zero.
- Uninstalling leaves the component fields in place on purpose — they hold live pay data.
- `saral_hrms.patches.v0_7_trim_salary_components` merges `Basic - Monthly` into
  `Basic`, `DA - Monthly` into `Dearness Allowance`, and renames `LH Allowance` to
  `Leading Head Allowance` on existing sites.
