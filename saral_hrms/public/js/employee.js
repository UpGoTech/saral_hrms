// Employee — Aadhar Number.
//
// Two jobs, both about the same number:
//
// 1. The field under Status on the Details tab is the one people type. The copy on
//    the Personal Details tab is read-only and follows it here and on save
//    (validators.validate_employee does the server side).
//
// 2. The Profile tab is an HRMS Vue island, and desk mounts islands inside a shadow
//    root (div.frappe-island + attachShadow) — the card's rows are invisible to a
//    plain querySelector from the form. The island also paints a fixed row list
//    (date of birth, gender, blood group, marital status) with no hook for extra
//    fields, so the row is added here: clone the "Marital status" row, relabel it,
//    swap in the id-card icon, and put it back whenever Vue re-renders.
//
// Nothing is stored twice: the value comes from the Employee record. If HRMS
// changes that card's markup the row stops appearing, but nothing throws.

const PROFILE_FIELD = "employee_profile";
const AADHAR_ROW_ATTR = "data-saral-aadhar";
const MARITAL_LABEL = "Marital status";
const ICON_CLASS = "lucide-id-card size-4 shrink-0 text-ink-gray-5";
const MAX_DEPTH = 4;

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

function profile_wrapper(frm) {
	const field = frm.fields_dict && frm.fields_dict[PROFILE_FIELD];
	if (!field) return null;
	const wrapper = field.$wrapper;
	const el = wrapper && wrapper.length ? wrapper[0] : wrapper;
	return el && el.querySelectorAll ? el : null;
}

// the form element, then every shadow root nested inside it
function island_roots(el) {
	const roots = [];
	const walk = (node, depth) => {
		if (!node || depth > MAX_DEPTH) return;
		roots.push(node);
		for (const child of node.querySelectorAll("*")) {
			if (child.shadowRoot) walk(child.shadowRoot, depth + 1);
		}
	};
	walk(el, 0);
	return roots;
}

function is_marital_label(span) {
	const text = (span.textContent || "").trim();
	return text === MARITAL_LABEL || text === __(MARITAL_LABEL);
}

// the PropertyRow whose label reads "Marital status": span → label column → row
function marital_row(root) {
	for (const span of root.querySelectorAll("span.truncate")) {
		if (!is_marital_label(span)) continue;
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

function make_row(anchor) {
	const row = anchor.cloneNode(true);
	row.setAttribute(AADHAR_ROW_ATTR, "1");
	const icon = row.querySelector("span.size-4");
	if (icon) icon.className = ICON_CLASS;
	const label = row.querySelector("span.truncate");
	if (label) label.textContent = __("Aadhar Number");
	return row;
}

function inject_profile_row(frm) {
	const wrapper = profile_wrapper(frm);
	if (!wrapper) return false;

	for (const root of island_roots(wrapper)) {
		const anchor = marital_row(root);
		if (!anchor) continue;

		let row = root.querySelector(`[${AADHAR_ROW_ATTR}]`);
		if (!row) {
			row = make_row(anchor);
			anchor.after(row);
		} else if (row.previousElementSibling !== anchor) {
			anchor.after(row);
		}
		set_row_value(row, aadhar_text(frm));
		observe_root(root, frm);
		return true;
	}
	return false;
}

const OBSERVED = new WeakSet();

function observe_root(root, frm) {
	if (OBSERVED.has(root)) return;
	OBSERVED.add(root);

	let queued = false;
	new MutationObserver(() => {
		if (queued) return;
		queued = true;
		// let Vue finish patching this frame before looking again
		setTimeout(() => {
			queued = false;
			inject_profile_row(frm);
		}, 50);
	}).observe(root, { childList: true, subtree: true });
}

function watch_profile(frm) {
	const wrapper = profile_wrapper(frm);
	if (!wrapper) return;

	inject_profile_row(frm);
	// the island mounts into its shadow host after the form paints, and mounts
	// again when the Profile tab is re-entered: watch the field wrapper for that
	observe_root(wrapper, frm);

	// and poll briefly, in case the island's bundle is still downloading
	let tries = 0;
	const timer = setInterval(() => {
		tries += 1;
		if (inject_profile_row(frm) || tries > 20) clearInterval(timer);
	}, 300);
}
