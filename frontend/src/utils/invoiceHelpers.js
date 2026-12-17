export const BUCKET_OPTIONS = [
  { id: "labor", label: "Labor" },
  { id: "material", label: "Materials" },
  { id: "misc", label: "Miscellaneous" },
  { id: "services", label: "Services" },
];

export const META_LEFT_DEFS = [
  { key: "po_number", label: "PO #", coreLowChecked: true },
];

export const META_RIGHT_DEFS = [
  { key: "job_service_date", label: "JOB DATE", coreLowChecked: true },
  { key: "invoice_date", label: "INVOICE DATE", coreLowChecked: true },
  { key: "invoice_number", label: "INVOICE #", coreLowChecked: true },
  { key: "work_order_number", label: "WORK ORDER #", coreLowChecked: true },
];

export function money(val) {
  if (val === null || val === undefined || val === "") return "—";
  return `$${Number(val).toFixed(2)}`;
}

export function formatHoursMinutes(decimalHours) {
  const hNum = Number(decimalHours || 0);
  if (Number.isNaN(hNum) || hNum < 0) return "0 hour(s) 0 minute(s)";
  const totalMinutes = Math.round(hNum * 60);
  const hrs = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  return `${hrs} hour(s) ${mins} minute(s)`;
}

export function statusClass(sopStatus) {
  if (!sopStatus) return "neutral";
  if (sopStatus === "Submitted") return "success";
  if (sopStatus === "Pending - already done") return "info";
  if (sopStatus.startsWith("Pending") || sopStatus === "Manual verification required") return "warning";
  return "danger";
}

export async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) {
    const error = new Error(data.detail || "Request failed");
    error.status = res.status;
    throw error;
  }
  return data;
}

export function getUnifiedRows(extracted) {
  if (!extracted) return [];
  const rows = [];
  let order = 0;
  (extracted.labor_entries || []).forEach((item, idx) =>
    rows.push({ bucket: "labor", idx, item, qtyKey: "hours", order: order++ })
  );
  (extracted.material_entries || []).forEach((item, idx) =>
    rows.push({ bucket: "material", idx, item, qtyKey: "quantity", order: order++ })
  );
  (extracted.misc_entries || []).forEach((item, idx) =>
    rows.push({ bucket: "misc", idx, item, qtyKey: "quantity", order: order++ })
  );
  (extracted.services_entries || []).forEach((item, idx) =>
    rows.push({ bucket: "services", idx, item, qtyKey: "quantity", order: order++ })
  );
  rows.sort((left, right) => {
    const leftBox = left.item.bbox;
    const rightBox = right.item.bbox;
    if (!leftBox && !rightBox) return left.order - right.order;
    if (!leftBox) return 1;
    if (!rightBox) return -1;
    return (
      (leftBox.page ?? 1) - (rightBox.page ?? 1) ||
      leftBox.y0 - rightBox.y0 ||
      leftBox.x0 - rightBox.x0 ||
      left.order - right.order
    );
  });
  return rows.map(({ order: _order, ...row }) => row);
}
