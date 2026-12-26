# Default salary structures

## Why

The site holds more than one company. Salary Structure names are unique on the
whole site. A name such as `Staff - Monthly` can exist only once. The second
company cannot create that structure.

Payroll needs two structures for each company:

- Staff are paid a monthly amount.
- Workers are paid a daily rate, once a month.

## What

`Create Default Structures` asks for a company. It creates two submitted
structures for that company.

Names include the company abbreviation:

- `Staff - Monthly - BSIL`
- `Workers - Daily - BSIL`

A second company with abbreviation `ACME` gets `Staff - Monthly - ACME` and
`Workers - Daily - ACME`.

Both structures use payroll frequency Monthly. The worker is paid once a month.
The daily rate is multiplied by payment days.

### Staff earnings

Basic, Dearness Allowance, House Rent Allowance, Conveyance Allowance, Medical
Allowance, Other Allowance, Education Allowance, Variable Pay.

Staff assignment amounts are monthly.

### Worker earnings

Basic, Dearness Allowance, House Rent Allowance, Conveyance Allowance, Medical
Allowance, Heat Allowance, Attendance Allowance, Washing Allowance, Leading Head
Allowance, CNC Allowance, Seniority Allowance, Other Allowance, Setter Allowance.

Worker assignment amounts are daily rates.

### Deductions and employer heads

Both structures keep these deductions: Provident Fund, Employee State Insurance,
Professional Tax, Income Tax.

Both structures keep these employer heads: Employer PF, Employer EPS, Employer
EDLI, Employer PF Admin, Employer ESIC, Employer Gratuity, Employer Bonus.

Worker deduction and employer amounts are daily rates.

## How

1. Open the Salary Structure list.
2. Open Menu, then Create Default Structures.
3. Select the company.
4. Create.

The same action runs from:

```python
frappe.call("saral_hrms.api.create_default_structures", company="Your Company")
```

If the two structures already exist for that company, the action reports
`exists` and creates nothing.

If this company already has the old names `Staff - Monthly` or
`Workers - Daily`, the action renames them to include the abbreviation.

Staff formulas prorate a monthly amount by payment days, except Education
Allowance, Variable Pay, and Employee State Insurance. Those keep the current
monthly rule.

Worker formulas multiply the assignment daily rate by `payment_days`.

Heads that the worker structure uses have `depends_on_payment_days` set to 0.
HRMS copies that flag from the Salary Component. A formula that already
multiplies by `payment_days` must not apply the day count a second time.

The employer rows on the slip come from the assignment. For a worker structure
the slip pays daily rate times payment days.

## Out of scope

This change does not assign employees to a structure. It does not load
assignment amounts.

## Progress

- Spec written.
- Structure names include the company abbreviation.
- Create Default Structures renames the old names on a company that already has them.
- Tests cover create, rename, staff pay, worker pay, and staff ESI.
