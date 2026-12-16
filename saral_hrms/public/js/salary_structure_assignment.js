// Salary Structure Assignment — the three salary grids.
//
// Picking a Salary Structure fills Earnings / Deductions / Employer Share with
// that structure's components and keeps any amount already typed against the
// same component. % of Total is recalculated as amounts change, and a running
// total is written under the Earnings and the Deductions grid; the server
// recomputes both on save, so nothing here is authoritative.

const GRIDS = {
	custom_earnings: ["Salary Assignment Earning", "earnings"],
	custom_deductions: ["Salary Assignment Deduction", "deductions"],
	custom_employer_share: ["Salary Assignment Employer", "employer_contributions"],
};

// grid field -> the HTML field that carries its total
const TOTALS = {
	custom_earnings: { field: "custom_earnings_total", label: __("Total Earnings") },
	custom_deductions: { field: "custom_deductions_total", label: __("Total Deductions") },
};

const TOTAL_CSS = `
.sarl-grid-total {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 9px 12px;
	margin-bottom: 16px;
	border: 1px solid var(--border-color, #d1d8dd);
	border-radius: 8px;
	background: var(--control-bg, #f4f5f6);
	font-size: var(--text-sm, 12px);
	font-weight: 600;
	color: var(--text-color, #1f272e);
}
.sarl-grid-total .sarl-amt {
	font-variant-numeric: tabular-nums;
	letter-spacing: 0.01em;
}
.sarl-grid-total .sarl-count {
	font-weight: 400;
	color: var(--text-muted, #687178);
	margin-left: 6px;
}
`;

frappe.ui.form.on("Salary Structure Assignment", {
	refresh(frm) {
		inject_css();
		recalc_percent(frm);
		render_totals(frm);
		bind_grid_totals(frm);
	},

	salary_structure(frm) {
		if (frm.doc.salary_structure) build_grids(frm);
	},
});

function inject_css() {
	if (document.getElementById("sarl-grid-total-css")) return;
	const style = document.createElement("style");
	style.id = "sarl-grid-total-css";
	style.textContent = TOTAL_CSS;
	document.head.appendChild(style);
}

function build_grids(frm) {
	frappe.db
		.get_doc("Salary Structure", frm.doc.salary_structure)
		.then((structure) => {
			Object.entries(GRIDS).forEach(([table, [_doctype, source]]) => {
				const typed = {};
				(frm.doc[table] || []).forEach((row) => {
					typed[row.salary_component] = row.amount;
				});

				frm.clear_table(table);
				(structure[source] || []).forEach((src) => {
					frm.add_child(table, {
						salary_component: src.salary_component,
						abbr: src.abbr,
						amount:
							typed[src.salary_component] !== undefined
								? typed[src.salary_component]
								: src.amount || 0,
						depends_on_payment_days: src.depends_on_payment_days,
					});
				});
				frm.refresh_field(table);
			});
			recalc_percent(frm);
			render_totals(frm);
		});
}

function recalc_percent(frm) {
	const rows = frm.doc.custom_earnings || [];
	const total = rows.reduce(
		(sum, row) => sum + (row.do_not_include_in_total ? 0 : flt(row.amount)),
		0
	);

	Object.keys(GRIDS).forEach((table) => {
		(frm.doc[table] || []).forEach((row) => {
			row.percent_of_total = total ? (flt(row.amount) / total) * 100 : 0;
		});
		frm.refresh_field(table);
	});
}

// ---------------------------------------------------------------- totals

function render_totals(frm) {
	Object.entries(TOTALS).forEach(([table, { field, label }]) => {
		const wrapper = frm.fields_dict[field] && frm.fields_dict[field].$wrapper;
		if (!wrapper) return;

		const rows = frm.doc[table] || [];
		const total = rows.reduce(
			(sum, row) => sum + (row.do_not_include_in_total ? 0 : flt(row.amount)),
			0
		);
		const currency = frm.doc.currency || frappe.boot.sysdefaults.currency;

		wrapper.html(`
			<div class="sarl-grid-total">
				<span>${label}<span class="sarl-count">(${rows.length})</span></span>
				<span class="sarl-amt">${format_currency(total, currency)}</span>
			</div>
		`);
	});
}

// Rows can also be removed from the grid's toolbar, which fires no field event:
// recompute on any click inside the grid, after Frappe has finished redrawing it.
function bind_grid_totals(frm) {
	Object.keys(TOTALS).forEach((table) => {
		const grid = frm.fields_dict[table] && frm.fields_dict[table].grid;
		if (!grid || grid.__sarl_totals_bound) return;
		grid.__sarl_totals_bound = true;
		grid.wrapper.on("click", () => {
			setTimeout(() => {
				recalc_percent(frm);
				render_totals(frm);
			}, 100);
		});
	});
}

["Salary Assignment Earning", "Salary Assignment Deduction", "Salary Assignment Employer"].forEach(
	(doctype) => {
		frappe.ui.form.on(doctype, {
			amount(frm) {
				recalc_percent(frm);
				render_totals(frm);
			},
			salary_component(frm, cdt, cdn) {
				const row = locals[cdt][cdn];
				if (!row.salary_component) return;
				frappe.db
					.get_value("Salary Component", row.salary_component, [
						"salary_component_abbr",
						"depends_on_payment_days",
					])
					.then(({ message }) => {
						if (!message) return;
						frappe.model.set_value(cdt, cdn, "abbr", message.salary_component_abbr);
						frappe.model.set_value(
							cdt,
							cdn,
							"depends_on_payment_days",
							message.depends_on_payment_days
						);
					});
			},
			do_not_include_in_total(frm) {
				recalc_percent(frm);
				render_totals(frm);
			},
		});
	}
);
