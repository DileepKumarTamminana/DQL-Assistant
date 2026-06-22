/**
 * DQL AI Assistant — app.js
 * Handles UI interactions, API calls, history, and tab management.
 */

"use strict";

// ---- State ----
let currentDQL = "";
let activeTab = "Expl";

// ---- DOM refs ----
const nlQuery     = document.getElementById("nlQuery");
const generateBtn = document.getElementById("generateBtn");
const charCount   = document.getElementById("charCount");
const alertBanner = document.getElementById("alertBanner");
const outputSection = document.getElementById("outputSection");

// ---- Character counter ----
function onInputChange() {
  const len = nlQuery.value.length;
  charCount.textContent = `${len} / 1000`;
  generateBtn.disabled = len < 3;
  hideAlert();
}

// ---- Example pills ----
function useExample(btn) {
  nlQuery.value = btn.textContent.trim();
  onInputChange();
  nlQuery.focus();
}

// ---- Alert helpers ----
function showAlert(message, type = "error") {
  alertBanner.textContent = message;
  alertBanner.className = `alert-banner ${type}`;
  alertBanner.style.display = "block";
  alertBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function hideAlert() {
  alertBanner.style.display = "none";
}

// ---- Tab switching ----
function switchTab(name) {
  activeTab = name;
  ["Expl", "Risk", "Opt"].forEach(t => {
    const btn   = document.getElementById(`btn${t}`);
    const panel = document.getElementById(`tab${t}`);
    if (btn && panel) {
      const isActive = t === name;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", isActive);
      panel.classList.toggle("active", isActive);
      panel.hidden = !isActive;
    }
  });
}

// ---- Risk badge render ----
function renderRiskBadge(risk) {
  const badge = document.getElementById("riskBadge");
  const map = { Low: "risk-low", Medium: "risk-medium", High: "risk-high" };
  const cls = map[risk] || "risk-low";
  badge.className = `risk-badge ${cls}`;
  badge.textContent = `${risk} risk`;
  badge.setAttribute("aria-label", `Risk level: ${risk}`);
}

// ---- Risk detail ----
function renderRiskDetail(risk, riskReason) {
  const map = { Low: "low", Medium: "medium", High: "high" };
  const cls = map[risk] || "low";
  const icons = { Low: "✓", Medium: "⚠", High: "✕" };
  document.getElementById("riskDetail").innerHTML = `
    <div class="info-box ${cls}">
      <span style="font-size:16px;flex-shrink:0;">${icons[risk] || "•"}</span>
      <div>
        <strong>${risk} risk</strong><br />
        ${escapeHtml(riskReason || "No additional risk information provided.")}
      </div>
    </div>
  `;
}

// ---- Suggestion detail ----
function renderSuggestion(suggestion) {
  const el = document.getElementById("suggestionDetail");
  if (suggestion && suggestion.trim()) {
    el.innerHTML = `
      <div class="info-box tip">
        <span style="font-size:16px;flex-shrink:0;">💡</span>
        <div>${escapeHtml(suggestion)}</div>
      </div>
    `;
  } else {
    el.innerHTML = `<p class="result-text">No optimization suggestions — this query looks well-structured.</p>`;
  }
}

// ---- Main generate function ----
async function generateDQL() {
  const query = nlQuery.value.trim();
  if (query.length < 3) return;

  hideAlert();
  setGenerating(true);

  try {
    const response = await fetch("/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });

    const data = await response.json();

    if (!response.ok || data.error) {
      showAlert(data.error || "Something went wrong. Please try again.");
      return;
    }

    // Render result
    currentDQL = data.dql || "";
    document.getElementById("dqlOutput").textContent = currentDQL;
    document.getElementById("explanationText").textContent = data.explanation || "No explanation provided.";
    renderRiskBadge(data.risk || "Low");
    renderRiskDetail(data.risk || "Low", data.risk_reason || "");
    renderSuggestion(data.suggestion || "");

    // Show output section
    outputSection.style.display = "block";
    outputSection.scrollIntoView({ behavior: "smooth", block: "nearest" });

    // Always land on Explanation tab
    switchTab("Expl");

    // Refresh history
    loadHistory();

  } catch (err) {
    showAlert("Network error. Please check your connection and try again.");
    console.error("generateDQL error:", err);
  } finally {
    setGenerating(false);
  }
}

// ---- Loading state ----
function setGenerating(loading) {
  generateBtn.classList.toggle("loading", loading);
  generateBtn.disabled = loading;
  generateBtn.setAttribute("aria-busy", loading);
}

// ---- Copy button ----
async function copyQuery() {
  if (!currentDQL) return;
  const copyBtn = document.querySelector(".btn-copy");
  const copyLabel = document.getElementById("copyLabel");
  try {
    await navigator.clipboard.writeText(currentDQL);
    copyBtn.classList.add("copied");
    copyLabel.textContent = "Copied!";
    setTimeout(() => {
      copyBtn.classList.remove("copied");
      copyLabel.textContent = "Copy";
    }, 2000);
  } catch {
    // Fallback for older browsers
    const el = document.createElement("textarea");
    el.value = currentDQL;
    document.body.appendChild(el);
    el.select();
    document.execCommand("copy");
    document.body.removeChild(el);
    copyLabel.textContent = "Copied!";
    setTimeout(() => { copyLabel.textContent = "Copy"; }, 2000);
  }
}

// ---- History ----
async function loadHistory() {
  const historyBody = document.getElementById("historyBody");
  try {
    const res = await fetch("/history");
    const data = await res.json();
    const records = data.history || [];

    if (!records.length) {
      historyBody.innerHTML = `<p class="empty-state">No queries yet. Generate your first DQL above.</p>`;
      return;
    }

    const riskClass = r => {
      if (!r) return "";
      const map = { Low: "h-risk-low", Medium: "h-risk-medium", High: "h-risk-high" };
      return map[r] || "";
    };

    const rows = records.map(r => `
      <tr class="history-row" data-request="${escapeAttr(r.user_request)}" tabindex="0" role="button" title="Click to reuse this query">
        <td>${escapeHtml(r.user_request)}</td>
        <td><span class="h-dql" title="${escapeAttr(r.dql)}">${escapeHtml(r.dql)}</span></td>
        <td class="${riskClass(r.risk)}">${escapeHtml(r.risk || "—")}</td>
        <td class="h-ts">${escapeHtml(r.created_at || "")}</td>
      </tr>
    `).join("");

    historyBody.innerHTML = `
      <table class="history-table" aria-label="Query history">
        <thead>
          <tr>
            <th>Request</th>
            <th>DQL</th>
            <th>Risk</th>
            <th>Time (UTC)</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    `;
  } catch (err) {
    historyBody.innerHTML = `<p class="empty-state">Could not load history.</p>`;
    console.error("loadHistory error:", err);
  }
}

async function clearHistory() {
  if (!confirm("Clear all saved query history? This cannot be undone.")) return;
  try {
    const res = await fetch("/history", { method: "DELETE" });
    if (!res.ok) throw new Error("Request failed");
    loadHistory();
  } catch (err) {
    showAlert("Could not clear history. Please try again.");
    console.error("clearHistory error:", err);
  }
}

function reuseHistoryItem(request) {
  if (!request) return;
  nlQuery.value = request;
  onInputChange();
  window.scrollTo({ top: 0, behavior: "smooth" });
  nlQuery.focus();
}

// Delegated handler: clicking (or Enter/Space on) a history row reuses its request.
function onHistoryActivate(e) {
  const row = e.target.closest(".history-row");
  if (!row) return;
  if (e.type === "keydown") {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
  }
  reuseHistoryItem(row.dataset.request || "");
}

// ---- Scroll helper ----
function scrollTo(id) {
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: "smooth" });
}

// ---- Cheat sheet ----
function showCheatSheet(e) {
  if (e) e.preventDefault();
  document.getElementById("cheatSheet").style.display = "flex";
  document.querySelector(".modal-close").focus();
}

function closeCheatSheet(e) {
  if (!e || e.target === document.getElementById("cheatSheet")) {
    document.getElementById("cheatSheet").style.display = "none";
  }
}

// Close modal on Escape
document.addEventListener("keydown", e => {
  if (e.key === "Escape") closeCheatSheet();
});

// ---- Utility: safe HTML escaping ----
function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function escapeAttr(str) {
  return escapeHtml(str).replace(/\n/g, " ");
}

// ---- Init ----
document.addEventListener("DOMContentLoaded", () => {
  const historyBody = document.getElementById("historyBody");
  historyBody.addEventListener("click", onHistoryActivate);
  historyBody.addEventListener("keydown", onHistoryActivate);
  loadHistory();
  nlQuery.focus();
});

// Allow Ctrl+Enter / Cmd+Enter to generate
nlQuery.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    if (!generateBtn.disabled) generateDQL();
  }
});
