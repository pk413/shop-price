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

// Admin Product & Vendor Autocomplete + Auto-fill + Conditional Image Prompt (Issue #42)
document.addEventListener("DOMContentLoaded", () => {
  const prodInput = document.getElementById("product_name");
  const prodDropdown = document.getElementById("product-dropdown");
  const vendorInput = document.getElementById("vendor_name");
  const vendorDropdown = document.getElementById("vendor-dropdown");
  const imgInput = document.getElementById("product_image");
  const imgHint = document.getElementById("image-required-hint");

  if (!prodInput || !prodDropdown) return;

  const productCache = new Map();
  let vendorCache = [];

  // Seed instantly from embedded JSON (no latency, works with existing DB records)
  const seedEl = document.getElementById("admin-autocomplete-seed");
  if (seedEl) {
    try {
      const seed = JSON.parse(seedEl.textContent || "{}");
      for (const item of seed.products || []) {
        if (item.name) productCache.set(item.name.toLowerCase(), item);
      }
      if (Array.isArray(seed.vendors)) {
        vendorCache = seed.vendors;
      }
    } catch (_) {
      // Ignore malformed seed JSON
    }
  }

  const applyProductAutofill = (item) => {
    const setVal = (id, val, eventName) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.value = val ?? "";
      if (eventName) el.dispatchEvent(new Event(eventName, { bubbles: true }));
    };

    const hasValue = (v) => v !== undefined && v !== null && v !== "";

    setVal("category_id", hasValue(item.category_id) ? item.category_id : "");
    setVal("product_classification", item.classification || "weight", "change");
    setVal("unit_type", item.unit_type || "kg");
    setVal("vendor_name", hasValue(item.vendor_name) ? item.vendor_name : "");
    const fmt = item.bulk_format || "bag";
    setVal("bulk_format", fmt, "change");

    const qtyStr = hasValue(item.quantity_per_bulk) ? String(item.quantity_per_bulk) : "";
    if (fmt === "sheets" || fmt === "box") {
      setVal("num_sheets", qtyStr ? "1" : "");
      setVal("items_per_sheet", qtyStr, "input");
      setVal("quantity_per_bulk", "");
    } else {
      setVal("quantity_per_bulk", qtyStr, "input");
      setVal("num_sheets", "");
      setVal("items_per_sheet", "");
    }
    setVal("margin_percent", hasValue(item.margin_percent) ? String(item.margin_percent) : "15.00", "input");

    if (imgInput && imgHint) {
      const needsImage = !item.has_image;
      imgInput.required = needsImage;
      imgHint.style.display = needsImage ? "block" : "none";
    }
  };

  const renderDropdown = (dropdown, labels, onSelect) => {
    dropdown.innerHTML = "";
    if (!labels.length) {
      dropdown.style.display = "none";
      return;
    }
    for (const label of labels) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.setAttribute("role", "option");
      btn.textContent = label;
      btn.style.cssText =
        "display:block;width:100%;text-align:left;padding:12px 14px;min-height:48px;" +
        "border:none;border-bottom:1px solid #E2E8F0;background:#fff;color:#111827;" +
        "cursor:pointer;font-size:18px;";
      btn.addEventListener("mousedown", (e) => e.preventDefault());
      btn.addEventListener("click", () => {
        onSelect(label);
        dropdown.style.display = "none";
      });
      dropdown.appendChild(btn);
    }
    dropdown.style.display = "block";
  };

  let prodReqSeq = 0;
  let vendorReqSeq = 0;

  const fetchProducts = async (q) => {
    try {
      const res = await fetch(`/admin/suggestions/products?q=${encodeURIComponent(q)}`);
      if (!res.ok) return [];
      const data = await res.json();
      const list = data.products || [];
      for (const item of list) {
        if (item.name) productCache.set(item.name.toLowerCase(), item);
      }
      return list;
    } catch (_) {
      return [];
    }
  };

  // Keep cache synced on load as well
  fetchProducts("");

  const showMatchingProducts = async () => {
    const seq = ++prodReqSeq;
    const q = prodInput.value.trim();
    const key = q.toLowerCase();
    if (productCache.has(key)) {
      applyProductAutofill(productCache.get(key));
    } else if (imgInput && imgHint) {
      imgInput.required = false;
      imgHint.style.display = "none";
    }
    if (!q) {
      prodDropdown.style.display = "none";
      return;
    }
    let matches = Array.from(productCache.values()).filter((p) =>
      p.name.toLowerCase().includes(key)
    );
    if (!matches.length) {
      matches = await fetchProducts(q);
      if (seq !== prodReqSeq || prodInput.value.trim().toLowerCase() !== key) return;
      if (prodInput.parentElement && !prodInput.parentElement.contains(document.activeElement)) {
        return;
      }
    }
    renderDropdown(
      prodDropdown,
      matches.slice(0, 15).map((p) => p.name),
      (selectedName) => {
        prodInput.value = selectedName;
        const item = productCache.get(selectedName.toLowerCase());
        if (item) applyProductAutofill(item);
      }
    );
  };

  prodInput.addEventListener("input", showMatchingProducts);
  prodInput.parentElement?.addEventListener("focusout", (e) => {
    if (!prodInput.parentElement.contains(e.relatedTarget)) {
      prodDropdown.style.display = "none";
    }
  });

  if (vendorInput && vendorDropdown) {
    vendorInput.addEventListener("input", async () => {
      const seq = ++vendorReqSeq;
      const q = vendorInput.value.trim();
      if (q.length < 3) {
        vendorDropdown.style.display = "none";
        return;
      }
      const key = q.toLowerCase();
      let matches = vendorCache.filter((v) => v.toLowerCase().includes(key));
      try {
        const res = await fetch(`/admin/suggestions/vendors?q=${encodeURIComponent(q)}`);
        if (seq !== vendorReqSeq || vendorInput.value.trim().length < 3) return;
        if (vendorInput.parentElement && !vendorInput.parentElement.contains(document.activeElement)) {
          return;
        }
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data.vendors) && data.vendors.length) {
            matches = data.vendors;
          }
        }
      } catch (_) {
        // Fall back to seeded vendorCache
      }
      renderDropdown(vendorDropdown, matches.slice(0, 15), (selectedVendor) => {
        vendorInput.value = selectedVendor;
      });
    });
    vendorInput.parentElement?.addEventListener("focusout", (e) => {
      if (!vendorInput.parentElement.contains(e.relatedTarget)) {
        vendorDropdown.style.display = "none";
      }
    });
  }
});

// Progressive enhancement: iOS-style eye toggle & submit animation for password inputs
document.addEventListener("DOMContentLoaded", () => {
  const eyeOpenSvg =
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"></path><circle cx="12" cy="12" r="3"></circle></svg>';
  const eyeOffSvg =
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 19c-6.5 0-10-7-10-7a21.8 21.8 0 0 1 5.06-5.94"></path><path d="M9.9 4.24A10.94 10.94 0 0 1 12 5c6.5 0 10 7 10 7a21.8 21.8 0 0 1-2.16 3.19"></path><line x1="1" y1="1" x2="23" y2="23"></line></svg>';

  document.querySelectorAll('input[type="password"]').forEach((input) => {
    if (input.parentElement?.classList.contains("pw-field")) return;
    const wrapper = document.createElement("div");
    wrapper.className = "pw-field";
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pw-eye-btn";
    btn.setAttribute("aria-label", "Show password");
    btn.setAttribute("aria-pressed", "false");
    btn.innerHTML = eyeOpenSvg;
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      btn.setAttribute("aria-label", showing ? "Show password" : "Hide password");
      btn.setAttribute("aria-pressed", showing ? "false" : "true");
      btn.innerHTML = showing ? eyeOpenSvg : eyeOffSvg;
    });
    wrapper.appendChild(btn);

    const form = input.closest("form");
    if (form && !form.dataset.signinAnimBound) {
      form.dataset.signinAnimBound = "1";
      form.addEventListener("submit", () => {
        wrapper.classList.remove("pw-skate");
        void wrapper.offsetWidth;
        wrapper.classList.add("pw-skate");
        const submitBtn = form.querySelector('button[type="submit"]');
        if (submitBtn) {
          submitBtn.classList.add("is-loading");
        }
      });
    }
  });
});

// Global skeleton overlay across all pages on navigation
(() => {
  const TEMPLATES = {
    "/": '<div class="skeleton page-skeleton-title"></div><div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px;"><div class="skeleton" style="height:210px;border-radius:16px;"></div><div class="skeleton" style="height:210px;border-radius:16px;"></div><div class="skeleton" style="height:210px;border-radius:16px;"></div><div class="skeleton" style="height:210px;border-radius:16px;"></div></div>',
    "/admin": '<div class="skeleton page-skeleton-title"></div><div class="skeleton" style="height:52px;"></div><div class="skeleton" style="height:52px;"></div><div class="skeleton" style="height:120px;border-radius:16px;"></div><div style="border-radius:14px;overflow:hidden;border:1px solid #e5e7eb;background:#fff;"><div class="skeleton" style="height:48px;border-radius:0;margin-bottom:1px;"></div><div class="skeleton" style="height:48px;border-radius:0;margin-bottom:1px;"></div><div class="skeleton" style="height:48px;border-radius:0;"></div></div>',
    "/metrics": '<div class="skeleton page-skeleton-title"></div><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;"><div class="skeleton" style="height:88px;"></div><div class="skeleton" style="height:88px;"></div><div class="skeleton" style="height:88px;"></div></div><div class="skeleton" style="height:180px;border-radius:16px;"></div>',
    "/profile": '<div class="skeleton page-skeleton-title"></div><div class="skeleton" style="height:84px;border-radius:16px;"></div><div class="skeleton" style="height:58px;"></div><div class="skeleton" style="height:58px;"></div><div class="skeleton" style="height:58px;"></div>',
  };
  const DEFAULT_TPL =
    '<div class="skeleton page-skeleton-title"></div><div class="skeleton page-skeleton-card"></div><div class="skeleton page-skeleton-card"></div><div class="skeleton page-skeleton-card short"></div>';

  const showSkeleton = (href) => {
    const el = document.getElementById("page-skeleton");
    if (!el) return;
    const path = (href || "/").split("?")[0].split("#")[0];
    el.innerHTML = TEMPLATES[path] || DEFAULT_TPL;
    el.classList.add("is-visible");
  };
  const hideSkeleton = () => {
    const el = document.getElementById("page-skeleton");
    if (el) el.classList.remove("is-visible");
  };

  window.addEventListener("pageshow", hideSkeleton);
  document.addEventListener("DOMContentLoaded", hideSkeleton);
  document.addEventListener("htmx:afterSettle", hideSkeleton);
  document.addEventListener("htmx:responseError", hideSkeleton);

  document.addEventListener("click", (e) => {
    const link = e.target.closest("a[href]");
    if (!link) return;
    const href = link.getAttribute("href") || "";
    if (
      href.startsWith("#") ||
      link.target === "_blank" ||
      e.metaKey ||
      e.ctrlKey ||
      e.shiftKey ||
      e.altKey
    ) {
      return;
    }
    showSkeleton(href);
  });
})();

// Live animated preview for iOS/Android style product image upload card
document.addEventListener("change", (e) => {
  const input = e.target;
  if (!input || input.id !== "product_image") return;
  const card = input.closest(".image-upload-card");
  const preview = document.getElementById("image-upload-preview");
  if (!card || !preview) return;
  const file = input.files && input.files[0];
  if (!file) {
    card.classList.remove("has-preview");
    preview.removeAttribute("src");
    return;
  }
  const url = URL.createObjectURL(file);
  preview.src = url;
  card.classList.add("has-preview");
  const hint = document.getElementById("image-required-hint");
  if (hint) hint.style.display = "none";
});

// Explicit Camera vs Gallery/Files buttons for Android, iOS, and Web
document.addEventListener("click", (e) => {
  const input = document.getElementById("product_image");
  if (!input) return;
  if (e.target.closest("#btn-take-photo")) {
    input.setAttribute("capture", "environment");
    input.click();
  } else if (e.target.closest("#btn-choose-file")) {
    input.removeAttribute("capture");
    input.click();
  }
});

// Show iOS-style error modal + field highlight on any invalid form input
(() => {
  let modalShownForBatch = false;
  const getLabel = (el) => {
    if (el.id) {
      const lbl = document.querySelector(`label[for="${el.id}"]`);
      if (lbl) return lbl.textContent.replace(/[*\u2194]/g, "").trim();
    }
    return el.getAttribute("aria-label") || el.name || "this field";
  };

  document.addEventListener(
    "invalid",
    (e) => {
      const el = e.target;
      if (!el || !el.matches("input, select, textarea")) return;
      e.preventDefault();
      el.classList.add("field-error");
      if (el.id === "product_image") {
        const hint = document.getElementById("image-required-hint");
        if (hint) hint.style.display = "block";
      }
      if (!modalShownForBatch) {
        modalShownForBatch = true;
        setTimeout(() => {
          modalShownForBatch = false;
        }, 50);
        const submitBtn = el.closest("form")?.querySelector('button[type="submit"]');
        if (submitBtn) submitBtn.classList.remove("is-loading");
        const label = getLabel(el);
        const msg =
          el.id === "product_image"
            ? "Please upload a product image before updating this product."
            : el.validationMessage || `Please check ${label}.`;
        if (window.showErrorModal) {
          window.showErrorModal(msg, label);
        }
        el.focus({ preventScroll: false });
      }
    },
    true,
  );

  const clearErr = (e) => {
    if (e.target && e.target.classList) {
      e.target.classList.remove("field-error");
    }
  };
  document.addEventListener("input", clearErr);
  document.addEventListener("change", clearErr);
})();

// One-tap clear button on non-required date inputs (filters)
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('input[type="date"]').forEach((input) => {
    if (input.required || input.parentElement?.classList.contains("date-field-wrap")) {
      return;
    }
    const wrap = document.createElement("div");
    wrap.className = "date-field-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "date-clear-btn";
    btn.setAttribute("aria-label", "Clear date");
    btn.textContent = "✕";

    const sync = () => wrap.classList.toggle("has-value", Boolean(input.value));
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      input.value = "";
      sync();
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    input.addEventListener("input", sync);
    input.addEventListener("change", sync);
    sync();
    wrap.appendChild(btn);
  });
});

// iOS-style pull-to-refresh on touch devices when scrolled to top
(() => {
  const THRESHOLD = 72;
  let startY = 0;
  let pulling = false;
  let dist = 0;

  document.addEventListener(
    "touchstart",
    (e) => {
      if (window.scrollY === 0 && e.touches.length === 1) {
        startY = e.touches[0].clientY;
        pulling = true;
        dist = 0;
      } else {
        pulling = false;
      }
    },
    { passive: true },
  );

  document.addEventListener(
    "touchmove",
    (e) => {
      if (!pulling) return;
      const el = document.getElementById("ptr-indicator");
      if (!el) return;
      dist = e.touches[0].clientY - startY;
      if (dist > 8 && window.scrollY === 0) {
        const clamped = Math.min(dist * 0.55, 68);
        el.classList.add("is-pulling");
        el.style.transform = `translate(-50%, ${clamped - 44}px) rotate(${clamped * 4}deg)`;
      }
    },
    { passive: true },
  );

  document.addEventListener("touchend", () => {
    if (!pulling) return;
    pulling = false;
    const el = document.getElementById("ptr-indicator");
    if (!el) return;
    el.classList.remove("is-pulling");
    el.style.transform = "";
    if (dist >= THRESHOLD) {
      el.classList.add("is-refreshing");
      window.location.reload();
    }
    dist = 0;
  });
})();

// Unified iOS-style error modal for server-side [role="alert"] and form validation errors
(() => {
  const getModal = () => document.getElementById("error-modal");

  const showErrorModal = (message, title = "Please check your input") => {
    const modal = getModal();
    if (!modal || !message) return;
    const titleEl = document.getElementById("error-modal-title");
    const msgEl = document.getElementById("error-modal-message");
    const okBtn = document.getElementById("error-modal-ok");
    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message.trim();
    modal.hidden = false;
    if (okBtn) okBtn.focus();
  };
  window.showErrorModal = showErrorModal;

  const hideErrorModal = () => {
    const modal = getModal();
    if (modal) modal.hidden = true;
  };

  document.addEventListener("DOMContentLoaded", () => {
    const okBtn = document.getElementById("error-modal-ok");
    const modal = getModal();
    if (okBtn) okBtn.addEventListener("click", hideErrorModal);
    if (modal) {
      modal.addEventListener("click", (e) => {
        if (e.target === modal) hideErrorModal();
      });
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") hideErrorModal();
    });

    const alertEl = document.querySelector('[role="alert"]');
    if (alertEl && alertEl.textContent.trim()) {
      showErrorModal(alertEl.textContent, "Error");
    }

    document.querySelectorAll("form[novalidate]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        const email = form.querySelector('input[type="email"]');
        if (email && !email.validity.valid) {
          e.preventDefault();
          const btn = form.querySelector('button[type="submit"]');
          if (btn) btn.classList.remove("is-loading");
          showErrorModal(
            email.value.trim()
              ? "Please enter a valid email address (e.g. name@example.com)."
              : "Please enter your email address.",
            "Invalid Email",
          );
          email.focus();
          return;
        }
        const pw = form.querySelector('input[type="password"]');
        if (pw && !pw.value.trim()) {
          e.preventDefault();
          const btn = form.querySelector('button[type="submit"]');
          if (btn) btn.classList.remove("is-loading");
          showErrorModal("Please enter your password.", "Password Required");
          pw.focus();
        }
      });
    });
  });
})();

// Live iOS-style password strength meter, checklist & confirm-password match status
document.addEventListener("DOMContentLoaded", () => {
  const pw = document.getElementById("password");
  const box = document.getElementById("pw-strength-box");
  if (!pw || !box) return;

  const confirm = document.getElementById("confirm_password");
  const bar = document.getElementById("pw-strength-bar");
  const label = document.getElementById("pw-strength-label");
  const matchEl = document.getElementById("pw-match-status");
  const reqs = {
    len: document.getElementById("pw-req-len"),
    letter: document.getElementById("pw-req-letter"),
    num: document.getElementById("pw-req-num"),
    sym: document.getElementById("pw-req-sym"),
  };

  const syncMatch = () => {
    if (!confirm || !matchEl) return;
    if (!confirm.value) {
      matchEl.textContent = "";
      matchEl.className = "pw-match-status";
      return;
    }
    const ok = confirm.value === pw.value;
    matchEl.textContent = ok ? "✓ Passwords match" : "✕ Passwords do not match";
    matchEl.className = `pw-match-status ${ok ? "is-match" : "is-mismatch"}`;
  };

  const syncStrength = () => {
    const val = pw.value || "";
    const checks = {
      len: val.length >= 8,
      letter: /[A-Za-z]/.test(val),
      num: /\d/.test(val),
      sym: /[^A-Za-z0-9]/.test(val),
    };
    let score = 0;
    for (const [k, met] of Object.entries(checks)) {
      if (reqs[k]) reqs[k].classList.toggle("is-met", met);
      if (met) score += 1;
    }
    const states = [
      { w: "0%", c: "#cbd5e1", t: "Enter password" },
      { w: "25%", c: "#dc2626", t: "Weak" },
      { w: "50%", c: "#f59e0b", t: "Fair" },
      { w: "75%", c: "#2563eb", t: "Good" },
      { w: "100%", c: "#16a34a", t: "Strong" },
    ];
    const s = states[val ? score : 0];
    box.classList.toggle("is-complete", score === 4);
    if (bar) {
      bar.style.width = s.w;
      bar.style.backgroundColor = s.c;
    }
    if (label) {
      label.textContent = s.t;
      label.style.color = val ? s.c : "";
    }
    syncMatch();
  };

  pw.addEventListener("input", syncStrength);
  if (confirm) confirm.addEventListener("input", syncMatch);
});
