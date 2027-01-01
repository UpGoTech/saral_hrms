# Statutory deductions: PF, ESI, PT, LWF

## Why

The default structures have deduction rows, but every amount is typed by hand
on the assignment. Nothing is calculated. PF needs a category per employee.
The PF wage ceiling changed on 17-Sep-2026 (15,000 to 25,000). The ESI slab may
change next. A rate change must not need a code change.

## What

Each salary slip calculates these heads from a settings page:

| Head | Side | Rule |
|---|---|---|
| Provident Fund | Employee | 12% of PF wage |
| Employer PF | Employer | Employee PF amount, less Employer EPS |
| Employer EPS | Employer | 8.33% of Basic + DA, capped at the wage ceiling |
| Employer EDLI | Employer | 0.5% of PF wage |
| Employer PF Admin | Employer | 0.5% of PF wage |
| Employee State Insurance | Employee | 0.75% of Basic + DA, rounded up |
| Employer ESIC | Employer | 3.25% of Basic + DA, rounded up |
| Professional Tax | Employee | Maharashtra slab by gender and gross. February has its own amount |
| Labour Welfare Fund | Employee | Maharashtra slab by gross, in the months set on the slab (June, December) |
| Employer Labour Welfare Fund | Employer | Same slab, employer amount |
| Employer Bonus | Employer | Staff: fixed monthly amount (3,900) when Bonus Applicable is Yes. Worker: 20% of Basic + DA, Yes unless set to No |
| Employer Gratuity | Employer | Basic + DA / 312 x 15, every slip |

Bonus and Gratuity are employer costs for CTC. They do not change net pay.
`Bonus Applicable` on the assignment is Yes, No or blank. Blank means Yes for a
worker (daily-rate) structure and No for a staff structure.

### PF category

The Salary Structure Assignment has a field `PF Category`:

- **No PF**: no PF rows on the slip.
- **Limited PF**: PF wage is Basic + DA, capped at the wage ceiling.
- **Full PF**: PF wage is the full Basic + DA.

Basic + DA are the amounts on the slip, so unpaid days and daily-rate workers
are already included.

EPS is always capped at the wage ceiling. With Full PF the rest of the 12% goes
to Employer PF.

### ESI

The assignment has a checkbox `ESI Applicable`. ESI applies only when it is
checked and Basic + DA is not above the ESI wage threshold (21,000 today).

### Settings

`Statutory Settings` is a single page with four tables. Every row has an
`Effective From` date. A slip uses the rows with the latest effective date on
or before the slip end date. To change a rate, add new rows with the new date.
Old slips keep the old rates.

- **PF Rates**: wage ceiling, employee, EPS, EDLI and admin rates.
- **ESI Rates**: wage threshold, employee and employer rates.
- **PT Slabs**: gender (blank is both), from, to (0 is no limit), monthly and February amount.
- **Bonus Rates**: staff monthly amount, worker % of Basic + DA.
- **Gratuity Rates**: divisor (312) and days (15).
- **LWF Slabs**: month, from, to (0 is no limit), employee and employer amount.

For a slab table, all rows with the same effective date form one slab set.

Seed data:

- PF ceiling 15,000 from 01-Sep-2014, and 25,000 from 17-Sep-2026.
- ESI 0.75% / 3.25%, threshold 21,000.
- Maharashtra PT slabs.
- Maharashtra LWF, June and December. From 18-Mar-2024 (Act 25 of 2024) it is
  flat: employee 25, employer 75, whatever the wage. The earlier slabs
  (up to 3,000: 6 and 18; above: 12 and 36) stay for older slips.

### Structure and assignment

Structures are created only by `Create Default Structures`, not by company creation.

The default structures keep the statutory rows, so they show in the structure.
The formula is `0`: the amount is set when the slip is calculated. Salary
Structure formulas cannot read the settings page, so a Salary Slip extension
class sets the amounts.

The assignment no longer shows PF, ESI, PT and the employer statutory heads.
Typing them has no effect. Income Tax, Gratuity and Bonus stay as they are.

## How

- New DocTypes: `Statutory Settings` and four child tables.
- `saral_hrms/statutory.py` holds the rules. It has no database writes.
- `extend_doctype_class` adds a mixin to Salary Slip. It replaces
  `apply_regional_deductions` and `apply_regional_employer_contributions`.
- Custom fields `custom_pf_category` and `custom_esi_applicable` on the assignment.
- A patch adds the fields, the components and the seed rows.

### Menu

`Statutory Settings` is in the Payroll sidebar (Desk > Payroll), under Setup, below
Salary Structure. It is a site-wide sidebar layer, added by a patch and again after
every migrate.

## Limits

- ESI "contribution period" rule is not modelled. An employee who crosses the
  threshold during a period stays covered until the period ends. Clear
  `ESI Applicable` by hand when that applies.
- The rate set is chosen by the slip end date. A change dated 17-Sep applies to
  the whole September slip.
- One state (Maharashtra) for PT and LWF.
- Existing assignments get `No PF`. Set the category on each one.

## Progress

- Statutory Settings added to the Payroll sidebar.

- Structures come only from the button. Bonus and Gratuity are calculated from settings.

- LWF set to the flat 25 / 75 rates. Structures are created with a new company.

- Spec written.
- Settings DocTypes, seed rows, PF Category and ESI Applicable fields, Labour Welfare Fund components.
- Rules in `statutory.py`, applied by a Salary Slip extension.
- Default structures carry the statutory rows with formula `0`.
- Tests: rule tests in `test_statutory.py`, slip tests in `test_default_structures.py`.
- The two create/rename structure tests fail on a site whose structures already have assignments (tmpHRMS). They do not touch this change.
