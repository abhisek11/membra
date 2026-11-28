// All log data is untrusted: it is only ever inserted with textContent.
"use strict";

const token = location.hash.slice(1) || sessionStorage.getItem("membra-token") || "";
if (token) {
  sessionStorage.setItem("membra-token", token);
  history.replaceState(null, "", location.pathname);
}

const $ = (id) => document.getElementById(id);
const ACTIONS = ["block", "ask", "redact", "warn", "allow"];
let events = [];

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function row(cells) {
  const tr = el("tr");
  tr.append(...cells);
  return tr;
}

async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { "X-Membra-Token": token, ...options.headers } });
  if (response.status === 401) throw new Error("Open the exact URL printed by `membra dashboard` (it carries the token).");
  if (!response.ok) throw new Error(`Request failed (HTTP ${response.status})`);
  return response.json();
}

function tiles(data) {
  const items = [["Checks", data.total, ""], ["Stopped or cleaned", data.stopped, ""],
    ["Blocked", data.actions.block || 0, "block"], ["Needs approval", data.actions.ask || 0, "ask"],
    ["Redacted", data.actions.redact || 0, "redact"]];
  $("tiles").replaceChildren(...items.map(([label, value, kind]) => {
    const tile = el("div", undefined, `tile ${kind}`);
    tile.append(el("strong", String(value)), el("span", label));
    return tile;
  }));
}

function chart(series, hours) {
  const peak = Math.max(1, ...series.map((b) => ACTIONS.reduce((n, a) => n + b[a], 0)));
  $("chart").replaceChildren(...series.map((bucket) => {
    const column = el("div", undefined, "column");
    const when = new Date(bucket.start * 1000);
    const label = hours <= 48 ? when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : when.toLocaleDateString();
    column.title = `${label}\n${ACTIONS.map((a) => `${a}: ${bucket[a]}`).join("\n")}`;
    for (const action of ACTIONS) {
      if (!bucket[action]) continue;
      const part = el("div", undefined, `bar ${action}`);
      // CSSOM assignment is permitted by the content security policy.
      part.style.height = `${(bucket[action] / peak) * 100}%`;
      column.append(part);
    }
    return column;
  }));
}

function table(target, rows, empty) {
  $(target).replaceChildren(...(rows.length ? rows : [row([el("td", empty, "muted")])]));
}

function showEvents() {
  const needle = $("filter").value.toLowerCase();
  const rows = events
    .filter((e) => !needle || JSON.stringify(e).toLowerCase().includes(needle))
    .map((e) => {
      const verdict = e.would_be || e.action;
      const cell = el("td");
      cell.append(el("span", e.monitor_only ? `${verdict} (monitor)` : verdict, `badge ${ACTIONS.includes(verdict) ? verdict : ""}`));
      return row([el("td", new Date(e.ts * 1000).toLocaleString()), cell, el("td", e.source),
        el("td", e.tool ? `${e.stage} · ${e.tool}` : e.stage), el("td", e.reason)]);
    });
  table("events", rows, needle ? "No events match." : "No flagged events in this window. Try `membra demo --record`.");
}

async function refresh() {
  try {
    const data = await api(`/api/summary?hours=${encodeURIComponent($("hours").value)}`);
    $("error").hidden = true;
    $("meta").textContent = `Policy mode: ${data.mode} · ${data.log}${data.truncated ? " · showing the newest records only" : ""}`;
    tiles(data);
    chart(data.series, data.hours);
    table("rules", data.rules.map((r) => row([el("td", r.rule_id, "mono"), el("td", r.message), el("td", String(r.count), "num")])), "Nothing flagged yet.");
    table("sources", Object.entries(data.sources).map(([name, n]) => row([el("td", name), el("td", String(n), "num")])), "No activity yet.");
    events = data.events;
    showEvents();
  } catch (error) {
    $("error").textContent = error.message;
    $("error").hidden = false;
  }
}

async function tryCheck() {
  const stage = $("stage").value;
  const text = $("text").value;
  const payload = stage === "tool_call" ? { stage, tool: "shell", args: { command: text } } : { stage, tool: "example", text };
  const out = $("result");
  try {
    const d = await api("/api/check", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) });
    out.className = ACTIONS.includes(d.action) ? d.action : "";
    out.textContent = `${d.action.toUpperCase()}: ${d.reason}${d.action === "redact" && d.text ? `\nforwarded as: ${d.text}` : ""}`;
  } catch (error) {
    out.className = "";
    out.textContent = error.message;
  }
  out.hidden = false;
}

$("hours").addEventListener("change", refresh);
$("filter").addEventListener("input", showEvents);
$("run").addEventListener("click", tryCheck);
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 5000);
