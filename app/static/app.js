"use strict";

const view = document.getElementById("view");
const TITLES = { overview: "Overview", queue: "Priority Queue", map: "Network Map", cases: "Cases & Audit",
  scenarios: "Scenario Replay", intelligence: "Intelligence", health: "System Health" };
const ui = { selected: null, auditCase: null, lastReplay: null, map: null };

// Every dynamic value goes through esc() or the html`` tag, so report text cannot inject markup.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
const part = (v) => Array.isArray(v) ? v.map(part).join("") : v instanceof Safe ? v.s : v === false ? "" : esc(v);
const html = (strings, ...values) => new Safe(strings.reduce((out, s, i) => out + s + (i < values.length ? part(values[i]) : ""), ""));
const label = (s) => String(s ?? "").replaceAll("_", " ");
const pct = (v) => `${Math.round(v * 100)}%`;

async function api(path, options = {}) {
  if (options.json) Object.assign(options, { method: "POST", body: JSON.stringify(options.json), headers: { "Content-Type": "application/json" } });
  const response = await fetch(path, options);
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return response.json();
}

function toast(message, isError = false) {
  const box = document.getElementById("toast");
  box.textContent = message;
  box.className = `toast${isError ? " error" : ""}`;
  box.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { box.hidden = true; }, 3500);
}

const level = (item) => item.priority >= 50 ? "high" : item.priority >= 20 ? "mid" : "";
const confidenceBadge = (item) => html`<span class="badge ${item.confidence >= 0.75 ? "good" : item.confidence >= 0.55 ? "warn" : "bad"}">confidence ${pct(item.confidence)}</span>`;
function badges(item) {
  return html`${confidenceBadge(item)}
    ${item.review_required ? html`<span class="badge warn">review required</span>` : ""}
    ${["stale", "offline"].includes(item.feed_status) ? html`<span class="badge bad">feed ${item.feed_status}</span>` : ""}
    ${item.ranker === "fallback" ? html`<span class="badge bad">fallback ranker</span>` : ""}`;
}
const assignmentText = (a) => a.status === "suggested" ? `${a.crew_name} suggested (needs approval)`
  : a.status === "waiting" ? `Waiting: ${a.reason}` : a.status === "manual" ? a.reason : "No crew needed";
const bar = (name, score, off) => html`<div class="bar-row"><span>${name}</span><div class="bar"><i style="width:${off ? 0 : Number(score) || 0}%"></i></div><span>${off ? "down" : score}</span></div>`;

function banner(state) {
  const messages = [];
  const bad = state.feeds.filter((f) => f.feed_status !== "live");
  if (bad.length) messages.push(`Degraded mode: ${bad.map((f) => `${f.dma_id} pressure feed ${f.feed_status} (last live ${f.last_live_at})`).join("; ")}. Last known readings are shown and confidence is reduced.`);
  if (state.disabled_roles.length) messages.push(`Unavailable: ${state.disabled_roles.join(", ")}. ${state.disabled_roles.includes("fusion") ? "Fallback ranker active; manual review required." : "Remaining roles are fused and the gap is shown."}`);
  const box = document.getElementById("banner");
  box.textContent = messages.join(" ");
  box.hidden = !messages.length;
}

// ---------- pages ----------
const pages = {
  async overview(state) {
    const { items } = await api("/api/queue");
    const kpi = (value, name, tone = "") => html`<div class="card kpi ${tone}"><div class="value">${value}</div><div class="label">${name}</div></div>`;
    return html`
      <div class="grid kpis">
        ${kpi(state.counts.dmas, "DMAs monitored")}
        ${kpi(items.filter((i) => i.priority >= 50).length, "High priority", "bad")}
        ${kpi(state.counts.review_required, "Need human review", "warn")}
        ${kpi(state.counts.crews_available, "Night crews available", "good")}
        ${kpi(state.counts.open_work_orders, "Open work orders")}
        ${kpi(state.counts.rejected_rows, "Rows rejected", "warn")}
      </div>
      <div class="grid two">
        <div class="card"><h2>Top priorities</h2><div class="scroll"><table>
          <tr><th>#</th><th>DMA</th><th>Priority</th><th>Next safe step</th><th>Status</th></tr>
          ${items.slice(0, 5).map((i) => html`<tr><td>${i.rank}</td><td><a href="#queue" data-select="${i.dma_id}">${i.dma_id}</a><div class="muted">${i.name}</div></td>
            <td><b>${i.priority}</b></td><td>${i.action_text}<div class="muted">${assignmentText(i.assignment)}</div></td><td>${badges(i)}</td></tr>`)}
        </table></div></div>
        <div class="card"><h2>Pressure feeds</h2><table>
          ${state.feeds.map((f) => html`<tr><td>${f.dma_id}<div class="muted">${f.sensor_id}</div></td>
            <td><span class="badge ${f.feed_status === "live" ? "good" : "bad"}">${f.feed_status}</span><div class="muted">last live ${f.last_live_at}</div></td></tr>`)}
        </table>
        <h3>Crews</h3><table>
          ${state.crews.map((c) => html`<tr><td>${c.crew_name}<div class="muted">${label(c.crew_type)}</div></td>
            <td><span class="badge ${c.status === "available" ? "good" : ""}">${label(c.status)}</span></td></tr>`)}
        </table></div>
      </div>`;
  },

  async queue() {
    const { items } = await api("/api/queue");
    if (!items.some((i) => i.dma_id === ui.selected)) ui.selected = items[0]?.dma_id;
    const detail = ui.selected ? await detailPanel(ui.selected) : "";
    return html`<div class="grid queue-layout"><div>
      ${items.map((i) => html`<button class="queue-item ${level(i)} ${i.dma_id === ui.selected ? "selected" : ""}" data-select="${i.dma_id}">
        <span class="rank">#${i.rank}</span>
        <span><b>${i.dma_id}</b> · ${i.name}<br>${i.patterns.map((p) => html`<span class="badge info">${label(p)}</span>`)}<br>${badges(i)}
          <div class="muted">${assignmentText(i.assignment)}</div></span>
        <span class="score"><b>${i.priority}</b><span class="muted">priority<br>risk ${i.risk ?? "n/a"}</span></span></button>`)}
      </div><div class="card">${detail}</div></div>`;
  },

  async map() { return html`<div id="leaflet"></div><div class="muted">Synthetic coordinates. Shapes exist for 2 of 8 DMAs; others are shown at their centre point. Background © OpenStreetMap contributors (needs internet).</div>`; },

  async cases() {
    const cases = await api("/api/cases");
    const audit = ui.auditCase ? await api(`/api/cases/${Number(ui.auditCase)}/audit`) : [];
    return html`<div class="card"><h2>Cases</h2>
      ${cases.length ? html`<div class="scroll"><table><tr><th>Case</th><th>DMA</th><th>Owner</th><th>Crew</th><th>Status</th><th>Next step</th><th></th></tr>
        ${cases.map((c) => html`<tr><td>#${c.id}<div class="muted">${c.wo_id}</div></td><td><a href="#queue" data-select="${c.dma_id}">${c.dma_id}</a></td>
          <td>${c.owner}</td><td>${c.crew_id || "not set"}</td><td><span class="badge ${c.status === "resolved" ? "good" : c.status === "escalated" ? "bad" : "info"}">${label(c.status)}</span></td>
          <td>${c.next_step}</td><td><button class="btn ghost" data-audit="${c.id}">Audit</button></td></tr>`)}</table></div>`
        : html`<p class="muted">No cases yet. Open a DMA in the Priority Queue and assign one.</p>`}
      <div class="actions"><a class="btn ghost" href="/api/audit/export" target="_blank" rel="noopener">Export audit (JSON)</a></div></div>
      ${ui.auditCase ? html`<div class="card" style="margin-top:16px"><h2>Audit history · case #${ui.auditCase}</h2><div class="scroll"><table>
        <tr><th>Time (UTC)</th><th>Actor</th><th>Action</th><th>Change</th><th>Details</th></tr>
        ${audit.map((a) => html`<tr><td>${a.at}</td><td>${a.actor}</td><td>${label(a.action)}</td><td>${a.from_status || "–"} → ${a.to_status}</td>
          <td>${Object.entries(a.details).filter(([k]) => k !== "evidence_snapshot").map(([k, v]) => html`<div><span class="muted">${label(k)}:</span> ${v ?? "–"}</div>`)}</td></tr>`)}
      </table></div></div>` : ""}`;
  },

  async scenarios() {
    const list = await api("/api/scenarios");
    const expected = { a: "Separate a data artifact from physical loss", b: "Remove duplicates and verify first",
      c: "Degraded mode with lower confidence", d: "Explain two causes together", e: "Close the case, keep the audit, re-rank" };
    const r = ui.lastReplay;
    const side = (s) => s ? html`#${s.rank} · priority ${s.priority} · confidence ${pct(s.confidence)}${s.review_required ? " · review" : ""}<div class="muted">${label(s.recommended_action)}</div>` : "–";
    return html`<p class="muted">Each replay applies on top of the current picture. Use “Reset demo” for a clean baseline.</p>
      <div class="grid kpis">${list.map((s) => html`<div class="card scenario"><h2>Scenario ${s.id.toUpperCase()}</h2><b>${s.title}</b>
        <span class="muted">${expected[s.id]}</span>${s.applied ? html`<span class="badge good">applied</span>` : ""}
        <button class="btn" data-replay="${s.id}">Replay ${s.id.toUpperCase()}</button></div>`)}</div>
      ${r ? html`<div class="card"><h2>What changed after ${r.scenario.toUpperCase()}: ${r.title}</h2><div class="scroll"><table>
        <tr><th>DMA</th><th>Before</th><th>After</th></tr>
        ${r.changes.map((c) => html`<tr><td><a href="#queue" data-select="${c.dma_id}">${c.dma_id}</a></td><td>${side(c.before)}</td><td>${side(c.after)}</td></tr>`)}
      </table></div>${r.changes.length ? "" : html`<p>No ranking change.</p>`}</div>` : ""}`;
  },

  async intelligence() {
    const [{ model, load_test: load }, state, unmapped] = await Promise.all([api("/api/evaluation"), api("/api/state"), api("/api/reports/unmapped")]);
    const roles = [["temporal", "Temporal / NRW anomaly", "Robust baseline and CUSUM on night flow and apparent loss. Statistical, not trained."],
      ["hydraulic", "Hydraulic stress", "Pressure severity, work-order age, feed freshness. Rule based."],
      ["reports", "Citizen reports", "TF-IDF + logistic regression classifier (trained), de-duplication, landmark mapping."],
      ["impact", "Impact ranker", "Critical sites, population, SLA. Weighted score."],
      ["fusion", "Fusion policy", "Combines roles, handles conflict, sets confidence. Turn off to see the fallback ranker."]];
    const c = model?.report_classifier, t = model?.temporal_detector;
    return html`<div class="card"><h2>Roles · switch one off to demonstrate resilience</h2><table>
        ${roles.map(([id, name, how]) => { const down = state.disabled_roles.includes(id); return html`<tr><td><b>${name}</b><div class="muted">${how}</div></td>
          <td><span class="badge ${down ? "bad" : "good"}">${down ? "unavailable" : "running"}</span></td>
          <td><button class="btn ghost" data-role="${id}" data-enable="${down}">${down ? "Restore" : "Simulate failure"}</button></td></tr>`; })}
      </table></div>
      <div class="grid two" style="margin-top:16px">
        <div class="card"><h2>Report classifier · measured</h2>${c ? html`<p>Held-out phrases: <b>${c.test_examples}</b> · accuracy <b>${pct(c.test_accuracy)}</b> · macro F1 <b>${c.test_macro_f1}</b><br>
          <span class="muted">Training examples ${c.train_examples}. Keyword baseline accuracy ${pct(c.keyword_baseline_accuracy)}. All phrases are synthetic.</span></p>
          <table><tr><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th></tr>${Object.entries(c.per_class).map(([k, v]) => html`<tr><td>${label(k)}</td><td>${v.precision}</td><td>${v.recall}</td><td>${v.f1}</td></tr>`)}</table>`
          : html`<p class="muted">Run python ml/evaluate.py</p>`}</div>
        <div class="card"><h2>Detector check on constructed cases</h2>${t ? html`<p>${t.cases} synthetic series · leak precision <b>${t.leak_precision}</b> · recall <b>${t.leak_recall}</b></p>
          <p class="muted">${t.warning}</p>` : html`<p class="muted">Run python ml/evaluate.py</p>`}
          <h3>Load test</h3>${load ? html`<p>${load.requests} requests, ${load.concurrency} concurrent · p50 ${load.latency_ms.p50} ms · p95 ${load.latency_ms.p95} ms · errors ${load.errors}</p>` : html`<p class="muted">Not run yet.</p>`}
          <h3>Reports needing a location check</h3>${unmapped.length ? html`<ul class="clean">${unmapped.map((x) => html`<li>${x.text} <span class="muted">(${x.mapping})</span></li>`)}</ul>` : html`<p class="muted">None.</p>`}</div>
      </div>`;
  },

  async health() {
    const [health, rejected, events] = await Promise.all([api("/health"), api("/api/ingest/rejections"), api("/api/events?limit=60")]);
    return html`<div class="grid two"><div class="card"><h2>Components</h2><p>Overall <span class="badge ${health.status === "ok" ? "good" : "warn"}">${health.status}</span> uptime ${health.uptime_s}s · ${health.policy_version}</p>
        <table>${Object.entries({ api: health.components.api, database: health.components.database, ingest: health.components.ingest, ...health.components.roles })
          .map(([k, v]) => html`<tr><td>${k}</td><td><span class="badge ${v === "ok" ? "good" : "bad"}">${v}</span></td></tr>`)}</table>
        <p><a href="/health" target="_blank" rel="noopener">/health</a> · <a href="/metrics" target="_blank" rel="noopener">/metrics</a> · <a href="/docs" target="_blank" rel="noopener">API docs</a></p></div>
      <div class="card"><h2>Upload CSV</h2><p class="muted">Rows are validated; bad rows are rejected and logged.</p>
        <select id="upload-kind"><option value="metrics">DMA metrics</option><option value="reports">Citizen reports</option></select>
        <input type="file" id="upload-file" accept=".csv"><div class="actions"><button class="btn" data-upload>Upload</button></div></div></div>
      <div class="card" style="margin-top:16px"><h2>Rejected rows</h2><div class="scroll"><table><tr><th>Source</th><th>Line</th><th>Reason</th></tr>
        ${rejected.map((r) => html`<tr><td>${r.source}</td><td>${r.line}</td><td>${r.reason}</td></tr>`)}</table></div></div>
      <div class="card" style="margin-top:16px"><h2>Recent events</h2><pre>${events.map((e) => JSON.stringify(e)).join("\n")}</pre></div>`;
  },
};

// ---------- DMA detail ----------
function chart(title, series, key) {
  const values = series.map((r) => r[key]), min = Math.min(...values), span = Math.max(...values) - min || 1;
  const x = (i) => 4 + (i * 292) / Math.max(1, values.length - 1), y = (v) => 82 - ((v - min) / span) * 72;
  const points = values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const dots = series.map((r, i) => r.source === "observed" ? html`<circle cx="${x(i)}" cy="${y(values[i])}" r="3" fill="#19e3c2"><title>${r.ts}: ${values[i]}</title></circle>` : "");
  return html`<div><div class="muted">${title} · latest ${values.at(-1)}</div><svg class="chart" viewBox="0 0 300 90" preserveAspectRatio="none" role="img" aria-label="${title}">
    <polyline points="${points}" fill="none" stroke="#2fb6ff" stroke-width="2"/>${dots}</svg></div>`;
}

async function detailPanel(id) {
  const d = await api(`/api/dmas/${encodeURIComponent(id)}`), item = d.item, roles = item.roles, c = d.case;
  const series = d.series.map((r) => ({ ...r, loss: Math.round((r.inflow_kl - r.metered_consumption_kl) * 10) / 10 }));
  const next = { assigned: ["acknowledged", "escalated"], acknowledged: ["in_progress", "escalated"], in_progress: ["resolved", "escalated"], escalated: ["assigned", "resolved"] };
  return html`<h2>Rank #${item.rank} · ${item.dma_id}</h2><div>${item.name} · ${badges(item)}</div>
    ${item.caveat ? html`<div class="callout warn"><b>Caveat:</b> ${item.caveat}</div>` : ""}
    <div class="callout"><b>Next safe step:</b> ${item.action_text}<div class="muted">${assignmentText(item.assignment)} · nothing is dispatched automatically</div></div>
    <h3>Why this rank</h3>
    ${bar("Temporal", roles.temporal.score, !roles.temporal.available)}${bar("Hydraulic", roles.hydraulic.score, !roles.hydraulic.available)}
    ${bar("Reports", roles.reports.score, !roles.reports.available)}${bar("Impact", roles.impact.score, !roles.impact.available)}
    <div class="muted">risk ${item.risk ?? "n/a"} · SLA urgency ${roles.impact.sla_score ?? "n/a"} · priority ${item.priority} = 0.75×risk + 0.15×impact + 0.10×SLA</div>
    <h3>Evidence</h3><ul class="clean">${item.evidence_lines.map((l) => html`<li>${l}</li>`)}</ul>
    <div class="muted">As of ${item.as_of}. Data flags: ${item.data_flags.join(", ") || "none"}.</div>
    ${item.conflicts.length ? html`<div class="callout warn"><b>Where signals disagree or are missing</b><ul class="clean">${item.conflicts.map((x) => html`<li>${x}</li>`)}</ul></div>` : ""}
    <h3>Alternatives considered</h3><ul class="clean">${item.alternatives.map((a) => html`<li>${a}</li>`)}</ul>
    <div class="muted">Human decides: ${item.human_decides}</div>
    <h3>Confidence ${pct(item.confidence)}</h3><div class="muted">${item.confidence_steps.join(" → ")}</div>
    <h3>Trend (green dots are observed; the rest is generated baseline)</h3>
    <div class="charts">${chart("Night flow kL/h", series, "night_flow_kl_h")}${chart("Apparent loss kL/day", series, "loss")}</div>
    ${d.reports.length ? html`<h3>Citizen reports</h3><div class="scroll"><table><tr><th>Time</th><th>Channel</th><th>Text</th><th>Class</th><th>Cluster</th></tr>
      ${d.reports.map((r) => html`<tr><td>${r.ts.slice(5, 16).replace("T", " ")}</td><td>${label(r.channel)}</td><td>${r.text}</td><td>${label(r.category)}</td><td>${r.cluster}</td></tr>`)}</table></div>` : ""}
    <h3>বাংলা সতর্কবার্তা</h3><div class="callout" lang="bn">${item.bangla_alert}</div>
    <h3>Case</h3>
    ${c ? html`<p>#${c.id} · owner <b>${c.owner}</b> · crew ${c.crew_id || "not set"} · <span class="badge info">${label(c.status)}</span><br><span class="muted">Next: ${c.next_step}</span></p>
        <input id="case-note" placeholder="Action note" maxlength="500" style="width:100%">
        ${(next[c.status] || []).includes("resolved") ? html`<label class="muted">Outcome when resolving <select id="case-outcome">
          <option value="">Not recorded</option><option value="loss_verified">Loss verified on site</option>
          <option value="false_positive">False positive</option><option value="inconclusive">Inconclusive</option></select></label>` : ""}
        <div class="actions">${(next[c.status] || []).map((s) => html`<button class="btn ${s === "escalated" ? "danger" : ""}" data-move="${s}" data-case="${c.id}">${s === "assigned" ? "Reassign" : s === "in_progress" ? "Start work" : s === "acknowledged" ? "Acknowledge" : s === "resolved" ? "Resolve" : "Escalate"}</button>`)}
          <button class="btn ghost" data-audit="${c.id}">View audit</button></div>`
      : html`<div class="actions"><input id="case-owner" placeholder="Owner (e.g. crew_lead_night)" value="${d.work_orders.find((w) => w.status !== "closed")?.assignee_role || "crew_lead_night"}" maxlength="80">
          <button class="btn" data-create="${item.dma_id}" data-crew="${item.assignment.crew_id || ""}">Create and assign case</button></div>`}`;
}

// ---------- map ----------
async function drawMap() {
  const data = await api("/api/map");
  const map = L.map("leaflet").setView([23.775, 90.398], 12);
  ui.map = map;
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap contributors · synthetic utility data" }).addTo(map);
  const color = (d) => d.priority >= 50 ? "#e5374a" : d.priority >= 20 ? "#e8920c" : "#139a5f";
  map.fitBounds(data.dmas.map((d) => [Number(d.centroid_lat), Number(d.centroid_lon)]), { padding: [40, 40] });
  const byId = Object.fromEntries(data.dmas.map((d) => [d.dma_id, d]));
  const popup = (d) => html`<b>#${d.rank} ${d.dma_id}</b><br>${d.name}<br>priority ${d.priority} · confidence ${pct(d.confidence)}<br>
    ${label(d.recommended_action)} · feed ${label(d.feed_status)}<br><a href="#queue" data-select="${d.dma_id}">Open evidence</a>`.toString();
  L.geoJSON(data.boundaries, { style: (f) => ({ color: color(byId[f.properties.dma_id]), fillOpacity: 0.25 }),
    onEachFeature: (f, layer) => layer.bindPopup(popup(byId[f.properties.dma_id])) }).addTo(map);
  data.dmas.forEach((d) => L.circleMarker([d.centroid_lat, d.centroid_lon], { radius: 11, color: "#fff", weight: 2, fillColor: color(d), fillOpacity: 0.95 })
    .bindPopup(popup(d)).bindTooltip(`#${d.rank} ${d.dma_id}`).addTo(map));
  data.sites.forEach((s) => L.circleMarker([s.lat, s.lon], { radius: 5, color: "#12355b", fillColor: "#2fb6ff", fillOpacity: 1, weight: 1 })
    .bindTooltip(esc(`${s.site_type}: ${s.name}`)).addTo(map));
}

// ---------- routing and events ----------
async function render() {
  const page = location.hash.slice(1) in pages ? location.hash.slice(1) : "overview";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.hash === `#${page}`));
  document.getElementById("page-title").textContent = TITLES[page];
  if (ui.map) { ui.map.remove(); ui.map = null; }
  try {
    const state = await api("/api/state");
    document.getElementById("asof").textContent = `As of ${state.as_of} (scenario replay clock) · ingest ${state.global_ingest_status}`;
    const pill = document.getElementById("status-pill");
    pill.textContent = state.degraded ? "DEGRADED" : "OPERATIONAL";
    pill.className = `pill ${state.degraded ? "warn" : "good"}`;
    banner(state);
    view.innerHTML = (await pages[page](state)).toString();
    if (page === "map") await drawMap();
  } catch (error) {
    view.innerHTML = html`<div class="card"><h2>Could not load</h2><p>${error.message}</p></div>`.toString();
  }
}

const operator = () => document.getElementById("operator").value.trim() || "Control Room";

document.addEventListener("click", async (event) => {
  const el = event.target.closest("[data-select],[data-replay],[data-audit],[data-move],[data-create],[data-role],[data-upload],#reset");
  if (!el) return;
  const data = el.dataset;
  try {
    if (data.select) { ui.selected = data.select; if (location.hash !== "#queue") { location.hash = "queue"; return; } }
    else if (data.replay) { ui.lastReplay = await api(`/api/scenarios/${data.replay}`, { method: "POST" }); toast(`Scenario ${data.replay.toUpperCase()} replayed`); }
    else if (data.audit) { ui.auditCase = data.audit; if (location.hash !== "#cases") { location.hash = "cases"; return; } }
    else if (data.move) { await api(`/api/cases/${data.case}/transition`, { json: { to_status: data.move, actor: operator(), note: document.getElementById("case-note")?.value || "",
      outcome: data.move === "resolved" ? document.getElementById("case-outcome")?.value || null : null } }); toast(`Case ${label(data.move)}`); }
    else if (data.create) { await api("/api/cases", { json: { dma_id: data.create, owner: document.getElementById("case-owner").value.trim(), actor: operator(), crew_id: data.crew || null } }); toast("Case created and assigned"); }
    else if (data.role) { await api(`/api/admin/roles/${data.role}`, { json: { enabled: data.enable === "true" } }); }
    else if ("upload" in data) {
      const file = document.getElementById("upload-file").files[0];
      if (!file) { toast("Choose a CSV file first", true); return; }
      const result = await api(`/api/ingest/${document.getElementById("upload-kind").value}`, { method: "POST", body: await file.text() });
      toast(`Accepted ${result.accepted}, rejected ${result.rejected.length}`);
    } else if (el.id === "reset") {
      if (!confirm("Reset to the baseline data? Cases and audit history will be cleared.")) return;
      await api("/api/reset", { method: "POST" });
      Object.assign(ui, { selected: null, auditCase: null, lastReplay: null });
      toast("Baseline restored");
    }
    await render();
  } catch (error) { toast(error.message, true); }
});

window.addEventListener("hashchange", render);
render();
