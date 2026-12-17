// Employee — Aadhar Number.
//
// Two jobs, both about the same number:
//
// 1. The field under Status on the Details tab is the one people type. The copy on
//    the Personal Details tab is read-only and follows it here and on save
//    (validators.validate_employee does the server side).
//
// 2. The employee Profile tab is an HRMS Vue island (`hrms.page.employee-profile`).
//    Its "Personal details" card prints a fixed row list — date of birth, gender,
//    blood group, marital status — so the only way to show Aadhar there from a
//    custom app is to add the row ourselves: clone the "Marital status" row, give
//    it the id-card icon and the value, and put it back whenever Vue re-renders.
//    If HRMS changes that card's markup, inject_profile_row stops matching and the
//    row simply does not appear — it never throws or disturbs the form.

const PROFILE_FIELD = "employee_profile";
const AADHAR_ROW_ATTR = "data-saral-aadhar";
const MARITAL_LABEL = "Marital status";
const ICON_CLASS = "lucide-id-card size-4 shrink-0 text-ink-gray-5";

frappe.ui.form.on("Employee", {
	custom_aadhar_number(frm) {
		frm.set_value(
			"custom_aadhar_number_personal",
			frm.doc.custom_aadhar_number || ""
		);
		inject_profile_row(frm);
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
		watch_profile(frm);
	},
});

// ---------------------------------------------------------------- profile row

function aadhar_text(frm) {
	return (frm.doc.custom_aadhar_number || "").trim() || "-";
}

function profile_root(frm) {
	const field = frm.fields_dict && frm.fields_dict[PROFILE_FIELD];
	const wrapper = field && field.$wrapper;
	const root = wrapper && wrapper.length ? wrapper[0] : wrapper;
	return root && root.querySelector ? root : null;
}

// the PropertyRow whose label reads "Marital status": span → label column → row
function marital_row(root) {
	for (const span of root.querySelectorAll("span.truncate")) {
		if ((span.textContent || "").trim() !== __(MARITAL_LABEL)) continue;
		const column = span.parentElement;
		const row = column && column.parentElement;
		if (row && row.children.length >= 2 && row.children[1].className.includes("flex-1")) {
			return row;
		}
	}
	return null;
}

function set_row_value(row, value) {
	const cell = row.children[1];
	if (!cell) return;
	if (cell.textContent !== value) cell.textContent = value;
}

function inject_profile_row(frm) {
	const root = profile_root(frm);
	if (!root) return;

	const anchor = marital_row(root);
	if (!anchor) return;

	let row = root.querySelector(`[${AADHAR_ROW_ATTR}]`);
	if (!row) {
		row = anchor.cloneNode(true);
		row.setAttribute(AADHAR_ROW_ATTR, "1");
		const icon = row.querySelector("span.size-4");
		if (icon) icon.className = ICON_CLASS;
		const label = row.querySelector("span.truncate");
		if (label) label.textContent = __("Aadhar Number");
		anchor.after(row);
	} else if (row.previousElementSibling !== anchor) {
		anchor.after(row);
	}

	set_row_value(row, aadhar_text(frm));
}

function watch_profile(frm) {
	const root = profile_root(frm);
	if (!root) {
		// the island is fetched after the form renders
		setTimeout(() => watch_profile(frm), 300);
		return;
	}

	inject_profile_row(frm);

	if (root.__saral_aadhar_watch) return;
	root.__saral_aadhar_watch = true;

	let queued = false;
	new MutationObserver(() => {
		if (queued) return;
		queued = true;
		// Vue is done patching by the next frame
		setTimeout(() => {
			queued = false;
			inject_profile_row(frm);
		}, 50);
	}).observe(root, { childList: true, subtree: true });
}
