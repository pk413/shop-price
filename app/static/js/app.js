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
