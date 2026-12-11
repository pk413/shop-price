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

// Admin Product & Vendor Autocomplete + Auto-fill + Conditional Image Prompt (Issue #42)
document.addEventListener("DOMContentLoaded", () => {
  const prodInput = document.getElementById("product_name");
  const prodList = document.getElementById("product-suggestions");
  const vendorInput = document.getElementById("vendor_name");
  const vendorList = document.getElementById("vendor-suggestions");
  const imgInput = document.getElementById("product_image");
  const imgHint = document.getElementById("image-required-hint");

  if (!prodInput || !prodList) return;

  const productCache = new Map();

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

  const loadProductSuggestions = async (q = "") => {
    try {
      const res = await fetch(`/admin/suggestions/products?q=${encodeURIComponent(q)}`);
      if (!res.ok) return;
      const data = await res.json();
      prodList.innerHTML = "";
      for (const item of data.products || []) {
        productCache.set(item.name.toLowerCase(), item);
        const opt = document.createElement("option");
        opt.value = item.name;
        prodList.appendChild(opt);
      }
    } catch (_) {
      // Ignore network errors during autocomplete
    }
  };

  // Preload all existing products on page load
  loadProductSuggestions("");

  const handleProductInput = async () => {
    const q = prodInput.value.trim();
    const key = q.toLowerCase();
    if (productCache.has(key)) {
      applyProductAutofill(productCache.get(key));
      return;
    }
    if (imgInput && imgHint) {
      imgInput.required = false;
      imgHint.style.display = "none";
    }
    if (!q) return;
    await loadProductSuggestions(q);
    if (productCache.has(key)) {
      applyProductAutofill(productCache.get(key));
    }
  };

  prodInput.addEventListener("input", handleProductInput);
  prodInput.addEventListener("change", handleProductInput);

  if (vendorInput && vendorList) {
    vendorInput.addEventListener("input", async () => {
      const q = vendorInput.value.trim();
      if (q.length < 3) {
        vendorList.innerHTML = "";
        return;
      }
      try {
        const res = await fetch(`/admin/suggestions/vendors?q=${encodeURIComponent(q)}`);
        if (!res.ok) return;
        const data = await res.json();
        vendorList.innerHTML = "";
        for (const v of data.vendors || []) {
          const opt = document.createElement("option");
          opt.value = v;
          vendorList.appendChild(opt);
        }
      } catch (_) {
        // Ignore network errors during autocomplete
      }
    });
  }
});
