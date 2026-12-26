// Salary Structure list — create the two default structures for a company.
//
// HRMS already adds Bulk Salary Structure Assignment on this list. Keep that
// onload and add Create Default Structures beside it.

frappe.listview_settings["Salary Structure"] = frappe.listview_settings["Salary Structure"] || {};

const previous_onload = frappe.listview_settings["Salary Structure"].onload;

frappe.listview_settings["Salary Structure"].onload = function (listview) {
	if (previous_onload) previous_onload(listview);

	listview.page.add_inner_button(__("Create Default Structures"), () => {
		frappe.prompt(
			[
				{
					fieldname: "company",
					fieldtype: "Link",
					options: "Company",
					label: __("Company"),
					reqd: 1,
					default: frappe.defaults.get_user_default("Company"),
				},
			],
			(values) => {
				frappe.call({
					method: "saral_hrms.api.create_default_structures",
					args: { company: values.company },
					freeze: true,
					callback(r) {
						const rows = r.message || [];
						const lines = rows.map(
							(row) => `${row.structure}: ${__(row.action)}`
						);
						frappe.msgprint(lines.join("<br>") || __("No structures created"));
						listview.refresh();
					},
				});
			},
			__("Create Default Structures"),
			__("Create")
		);
	});
};
