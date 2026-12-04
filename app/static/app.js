"use strict";

const view = document.getElementById("view");
const TITLES = { overview: "Overview", queue: "Priority Queue", map: "Network Map", cases: "Cases & Audit",
  scenarios: "Scenario Replay", intelligence: "Intelligence", health: "System Health" };
const ui = { selected: null, auditCase: null, lastReplay: null, map: null, tab: "why" };

const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  list: '<path d="M9 6h12M9 12h12M9 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  map: '<path d="m9 4-6 2v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14"/>',
  case: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"/>',
  play: '<circle cx="12" cy="12" r="9"/><path d="m10 8.5 5.5 3.5-5.5 3.5Z"/>',
  spark: '<path d="M12 3v4m0 10v4M3 12h4m10 0h4M12 8.5l1.2 2.3 2.3 1.2-2.3 1.2-1.2 2.3-1.2-2.3L8.5 12l2.3-1.2Z"/>',
  pulse: '<path d="M3 12h4l2.5-6 5 12 2.5-6h4"/>',
  alert: '<path d="M12 3 2.5 20h19L12 3Zm0 6v5m0 3h.01"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
  team: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 5a3.5 3.5 0 0 1 0 6.5M18 14.5a6 6 0 0 1 3.5 5.5"/>',
  x: '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/>',
};

// Every dynamic value goes through esc() or the html`` tag, so report text cannot inject markup.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
const part = (v) => Array.isArray(v) ? v.map(part).join("") : v instanceof Safe ? v.s : v === false ? "" : esc(v);
const html = (strings, ...values) => new Safe(strings.reduce((out, s, i) => out + s + (i < values.length ? part(values[i]) : ""), ""));
const label = (s) => String(s ?? "").replaceAll("_", " ");
const pct = (v) => `${Math.round(v * 100)}%`;
// Icons are the constants above, never user data, so they are safe to wrap.
const icon = (name) => new Safe(`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`);
const ring = (value, tone, big = false) => html`<span class="ring ${tone} ${big ? "big" : ""}" style="--v:${Number(value) || 0}"><b>${value}</b></span>`;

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
// Closing a case never changes the rank; this only shows that someone has already acted.
function caseBadge(item) {
  const c = ui.caseByDma?.[item.dma_id];
  if (!c) return "";
  if (c.status !== "resolved") return html`<span class="badge ${c.status === "escalated" ? "bad" : "info"}">case: ${label(c.status)}</span>`;
  return item.recommended_action === "monitor"
    ? html`<span class="badge good">case resolved</span>`
    : html`<span class="badge warn">resolved, signals still present</span>`;
}
function badges(item) {
  return html`${caseBadge(item)}${confidenceBadge(item)}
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
    const kpi = (value, name, glyph, tone = "") => html`<div class="card kpi ${tone}"><div class="kpi-top">${name}<span class="kpi-icon">${icon(glyph)}</span></div><b>${value}</b></div>`;
    return html`
      <div class="grid kpis">
        ${kpi(state.counts.dmas, "Areas monitored", "grid")}
        ${kpi(items.filter((i) => i.priority >= 50).length, "High priority", "alert", "bad")}
        ${kpi(state.counts.review_required, "Need review", "eye", "warn")}
        ${kpi(state.counts.crews_available, "Crews available", "team", "good")}
        ${kpi(state.counts.open_work_orders, "Open work orders", "case")}
        ${kpi(state.counts.rejected_rows, "Rows rejected", "x", "warn")}
      </div>
      <div class="grid two">
        <div class="card"><div class="card-head"><h2>Top priorities</h2><a href="#queue">Open queue →</a></div><div class="scroll"><table>
          <tr><th>Score</th><th>Area</th><th>Next safe step</th><th>Status</th></tr>
          ${items.slice(0, 5).map((i) => html`<tr><td>${ring(i.priority, level(i))}</td><td><a href="#queue" data-select="${i.dma_id}"><b>${i.dma_id}</b></a><div class="muted">${i.name}</div></td>
            <td>${i.action_text}<div class="muted">${assignmentText(i.assignment)}</div></td><td>${badges(i)}</td></tr>`)}
        </table></div></div>
        <div class="stack">
          <div class="card"><div class="card-head"><h2>Pressure feeds</h2></div><table>
            ${state.feeds.map((f) => html`<tr><td><b>${f.dma_id}</b><div class="muted">last live ${f.last_live_at.slice(11, 16)}Z · ${f.sensor_id}</div></td>
              <td align="right"><span class="badge ${f.feed_status === "live" ? "good" : "bad"}">${f.feed_status}</span></td></tr>`)}
          </table></div>
          <div class="card"><div class="card-head"><h2>Crews</h2></div><table>
            ${state.crews.map((c) => html`<tr><td><b>${c.crew_name}</b><div class="muted">${label(c.crew_type)}</div></td>
              <td align="right"><span class="badge ${c.status === "available" ? "good" : c.status === "busy" ? "warn" : ""}">${label(c.status)}</span></td></tr>`)}
          </table></div>
        </div>
      </div>`;
  },

  async queue() {
    const { items } = await api("/api/queue");
    if (!items.some((i) => i.dma_id === ui.selected)) ui.selected = items[0]?.dma_id;
    const detail = ui.selected ? await detailPanel(ui.selected) : "";
    return html`<div class="grid queue-layout"><div>
      ${items.map((i) => html`<button class="queue-item ${i.dma_id === ui.selected ? "selected" : ""}" data-select="${i.dma_id}">
        ${ring(i.priority, level(i))}
        <span class="queue-body"><span class="queue-title"><i>#${i.rank}</i><b>${i.dma_id}</b><span class="muted">${i.name}</span></span>
          <span class="line">${i.patterns.map((x) => html`<span class="badge info">${label(x)}</span>`)}${badges(i)}</span>
          <span class="muted">risk ${i.risk ?? "n/a"} · ${assignmentText(i.assignment)}</span></span></button>`)}
      </div><div class="card">${detail}</div></div>`;
  },

  async map() { return html`<div class="card map-card"><div id="leaflet"></div><div class="legend muted">
    <span><i style="background:#e11d48"></i>High priority</span><span><i style="background:#d99706"></i>Watch</span><span><i style="background:#059669"></i>Normal</span><span><i style="background:#0891b2"></i>Clinic, school, hospital</span>
    <span>Synthetic coordinates. Shapes for 2 of 8 areas. Background © OpenStreetMap (needs internet).</span></div></div>`; },

  async cases() {
    const cases = await api("/api/cases");
    const audit = ui.auditCase ? await api(`/api/cases/${Number(ui.auditCase)}/audit`) : [];
    return html`<div class="stack"><div class="card"><div class="card-head"><h2>Cases</h2><a class="btn" href="/api/audit/export" target="_blank" rel="noopener">Export audit</a></div>
      ${cases.length ? html`<div class="scroll"><table><tr><th>Case</th><th>Area</th><th>Owner</th><th>Crew</th><th>Status</th><th>Next step</th><th></th></tr>
        ${cases.map((c) => html`<tr><td><b>#${c.id}</b><div class="muted">${c.wo_id}</div></td><td><a href="#queue" data-select="${c.dma_id}">${c.dma_id}</a></td>
          <td>${c.owner}</td><td>${c.crew_id || "not set"}</td><td><span class="badge ${c.status === "resolved" ? "good" : c.status === "escalated" ? "bad" : "info"}">${label(c.status)}</span></td>
          <td>${c.next_step}</td><td><button class="btn" data-audit="${c.id}">Audit</button></td></tr>`)}</table></div>`
        : html`<div class="empty">No cases yet. Open an area in the Priority Queue and assign one.</div>`}</div>
      ${ui.auditCase ? html`<div class="card"><div class="card-head"><h2>Audit history · case #${ui.auditCase}</h2></div><ul class="timeline">
        ${audit.map((a) => html`<li><b>${label(a.action)}</b> <span class="badge">${a.from_status || "new"} → ${a.to_status}</span>
          <div class="muted">${a.at} · ${a.actor}</div>
          ${Object.entries(a.details).filter(([k, v]) => k !== "evidence_snapshot" && v).map(([k, v]) => html`<div><span class="muted">${label(k)}:</span> ${v}</div>`)}</li>`)}
      </ul></div>` : ""}</div>`;
  },

  async scenarios() {
    const list = await api("/api/scenarios");
    const expected = { a: "Separate a data artifact from physical loss", b: "Remove duplicates and verify first",
      c: "Degraded mode with lower confidence", d: "Explain two causes together", e: "Close the case, keep the audit, re-rank" };
    const r = ui.lastReplay;
    const side = (s) => s ? html`#${s.rank} · priority ${s.priority} · confidence ${pct(s.confidence)}${s.review_required ? " · review" : ""}<div class="muted">${label(s.recommended_action)}</div>` : "–";
    return html`<p class="muted">Each replay applies on top of the current picture. Use “Reset demo” for a clean baseline.</p>
      <div class="grid scenarios">${list.map((s) => html`<div class="card scenario"><span class="letter">${s.id.toUpperCase()}</span><h2>${s.title}</h2>
        <span class="muted">${expected[s.id]}</span>${s.applied ? html`<span class="badge good">applied</span>` : ""}
        <button class="btn primary" data-replay="${s.id}">Replay ${s.id.toUpperCase()}</button></div>`)}</div>
      ${r ? html`<div class="card"><div class="card-head"><h2>What changed after ${r.scenario.toUpperCase()}: ${r.title}</h2></div><div class="scroll"><table>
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
    return html`<div class="card"><div class="card-head"><h2>Intelligence roles</h2><span class="muted">Switch one off to demonstrate resilience</span></div><table>
        ${roles.map(([id, name, how]) => { const down = state.disabled_roles.includes(id); return html`<tr><td><b>${name}</b><div class="muted">${how}</div></td>
          <td><span class="badge ${down ? "bad" : "good"}">${down ? "unavailable" : "running"}</span></td>
          <td><button class="btn" data-role="${id}" data-enable="${down}">${down ? "Restore" : "Simulate failure"}</button></td></tr>`; })}
      </table></div>
      <div class="grid halves" style="margin-top:16px">
        <div class="card"><div class="card-head"><h2>Report classifier · measured</h2></div>${c ? html`<p>Held-out phrases: <b>${c.test_examples}</b> · accuracy <b>${pct(c.test_accuracy)}</b> · macro F1 <b>${c.test_macro_f1}</b><br>
          <span class="muted">Training examples ${c.train_examples}. Keyword baseline accuracy ${pct(c.keyword_baseline_accuracy)}. All phrases are synthetic.</span></p>
          <table><tr><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th></tr>${Object.entries(c.per_class).map(([k, v]) => html`<tr><td>${label(k)}</td><td>${v.precision}</td><td>${v.recall}</td><td>${v.f1}</td></tr>`)}</table>`
          : html`<p class="muted">Run python ml/evaluate.py</p>`}</div>
        <div class="card"><div class="card-head"><h2>Detector check on constructed cases</h2></div>${t ? html`<p>${t.cases} synthetic series · leak precision <b>${t.leak_precision}</b> · recall <b>${t.leak_recall}</b></p>
          <p class="muted">${t.warning}</p>` : html`<p class="muted">Run python ml/evaluate.py</p>`}
          <h3>Load test</h3>${load ? html`<p>${load.requests} requests, ${load.concurrency} concurrent · p50 ${load.latency_ms.p50} ms · p95 ${load.latency_ms.p95} ms · errors ${load.errors}</p>` : html`<p class="muted">Not run yet.</p>`}
          <h3>Reports needing a location check</h3>${unmapped.length ? html`<ul class="clean">${unmapped.map((x) => html`<li>${x.text} <span class="muted">(${x.mapping})</span></li>`)}</ul>` : html`<p class="muted">None.</p>`}</div>
      </div>`;
  },

  async health() {
    const [health, rejected, events] = await Promise.all([api("/health"), api("/api/ingest/rejections"), api("/api/events?limit=60")]);
    return html`<div class="grid two"><div class="card"><div class="card-head"><h2>Components</h2></div><p>Overall <span class="badge ${health.status === "ok" ? "good" : "warn"}">${health.status}</span> uptime ${health.uptime_s}s · ${health.policy_version}</p>
        <table>${Object.entries({ api: health.components.api, database: health.components.database, ingest: health.components.ingest, ...health.components.roles })
          .map(([k, v]) => html`<tr><td>${k}</td><td><span class="badge ${v === "ok" ? "good" : "bad"}">${v}</span></td></tr>`)}</table>
        <p><a href="/health" target="_blank" rel="noopener">/health</a> · <a href="/metrics" target="_blank" rel="noopener">/metrics</a> · <a href="/docs" target="_blank" rel="noopener">API docs</a></p></div>
      <div class="card"><div class="card-head"><h2>Upload CSV</h2></div><p class="muted">Rows are validated; bad rows are rejected and logged.</p>
        <select id="upload-kind"><option value="metrics">DMA metrics</option><option value="reports">Citizen reports</option></select>
        <input type="file" id="upload-file" accept=".csv"><div class="actions"><button class="btn primary" data-upload>Upload</button></div></div></div>
      <div class="card" style="margin-top:16px"><div class="card-head"><h2>Rejected rows</h2></div><div class="scroll"><table><tr><th>Source</th><th>Line</th><th>Reason</th></tr>
        ${rejected.map((r) => html`<tr><td>${r.source}</td><td>${r.line}</td><td>${r.reason}</td></tr>`)}</table></div></div>
      <div class="card" style="margin-top:16px"><div class="card-head"><h2>Recent events</h2></div><pre>${events.map((e) => JSON.stringify(e)).join("\n")}</pre></div>`;
  },
};

// ---------- DMA detail ----------
function chart(title, series, key) {
  const values = series.map((r) => r[key]), min = Math.min(...values), span = Math.max(...values) - min || 1;
  const x = (i) => 4 + (i * 292) / Math.max(1, values.length - 1), y = (v) => 88 - ((v - min) / span) * 78;
  const points = values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const dots = series.map((r, i) => r.source === "observed" ? html`<circle cx="${x(i)}" cy="${y(values[i])}" r="3.5" fill="var(--accent)"><title>${r.ts}: ${values[i]}</title></circle>` : "");
  return html`<div class="chart-box"><span class="muted">${title}</span><b>${values.at(-1)}</b><svg class="chart" viewBox="0 0 300 96" preserveAspectRatio="none" role="img" aria-label="${title}">
    <polygon points="4,96 ${points} 296,96" fill="var(--accent-2)" opacity=".12"/>
    <polyline points="${points}" fill="none" stroke="var(--accent-2)" stroke-width="2" vector-effect="non-scaling-stroke"/>${dots}</svg></div>`;
}

const MOVE_LABEL = { assigned: "Reassign", acknowledged: "Acknowledge", in_progress: "Start work", resolved: "Resolve", escalated: "Escalate" };

async function detailPanel(id) {
  const [d, { crews }] = await Promise.all([api(`/api/dmas/${encodeURIComponent(id)}`), api("/api/state")]);
  const item = d.item, roles = item.roles, c = d.case;
  const series = d.series.map((r) => ({ ...r, loss: Math.round((r.inflow_kl - r.metered_consumption_kl) * 10) / 10 }));
  const next = { assigned: ["acknowledged", "escalated"], acknowledged: ["in_progress", "escalated"], in_progress: ["resolved", "escalated"], escalated: ["assigned", "resolved"] };
  const last = ui.caseByDma?.[id]?.status === "resolved" ? ui.caseByDma[id] : null;
  const tabs = [["why", "Why this rank"], ["trend", "Trends"], ["reports", `Reports (${d.reports.length})`], ["alert", "বাংলা সতর্কবার্তা"]];
  const pane = (key, content) => html`<div data-pane="${key}" ${ui.tab === key ? "" : new Safe("hidden")}>${content}</div>`;

  const caseBox = c
    ? html`<div class="case-box"><b>Case #${c.id}</b> <span class="badge info">${label(c.status)}</span><div>Owner <b>${c.owner}</b> · crew ${c.crew_id || "not set"}</div><div class="muted">Next: ${c.next_step}</div>
        <div class="actions"><input id="case-note" placeholder="Action note" maxlength="500" style="flex:1;min-width:180px">
          ${(next[c.status] || []).includes("resolved") ? html`<select id="case-outcome" aria-label="Outcome when resolving">
            <option value="">Outcome: not recorded</option><option value="loss_verified">Loss verified on site</option>
            <option value="false_positive">False positive</option><option value="inconclusive">Inconclusive</option></select>` : ""}</div>
        ${(next[c.status] || []).includes("assigned") ? html`<div class="actions"><input id="case-new-owner" aria-label="New owner" value="${c.owner}" maxlength="80"><span class="muted">Owner used on Reassign</span></div>` : ""}
        <div class="actions">${(next[c.status] || []).map((s) => html`<button class="btn ${s === "escalated" ? "danger" : "primary"}" data-move="${s}" data-case="${c.id}">${MOVE_LABEL[s]}</button>`)}
          <button class="btn" data-audit="${c.id}">View audit</button></div></div>`
    : html`<div class="case-box">${last ? html`<div class="callout ${item.recommended_action === "monitor" ? "" : "warn"}" style="margin:0 0 10px"><b>Case #${last.id} resolved.</b>
            ${item.recommended_action === "monitor" ? "Current readings need monitoring only." : "Current readings still show signals; check that case before sending a crew again."}
            <div class="actions"><button class="btn" data-audit="${last.id}">View audit</button></div></div>` : ""}
          <div class="muted">No open case. Name the owner and assign it.</div><div class="actions">
          <input id="case-owner" aria-label="Case owner" value="${d.work_orders.find((w) => w.status !== "closed")?.assignee_role || "crew_lead_night"}" maxlength="80">
          <select id="case-crew" aria-label="Send to crew"><option value="">No crew yet</option>${crews.map((x) => html`<option value="${x.crew_id}" ${x.crew_id === item.assignment.crew_id ? new Safe("selected") : ""}>${x.crew_name} (${label(x.status)})</option>`)}</select>
          <button class="btn primary" data-create="${item.dma_id}">Create and assign case</button></div></div>`;

  return html`<div class="detail-head"><div><div class="muted">Rank #${item.rank}</div><h1>${item.dma_id}</h1><div class="muted">${item.name} · as of ${item.as_of}</div><div>${badges(item)}</div></div>
      ${ring(item.priority, level(item), true)}</div>
    ${item.caveat ? html`<div class="callout warn"><b>Caveat:</b> ${item.caveat}</div>` : ""}
    <div class="callout"><b>Next safe step:</b> ${item.action_text}<div class="muted">${assignmentText(item.assignment)} · nothing is dispatched automatically</div></div>
    ${caseBox}
    <div class="tabs" role="tablist">${tabs.map(([key, name]) => html`<button class="${ui.tab === key ? "active" : ""}" data-tab="${key}" role="tab">${name}</button>`)}</div>
    ${pane("why", html`<h3>Role scores</h3>
      ${bar("Temporal", roles.temporal.score, !roles.temporal.available)}${bar("Hydraulic", roles.hydraulic.score, !roles.hydraulic.available)}
      ${bar("Reports", roles.reports.score, !roles.reports.available)}${bar("Impact", roles.impact.score, !roles.impact.available)}
      <div class="muted">risk ${item.risk ?? "n/a"} · SLA urgency ${roles.impact.sla_score ?? "n/a"} · priority ${item.priority} = 0.75×risk + 0.15×impact + 0.10×SLA</div>
      <h3>Evidence</h3><ul class="clean">${item.evidence_lines.map((l) => html`<li>${l}</li>`)}</ul>
      <div class="muted">Data flags: ${item.data_flags.join(", ") || "none"}</div>
      ${item.conflicts.length ? html`<div class="callout warn"><b>Where signals disagree or are missing</b><ul class="clean">${item.conflicts.map((x) => html`<li>${x}</li>`)}</ul></div>` : ""}
      <h3>Alternatives considered</h3><ul class="clean">${item.alternatives.map((a) => html`<li>${a}</li>`)}</ul>
      <div class="muted">Human decides: ${item.human_decides}</div>
      <h3>Confidence ${pct(item.confidence)}</h3><div class="chips">${item.confidence_steps.map((step) => html`<span>${step}</span>`)}</div>`)}
    ${pane("trend", html`<h3>Last 21 days</h3><div class="charts">${chart("Night flow, kL/h", series, "night_flow_kl_h")}${chart("Apparent loss, kL/day", series, "loss")}</div>
      <p class="muted">Dots are observed readings. The rest is generated baseline.</p>`)}
    ${pane("reports", d.reports.length ? html`<h3>Citizen reports</h3><div class="scroll"><table><tr><th>Time</th><th>Channel</th><th>Text</th><th>Class</th><th>Cluster</th></tr>
      ${d.reports.map((r) => html`<tr><td>${r.ts.slice(5, 16).replace("T", " ")}</td><td>${label(r.channel)}</td><td class="bn">${r.text}</td><td><span class="badge">${label(r.category)}</span></td><td class="muted">${r.cluster}</td></tr>`)}</table></div>`
      : html`<div class="empty">No citizen reports for this area.</div>`)}
    ${pane("alert", html`<h3>Bangla alert</h3><div class="callout bn" lang="bn">${item.bangla_alert}</div>`)}`;
}

// ---------- map ----------
async function drawMap() {
  const data = await api("/api/map");
  const map = L.map("leaflet").setView([23.775, 90.398], 12);
  ui.map = map;
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap contributors · synthetic utility data" }).addTo(map);
  const color = (d) => d.priority >= 50 ? "#e11d48" : d.priority >= 20 ? "#d99706" : "#059669";
  map.fitBounds(data.dmas.map((d) => [Number(d.centroid_lat), Number(d.centroid_lon)]), { padding: [40, 40] });
  const byId = Object.fromEntries(data.dmas.map((d) => [d.dma_id, d]));
  const popup = (d) => html`<b>#${d.rank} ${d.dma_id}</b><br>${d.name}<br>priority ${d.priority} · confidence ${pct(d.confidence)}<br>
    ${label(d.recommended_action)} · feed ${label(d.feed_status)}<br><a href="#queue" data-select="${d.dma_id}">Open evidence</a>`.toString();
  L.geoJSON(data.boundaries, { style: (f) => ({ color: color(byId[f.properties.dma_id]), fillOpacity: 0.25 }),
    onEachFeature: (f, layer) => layer.bindPopup(popup(byId[f.properties.dma_id])) }).addTo(map);
  data.dmas.forEach((d) => L.circleMarker([d.centroid_lat, d.centroid_lon], { radius: 11, color: "#fff", weight: 2, fillColor: color(d), fillOpacity: 0.95 })
    .bindPopup(popup(d)).bindTooltip(`#${d.rank} ${d.dma_id}`).addTo(map));
  data.sites.forEach((s) => L.circleMarker([s.lat, s.lon], { radius: 5, color: "#fff", fillColor: "#0891b2", fillOpacity: 1, weight: 1 })
    .bindTooltip(esc(`${s.site_type}: ${s.name}`)).addTo(map));
}

// ---------- routing and events ----------
async function render() {
  const page = location.hash.slice(1) in pages ? location.hash.slice(1) : "overview";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.hash === `#${page}`));
  document.getElementById("page-title").textContent = TITLES[page];
  if (ui.map) { ui.map.remove(); ui.map = null; }
  try {
    const [state, cases] = await Promise.all([api("/api/state"), api("/api/cases")]);
    ui.caseByDma = {};
    cases.forEach((c) => { ui.caseByDma[c.dma_id] ??= c; }); // newest first
    document.getElementById("asof").textContent = `As of ${state.as_of} (scenario replay clock) · ingest ${state.global_ingest_status}`;
    const pill = document.getElementById("status-pill");
    pill.textContent = state.degraded ? "Degraded" : "Operational";
    pill.className = `status ${state.degraded ? "warn" : "good"}`;
    banner(state);
    view.innerHTML = (await pages[page](state)).toString();
    if (page === "map") await drawMap();
  } catch (error) {
    view.innerHTML = html`<div class="card"><h2>Could not load</h2><p>${error.message}</p></div>`.toString();
  }
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.getElementById("theme").innerHTML = icon(theme === "dark" ? "sun" : "moon").toString();
  try { localStorage.setItem("aqua-theme", theme); } catch { /* storage can be blocked */ }
}
document.querySelectorAll("nav a[data-icon]").forEach((a) => a.insertAdjacentHTML("afterbegin", icon(a.dataset.icon).toString()));
setTheme((() => { try { return localStorage.getItem("aqua-theme") || "light"; } catch { return "light"; } })());
document.getElementById("theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
// Tabs switch in place so a half-typed case note is not lost.
document.addEventListener("click", (event) => {
  const tab = event.target.closest("[data-tab]");
  if (!tab) return;
  ui.tab = tab.dataset.tab;
  document.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("active", b === tab));
  document.querySelectorAll("[data-pane]").forEach((el) => { el.hidden = el.dataset.pane !== ui.tab; });
});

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
      outcome: data.move === "resolved" ? document.getElementById("case-outcome")?.value || null : null,
      owner: data.move === "assigned" ? document.getElementById("case-new-owner")?.value.trim() || null : null } }); toast(`Case ${label(data.move)}`); }
    else if (data.create) { await api("/api/cases", { json: { dma_id: data.create, owner: document.getElementById("case-owner").value.trim(), actor: operator(), crew_id: document.getElementById("case-crew").value || null } }); toast("Case created and assigned"); }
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
