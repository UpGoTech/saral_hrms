// Employee — keep the read-only Aadhar Number on the Personal Details tab in step
// with the one the user edits on the Details tab. The server mirrors it again on
// save (validators.validate_employee), so this is only for what is on screen.

frappe.ui.form.on("Employee", {
	custom_aadhar_number(frm) {
		frm.set_value(
			"custom_aadhar_number_personal",
			frm.doc.custom_aadhar_number || ""
		);
	},

	refresh(frm) {
		if (
			frm.doc.custom_aadhar_number &&
			!frm.doc.custom_aadhar_number_personal
		) {
			frm.set_value(
				"custom_aadhar_number_personal",
				frm.doc.custom_aadhar_number
			);
		}
	},
});
