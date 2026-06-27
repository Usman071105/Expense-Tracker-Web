/**
 * script.js
 * =========
 * Client-side logic for the Expense Tracker Web Application.
 *
 * Responsibilities:
 *  - Sidebar toggle (mobile)
 *  - Toast auto-dismiss
 *  - Chart.js initialisation (dashboard + reports)
 *  - Live search & filter on the expenses table
 *  - Column sort (date / amount)
 *  - Delete confirmation modal
 *  - Form validation (real-time feedback)
 */

"use strict";

/* ──────────────────────────────────────────────
   Chart.js Global Defaults
   ────────────────────────────────────────────── */
if (typeof Chart !== "undefined") {
  Chart.defaults.color = "#8b949e";
  Chart.defaults.font.family = "'Inter', sans-serif";
  Chart.defaults.font.size = 12;
  Chart.defaults.borderColor = "#30363d";
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
  Chart.defaults.plugins.legend.labels.padding = 14;
}

/* Shared colour palette that mirrors CSS variables */
var CHART_COLORS = [
  "#58a6ff", "#3fb950", "#d29922", "#f85149",
  "#bc8cff", "#f0883e", "#39c5cf", "#e3b341"
];

var CHART_COLORS_BG = CHART_COLORS.map(c => c + "28"); // 16% alpha

/* ──────────────────────────────────────────────
   Utility Helpers
   ────────────────────────────────────────────── */

/**
 * Format a number as Indian Rupee string.
 * e.g. formatCurrency(12500) → "₹12,500.00"
 */
function formatCurrency(val) {
  return "₹" + Number(val).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/** Run fn after DOM is ready. */
function ready(fn) {
  if (document.readyState !== "loading") fn();
  else document.addEventListener("DOMContentLoaded", fn);
}

/* ──────────────────────────────────────────────
   Sidebar Toggle (mobile)
   ────────────────────────────────────────────── */
ready(() => {
  const sidebar  = document.querySelector(".sidebar");
  const overlay  = document.querySelector(".sidebar-overlay");
  const hamburger = document.querySelector(".hamburger");

  function openSidebar() {
    sidebar?.classList.add("open");
    overlay?.classList.add("open");
  }

  function closeSidebar() {
    sidebar?.classList.remove("open");
    overlay?.classList.remove("open");
  }

  hamburger?.addEventListener("click", openSidebar);
  overlay?.addEventListener("click", closeSidebar);
});

/* ──────────────────────────────────────────────
   Toast Auto-dismiss
   ────────────────────────────────────────────── */
ready(() => {
  document.querySelectorAll(".toast").forEach((toast) => {
    // Auto-dismiss after 4 s
    const timer = setTimeout(() => dismissToast(toast), 4000);

    // Manual close button
    toast.querySelector(".toast-close")?.addEventListener("click", () => {
      clearTimeout(timer);
      dismissToast(toast);
    });
  });
});

function dismissToast(el) {
  el.style.transition = "opacity 0.35s ease, transform 0.35s ease";
  el.style.opacity = "0";
  el.style.transform = "translateX(20px)";
  setTimeout(() => el.remove(), 360);
}

/* ──────────────────────────────────────────────
   Dashboard Charts
   ────────────────────────────────────────────── */
ready(async () => {
  const doughnutCanvas = document.getElementById("categoryChart");
  const lineCanvas     = document.getElementById("trendChart");

  if (!doughnutCanvas && !lineCanvas) return; // not on dashboard

  try {
    const [catRes, monthRes] = await Promise.all([
      fetch("/api/category-totals"),
      fetch("/api/monthly-totals"),
    ]);

    const catData   = await catRes.json();
    const monthData = await monthRes.json();

    // ── Doughnut — Category ──────────────────
    if (doughnutCanvas && catData.labels.length) {
      new Chart(doughnutCanvas, {
        type: "doughnut",
        data: {
          labels: catData.labels,
          datasets: [{
            data:            catData.data,
            backgroundColor: CHART_COLORS.slice(0, catData.labels.length),
            borderColor:     "#161b22",
            borderWidth:     3,
            hoverOffset:     8,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: true,
          cutout: "68%",
          animation: { animateRotate: true, duration: 800 },
          plugins: {
            legend: { position: "right" },
            tooltip: {
              callbacks: {
                label: ctx => ` ${ctx.label}: ${formatCurrency(ctx.parsed)}`,
              },
            },
          },
        },
      });
    } else if (doughnutCanvas) {
      showNoData(doughnutCanvas, "No expense data yet.");
    }

    // ── Line — Monthly Trend ─────────────────
    if (lineCanvas && monthData.labels.length) {
      // Show last 6 months max
      const slice = -6;
      const labels = monthData.labels.slice(slice);
      const data   = monthData.data.slice(slice);

      new Chart(lineCanvas, {
        type: "line",
        data: {
          labels,
          datasets: [{
            label:           "Monthly Spending",
            data,
            borderColor:     "#58a6ff",
            backgroundColor: "rgba(88,166,255,0.08)",
            pointBackgroundColor: "#58a6ff",
            pointRadius:     5,
            pointHoverRadius: 7,
            fill:            true,
            tension:         0.4,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: true,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: ctx => ` ${formatCurrency(ctx.parsed.y)}`,
              },
            },
          },
          scales: {
            x: { grid: { color: "#21262d" } },
            y: {
              grid: { color: "#21262d" },
              ticks: {
                callback: val => "₹" + Number(val).toLocaleString("en-IN"),
              },
            },
          },
        },
      });
    } else if (lineCanvas) {
      showNoData(lineCanvas, "No monthly data yet.");
    }

  } catch (err) {
    console.error("Dashboard chart load failed:", err);
  }
});

/* Reports Charts initialized inline in reports.html */

/** Overlay a "no data" message on a canvas */
function showNoData(canvas, msg) {
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#8b949e";
  ctx.font = "14px Inter, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(msg, canvas.width / 2, canvas.height / 2);
}

/* ──────────────────────────────────────────────
   Expenses Table — Live Search & Filter
   ────────────────────────────────────────────── */
ready(() => {
  const searchInput   = document.getElementById("searchInput");
  const catFilter     = document.getElementById("catFilter");
  const monthFilter   = document.getElementById("monthFilter");
  const tableBody     = document.getElementById("expenseTableBody");
  const emptyState    = document.getElementById("tableEmpty");
  const countBadge    = document.getElementById("rowCount");

  if (!tableBody) return;

  const rows = Array.from(tableBody.querySelectorAll("tr[data-row]"));

  function applyFilters() {
    const q     = (searchInput?.value || "").toLowerCase().trim();
    const cat   = (catFilter?.value  || "").toLowerCase();
    const month = (monthFilter?.value || "");   // "YYYY-MM" or ""

    let visible = 0;

    rows.forEach(row => {
      const rowCat   = (row.dataset.category || "").toLowerCase();
      const rowDate  = (row.dataset.date     || "");  // "YYYY-MM-DD"
      const rowText  = (row.textContent      || "").toLowerCase();

      const matchQ     = !q      || rowText.includes(q);
      const matchCat   = !cat    || rowCat === cat;
      const matchMonth = !month  || rowDate.startsWith(month);

      const show = matchQ && matchCat && matchMonth;
      row.style.display = show ? "" : "none";
      if (show) visible++;
    });

    if (emptyState) emptyState.style.display = visible === 0 ? "block" : "none";
    if (countBadge) countBadge.textContent = visible;
  }

  searchInput?.addEventListener("input",  applyFilters);
  catFilter?.addEventListener("change",   applyFilters);
  monthFilter?.addEventListener("change", applyFilters);
});

/* ──────────────────────────────────────────────
   Expenses Table — Column Sort
   ────────────────────────────────────────────── */
ready(() => {
  const tableBody = document.getElementById("expenseTableBody");
  if (!tableBody) return;

  let sortCol = "date", sortAsc = false;

  document.querySelectorAll("th.sortable").forEach(th => {
    th.addEventListener("click", () => {
      const col = th.dataset.col;
      if (sortCol === col) sortAsc = !sortAsc;
      else { sortCol = col; sortAsc = false; }

      // Update header indicators
      document.querySelectorAll("th.sortable").forEach(h => {
        h.classList.remove("sorted");
        h.querySelector(".sort-icon").textContent = "↕";
      });
      th.classList.add("sorted");
      th.querySelector(".sort-icon").textContent = sortAsc ? "↑" : "↓";

      const rows = Array.from(tableBody.querySelectorAll("tr[data-row]"));
      rows.sort((a, b) => {
        let aVal = a.dataset[col];
        let bVal = b.dataset[col];

        if (col === "amount") {
          aVal = parseFloat(aVal); bVal = parseFloat(bVal);
        }
        if (aVal < bVal) return sortAsc ? -1 :  1;
        if (aVal > bVal) return sortAsc ?  1 : -1;
        return 0;
      });

      rows.forEach(r => tableBody.appendChild(r));
    });
  });
});

/* ──────────────────────────────────────────────
   Delete Confirmation Modal
   ────────────────────────────────────────────── */
ready(() => {
  const modal      = document.getElementById("deleteModal");
  const confirmBtn = document.getElementById("confirmDeleteBtn");
  let   pendingForm = null;

  // Trigger: every delete button opens the modal
  document.querySelectorAll(".delete-trigger").forEach(btn => {
    btn.addEventListener("click", e => {
      e.preventDefault();
      pendingForm = btn.closest("form");
      modal?.classList.add("open");
    });
  });

  // Confirm → actually submit the form
  confirmBtn?.addEventListener("click", () => {
    pendingForm?.submit();
    modal?.classList.remove("open");
  });

  // Cancel / overlay click
  modal?.addEventListener("click", e => {
    if (e.target === modal) modal.classList.remove("open");
  });

  document.getElementById("cancelDeleteBtn")?.addEventListener("click", () => {
    modal?.classList.remove("open");
    pendingForm = null;
  });
});

/* ──────────────────────────────────────────────
   Form Validation (real-time)
   ────────────────────────────────────────────── */
ready(() => {
  const form = document.querySelector(".expense-form");
  if (!form) return;

  // Amount — must be a positive number
  const amountInput = form.querySelector("#amount");
  amountInput?.addEventListener("input", () => {
    const val = parseFloat(amountInput.value);
    if (!amountInput.value || isNaN(val) || val <= 0) {
      setFieldState(amountInput, "error");
    } else {
      setFieldState(amountInput, "success");
    }
  });

  // Category — must not be empty placeholder
  const catSelect = form.querySelector("#category");
  catSelect?.addEventListener("change", () => {
    setFieldState(catSelect, catSelect.value ? "success" : "error");
  });

  // Date — must exist
  const dateInput = form.querySelector("#date");
  dateInput?.addEventListener("change", () => {
    setFieldState(dateInput, dateInput.value ? "success" : "error");
  });

  // Final check on submit
  form.addEventListener("submit", e => {
    let valid = true;

    if (!amountInput?.value || parseFloat(amountInput.value) <= 0) {
      setFieldState(amountInput, "error");
      valid = false;
    }
    if (!catSelect?.value) {
      setFieldState(catSelect, "error");
      valid = false;
    }
    if (!dateInput?.value) {
      setFieldState(dateInput, "error");
      valid = false;
    }

    if (!valid) {
      e.preventDefault();
      form.querySelector(".form-error-msg")?.remove();
      const msg = document.createElement("p");
      msg.className = "form-error-msg";
      msg.style.cssText = "color:var(--danger);font-size:13px;margin-top:10px;text-align:center;";
      msg.textContent = "Please fix the highlighted fields before submitting.";
      form.querySelector(".form-actions")?.before(msg);
    }
  });
});

function setFieldState(el, state) {
  if (!el) return;
  el.classList.remove("error", "success");
  if (state) el.classList.add(state);
}

/* ──────────────────────────────────────────────
   Category-bar animation on Reports page
   ────────────────────────────────────────────── */
ready(() => {
  // Animate bar fills on scroll into view
  const fills = document.querySelectorAll(".cat-bar-fill");
  if (!fills.length) return;

  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        const el = entry.target;
        el.style.width = el.dataset.width || "0%";
        observer.unobserve(el);
      }
    });
  }, { threshold: 0.2 });

  fills.forEach(fill => {
    const targetWidth = fill.style.width;
    fill.style.width = "0%";
    fill.dataset.width = targetWidth;
    observer.observe(fill);
  });
});
