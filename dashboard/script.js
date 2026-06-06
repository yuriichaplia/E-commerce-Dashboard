let DASHBOARD = {};
let MONTHLY = [];
let CATEGORIES = [];
let TOP_PRODUCTS = [];
let LOW_PRODUCTS = [];
let SEGMENTS = [];
let REGIONS = [];
let NEW_REPEAT = [];
let COHORT = { headers: [], rows: [] };

let activeYear = "all";
let activeMetric = "revenue";
let activeChartType = "line";
let showingTop = true;

let revChart;
let newRepeatChart;
let catChart;
let prodChart;
let segChart;
let regionChart;

const BORDER = "#d8d1c3";
const MUTED = "#70716b";
const TEXT = "#20242a";

const PAL = ["#243f5f", "#3c6656", "#9a7a35", "#9a6542", "#59636f", "#356f73"];

if (window.Chart) {
  Chart.defaults.font.family = "Arial, Helvetica, sans-serif";
  Chart.defaults.font.size = 11;
  Chart.defaults.color = MUTED;
  Chart.defaults.borderColor = BORDER;

  Chart.defaults.plugins.tooltip.titleFont = {
    family: "Georgia, 'Times New Roman', serif",
    size: 13,
    weight: "bold"
  };

  Chart.defaults.plugins.tooltip.bodyFont = {
    family: "Arial, Helvetica, sans-serif",
    size: 12
  };

  Chart.defaults.plugins.legend.labels.font = {
    family: "Arial, Helvetica, sans-serif",
    size: 11,
    weight: "bold"
  };
}

function fmt$(value) {
  const n = Number(value || 0);

  if (n >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
  if (n >= 1e3) return "$" + (n / 1e3).toFixed(1) + "K";

  return "$" + n.toFixed(0);
}

function fmtNumber(value) {
  return Number(value || 0).toLocaleString();
}

function pct(value) {
  return `${Number(value || 0).toFixed(1)}%`;
}

function cleanNumber(value, fallback = 0) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function normalizeData(data) {
  DASHBOARD = data || {};

  MONTHLY = Array.isArray(data.monthly_revenue) ? data.monthly_revenue : [];
  CATEGORIES = Array.isArray(data.category_performance) ? data.category_performance : [];
  TOP_PRODUCTS = Array.isArray(data.top_products) ? data.top_products : [];
  LOW_PRODUCTS = Array.isArray(data.low_performers) ? data.low_performers : [];
  SEGMENTS = Array.isArray(data.customer_segments) ? data.customer_segments : [];
  REGIONS = Array.isArray(data.region_performance) ? data.region_performance : [];
  NEW_REPEAT = Array.isArray(data.new_vs_repeat) ? data.new_vs_repeat : [];
  COHORT = data.cohort || { headers: [], rows: [] };
}

async function loadDashboardData() {
  const response = await fetch("../analytics_summary.json", { cache: "no-store" });

  if (!response.ok) {
    throw new Error(`Could not load analytics_summary.json (${response.status})`);
  }

  const text = await response.text();
  const data = JSON.parse(text.replace(/\bNaN\b/g, "null"));

  normalizeData(data);
  initDashboard();
}

function showLoadError(error) {
  const shell = document.querySelector(".report-shell") || document.querySelector(".main") || document.body;

  const message = document.createElement("section");
  message.className = "report-card";
  message.style.borderLeft = "4px solid #a14f43";
  message.innerHTML = `
    <h2>Data loading error</h2>
    <p style="color:var(--muted)">
      ${error.message}<br>
      Make sure <code>analytics_summary.json</code> is one level above the dashboard folder and open the project through a local server.
    </p>
  `;

  shell.prepend(message);
}

function initDashboard() {
  renderExecutiveSummary();
  renderKpis();
  buildRevChart();
  buildNewRepeat();
  buildCatChart();
  buildProdChart();
  buildSegChart();
  buildRegionChart();
  buildSegList();
  buildRegionTable();
  buildCohortTable();
  buildProdTable();
  renderDynamicInsights();

  const segmentTag = document.getElementById("segmentTag");
  if (segmentTag) segmentTag.textContent = `RFM k-means (k=${DASHBOARD.best_k || "N/A"})`;
}

function renderExecutiveSummary() {
  const k = DASHBOARD.kpis || {};

  const topCategory = [...CATEGORIES].sort((a, b) => cleanNumber(b.revenue) - cleanNumber(a.revenue))[0];
  const topRegion = [...REGIONS].sort((a, b) => cleanNumber(b.revenue) - cleanNumber(a.revenue))[0];
  const repeatBuyerRate = cleanNumber(k.repeat_buyer_rate ?? k.retention_rate);
  const inactiveRate = cleanNumber(k.inactive_customer_rate_180d ?? k.churn_rate);

  const text = [
    `The business generated ${fmt$(k.total_revenue)} in revenue and ${fmt$(k.total_profit)} in profit across ${fmtNumber(k.n_orders)} valid orders.`,
    `${topCategory?.category || "The leading category"} was the strongest category, while ${topRegion?.region || "the top region"} contributed the highest regional revenue.`,
    `Repeat Buyer Rate was ${pct(repeatBuyerRate)}, and ${pct(inactiveRate)} of customers were inactive for more than 180 days.`
  ].join(" ");

  setText("executiveSummary", text);
}

function renderKpis() {
  const k = DASHBOARD.kpis || {};
  const repeatBuyerRate = cleanNumber(k.repeat_buyer_rate ?? k.retention_rate);
  const inactiveRate = cleanNumber(k.inactive_customer_rate_180d ?? k.churn_rate);

  setText("kpiRevenue", fmt$(k.total_revenue));
  setText("kpiProfit", fmt$(k.total_profit));
  setText("kpiOrders", fmtNumber(k.n_orders));
  setText("kpiMargin", pct(k.overall_margin));
  setText("kpiAov", fmt$(k.aov));
  setText("kpiRepeat", pct(repeatBuyerRate));
  setText("kpiInactive", pct(inactiveRate));

  setText("kpiCustomers", fmtNumber(k.n_customers));
  setText("kpiAvgClv", fmt$(k.avg_clv));
  setText("kpiMedianClv", fmt$(k.median_clv));
  setText("kpiCancelReturn", pct(cleanNumber(k.cancel_rate) + cleanNumber(k.return_rate)));

  const headerValues = document.querySelectorAll(".header-stat-value");
  if (headerValues[0]) headerValues[0].textContent = fmt$(k.total_revenue);
  if (headerValues[1]) headerValues[1].textContent = fmtNumber(k.n_orders);
  if (headerValues[2]) headerValues[2].textContent = fmtNumber(k.n_customers);
  if (headerValues[3]) headerValues[3].textContent = pct(k.overall_margin);
}

function filteredMonthly() {
  if (activeYear === "all") return MONTHLY;
  return MONTHLY.filter(row => String(row.month).startsWith(activeYear));
}

function setYear(year, btn) {
  activeYear = year;

  document.querySelectorAll(".filter-group .tbtn, .toolbar .tbtn").forEach(button => {
    const label = button.textContent.trim();
    if (["All", "2022", "2023", "2024"].includes(label)) {
      button.classList.remove("active");
    }
  });

  btn.classList.add("active");

  rebuildRevChart();
  rebuildNewRepeat();
}

function setMetric(metric, btn) {
  activeMetric = metric;

  document.getElementById("metricRevBtn")?.classList.toggle("active", metric === "revenue");
  document.getElementById("metricProfBtn")?.classList.toggle("active", metric === "profit");

  rebuildRevChart();
}

function setChartType(type, btn) {
  activeChartType = type;

  document.querySelectorAll(".filter-group .tbtn, .toolbar .tbtn").forEach(button => {
    const label = button.textContent.trim();
    if (["Line", "Bar"].includes(label)) {
      button.classList.remove("active");
    }
  });

  btn.classList.add("active");

  rebuildRevChart();
}

function chartGridOptions() {
  return {
    grid: { color: BORDER },
    ticks: { color: MUTED }
  };
}

function buildRevChart() {
  const canvas = document.getElementById("revChart");
  if (!canvas || !window.Chart) return;

  const data = filteredMonthly();

  revChart = new Chart(canvas.getContext("2d"), {
    type: activeChartType,
    data: {
      labels: data.map(row => row.month),
      datasets: [{
        label: activeMetric === "revenue" ? "Revenue" : "Profit",
        data: data.map(row => cleanNumber(row[activeMetric])),
        borderColor: PAL[0],
        backgroundColor: activeChartType === "line" ? PAL[0] + "18" : PAL[0] + "99",
        borderWidth: 2,
        tension: 0.3,
        fill: activeChartType === "line",
        pointRadius: 1.5,
        pointHoverRadius: 4
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 250 },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: ctx => fmt$(ctx.raw) } }
      },
      scales: {
        x: {
          ...chartGridOptions(),
          ticks: { color: MUTED, maxRotation: 45, maxTicksLimit: 12 }
        },
        y: {
          ...chartGridOptions(),
          ticks: { color: MUTED, callback: value => fmt$(value) }
        }
      }
    }
  });

  setText("revTag", `${activeYear === "all" ? "All years" : activeYear} · ${activeChartType}`);
}

function rebuildRevChart() {
  if (revChart) revChart.destroy();
  buildRevChart();
}

function buildNewRepeat() {
  const canvas = document.getElementById("newRepeatChart");
  if (!canvas || !window.Chart) return;

  const data = activeYear === "all"
    ? NEW_REPEAT
    : NEW_REPEAT.filter(row => String(row.month).startsWith(activeYear));

  newRepeatChart = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels: data.map(row => row.month),
      datasets: [
        {
          label: "New customers",
          data: data.map(row => cleanNumber(row.new_customers)),
          backgroundColor: PAL[0] + "cc",
          stack: "orders"
        },
        {
          label: "Repeat orders",
          data: data.map(row => cleanNumber(row.repeat_orders)),
          backgroundColor: PAL[1] + "cc",
          stack: "orders"
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "top", labels: { boxWidth: 10, padding: 12 } }
      },
      scales: {
        x: {
          stacked: true,
          ...chartGridOptions(),
          ticks: { color: MUTED, maxRotation: 45, maxTicksLimit: 12 }
        },
        y: {
          stacked: true,
          ...chartGridOptions()
        }
      }
    }
  });
}

function rebuildNewRepeat() {
  if (newRepeatChart) newRepeatChart.destroy();
  buildNewRepeat();
}

function buildCatChart() {
  const canvas = document.getElementById("catChart");
  if (!canvas || !window.Chart) return;

  catChart = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels: CATEGORIES.map(row => row.category),
      datasets: [
        {
          label: "Revenue",
          data: CATEGORIES.map(row => cleanNumber(row.revenue)),
          backgroundColor: CATEGORIES.map((_, i) => PAL[i % PAL.length] + "cc"),
          borderRadius: 2,
          yAxisID: "y"
        },
        {
          label: "Margin %",
          data: CATEGORIES.map(row => cleanNumber(row.margin_pct)),
          type: "line",
          borderColor: "#9a6542",
          backgroundColor: "transparent",
          pointRadius: 4,
          borderWidth: 2,
          tension: 0.25,
          yAxisID: "y2"
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "top", labels: { boxWidth: 10, padding: 12 } },
        tooltip: {
          callbacks: {
            label: ctx => ctx.dataset.label.includes("Margin")
              ? `${ctx.dataset.label}: ${pct(ctx.raw)}`
              : `${ctx.dataset.label}: ${fmt$(ctx.raw)}`
          }
        }
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: MUTED } },
        y: {
          ...chartGridOptions(),
          ticks: { color: MUTED, callback: value => fmt$(value) },
          position: "left"
        },
        y2: {
          grid: { display: false },
          ticks: { color: MUTED, callback: value => value + "%" },
          position: "right"
        }
      }
    }
  });
}

function buildProdChart() {
  const canvas = document.getElementById("prodChart");
  if (!canvas || !window.Chart) return;

  const labels = TOP_PRODUCTS.map(row => {
    if (!row.name) return "";
    return row.name.length > 18 ? row.name.slice(0, 18) + "…" : row.name;
  });

  prodChart = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: "Revenue",
        data: TOP_PRODUCTS.map(row => cleanNumber(row.revenue)),
        backgroundColor: TOP_PRODUCTS.map((_, i) => PAL[i % PAL.length] + "cc"),
        borderRadius: 2
      }]
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: ctx => fmt$(ctx.raw) } }
      },
      scales: {
        x: {
          ...chartGridOptions(),
          ticks: { color: MUTED, callback: value => fmt$(value) }
        },
        y: {
          grid: { display: false },
          ticks: { color: MUTED }
        }
      }
    }
  });
}

function buildSegChart() {
  const canvas = document.getElementById("segChart");
  if (!canvas || !window.Chart) return;

  segChart = new Chart(canvas.getContext("2d"), {
    type: "doughnut",
    data: {
      labels: SEGMENTS.map(row => row.segment),
      datasets: [{
        data: SEGMENTS.map(row => cleanNumber(row.count)),
        backgroundColor: SEGMENTS.map((_, i) => PAL[i % PAL.length] + "dd"),
        borderColor: "#fffdf8",
        borderWidth: 2
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 10, padding: 14 } }
      }
    }
  });
}

function buildRegionChart() {
  const canvas = document.getElementById("regionChart");
  if (!canvas || !window.Chart) return;

  regionChart = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels: REGIONS.map(row => row.region),
      datasets: [{
        label: "Revenue",
        data: REGIONS.map(row => cleanNumber(row.revenue)),
        backgroundColor: REGIONS.map((_, i) => PAL[i % PAL.length] + "cc"),
        borderRadius: 2
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: ctx => fmt$(ctx.raw) } }
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: MUTED } },
        y: {
          ...chartGridOptions(),
          ticks: { color: MUTED, callback: value => fmt$(value) }
        }
      }
    }
  });
}

function buildSegList() {
  const el = document.getElementById("segList");
  if (!el) return;

  if (!SEGMENTS.length) {
    el.innerHTML = `<p class="muted">No segment data available.</p>`;
    return;
  }

  const totalRevenue = SEGMENTS.reduce((sum, row) => {
    return sum + cleanNumber(row.avg_revenue) * cleanNumber(row.count);
  }, 0) || 1;

  el.innerHTML = SEGMENTS.map((row, i) => {
    const revenue = cleanNumber(row.avg_revenue) * cleanNumber(row.count);
    const share = revenue / totalRevenue * 100;
    const color = PAL[i % PAL.length];

    return `
      <div class="seg-row">
        <div class="seg-swatch" style="background:${color}"></div>
        <div class="seg-body">
          <div class="seg-name">${row.segment}</div>
          <div class="seg-meta">
            ${fmtNumber(row.count)} customers · avg ${fmt$(row.avg_revenue)} ·
            ${cleanNumber(row.avg_frequency).toFixed(1)} orders ·
            ${Math.round(cleanNumber(row.avg_recency))}d recency
          </div>
          <div class="seg-bar-track">
            <div class="seg-bar-fill" style="width:${share.toFixed(1)}%;background:${color}"></div>
          </div>
        </div>
        <div class="seg-right">
          <div class="seg-value">${fmt$(revenue)}</div>
          <div class="seg-count">${share.toFixed(1)}% of revenue</div>
        </div>
      </div>
    `;
  }).join("");
}

function buildRegionTable() {
  const el = document.getElementById("regionTbody");
  if (!el) return;

  const sorted = [...REGIONS].sort((a, b) => cleanNumber(b.revenue) - cleanNumber(a.revenue));
  const totalRevenue = sorted.reduce((sum, row) => sum + cleanNumber(row.revenue), 0) || 1;

  el.innerHTML = sorted.map(row => {
    const share = cleanNumber(row.revenue) / totalRevenue * 100;

    return `
      <tr>
        <td>${row.region}</td>
        <td class="mono">${fmt$(row.revenue)}</td>
        <td>${fmtNumber(row.n_orders)}</td>
        <td class="mono">${share.toFixed(1)}%</td>
      </tr>
    `;
  }).join("");
}

function buildCohortTable() {
  const table = document.getElementById("cohortTable");
  if (!table) return;

  if (!COHORT || !Array.isArray(COHORT.rows) || !COHORT.rows.length) {
    table.innerHTML = `
      <tbody>
        <tr><td style="padding:10px;color:var(--muted)">No cohort data available.</td></tr>
      </tbody>
    `;
    return;
  }

  const headers = Array.isArray(COHORT.headers) ? COHORT.headers : [];

  const thead = `
    <thead>
      <tr>
        <th style="text-align:left">Cohort</th>
        ${headers.map(header => `<th>${header}</th>`).join("")}
      </tr>
    </thead>
  `;

  const tbody = COHORT.rows.map(row => {
    const values = Array.isArray(row.vals) ? row.vals : [];

    const cells = values.map(value => {
      if (value === null || value === undefined) {
        return `<td style="color:var(--line)">—</td>`;
      }

      const opacity = (cleanNumber(value) / 100 * 0.55 + 0.08).toFixed(2);
      const background = cleanNumber(value) === 100
        ? "rgba(36,63,95,0.18)"
        : `rgba(36,63,95,${opacity})`;
      const color = cleanNumber(value) > 25 ? TEXT : MUTED;

      return `<td style="background:${background};color:${color}">${value}%</td>`;
    }).join("");

    return `<tr><td style="color:var(--muted)">${row.label}</td>${cells}</tr>`;
  }).join("");

  table.innerHTML = thead + `<tbody>${tbody}</tbody>`;
}

const CAT_COLORS = {
  "Electronics": PAL[0],
  "Home & Kitchen": PAL[1],
  "Clothing": PAL[2],
  "Sports": PAL[5],
  "Beauty": PAL[3],
  "Books": PAL[4]
};

function buildProdTable() {
  const table = document.getElementById("prodTable");
  if (!table) return;

  const data = showingTop ? TOP_PRODUCTS : LOW_PRODUCTS;

  if (!data.length) {
    table.innerHTML = `
      <tbody>
        <tr><td style="padding:10px;color:var(--muted)">No product data available.</td></tr>
      </tbody>
    `;
    return;
  }

  if (showingTop) {
    table.innerHTML = `
      <thead>
        <tr>
          <th>#</th>
          <th>Product</th>
          <th>Category</th>
          <th>Revenue</th>
          <th>Profit</th>
          <th>Units sold</th>
        </tr>
      </thead>
      <tbody>
        ${data.map((row, i) => {
          const color = CAT_COLORS[row.category] || PAL[i % PAL.length];

          return `
            <tr>
              <td class="mono">${i + 1}</td>
              <td>${row.name}</td>
              <td><span class="badge" style="background:${color}18;color:${color}">${row.category}</span></td>
              <td class="mono">${fmt$(row.revenue)}</td>
              <td class="mono">${fmt$(row.profit)}</td>
              <td>${fmtNumber(row.units_sold)}</td>
            </tr>
          `;
        }).join("")}
      </tbody>
    `;

    return;
  }

  table.innerHTML = `
    <thead>
      <tr>
        <th>#</th>
        <th>Product</th>
        <th>Category</th>
        <th>Revenue</th>
        <th>Units</th>
        <th>Avg disc.</th>
      </tr>
    </thead>
    <tbody>
      ${data.map((row, i) => {
        const color = CAT_COLORS[row.category] || PAL[i % PAL.length];

        return `
          <tr>
            <td class="mono">${i + 1}</td>
            <td>${row.name}</td>
            <td><span class="badge" style="background:${color}18;color:${color}">${row.category}</span></td>
            <td class="mono">${fmt$(row.revenue)}</td>
            <td>${fmtNumber(row.units_sold)}</td>
            <td class="mono">${pct(row.avg_discount_pct)}</td>
          </tr>
        `;
      }).join("")}
    </tbody>
  `;
}

function switchTab(which, btn) {
  showingTop = which === "top";

  document.querySelectorAll(".tab-btn").forEach(button => button.classList.remove("active"));
  btn.classList.add("active");

  buildProdTable();
}

function renderDynamicInsights() {
  const grid = document.getElementById("insightGrid");
  if (!grid) return;

  const k = DASHBOARD.kpis || {};

  const topCategory = [...CATEGORIES].sort((a, b) => cleanNumber(b.revenue) - cleanNumber(a.revenue))[0];
  const lowestMarginCategory = [...CATEGORIES].sort((a, b) => cleanNumber(a.margin_pct) - cleanNumber(b.margin_pct))[0];
  const bestProduct = TOP_PRODUCTS[0];
  const topRegion = [...REGIONS].sort((a, b) => cleanNumber(b.revenue) - cleanNumber(a.revenue))[0];

  const topSegment = [...SEGMENTS].sort((a, b) => {
    const aRevenue = cleanNumber(a.avg_revenue) * cleanNumber(a.count);
    const bRevenue = cleanNumber(b.avg_revenue) * cleanNumber(b.count);
    return bRevenue - aRevenue;
  })[0];

  const repeatBuyerRate = cleanNumber(k.repeat_buyer_rate ?? k.retention_rate);
  const inactiveRate = cleanNumber(k.inactive_customer_rate_180d ?? k.churn_rate);
  const totalRevenue = cleanNumber(k.total_revenue);

  const topCategoryShare = totalRevenue && topCategory
    ? cleanNumber(topCategory.revenue) / totalRevenue * 100
    : 0;

  const topSegmentRevenue = topSegment
    ? cleanNumber(topSegment.avg_revenue) * cleanNumber(topSegment.count)
    : 0;

  grid.innerHTML = `
    <article class="insight-card good">
      <div class="insight-head">${topCategory ? topCategory.category : "Top category"} is the main revenue driver</div>
      <div class="insight-body">
        ${topCategory
          ? `${topCategory.category} generated ${fmt$(topCategory.revenue)}, equal to about ${topCategoryShare.toFixed(1)}% of valid-order revenue. Category margin was ${pct(topCategory.margin_pct)}.`
          : "Category data is not available."}
      </div>
    </article>

    <article class="insight-card good">
      <div class="insight-head">${bestProduct ? bestProduct.name : "Top product"} leads product sales</div>
      <div class="insight-body">
        ${bestProduct
          ? `${bestProduct.name} generated ${fmt$(bestProduct.revenue)} in revenue and ${fmt$(bestProduct.profit)} in profit, with ${fmtNumber(bestProduct.units_sold)} units sold.`
          : "Product data is not available."}
      </div>
    </article>

    <article class="insight-card neutral">
      <div class="insight-head">${topRegion ? topRegion.region : "Top region"} is the strongest region</div>
      <div class="insight-body">
        ${topRegion
          ? `${topRegion.region} produced ${fmt$(topRegion.revenue)} across ${fmtNumber(topRegion.n_orders)} valid orders.`
          : "Regional data is not available."}
      </div>
    </article>

    <article class="insight-card neutral">
      <div class="insight-head">Customer segmentation selected k=${DASHBOARD.best_k || "N/A"}</div>
      <div class="insight-body">
        ${topSegment
          ? `${topSegment.segment} is the highest-value segment, with ${fmtNumber(topSegment.count)} customers and about ${fmt$(topSegmentRevenue)} in estimated historical revenue.`
          : "Customer segment data is not available."}
      </div>
    </article>

    <article class="insight-card flagged">
      <div class="insight-head">Repeat buyers and inactive customers measure different things</div>
      <div class="insight-body">
        Repeat Buyer Rate is ${pct(repeatBuyerRate)}, while Inactive Customers (180d) is ${pct(inactiveRate)}. A customer can be a repeat buyer historically and still be inactive recently.
      </div>
    </article>

    <article class="insight-card flagged">
      <div class="insight-head">${lowestMarginCategory ? lowestMarginCategory.category : "Lowest-margin category"} needs margin review</div>
      <div class="insight-body">
        ${lowestMarginCategory
          ? `${lowestMarginCategory.category} has the lowest category margin at ${pct(lowestMarginCategory.margin_pct)}, with ${fmt$(lowestMarginCategory.revenue)} in revenue.`
          : "Margin data is not available."}
      </div>
    </article>
  `;
}

window.addEventListener("DOMContentLoaded", () => {
  loadDashboardData().catch(error => {
    console.error(error);
    showLoadError(error);
  });
});