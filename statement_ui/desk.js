// The financial results come from Python. This component manages display and input.
const icons = {
  logo: "M4 18V11m7 7V5m7 13V8",
  home: "M3 4h7v7H3zM14 4h7v4h-7zM3 15h7v5H3zM14 12h7v8h-7z",
  list: "M4 6h16M4 12h16M4 18h16",
  review: "M21 11v1a9 9 0 1 1-5.4-8.2M8 11l4 4 9-10",
  up: "M12 16V3m-5 5 5-5 5 5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
  down: "M12 3v13m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
  calendar: "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 3v4m10-4v4M3 10h18",
  chevron: "m6 9 6 6 6-6",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  wallet:
    "M19 8V5a2 2 0 0 0-2-2L5 5q-2 .5-2 3v10a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V10a2 2 0 0 0-2-2H4m17 4h-5a2 2 0 0 0 0 4h5",
  in: "M18 6 6 18M6 8v10h10",
  out: "M6 18 18 6M8 6h10v10",
  net: "M3 17 9 11l4 4 8-10M15 5h6v6",
  filters: "M3 7h3m4 0h11M3 17h11m4 0h3M6 5h4v4H6zM14 15h4v4h-4z",
  house: "m3 10 9-7 9 7v10h-6v-7H9v7H3z",
  bag: "M4 7h16l1 14H3zM9 9V6a3 3 0 0 1 6 0v3",
  basket: "M3 9h18l-3 11H6zM7 9l4-6m6 6-4-6m-3 10v3m4-3v3",
  food: "M5 3v6q0 3 3 3t3-3V3m-3 0v18M19 3v18m0-18q-5 3-4 11h4",
  bolt: "m14 2-11 12h8l-1 8 11-12h-8z",
  transfer: "M3 7h17l-4-4m5 14H4l4 4",
  train: "M8 3h8q3 0 3 3v9q0 3-3 3H8q-3 0-3-3V6q0-3 3-3M5 11h14m-10 3h.1m5.9 0h.1M9 18l-3 3m9-3 3 3",
  tag: "M3 3h9l9 9-9 9-9-9z M8 8h.1",
  x: "M6 6l12 12M6 18 18 6",
  search: "M17 17l4 4M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3",
  edit: "m14 6 4 4M4 16 17 3l4 4-13 13-5 1z",
  pay: "M3 6h18v13H3zM3 11h18m-14 4h3",
  check: "m4 12 5 5L20 6",
  alert: "M12 8v5m0 3v.2M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0",
  file: "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h6",
  right: "m9 5 7 7-7 7",
  left: "m15 5-7 7 7 7",
  bars: "M5 20v-6m7 6V4m7 16V9",
};
const icon = (key, size = 18) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key] || icons.tag}"/></svg>`;
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const shortDate = (s, year = false) =>
  new Date(s + "T00:00:00").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    ...(year ? { year: "numeric" } : {}),
  });
const range = (from, to) =>
  from === to
    ? shortDate(to, true)
    : shortDate(from, from.slice(0, 4) !== to.slice(0, 4)) + " – " + shortDate(to, true);
const colors = ["#078372", "#7682df", "#eda552", "#5ca4d9", "#db809c", "#a0acba"];
const symbols = { INR: "₹", USD: "$", GBP: "£", EUR: "€" };
const categories = [
  "Rent",
  "Food",
  "Groceries",
  "Transport",
  "Shopping",
  "Utilities",
  "Bank fees",
  "Salary",
  "Refund",
  "Transfer",
  "Previous month settlement",
  "Uncategorized",
];
const pretty = (s) => s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const hint = (message) => `<div class="empty">${esc(message)}</div>`;
const btn = (id, label, iconName = "", cls = "") =>
  `<button type="button" class="${cls}" data-do="${id}" aria-label="${esc(label)}">${iconName ? icon(iconName, 17) : ""}${esc(label)}</button>`;
const select = (id, label, options, current) =>
  `<label>${esc(label)}<select id="${id}">${options.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(current) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`;

export default function render({ data: d, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector("#desk");
  if (!root) return;
  const $ = (selector) => root.querySelector(selector);
  const prev = root.__deskState;
  const u = (root.__deskState =
    prev?.token === d.token
      ? prev
      : {
          token: d.token,
          page: "overview",
          chart: d.balances?.length ? "balance" : "flow",
          grain: "daily",
          ledger: "all",
          search: "",
          category: "",
          pageNo: 0,
          sort: "date",
          dir: -1,
          spendMode: "all",
        });
  u.busy = false;
  const s = d.summary || {},
    cur = s.currency,
    symbol = symbols[cur] || cur + " ";
  const money = (raw, sign = false) => {
    if (raw == null) return "—";
    const [whole, frac = ""] = String(raw).replace(/^-/, "").split(".");
    const amount = BigInt(whole).toLocaleString(cur === "INR" ? "en-IN" : "en-US");
    const suffix = frac.replace(/0+$/, "");
    return (
      (Number(raw) < 0 ? "−" : sign && Number(raw) > 0 ? "+" : "") +
      symbol +
      amount +
      (suffix ? "." + suffix.padEnd(2, "0") : "")
    );
  };
  const send = (kind, props = {}) => {
    if (u.busy) return;
    u.busy = true;
    root.classList.add("busy");
    setTriggerValue("action", { kind, token: d.token, ...props });
  };
  root.classList.remove("busy");
  const rows = d.rows || [],
    options = d.options || [],
    byId = new Map(rows.map((r) => [r.id, r]));
  const opts = new Map(options.map((r) => [r.id, r]));
  const categoryIcon = (cat) =>
    new Map([
      ["Rent", "house"],
      ["Shopping", "bag"],
      ["Groceries", "basket"],
      ["Transport", "train"],
      ["Transfer", "transfer"],
      ["Food", "food"],
      ["Utilities", "bolt"],
      ["Salary", "wallet"],
      ["Refund", "in"],
    ]).get(cat) || "tag";
  function stamp(cat) {
    const i = (d.cats || []).findIndex((x) => x[0] === cat);
    const color = colors[i < 0 ? 5 : i % 6];
    return `<span class="stamp" style="background:${color}17;color:${color}">${icon(categoryIcon(cat), 17)}</span>`;
  }
  function header() {
    const pages = [
      ["overview", "home", "Overview"],
      ["transactions", "transfer", "Transactions"],
      ["review", "review", "Review"],
    ];
    return `<header><div class="wrap bar"><div class="brand"><span class="mark"><i></i><i></i><i></i></span>Statement<span>Analytics</span></div>
   ${d.ready ? `<nav>${pages.map(([id, ic, name]) => `<button data-do="nav-${id}" class="${u.page === id ? "active" : ""}">${icon(ic, 17)}${name}${id === "review" && d.pairTotal ? `<b>${d.pairTotal > 99 ? "99+" : d.pairTotal}</b>` : ""}</button>`).join("")}</nav>` : ""}
   <div class="actions">${d.ready ? btn("export", "Export", "down", "outline") : ""}${btn("upload", "Upload CSV", "up", "primary")}</div></div></header>`;
  }
  function title() {
    const heading = { overview: "Overview", transactions: "Transactions", review: "Review" }[u.page];
    const count = d.info.excluded?.length;
    return `<div class="pagehead"><div class="page-name"><h1>${heading}</h1>${d.demo ? '<span class="badge">Demo data</span>' : `<button class="source" data-do="settings">${icon("file", 15)}CSV settings${count ? " · " + count + " excluded" : ""}</button>`}</div>
   <div class="actions">${u.page === "review" ? '<span class="muted">Full statement</span>' : `<button data-do="dates" class="outline">${icon("calendar", 16)}${range(d.start, d.end)}${icon("chevron", 14)}</button>${btn("filters", "Filters", "filters", "outline")}`}</div></div>`;
  }
  function metrics() {
    const count = (n, label) => n + " " + label + (n === 1 ? "" : "s");
    const tiles = [
      ["Net cash flow", s.net_cash_flow, count(rows.length, "transaction"), "net", "hero"],
      ["Money in", s.total_credit, count(s.credit_count, "credit"), "in", "green"],
      ["Money out", s.total_debit, count(s.debit_count, "debit"), "out", "orange"],
      d.latest != null
        ? ["Latest balance", d.latest, "As of " + shortDate(rows.at(-1).date, true), "wallet", "violet"]
        : ["Largest debit", s.highest_debit, "Before repayments", "pay", "violet"],
    ];
    return `<div class="metrics">${tiles.map(([label, value, note, ic, cls]) => `<section class="card metric ${cls}"><div class="metriclabel"><span class="chipicon">${icon(ic, 17)}</span>${label}</div><strong title="${money(value)}">${money(value)}</strong><span>${note}</span>${cls === "hero" ? '<div class="wave"></div>' : ""}</section>`).join("")}</div>`;
  }
  function trend() {
    const balance = u.chart === "balance";
    return `<section class="card trend"><div class="heading"><h2>${balance ? "Balance trend" : "Cash flow"}</h2>
    <div class="switch">${d.balances.length ? btn("balance", "Balance", "", balance ? "selected" : "") : ""}${btn("flow", "Cash flow", "", !balance ? "selected" : "")}</div></div>
    ${!balance ? `<div class="chart-meta"><span><i class="dot" style="background:${colors[0]}"></i>In</span><span><i class="dot" style="background:${colors[2]}"></i>Out</span><button data-do="grain">${u.grain === "daily" ? "Daily" : "Monthly"} ${icon("chevron", 14)}</button><button data-do="figures">View figures</button></div>` : ""}
    <div id="chart" class="${balance ? "" : "short"}" tabindex="0" aria-label="${balance ? "Recorded balances" : "Cash flow"}. Use left and right arrows for values."></div>
   </section>`;
  }
  function breakdown() {
    if (!d.cats.length)
      return `<section class="card breakdown"><h2>Spending by category</h2>${hint("No expenses in this period.")}</section>`;
    const parts = d.cats.length > 6 ? [...d.cats.slice(0, 5), ["Other", d.other]] : d.cats;
    const total = Number(s.adjusted_debit);
    let offset = 0;
    const arcs = parts
      .map(([name, v], i) => {
        const part = (Number(v) / total) * 100,
          gap = parts.length > 1 ? Math.min(0.57, part * 0.2) : 0;
        const str = `<circle cx="60" cy="60" r="51" pathLength="100" fill="none" stroke="${colors[i]}" stroke-width="15" stroke-dasharray="${part - gap} ${100 - part + gap}" stroke-dashoffset="${-offset}" transform="rotate(-90 60 60)"><title>${esc(name)} · ${money(v)}</title></circle>`;
        offset += part;
        return str;
      })
      .join("");
    return `<section class="card breakdown"><div class="heading"><h2>Spending by category</h2><button title="See all categories" aria-label="See all categories" data-do="categories" class="iconbtn">${icon("arrow", 19)}</button></div>
    <div class="distribution"><div class="ring"><svg viewBox="0 0 120 120" role="img" aria-label="Spending breakdown">${arcs}</svg><div><small>${d.pairs.length ? "Adjusted" : "Total spent"}</small><strong>${money(s.adjusted_debit)}</strong></div></div>
    <div class="legend">${parts.map(([name, v], i) => `<button data-do="cat" data-i="${i}" class="legendrow"><i class="dot" style="background:${colors[i]}"></i><span>${esc(name)}</span><b>${money(v)}</b></button>`).join("")}</div></div>
    <div class="footnote">${d.pairs.length ? `${money(s.repayment_debit)} excluded for confirmed repayments` : `${s.debit_count} ${s.debit_count === 1 ? "payment" : "payments"} across ${d.cats.length} ${d.cats.length === 1 ? "category" : "categories"}`}</div></section>`;
  }
  const titleFor = (r) =>
    r.name ||
    (r.category === "Uncategorized"
      ? Number(r.amount) < 0
        ? "Payment"
        : Number(r.amount) > 0
          ? "Credit"
          : "Transaction"
      : r.category);
  function expenseList() {
    const ranked = d.top.map((id) => byId.get(id)).filter((r) => r.major);
    return `<section class="card expense"><div class="heading"><h2>Largest expenses</h2><div class="actions">${btn("filters", "Min. " + money(d.min), "filters", "outline compact")}<button data-do="all-expenses" class="textbtn">View all ${icon("arrow", 16)}</button></div></div>
    ${
      !ranked.length
        ? hint("No expenses reach this minimum. Change the amount under Filters.")
        : `<div class="gridrow th"><span>Transaction</span><span>Date</span><span>Category</span><span>Share of spending</span><span>Amount</span></div>
    ${ranked
      .map((r) => {
        const pct = (-Number(r.amount) / Number(s.adjusted_debit)) * 100;
        return `<button class="gridrow tr" data-do="edit" data-id="${r.id}"><span class="identity">${stamp(r.category)}<span>${esc(titleFor(r))}${!r.name ? `<small> #${r.id}</small>` : ""}</span></span><span>${shortDate(r.date, true)}</span><span>${esc(r.category)}</span>
      <span class="share"><i><b style="width:${pct}%"></b></i>${pct.toFixed(1)}%</span><strong>${money(r.amount.slice(1))}</strong></button>`;
      })
      .join("")}`
    }</section>`;
  }
  function spending() {
    const b = d.spending,
      personal = u.spendMode === "personal",
      part = b[u.spendMode];
    const pct = (v) => (v == null ? "—" : v.replace(/\.?0+$/, "") + "%");
    const band = (name, text, color) => {
      const x = part[name];
      return `<button class="split-row" data-do="band-${name}">
        <span><i class="dot" style="background:${color}"></i>${text}<small>${x.count} ${x.count === 1 ? "payment" : "payments"}</small></span>
        <strong>${money(x.amount)}</strong><b>${pct(x.ofFunds)}</b><span>${pct(x.ofSpending)}</span></button>`;
    };
    return `<div class="analysis-row">
      <section class="card split"><div class="heading"><h2>Spending by amount</h2>
        <div class="switch">${btn("spend-all", "All payments", "", personal ? "" : "selected")}${btn("spend-personal", "Personal only", "", personal ? "selected" : "")}</div></div>
        <div class="split-bar" aria-hidden="true"><i style="width:${part.below.ofSpending || 0}%"></i><i style="width:${part.above.ofSpending || 0}%"></i></div>
        <div class="split-row split-head"><button class="textbtn" data-do="filters">${icon("filters", 14)}Threshold</button><span>Amount</span><span>${personal ? "Of budget" : "Of funds"}</span><span>Of spending</span></div>
        ${band("below", "Below " + money(d.min), colors[1])}
        ${band("above", money(d.min) + " and above", colors[0])}
        <small>${personal ? "Personal budget" : b.custom == null ? "Adjusted money in" : "Selected funds"} ${money(part.base)} · ${personal ? "Personal spending" : "Adjusted spending"} ${money(part.total)}. Select a row to see payments.</small>
      </section>
      <section class="card budget"><div class="heading"><h2>Personal budget</h2>${btn("budget", "Set funds", "edit", "textbtn")}</div>
        <div><span>${b.custom == null ? "Adjusted money in" : "Selected funds"}</span><strong>${money(b.funds)}</strong></div>
        <div><button class="textbtn" data-do="fixed-list">${b.fixedCount ? "Fixed payments (" + b.fixedCount + ")" : "Mark fixed payments"} ${icon("arrow", 14)}</button><strong>${money(b.fixed)}</strong></div>
        ${Number(b.reserve) ? `<div><span>Unpaid bills set aside</span><strong>${money(b.reserve)}</strong></div>` : ""}
        <div class="subtotal"><span>Available for personal use</span><strong>${money(b.personalBudget)}</strong></div>
        <div><button class="textbtn" data-do="personal-list">Personal spending ${icon("arrow", 14)}</button><strong>${money(b.personalSpent)}</strong></div>
        <div class="budget-rest ${Number(b.remaining) < 0 ? "over" : ""}"><span>${Number(b.remaining) < 0 ? "Over budget" : "Left to spend"}</span><strong>${money(b.remaining.replace(/^-/, ""))}</strong></div>
      </section></div>`;
  }
  function overview() {
    return metrics() + `<div class="charts">${trend()}${breakdown()}</div>` + spending() + expenseList();
  }
  function ledger() {
    return `<section class="card ledger"><div class="tools"><div class="search">${icon("search")}<input id="query" type="search" placeholder="Search transactions" aria-label="Search transactions" value="${esc(u.search)}"></div>
    ${select(
      "side",
      "",
      [
        ["all", "All transactions"],
        ["in", "Money in"],
        ["out", "Money out"],
        ["spend", "Adjusted spending"],
        ["major", "Expenses ≥ " + money(d.min)],
        ["minor", "Expenses < " + money(d.min)],
        ["fixed", "Fixed payments"],
        ["personal", "Personal spending"],
        ["personal-minor", "Personal < " + money(d.min)],
        ["personal-major", "Personal ≥ " + money(d.min)],
        ["large", "All ≥ " + money(d.min)],
        ["repaid", "Confirmed pairs"],
      ],
      u.ledger,
    )}
    ${select("cat-filter", "", [["", "All categories"], ...[...new Set(rows.map((r) => r.category))].sort().map((v) => [v, v])], u.category)}
    ${!d.demo ? btn("reveal", d.reveal ? "Hide descriptions" : "Show descriptions", "lock", "textbtn") : ""}</div>
    <div id="records"></div></section>`;
  }
  function table() {
    const filters = {
      all: (r) => true,
      in: (r) => Number(r.amount) > 0,
      out: (r) => Number(r.amount) < 0,
      spend: (r) => Number(r.amount) < 0 && !r.pair,
      major: (r) => r.major,
      minor: (r) => Number(r.amount) < 0 && !r.pair && !r.major,
      fixed: (r) => r.fixed,
      personal: (r) => Number(r.amount) < 0 && !r.pair && !r.fixed,
      "personal-minor": (r) => Number(r.amount) < 0 && !r.pair && !r.fixed && !r.major,
      "personal-major": (r) => r.major && !r.fixed,
      large: (r) => r.large,
      repaid: (r) => !!r.pair,
    };
    const filtered = rows.filter(
      (r) =>
        filters[u.ledger](r) &&
        (!u.category || u.category === r.category) &&
        [r.id, r.category, r.name, r.date, r.amount, r.balance]
          .join(" ")
          .toLowerCase()
          .includes(u.search.trim().toLowerCase()),
    );
    filtered.sort(
      (a, b) =>
        u.dir *
        (u.sort === "date"
          ? a.date.localeCompare(b.date) ||
            (d.info.settings.balance === "descending" ? b.id - a.id : a.id - b.id)
          : Number(a.amount) - Number(b.amount)),
    );
    const size = 15;
    u.pageNo = Math.min(u.pageNo, Math.max(0, Math.ceil(filtered.length / size) - 1));
    const start = u.pageNo * size;
    const sort = (value, name) =>
      `<button class="sort" data-do="sort-${value}">${name} ${u.sort === value ? (u.dir === 1 ? "↑" : "↓") : "↕"}</button>`;
    $("#records").innerHTML =
      `<div class="gridrow th"><span>Transaction</span>${sort("date", "Date")}<span>Category</span><span>Balance</span>${sort("amount", "Amount")}</div>
  ${filtered
    .slice(start, start + size)
    .map(
      (r) => `<button class="gridrow tr" data-do="edit" data-id="${r.id}">
   <span class="identity">${stamp(r.category)}<span>${esc(titleFor(r))}<small> #${r.id}${r.pair ? " · Paired" : r.fixed ? " · Fixed" : ""}</small></span></span>
   <span>${shortDate(r.date, true)}</span><span>${esc(r.category)}</span><span>${money(r.balance)}</span>
   <strong class="${Number(r.amount) > 0 ? "credit" : ""}">${money(r.amount, true)}</strong></button>`,
    )
    .join("")}
  ${!filtered.length ? hint("No transactions match these filters.") : ""}
   <div class="pager"><span>${filtered.length ? start + 1 : 0}–${Math.min(filtered.length, start + size)} of ${filtered.length}</span>
    ${btn("clear", "Reset search", "", "textbtn")}<button aria-label="Previous page" data-do="prev" ${start === 0 ? "disabled" : ""}>${icon("left")}</button>
    <button aria-label="Next page" data-do="next" ${start + size >= filtered.length ? "disabled" : ""}>${icon("right")}</button></div>`;
  }
  function review() {
    const pair = (a, b, confirmed, reason, days, ambiguous) => {
      const paid = opts.get(a),
        received = opts.get(b);
      const leg = (row, label) =>
        `<div class="leg"><small>${label} · #${row.id}</small>${shortDate(row.date, true)}${row.name ? `<small class="leg-name">${esc(row.name)}</small>` : ""}</div>`;
      const gap =
        days === 0
          ? d.info.settings.balance
            ? "Same day"
            : "Same day · verify order"
          : days + (days === 1 ? " day" : " days");
      return `<div class="pair">
        <div class="match-amount"><strong>${money(received.amount)}</strong><small>${reason}</small>${ambiguous ? "<small class='multiple'>Multiple options</small>" : ""}</div>
        <div class="pair-dates">${leg(paid, "Paid")}${icon("arrow", 15)}${leg(received, "Received")}</div>
        <small class="gap">${gap}</small>
        <div class="actions">${confirmed ? "" : `<button class="textbtn" data-do="dismiss" data-d="${a}" data-c="${b}">Dismiss</button>`}
          <button class="outline" data-do="${confirmed ? "undo" : "confirm"}" data-d="${a}" data-c="${b}">${confirmed ? "Undo" : "Confirm pair"}</button></div>
      </div>`;
    };
    const start = d.pairPage * d.pairSize;
    const label = {
      shared_reference: "Shared reference",
      credit_description: "Return wording",
      amount_only: "Equal amount only",
    };
    return `<section class="card review"><div class="heading"><h2>Repayments</h2><div class="actions">${!d.demo ? btn("reveal", d.reveal ? "Hide descriptions" : "Show descriptions", "lock", "textbtn") : ""}${btn("pair", "Match manually", "transfer", "outline")}</div></div>
   <p>Only confirmed pairs change adjusted totals. Bank totals and exports always include both transactions.</p>
   <div class="adjusted">${[
     ["Adjusted outflow", s.adjusted_debit],
     ["Adjusted inflow", s.adjusted_credit],
     ["Adjusted net", s.adjusted_net_flow],
   ]
     .map(([t, v]) => `<div>${t}<strong>${money(v)}</strong></div>`)
     .join("")}</div>
   <p>Totals for ${range(d.start, d.end)} · Matching covers the full statement.</p>
   <h2 class="match-title">Confirmed · ${d.pairs.length}</h2>
   ${d.pairs.map(([a, b]) => pair(a, b, true, "Confirmed", Math.round((Date.parse(opts.get(b).date) - Date.parse(opts.get(a).date)) / 86400000), false)).join("")}
   </section>
   <section class="card review"><div class="heading"><h2>Possible pairs · ${d.pairTotal}</h2>
   ${d.ignoredCount ? btn("restore-ignored", "Restore dismissed (" + d.ignoredCount + ")", "", "textbtn") : ""}</div>
   <p>Each row links a payment to an equal credit on the same or a later date. Options may overlap. Confirm only money you know was returned.</p>
   <form id="pair-find">
      <label>Exact amount (${cur})<input id="pair-amount" inputmode="decimal" type="text" placeholder="All amounts" value="${esc(d.pairAmount)}"></label>
      ${select(
        "pair-days",
        "Time between payments",
        [
          ["", "Any time"],
          ["0", "Same day"],
          ["1", "Within 1 day"],
          ["7", "Within 7 days"],
          ["30", "Within 30 days"],
        ],
        d.pairDays ?? "",
      )}
      <button class="primary">Find pairs</button>${btn("clear-pair-filter", "Reset", "", "textbtn")}
   </form>
   ${d.matchWarning ? "<p>Reference and description checks were unavailable. Review amounts and dates carefully.</p>" : ""}
   ${d.candidates.map((m) => pair(m.d, m.c, false, label[m.evidence], m.days, m.ambiguous)).join("") || hint("No possible pairs for these filters.")}
   ${
     d.pairTotal > d.pairSize
       ? `<div class="pager"><span>${start + 1}–${start + d.candidates.length} of ${d.pairTotal} options</span>
    <button aria-label="Previous options" data-do="pair-prev" ${!start ? "disabled" : ""}>${icon("left")}</button>
    <button aria-label="Next options" data-do="pair-next" ${start + d.candidates.length >= d.pairTotal ? "disabled" : ""}>${icon("right")}</button></div>`
       : ""
   }</section>
   <section class="card review"><div class="heading"><h2>Categories</h2>${btn("nav-transactions", "Open transactions", "edit", "outline")}</div>
   <p>Select any transaction to change its category. Your edits last until you replace the statement, change import settings or reload the app.</p></section>
   ${report()}`;
  }
  function report() {
    const i = d.info;
    return `<details class="card report"><summary>Import report ${i.count != null ? "· " + i.count + " records" : ""}</summary>
   ${i.encoding ? `<p>${esc(i.encoding)} · Header record ${i.header} · ${i.rejected} rejected while reading the CSV</p>` : ""}
   ${i.notes.map((x) => `<p>${esc(x)}</p>`).join("")}
   ${i.issues.map((x) => `<p>${esc(pretty(x.code))} · ${esc(pretty(x.field))} · ${x.count} ${x.records.length ? "(records " + x.records.join(", ") + (x.records.length < x.count ? ", …" : "") + ")" : ""}</p>`).join("")}
   ${Object.keys(i.mapped).length ? `<p>${Object.keys(i.mapped).map(pretty).join(" · ")}</p>` : ""}</details>`;
  }

  function draw() {
    const node = $("#chart");
    if (!node) return;
    const balance = u.chart === "balance",
      raw = balance ? d.balances : d[u.grain];
    if (!raw.length) {
      node.innerHTML = hint("No activity in this date range.");
      return;
    }
    const w = node.clientWidth,
      h = node.clientHeight;
    if (w < 120 || h < 60) return;
    let lo = Infinity,
      hi = -Infinity;
    for (const row of raw)
      for (const n of row.slice(1)) {
        lo = Math.min(lo, +n);
        hi = Math.max(hi, +n);
      }
    if (!balance) lo = 0;
    if (hi === lo) {
      lo = Math.min(0, lo);
      hi = Math.max(1, hi);
    }
    let step = (hi - lo) / 4,
      unit = 10 ** Math.floor(Math.log10(step));
    step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 7.5, 8, 10].find((n) => n * unit >= step) * unit || 10 * unit;
    let bottom = Math.floor(lo / step) * step,
      top = Math.ceil(hi / step) * step;
    if (bottom === top) top = bottom + step;
    const left = cur === "INR" ? 59 : 72,
      right = 15,
      t = 12,
      bottomY = h - 32,
      width = w - left - right;
    const x = (i) =>
      left + width * (balance ? (raw.length === 1 ? 0.5 : i / (raw.length - 1)) : (i + 0.5) / raw.length);
    const y = (v) => t + ((top - Number(v)) / (top - bottom)) * (bottomY - t);
    const xlabel = (i) =>
      raw[i][0].length === 7
        ? new Date(raw[i][0] + "-01T00:00:00").toLocaleString("en-GB", { month: "short", year: "2-digit" })
        : shortDate(raw[i][0]);
    const fmt = (n) =>
      symbol +
      Number(n.toPrecision(4)).toLocaleString("en-US", { notation: "compact", maximumSignificantDigits: 3 });
    let el = `<defs><linearGradient id="shade" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#15a98a" stop-opacity=".21"/><stop offset="100%" stop-color="#15a98a" stop-opacity=".015"/></linearGradient></defs>`;
    const n = Math.min(12, Math.round((top - bottom) / step));
    for (let i = 0; i <= n; i++) {
      const v = bottom + step * i,
        yy = y(v);
      el += `<path d="M${left} ${yy}H${w - right}" stroke="#dfe6e9" stroke-dasharray="3 4"/><text x="${left - 12}" y="${yy + 4}" text-anchor="end">${esc(fmt(v))}</text>`;
    }
    const ticks = Math.min(raw.length, Math.max(2, Math.floor(width / 78)));
    for (let j = 0; j < ticks; j++) {
      const i = ticks === 1 ? 0 : Math.round((j * (raw.length - 1)) / (ticks - 1));
      el += `<text x="${Math.min(x(i), w - 26)}" y="${h - 4}" text-anchor="middle">${xlabel(i)}</text>`;
    }
    if (balance) {
      // One point per recorded balance, in statement order for matching dates.
      const points = raw.map((row, i) => [x(i), y(row[1])]);
      const path = "M" + points.map((p) => p.join(",")).join("L");
      const last = points.at(-1);
      el += `<path d="${path} L${last[0]} ${bottomY} L${points[0][0]} ${bottomY} Z" fill="url(#shade)"/>
     <path d="${path}" fill="none" stroke="#078673" stroke-linejoin="round" stroke-width="2.7"/>
     <circle cx="${last[0]}" cy="${last[1]}" r="8" fill="#088574" opacity=".13"/>
     <circle cx="${last[0]}" cy="${last[1]}" r="4.5" fill="#078673" stroke="white" stroke-width="2"/>`;
    } else {
      const bw = Math.max(0.25, Math.min(32, (width / raw.length) * 0.34));
      raw.forEach((r, i) => {
        for (let k = 1; k <= 2; k++)
          el += `<rect x="${x(i) + (k === 1 ? -bw - 1 : 1)}" y="${y(r[k])}" width="${bw}" height="${Math.max(0, bottomY - y(r[k]))}" rx="${Math.min(3, bw / 3)}" fill="${k === 1 ? colors[0] : colors[2]}"/>`;
      });
    }
    node.innerHTML = `<svg width="${w}" height="${h}" aria-hidden="true">${el}<g id="cross"></g></svg><div class="tip" hidden></div>`;
    let pos = raw.length - 1;
    const hover = (i) => {
      pos = Math.min(raw.length - 1, Math.max(0, i));
      const xx = x(pos),
        row = raw[pos],
        yy = y(row[1]);
      $("#cross").innerHTML =
        `<path stroke="#77938c" stroke-dasharray="3 4" d="M${xx} ${t}V${bottomY}"/>${balance ? `<circle cx="${xx}" cy="${yy}" r="5" stroke="white" stroke-width="2" fill="#078673"/>` : ""}`;
      const tip = $(".tip");
      tip.textContent =
        (row[0].length === 7 ? row[0] : shortDate(row[0], true)) +
        "   ·   " +
        (balance ? money(row[1]) : "In " + money(row[1]) + " / Out " + money(row[2]));
      tip.hidden = false;
      tip.style.left = Math.max(0, Math.min(w - tip.offsetWidth, xx - tip.offsetWidth / 2)) + "px";
      tip.style.top = (balance && yy > 58 ? yy - 48 : t + 8) + "px";
    };
    node.onpointermove = (e) =>
      hover(
        Math.round(
          ((e.clientX - node.getBoundingClientRect().left - left) / width) *
            (balance ? raw.length - 1 : raw.length) -
            (balance ? 0 : 0.5),
        ),
      );
    node.onpointerleave = node.onblur = () => {
      $("#cross").innerHTML = "";
      $(".tip").hidden = true;
    };
    node.onkeydown = (e) => {
      if (["ArrowRight", "ArrowLeft"].includes(e.key)) {
        e.preventDefault();
        hover(pos + (e.key === "ArrowRight" ? 1 : -1));
      }
    };
  }
  function footerReview(i) {
    const pending = i.pending || [],
      removed = i.excluded || [];
    if (!pending.length && !removed.length) return "";
    const choice = (id, checked) =>
      `<label class="exclude"><input type="checkbox" data-exclude="${id}" ${checked ? "checked" : ""}>Exclude record ${id}</label>`;
    const restore = removed.length
      ? `<div class="restore"><strong>Excluded records</strong><p>Uncheck a record to restore it and run the checks again.</p>${removed.map((id) => choice(id, true)).join("")}</div>`
      : "";
    if (!pending.length) return restore;
    const preview = (i.preview || [])
      .map(({ record, cells }) => {
        const entries = Object.entries(cells);
        const detail = entries.length
          ? entries.map(([key, value]) => `<span><b>${esc(pretty(key))}</b> ${esc(value)}</span>`).join("")
          : "All preview fields are blank. Check the original CSV.";
        return `<div class="flagged">${choice(record, false)}<div class="cells">${detail}</div></div>`;
      })
      .join("");
    return `<section class="end-review">
      <h2>Review the last ${pending.length === 1 ? "record" : "records"}</h2>
      <p>${pending.length === 1 ? "Record" : "Records"} ${pending.join(", ")} failed the date and amount checks. They may be totals or notes from your bank.</p>
      ${
        preview
          ? `<p>Tick only totals or notes. If a row is a payment, correct it in a copy of the CSV instead.</p>
         ${preview}<button type="submit" name="hide-preview" class="textbtn">Hide rows and clear new selections</button>`
          : `<button type="submit" name="preview" class="outline">${icon("lock", 15)}Show rows locally</button>
         <small>May show private details. Nothing is excluded automatically.</small>`
      }
    </section>${restore}`;
  }
  function settings() {
    const i = d.info,
      values = i.settings,
      need = i.needs;
    const controls = {
      century: select(
        "century",
        "Two-digit years",
        [
          ["", "Choose the century"],
          ["20", "20xx (26 means 2026)"],
          ["19", "19xx (96 means 1996)"],
        ],
        values.century,
      ),
      order: select(
        "order",
        "Numeric dates",
        [
          ["", "Detect automatically"],
          ["DMY", "Day / month / year"],
          ["MDY", "Month / day / year"],
        ],
        values.order,
      ),
      number: select(
        "number",
        "Number format",
        [
          ["", "Automatic (decimal point)"],
          ["western", "1,234,567.89"],
          ["indian", "12,34,567.89"],
          ["european", "1.234.567,89"],
        ],
        values.number,
      ),
      currency: select(
        "currency",
        "Currency",
        [["", "Use statement"], ...d.currencies.map((x) => [x, x])],
        values.currency,
      ),
      blanks: select(
        "blanks",
        "Blank debit or credit",
        [
          ["", "Detect opposite sides"],
          ["zero", "Treat blanks as zero"],
          ["strict", "Require both sides"],
        ],
        values.blanks,
      ),
      sign: select(
        "sign",
        "Positive amounts mean",
        [
          ["", "Choose direction"],
          ["positive_credit", "Money received"],
          ["positive_debit", "Money paid"],
        ],
        values.sign,
      ),
      direction: select(
        "direction",
        "Dr / Cr describes",
        [
          ["", "Verify direction"],
          ["yes", "Transaction direction"],
        ],
        values.direction,
      ),
      balance: select(
        "balance",
        "Check balances",
        [
          ["", "Skip reconciliation"],
          ["ascending", "Oldest record first"],
          ["descending", "Newest record first"],
        ],
        values.balance,
      ),
      delimiter: select(
        "delimiter",
        "CSV separator",
        [
          ["", "Automatic"],
          [",", "Comma"],
          [";", "Semicolon"],
          ["\t", "Tab"],
          ["|", "Pipe"],
        ],
        values.delimiter,
      ),
      header: `<label>Header record<input id="header" placeholder="Automatic" type="number" min="1" step="1" value="${esc(values.header)}"></label>`,
    };
    const prompts = {
      structure: "Check the header row and separator, or choose another CSV.",
      mapping: "Choose the transaction date and amount columns below.",
      century: "Confirm the century for short years in this file.",
      order: "Choose how to read dates such as 03/04/2026.",
      dates: "Check the date fields. Supported examples include 2026-05-31, 31/05/2026 and 31-May-26.",
      number: "Choose the number format that matches this file.",
      currency: "Confirm the currency used in your statement.",
      blanks: "Does a blank opposite a debit or credit mean zero?",
      sign: "Tell us what positive amounts represent.",
      direction: "Confirm that Dr / Cr indicates the direction of the payment.",
      empty: "No transactions found. Check your header row.",
      rejected: `${i.rejected} records have a different number of columns. Check records ${i.badRows?.join(", ")} before continuing.`,
      check: "Check the flagged rows in the import report before continuing.",
    };
    const immediate =
      need.includes("structure") || need.includes("rejected") || need.includes("empty")
        ? ["delimiter", "header"]
        : need.filter((k) => controls[k]);
    if (need.includes("dates")) immediate.push("order");
    const extra = Object.keys(controls).filter(
      (k) =>
        !immediate.includes(k) &&
        (!["sign", "direction"].includes(k) || i.layout === (k === "sign" ? "amount_only" : "combined")),
    );
    return `<form id="setup">
   ${footerReview(i)}
   ${need
     .filter((k) => k !== "footer")
     .map((k) => `<p>${esc(prompts[k])}</p>`)
     .join("")}
   ${d.ready ? "<p>Applying import settings clears your edits and date filters.</p>" : ""}
   <div class="fields">${immediate.map((k) => controls[k]).join("")}</div>
   ${i.columns.length ? `<details ${need.includes("mapping") ? "open" : ""}><summary>Column mapping</summary><div class="fields">${d.fields.map((k) => select("map-" + k, pretty(k), [[":auto", "Auto" + (i.mapped[k] ? " · " + i.mapped[k] : "")], [":off", "Ignore"], ...i.columns.map((x) => [x, x])], values.mapping?.[k] === null ? ":off" : (values.mapping?.[k] ?? ":auto"))).join("")}</div></details>` : ""}
   <details ${d.ready ? "open" : ""}><summary>Import settings</summary><div class="fields">${extra.map((k) => controls[k]).join("")}</div></details>
   ${report()}<div class="formfoot">${btn("upload", "Change file", "", "outline")}<button class="primary">${d.ready ? "Apply settings" : "Check statement"}</button></div></form>`;
  }
  function pairOptions() {
    const exact = (v) =>
      v
        .replace(/^-/, "")
        .replace(/(\.\d*?)0+$/, "$1")
        .replace(/\.$/, "");
    const out = Number($("#debit").value),
      r = opts.get(out);
    const credits = options.filter(
      (c) =>
        r &&
        Number(c.amount) > 0 &&
        exact(c.amount) === exact(r.amount) &&
        (c.date > r.date ||
          (c.date === r.date &&
            (d.info.settings.balance === "ascending"
              ? c.id > r.id
              : d.info.settings.balance === "descending"
                ? c.id < r.id
                : true))) &&
        !d.pairs.flat().includes(c.id),
    );
    $("#pair-credits").innerHTML = select(
      "credit",
      "Money returned",
      credits.length ? credits.map((c) => [c.id, recordLabel(c)]) : [["", "No equal credit found"]],
    );
    $("#pair button.primary").disabled = !credits.length;
  }
  const recordLabel = (r) => `${shortDate(r.date, true)} · ${money(r.amount)} · #${r.id}`;
  function modal(name, id) {
    const r = byId.get(id);
    const dialog = $("dialog");
    const common = `<button class="primary">Apply</button>`;
    let title, body;
    if (name === "dates" || name === "filters") {
      title = "Filter statement";
      body = `<form id="filter-form"><div class="fields">${["start", "end"].map((k, i) => `<label>${i ? "To" : "From"}<input id="${k}" required type="date" min="${d.first}" max="${d.last}" value="${d[k]}"></label>`).join("")}
   <label>Threshold (${cur})<input id="min" type="text" inputmode="decimal" value="${d.min}" required></label>
   <label>Top expenses<input id="limit" type="number" min="1" max="100" value="${d.limit}" required></label></div>
   <p>The threshold splits spending into two groups. Payments exactly at the threshold go into the higher group. Funds and unpaid bills are saved per date range.</p>
   <div class="formfoot">${btn("reset", "Reset filters", "", "textbtn")}${common}</div></form>`;
    } else if (name === "fixed-list") {
      title = "Fixed payments";
      const available = rows
        .filter((x) => Number(x.amount) < 0 && !x.pair)
        .sort((x, y) => Number(x.amount) - Number(y.amount));
      body = available.length
        ? `<p>Choose rent, bills and other commitments paid in this period. These reduce the personal budget and stay in total spending.</p>
        <form id="fixed-form">
        <div class="fixed-options">${available
          .map(
            (x) => `<label class="exclude">
        <input type="checkbox" data-fixed-id="${x.id}" ${x.fixed ? "checked" : ""}>
        <span>${esc(titleFor(x))}<small>${shortDate(x.date, true)} · #${x.id}</small></span>
        <strong>${money(x.amount.slice(1))}</strong></label>`,
          )
          .join("")}</div>
        <div class="formfoot">${btn("close", "Cancel", "", "textbtn")}<button class="primary">Save fixed payments</button></div></form>`
        : hint("No payments in this period.");
    } else if (name === "budget") {
      title = "Set funds for this period";
      body = `<form id="budget-form">
        <p>${range(d.start, d.end)} · ${cur}</p>
        <label>Starting funds (${cur})<input id="funds" type="text" inputmode="decimal" autocomplete="off" placeholder="Use adjusted credits · ${money(s.adjusted_credit)}" value="${esc(d.spending.custom)}"></label>
        <p>Enter the amount you want to track, such as 24300. Leave it blank to use credits after confirmed repayments. A custom amount replaces those credits.</p>
        <label>Set aside for unpaid bills (${cur})<input id="reserve" type="text" inputmode="decimal" autocomplete="off" value="${esc(d.spending.reserve)}"></label>
        <p>Only include bills you still owe. For payments already made, open the transaction and mark it as fixed. Each payment counts once.</p>
        <div class="formfoot">${btn("auto-budget", "Use credits and clear bills", "", "textbtn")}<button class="primary">Apply</button></div></form>`;
    } else if (name === "export") {
      title = "Export statement";
      body = `<p>${rows.length} transactions · ${range(d.start, d.end)}</p>
    ${d.info.excluded?.length ? `<p>Excluded at import · ${d.info.excluded.join(", ")}</p>` : ""}
    <p>Includes the original date, debit, credit and balance for this period. Downloaded amounts and dates are still sensitive.</p>
    ${rows.length ? `${btn("csv", "Download CSV", "down", "primary full")}${btn("xlsx", "Download Excel", "down", "outline full")}<small>Excel amounts are stored as text to preserve exact values.</small>` : hint("Select a range with transactions.")}`;
    } else if (name === "upload") {
      title = "Upload statement";
      body = `<label class="drop" tabindex="0">${icon("up", 28)}<strong>Choose a CSV or drop it here</strong><small>Bank statement · Up to 10 MB</small><input type="file" accept=".csv,text/csv" id="file" hidden></label>
     <p class="privacy">${icon("lock", 16)}Processed by the Streamlit server running on your computer.</p>
     ${!d.demo ? `<p>Replacing this file clears your current edits.</p>${btn("demo", "Clear statement and return to demo", "", "textbtn")}` : ""}`;
    } else if (name === "edit" && r) {
      title = "Transaction details";
      body = `<p>${shortDate(r.date, true)} · Record #${id}${r.pair ? " · Paired with #" + r.pair : ""}</p>
     <h2>${money(r.amount, true)}</h2><p class="name">${esc(r.name)}</p>
     ${!d.demo ? btn("reveal", d.reveal ? "Hide descriptions" : "Show descriptions", "lock", "textbtn") : ""}
     <form id="category" data-id="${id}"><label>Category<input id="label" maxlength="60" value="${esc(r.category)}" list="choices" autocomplete="off"></label>
     <datalist id="choices">${categories.map((v) => `<option value="${v}"></option>`).join("")}</datalist>
     ${Number(r.amount) < 0 && !r.pair ? `<label class="exclude"><input type="checkbox" id="fixed" ${r.fixed ? "checked" : ""}>Fixed payment, such as rent or a bill</label><small>Deduct this payment before calculating your personal budget.</small>` : ""}
     <div class="formfoot">${btn("reset-cat", "Use automatic label", "", "textbtn")}<button class="primary">Save changes</button></div></form>`;
    } else if (name === "pair") {
      title = "Match a repayment";
      const debits = options.filter((r) => Number(r.amount) < 0 && !d.pairs.flat().includes(r.id));
      body = debits.length
        ? `<p>Select an outgoing payment and the credit that returned it.</p><form id="pair">${select(
            "debit",
            "Money sent",
            debits.map((r) => [r.id, recordLabel(r)]),
          )}<div id="pair-credits"></div><button class="primary full">Confirm pair</button></form>`
        : hint("No unpaired debits.");
    } else if (name === "settings") {
      title = "Statement settings";
      body = settings();
    } else if (name === "figures") {
      title = "Cash flow by " + (u.grain === "daily" ? "day" : "month");
      body = `<div class="numbers"><table><thead><tr>${["Period", "Count", "Out", "In", "Net", "Adjusted out", "Adjusted in", "Adjusted net"].map((v) => "<th>" + v + "</th>").join("")}</tr></thead><tbody>
      ${d.figures[u.grain].map(([period, n, ...values]) => `<tr><td>${esc(period)}</td><td>${n}</td>${values.map((x) => "<td>" + money(x) + "</td>").join("")}</tr>`).join("")}
      </tbody></table></div>`;
    } else if (name === "categories") {
      title = "Spending by category";
      body =
        d.cats
          .map(
            ([v, a], i) =>
              `<button data-do="category-all" data-i="${i}" class="category-all">${stamp(v)}<span>${esc(v)}</span><b>${money(a)}</b></button>`,
          )
          .join("") || hint("No spending yet.");
    } else return;
    dialog.innerHTML = `<div class="heading"><h2>${title}</h2><button class="iconbtn" data-do="close" aria-label="Close">${icon("x")}</button></div>${body}`;
    dialog.showModal();
    if ($("#end")) dialog.oninput = () => $("#end")?.setCustomValidity("");
    if ($("#debit")) {
      pairOptions();
      $("#debit").onchange = pairOptions;
    }
    if ($("#file")) {
      $("#file").onchange = (e) => upload(e.target.files[0]);
      $(".drop").onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          $("#file").click();
        }
      };
      $(".drop").ondragover = (e) => {
        e.preventDefault();
        $(".drop").classList.add("drag");
      };
      $(".drop").ondragleave = () => $(".drop").classList.remove("drag");
      $(".drop").ondrop = (e) => {
        e.preventDefault();
        upload(e.dataTransfer.files[0]);
      };
    }
  }
  function notice(msg) {
    const node = $("#notice");
    node.textContent = msg;
    node.hidden = false;
    setTimeout(() => (node.hidden = true), 5500);
  }
  function upload(file) {
    if (!file || !file.name.toLowerCase().endsWith(".csv") || !file.size || file.size > 10 * 1024 * 1024) {
      $(".drop small").textContent = "Select a non-empty CSV up to 10 MB.";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      $("dialog").close();
      send("upload", { file: reader.result.split(",")[1] });
    };
    reader.onerror = () => ($(".drop small").textContent = "Could not read this file.");
    reader.readAsDataURL(file);
  }
  function paint() {
    if (d.ready && !d.balances.length) u.chart = "flow";
    root.__observer?.disconnect();
    root.innerHTML =
      header() +
      `<main class="wrap">${
        d.ready
          ? title() + (u.page === "overview" ? overview() : u.page === "transactions" ? ledger() : review())
          : `<section class="card setup"><h1>Finish importing your CSV</h1>${settings()}${btn("demo", "Clear file and return to demo", "", "textbtn")}</section>`
      }
    <footer>${icon("lock", 14)}Local session<span>·</span>${d.demo ? "Fictional sample statement" : d.ready ? btn("demo", "Clear statement", "", "textbtn") : "Import in progress"}</footer></main><dialog></dialog><div id="notice" role="status" hidden></div><div id="working" role="status">Updating…</div>`;
    if ($("#chart")) {
      root.__observer = new ResizeObserver(draw);
      root.__observer.observe($("#chart"));
      draw();
    }
    if ($("#records")) {
      table();
      $("#query").oninput = (e) => {
        u.search = e.target.value;
        u.pageNo = 0;
        table();
      };
      $("#side").onchange = (e) => {
        u.ledger = e.target.value;
        u.pageNo = 0;
        table();
      };
      $("#cat-filter").onchange = (e) => {
        u.category = e.target.value;
        u.pageNo = 0;
        table();
      };
      $("#side").setAttribute("aria-label", "Transaction type");
      $("#cat-filter").setAttribute("aria-label", "Category filter");
    }
  }
  function go(page, filter = "all", category = "") {
    Object.assign(u, {
      page,
      ledger: filter,
      category,
      pageNo: 0,
      search: "",
      sort: filter === "major" ? "amount" : "date",
      dir: filter === "major" ? 1 : -1,
    });
    paint();
    root.scrollIntoView({ block: "start" });
  }
  root.onclick = (e) => {
    if (e.target === $("dialog")) {
      const rect = e.target.getBoundingClientRect();
      if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom)
        e.target.close();
      return;
    }
    const el = e.target.closest("[data-do]");
    if (!el || u.busy) return;
    const a = el.dataset.do,
      i = Number(el.dataset.i);
    if (a.startsWith("nav-")) return go(a.slice(4));
    if (a === "spend-all" || a === "spend-personal") {
      u.spendMode = a === "spend-all" ? "all" : "personal";
      paint();
      return;
    }
    if (a === "band-below" || a === "band-above")
      return go(
        "transactions",
        (u.spendMode === "personal" ? "personal-" : "") + (a === "band-below" ? "minor" : "major"),
      );
    if (a === "fixed-list") return modal("fixed-list");
    if (a === "personal-list") return go("transactions", "personal");
    if (a === "auto-budget") return send("budget", { funds: "", reserve: "" });
    if (a === "all-expenses") return go("transactions", "major");
    if (a === "cat" && i === 5 && d.cats.length > 6) return modal("categories");
    if (a === "cat" || a === "category-all") return go("transactions", "spend", d.cats[i][0]);
    if (a === "balance" || a === "flow") {
      u.chart = a;
      paint();
      return;
    }
    if (a === "grain") {
      u.grain = u.grain === "daily" ? "monthly" : "daily";
      paint();
      return;
    }
    if (a === "prev" || a === "next") {
      u.pageNo += a === "next" ? 1 : -1;
      table();
      return;
    }
    if (a === "clear") return go("transactions");
    if (a.startsWith("sort-")) {
      const k = a.slice(5);
      u.dir = u.sort === k ? -u.dir : -1;
      u.sort = k;
      u.pageNo = 0;
      table();
      return;
    }
    if (a === "close") return $("dialog").close();
    if (a === "reset") return send("filters", { start: d.first, end: d.last, min: "200", top: 10 });
    if (a === "reset-cat") return send("category", { record: $("#category").dataset.id, label: "" });
    if (a === "demo" || a === "reveal") return send(a);
    if (a === "csv" || a === "xlsx") return send("export", { format: a });
    if (a === "clear-pair-filter") return send("pair-filter");
    if (a === "restore-ignored") return send(a);
    if (a === "pair-prev" || a === "pair-next") {
      $("#pair-find").scrollIntoView({ block: "center" });
      return send("pair-filter", {
        amount: d.pairAmount,
        days: String(d.pairDays ?? ""),
        page: d.pairPage + (a === "pair-next" ? 1 : -1),
      });
    }
    if (a === "confirm" || a === "undo" || a === "dismiss")
      return send(a, { debit: el.dataset.d, credit: el.dataset.c });
    modal(a, Number(el.dataset.id));
  };
  root.onsubmit = (e) => {
    e.preventDefault();
    const value = (k) => $("#" + k)?.value || "";
    switch (e.target.id) {
      case "filter-form":
        if (value("start") > value("end")) {
          $("#end").setCustomValidity("Choose an end date on or after the start date.");
          $("#end").reportValidity();
          return;
        }
        return send("filters", {
          start: value("start"),
          end: value("end"),
          min: value("min"),
          top: value("limit"),
        });
      case "category":
        return send("category", {
          record: e.target.dataset.id,
          label: value("label"),
          ...($("#fixed") ? { fixed: $("#fixed").checked } : {}),
        });
      case "fixed-form":
        return send("fixed-payments", {
          records: Array.from(e.target.querySelectorAll("[data-fixed-id]:checked"), (el) =>
            Number(el.dataset.fixedId),
          ),
        });
      case "budget-form":
        return send("budget", { funds: value("funds"), reserve: value("reserve") });
      case "pair-find":
        return send("pair-filter", { amount: value("pair-amount"), days: value("pair-days") });
      case "pair":
        return send("confirm", { debit: value("debit"), credit: value("credit") });
      case "setup": {
        const settings = { mapping: {} };
        for (const k of [
          "order",
          "number",
          "currency",
          "blanks",
          "century",
          "sign",
          "balance",
          "direction",
          "delimiter",
          "header",
        ])
          settings[k] = value(k);
        for (const k of d.fields) {
          const col = value("map-" + k);
          if (col && col !== ":auto") settings.mapping[k] = col === ":off" ? null : col;
        }
        const preview = e.submitter?.name === "preview";
        const excluded =
          e.submitter?.name === "hide-preview"
            ? d.info.excluded
            : Array.from(e.target.querySelectorAll("[data-exclude]:checked"), (el) =>
                Number(el.dataset.exclude),
              );
        return send("settings", { settings, preview, excluded });
      }
    }
  };
  if (!rows.some((r) => r.category === u.category)) u.category = "";
  paint();
  if (d.error) notice(d.error);
  if (d.download && u.download !== d.serial) {
    u.download = d.serial;
    const bytes = Uint8Array.from(atob(d.download), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(
      new Blob([bytes], {
        type:
          d.extension === "csv"
            ? "text/csv"
            : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "filtered_statement." + d.extension;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  return () => root.__observer?.disconnect();
}
