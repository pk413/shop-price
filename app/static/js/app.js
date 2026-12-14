if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  });
}

function updateOnlineStatus() {
  const banner = document.getElementById("offline-banner");
  if (!banner) return;
  if (navigator.onLine) {
    banner.classList.remove("visible");
  } else {
    banner.classList.add("visible");
  }
}

window.addEventListener("online", updateOnlineStatus);
window.addEventListener("offline", updateOnlineStatus);
window.addEventListener("DOMContentLoaded", updateOnlineStatus);

// Admin Packaging Toggle & Bidirectional Pricing Auto-Calculation (CSP-safe, Issue #74)
document.addEventListener("DOMContentLoaded", () => {
  const bulkFormat = document.getElementById("bulk_format");
  const prodClass = document.getElementById("product_classification");
  const bulkPrice = document.getElementById("vendor_bulk_price");
  const pkgQty = document.getElementById("quantity_per_bulk");
  const numSheets = document.getElementById("num_sheets");
  const itemsPerSheet = document.getElementById("items_per_sheet");
  const marginInput = document.getElementById("margin_percent");
  const sellingInput = document.getElementById("selling_price_per_unit");

  if (!bulkFormat) return;

  const getCost = () => {
    const bulk = parseFloat(bulkPrice?.value || "0");
    const fmt = bulkFormat.value;
    const isMulti = fmt === "sheets" || fmt === "box";
    let qty = 0;
    if (isMulti) {
      const sheets = parseFloat(numSheets?.value || "0");
      const perSheet = parseFloat(itemsPerSheet?.value || "0");
      qty = sheets * perSheet;
      const hint = document.getElementById("total_pieces_hint");
      if (hint) hint.textContent = "Total pieces: " + (qty > 0 ? qty : 0);
    } else {
      qty = parseFloat(pkgQty?.value || "0");
    }
    return qty > 0 ? Math.round((bulk / qty) * 100) / 100 : 0;
  };

  const recalcSelling = () => {
    const mode = document.getElementById("price_mode");
    if (mode) mode.value = "margin";
    const cost = getCost();
    const margin = parseFloat(marginInput?.value || "0");
    if (cost > 0 && sellingInput) {
      sellingInput.value = (cost * (1 + margin / 100)).toFixed(2);
    }
  };

  const recalcFromCost = () => {
    const cost = getCost();
    const display = document.getElementById("unit_cost_display");
    if (display) display.value = cost > 0 ? cost.toFixed(2) : "";
    recalcSelling();
  };

  const recalcMargin = () => {
    const mode = document.getElementById("price_mode");
    if (mode) mode.value = "selling";
    const cost = getCost();
    const selling = parseFloat(sellingInput?.value || "0");
    if (cost > 0 && marginInput) {
      marginInput.value = (((selling - cost) / cost) * 100).toFixed(2);
    }
  };

  const togglePackagingFields = () => {
    const fmt = bulkFormat.value;
    const isMulti = fmt === "sheets" || fmt === "box";
    const pkgWrap = document.getElementById("pkg_qty_wrap");
    const sheetNumWrap = document.getElementById("sheet_num_wrap");
    const sheetItemsWrap = document.getElementById("sheet_items_wrap");
    if (pkgWrap) pkgWrap.style.display = isMulti ? "none" : "block";
    if (sheetNumWrap) sheetNumWrap.style.display = isMulti ? "block" : "none";
    if (sheetItemsWrap) sheetItemsWrap.style.display = isMulti ? "block" : "none";
    if (pkgQty) pkgQty.disabled = isMulti;
    if (numSheets) numSheets.disabled = !isMulti;
    if (itemsPerSheet) itemsPerSheet.disabled = !isMulti;
    const numLabel = document.getElementById("num_sheets_label");
    const itemsLabel = document.getElementById("items_per_sheet_label");
    if (fmt === "box") {
      if (numLabel) numLabel.textContent = "Number of Boxes Purchased *";
      if (itemsLabel) itemsLabel.textContent = "Items per Box *";
    } else {
      if (numLabel) numLabel.textContent = "Number of Sheets Purchased *";
      if (itemsLabel) itemsLabel.textContent = "Items per Sheet *";
    }
    recalcFromCost();
  };

  bulkFormat.addEventListener("change", togglePackagingFields);
  if (prodClass) {
    prodClass.addEventListener("change", () => {
      const unitEl = document.getElementById("unit_type");
      if (unitEl) unitEl.value = prodClass.value === "individual" ? "pcs" : "kg";
    });
  }
  bulkPrice?.addEventListener("input", recalcFromCost);
  pkgQty?.addEventListener("input", recalcFromCost);
  numSheets?.addEventListener("input", recalcFromCost);
  itemsPerSheet?.addEventListener("input", recalcFromCost);
  marginInput?.addEventListener("input", recalcSelling);
  sellingInput?.addEventListener("input", recalcMargin);
});
