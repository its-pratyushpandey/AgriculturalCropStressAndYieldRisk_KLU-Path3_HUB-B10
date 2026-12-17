"use strict";
const $ = (id) => document.getElementById(id),
  all = (q) => Array.from(document.querySelectorAll(q));
const html = (id, value) => ($(id).innerHTML = value);
const fmt = (x) => Math.round(x).toLocaleString("en-US"),
  pct = (x) => (100 * x).toFixed(1) + "%",
  number = (x) => x.toFixed(2);
const codes = ["Replay", "Forward", "Unseen"],
  tabs = ["overview", "queue", "trust", "evidence", "brief"],
  titles = [
    "Seven-day field outlook",
    "Review queue",
    "Trusted evidence",
    "Model checks",
    "Sponsor brief",
  ];
const fields = ["farm", "crop", "group", "state", "day"],
  options = ["farm_id", "crop_type", "segment", "state", "day"];
const raw = {},
  idx = [],
  patchMap = new Map();
let dateLabel = [],
  baseMs = 0;
let scope = 0,
  tab = 0,
  measure = "risk",
  selected = true,
  page = 0,
  subgroupDim = "segment",
  failureModel = "",
  subset = [],
  picked = [],
  filtered = [],
  dates = [],
  timer,
  columns;
const scopeKey = () => codes[scope],
  rank = (i) => raw[scopeKey()][i],
  cat = (k, i) => meta.labels[k][raw[k][i]],
  val = (k, i) => (raw[k][i] === -2147483648 ? null : raw[k][i] / 1e4);
const code = (k, i) =>
  ({ plot_id: "PL", record_id: "A", farm_id: "G" })[k] +
  String(raw[k][i]).padStart({ plot_id: 6, record_id: 7, farm_id: 2 }[k], "0");
const badge = (i) =>
  '<em class="' + cat("state", i) + '">' + cat("state", i) + "</em>";
const track = (width, color) =>
  '<div class="track"><i style="width:' +
  Math.min(Math.max(width, 0), 100) +
  "%;background:" +
  color +
  '"></i></div>';
const table = (head, body, cls = "") =>
  '<div class="scroll"><table class="' +
  cls +
  '"><thead><tr>' +
  head.map((h) => "<th>" + h + "</th>").join("") +
  "</tr></thead><tbody>" +
  body +
  "</tbody></table></div>";
const cells = (values) => values.map((t) => "<td>" + t + "</td>").join("");
const compact = (x) => (x > 999999 ? (x / 1e6).toFixed(2) + "M" : fmt(x));
const priority = (a, b) =>
  scope === 1
    ? raw.day[a] - raw.day[b] || rank(a) - rank(b)
    : rank(a) - rank(b);
const csvCell = (v) => {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
};
const esc = (s) =>
  String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

function buildDateLabels() {
  const baseStr = (meta && meta.base_date) || "2026-01-01";
  const [y, m, d] = baseStr.split("-").map(Number);
  baseMs = Date.UTC(y, m - 1, d);
  const count = (meta && meta.num_days) || 64;
  dateLabel = Array.from({ length: count + 2 }, (_, i) =>
    new Date(baseMs + i * 86400000).toLocaleDateString("en-GB", {
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    }),
  );
}

function switchTab(t) {
  tab = t;
  tabs.forEach((k, j) => {
    $(k).hidden = j !== t;
    all("nav button")[j].classList.toggle("active", t === j);
  });
  $("title").textContent = titles[t];
  $("scopewrap").hidden = t === 2 || t === 4;
  const year = new Date(baseMs + (dates.at(-1) || 0) * 86400000).getUTCFullYear();
  $("eyebrow").textContent =
    t === 2
      ? "500,000 DELIVERED OBJECTS  /  RECONCILIATION & INTEGRITY"
      : t === 4
        ? "EXECUTIVE DECISION RECORD  /  UC04 HANDOVER"
        : ["Historical estimates", "Daily holdout", "Held-out plots"][scope] +
          "   /   " +
          dateLabel[dates[0]] +
          " – " +
          dateLabel[dates.at(-1)] +
          " " +
          year;
  if (t === 0) overview();
  if (t === 1) filter();
  if (t === 2) trustView();
  if (t === 3) evidence();
  if (t === 4) briefView();
  window.scrollTo(0, 0);
}

function changeScope() {
  scope = Number($("scope").value);
  subset = scope ? idx.filter((i) => raw.sample[i] === scope) : idx;
  picked = subset.filter((i) => rank(i) > 0).sort(priority);
  dates = [...new Set(subset.map((i) => raw.day[i]))].sort((a, b) => a - b);
  fields.forEach((f, j) => {
    const k = options[j],
      ids =
        k === "day"
          ? dates
          : [...new Set(subset.map((i) => raw[k][i]))].sort((a, b) => a - b);
    $(f).replaceChildren(
      new Option(
        ["All farms", "All crops", "All groups", "All states", "All days"][j],
        "",
      ),
    );
    for (const id of ids)
      $(f).add(
        new Option(
          k === "day"
            ? dateLabel[id]
            : k === "farm_id"
              ? "G" + String(id).padStart(2, "0")
              : meta.labels[k][id],
          id,
        ),
      );
  });
  reset();
  switchTab(tab);
}

function overview() {
  const counts = meta.reconciliation_summary.map((row) => fmt(row.count));
  const recMap = Object.fromEntries(
    meta.reconciliation_summary.map((r) => [r.measure, r.count]),
  );
  const days = meta.capacity.filter((row) => row.scope === "Forward");
  const c = meta.costs.find(
    (x) => x.scope === scopeKey() && x.strategy === "Coverage floor",
  );
  const weak = picked.filter((i) => cat("state", i) === "Weak").length;
  const selModel = meta.selection.selected_model;
  const capPct = Math.round(meta.context.capacity_rate * 100);
  const cards = [
    [
      scope === 0 ? "Delivered objects" : "View scope",
      scope === 0 ? counts[0] : fmt(subset.length),
      scope === 0
        ? fmt(new Set(raw.plot_id).size) + " plots · raw workload"
        : fmt(c.known) + " known stress labels",
    ],
    [
      "Eligible observations",
      fmt(subset.length),
      scope === 0
        ? fmt(recMap["Outside decision view including repeats"]) +
          " outside decision view"
        : "Held-out evaluation subset",
    ],
    [
      "In the review queue",
      fmt(picked.length),
      (c.share * 100).toFixed(2) + "% of eligible · " + capPct + "% limit",
    ],
    [
      "Weak evidence",
      fmt(weak),
      pct(weak / Math.max(1, picked.length)) + " of selected observations",
    ],
    ["Expected savings", compact(c.expected_saving), "Cost units vs no visits"],
  ];
  html(
    "summary",
    cards
      .map(
        (a) =>
          '<div class="stat"><label>' +
          a[0] +
          "</label><strong>" +
          a[1] +
          "</strong><div>" +
          a[2] +
          "</div></div>",
      )
      .join(""),
  );
  const benchmark = meta.comparison.find(
    (row) => row.model === selModel && row.split === "temporal",
  );
  $("warning").textContent =
    "Defer live use. On later dates (" +
    selModel +
    ") the 90% loss range covered " +
    pct(benchmark.coverage) +
    " overall, " +
    pct(benchmark.severe_coverage) +
    " when actual loss reached 20%+ (conditional event ceiling: " +
    pct(benchmark.cond_severe_coverage) +
    ").";

  const segSummary = Object.fromEntries(
    meta.plot_segmentation_summary.map((r) => [r.segment, r]),
  );
  const groups = meta.labels.segment
    .map((name, id) => {
      let n = 0,
        p = 0,
        l = 0,
        count = 0;
      for (const i of subset)
        if (raw.segment[i] === id) {
          n++;
          p += val("risk", i);
          l += val("loss", i);
          if (rank(i)) count++;
        }
      return { name, id, n, mean: p / n, meanLoss: l / n, count, ref: segSummary[name] };
    })
    .sort((a, b) => b.mean - a.mean);
  html(
    "groups",
    groups
      .map(
        (g) =>
          '<button class="group" data-group="' +
          g.id +
          '"><span class="row"><b>' +
          g.name +
          "</b><b>" +
          pct(g.mean) +
          " risk · " +
          g.meanLoss.toFixed(1) +
          "% loss ↗</b></span>" +
          track(
            g.mean * 100,
            g.name === "Unassigned"
              ? "#92a29a"
              : g.name === "Drier"
                ? "#c37938"
                : "#16735f",
          ) +
          '<span class="small">' +
          fmt(g.n) +
          " observations · " +
          fmt(g.count) +
          " selected</span></button>",
      )
      .join(""),
  );
  const reasonsTxt = meta.group_reasons
    .filter((r) => r.group_reason !== "assigned")
    .map((r) => r.group_reason + " (" + fmt(r.rows) + ")")
    .join(" · ");
  $("unassigned-note").textContent =
    "Choose a group to inspect its observations. Unassigned overall: " + reasonsTxt + ".";
  html("top", recordTable(picked.slice(0, 5)));
  html(
    "source",
    [
      "<b>Where the numbers come from</b> &nbsp; " +
        counts[0] +
        " deliveries minus " +
        counts[1] +
        " repeats and " +
        counts[4] +
        " unresolved records leaves " +
        counts[3] +
        " eligible observations. The " +
        counts[5] +
        " outside the decision view remain traceable in <i>Trusted evidence</i>. Earlier dates use out-of-plot cross-fitted models (" +
        selModel +
        ").",
      "<b>Daily batches</b> &nbsp; The forward test locks model " +
        selModel +
        " before the temporal holdout. Each day has its own 15% ceiling rounded down. The " +
        days.length +
        " ceilings sum to " +
        fmt(days.reduce((s, d) => s + d.limit, 0)) +
        " slots. Rank restarts each day; travel and routing constraints are absent.",
      "<b>Generalization check</b> &nbsp; 3,920 plots were excluded from fitting and calibration. Earlier sensor histories inform subsequent observations in a single pooled unseen queue.",
    ][scope] +
      "<br>Group minimums allocate up to 5% of available slots before prioritizing positive expected savings.",
  );
  draw();
}

function draw() {
  const target = $("trend"),
    w = Math.max(260, target.clientWidth),
    h = 208,
    l = 39,
    r = 18,
    b = 174;
  const data = dates.map((day) => ({ day, sum: 0, n: 0 })),
    dict = Object.fromEntries(data.map((v) => [v.day, v]));
  for (const i of subset) {
    const v = dict[raw.day[i]];
    v.n++;
    v.sum += val(measure, i) * (measure === "risk" ? 100 : 1);
  }
  const values = data.map((v) => v.sum / v.n),
    unit = measure === "risk" ? 5 : 1,
    max = Math.ceil(Math.max(...values) / unit) * unit,
    min = Math.max(0, Math.floor(Math.min(...values) / unit) * unit - unit);
  const x = (i) => l + (i * (w - l - r)) / Math.max(1, data.length - 1),
    y = (v) => b - ((b - 18) * (v - min)) / Math.max(1e-6, max - min),
    step = data.length > 1 ? x(1) - l : w - l - r,
    points = values.map((v, i) => x(i) + "," + y(v)).join(" ");
  let svg =
    '<svg width="100%" height="208" role="group" aria-label="Daily averages"><defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="#a5ddbf" stop-opacity=".7"/><stop offset="1" stop-color="#e5f2e7" stop-opacity=".25"/></linearGradient></defs>';
  for (let j = 0; j <= 4; j++) {
    let v = min + (j * (max - min)) / 4;
    svg +=
      '<path stroke="#e2eae4" d="M' +
      l +
      " " +
      y(v) +
      " H" +
      (w - r) +
      '"/><text x="' +
      (l - 7) +
      '" y="' +
      (y(v) + 4) +
      '" text-anchor="end">' +
      Number(v.toFixed(2)) +
      "%</text>";
  }
  svg +=
    '<polygon points="' +
    l +
    "," +
    b +
    " " +
    points +
    " " +
    (w - r) +
    "," +
    b +
    '" fill="url(#wash)"/><polyline points="' +
    points +
    '" fill="none" stroke="#08775f" stroke-width="2.5" stroke-linejoin="round"/>';
  const ticks = Math.min(data.length, Math.max(3, Math.floor(w / 83)));
  for (let j = 0; j < ticks; j++) {
    const i = Math.round(((data.length - 1) * j) / Math.max(1, ticks - 1));
    svg +=
      '<text x="' +
      x(i) +
      '" y="198" text-anchor="middle">' +
      dateLabel[data[i].day] +
      "</text>";
  }
  data.forEach((v, i) => {
    const text =
      dateLabel[v.day] +
      " · " +
      values[i].toFixed(2) +
      "% · " +
      fmt(v.n) +
      " records";
    svg +=
      '<rect class="dot" tabindex="0" role="button" aria-label="' +
      text +
      '" data-day="' +
      v.day +
      '" x="' +
      (x(i) - step / 2) +
      '" y="6" width="' +
      step +
      '" height="' +
      (b - 6) +
      '"/>';
  });
  html("trend", svg + '</svg><div class="tip" hidden></div>');
  const tip = target.querySelector(".tip");
  all(".dot").forEach((node, i) => {
    node.onfocus = node.onmouseenter = () => {
      tip.textContent = node.getAttribute("aria-label");
      tip.hidden = false;
      tip.style.left =
        Math.max(0, Math.min(x(i) - 60, w - tip.offsetWidth)) + "px";
    };
    node.onblur = node.onmouseleave = () => (tip.hidden = true);
    node.onkeydown = (e) => {
      if (["Enter", " "].includes(e.key)) {
        e.preventDefault();
        jump("day", node.dataset.day, true);
      }
    };
  });
  $("chartlabel").textContent =
    measure === "risk"
      ? "Mean probability of stress in the next week"
      : "Expected percentage of yield lost in the next week";
}

function recordTable(rows) {
  if (!rows.length)
    return '<div class="empty">No matches. Reset the filters or try another plot.</div>';
  return table(
    [
      "Rank",
      "Plot",
      "Farm",
      "Day",
      "Crop",
      "Group",
      "Stress risk",
      "Yield loss",
      "Evidence",
      "Review",
    ],
    rows
      .map(
        (i) =>
          '<tr data-i="' +
          i +
          '">' +
          cells([
            rank(i) ? "#" + fmt(rank(i)) : "—",
            '<button class="link">' + code("plot_id", i) + "</button>",
            code("farm_id", i),
            dateLabel[raw.day[i]],
            cat("crop_type", i),
            cat("segment", i),
            "<b>" + pct(val("risk", i)) + "</b>",
            val("loss", i).toFixed(1) + "%",
            badge(i),
            !rank(i)
              ? "Outside queue"
              : raw[scopeKey() + "Floor"][i]
                ? "Group minimum"
                : cat("state", i) === "Weak"
                  ? "Verify first"
                  : "Investigate",
          ]) +
          "</tr>",
      )
      .join(""),
  );
}

function reset() {
  fields.forEach((k) => ($(k).value = ""));
  $("search").value = "";
  $("sort").value = "priority";
  selected = true;
  page = 0;
}

function jump(k, v, queueOnly) {
  reset();
  selected = queueOnly;
  if (k) $(k).value = v;
  switchTab(1);
}

function filter() {
  page = 0;
  all("[data-set]").forEach((b) =>
    b.classList.toggle("active", (b.dataset.set === "selected") === selected),
  );
  const term = $("search").value.trim().toUpperCase(),
    limits = fields.map((k) => $(k).value);
  filtered = (selected ? picked : subset).filter((i) => {
    for (let j = 0; j < limits.length; j++)
      if (limits[j] !== "" && raw[options[j]][i] !== Number(limits[j]))
        return false;
    return (
      !term ||
      code("plot_id", i).includes(term) ||
      code("record_id", i).includes(term)
    );
  });
  const sort = $("sort").value;
  if (sort === "priority" && !selected)
    filtered.sort(
      (a, b) =>
        Number(!rank(a)) - Number(!rank(b)) ||
        priority(a, b) ||
        raw.risk[b] - raw.risk[a],
    );
  if (sort !== "priority") {
    const key = sort === "recent" ? "day" : sort;
    filtered.sort((a, b) => raw[key][b] - raw[key][a] || priority(a, b));
  }
  $("context").textContent =
    "Filters narrow the displayed rows. They never change the approved " +
    fmt(picked.length) +
    " review slots." +
    (scope === 1 ? " Each day starts at rank 1." : "");
  $("found").textContent =
    fmt(filtered.length) + (selected ? " reviews" : " observations");
  $("download").disabled = !filtered.length;
  render();
}

function render() {
  const start = page * 12,
    end = Math.min(start + 12, filtered.length);
  html("records", recordTable(filtered.slice(start, end)));
  $("range").textContent = filtered.length
    ? fmt(start + 1) + "–" + fmt(end) + " of " + fmt(filtered.length)
    : "No results";
  $("prev").disabled = !page;
  $("next").disabled = end >= filtered.length;
}

function patchColor(v) {
  const t = Math.max(0, Math.min(1, v / 255));
  const r = Math.round(24 + t * 212);
  const g = Math.round(82 + t * (162 - 82));
  const b = Math.round(68 - t * 24);
  return "rgb(" + r + "," + g + "," + b + ")";
}

function renderPatchWidget(i) {
  if (!raw.patch_valid[i]) {
    return (
      '<div class="patchbox"><small>Synthetic 8×8 canopy patch</small>' +
      '<p class="help" style="margin:8px 0 0">Unavailable or ragged array in raw delivery. Model treats visual inputs as missing.</p></div>'
    );
  }
  const bytes = patchMap.get(i);
  const pm = val("pixel_mean", i),
    psd = val("pixel_sd", i),
    pdc = val("pixel_diag_contrast", i);
  if (!bytes) {
    return (
      '<div class="patchbox"><small>Synthetic 8×8 canopy patch</small>' +
      '<div class="patchmeta" style="margin-top:8px">' +
      "Pixel mean: <b>" +
      (pm !== null ? pm.toFixed(1) : "—") +
      "</b><br>Pixel SD: <b>" +
      (psd !== null ? psd.toFixed(1) : "—") +
      "</b><br>Diagonal contrast: <b>" +
      (pdc !== null ? (pdc >= 0 ? "+" : "") + pdc.toFixed(1) : "—") +
      "</b><br><i>Raw grid cached for queued items.</i></div></div>"
    );
  }
  let rects = "",
    minP = 255,
    maxP = 0;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const px = bytes[r * 8 + c];
      if (px < minP) minP = px;
      if (px > maxP) maxP = px;
      rects +=
        '<rect x="' +
        c * 11 +
        '" y="' +
        r * 11 +
        '" width="10.5" height="10.5" rx="1.2" fill="' +
        patchColor(px) +
        '"><title>[' +
        r +
        "," +
        c +
        "] = " +
        px +
        "</title></rect>";
    }
  }
  return (
    '<div class="patchbox"><small>Synthetic 8×8 canopy patch</small>' +
    '<div class="patchgrid">' +
    '<svg class="patch-svg" width="88" height="88" viewBox="0 0 88 88" role="img" aria-label="Synthetic 8 by 8 canopy array">' +
    rects +
    "</svg>" +
    '<div class="patchmeta">Mean: <b>' +
    (pm !== null ? pm.toFixed(1) : "—") +
    "</b><br>Diag contrast: <b>" +
    (pdc !== null ? (pdc >= 0 ? "+" : "") + pdc.toFixed(1) : "—") +
    "</b><br>Range: <b>" +
    minP +
    "–" +
    maxP +
    "</b><br><i>Synthetic array, not a photo</i></div></div></div>"
  );
}

function sparkSvg(vals, unit, color) {
  const pts = vals
    .map((v, j) => (v === null ? null : { j, v }))
    .filter(Boolean);
  if (!pts.length) return '<span class="help">No readings</span>';
  const min = Math.min(...pts.map((p) => p.v)),
    max = Math.max(...pts.map((p) => p.v)),
    span = Math.max(1e-4, max - min);
  const xs = [8, 72, 136],
    y = (v) => 24 - ((v - min) / span) * 18;
  const poly = pts.map((p) => xs[p.j] + "," + y(p.v)).join(" ");
  return (
    '<svg class="spark-svg" width="144" height="30" viewBox="0 0 144 30" aria-hidden="true">' +
    (pts.length > 1
      ? '<polyline points="' +
        poly +
        '" fill="none" stroke="' +
        color +
        '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
      : "") +
    pts
      .map(
        (p) =>
          '<circle cx="' +
          xs[p.j] +
          '" cy="' +
          y(p.v) +
          '" r="3.2" fill="' +
          color +
          '"/>',
      )
      .join("") +
    "</svg>"
  );
}

function renderSparkWidget(i) {
  const sm = [
      val("soil_moisture_pct_mean7", i),
      val("soil_moisture_pct_mean3", i),
      val("soil_moisture_pct", i),
    ],
    ci = [
      val("canopy_index_mean7", i),
      val("canopy_index_mean3", i),
      val("canopy_index", i),
    ];
  const f1 = (v, u) => (v === null ? "—" : v.toFixed(u ? 1 : 2) + u);
  return (
    '<div class="sparkbox"><small>Recent plot trajectory (7v → 3v → now)</small>' +
    '<div class="sparkrow"><div class="sparkhead"><span>Soil moisture</span><span>' +
    sm.map((v) => f1(v, "%")).join(" → ") +
    "</span></div>" +
    sparkSvg(sm, "%", "#006f59") +
    "</div>" +
    '<div class="sparkrow"><div class="sparkhead"><span>Canopy index</span><span>' +
    ci.map((v) => f1(v, "")).join(" → ") +
    "</span></div>" +
    sparkSvg(ci, "", "#ad5619") +
    "</div></div>"
  );
}

function detail(i) {
  const state = cat("state", i),
    show = (key, suffix = "") =>
      val(key, i) === null ? "Missing" : number(val(key, i)) + suffix;
  const year = new Date(baseMs + raw.day[i] * 86400000).getUTCFullYear();
  const gap = val("gap_days", i);
  const measureRows = [
    ["Soil moisture", show("soil_moisture_pct", "%")],
    ["Canopy index", show("canopy_index")],
    ["Temperature", show("air_temperature_c", " °C")],
    ["Rainfall", show("rainfall_mm", " mm")],
    ["Growth day", val("growth_day", i) ?? "Missing"],
    ["Earlier observations", raw.prior_count[i]],
    [
      "Gap since prior visit",
      gap === null ? "First observation" : Math.round(gap) + " day(s)",
    ],
    ["Synthetic patch", raw.patch_valid[i] ? "Valid" : "Unavailable"],
    [
      "Field note",
      raw.note_suspicious[i]
        ? "Screened"
        : raw.note_missing[i]
          ? "Missing"
          : "Routine",
    ],
    [
      "Prior 3 · moisture / canopy",
      show("soil_moisture_pct_mean3", "%") + " / " + show("canopy_index_mean3"),
    ],
  ];
  $("recordname").textContent =
    code("record_id", i) + "  /  SOURCE ROW " + fmt(raw.source_row[i]);
  let why = rank(i)
    ? raw[scopeKey() + "Floor"][i]
      ? "Selected to meet the minimum for this plot group."
      : "Selected for positive expected savings within the capacity limit."
    : "This record falls outside the selected queue.";
  if (state === "Weak")
    why = "Verify the evidence before relying on this score. " + why;
  const largest = Math.max(
    0.01,
    ...meta.drivers.map((k) => Math.abs(val(k, i))),
  );
  html(
    "details",
    '<h2 id="recordtitle">' +
      code("plot_id", i) +
      " · " +
      code("farm_id", i) +
      "</h2><div>" +
      dateLabel[raw.day[i]] +
      " " +
      year +
      " UTC · " +
      cat("crop_type", i) +
      " · " +
      cat("segment", i) +
      "</div>" +
      '<div class="callout ' +
      state +
      '">' +
      badge(i) +
      " &nbsp; <b>" +
      (rank(i)
        ? "Rank " +
          fmt(rank(i)) +
          " · " +
          (state === "Weak" ? "Verify inputs first" : "Investigate")
        : "Outside queue") +
      "</b><p>" +
      cat("reason", i) +
      "</p>" +
      why +
      "</div>" +
      '<div class="metricpair"><div><small>Stress risk</small><strong>' +
      pct(val("risk", i)) +
      "</strong></div><div><small>Expected loss</small><strong>" +
      show("loss", "%") +
      "</strong></div></div>" +
      "<p>90% loss range &nbsp; <b>0–" +
      show("upper", "%") +
      "</b><br>97.5% upper estimate &nbsp; <b>" +
      show("watch", "%") +
      "</b><br>Conditional 90% event ceiling &nbsp; <b>" +
      show("severe_upper", "%") +
      '</b></p><p class="help">Marginal bounds include zero-loss days; the conditional event ceiling estimates the 90th percentile if a stress event occurs.</p>' +
      "<h3>Estimated value of review</h3><p>" +
      show("gain") +
      " units saved at the model estimate. Subtracting the calibration allowance of " +
      (100 * val("margin", i)).toFixed(1) +
      " points from risk, with a zero floor, leaves " +
      show("gain_stress_test") +
      " units. This is a sensitivity check.</p>" +
      "<h3>What moved the risk estimate?</h3>" +
      meta.drivers
        .map((k) => {
          const v = val(k, i),
            w = (Math.abs(v) * 50) / largest;
          return (
            '<div class="impact">' +
            k +
            '<div class="track"><i style="left:' +
            (v >= 0 ? 50 : 50 - w) +
            "%;width:" +
            w +
            "%;background:" +
            (v >= 0 ? "#bf7134" : "#16735f") +
            '"></i></div><b>' +
            (v > 0 ? "+" : "") +
            v.toFixed(2) +
            " pp</b></div>"
          );
        })
        .join("") +
      '<p class="help">Difference in percentage points compared with setting each sensor family to its training center. These effects are not causal.</p>' +
      '<div class="drawer-visuals">' +
      renderSparkWidget(i) +
      renderPatchWidget(i) +
      "</div>" +
      "<h3>Observation evidence</h3><dl>" +
      measureRows
        .map(([a, b]) => "<dt>" + a + "</dt><dd>" + b + "</dd>")
        .join("") +
      "</dl><p>Group status · " +
      cat("group_reason", i) +
      ". Active scoring model: " +
      meta.selection.selected_model +
      ". Raw field notes never enter model features.</p>",
  );
  $("drawer").showModal();
  $("drawer").scrollTop = 0;
}

function trustView() {
  const rec = Object.fromEntries(
    meta.reconciliation_summary.map((r) => [r.measure, r.count]),
  );
  const maxDisp = Math.max(...meta.disposition.map((d) => d.objects));
  const funnelSteps = [
    ["Delivered objects", fmt(rec["Delivered objects"]), "Raw JSON workload", ""],
    [
      "Repeats removed",
      "−" + fmt(rec["Repeated deliveries removed"]),
      "Exact & conflicting copies",
      "warn",
    ],
    [
      "Distinct event IDs",
      fmt(rec["Distinct event IDs"]),
      "Unique record_id set",
      "",
    ],
    [
      "Unresolved IDs",
      "−" + fmt(rec["Unresolved event IDs"]),
      "Unusable time or farm",
      "warn",
    ],
    [
      "Eligible observations",
      fmt(rec["Eligible observations"]),
      "Max queue: " + fmt(rec["Field review ceiling"]) + " (15%)",
      "ok",
    ],
  ];
  html(
    "trustbody",
    '<section><h2>Workload reconciliation funnel</h2><p>All 500,000 delivered JSON objects are accounted for with original row references (<code>source_row</code>) preserved in reconciliation exports.</p>' +
      '<div class="funnel">' +
      funnelSteps
        .map(
          ([lbl, num, sub, cls]) =>
            '<div class="funnel-step ' +
            cls +
            '"><small>' +
            lbl +
            "</small><strong>" +
            num +
            '</strong><span class="small">' +
            sub +
            "</span></div>",
        )
        .join("") +
      "</div></section>" +
      '<div class="testrow"><section><h2>Record disposition</h2><p>Every delivered object receives one deterministic disposition without dropping trace IDs.</p>' +
      meta.disposition
        .map(
          (d) =>
            '<div class="detailbar"><span>' +
            esc(d.disposition) +
            "</span>" +
            track(
              (100 * d.objects) / maxDisp,
              d.disposition === "eligible" ? "#006f59" : "#ad5619",
            ) +
            "<b>" +
            fmt(d.objects) +
            "</b></div>",
        )
        .join("") +
      '</section><section><h2>Entity recovery &amp; label integrity</h2><p>Audit of excluded entity fields and corrupted stress tokens under strict zero-leakage rules.</p>' +
      table(
        ["Issue", "Canonical/Elig.", "Plot match", "Policy"],
        meta.entity_recovery_audit
          .map(
            (r) =>
              "<tr>" +
              cells([
                "<b>" + esc(r.entity_issue) + "</b><br><span class='small'>" + esc(r.detail) + "</span>",
                fmt(r.canonical_or_eligible_rows),
                r.unique_plot_match ? fmt(r.unique_plot_match) : "—",
                esc(r.policy),
              ]) +
              "</tr>",
          )
          .join(""),
        "wrap-table",
      ) +
      "</section></div>" +
      "<section><h2>Data quality &amp; missing evidence</h2><p>Counts across all 500,000 raw deliveries, including exact timestamp failure types, recovered locale strings, ragged patches, and screened prompt-injection notes.</p>" +
      table(
        ["Quality check", "Deliveries", "Share of 500k"],
        meta.data_quality_report
          .map(
            (q) =>
              "<tr>" +
              cells([esc(q.issue), fmt(q.deliveries), pct(q.fraction)]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section>" +
      "<section><h2>Raw stress label agreement</h2><p>Non-binary stress tokens show ~21–23% positive yield-loss rates (matching background prevalence), confirming random label corruption rather than boolean encoding.</p>" +
      table(
        ["Raw stress_event_next_7d", "Zero yield loss", "Positive yield loss"],
        meta.raw_label_agreement
          .map(
            (r) =>
              "<tr>" +
              cells([
                "<code>" + esc(r.stress_event_next_7d) + "</code>",
                fmt(r.zero_loss),
                fmt(r.positive_loss),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section>",
  );
}

function evidence() {
  const mode = scope === 2 ? "Unseen" : "Forward",
    split = scope === 2 ? "unseen" : "temporal",
    selModel = meta.selection.selected_model,
    chalModel = meta.selection.challenger_model;
  if (!failureModel) failureModel = selModel;
  const costs = meta.costs.filter((a) => a.scope === scopeKey()),
    test = meta.comparison.filter((a) => a.split === split),
    m = test.find((a) => a.model === selModel);
  const seg = meta.subgroups.filter(
      (a) => a.scope === mode && a.dimension === "segment",
    ),
    last = costs.at(-1),
    baseline = costs[0];
  const subSlice = meta.multimodal_subset_comparison.filter(
    (r) => r.split === split,
  );
  const subRows = meta.subgroups.filter(
    (r) => r.scope === mode && r.dimension === subgroupDim,
  );
  const failRows = meta.failure_tests.filter(
    (a) => a.model === failureModel && a.family !== "Reference",
  );
  const advSummary = [];
  for (const mod of [selModel, chalModel]) {
    const subsetAdv = meta.adversarial_tests.filter((a) => a.model === mod);
    advSummary.push({
      model: mod,
      cases: subsetAdv.length,
      flagged: subsetAdv.reduce((s, r) => s + r.flagged, 0),
      maxDiff: Math.max(...subsetAdv.map((r) => r.max_prediction_change)),
      pass: subsetAdv.every((r) => r.result === "PASS"),
    });
  }
  const description =
    scope === 0
      ? "The full replay includes earlier dates. It shows expected costs only. Model and group checks below use the forward comparison."
      : "Accounted costs include every visit and all known labels. The savings range allows each reviewed unknown to be either stressed or clear.";
  const names = {
    A: "Current readings",
    B: "Readings + history",
    C: "B + screened notes",
    "B+patch": "B + 8×8 patch stats",
    D: "C + 8×8 patch stats",
    "HGB-B": "Gradient boosted B",
    "HGB-D": "Gradient boosted multimodal",
  };
  const dimLabels = [
    ["segment", "Plot group"],
    ["farm_id", "Farm"],
    ["crop_type", "Crop"],
    ["state", "Evidence state"],
    ["missing_sensors", "Missing sensors"],
    ["loss_band", "Loss band"],
  ];
  html(
    "tests",
    "<section><h2>Review strategies · " +
      scopeKey() +
      "</h2><p>" +
      description +
      '</p><div class="testrow"><div>' +
      costs
        .map(
          (c) =>
            '<div class="detailbar"><span>' +
            c.strategy +
            "</span>" +
            track(
              (100 * c.expected_cost) / baseline.expected_cost,
              c === last ? "#006f59" : "#97b4a8",
            ) +
            "<b>" +
            compact(c.expected_cost) +
            "</b></div>",
        )
        .join("") +
      '<small>Expected cost · units</small></div><div class="callout"><h2>' +
      fmt(last.visits) +
      " reviews</h2><p>" +
      (scope
        ? "Found " +
          fmt(last.captured) +
          " known events and missed " +
          fmt(last.missed) +
          ". Savings versus no visits range from " +
          fmt(last.saving_low) +
          " to " +
          fmt(last.saving_high) +
          " units, including uncertainty from " +
          fmt(last.unknown_visits) +
          " unknown visits."
        : "Expected savings of " +
          fmt(last.expected_saving) +
          " units versus no visits. These simulated savings assume a visit avoids the missed-event charge.") +
      "</p>Every visit costs " +
      meta.context.visit_cost +
      " unit. A false alarm adds " +
      meta.context.false_alarm_cost +
      ". A missed event costs " +
      meta.context.miss_cost +
      ".</div></div>" +
      table(
        [
          "Policy",
          "Visits",
          "Expected cost",
          "Known hits",
          "Known misses",
          "Accounted cost",
        ],
        costs
          .map(
            (c) =>
              "<tr>" +
              cells([
                c.strategy,
                fmt(c.visits),
                fmt(c.expected_cost),
                ...["captured", "missed", "accounted_cost"].map((k) =>
                  scope ? fmt(c[k]) : "—",
                ),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section>" +
      "<section><h2>" +
      mode +
      " test · multimodal evidence comparison</h2><p>Active scoring model: <b>" +
      selModel +
      "</b> (" +
      (names[selModel] || selModel) +
      "). Extra modalities and nonlinear trees are evaluated on identical held-out rows.</p>" +
      table(
        [
          "Model",
          "Inputs",
          "ROC area",
          "Avg precision",
          "Brier",
          "Loss MAE",
          "Loss RMSE",
          "90% cov.",
          "Cond. severe cov.",
        ],
        test
          .map(
            (a) =>
              '<tr class="' +
              (a === m ? "highlight" : "") +
              '">' +
              cells([
                a.model,
                names[a.model] || a.model,
                a.roc.toFixed(3),
                a.AP.toFixed(4),
                a.brier.toFixed(5),
                number(a.MAE),
                number(a.RMSE),
                pct(a.coverage),
                pct(a.cond_severe_coverage),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      '<p class="help">Loss errors are in percentage points. ' +
      fmt(m.n) +
      " observations and " +
      fmt(m.labelled) +
      " usable stress labels.</p>" +
      "<h3>Targeted visual modality slices (" +
      mode +
      ")</h3><p>Isolating rows with valid 8×8 patches (and sensor outages) tests whether visual patches help where probes fail.</p>" +
      table(
        ["Evaluation slice", "Model", "Rows", "ROC area", "Avg precision", "Loss RMSE"],
        subSlice
          .map(
            (r) =>
              '<tr class="' +
              (r.model === selModel ? "highlight" : "") +
              '">' +
              cells([
                r.slice,
                r.model,
                fmt(r.n),
                r.roc.toFixed(3),
                r.AP.toFixed(4),
                number(r.RMSE),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section>" +
      '<div class="testrow"><section><h2>Uncertainty &amp; severe-loss bounds</h2><p>Overall marginal 90% coverage vs. losses ≥20%, wider 97.5% watch bound, and the conditional-on-event 90% severity ceiling.</p>' +
      [
        ["Overall marginal 90%", m.coverage, "#16735f"],
        ["Severe ≥20% (marginal 90%)", m.severe_coverage, "#bf7134"],
        ["Severe ≥20% (wider 97.5%)", m.severe_watch, "#529b82"],
        ["Severe ≥20% (cond. event 90%)", m.cond_severe_coverage, "#006f59"],
      ]
        .map(
          ([label, v, col]) =>
            '<div class="detailbar"><span>' +
            label +
            "</span>" +
            track(v * 100, col) +
            "<b>" +
            pct(v) +
            "</b></div>",
        )
        .join("") +
      '<p class="help">Even with Conformalized Quantile Regression, severe losses remain tail events if stress probability is uncertain.</p></section>' +
      "<section><h2>Group coverage &amp; floor tradeoff</h2><p>Known events reached by cost-only ranking vs. the 5% group minimum.</p>" +
      table(
        ["Group", "Events", "Cost only", "With floor"],
        seg
          .map(
            (g) =>
              "<tr>" +
              cells([
                g.group,
                fmt(g.events),
                fmt(g.cost_only_found),
                fmt(g.found),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section></div>" +
      '<section><div class="row"><h2>Subgroup error explorer · ' +
      mode +
      '</h2><div class="segmented" id="subpills">' +
      dimLabels
        .map(
          ([k, lbl]) =>
            '<button data-dim="' +
            k +
            '" class="' +
            (subgroupDim === k ? "active" : "") +
            '">' +
            lbl +
            "</button>",
        )
        .join("") +
      "</div></div>" +
      table(
        [
          "Group",
          "Rows",
          "Events",
          "Selected",
          "Found",
          "Recall",
          "Loss MAE",
          "90% cov.",
          "Cond. cov.",
        ],
        subRows
          .map(
            (r) =>
              "<tr>" +
              cells([
                esc(r.group),
                fmt(r.n),
                fmt(r.events),
                fmt(r.visits),
                fmt(r.found),
                r.recall === null ? "—" : pct(r.recall),
                number(r.MAE),
                pct(r.coverage),
                pct(r.cond_coverage),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section>" +
      '<section><div class="row"><h2>Input failures · forward stress tests</h2><div class="segmented" id="failpills">' +
      [selModel, chalModel]
        .map(
          (mod) =>
            '<button data-fmod="' +
            mod +
            '" class="' +
            (failureModel === mod ? "active" : "") +
            '">Model ' +
            mod +
            "</button>",
        )
        .join("") +
      "</div></div><p>Average absolute shift in predicted risk (percentage points) on 4,096 forward rows across sensor, visual-fallback, history, patch, and note corruptions.</p>" +
      failRows
        .map(
          (a) =>
            '<div class="detailbar" style="grid-template-columns: minmax(175px,1.2fr) 2fr 80px"><span>' +
            esc(
              a.family +
                ": " +
                a.scenario
                  .replace("soil_moisture_pct", "moisture")
                  .replace("air_temperature_c", "temperature")
                  .replace("rainfall_mm", "rainfall"),
            ) +
            "</span>" +
            track(1000 * a.mean_abs_shift, "#997245") +
            "<b>" +
            number(a.mean_abs_shift * 100) +
            " pp</b></div>",
        )
        .join("") +
      "</section>" +
      '<div class="testrow"><section><h2>Prompt-injection defense</h2><p>7 hidden command payloads tested against empty and routine controls. Untrusted field notes never enter model predictions.</p>' +
      table(
        ["Model", "Tests", "Flagged", "Max shift", "Result"],
        advSummary
          .map(
            (r) =>
              "<tr>" +
              cells([
                r.model,
                fmt(r.cases),
                fmt(r.flagged),
                r.maxDiff.toFixed(1),
                r.pass ? "<em>PASS</em>" : "FAIL",
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      '</section><section><h2>Compute speed &amp; pipeline benchmarks</h2><p>Model training/scoring latency and 500k-record pipeline throughput.</p>' +
      table(
        ["Model", "Features", "Fit (s)", "Score (s)", "Peak MiB"],
        meta.runtime
          .map(
            (r) =>
              '<tr class="' +
              (r.model === selModel ? "highlight" : "") +
              '">' +
              cells([
                r.model,
                fmt(r.features),
                r.fit_s.toFixed(2),
                r.infer_s.toFixed(2),
                fmt(r.process_peak_MiB),
              ]) +
              "</tr>",
          )
          .join(""),
      ) +
      "</section></div>",
  );
  all("#subpills button").forEach((b) => {
    b.onclick = () => {
      subgroupDim = b.dataset.dim;
      evidence();
    };
  });
  all("#failpills button").forEach((b) => {
    b.onclick = () => {
      failureModel = b.dataset.fmod;
      evidence();
    };
  });
}

function briefView() {
  const selModel = meta.selection.selected_model;
  const fwdCost = meta.costs.find(
    (c) => c.scope === "Forward" && c.strategy === "Coverage floor",
  );
  const fwdMetric = meta.comparison.find(
    (r) => r.model === selModel && r.split === "temporal",
  );
  const unsMetric = meta.comparison.find(
    (r) => r.model === selModel && r.split === "unseen",
  );
  const rec = Object.fromEntries(
    meta.reconciliation_summary.map((r) => [r.measure, r.count]),
  );
  const totalWall = meta.benchmarks
    .reduce((s, b) => s + b.seconds, 0)
    .toFixed(1);
  html(
    "briefbody",
    '<section><div class="row"><h2>Release recommendation</h2><button class="primary no-print" id="printbtn">Print / Save PDF</button></div>' +
      '<div class="callout defer"><b>Recommendation: Defer live field dispatch — run a supervised shadow pilot first.</b>' +
      "<p>On the forward time holdout, the 15% review queue (Model " +
      selModel +
      ") captured <b>" +
      fmt(fwdCost.captured) +
      "</b> of <b>" +
      fmt(fwdCost.captured + fwdCost.missed) +
      "</b> known stress events (" +
      pct(fwdCost.captured / (fwdCost.captured + fwdCost.missed)) +
      " recall) with simulated savings of <b>" +
      fmt(fwdCost.saving_low) +
      "–" +
      fmt(fwdCost.saving_high) +
      "</b> cost units. However, " +
      fmt(fwdCost.missed) +
      " known events remain outside the 15% ceiling, and marginal 90% loss intervals cover only <b>" +
      pct(fwdMetric.severe_coverage) +
      "</b> of losses ≥20% (conditional event ceiling: <b>" +
      pct(fwdMetric.cond_severe_coverage) +
      "</b>).</p></div>" +
      '<div class="brief-links no-print">' +
      '<button id="b-trust">Inspect reconciliation (500,000 → 468,421) →</button>' +
      '<button id="b-queue">Open review queue →</button>' +
      '<button id="b-ev">Explore model checks &amp; failures →</button>' +
      "</div></section>" +
      '<div class="testrow"><section><h2>Held-out performance (' +
      selModel +
      ")</h2>" +
      table(
        ["Measure", "Forward test", "Unseen plots"],
        [
          ["Average precision", fwdMetric.AP.toFixed(3), unsMetric.AP.toFixed(3)],
          ["ROC AUC", fwdMetric.roc.toFixed(3), unsMetric.roc.toFixed(3)],
          [
            "Loss MAE (pp)",
            number(fwdMetric.MAE),
            number(unsMetric.MAE),
          ],
          [
            "Overall 90% coverage",
            pct(fwdMetric.coverage),
            pct(unsMetric.coverage),
          ],
          [
            "Severe ≥20% marginal 90%",
            pct(fwdMetric.severe_coverage),
            pct(unsMetric.severe_coverage),
          ],
          [
            "Severe ≥20% cond. event 90%",
            pct(fwdMetric.cond_severe_coverage),
            pct(unsMetric.cond_severe_coverage),
          ],
        ]
          .map((r) => "<tr>" + cells(r) + "</tr>")
          .join(""),
      ) +
      '</section><section><h2>Pre-pilot verification gates</h2><ul class="checklist">' +
      "<li><b>Confirm farm registry:</b> Supply authoritative <i>Business_Context.json</i> and resolve the " +
      fmt(rec["Unresolved event IDs"]) +
      " excluded records (active config: <code>" +
      esc(meta.context.context_source) +
      "</code>).</li>" +
      "<li><b>Multi-season validation:</b> Collect independent field outcomes across seasons and randomly audit skipped plots.</li>" +
      "<li><b>Operational constraints:</b> Validate travel time, repeat-visit limits, and the 5% greener-group coverage floor tradeoff.</li>" +
      "<li><b>Shadow trial:</b> Run daily scoring without automated dispatch until severe-loss tail calibration is verified in situ.</li>" +
      "</ul></section></div>" +
      "<section><h2>Explicit statement of limitations &amp; non-claims</h2>" +
      '<ul class="checklist">' +
      "<li><b>Simulated workload only:</b> All 500,000 records, 8×8 canopy arrays, and 7-day outcomes are synthetic and deliberately unclean.</li>" +
      "<li><b>No diagnosis or treatment efficacy:</b> Scores reflect historical simulated associations and cannot diagnose crop disease or establish intervention benefit.</li>" +
      "<li><b>Untrusted text isolation:</b> Prompt-injection strings in field notes are quarantined and verified to produce 0.0 prediction change across all 28 tests.</li>" +
      "<li><b>Pipeline runtime:</b> End-to-end stage processing totaled " +
      totalWall +
      "s locally without production load or sustained latency testing.</li>" +
      "</ul></section>",
  );
  $("printbtn").onclick = () => window.print();
  $("b-trust").onclick = () => switchTab(2);
  $("b-queue").onclick = () => switchTab(1);
  $("b-ev").onclick = () => switchTab(3);
}

function download() {
  const head = [
    "record_id",
    "plot_id",
    "farm_id",
    "date_utc",
    "crop",
    "segment",
    "rank",
    "evidence",
    "reason",
    "risk_probability",
    "expected_loss_pct",
    "upper_90",
    "upper_97_5",
    "cond_severe_90",
    "expected_saving",
    "group_minimum",
  ];
  const chunks = [head.join(",") + "\r\n"];
  for (let j = 0; j < filtered.length; j += 5000) {
    const lines = filtered
      .slice(j, j + 5000)
      .map((i) =>
        [
          code("record_id", i),
          code("plot_id", i),
          code("farm_id", i),
          new Date(baseMs + raw.day[i] * 86400000).toISOString().slice(0, 10),
          cat("crop_type", i),
          cat("segment", i),
          rank(i) || "",
          cat("state", i),
          cat("reason", i),
          ...["risk", "loss", "upper", "watch", "severe_upper", "gain"].map(
            (k) => val(k, i),
          ),
          raw[scopeKey() + "Floor"][i],
        ]
          .map(csvCell)
          .join(","),
      );
    chunks.push(lines.join("\r\n") + "\r\n");
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(chunks, { type: "text/csv;charset=utf-8" }),
  );
  link.download = "UC04_" + scopeKey() + "_filtered.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

async function gunzipBuffer(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const stream = new Blob([bytes])
    .stream()
    .pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).arrayBuffer();
}

async function start() {
  if (typeof meta === "undefined" || typeof packed !== "string") {
    throw Error("Missing or stale observations.js payload (clear cache or extract full ZIP)");
  }
  buildDateLabels();
  const buf = await gunzipBuffer(packed);
  packed = null;
  columns = new Int32Array(buf);
  if (columns.length !== meta.keys.length * meta.n)
    throw Error("Incomplete data");
  meta.keys.forEach(
    (k, j) => (raw[k] = columns.subarray(j * meta.n, (j + 1) * meta.n)),
  );
  if (typeof patchIdx === "string" && patchIdx.length) {
    const pIdx = new Int32Array(await gunzipBuffer(patchIdx));
    const pBytes = new Uint8Array(await gunzipBuffer(patchBytes));
    patchIdx = null;
    patchBytes = null;
    for (let k = 0; k < pIdx.length; k++) {
      patchMap.set(pIdx[k], pBytes.subarray(k * 64, (k + 1) * 64));
    }
  }
  for (let i = 0; i < meta.n; i++) idx.push(i);
  $("loading").hidden = true;
  document.querySelector("main").hidden = false;
  $("scope").onchange = changeScope;
  all("nav button").forEach((b, j) => (b.onclick = () => switchTab(j)));
  all("[data-measure]").forEach(
    (b) =>
      (b.onclick = () => {
        measure = b.dataset.measure;
        all("[data-measure]").forEach((a) =>
          a.classList.toggle("active", a === b),
        );
        draw();
      }),
  );
  all("[data-set]").forEach(
    (b) =>
      (b.onclick = () => {
        selected = b.dataset.set === "selected";
        filter();
      }),
  );
  $("all").onclick = () => jump(null, null, true);
  $("why").onclick = () => switchTab(3);
  $("readbrief").onclick = () => switchTab(4);
  document.addEventListener("click", (e) => {
    const row = e.target.closest("[data-i]"),
      g = e.target.closest("[data-group]"),
      day = e.target.closest("[data-day]");
    if (row) detail(+row.dataset.i);
    if (g) jump("group", g.dataset.group, false);
    if (day) jump("day", day.dataset.day, true);
  });
  $("search").oninput = filter;
  [...fields, "sort"].forEach((k) => ($(k).onchange = filter));
  $("clear").onclick = () => {
    reset();
    filter();
  };
  $("next").onclick = () => {
    page++;
    render();
  };
  $("prev").onclick = () => {
    page--;
    render();
  };
  $("close").onclick = () => $("drawer").close();
  $("download").onclick = download;
  window.addEventListener("resize", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (!tab) draw();
    }, 100);
  });
  changeScope();
}
start().catch((error) => {
  $("loading").hidden = false;
  $("loading").textContent =
    "Unable to load the review. Extract the whole ZIP and open index.html in a current Chrome, Edge, Firefox or Safari browser. (" +
    (error && error.message ? error.message : String(error)) +
    ")";
  console.error(error);
});
