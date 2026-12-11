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

// Admin Product & Vendor Autocomplete + Auto-fill + Conditional Image Prompt (Issue #42 / #67)
document.addEventListener("DOMContentLoaded", () => {
  const prodInput = document.getElementById("product_name");
  const prodDropdown = document.getElementById("product-dropdown");
  const vendorInput = document.getElementById("vendor_name");
  const vendorDropdown = document.getElementById("vendor-dropdown");
  const imgInput = document.getElementById("product_image");
  const imgHint = document.getElementById("image-required-hint");

  if (!prodInput || !prodDropdown) return;

  const productCache = new Map();
  let productRequestVersion = 0;

  const applyProductAutofill = (item) => {
    const setVal = (id, val) => {
      const el = document.getElementById(id);
      if (el && val !== undefined && val !== null && val !== "") {
        el.value = val;
      }
    };
    setVal("category_id", item.category_id);
    setVal("unit_type", item.unit_type);
    setVal("vendor_name", item.vendor_name);
    setVal("bulk_format", item.bulk_format);
    if (typeof togglePackagingFields === "function") {
      togglePackagingFields();
    }
    setVal("quantity_per_bulk", item.quantity_per_bulk);
    setVal("margin_percent", item.margin_percent);

    if (imgInput && imgHint) {
      const needsImage = !item.has_image;
      imgInput.required = needsImage;
      imgHint.style.display = needsImage ? "block" : "none";
    }
  };

  const renderDropdown = (dropdown, items, onSelect) => {
    dropdown.innerHTML = "";
    if (!items.length) {
      dropdown.style.display = "none";
      return;
    }
    for (const label of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = label;
      btn.style.cssText =
        "display:block;width:100%;text-align:left;padding:12px 14px;min-height:44px;" +
        "border:none;border-bottom:1px solid #eee;background:#fff;color:#111;cursor:pointer;font-size:16px;";
      btn.addEventListener("mousedown", (e) => {
        e.preventDefault();
        onSelect(label);
        dropdown.style.display = "none";
      });
      dropdown.appendChild(btn);
    }
    dropdown.style.display = "block";
  };

  const loadProductSuggestions = async (q, version) => {
    try {
      const res = await fetch(`/admin/suggestions/products?q=${encodeURIComponent(q)}`);
      if (!res.ok) return [];
      const data = await res.json();
      if (version !== productRequestVersion) return [];
      const products = data.products || [];
      for (const item of products) {
        productCache.set(item.name.toLowerCase(), item);
      }
      return products;
    } catch (_) {
      return [];
    }
  };

  // Preload the cache without opening the dropdown.
  loadProductSuggestions("", productRequestVersion);

  const handleProductInput = async () => {
    const version = ++productRequestVersion;
    const q = prodInput.value.trim();
    const key = q.toLowerCase();
    const cached = productCache.get(key);
    if (cached) {
      applyProductAutofill(cached);
      prodDropdown.style.display = "none";
      return;
    }
    if (imgInput && imgHint) {
      imgInput.required = false;
      imgHint.style.display = "none";
    }
    if (!q) {
      prodDropdown.style.display = "none";
      return;
    }
    const products = await loadProductSuggestions(q, version);
    if (version !== productRequestVersion) return;

    const exactMatch = productCache.get(key);
    if (exactMatch) {
      applyProductAutofill(exactMatch);
      prodDropdown.style.display = "none";
      return;
    }
    renderDropdown(
      prodDropdown,
      products.map((p) => p.name),
      (selectedName) => {
        ++productRequestVersion;
        prodInput.value = selectedName;
        const item = productCache.get(selectedName.toLowerCase());
        if (item) applyProductAutofill(item);
      }
    );
  };

  prodInput.addEventListener("input", handleProductInput);
  prodInput.addEventListener("blur", () => {
    const version = ++productRequestVersion;
    setTimeout(() => {
      if (version === productRequestVersion) prodDropdown.style.display = "none";
    }, 150);
  });

  if (vendorInput && vendorDropdown) {
    vendorInput.addEventListener("input", async () => {
      const q = vendorInput.value.trim();
      if (q.length < 3) {
        vendorDropdown.style.display = "none";
        return;
      }
      try {
        const res = await fetch(`/admin/suggestions/vendors?q=${encodeURIComponent(q)}`);
        if (!res.ok) return;
        const data = await res.json();
        renderDropdown(vendorDropdown, data.vendors || [], (selectedVendor) => {
          vendorInput.value = selectedVendor;
        });
      } catch (_) {
        // Ignore network errors during autocomplete
      }
    });
    vendorInput.addEventListener("blur", () => {
      setTimeout(() => {
        vendorDropdown.style.display = "none";
      }, 150);
    });
  }
});

// Admin Packaging Toggle & Bidirectional Pricing Auto-Calculation (CSP-safe)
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

  window.togglePackagingFields = () => {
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

  bulkFormat.addEventListener("change", window.togglePackagingFields);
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
