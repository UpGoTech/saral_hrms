// Salary Structure Assignment — the three salary grids.
//
// Picking a Salary Structure fills Earnings / Deductions / Employer Share with
// that structure's components and keeps any amount already typed against the
// same component. % of Total is recalculated as amounts change; the server
// recomputes it on save, so the stored value never depends on this file.

const GRIDS = {
	custom_earnings: ["Salary Assignment Earning", "earnings"],
	custom_deductions: ["Salary Assignment Deduction", "deductions"],
	custom_employer_share: ["Salary Assignment Employer", "employer_contributions"],
};

frappe.ui.form.on("Salary Structure Assignment", {
	refresh(frm) {
		recalc_percent(frm);
	},

	salary_structure(frm) {
		if (frm.doc.salary_structure) build_grids(frm);
	},
});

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

["Salary Assignment Earning", "Salary Assignment Deduction", "Salary Assignment Employer"].forEach(
	(doctype) => {
		frappe.ui.form.on(doctype, {
			amount(frm) {
				recalc_percent(frm);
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
			},
		});
	}
);
