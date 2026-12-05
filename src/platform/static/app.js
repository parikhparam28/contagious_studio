// Contagious Autonomous AI CMO Frontend Application

let appState = {
  workspaceId: localStorage.getItem("contagious_ws_id") || "ws_default",
  authToken: localStorage.getItem("contagious_jwt") || "",
  workspace: null,
  workspaces: [],
  scheduler: null,
  brandKit: null,
  credits: null,
  campaigns: [],
  creatives: [],
  pages: [],
  outreach: [],
  igAudits: [],
  activeIgAudit: null,
  approvals: [],
  runs: [],
};

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.style.display = "block";
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => { el.style.display = "none"; }, 3500);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function termTip(label, defText) {
  return `<abbr class="term-tip" title="${escapeHtml(defText)}">${escapeHtml(label)}</abbr>`;
}

function toList(val) {
  if (!val) return [];
  if (Array.isArray(val)) return val.map((s) => String(s).trim()).filter(Boolean);
  if (typeof val === "string") {
    return val.split(/[,;•\n]+/).map((s) => s.trim()).filter(Boolean);
  }
  return [String(val)];
}

function cleanFormatName(fmt) {
  if (!fmt) return "-";
  const m = {
    CAROUSEL_ALBUM: "Carousels",
    REELS: "Reels",
    IMAGE: "Single Images",
    STORIES: "Stories",
  };
  return m[fmt] || String(fmt).replace(/_/g, " ");
}

function cleanDataSource(src) {
  if (!src) return "Directional Account Benchmark";
  const m = {
    brand_intelligence_benchmark: "Estimated Account Benchmark (No Live API)",
    industry_brand_benchmark: "Directional Peer Benchmark",
    user_post_export: "Verified Post Export (CSV/JSON)",
    meta_graph_api: "Live Meta Graph API",
  };
  return m[src] || String(src).replace(/_/g, " ");
}

function authHeaders() {
  const h = { "Content-Type": "application/json" };
  if (appState.authToken) h["Authorization"] = `Bearer ${appState.authToken}`;
  return h;
}

async function apiGet(url) {
  const sep = url.includes("?") ? "&" : "?";
  const target = `${url}${sep}workspace_id=${encodeURIComponent(appState.workspaceId)}`;
  const res = await fetch(target, { headers: appState.authToken ? { Authorization: `Bearer ${appState.authToken}` } : {} });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function apiPost(url, body) {
  const payload = { workspace_id: appState.workspaceId, ...(body || {}) };
  const res = await fetch(url, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

function switchView(viewId) {
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.querySelectorAll(".nav-item, .mtab").forEach((b) => b.classList.remove("active"));
  const target = document.getElementById(`view-${viewId}`);
  if (target) target.classList.add("active");
  document.querySelectorAll(`.nav-item[data-view="${viewId}"], .mtab[data-view="${viewId}"]`).forEach((el) => {
    el.classList.add("active");
  });
  const sb = document.getElementById("sidebar");
  if (sb) sb.classList.remove("open");
}

async function refreshAll() {
  try {
    const [wsData, cmpData, crtData, pgData, outData, aprData, runData, bilData, igData] = await Promise.all([
      apiGet("/api/v1/workspace"),
      apiGet("/api/v1/campaigns"),
      apiGet("/api/v1/creatives"),
      apiGet("/api/v1/pages"),
      apiGet("/api/v1/outreach"),
      apiGet("/api/v1/approvals"),
      apiGet("/api/v1/agent_runs"),
      apiGet("/api/v1/billing"),
      apiGet("/api/v1/instagram/audits"),
    ]);

    appState.workspace = wsData.workspace;
    appState.workspaces = wsData.workspaces || [];
    appState.scheduler = wsData.scheduler || { running: false };
    appState.brandKit = wsData.brand_kit;
    appState.credits = wsData.credits;
    appState.providers = wsData.providers;
    appState.connections = wsData.connections;
    appState.planTiers = wsData.plan_tiers;
    appState.campaigns = cmpData.campaigns || [];
    appState.creatives = crtData.creatives || [];
    appState.pages = pgData.pages || [];
    appState.outreach = outData.outreach || [];
    appState.emailAccount = outData.email_account || null;
    appState.approvals = aprData.approvals || [];
    appState.runs = runData.runs || [];
    appState.apiKeys = bilData.api_keys || [];
    appState.igAudits = igData.audits || [];
    if (appState.activeIgAudit && !appState.igAudits.some((a) => a.id === appState.activeIgAudit.id)) {
      appState.activeIgAudit = null;
    }

    renderSidebar();
    renderCommandCenter();
    renderChannelChart();
    renderBrandKit();
    renderCreatives();
    renderCampaigns();
    renderPages();
    renderOutreach();
    renderInstagramAudits();
    renderSettings();
  } catch (err) {
    showToast("Refresh error: " + err.message);
  }
}

function renderSidebar() {
  const ws = appState.workspace;
  const cr = appState.credits;
  if (!ws || !cr) return;
  const wsSel = document.getElementById("ws-select");
  if (wsSel) {
    const list = appState.workspaces.length ? appState.workspaces : [ws];
    wsSel.innerHTML = list
      .map((w) => `<option value="${escapeHtml(w.id)}" ${w.id === ws.id ? "selected" : ""}>${escapeHtml(w.name)}</option>`)
      .join("");
  }
  const schedBtn = document.getElementById("btn-toggle-scheduler");
  if (schedBtn && appState.scheduler) {
    schedBtn.textContent = appState.scheduler.running
      ? `Stop 24/7 Loop (${appState.scheduler.cycles_completed} runs)`
      : "Start 24/7 Loop";
  }
  document.getElementById("sb-mode-badge").textContent = ws.autopilot_mode === "copilot" ? "Co-Pilot" : "Autopilot";
  document.getElementById("sb-credits-pill").textContent = `${cr.available_credits.toLocaleString()} credits`;
  const tbCr = document.getElementById("tb-credits-pill");
  if (tbCr) tbCr.textContent = `${cr.available_credits.toLocaleString()} cr`;
  const liveCount = Object.values(appState.providers || {}).filter(Boolean).length;
  document.getElementById("sb-provider-status").textContent =
    liveCount > 0 ? `${liveCount} Live AI/Ad Keys` : "Sandbox Mode (Local AI + Media)";
}

function renderCommandCenter() {
  const campaigns = appState.campaigns;
  const spend = campaigns.reduce((s, c) => s + (c.spend_cents || 0), 0) / 100.0;
  const rev = campaigns.reduce((s, c) => s + (c.revenue_cents || 0), 0) / 100.0;
  const roas = spend > 0 ? rev / spend : 0;
  const activeCount = campaigns.filter((c) => c.status === "active").length;

  document.getElementById("kpi-spend").textContent = `$${spend.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
  document.getElementById("kpi-revenue").textContent = `$${rev.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
  document.getElementById("kpi-roas").textContent = `${roas.toFixed(2)}x`;
  document.getElementById("kpi-channels").textContent = `${activeCount}`;

  const aprContainer = document.getElementById("approvals-list");
  const pending = appState.approvals.filter((a) => a.status === "pending");
  const aprBadge = document.getElementById("approval-count");
  if (aprBadge) aprBadge.textContent = String(pending.length);

  if (!pending.length) {
    aprContainer.innerHTML = `<div class="muted-sm">No pending approvals. Bounded autopilot is active.</div>`;
  } else {
    aprContainer.innerHTML = pending
      .map(
        (a) => `
      <div class="row-item">
        <div><strong>${escapeHtml(a.agent_name)}</strong> • <span class="muted-xs">${escapeHtml(a.action_type)}</span></div>
        <div style="margin-top:4px;">${escapeHtml(a.summary)}</div>
        <div class="row-actions">
          <button class="btn-mini primary" onclick="resolveApproval('${a.id}', 'approved')">Approve &amp; Execute</button>
          <button class="btn-mini" onclick="resolveApproval('${a.id}', 'dismissed')">Dismiss</button>
        </div>
      </div>`
      )
      .join("");
  }

  const runContainer = document.getElementById("agent-runs-list");
  if (!appState.runs.length) {
    runContainer.innerHTML = `<div class="muted-sm">No agent actions logged yet. Run a Copilot command or Autopilot Tick.</div>`;
  } else {
    runContainer.innerHTML = appState.runs
      .slice(0, 12)
      .map(
        (r) => `
      <div class="row-item">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong>${escapeHtml(r.agent_name)}</strong>
          <span class="muted-xs">${r.duration_ms}ms</span>
        </div>
        <div class="muted-sm">${escapeHtml(r.summary)}</div>
      </div>`
      )
      .join("");
  }
}

function renderChannelChart() {
  const wrap = document.getElementById("channel-chart");
  if (!wrap) return;
  const agg = {};
  appState.campaigns.forEach((c) => {
    const ch = c.channel;
    if (!agg[ch]) agg[ch] = { spend: 0, rev: 0 };
    agg[ch].spend += (c.spend_cents || 0) / 100.0;
    agg[ch].rev += (c.revenue_cents || 0) / 100.0;
  });
  const rows = Object.entries(agg);
  if (!rows.length) {
    wrap.innerHTML = `<div class="muted-sm">No channel telemetry yet.</div>`;
    return;
  }
  const maxVal = Math.max(100, ...rows.map(([, v]) => Math.max(v.spend, v.rev)));
  const bars = rows
    .map(([ch, v]) => {
      const spW = Math.max(3, Math.round((v.spend / maxVal) * 100));
      const rvW = Math.max(3, Math.round((v.rev / maxVal) * 100));
      const roas = v.spend > 0 ? (v.rev / v.spend).toFixed(2) : "0.00";
      return `
      <div style="display:grid;gap:4px;margin-bottom:10px;">
        <div style="display:flex;justify-content:space-between;font-size:0.78rem;">
          <strong>${escapeHtml(ch.replace("_", " ").toUpperCase())}</strong>
          <span class="muted-xs">Spend $${v.spend.toFixed(0)} &rarr; Rev $${v.rev.toFixed(0)} (${roas}x)</span>
        </div>
        <div style="background:#f4f4f5;border:1px solid #e4e4e7;border-radius:6px;height:8px;overflow:hidden;">
          <div style="width:${spW}%;height:100%;background:#a1a1aa;"></div>
        </div>
        <div style="background:#f4f4f5;border:1px solid #e4e4e7;border-radius:6px;height:8px;overflow:hidden;">
          <div style="width:${rvW}%;height:100%;background:#09090b;"></div>
        </div>
      </div>`;
    })
    .join("");
  wrap.innerHTML = `
    <div style="display:flex;gap:14px;font-size:0.72rem;margin-bottom:10px;color:#71717a;">
      <span><span style="display:inline-block;width:10px;height:10px;background:#a1a1aa;border-radius:2px;margin-right:4px;"></span>Spend</span>
      <span><span style="display:inline-block;width:10px;height:10px;background:#09090b;border-radius:2px;margin-right:4px;"></span>Attributed Revenue</span>
    </div>
    ${bars}`;
}

async function resolveApproval(id, decision) {
  try {
    const res = await apiPost(`/api/v1/approvals/${id}`, { decision });
    showToast(res.execution_note || "Approval updated");
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
}

function appendChatMessage(role, text, tools = []) {
  const feed = document.getElementById("cmo-chat-feed");
  if (!feed) return;
  const toolBadges = tools.length
    ? `<div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;">${tools
        .map((t) => `<span class="pill-mode">${escapeHtml(t.agent)}: ${escapeHtml(t.action)}</span>`)
        .join("")}</div>`
    : "";
  const div = document.createElement("div");
  const isDirective = role === "user";
  div.className = `op-log-entry ${isDirective ? "directive" : "result"}`;
  const tag = isDirective ? "OPERATIONAL DIRECTIVE" : "EXECUTION TELEMETRY";
  const timeStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  div.innerHTML = `<div class="op-log-header"><span class="op-log-tag">${tag}</span><span class="muted-xs">${timeStr}</span></div><div class="op-log-body">${escapeHtml(text).replace(/\n/g, "<br>")}</div>${toolBadges}`;
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
}

function renderBrandKit() {
  const b = appState.brandKit;
  const el = document.getElementById("brand-kit-body");
  if (!b) {
    el.textContent = "Run onboarding to generate your Brand Kit.";
    return;
  }
  const swatches = (b.colors || [])
    .map((c) => `<span style="display:inline-block;width:18px;height:18px;border-radius:5px;background:${escapeHtml(c)};border:1px solid #d4d4d8;margin-right:5px;vertical-align:middle;"></span>`)
    .join("");
  const icps = (b.icps || [])
    .map((i) => `<div class="row-item"><strong>${escapeHtml(i.name)}</strong><div class="muted-xs">${escapeHtml(i.demographics || "")}</div></div>`)
    .join("");
  el.innerHTML = `
    <div style="display:grid;gap:10px;">
      <div><strong>Brand:</strong> ${escapeHtml(b.brand_name)} &nbsp; ${swatches}</div>
      <div><strong>Tagline:</strong> ${escapeHtml(b.tagline)}</div>
      <div><strong>Tone:</strong> <span class="muted-sm">${escapeHtml(b.tone_of_voice)}</span></div>
      <div><strong>ICPs (${(b.icps || []).length}):</strong></div>
      ${icps}
    </div>`;
}

function renderCreatives() {
  const grid = document.getElementById("creatives-grid");
  const cnt = document.getElementById("asset-count");
  if (cnt) cnt.textContent = `${appState.creatives.length} assets`;

  if (!appState.creatives.length) {
    grid.innerHTML = `<div class="muted-sm">No creatives yet. Use the Creative Brief to render your first AI ad.</div>`;
    return;
  }
  grid.innerHTML = appState.creatives
    .map(
      (c) => `
    <div class="asset-card">
      <img src="${escapeHtml(c.media_url)}" alt="${escapeHtml(c.title)}" />
      <div style="font-weight:700;font-size:0.84rem;">${escapeHtml(c.hook_text)}</div>
      <div class="muted-xs">${escapeHtml(c.format)} • ${escapeHtml(c.aspect_ratio)} • QA ${c.qa_score}/100</div>
      <div class="row-actions">
        <button class="btn-mini" onclick="previewCreative('${c.id}')">Inspect</button>
        <button class="btn-mini primary" onclick="launchFromCreative('${c.id}')">Launch Ad</button>
      </div>
    </div>`
    )
    .join("");

  if (appState.creatives.length && document.getElementById("creative-stage").classList.contains("stage-empty")) {
    previewCreative(appState.creatives[0].id);
  }
}

function previewCreative(id) {
  const c = appState.creatives.find((x) => x.id === id);
  if (!c) return;
  const stage = document.getElementById("creative-stage");
  stage.className = "stage-active";
  const scenesHtml = (c.storyboard || [])
    .map(
      (s) => `
    <div class="row-item">
      <strong>Scene ${s.scene_number} (${s.start_sec}s–${s.end_sec}s) • ${escapeHtml(s.shot_type)}</strong>
      <div class="muted-sm">${escapeHtml(s.spoken_line)}</div>
    </div>`
    )
    .join("");
  stage.innerHTML = `
    <div class="device-frame">
      <img src="${escapeHtml(c.media_url)}" alt="${escapeHtml(c.title)}" />
    </div>
    <div style="display:grid;gap:10px;">
      <div><strong>${escapeHtml(c.title)}</strong> <span class="pill-mode">QA ${c.qa_score}/100</span></div>
      <div><strong>Hook:</strong> ${escapeHtml(c.hook_text)}</div>
      <div class="muted-xs">${escapeHtml(c.actor_name)} • ${escapeHtml(c.voice_style)} • ${c.credits_cost} credits</div>
      ${scenesHtml}
      <div><button class="btn-accent" onclick="launchFromCreative('${c.id}')">Deploy to Paid Ads</button></div>
    </div>`;
}

async function launchFromCreative(creativeId) {
  const c = appState.creatives.find((x) => x.id === creativeId);
  if (!c) return;
  try {
    const channel = c.format === "ctv_spot" ? "streaming_tv" : "meta_ads";
    await apiPost("/api/v1/campaigns", {
      name: `Campaign — ${c.title}`,
      channel,
      daily_budget_usd: 50,
      creative_id: creativeId,
      copy_text: c.hook_text,
    });
    showToast(`Deployed creative to ${channel}!`);
    await refreshAll();
    switchView("campaigns");
  } catch (err) {
    showToast(err.message);
  }
}

function renderCampaigns() {
  const tbody = document.getElementById("campaigns-tbody");
  tbody.innerHTML = appState.campaigns
    .map((c) => {
      const spend = (c.spend_cents || 0) / 100.0;
      const rev = (c.revenue_cents || 0) / 100.0;
      const roas = spend > 0 ? rev / spend : 0;
      const cls = c.status === "active" ? "st-active" : "st-paused";
      return `
      <tr>
        <td><strong>${escapeHtml(c.name)}</strong></td>
        <td>${escapeHtml(c.channel)}</td>
        <td class="${cls}">${escapeHtml(c.status)}</td>
        <td>$${(c.daily_budget_cents / 100).toFixed(0)}/day</td>
        <td>$${spend.toFixed(0)}</td>
        <td>$${rev.toFixed(0)}</td>
        <td>${roas.toFixed(2)}x</td>
        <td>${Number(c.frequency || 1).toFixed(2)}</td>
        <td><button class="btn-mini" onclick="toggleCampaign('${c.id}')">${c.status === "active" ? "Pause" : "Resume"}</button></td>
      </tr>`;
    })
    .join("");
}

async function toggleCampaign(id) {
  try {
    await apiPost(`/api/v1/campaigns/${id}/toggle`, {});
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
}

function renderPages() {
  const list = document.getElementById("pages-list");
  if (!appState.pages.length) {
    list.innerHTML = `<div class="muted-sm">No landing pages published yet. Generate your first page on the left.</div>`;
    return;
  }
  list.innerHTML = appState.pages
    .map(
      (p) => `
    <div class="row-item">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${escapeHtml(p.headline)}</strong>
        <span class="pill-mode">${p.views} views • ${p.conversions} conv</span>
      </div>
      <div class="muted-xs">ICP: ${escapeHtml(p.icp_name)} • Pixel: ${escapeHtml(p.pixel_id)}</div>
      <div class="row-actions">
        <button class="btn-mini primary" onclick="previewPage('${escapeHtml(p.live_url)}')">Preview</button>
        <a class="btn-mini" href="${escapeHtml(p.live_url)}" target="_blank">Open Live &nearr;</a>
      </div>
    </div>`
    )
    .join("");
}

function previewPage(url) {
  document.getElementById("pg-iframe").src = url;
  document.getElementById("pg-preview-url").textContent = `(${url})`;
  const bar = document.getElementById("pg-chrome-url");
  if (bar) bar.textContent = `${window.location.origin}${url}`;
}

function renderOutreach() {
  const pill = document.getElementById("outreach-email-pill");
  const badge = document.getElementById("email-conn-badge");
  const label = appState.emailAccount
    ? `Connected: ${appState.emailAccount.from_email} (${appState.emailAccount.host})`
    : "Not turned on yet";
  if (badge) badge.textContent = label;
  if (pill) pill.textContent = appState.emailAccount ? `Email: ${appState.emailAccount.from_email}` : "Email: Not connected";
  const list = document.getElementById("outreach-list");
  if (!appState.outreach.length) {
    list.innerHTML = `<div class="muted-sm">No email sequences or direct mail drops yet.</div>`;
    return;
  }
  list.innerHTML = appState.outreach
    .map(
      (o) => `
    <div class="asset-card">
      <div style="display:flex;justify-content:space-between;">
        <strong>${escapeHtml(o.title)}</strong>
        <span class="pill-mode">${escapeHtml(o.kind)}</span>
      </div>
      <div class="muted-xs">${escapeHtml(o.audience_summary)}</div>
      <div class="muted-xs">Sent: ${o.sent_count} • Replies/Scans: ${o.reply_or_scan_count}</div>
      ${o.proof_url ? `<img src="${escapeHtml(o.proof_url)}" alt="Postcard Proof" style="object-fit:contain;" />` : ""}
    </div>`
    )
    .join("");
}

function renderSettings() {
  const cr = appState.credits;
  const tiers = appState.planTiers;
  if (cr && tiers) {
    document.getElementById("plans-container").innerHTML = Object.entries(tiers)
      .map(
        ([key, t]) => `
      <div class="plan-box ${cr.plan_tier === key ? "current" : ""}">
        <strong>${escapeHtml(t.name)} ($${t.monthly_price_usd}/mo)</strong>
        <span class="muted-xs">${t.monthly_credits.toLocaleString()} credits/mo</span>
        <span class="muted-xs">${t.ad_spend_fee_pct}% ad spend fee</span>
        <button class="btn-mini ${cr.plan_tier === key ? "primary" : ""}" style="margin-top:6px;" onclick="selectPlan('${key}')">${cr.plan_tier === key ? "Active" : "Switch"}</button>
      </div>`
      )
      .join("");

    document.getElementById("ledger-list").innerHTML = (cr.transactions || [])
      .map(
        (tx) => `
      <div class="row-item" style="display:flex;justify-content:space-between;">
        <span>${escapeHtml(tx.description)}</span>
        <strong style="color:${tx.amount >= 0 ? "#09090b" : "#71717a"};">${tx.amount >= 0 ? "+" : ""}${tx.amount}</strong>
      </div>`
      )
      .join("");
  }

  const connEl = document.getElementById("connections-list");
  if (connEl) {
    connEl.innerHTML = (appState.connections || []).length
      ? (appState.connections || [])
          .map(
            (c) => `
          <div class="row-item" style="display:flex;justify-content:space-between;">
            <strong>${escapeHtml(c.provider)}</strong>
            <span class="muted-xs">${escapeHtml(c.account_label)} (${escapeHtml(c.status)})</span>
          </div>`
          )
          .join("")
      : `<div class="muted-sm">No external ad or social accounts saved yet.</div>`;
  }

  const provEl = document.getElementById("providers-status-grid");
  if (provEl && appState.providers) {
    const labels = {
      gemini: "Google Gemini LLM",
      veo_imagen: "Veo 2 & Imagen 3 Media",
      elevenlabs: "ElevenLabs Voiceovers",
      heygen: "HeyGen AI Avatars",
      ffmpeg: "FFmpeg Video Muxing",
      meta_ads: "Meta Ads (FB & IG)",
      instagram: "Instagram Graph API",
      google_ads: "Google & YouTube Ads",
      apollo: "Apollo Lead Enrichment",
      resend: "Resend Email API",
      smtp_email: "SMTP Email Server",
      lob: "Lob Direct Mail",
      stripe: "Stripe Billing",
    };
    provEl.innerHTML = Object.entries(appState.providers)
      .map(
        ([k, active]) => `
      <div class="row-item" style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${escapeHtml(labels[k] || k)}</strong>
        <span class="${active ? "pill-credits" : "pill-mode"}">${active ? "Live" : "Sandbox"}</span>
      </div>`
      )
      .join("");
  }
}

async function selectPlan(planTier) {
  try {
    const res = await apiPost("/api/v1/billing/checkout", {
      plan_tier: planTier,
      success_url: window.location.href,
      cancel_url: window.location.href,
    });
    if (res.checkout_url) {
      window.open(res.checkout_url, "_blank");
      showToast("Opened live Stripe Checkout session!");
    } else {
      showToast(`Switched to ${planTier.toUpperCase()} plan`);
    }
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const shellEl = document.getElementById("app-shell");
  const collapseBtn = document.getElementById("btn-sidebar-collapse");
  const applySidebarState = (collapsed) => {
    if (!shellEl) return;
    shellEl.classList.toggle("sidebar-collapsed", collapsed);
    if (collapseBtn) {
      collapseBtn.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
      collapseBtn.setAttribute("title", collapsed ? "Expand sidebar" : "Collapse sidebar");
    }
  };
  applySidebarState(localStorage.getItem("contagious_sidebar_collapsed") === "1");
  if (collapseBtn) {
    collapseBtn.addEventListener("click", () => {
      const next = !shellEl?.classList.contains("sidebar-collapsed");
      applySidebarState(next);
      localStorage.setItem("contagious_sidebar_collapsed", next ? "1" : "0");
    });
  }

  document.querySelectorAll(".nav-item").forEach((btn) => {
    const label = btn.querySelector("span")?.textContent?.trim();
    if (label && !btn.getAttribute("title")) btn.setAttribute("title", label);
  });

  document.querySelectorAll(".nav-item, .mtab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  const menuBtn = document.getElementById("btn-mobile-menu");
  if (menuBtn) {
    menuBtn.addEventListener("click", () => {
      document.getElementById("sidebar").classList.toggle("open");
    });
  }

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.getElementById("cmo-chat-input").value = chip.dataset.prompt;
      document.getElementById("cmo-chat-form").dispatchEvent(new Event("submit"));
    });
  });

  document.getElementById("cmo-chat-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("cmo-chat-input");
    const msg = input.value.trim();
    if (!msg) return;
    input.value = "";
    appendChatMessage("user", msg);
    try {
      const res = await apiPost("/api/v1/cmo/chat", { message: msg });
      appendChatMessage("agent", res.reply, res.tool_events || []);
      await refreshAll();
    } catch (err) {
      appendChatMessage("agent", "Error: " + err.message);
    }
  });

  document.getElementById("btn-run-tick").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/v1/autopilot/tick", {});
      showToast(`Autopilot tick: ${res.actions_taken.length} actions, ${res.approvals_created.length} approvals.`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("onboarding-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiPost("/api/v1/onboarding", {
        domain_url: document.getElementById("ob-url").value,
        business_description: document.getElementById("ob-desc").value,
        monthly_budget_usd: Number(document.getElementById("ob-budget").value),
        primary_goal: document.getElementById("ob-goal").value,
        autopilot_mode: document.getElementById("ob-mode").value,
      });
      showToast("Brand DNA & guardrails updated!");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("creative-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiPost("/api/v1/creatives", {
        format: document.getElementById("crt-format").value,
        aspect_ratio: document.getElementById("crt-aspect").value,
        actor_name: document.getElementById("crt-actor").value,
        voice_style: document.getElementById("crt-voice").value,
        hook_angle: document.getElementById("crt-hook").value,
      });
      showToast(`Rendered ${res.creative.format} (QA ${res.creative.qa_score}/100)!`);
      await refreshAll();
      previewCreative(res.creative.id);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("campaign-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiPost("/api/v1/campaigns", {
        name: document.getElementById("cmp-name").value,
        channel: document.getElementById("cmp-channel").value,
        daily_budget_usd: Number(document.getElementById("cmp-budget").value),
        copy_text: document.getElementById("cmp-copy").value,
      });
      showToast(`Campaign created (${res.campaign.status})`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-causal-opt").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/v1/autopilot/optimize_budget", {});
      const opt = res.optimization;
      const rows = opt.channel_allocations
        .map(
          (a) => `
        <div class="row-item" style="display:flex;justify-content:space-between;">
          <strong>${escapeHtml(a.channel_name)}</strong>
          <span>$${a.current_spend.toFixed(0)}/d &rarr; <strong>$${a.optimal_spend.toFixed(0)}/d</strong> (${a.spend_change_pct >= 0 ? "+" : ""}${a.spend_change_pct.toFixed(1)}%)</span>
        </div>`
        )
        .join("");
      document.getElementById("causal-opt-output").innerHTML = `
        <div style="margin-bottom:8px;"><strong>Projected Lift: +${opt.revenue_lift_pct.toFixed(1)}%</strong> ($${opt.revenue_lift_from_reallocation.toFixed(2)}/day)</div>
        <div class="list-col">${rows}</div>`;
      showToast("Contagious Causal Budget Optimization complete!");
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("page-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiPost("/api/v1/pages", {
        icp_name: document.getElementById("pg-icp").value || null,
        offer_hook: document.getElementById("pg-hook").value || null,
      });
      showToast(`Published ${res.page.live_url}`);
      await refreshAll();
      previewPage(res.page.live_url);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("quick-email-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = document.getElementById("email-conn-feedback");
    try {
      const displayName = document.getElementById("qe-name").value.trim();
      const replyTo = document.getElementById("qe-reply-to").value.trim();
      const res = await apiPost("/api/v1/email/quick_enable", {
        display_name: displayName,
        reply_to_email: replyTo,
      });
      if (fb) {
        fb.style.display = "block";
        if (res.webmail_url) {
          fb.innerHTML = `Email sending is ON! Replies go to <strong>${escapeHtml(replyTo || res.email)}</strong>. Watch test emails live at <a href="${escapeHtml(res.webmail_url)}" target="_blank">${escapeHtml(res.webmail_url)}</a>.`;
        } else {
          fb.textContent = `Email sending is ON! (${res.mode})${replyTo ? " Replies go to " + replyTo : ""}`;
        }
      }
      showToast("Email sending turned ON!");
      await refreshAll();
    } catch (err) {
      if (fb) { fb.style.display = "block"; fb.textContent = err.message; }
      showToast(err.message);
    }
  });

  document.getElementById("btn-google-oauth")?.addEventListener("click", async () => {
    const fb = document.getElementById("email-conn-feedback");
    const setupBox = document.getElementById("google-oauth-setup");
    const uriEl = document.getElementById("google-redirect-uri");
    if (uriEl) uriEl.textContent = `${window.location.origin}/api/v1/email/oauth/google/callback`;
    try {
      const res = await apiGet("/api/v1/email/oauth/google/start");
      if (res.auth_url) {
        window.location.href = res.auth_url;
      }
    } catch (err) {
      if (setupBox) setupBox.style.display = "flex";
      if (fb) { fb.style.display = "block"; fb.textContent = err.message; }
      showToast("Add Google OAuth Client ID & Secret below to enable Gmail Sign-In");
    }
  });

  document.getElementById("btn-toggle-google-setup")?.addEventListener("click", () => {
    const setupBox = document.getElementById("google-oauth-setup");
    const uriEl = document.getElementById("google-redirect-uri");
    if (uriEl) uriEl.textContent = `${window.location.origin}/api/v1/email/oauth/google/callback`;
    if (setupBox) setupBox.style.display = setupBox.style.display === "none" ? "flex" : "none";
  });

  document.getElementById("btn-save-google-oauth")?.addEventListener("click", async () => {
    const fb = document.getElementById("email-conn-feedback");
    try {
      const clientId = document.getElementById("go-client-id").value.trim();
      const clientSecret = document.getElementById("go-client-secret").value.trim();
      const res = await apiPost("/api/v1/email/oauth/google/config", {
        client_id: clientId,
        client_secret: clientSecret,
      });
      if (res.auth_url) {
        window.location.href = res.auth_url;
      }
    } catch (err) {
      if (fb) { fb.style.display = "block"; fb.textContent = err.message; }
      showToast(err.message);
    }
  });

  document.getElementById("btn-instant-inbox")?.addEventListener("click", async () => {
    const fb = document.getElementById("email-conn-feedback");
    try {
      const res = await apiPost("/api/v1/email/instant_test_inbox", {});
      if (document.getElementById("ec-test-to")) {
        document.getElementById("ec-test-to").value = res.email;
      }
      if (fb) {
        fb.style.display = "block";
        fb.innerHTML = `Instant live SMTP inbox connected: <strong>${escapeHtml(res.email)}</strong>. View delivered emails at <a href="${escapeHtml(res.webmail_url)}" target="_blank">${escapeHtml(res.webmail_url)}</a>`;
      }
      showToast(`Connected instant test inbox ${res.email}!`);
      await refreshAll();
    } catch (err) {
      if (fb) { fb.style.display = "block"; fb.textContent = "Instant inbox error: " + err.message; }
      showToast(err.message);
    }
  });

  document.getElementById("ec-preset")?.addEventListener("change", (e) => {
    const val = e.target.value;
    const hostEl = document.getElementById("ec-host");
    const portEl = document.getElementById("ec-port");
    const smtpBox = document.getElementById("ec-smtp-fields");
    const emailEl = document.getElementById("ec-email");
    if (val === "resend") {
      if (smtpBox) smtpBox.style.display = "none";
      if (emailEl && !emailEl.value) emailEl.value = "onboarding@resend.dev";
    } else {
      if (smtpBox) smtpBox.style.display = "grid";
      if (emailEl && emailEl.value === "onboarding@resend.dev") emailEl.value = "";
      if (val === "gmail") { hostEl.value = "smtp.gmail.com"; portEl.value = 587; }
      else if (val === "outlook") { hostEl.value = "smtp.office365.com"; portEl.value = 587; }
      else if (val === "zoho") { hostEl.value = "smtp.zoho.com"; portEl.value = 587; }
    }
  });

  document.getElementById("email-connect-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = document.getElementById("email-conn-feedback");
    if (fb) { fb.style.display = "none"; fb.textContent = ""; }
    try {
      const preset = document.getElementById("ec-preset").value;
      const email = document.getElementById("ec-email").value.trim();
      const secret = document.getElementById("ec-secret").value;
      const payload = preset === "resend"
        ? { provider: "resend", api_key: secret, from_email: email }
        : {
            provider: "smtp_email",
            host: document.getElementById("ec-host").value,
            port: Number(document.getElementById("ec-port").value),
            username: email,
            password: secret,
            from_email: email,
            verify: true,
          };
      await apiPost("/api/v1/email/connect", payload);
      document.getElementById("ec-secret").value = "";
      if (fb) {
        fb.style.display = "block";
        fb.textContent = `Connected & verified ${email} successfully.`;
      }
      showToast(`Email account ${email} verified & encrypted in vault!`);
      await refreshAll();
    } catch (err) {
      if (fb) {
        fb.style.display = "block";
        fb.textContent = "Connection error: " + err.message;
      }
      showToast("Email verify failed: " + err.message);
    }
  });

  document.getElementById("btn-send-test-email")?.addEventListener("click", async () => {
    const fb = document.getElementById("email-conn-feedback");
    try {
      const toEmail = document.getElementById("ec-test-to").value.trim();
      await apiPost("/api/v1/email/test", { to_email: toEmail });
      if (fb) {
        fb.style.display = "block";
        fb.textContent = toEmail ? `Test email sent to ${toEmail}.` : "SMTP connection verified.";
      }
      showToast(toEmail ? `Test email sent to ${toEmail}!` : "SMTP connection verified!");
    } catch (err) {
      if (fb) {
        fb.style.display = "block";
        fb.textContent = "Test email error: " + err.message;
      }
      showToast("Test failed: " + err.message);
    }
  });

  document.getElementById("btn-process-drips")?.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/v1/outreach/process_drips", {});
      showToast(`Processed ${res.processed} due leads, sent ${res.sent} follow-ups.`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("em-csv-file")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const txt = String(reader.result || "");
      const matches = txt.match(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g) || [];
      const unique = [...new Set(matches)];
      const box = document.getElementById("em-recipients");
      if (box) box.value = unique.join("\n");
      showToast(`Loaded ${unique.length} email addresses from ${file.name}`);
    };
    reader.readAsText(file);
  });

  document.getElementById("email-outreach-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = document.getElementById("outreach-send-feedback");
    if (fb) { fb.style.display = "none"; fb.textContent = ""; }
    try {
      const recRaw = (document.getElementById("em-recipients")?.value || "").trim();
      const subj = (document.getElementById("em-subject")?.value || "").trim();
      const body = (document.getElementById("em-body")?.value || "").trim();
      const res = await apiPost("/api/v1/outreach", {
        kind: "email_outreach",
        target: document.getElementById("em-target").value,
        count: Number(document.getElementById("em-count").value),
        recipient_emails: recRaw || null,
        custom_subject: subj || null,
        custom_body: body || null,
      });
      const out = res.outreach || {};
      const sent = out.sent_count || 0;
      const errs = out.send_errors || [];
      if (errs.length > 0 && fb) {
        fb.style.display = "block";
        fb.textContent = `Sent ${sent} email(s). Error: ${errs[0]}`;
        showToast("Email send failed — see error details below button.");
      } else {
        if (fb) {
          fb.style.display = "block";
          fb.textContent = `Success! Sent ${sent} email(s) immediately.`;
        }
        showToast(`Mass email launched! Sent ${sent} emails immediately.`);
      }
      await refreshAll();
    } catch (err) {
      if (fb) { fb.style.display = "block"; fb.textContent = "Error: " + err.message; }
      showToast(err.message);
    }
  });

  document.getElementById("mail-outreach-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiPost("/api/v1/outreach", {
        kind: "direct_mail",
        target: document.getElementById("dm-geo").value,
        count: Number(document.getElementById("dm-count").value),
        offer_code: document.getElementById("dm-code").value,
      });
      showToast("Direct mail 6x9 postcard proof rendered!");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("connection-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const rawTok = (document.getElementById("conn-token")?.value || "").trim();
      let creds = { token: rawTok || "configured" };
      if (rawTok.startsWith("{")) {
        try { creds = JSON.parse(rawTok); } catch {}
      } else if (rawTok) {
        creds = { access_token: rawTok, api_key: rawTok };
      }
      await apiPost("/api/v1/connections", {
        provider: document.getElementById("conn-provider").value,
        account_label: document.getElementById("conn-label").value,
        credentials: creds,
      });
      if (document.getElementById("conn-token")) document.getElementById("conn-token").value = "";
      showToast("Credentials encrypted & saved to vault!");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("ws-select")?.addEventListener("change", async (e) => {
    appState.workspaceId = e.target.value;
    localStorage.setItem("contagious_ws_id", appState.workspaceId);
    await refreshAll();
    showToast("Switched active brand workspace");
  });

  document.getElementById("btn-new-ws")?.addEventListener("click", async () => {
    const name = window.prompt("New brand workspace name:", "New Brand");
    if (!name) return;
    try {
      const res = await apiPost("/api/v1/workspaces", { name });
      appState.workspaceId = res.workspace.id;
      localStorage.setItem("contagious_ws_id", appState.workspaceId);
      await refreshAll();
      showToast(`Created workspace ${name}`);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-sync-metrics")?.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/v1/campaigns/sync", {});
      showToast(`Synced ${res.updated_count} active campaigns`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-toggle-scheduler")?.addEventListener("click", async () => {
    try {
      const running = appState.scheduler && appState.scheduler.running;
      await apiPost(running ? "/api/v1/scheduler/stop" : "/api/v1/scheduler/start", {});
      await refreshAll();
      showToast(running ? "24/7 Autopilot scheduler stopped" : "24/7 Autopilot scheduler running");
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-auth-modal")?.addEventListener("click", () => {
    document.getElementById("auth-modal").style.display = "grid";
  });
  document.getElementById("btn-close-auth")?.addEventListener("click", () => {
    document.getElementById("auth-modal").style.display = "none";
  });
  document.getElementById("login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiPost("/api/v1/auth/login", {
        email: document.getElementById("auth-email").value,
        password: document.getElementById("auth-pass").value,
      });
      appState.authToken = res.token;
      appState.workspaceId = res.user.workspace_id;
      localStorage.setItem("contagious_jwt", res.token);
      localStorage.setItem("contagious_ws_id", res.user.workspace_id);
      document.getElementById("auth-user-status").textContent = `Signed in as ${res.user.email}`;
      document.getElementById("auth-modal").style.display = "none";
      await refreshAll();
      showToast(`Signed in as ${res.user.email}`);
    } catch (err) {
      showToast(err.message);
    }
  });
  document.getElementById("btn-signup")?.addEventListener("click", async () => {
    try {
      const email = document.getElementById("auth-email").value;
      const password = document.getElementById("auth-pass").value;
      const res = await apiPost("/api/v1/auth/signup", { email, password, full_name: email.split("@")[0] });
      appState.authToken = res.token;
      appState.workspaceId = res.user.workspace_id;
      localStorage.setItem("contagious_jwt", res.token);
      localStorage.setItem("contagious_ws_id", res.user.workspace_id);
      document.getElementById("auth-user-status").textContent = `Signed in as ${res.user.email}`;
      document.getElementById("auth-modal").style.display = "none";
      await refreshAll();
      showToast(`Account created for ${res.user.email}`);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btn-create-key").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/v1/api_keys", { label: document.getElementById("apikey-label").value || "Developer Key" });
      document.getElementById("apikey-created").innerHTML = `New API Key: <code>${escapeHtml(res.api_key.api_key)}</code>`;
      showToast("API key generated!");
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("ig-posts-file")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const box = document.getElementById("ig-posts-raw");
      if (box) box.value = String(reader.result || "");
      showToast(`Loaded posts export from ${file.name}`);
    };
    reader.readAsText(file);
  });

  document.getElementById("btn-ig-load-sample")?.addEventListener("click", () => {
    const box = document.getElementById("ig-posts-raw");
    if (!box) return;
    box.value = [
      "caption,media_type,likes,comments,saves,shares,reach,duration_sec,timestamp",
      '"3 silent mistakes slowing down Meta Ads ROAS\n\nSave this before spending $1. Comment AUDIT for checklist. #metaads #growthmarketing #contagious",REELS,445,52,148,61,8900,42,2026-11-24T14:00:00Z',
      '"Case study: how a partner doubled qualified demos in 14 days\n\nTap link in bio for the breakdown. #casestudy #b2bmarketing #saas",CAROUSEL_ALBUM,330,31,112,38,5400,0,2026-11-21T15:30:00Z',
      '"Happy Friday from the studio!",IMAGE,34,2,1,0,580,0,2026-11-18T11:00:00Z',
      '"Behind the scenes: building an AI creative pipeline\n\nWhat slows your team down most? #founder #ugc #marketing",REELS,295,38,74,26,5100,36,2026-11-15T16:00:00Z',
      '"Before vs After: 5-slide creative teardown\n\nSave this framework for Q4. #creativestrategy #paidmedia",CAROUSEL_ALBUM,380,44,136,42,6200,0,2026-11-12T13:00:00Z',
    ].join("\n");
    showToast("Loaded sample Instagram multi-format CSV export.");
  });

  document.getElementById("ig-audit-history-select")?.addEventListener("change", (e) => {
    const found = appState.igAudits.find((a) => a.id === e.target.value);
    if (found) {
      appState.activeIgAudit = found;
      renderInstagramReport(found);
    }
  });

  document.getElementById("btn-ig-export-csv")?.addEventListener("click", () => {
    const a = appState.activeIgAudit;
    if (!a) { showToast("Run or select an Instagram audit first."); return; }
    window.open(`/api/v1/instagram/export_csv?workspace_id=${encodeURIComponent(appState.workspaceId)}&audit_id=${encodeURIComponent(a.id)}`, "_blank");
  });

  document.getElementById("btn-ig-download-md")?.addEventListener("click", () => {
    const a = appState.activeIgAudit;
    if (!a || !a.report_markdown) { showToast("Run or select an Instagram audit first."); return; }
    const blob = new Blob([a.report_markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `instagram-audit-${a.handle || "page"}.md`;
    link.click();
    URL.revokeObjectURL(url);
  });

  document.getElementById("btn-ig-download-html")?.addEventListener("click", () => {
    const a = appState.activeIgAudit;
    if (!a) { showToast("Run or select an Instagram audit first."); return; }
    const prof = a.profile || {};
    const pa = prof.audit || {};
    const ms = a.metrics_summary || {};
    const rec = a.recommendations || {};
    const sc = rec.scorecard || {};
    const cb = ms.competitor_benchmark || {};
    const ib = ms.industry_benchmarks || [];
    const stories = ms.stories_summary || {};
    const bpw = ms.best_posting_windows || [];
    const ht = ms.hashtag_leaderboard || [];
    const actions = rec.priority_actions || [];
    const next7 = rec.next_7_posts || [];
    const amp = rec.amplification_plan || [];
    const posts = a.post_analyses || [];
    const cmo = a.cmo_intelligence || (a.recommendations || {}).cmo_intelligence || {};
    const kw = cmo.keyword_intelligence || {};
    const prod = cmo.product_intelligence || {};
    const content = cmo.content_strategy || {};
    const nextAnat = cmo.next_post_anatomy || {};
    const patterns = cmo.pattern_identification || {};
    const ips = cmo.working_content_ips || [];
    const trends = cmo.market_trends || [];
    const pos = cmo.brand_positioning || {};
    const icp = cmo.icp_profile || {};
    const stp = cmo.stp_framework || {};
    const desires = cmo.customer_desire_elements || [];
    const nextBrief = cmo.suggestive_next_post_plan || {};
    const cal14 = cmo.content_calendar_14_day || [];
    const paidPerf = cmo.paid_performance_marketing || {};
    const bVoice = cmo.brand_voice || {};
    const convBases = cmo.conversion_baselines || [];
    const approvalRules = cmo.agent_approval_rules || {};

    const srcLabel = cleanDataSource(a.data_source);
    const isEstHtml = sc.is_estimated_sample ?? (a.data_source === "brand_intelligence_benchmark");
    const estBadge = isEstHtml ? '<span style="font-size:10px;background:#fef3c7;color:#92400e;padding:2px 6px;border-radius:4px;font-weight:700;vertical-align:middle;margin-left:4px;">Est.</span>' : '';
    const bestFmtClean = ms.best_format_display || cleanFormatName(ms.best_format || "REELS");
    const fmtBreak = ms.format_breakdown || {};

    // Visual Charts Data
    const chartFmtItems = Object.entries(fmtBreak).map(([k, st]) => ({
      label: cleanFormatName(k),
      er: Number(st.avg_er_pct || 0),
      save: Number(st.avg_save_rate_pct || 0),
      count: Number(st.count || 0),
    }));
    const maxChartEr = Math.max(1, ...chartFmtItems.map((x) => x.er), ...posts.map((p) => Number(p.engagement_rate_pct || 0)));
    const fmtChartHtml = chartFmtItems.map((x) => {
      const erW = Math.max(4, Math.round((x.er / maxChartEr) * 100));
      const saveW = Math.max(2, Math.round((x.save / maxChartEr) * 100));
      return `<div style="margin-bottom:10px;">
        <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;"><strong>${escapeHtml(x.label)} (${x.count} items)</strong><span>Est. Interaction: <strong>${x.er}%</strong> &bull; Saves: <strong>${x.save}%</strong></span></div>
        <div style="height:8px;background:#f1f5f9;border-radius:4px;overflow:hidden;margin-bottom:2px;"><div style="width:${erW}%;height:100%;background:#0f172a;"></div></div>
        <div style="height:6px;background:#f1f5f9;border-radius:4px;overflow:hidden;"><div style="width:${saveW}%;height:100%;background:#059669;"></div></div>
      </div>`;
    }).join("");

    const postChartHtml = posts.filter((p) => p.media_type !== "STORIES").map((p) => {
      const erW = Math.max(4, Math.round((Number(p.engagement_rate_pct || 0) / maxChartEr) * 100));
      return `<div style="display:flex;align-items:center;gap:8px;font-size:11.5px;margin-bottom:5px;">
        <span style="min-width:95px;font-weight:600;">#${p.index} ${escapeHtml(cleanFormatName(p.media_type))}</span>
        <div style="flex:1;height:8px;background:#f1f5f9;border-radius:4px;overflow:hidden;"><div style="width:${erW}%;height:100%;background:#2563eb;"></div></div>
        <span style="min-width:46px;text-align:right;font-weight:700;">${p.engagement_rate_pct}%</span>
      </div>`;
    }).join("");

    const compRows = [
      `<tr style="background:#f8fafc;font-weight:600;"><td>@${escapeHtml(a.handle)} (You)</td><td>${isEstHtml ? "~" : ""}${Number(prof.followers_count || 0).toLocaleString()}${isEstHtml ? " (Est.)" : ""}</td><td>${a.post_count}</td><td><span class="badge badge-winner">${ms.avg_public_er_pct ?? 0}% Public (${ms.avg_engagement_rate_pct || 0}% Est.)</span></td><td>${ms.avg_save_rate_pct || 0}%</td><td>${escapeHtml(bestFmtClean)}</td><td>-</td><td>${escapeHtml(srcLabel)}</td></tr>`,
      ...(cb.competitors || []).map((c) => {
        const cSim = String(c.data_source || "").toLowerCase().includes("sim") || String(c.data_source || "").toLowerCase().includes("benchmark");
        const cFolStr = `${cSim ? "~" : ""}${Number(c.followers_count || 0).toLocaleString()}${cSim ? " (Est.)" : ""}`;
        return `<tr><td>@${escapeHtml(c.handle)}</td><td>${cFolStr}</td><td>${c.post_count || "-"}</td><td>${c.avg_public_er_pct ?? c.avg_er_pct}% Public (${c.avg_er_pct}% Est.)</td><td>${c.avg_save_rate_pct}%</td><td>${escapeHtml(cleanFormatName(c.best_format))}</td><td>${escapeHtml(c.top_pillar)}</td><td>${escapeHtml(cleanDataSource(c.data_source))}</td></tr>`;
      })
    ].join("");

    const indRows = ib.map((b) => {
      const delta = b.delta_pct === null ? "-" : (b.delta_pct >= 0 ? `+${b.delta_pct}%` : `${b.delta_pct}%`);
      const deltaClass = b.delta_pct !== null && b.delta_pct >= 0 ? "text-success" : (b.delta_pct !== null ? "text-danger" : "");
      return `<tr><td><strong>${escapeHtml(cleanFormatName(b.format))}</strong></td><td>${escapeHtml(b.your_display || (b.your_avg_er_pct + "%"))}</td><td>${escapeHtml(b.industry_display || (b.industry_er_pct + "%"))}</td><td class="${deltaClass}"><strong>${delta}</strong></td><td>${escapeHtml(b.guidance)}</td></tr>`;
    }).join("");

    const actionsHtml = actions.map((act) => {
      const p = act.priority || "P1";
      const pClass = p === "P0" ? "badge-p0" : (p === "P1" ? "badge-p1" : "badge-p2");
      return `<tr><td><span class="badge ${pClass}">${escapeHtml(p)}</span></td><td><strong>${escapeHtml(act.area || "")}</strong><div style="font-size:11px;color:#334155;margin-top:2px;">${escapeHtml(act.recommendation || "")}</div></td><td style="font-size:11px;color:#334155;"><strong>${escapeHtml(act.owner || "Brand Team")}</strong><br><span style="color:#64748b;">${escapeHtml(act.by_when || "-")}</span></td></tr>`;
    }).join("");

    const catalogRows = (prod.full_catalog_apparel || []).map((c) => {
      const hasValidUrl = c.product_url && /^https?:\/\//i.test(String(c.product_url)) && !/\[URL/i.test(String(c.product_url));
      const skuHtml = hasValidUrl
        ? `<a href="${escapeHtml(c.product_url)}" target="_blank" style="color:var(--accent);text-decoration:none;">${escapeHtml(c.hero_sku)}</a>`
        : `${escapeHtml(c.hero_sku)}${c.product_url ? ` <span class="badge badge-opt">${escapeHtml(c.product_url)}</span>` : ""}`;
      const specs = [
        c.scent_family ? `Scent Family: ${c.scent_family}` : (c.colors ? `Colors: ${c.colors}` : ""),
        c.volumes ? `Volumes: ${c.volumes}` : (c.variants ? `Variants: ${c.variants}` : (c.sizes ? `Sizes: ${c.sizes}` : "")),
        c.variant_options ? `Options: ${c.variant_options}` : "",
        c.care_instructions ? `Care: ${c.care_instructions}` : "",
      ].filter(Boolean).join(" • ");
      const copyLine = c.brand_copy ? `<div style="font-size:10px;color:#334155;margin-top:2px;"><strong>Brand Copy:</strong> ${escapeHtml(c.brand_copy)}</div>` : "";
      return `<tr><td><strong>${escapeHtml(c.category)}</strong></td><td>${skuHtml}${specs ? `<div style="font-size:10.5px;color:#475569;margin-top:2px;">${escapeHtml(specs)}</div>` : ""}${copyLine}</td><td>${escapeHtml(c.fiber_and_origin || "-")}</td><td><strong>${escapeHtml(c.price_range)}</strong><div style="font-size:10.5px;color:#64748b;">${escapeHtml(c.stock_status || "")}${c.price_verified_date ? ` • Checked: ${escapeHtml(c.price_verified_date)}` : ""}</div></td></tr>`;
    }).join("");

    const claimsRows = (prod.claims_and_services_register || []).map((r) =>
      `<tr><td>${escapeHtml(r.claim)}</td><td><span class="badge badge-opt">${escapeHtml(r.status)}</span></td><td>${escapeHtml(r.owner_to_confirm)}</td><td>${escapeHtml(r.last_checked)}</td></tr>`
    ).join("");

    const eventsRows = (stp.events_calendar || []).map((e) =>
      `<tr><td><strong>${escapeHtml(e.event)}</strong><div style="font-size:10.5px;color:#64748b;">${escapeHtml(e.dates)}</div></td><td>${escapeHtml(e.buying_trigger)}</td><td>${escapeHtml(e.content_angle)}</td><td>${escapeHtml(e.approval_required)}</td></tr>`
    ).join("");

    const fmtEvidenceRows = Object.entries(fmtBreak)
      .filter(([fmt]) => String(fmt || "").toUpperCase() !== "STORIES")
      .map(([fmt, st]) => {
        const fUp = String(fmt || "").toUpperCase();
        const saveVal = st.avg_save_rate_pct ?? 0;
        const finding = fUp.includes("REEL")
          ? "Hold & real-use motion"
          : (fUp.includes("CAROUSEL")
            ? `Top bookmark format (${saveVal}% saves) — fits checklists & breakdowns`
            : "Lower sample reach — upgrade stills into Carousels or Reels");
        return `<tr><td><strong>${escapeHtml(cleanFormatName(fmt))}</strong> (${st.count})</td><td>${st.avg_er_pct}%${estBadge}</td><td>${saveVal}%${estBadge}</td><td>${escapeHtml(finding)}</td></tr>`;
      }).join("");
    const intakeRowsPrint = (nextBrief.owner_intake_form || []).map((r) => {
      const ok = String(r.status || "").startsWith("Pre-filled");
      return `<tr><td><strong>${escapeHtml(r.field)}</strong></td><td><span class="badge ${ok ? "badge-winner" : "badge-opt"}">${escapeHtml(r.status)}</span></td><td>${escapeHtml(r.value)}</td><td>${escapeHtml(r.owner_check)}</td></tr>`;
    }).join("");
    const verdictMetaPrint = computeIgVerdictSummary(posts, ms, cmo);
    const bioKwPrint = cmo.bio_keyword || "GUIDE";
    const postKwPrint = (nextBrief.dm_automation_spec && nextBrief.dm_automation_spec.trigger_word) || nextBrief.cta_keyword || cmo.post_keyword || "POST";

    const storyboardRows = (nextBrief.storyboard || []).map((s) =>
      `<tr><td><strong>Scene ${s.scene} (${escapeHtml(s.timecode)})</strong></td><td>${escapeHtml(s.visual_action)}</td><td>&ldquo;${escapeHtml(s.audio_script)}&rdquo;</td><td><code>${escapeHtml(s.on_screen_text)}</code></td></tr>`
    ).join("");

    const cal14CardsPrint = (cal14 || []).map((c) => {
      const seriesTxt = c.series || c.ip_title || "-";
      const pillarTxt = c.pillar || "-";
      const statusTxt = c.status || "Pending";
      const isBlk = !verdictMetaPrint.gatePassed || /blocked/i.test(statusTxt);
      const isRdy = Boolean(c.can_schedule) && !isBlk;
      const stCls = isBlk ? "badge-opt" : (isRdy ? "badge-winner" : "badge-solid");
      return `<div class="cal-card-print">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;flex-wrap:wrap;margin-bottom:4px;">
          <div><strong>${escapeHtml(c.day)}</strong> <span style="color:#64748b;">&bull; ${escapeHtml(c.scheduled_time)}</span></div>
          <div style="display:flex;gap:4px;"><span class="badge badge-format">${escapeHtml(cleanFormatName(c.format))}</span><span class="badge ${stCls}">${escapeHtml(statusTxt)}</span></div>
        </div>
        <div style="font-size:11.5px;"><strong>${escapeHtml(seriesTxt)}</strong> (${escapeHtml(pillarTxt)})${c.hero_sku ? ` &mdash; ${escapeHtml(c.hero_sku)}` : ""}</div>
        <div style="font-size:11px;color:#334155;margin:3px 0;"><strong>Hook:</strong> ${escapeHtml(c.hook)}</div>
        <div style="font-size:10.5px;color:#475569;"><strong>CTA:</strong> <code>${escapeHtml(c.cta)}</code> &bull; <strong>Goal:</strong> ${escapeHtml(c.goal_target || "Log baseline")}</div>
      </div>`;
    }).join("");

    const multiUseTags = ht.filter((t) => Number(t.uses || 0) >= 2);
    const singleUseTagNames = ht.filter((t) => Number(t.uses || 0) < 2).map((t) => t.tag);
    const htPrintRows = (multiUseTags.length ? multiUseTags : ht.slice(0, 3)).map((t) =>
      `<tr><td><code>${escapeHtml(t.tag)}</code></td><td>${t.uses}</td><td>${t.avg_er_pct}%</td><td>${t.avg_saves ?? "-"}</td><td>${escapeHtml(t.verdict)}</td></tr>`
    ).join("");

    const stpRows = (stp.segmentation || []).map((s) =>
      `<tr><td><strong>${escapeHtml(s.segment)}</strong></td><td>${escapeHtml(s.profile)}</td><td>${escapeHtml(s.wardrobe_need)}</td></tr>`
    ).join("");

    const postCardsPrint = posts.map((p) => {
      let tierBadge = "badge-solid";
      if (p.tier === "Top Winner") tierBadge = "badge-winner";
      else if (p.tier === "High Performer") tierBadge = "badge-high";
      else if (p.tier === "Needs Optimization") tierBadge = "badge-opt";

      const metricsStr = p.media_type === "STORIES"
        ? `Completion: <strong>${p.completion_rate_pct ?? 0}%</strong> &bull; ${p.replies || 0} DM replies`
        : `Likes ${Number(p.like_count || 0).toLocaleString()} &bull; Comm ${p.comments_count || 0} &bull; Saves ${p.saved || 0} &bull; Shares ${p.shares || 0} &bull; ${p.public_er_pct ?? p.engagement_rate_pct}% pub (${p.engagement_rate_pct}% est.)`;

      return `<div class="cal-card-print">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;flex-wrap:wrap;margin-bottom:3px;">
          <div><strong>#${p.index} ${escapeHtml(cleanFormatName(p.media_type))}</strong> <span style="color:#64748b;">&bull; ${escapeHtml(p.pillar)}</span></div>
          <span class="badge ${tierBadge}">${escapeHtml(p.tier)} (${p.hook_score}/100)</span>
        </div>
        <div style="font-size:11px;color:#0f172a;margin-bottom:3px;"><strong>Hook:</strong> ${escapeHtml(p.hook_preview)}</div>
        <div style="font-size:10.5px;color:#475569;margin-bottom:3px;">${metricsStr}</div>
        <div style="font-size:10.5px;color:#065f46;"><strong>Next Fix:</strong> ${escapeHtml(p.recommendation)}</div>
      </div>`;
    }).join("");

    const ownerChecksPrint = (nextBrief.owner_approval_checks || []).length
      ? nextBrief.owner_approval_checks
      : (nextBrief.pre_flight_gates || []).slice(1, 4).map((g) => ({ check: g.gate, status: g.status, detail: g.detail }));
    const kwRefPrintRows = [
      ...(kw.winning_keywords || []).map((k) => `<tr><td><strong>${escapeHtml(k.keyword)}</strong></td><td><span class="badge badge-winner">${escapeHtml(typeof k.avg_er_pct === "number" ? k.avg_er_pct + "%" : k.avg_er_pct)}</span><div style="font-size:10px;color:#64748b;">${escapeHtml(k.save_multiplier || "")}</div></td><td>${escapeHtml(k.rationale)}</td></tr>`),
      ...(kw.losing_keywords || []).map((k) => `<tr><td><del>${escapeHtml(k.keyword)}</del></td><td><span class="badge badge-opt">${escapeHtml(k.fatigue_verdict || "Drop")}</span></td><td>${escapeHtml(k.rationale)}</td></tr>`),
    ].join("");

    const dateStr = new Date().toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
    const dmSpec = nextBrief.dm_automation_spec || {};
    const storyPlan = nextBrief.story_support_plan || {};
    const preChecks = nextBrief.pre_flight_checks || [];

    const docHtml = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Owner Brief &amp; Reference Appendix — @${escapeHtml(a.handle)}</title>
<style>
  :root {
    --bg: #f8fafc;
    --card: #ffffff;
    --border: #cbd5e1;
    --ink: #0f172a;
    --muted: #64748b;
    --accent: #2563eb;
  }
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    background: var(--bg);
    color: var(--ink);
    margin: 0;
    padding: 20px 14px;
    line-height: 1.45;
    font-size: 12px;
  }
  .container { max-width: 1080px; margin: 0 auto; }
  .section-divider {
    margin: 14px 0 8px 0;
    padding: 7px 14px;
    background: #0f172a;
    color: #ffffff;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    break-inside: avoid;
    page-break-inside: avoid;
    break-after: avoid;
    page-break-after: avoid;
  }
  .page-break { break-before: page; page-break-before: always; }
  .header-card {
    background: #0f172a;
    color: #ffffff;
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 10px;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    flex-wrap: wrap;
    gap: 10px;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  .brand-title { font-size: 19px; font-weight: 800; margin: 0 0 4px 0; }
  .brand-sub { color: #cbd5e1; font-size: 11.5px; margin: 0; }
  .brand-sub a { color: #38bdf8; text-decoration: none; }
  .btn-print { background: #ffffff; color: #0f172a; border: none; font-weight: 700; padding: 7px 14px; border-radius: 6px; cursor: pointer; font-size: 12px; }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
    margin-bottom: 10px;
  }
  .card-title { font-size: 13.5px; font-weight: 700; margin: 0 0 7px 0; color: #0f172a; display: flex; align-items: center; justify-content: space-between; gap: 8px; break-after: avoid; page-break-after: avoid; }
  table { width: 100%; table-layout: fixed; border-collapse: collapse; border: 1px solid var(--border); margin: 6px 0; font-size: 11px; }
  th { background: #f1f5f9; color: #334155; font-weight: 700; text-transform: uppercase; font-size: 9.5px; padding: 5px 7px; text-align: left; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
  td { padding: 5px 7px; border-bottom: 1px solid #e2e8f0; vertical-align: top; overflow-wrap: anywhere; word-break: break-word; white-space: normal; }
  tr { break-inside: avoid; page-break-inside: avoid; }
  tr:last-child td { border-bottom: none; }
  thead { display: table-header-group; }
  .badge { display: inline-block; padding: 2px 6px; border-radius: 9999px; font-size: 9.5px; font-weight: 600; white-space: normal; line-height: 1.25; break-inside: avoid; }
  .badge-winner { background: #ecfdf5; color: #065f46; border: 1px solid #a7f3d0; }
  .badge-high { background: #eff6ff; color: #1e40af; border: 1px solid #bfdbfe; }
  .badge-solid { background: #f1f5f9; color: #475569; border: 1px solid #cbd5e1; }
  .badge-opt { background: #fff1f2; color: #9f1239; border: 1px solid #fecdd3; }
  .badge-format { background: #f1f5f9; color: #0f172a; border: 1px solid #cbd5e1; }
  .badge-p0 { background: #dc2626; color: #ffffff; border-radius: 4px; }
  .badge-p1 { background: #ea580c; color: #ffffff; border-radius: 4px; }
  .badge-p2 { background: #475569; color: #ffffff; border-radius: 4px; }
  .impact-text { color: #059669; font-weight: 600; }
  .callout-box { background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 9px 12px; color: #166534; font-size: 11.5px; }
  .warn-box { background: #fffbeb; border: 1px solid #fde68a; border-radius: 6px; padding: 9px 12px; color: #92400e; font-size: 11.5px; }
  pre.bio-box { background: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 10px 12px; white-space: pre-wrap; font-family: inherit; font-size: 11.5px; color: #1e293b; line-height: 1.45; margin: 4px 0; }
  code { background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 10.5px; }
  .meta-pills { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
  .meta-pill { background: rgba(255,255,255,0.16); padding: 2px 8px; border-radius: 20px; font-size: 10.5px; }
  .split-2-print { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .cal-grid-print { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .cal-card-print { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; background: #ffffff; break-inside: avoid; page-break-inside: avoid; }
  @media print {
    @page { margin: 10mm 11mm; }
    body { background: #ffffff; padding: 0; font-size: 11px; }
    .no-print { display: none !important; }
    .header-card, .section-divider { background: #0f172a !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  }
</style>
</head>
<body>
<div class="container">
  <div class="header-card">
    <div>
      <div class="brand-title">@${escapeHtml(a.handle)} — Owner Execution Brief &amp; Reference Appendix</div>
      <div class="brand-sub">
        ${escapeHtml(prof.category || "D2C Brand")} &bull;
        Site: <a href="${escapeHtml(prof.website || "#")}" target="_blank">${escapeHtml(prof.website || "None")}</a> &bull;
        Date: ${dateStr}
      </div>
      <div class="meta-pills">
        <span class="meta-pill">${isEstHtml ? "~" : ""}${Number(prof.followers_count || 0).toLocaleString()} Followers ${isEstHtml ? "(Est. Placeholder — Verify Live)" : ""}</span>
        <span class="meta-pill">${a.post_count}-Item Sample</span>
        <span class="meta-pill">${escapeHtml(srcLabel)}</span>
        <span class="meta-pill">${ms.posts_per_week || 0} Posts/Week</span>
      </div>
    </div>
    <div class="no-print">
      <button onclick="window.print()" class="btn-print">Print / Save as PDF</button>
    </div>
  </div>

  ${isEstHtml ? `
  <div class="warn-box" style="margin-bottom:8px;border-left:4px solid #b45309;">
    <strong>SIMULATED SAMPLE DATA — NOT LIVE @${escapeHtml(a.handle)} POSTS:</strong>
    No Instagram Insights token or CSV export was connected, so these ${posts.length} items, saves, shares, est. views, and peer figures are illustrative category templates for @${escapeHtml(a.handle)}. Verify live follower count, Insights, and product feed before running live posts or paid ads.
  </div>` : ""}

  ${!verdictMetaPrint.gatePassed ? `
  <div class="warn-box" style="margin-bottom:10px;border-left:4px solid #dc2626;background:#fef2f2;border-color:#fecaca;color:#991b1b;">
    <strong>DATA-SUFFICIENCY GATE — SCHEDULING BLOCKED:</strong> ${escapeHtml(verdictMetaPrint.gateStatus)}
    ${verdictMetaPrint.requiredActions.length ? `<div style="margin-top:3px;">Next: ${escapeHtml(verdictMetaPrint.requiredActions.join(" • "))}</div>` : ""}
  </div>` : ""}

  <div class="section-divider" style="margin-top:0;">Owner Layer (Decision Brief, Post Spec, 14-Day Plan &amp; Roadmap)</div>

  <div class="card">
    <div class="card-title">1. Verdict &amp; Next Post</div>
    <div class="callout-box" style="margin-bottom:8px;">
      <strong>What To Post Next:</strong>
      <strong>Do More</strong> ${escapeHtml(verdictMetaPrint.topStr)} &bull;
      <strong>Fix Now</strong> missing CTA (${ms.missing_cta_count ?? 0} of ${ms.feed_post_count ?? posts.length} feed posts miss a prompt) &amp; zero conversion tracking &bull;
      <strong>Stop Doing</strong> ${escapeHtml(verdictMetaPrint.bottomStr)}.
    </div>
    ${nextBrief.owner_card ? `
    <div class="split-2-print">
      <div class="callout-box" style="margin:0;">
        <div style="margin-bottom:5px;"><strong>Post This:</strong> ${escapeHtml(nextBrief.owner_card.post_this || "")}</div>
        <div><strong>Why:</strong> ${escapeHtml(nextBrief.owner_card.why || "")}</div>
      </div>
      <div class="warn-box" style="margin:0;">
        <div style="margin-bottom:5px;"><strong>Expected Result:</strong> ${escapeHtml(nextBrief.owner_card.expected_result || "")}</div>
        <div><strong>What We Need From You:</strong> ${escapeHtml(nextBrief.owner_card.what_we_need_from_you || "")}</div>
      </div>
    </div>` : ""}
    ${intakeRowsPrint ? `
    <div style="margin-top:8px;">
      <div style="font-weight:700;font-size:11px;margin-bottom:3px;">Quick Owner Intake Form (One Row Per Field — Unblock Scheduling)</div>
      <table class="intake-table">
        <thead><tr><th style="width:20%;">Field</th><th style="width:16%;">Status</th><th style="width:36%;">Website / Input Value</th><th style="width:28%;">Question For Owner</th></tr></thead>
        <tbody>${intakeRowsPrint}</tbody>
      </table>
    </div>` : ""}
    ${nextBrief.product_tags ? `<div style="margin-top:8px;padding:7px 10px;border:1px solid #bfdbfe;border-radius:6px;background:#eff6ff;font-size:11.5px;color:#1e3a8a;"><strong>Instagram Shopping Product Tags:</strong> ${escapeHtml(nextBrief.product_tags)}</div>` : ""}
  </div>

  <div class="card">
    <div class="card-title">2. ${escapeHtml(nextBrief.carousel_auto_publish_tier?.tier_label || "Next Post Spec")} <span class="badge ${verdictMetaPrint.gatePassed ? "badge-winner" : "badge-opt"}">${escapeHtml(nextBrief.carousel_auto_publish_tier?.scheduled_slot || "Blocked (Needs Input)")}</span></div>
    ${(nextBrief.carousel_auto_publish_tier?.slides || []).length ? `
    <table>
      <thead><tr><th style="width:10%;">Slide</th><th style="width:32%;">Overlay Headline</th><th style="width:58%;">Visual &amp; Production Notes</th></tr></thead>
      <tbody>${nextBrief.carousel_auto_publish_tier.slides.map((s) => `<tr><td><strong>Slide ${s.slide}</strong></td><td>${escapeHtml(s.headline)}</td><td>${escapeHtml(s.visual)}</td></tr>`).join("")}</tbody>
    </table>` : ""}
    <div class="split-2-print" style="margin-top:8px;">
      <div>
        <div style="font-weight:700;font-size:11.5px;margin-bottom:3px;">Caption Draft (+ Pinned Comment)</div>
        <pre class="bio-box">${escapeHtml(nextBrief.caption_copy || "")}</pre>
        <div style="font-size:11px;color:#475569;margin-top:4px;"><strong>Pinned:</strong> ${escapeHtml(nextBrief.pinned_comment || "")}</div>
      </div>
      <div>
        <div style="font-weight:700;font-size:11.5px;margin-bottom:3px;">Auto-DM Reply ('${escapeHtml(postKwPrint)}') &amp; Stories</div>
        <pre class="bio-box">${escapeHtml(dmSpec.instant_response || "")}</pre>
        ${storyPlan.frame_1 ? `<div style="font-size:11px;color:#334155;margin-top:4px;"><strong>Stories Support:</strong> &bull; ${escapeHtml(storyPlan.frame_1)}<br>&bull; ${escapeHtml(storyPlan.frame_2 || "")}</div>` : ""}
      </div>
    </div>
    ${ownerChecksPrint.length ? `
    <div style="margin-top:8px;">
      <div style="font-weight:700;font-size:11.5px;margin-bottom:4px;">Owner Pre-Publish Checklist</div>
      <table>
        <thead><tr><th style="width:24%;">Check</th><th style="width:24%;">Status</th><th style="width:52%;">What to Confirm</th></tr></thead>
        <tbody>${ownerChecksPrint.map((g) => `<tr><td><strong>${escapeHtml(g.check || g.gate)}</strong></td><td><span class="badge ${String(g.status || "").startsWith("READY") || String(g.status || "").startsWith("PASS") || String(g.status || "").startsWith("ROLLED") ? "badge-winner" : "badge-opt"}">${escapeHtml(g.status)}</span></td><td>${escapeHtml(g.detail)}</td></tr>`).join("")}</tbody>
      </table>
    </div>` : ""}
  </div>

  <div class="card">
    <div class="card-title">3. What Works &amp; What Doesn't <span class="badge badge-opt">${isEstHtml ? "Simulated Sample (Not Live Insights)" : escapeHtml(srcLabel)}</span></div>
    <table>
      <thead><tr><th style="width:20%;">Feed Format</th><th style="width:16%;">Est. Interaction</th><th style="width:14%;">Save Rate</th><th style="width:50%;">Sample Finding</th></tr></thead>
      <tbody>${fmtEvidenceRows}</tbody>
    </table>
    <div style="margin-top:6px;">
      <div style="font-weight:700;font-size:11px;color:#b91c1c;margin-bottom:3px;">Stop / Fix Now</div>
      ${(patterns.retention_failure_patterns || []).map((p) => `<div style="font-size:11px;margin-bottom:2px;">&bull; <strong>${escapeHtml(p.failure_name)}:</strong> ${escapeHtml(p.remediation)}</div>`).join("")}
      <div style="font-size:10.5px;color:#475569;margin-top:3px;">&bull; <strong>Stories (measured by completion rate, not feed % interacted):</strong> ${stories.count || 0} audited (${stories.avg_completion_pct || 0}% completion, ${stories.total_replies || 0} DM replies).</div>
    </div>
  </div>

  <div class="card">
    <div class="card-title">4. Next 14 Days (3 Feed Posts/Week + Stories — Compact Schedule)</div>
    ${cmo.calendar_guardrails_note ? `<div style="font-size:10.5px;color:#475569;margin:-3px 0 6px 0;">${escapeHtml(cmo.calendar_guardrails_note)}</div>` : ""}
    <div class="cal-grid-print">${cal14CardsPrint}</div>
  </div>

  <div class="card" style="break-inside:avoid;page-break-inside:avoid;">
    <div class="card-title">5. Roadmap &amp; Bio Rewrite</div>
    <div style="display:grid;grid-template-columns:1.45fr 1fr;gap:10px;align-items:start;">
      <table style="margin:0;">
        <thead><tr><th style="width:9%;">Pri</th><th style="width:62%;">Action &amp; Next Step</th><th style="width:29%;">Owner &amp; Date</th></tr></thead>
        <tbody>${actionsHtml}</tbody>
      </table>
      <div style="padding:7px 9px;border:1px solid var(--border);border-radius:6px;background:#f8fafc;">
        <div style="font-weight:700;font-size:11px;color:#059669;margin-bottom:3px;">P0 Bio Rewrite ('${escapeHtml(bioKwPrint)}' Bio vs '${escapeHtml(postKwPrint)}' Post)</div>
        <pre class="bio-box" style="margin:0;padding:6px 8px;font-size:10.5px;">${escapeHtml(rec.suggested_bio || "")}</pre>
      </div>
    </div>
  </div>

  <div class="page-break">
  <div class="section-divider" style="margin-top:0;">Reference Layer (Agent Appendix — Expanded for Print)</div>

  <div class="card">
    <div class="card-title">6. Customer &amp; Product Profile</div>
    <div class="split-2-print" style="margin-bottom:8px;">
      <div>
        <div><strong>Target Buyer:</strong> ${escapeHtml(icp.persona_name || "")} &bull; ${escapeHtml(icp.demographics || "")}</div>
        <div style="margin-top:3px;color:#b91c1c;"><strong>Key Objections:</strong> ${escapeHtml(Array.isArray(icp.core_objections) ? icp.core_objections.join(" | ") : (icp.core_objections || ""))}</div>
      </div>
      <div>
        <div><strong>Positioning Gap:</strong> ${escapeHtml(pos.brand_white_space || "")}</div>
        <div style="margin-top:3px;"><strong>Peers &amp; Exclusion:</strong> ${escapeHtml([pos.competitor_landscape, typeof stp.targeting === "string" ? stp.targeting : ""].filter(Boolean).join(" | "))}</div>
      </div>
    </div>
    <table>
      <thead><tr><th style="width:24%;">Customer Segment</th><th style="width:36%;">Audience &amp; Timing</th><th style="width:40%;">Hero Products &amp; Format</th></tr></thead>
      <tbody>${stpRows}</tbody>
    </table>
    ${catalogRows ? `<div style="font-weight:700;margin:8px 0 3px 0;">Product Catalogue Gate (Verify Live Store URLs, ₹ Prices &amp; Stock)</div>
    <table><thead><tr><th style="width:16%;">Category</th><th style="width:38%;">Hero Item, Links &amp; Care</th><th style="width:24%;">Composition / Origin / Specs</th><th style="width:22%;">Price (₹) &amp; Stock</th></tr></thead><tbody>${catalogRows}</tbody></table>` : ""}
    ${claimsRows ? `<div style="font-weight:700;margin:8px 0 3px 0;">Services &amp; Claims Register</div>
    <table><thead><tr><th style="width:38%;">Claim</th><th style="width:20%;">Status</th><th style="width:22%;">Owner to Confirm</th><th style="width:20%;">Last Checked</th></tr></thead><tbody>${claimsRows}</tbody></table>` : ""}
    ${eventsRows ? `<div style="font-weight:700;margin:8px 0 3px 0;">2026–2027 Key Events Calendar</div>
    <table><thead><tr><th style="width:24%;">Event &amp; Dates</th><th style="width:24%;">Trigger</th><th style="width:28%;">Planned Content</th><th style="width:24%;">Approval Gate</th></tr></thead><tbody>${eventsRows}</tbody></table>` : ""}
  </div>

  <div class="card">
    <div class="card-title">7. Competitor Benchmarks</div>
    <table>
      <thead><tr><th style="width:16%;">Account</th><th style="width:11%;">Followers</th><th style="width:7%;">Items</th><th style="width:18%;">% Interacted</th><th style="width:10%;">Saved</th><th style="width:11%;">Format</th><th style="width:15%;">Top Type</th><th style="width:12%;">Source</th></tr></thead>
      <tbody>${compRows}</tbody>
    </table>
    <table style="margin-top:8px;">
      <thead><tr><th style="width:14%;">Format</th><th style="width:18%;">Your Public %</th><th style="width:18%;">Peer / Reference % (Est.)</th><th style="width:10%;">Gap</th><th style="width:40%;">Guidance</th></tr></thead>
      <tbody>${indRows}</tbody>
    </table>
  </div>

  <div class="card">
    <div class="card-title">8. All ${posts.length} Audited Posts</div>
    <div class="cal-grid-print">${postCardsPrint}</div>
  </div>

  <div class="card">
    <div class="card-title">9. Agent Operating Rules, Shoot Script, Hashtags &amp; Glossary</div>
    <table>
      <thead><tr><th style="width:20%;">Series</th><th style="width:22%;">Rotation</th><th style="width:18%;">Evidence Status</th><th style="width:40%;">First Episode</th></tr></thead>
      <tbody>${ips.map((ip) => `<tr><td><strong>${escapeHtml(ip.ip_title)}</strong></td><td>${escapeHtml(ip.recommended_cadence)}</td><td><span class="badge badge-winner">${escapeHtml(String(ip.target_er_pct || ""))}</span></td><td>${escapeHtml(ip.first_episode_concept)}</td></tr>`).join("")}</tbody>
    </table>
    <div style="margin-top:8px;">
      <div style="font-weight:700;margin-bottom:3px;">Keywords &amp; Banned Phrases</div>
      <table><thead><tr><th style="width:26%;">Keyword / Phrase</th><th style="width:22%;">Status</th><th style="width:52%;">Note</th></tr></thead><tbody>${kwRefPrintRows}</tbody></table>
    </div>
    ${(nextBrief.pre_flight_gates || []).length ? `
    <div style="margin-top:8px;">
      <div style="font-weight:700;margin-bottom:3px;">Technical Agent Pre-Flight Gates (Including Shoot Reel Pacing &amp; URL/Claim Checks)</div>
      <table><thead><tr><th style="width:24%;">Gate</th><th style="width:24%;">Status</th><th style="width:52%;">Technical Detail</th></tr></thead>
      <tbody>${nextBrief.pre_flight_gates.map((g) => `<tr><td><strong>${escapeHtml(g.gate)}</strong></td><td><span class="badge ${g.status.startsWith("PASS") ? "badge-winner" : "badge-opt"}">${escapeHtml(g.status)}</span></td><td>${escapeHtml(g.detail)}</td></tr>`).join("")}</tbody></table>
    </div>` : ""}
    <div class="split-2-print" style="margin-top:8px;">
      <div>
        <div style="font-weight:700;margin-bottom:3px;">Brand Voice &amp; Approval Gates</div>
        <div style="font-size:11px;"><strong>Tone:</strong> ${escapeHtml((bVoice.tone_words || []).join(", "))} &bull; <strong>Language:</strong> ${escapeHtml(bVoice.language_policy || "")}</div>
        ${(approvalRules.human_approval_required || []).map((r) => `<div style="font-size:11px;">&bull; ${escapeHtml(r)}</div>`).join("")}
      </div>
      <div>
        <div style="font-weight:700;margin-bottom:3px;">Hashtag Check (${multiUseTags.length} multi-post tag${multiUseTags.length === 1 ? "" : "s"}; ${singleUseTagNames.length} single-post tags omitted from print)</div>
        <table><thead><tr><th style="width:28%;">Tag</th><th style="width:12%;">Uses</th><th style="width:18%;">% Interacted</th><th style="width:14%;">Saves</th><th style="width:28%;">Status</th></tr></thead><tbody>${htPrintRows}</tbody></table>
      </div>
    </div>
    <div style="font-weight:700;margin:8px 0 3px 0;">${escapeHtml(nextBrief.creator_shoot_tier_label || "Follow-Up Shoot Reel Shot List")}</div>
    <table>
      <thead><tr><th style="width:18%;">Scene</th><th style="width:30%;">Visual Direction</th><th style="width:32%;">Timed Spoken Audio (&le; 2.8 w/s)</th><th style="width:20%;">On-Screen Text</th></tr></thead>
      <tbody>${storyboardRows}</tbody>
    </table>
    <div style="margin-top:8px;padding:8px 10px;border:1px solid var(--border);border-radius:6px;background:#f8fafc;font-size:11px;color:#475569;">
      <strong>Glossary:</strong> ${escapeHtml(cmo.plain_english_glossary || "% Who Interacted = (Likes + Comments) / Followers • Saved for Later = Bookmarks / Est. Views • Ready Without Shoot = Existing studio stills • Tracked Orders / Ad Return = Sales tracked from ads.")}
    </div>
  </div>
  </div>
</div>
</body>
</html>`;

    const blob = new Blob([docHtml], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `instagram-report-${a.handle || "page"}.html`;
    link.click();
    URL.revokeObjectURL(url);
  });
  document.getElementById("ig-ask-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const qEl = document.getElementById("ig-ask-input");
    const ansEl = document.getElementById("ig-ask-answer");
    const q = (qEl?.value || "").trim();
    if (!q) return;
    try {
      const res = await apiPost("/api/v1/instagram/ask", {
        question: q,
        audit_id: appState.activeIgAudit?.id || null,
      });
      if (ansEl) {
        ansEl.style.display = "block";
        ansEl.textContent = res.answer || "";
      }
      if (qEl) qEl.value = "";
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("instagram-audit-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btn-run-ig-audit");
    if (btn) { btn.disabled = true; btn.textContent = "Executing Complete 360° Intelligence Analysis..."; }
    try {
      const res = await apiPost("/api/v1/instagram/analyze", {
        handle: document.getElementById("ig-handle")?.value.trim() || "",
        goal: "complete_analysis",
        competitors_raw: document.getElementById("ig-competitors")?.value.trim() || "",
        custom_pillars_raw: document.getElementById("ig-custom-pillars")?.value.trim() || "",
        followers_count: document.getElementById("ig-followers")?.value || null,
        bio: document.getElementById("ig-bio")?.value.trim() || null,
        posts_raw: document.getElementById("ig-posts-raw")?.value || "",
        stories_raw: document.getElementById("ig-stories-raw")?.value || "",
        internal_notes: document.getElementById("ig-notes")?.value.trim() || "",
        include_internal_data: Boolean(document.getElementById("ig-include-internal")?.checked),
      });
      appState.activeIgAudit = res.audit;
      showToast(`Complete 360° Intelligence Report ready for @${res.audit.handle} (${res.audit.post_count} items)!`);
      await refreshAll();
      renderInstagramReport(res.audit);
    } catch (err) {
      showToast("Instagram analysis failed: " + err.message);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Run Complete 360° Instagram Intelligence Analysis"; }
    }
  });

  window.addEventListener("beforeprint", () => {
    document.querySelectorAll("#view-instagram details.ig-ref-details").forEach((d) => {
      d.dataset.wasOpen = d.open ? "1" : "0";
      d.open = true;
    });
  });
  window.addEventListener("afterprint", () => {
    document.querySelectorAll("#view-instagram details.ig-ref-details").forEach((d) => {
      if (d.dataset.wasOpen === "0") d.open = false;
    });
  });

  refreshAll();
});

let activeIgSubTab = "verdict";

function switchIgSubTab(tabId) {
  activeIgSubTab = tabId;
  const target = document.querySelector(`.ig-panel[data-ig-panel="${tabId}"]`);
  if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
}

function filterIgPostsTable() {
  const fmtVal = document.getElementById("ig-filter-format")?.value || "";
  const pilVal = document.getElementById("ig-filter-pillar")?.value || "";
  const tierVal = document.getElementById("ig-filter-tier")?.value || "";
  const qVal = (document.getElementById("ig-filter-search")?.value || "").toLowerCase().trim();
  document.querySelectorAll("#ig-posts-list .post-card").forEach((card) => {
    const okFmt = !fmtVal || card.getAttribute("data-fmt") === fmtVal;
    const okPil = !pilVal || card.getAttribute("data-pil") === pilVal;
    const okTier = !tierVal || card.getAttribute("data-tier") === tierVal;
    const okQ = !qVal || (card.textContent || "").toLowerCase().includes(qVal);
    card.style.display = okFmt && okPil && okTier && okQ ? "" : "none";
  });
}

async function igQuickCreateCreative(hookText) {
  try {
    await apiPost("/api/v1/creatives", { format: "ugc_video", aspect_ratio: "9:16", hook_angle: hookText });
    showToast("Generated 9:16 Reel Creative from IG Intelligence insight!");
    await refreshAll();
    switchView("studio");
  } catch (err) {
    showToast(err.message);
  }
}

async function igQuickBoostWinner(hookText) {
  try {
    const res = await apiPost("/api/v1/campaigns", {
      name: `IG Winner Boost — ${hookText.slice(0, 28)}`,
      channel: "meta_ads",
      daily_budget_usd: 35,
      copy_text: hookText,
    });
    showToast(`Created guardrail-checked Meta Ads test (${res.campaign?.status || "ready"})!`);
    await refreshAll();
    switchView("campaigns");
  } catch (err) {
    showToast(err.message);
  }
}

window.igSchedulePostFromCalendar = async function (btn, day, time, format, title, hook, caption, cta, requiresApproval) {
  if (requiresApproval) {
    const ok = window.confirm(`Human approval check: Queue ${format} for ${day} (${time})?\n\nVerify live product price, stock, and direct /products/ link before publishing.`);
    if (!ok) return;
  }
  try {
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Scheduling...";
    }
    const res = await apiPost("/api/v1/instagram/schedule", {
      handle: appState.activeIgAudit?.handle || "",
      day: day,
      scheduled_time: time,
      format: format,
      title: title,
      hook: hook,
      caption: caption,
      cta: cta,
    });
    if (btn) {
      btn.textContent = "Queued ✓";
      btn.style.background = "#059669";
      btn.style.color = "#ffffff";
    }
    showToast(res.message || `Scheduled post for ${day} (${time}) via Autopilot!`);
    await refreshAll();
  } catch (err) {
    if (btn) {
      btn.disabled = false;
      btn.textContent = requiresApproval ? "Approve & Schedule" : "Schedule Post";
    }
    showToast("Failed to schedule: " + err.message);
  }
};

function renderInstagramAudits() {
  const sel = document.getElementById("ig-audit-history-select");
  if (sel) {
    if (!appState.igAudits.length) {
      sel.innerHTML = `<option value="">Select prior audit (or run new below)</option>`;
    } else {
      sel.innerHTML = `<option value="">Select saved audit (${appState.igAudits.length} runs)</option>` + appState.igAudits
        .map((a) => {
          const scoreLabel = a.data_source === "brand_intelligence_benchmark" ? "Playbook Mode (Est.)" : `${a.overall_score}/100`;
          return `<option value="${escapeHtml(a.id)}" ${appState.activeIgAudit?.id === a.id ? "selected" : ""}>@${escapeHtml(a.handle)} (${scoreLabel} &bull; ${a.post_count} items)</option>`;
        })
        .join("");
      if (appState.activeIgAudit) sel.value = appState.activeIgAudit.id;
    }
  }
  if (appState.activeIgAudit) {
    renderInstagramReport(appState.activeIgAudit);
  } else {
    const wrap = document.getElementById("ig-report-container");
    if (wrap) wrap.style.display = "none";
    const pill = document.getElementById("ig-source-pill");
    if (pill) pill.textContent = "Standby";
    const execEl = document.getElementById("ig-scorecard-summary");
    if (execEl) {
      execEl.innerHTML = `
        <div style="padding:14px 2px;color:var(--muted);line-height:1.65;">
          <div style="font-weight:700;color:var(--ink);font-size:0.96rem;margin-bottom:4px;">Analysis Ready</div>
          Enter an Instagram @handle or profile URL on the left and click <strong>Run Complete 360° Instagram Intelligence Analysis</strong> to unlock deep performance marketing insights, keyword intelligence, STP positioning, and the scheduled content calendar.
        </div>
      `;
    }
  }
}

function computeIgVerdictSummary(posts, ms, cmo) {
  const feedOnly = (posts || []).filter((p) => String(p.media_type || "").toUpperCase() !== "STORIES");
  const sorted = [...feedOnly].sort((a, b) => Number(b.engagement_rate_pct || 0) - Number(a.engagement_rate_pct || 0));
  const top1 = sorted[0];
  const top2 = sorted[1];
  const bottom = sorted[sorted.length - 1];
  const top1Pillar = (top1 && top1.pillar) ? `${top1.pillar} ` : "";
  const topStr = top1
    ? `${top1Pillar}${cleanFormatName(top1.media_type)} (${Number(top1.engagement_rate_pct || 0).toFixed(1)}%${top2 ? ` / #${top2.index} ${cleanFormatName(top2.media_type)} ${Number(top2.engagement_rate_pct || 0).toFixed(1)}%` : ""})`
    : (ms.best_format_display || "Carousels & Reels");
  const bottomStr = bottom
    ? `${cleanFormatName(bottom.media_type)} without specs or CTA (${Number(bottom.engagement_rate_pct || 0).toFixed(1)}%)`
    : "Single static photos without clear CTA";
  const dataGate = (cmo && cmo.data_sufficiency) || {};
  const gatePassed = dataGate.gate_passed !== false;
  return {
    topStr,
    bottomStr,
    gatePassed,
    gateStatus: dataGate.status || "Needs input: product list, prices, claims",
    missingInputs: dataGate.missing_inputs || [],
    requiredActions: dataGate.required_actions || [],
  };
}

window.igApplyOwnerIntake = function () {
  const inputs = Array.from(document.querySelectorAll(".ig-intake-input"));
  const lines = inputs
    .map((el) => {
      const lbl = el.getAttribute("data-field") || "";
      const val = String(el.value || "").trim();
      return val ? `${lbl}: ${val}` : "";
    })
    .filter(Boolean);
  if (!lines.length) {
    showToast("Fill at least one catalog/claims field above before re-running.");
    return;
  }
  const notesEl = document.getElementById("ig-internal-notes");
  if (notesEl) {
    notesEl.value = `Verified catalog & owner claims:\n${lines.join("\n")}`;
  }
  const form = document.getElementById("ig-audit-form");
  if (form) form.requestSubmit();
};

function renderInstagramReport(audit) {
  const pill = document.getElementById("ig-source-pill");
  const execEl = document.getElementById("ig-scorecard-summary");
  const wrap = document.getElementById("ig-report-container");
  if (!audit || !execEl || !wrap) return;

  const rec = audit.recommendations || {};
  const sc = rec.scorecard || {};
  const ms = audit.metrics_summary || {};
  const prof = audit.profile || {};
  const pa = prof.audit || {};
  const align = audit.internal_alignment || {};
  const posts = audit.post_analyses || [];
  const cb = ms.competitor_benchmark || {};
  const indBench = ms.industry_benchmarks || [];
  const storiesSum = ms.stories_summary || {};
  const ovb = ms.organic_vs_boosted || {};
  const demo = ms.demographics || {};
  const heatmap = ms.heatmap || [];
  const hashBoard = ms.hashtag_leaderboard || [];
  const timeline = ms.timeline || [];

  const cmo = audit.cmo_intelligence || rec.cmo_intelligence || {};
  const kw = cmo.keyword_intelligence || {};
  const prod = cmo.product_intelligence || {};
  const content = cmo.content_strategy || {};
  const nextAnat = cmo.next_post_anatomy || {};
  const patterns = cmo.pattern_identification || {};
  const ips = cmo.working_content_ips || [];
  const trends = cmo.market_trends || [];
  const pos = cmo.brand_positioning || {};
  const icp = cmo.icp_profile || {};
  const stp = cmo.stp_framework || {};
  const desires = cmo.customer_desire_elements || [];
  const nextBrief = cmo.suggestive_next_post_plan || {};
  const cal14 = cmo.content_calendar_14_day || [];
  const paidPerf = cmo.paid_performance_marketing || {};
  const bVoice = cmo.brand_voice || {};
  const convBases = cmo.conversion_baselines || [];
  const approvalRules = cmo.agent_approval_rules || {};

  const isEst = sc.is_estimated_sample ?? (audit.data_source === "brand_intelligence_benchmark");
  const estBadge = isEst ? ' <span style="font-size:0.65rem;background:#fef3c7;color:#92400e;padding:2px 5px;border-radius:4px;font-weight:700;vertical-align:middle;">Est.</span>' : "";
  const estSuffix = isEst ? " (Est.)" : "";
  const bestFormatLabel = ms.best_format_display || cleanFormatName(ms.best_format || "REELS");
  const verdictMetaUi = computeIgVerdictSummary(posts, ms, cmo);
  const bioKwUi = cmo.bio_keyword || "GUIDE";
  const postKwUi = (nextBrief.dm_automation_spec && nextBrief.dm_automation_spec.trigger_word) || nextBrief.cta_keyword || cmo.post_keyword || "POST";

  if (pill) pill.textContent = isEst ? `Playbook Mode (No Live API) • ${audit.post_count}-item sample` : `${cleanDataSource(audit.data_source)} • ${audit.post_count}-item sample`;

  execEl.innerHTML = `
    <div style="margin-bottom:10px;padding:10px 12px;border:1px solid #bbf7d0;border-radius:10px;background:#f0fdf4;color:#14532d;font-size:0.82rem;line-height:1.5;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
        <strong>What To Post Next (CMO Verdict)</strong>
        <a href="#ig-sec-next_post" class="btn-mini primary" style="text-decoration:none;">Open Next Post Spec &rarr;</a>
      </div>
      <div>&bull; <strong>Do More:</strong> ${escapeHtml(verdictMetaUi.topStr)}.</div>
      <div>&bull; <strong>Fix Now:</strong> ${ms.missing_cta_count ?? 0} of ${ms.feed_post_count ?? posts.length} feed posts lack a shopping prompt, and <strong>zero conversion metrics</strong> (clicks, carts, orders, &#8377; earned/&#8377;1 spent) are tracked yet.</div>
      <div>&bull; <strong>Stop Doing:</strong> ${escapeHtml(verdictMetaUi.bottomStr)}.</div>
    </div>
    ${isEst ? `<div style="margin-bottom:8px;padding:8px 11px;border:1px solid #d97706;border-radius:8px;background:#fffbeb;color:#92400e;font-size:0.79rem;line-height:1.45;"><strong>SIMULATED SAMPLE DATA (NOT LIVE @${escapeHtml(audit.handle)} POSTS):</strong> No Instagram Insights token or CSV upload was connected yet, so these ${posts.length} items, saves, shares, reach, and peer numbers are illustrative templates — not live @${escapeHtml(audit.handle)} post history.</div>` : ""}
    ${!verdictMetaUi.gatePassed ? `<div style="margin-bottom:8px;padding:8px 11px;border:1px solid #fecaca;border-left:4px solid #dc2626;border-radius:8px;background:#fef2f2;color:#991b1b;font-size:0.79rem;line-height:1.45;"><strong>DATA-SUFFICIENCY GATE — SCHEDULING BLOCKED:</strong> ${escapeHtml(verdictMetaUi.gateStatus)}${verdictMetaUi.requiredActions.length ? `<div style="margin-top:3px;"><strong>Next:</strong> ${escapeHtml(verdictMetaUi.requiredActions.join(" • "))}</div>` : ""}</div>` : ""}
    <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-bottom:10px;color:var(--ink);">
      <div style="border:1px solid var(--border);border-radius:10px;padding:9px;background:#fff;">
        <div class="muted-xs">${termTip("% Who Interacted (Public)", "Likes + Comments divided by Followers — verified public counts")}</div>
        <strong style="font-size:1.15rem;color:var(--ink);">${ms.avg_public_er_pct ?? 0}%</strong>
        <div class="muted-xs" style="margin-top:2px;">${termTip("Est. Incl. Saves/Shares", "Estimated total engagement when guessed saves & shares are added")}: ${ms.avg_engagement_rate_pct ?? 0}%</div>
      </div>
      <div style="border:1px solid var(--border);border-radius:10px;padding:9px;background:#fff;">
        <div class="muted-xs">${termTip("People Saving for Later", "Bookmarks divided by reach — strongest clue for buying intent")}</div>
        <strong style="font-size:1.15rem;color:var(--ink);">${ms.avg_save_rate_pct ?? 0}%${estBadge}</strong>
      </div>
      <div style="border:1px solid var(--border);border-radius:10px;padding:9px;background:#fff;min-width:0;overflow-wrap:anywhere;">
        <div class="muted-xs">Best Format</div>
        <strong style="font-size:0.92rem;line-height:1.25;color:var(--ink);display:block;">${escapeHtml(bestFormatLabel)}</strong>
      </div>
      <div style="border:1px solid var(--border);border-radius:10px;padding:9px;background:#fff;">
        <div class="muted-xs">${termTip("Tracked Conversions", "Clicks, add-to-carts, orders & ₹ earned per ₹1 spent")}</div>
        <strong style="font-size:0.92rem;color:#b45309;display:block;">Not Connected</strong>
        <div class="muted-xs" style="margin-top:2px;">Connect Meta + Pixel</div>
      </div>
    </div>
    <p style="margin:0 0 6px 0;color:var(--ink);">${escapeHtml(rec.executive_summary || "")}</p>
    <div class="muted-xs">${isEst ? `<strong>Playbook Mode:</strong> Real score &amp; tracking readiness unlock once Meta Insights &amp; website purchase tracking connect &bull; ` : `IG Score: <strong>${escapeHtml(sc.score_display || ((sc.overall_score ?? audit.overall_score) + "/100"))}</strong> &bull; IG Bio: ${sc.profile_conversion_score ?? pa.bio_score ?? 0}/100 &bull; `}${ms.posts_per_week ?? 0} posts/wk</div>
  `;

  // Timeline
  const maxErLine = Math.max(1, ...timeline.map((t) => Number(t.er_pct || 0)));
  const timelineHtml = timeline.map((t) => {
    const w = Math.max(4, Math.round((Number(t.er_pct || 0) / maxErLine) * 100));
    return `<div style="display:flex;align-items:center;gap:8px;font-size:0.78rem;"><span style="min-width:74px;">${escapeHtml(t.label)}</span><div style="flex:1;height:8px;background:#f4f4f5;border-radius:4px;overflow:hidden;"><div style="width:${w}%;height:100%;background:#09090b;"></div></div><span style="min-width:48px;text-align:right;">${t.er_pct}%</span></div>`;
  }).join("");

  // Competitor benchmarking
  const compRowsHtml = [
    `<tr style="background:#fafafa;"><td><strong>@${escapeHtml(audit.handle)} (You)</strong></td><td>${isEst ? "~" : ""}${Number(prof.followers_count || 0).toLocaleString()}${isEst ? " (Est.)" : ""}</td><td>${audit.post_count}</td><td><strong>${ms.avg_public_er_pct ?? 0}% Public</strong><div class="muted-xs">${ms.avg_engagement_rate_pct ?? 0}% Est. total</div></td><td>${ms.avg_save_rate_pct ?? 0}%</td><td>${escapeHtml(cleanFormatName(ms.best_format || "-"))}</td><td>-</td><td>${escapeHtml(cleanDataSource(audit.data_source))}</td></tr>`,
    ...(cb.competitors || []).map((c) => {
      const cSim = String(c.data_source || "").toLowerCase().includes("sim") || String(c.data_source || "").toLowerCase().includes("benchmark");
      const cFol = `${cSim ? "~" : ""}${Number(c.followers_count || 0).toLocaleString()}${cSim ? " (Est.)" : ""}`;
      return `<tr><td>@${escapeHtml(c.handle)}</td><td>${cFol}</td><td>${c.post_count}</td><td><strong>${c.avg_public_er_pct ?? c.avg_er_pct}% Public</strong><div class="muted-xs">${c.avg_er_pct}% Est. total</div></td><td>${c.avg_save_rate_pct}%</td><td>${escapeHtml(cleanFormatName(c.best_format))}</td><td>${escapeHtml(c.top_pillar)}</td><td>${escapeHtml(cleanDataSource(c.data_source))}</td></tr>`;
    }),
  ].join("");

  const indRowsHtml = indBench.map((b) =>
    `<tr><td><strong>${escapeHtml(cleanFormatName(b.format))}</strong></td><td>${escapeHtml(b.your_display || (b.your_avg_er_pct + "%"))}</td><td>${escapeHtml(b.industry_display || (b.industry_er_pct + "%"))}</td><td>${b.delta_pct === null ? "-" : (b.delta_pct >= 0 ? "+" + b.delta_pct + "%" : b.delta_pct + "%")}</td><td>${escapeHtml(b.guidance)}</td></tr>`
  ).join("");

  // Formats and Pillars
  const fmtRows = Object.entries(ms.format_breakdown || {}).map(([fmt, st]) =>
    `<div class="row-item" style="display:flex;justify-content:space-between;"><span><strong>${escapeHtml(cleanFormatName(fmt))}</strong> (${st.count} items)</span><span>Est. Interaction ${st.avg_er_pct}% &bull; Save Rate ${st.avg_save_rate_pct ?? 0}% &bull; Est. Views ${st.avg_reach ?? 0}</span></div>`
  ).join("");

  const pillarRows = Object.entries(ms.pillar_breakdown || {}).map(([pil, st]) =>
    `<div class="row-item" style="display:flex;justify-content:space-between;"><span><strong>${escapeHtml(pil)}</strong> (${st.count} &bull; ${st.share_pct ?? 0}%)</span><span>Est. Interaction ${st.avg_er_pct}% &bull; Avg Saves ${st.avg_saves ?? 0}</span></div>`
  ).join("");

  // Demographics
  const demoAgeHtml = Object.entries(demo.age || {}).map(([k, v]) =>
    `<div style="display:flex;align-items:center;gap:8px;font-size:0.78rem;"><span style="min-width:52px;">${escapeHtml(k)}</span><div style="flex:1;height:8px;background:#f4f4f5;border-radius:4px;"><div style="width:${Math.min(100, v)}%;height:100%;background:#09090b;"></div></div><span>${v}%</span></div>`
  ).join("");
  const demoCountryHtml = Object.entries(demo.country || {}).map(([k, v]) =>
    `<span class="pill-mode">${escapeHtml(k)}: ${v}%</span>`
  ).join(" ");

  // 7x6 Best Time Heatmap
  const daysOrder = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const slotsOrder = ["00:00-04:00", "04:00-08:00", "08:00-12:00", "12:00-16:00", "16:00-20:00", "20:00-24:00"];
  const maxHeatEr = Math.max(1, ...heatmap.map((c) => Number(c.avg_er_pct || 0)));
  const heatRowsHtml = daysOrder.map((d) => {
    const tds = slotsOrder.map((s) => {
      const cell = heatmap.find((c) => c.day === d && c.slot === s) || { posts: 0, avg_er_pct: 0 };
      const ratio = cell.posts ? Math.max(0.15, Number(cell.avg_er_pct || 0) / maxHeatEr) : 0;
      const bg = cell.posts ? `rgba(9,9,11,${ratio.toFixed(2)})` : "#fafafa";
      const fg = ratio > 0.5 ? "#ffffff" : "#09090b";
      return `<td style="background:${bg};color:${fg};text-align:center;font-size:0.76rem;">${cell.posts ? `${cell.avg_er_pct}%<br><span style="opacity:0.75;">(${cell.posts})</span>` : "-"}</td>`;
    }).join("");
    return `<tr><td><strong>${d.slice(0, 3)}</strong></td>${tds}</tr>`;
  }).join("");

  const multiUseTagsUi = hashBoard.filter((h) => Number(h.uses || 0) >= 2);
  const singleUseTagsCount = Math.max(0, hashBoard.length - multiUseTagsUi.length);
  const hashRowsHtml = (multiUseTagsUi.length ? multiUseTagsUi : hashBoard.slice(0, 3)).map((h) =>
    `<tr><td><code>${escapeHtml(h.tag)}</code></td><td>${h.uses}</td><td>${h.avg_er_pct}%</td><td>${h.avg_saves}</td><td>${h.avg_reach}</td><td><span class="pill-mode">${escapeHtml(h.verdict)}</span></td></tr>`
  ).join("");

  // Posts cards (compact 2-column layout prevents 13-column cramping & row merging)
  const uniqFmts = [...new Set(posts.map((p) => p.media_type))];
  const uniqPils = [...new Set(posts.map((p) => p.pillar))];
  const postCardsUi = posts.map((p) => {
    const tierStyle = p.tier === "Top Winner" ? "background:#dcfce7;color:#166534;" : (p.tier === "High Performer" ? "background:#eff6ff;color:#1e40af;" : (p.tier === "Needs Optimization" ? "background:#fee2e2;color:#991b1b;" : ""));
    const metricsStr = p.media_type === "STORIES"
      ? `Completion: <strong>${p.completion_rate_pct ?? 0}%</strong> &bull; ${p.replies || 0} DM replies (Stories)`
      : `Likes ${Number(p.like_count || 0).toLocaleString()} &bull; Comm ${p.comments_count || 0} &bull; Saves ${p.saved || 0} &bull; Shares ${p.shares || 0} &bull; ${p.public_er_pct ?? p.engagement_rate_pct}% pub (${p.engagement_rate_pct}% est.)`;
    return `<div class="post-card cal-card" data-fmt="${escapeHtml(p.media_type)}" data-pil="${escapeHtml(p.pillar)}" data-tier="${escapeHtml(p.tier)}">
      <div class="cal-card-head">
        <div><strong>#${p.index} ${escapeHtml(cleanFormatName(p.media_type))}</strong> <span class="muted-xs">&bull; ${escapeHtml(p.pillar)}</span></div>
        <span class="pill-mode" style="${tierStyle}">${escapeHtml(p.tier)} (${p.hook_score}/100)</span>
      </div>
      <div style="font-size:0.8rem;color:var(--ink);"><strong>Hook:</strong> ${escapeHtml(p.hook_preview)}</div>
      <div class="muted-xs">${metricsStr}</div>
      <div style="font-size:0.78rem;color:#065f46;"><strong>Fix Next:</strong> ${escapeHtml(p.recommendation)}</div>
    </div>`;
  }).join("");

  // Priority actions (3 clean columns: Priority 8%, Action 62%, Owner & Date 30%)
  const actionsHtml = (rec.priority_actions || []).map((act) => {
    const p = act.priority || "P1";
    const pStyle = p === "P0" ? "background:#fee2e2;color:#991b1b;" : (p === "P1" ? "background:#fef3c7;color:#92400e;" : "");
    return `<tr>
      <td><span class="pill-mode" style="${pStyle}">${escapeHtml(p)}</span></td>
      <td><strong>${escapeHtml(act.area || "")}</strong><div class="muted-xs" style="margin-top:2px;">${escapeHtml(act.recommendation || "")}</div></td>
      <td class="muted-xs"><strong>${escapeHtml(act.owner || "Brand Team")}</strong><div>${escapeHtml(act.by_when || "-")}</div></td>
    </tr>`;
  }).join("");

  // 1-Click Paid Amplification & Hooks (disabled until Insights + shopping CTA verify live)
  const ampHtml = (rec.amplification_plan || []).map((amp) => {
    const needsCtaOrLive = isEst || /first add/i.test(amp.recommended_action || "");
    const btnHtml = needsCtaOrLive
      ? `<button type="button" class="btn-mini" disabled style="opacity:0.55;cursor:not-allowed;" title="Disabled until live Insights tracking &amp; shopping CTA confirm active">Needs Tracking + CTA</button>`
      : `<button type="button" class="btn-accent" onclick="igQuickBoostWinner(${JSON.stringify(amp.hook_preview || "")})">Launch Meta Ad</button>`;
    return `<div class="row-item" style="display:flex;justify-content:space-between;align-items:center;gap:12px;"><div><strong>${escapeHtml(amp.media_type)} &bull; ${amp.engagement_rate_pct}% Est. Interaction</strong><div class="muted-sm">${escapeHtml(amp.hook_preview)}</div><div class="muted-xs">${escapeHtml(amp.recommended_action)}</div></div>${btnHtml}</div>`;
  }).join("");

  const untappedHooksHtml = (align.unused_creative_hooks || []).map((hk) =>
    `<div class="row-item" style="display:flex;justify-content:space-between;align-items:center;gap:12px;"><span>&ldquo;${escapeHtml(hk)}&rdquo;</span><button type="button" class="btn-mini primary" onclick="igQuickCreateCreative(${JSON.stringify(hk)})">Create 9:16 Reel</button></div>`
  ).join("");

  // --- CMO INTELLIGENCE SECTIONS ---
  // Keywords
  const kwWinRows = (kw.winning_keywords || []).map((k) =>
    `<tr><td><strong>${escapeHtml(k.keyword)}</strong></td><td><span class="pill-mode">${typeof k.avg_er_pct === "number" ? k.avg_er_pct + "% Est. Interaction" : escapeHtml(k.avg_er_pct)}</span></td><td>${escapeHtml(k.save_multiplier)}</td><td>${escapeHtml(k.intent_level)}</td><td>${escapeHtml(k.rationale)}</td></tr>`
  ).join("");

  const kwLoseRows = (kw.losing_keywords || []).map((k) =>
    `<tr><td><del>${escapeHtml(k.keyword)}</del></td><td>${typeof k.avg_er_pct === "number" ? k.avg_er_pct + "% Est. Interaction" : escapeHtml(k.avg_er_pct)}</td><td>${escapeHtml(String(k.bounce_rate_pct || "-"))}</td><td><span class="pill-mode" style="background:#fee2e2;color:#991b1b;">${escapeHtml(k.fatigue_verdict)}</span></td><td>${escapeHtml(k.rationale)}</td></tr>`
  ).join("");

  // Products & Catalog
  const prodWinRows = (prod.winning_products || []).map((p) => {
    const sigTxt = p.measured_post_signal || (p.save_rate_pct !== undefined ? `${p.save_rate_pct}%` : "-");
    const tgtTxt = p.target_save_rate || "Set after 2–3 baseline posts";
    return `<tr><td><strong>${escapeHtml(p.product_name)}</strong></td><td>${escapeHtml(sigTxt)}</td><td><span class="pill-mode">${escapeHtml(tgtTxt)}</span></td><td>${escapeHtml(p.aov_tier || "-")}</td><td>${escapeHtml(p.funnel_role || "-")}</td><td>${escapeHtml(p.why_it_should_convert || p.why_it_converts || "-")}</td></tr>`;
  }).join("");

  const prodLagRows = (prod.lagging_products || []).map((p) =>
    `<tr><td><strong>${escapeHtml(p.product_name)}</strong></td><td><span class="pill-mode" style="background:#fee2e2;color:#991b1b;">${escapeHtml(p.underperformance_pct)}</span></td><td>${escapeHtml(p.friction_point)}</td><td>${escapeHtml(p.strategic_action)}</td></tr>`
  ).join("");

  const catalogUiRows = (prod.full_catalog_apparel || []).map((c) => {
    const hasValidUrl = c.product_url && /^https?:\/\//i.test(String(c.product_url)) && !/\[URL/i.test(String(c.product_url));
    const skuHtml = hasValidUrl
      ? `<a href="${escapeHtml(c.product_url)}" target="_blank" style="color:var(--accent);text-decoration:none;font-weight:600;">${escapeHtml(c.hero_sku)}</a>`
      : `<strong>${escapeHtml(c.hero_sku)}</strong>${c.product_url ? ` <span class="pill-mode" style="background:#fee2e2;color:#991b1b;">${escapeHtml(c.product_url)}</span>` : ""}`;
    const specs = [
      c.scent_family ? `Scent Family: ${c.scent_family}` : (c.colors ? `Colors: ${c.colors}` : ""),
      c.volumes ? `Volumes: ${c.volumes}` : (c.variants ? `Variants: ${c.variants}` : (c.sizes ? `Sizes: ${c.sizes}` : "")),
      c.variant_options ? `Options: ${c.variant_options}` : "",
      c.care_instructions ? `Care: ${c.care_instructions}` : "",
    ].filter(Boolean).join(" • ");
    const copyUi = c.brand_copy ? `<div class="muted-xs" style="margin-top:2px;"><strong>Brand Copy:</strong> ${escapeHtml(c.brand_copy)}</div>` : "";
    return `<tr><td><strong>${escapeHtml(c.category)}</strong></td><td>${skuHtml}${specs ? `<div class="muted-xs" style="margin-top:2px;">${escapeHtml(specs)}</div>` : ""}${copyUi}</td><td><span class="muted-xs">${escapeHtml(c.fiber_and_origin || "-")}</span></td><td><strong>${escapeHtml(c.price_range)}</strong><div class="muted-xs">${escapeHtml(c.stock_status || "")}${c.price_verified_date ? ` • ${escapeHtml(c.price_verified_date)}` : ""}</div></td></tr>`;
  }).join("");

  const claimsUiRows = (prod.claims_and_services_register || []).map((r) =>
    `<tr><td>${escapeHtml(r.claim)}</td><td><span class="pill-mode" style="background:#fef3c7;color:#92400e;">${escapeHtml(r.status)}</span></td><td class="muted-xs">${escapeHtml(r.owner_to_confirm)}</td><td class="muted-xs">${escapeHtml(r.last_checked)}</td></tr>`
  ).join("");

  const eventsUiRows = (stp.events_calendar || []).map((e) =>
    `<tr><td><strong>${escapeHtml(e.event)}</strong><div class="muted-xs">${escapeHtml(e.dates)}</div></td><td class="muted-xs">${escapeHtml(e.buying_trigger)}</td><td class="muted-xs">${escapeHtml(e.content_angle)}</td><td class="muted-xs">${escapeHtml(e.approval_required)}</td></tr>`
  ).join("");

  // Content Strategy
  const pillarRecRows = (content.recommended_pillars || []).map((pil) =>
    `<div class="row-item"><strong>${escapeHtml(pil.pillar)}</strong> &bull; <span class="pill-mode">${pil.target_share_pct}% Target Share</span><div class="muted-sm" style="margin-top:2px;">Format: ${escapeHtml(cleanFormatName(pil.format || ""))}</div><div class="muted-xs">${escapeHtml(pil.execution_formula || pil.rationale || "")}</div></div>`
  ).join("");

  const pillarElimRows = (content.content_to_eliminate || []).map((pil) =>
    typeof pil === "string"
      ? `<div class="row-item" style="border-left:3px solid #ef4444;padding-left:10px;"><span class="muted-sm">${escapeHtml(pil)}</span></div>`
      : `<div class="row-item" style="border-left:3px solid #ef4444;padding-left:10px;"><strong>${escapeHtml(pil.content_type || "")}</strong><div class="muted-sm">${escapeHtml(pil.performance_drain || "")}</div></div>`
  ).join("");

  // Patterns
  const patWinRows = (patterns.algorithmic_winning_patterns || []).map((p) => {
    const srcCls = p.source_label === "From your posts" ? "background:#dcfce7;color:#166534;" : "";
    return `<tr><td><strong>${escapeHtml(p.pattern_name)}</strong></td><td>${p.source_label ? `<span class="pill-mode" style="${srcCls}">${escapeHtml(p.source_label)}</span> ` : ""}<span class="muted-xs">${escapeHtml(p.retention_metric)}</span></td><td>${escapeHtml(p.algorithmic_mechanic)}</td></tr>`;
  }).join("");

  const patFailRows = (patterns.retention_failure_patterns || []).map((p) =>
    `<tr><td><strong>${escapeHtml(p.failure_name)}</strong></td><td>${p.source_label ? `<span class="pill-mode" style="background:#fee2e2;color:#991b1b;">${escapeHtml(p.source_label)}</span> ` : ""}<span class="muted-xs">${escapeHtml(p.drop_off_metric)}</span></td><td>${escapeHtml(p.remediation)}</td></tr>`
  ).join("");

  // Series
  const ipRows = (ips || []).map((ip) => {
    const erText = typeof ip.target_er_pct === "number" ? `${ip.target_er_pct}% Est. Interaction` : escapeHtml(ip.target_er_pct || "");
    const srcCls = ip.source_label === "From your posts" ? "background:#dcfce7;color:#166534;" : "";
    return `<tr><td><strong>${escapeHtml(ip.ip_title)}</strong>${ip.source_label ? `<div style="margin-top:3px;"><span class="pill-mode" style="${srcCls}">${escapeHtml(ip.source_label)}</span></div>` : ""}</td><td>${escapeHtml(ip.recommended_cadence)}</td><td><span class="pill-mode">${erText}</span></td><td>${escapeHtml(ip.series_premise)}</td><td><em>${escapeHtml(ip.first_episode_concept)}</em></td></tr>`;
  }).join("");

  // Trends
  const trendRows = (trends || []).map((t) =>
    `<div class="row-item"><strong>${escapeHtml(t.trend_title)}</strong><div class="muted-sm" style="margin-top:2px;"><strong>Observation / Hypothesis:</strong> ${escapeHtml(t.consumer_behavior)}</div><div class="muted-xs" style="margin-top:2px;color:var(--accent,#059669);"><strong>Suggested Action:</strong> ${escapeHtml(t.growth_opportunity)}</div></div>`
  ).join("");

  // Customer Desires
  const desireRows = (desires || []).map((d) => {
    const isReq = (d.requirement_tier || "").includes("Every Post");
    return `<tr><td><span class="pill-mode" style="${isReq ? "background:#dcfce7;color:#166534;" : ""}">${escapeHtml(d.requirement_tier || "By Format")}</span></td><td><strong>${escapeHtml(d.element)}</strong></td><td>${escapeHtml(d.why_buyers_demand_it)}</td><td><code>${escapeHtml(d.execution_spec)}</code></td></tr>`;
  }).join("");

  // STP
  const stpRows = ((stp.segmentation) || []).map((s) =>
    `<tr><td><strong>${escapeHtml(s.segment)}</strong></td><td>${escapeHtml(s.profile)}</td><td>${escapeHtml(s.wardrobe_need)}</td></tr>`
  ).join("");

  const fmtEvidenceUiRows = Object.entries(ms.format_breakdown || {})
    .filter(([fmt]) => String(fmt || "").toUpperCase() !== "STORIES")
    .map(([fmt, st]) => {
      const fUp = String(fmt || "").toUpperCase();
      const saveVal = st.avg_save_rate_pct ?? 0;
      const finding = fUp.includes("REEL")
        ? "Hold & real-use motion"
        : (fUp.includes("CAROUSEL")
          ? `Top bookmark format (${saveVal}% saves) — fits checklists & breakdowns`
          : "Lower sample views — convert stills into Carousels or Reels");
      return `<tr><td><strong>${escapeHtml(cleanFormatName(fmt))}</strong> (${st.count})</td><td>${st.avg_er_pct}%${estBadge}</td><td>${saveVal}%${estBadge}</td><td class="muted-xs">${escapeHtml(finding)}</td></tr>`;
    }).join("");

  const intakeUiRows = (nextBrief.owner_intake_form || []).map((r) => {
    const ok = String(r.status || "").startsWith("Pre-filled");
    const initVal = ok ? String(r.value || "") : "";
    return `<tr>
      <td><strong>${escapeHtml(r.field)}</strong><div class="muted-xs">${escapeHtml(r.owner_check || "")}</div></td>
      <td><span class="pill-mode" style="${ok ? "background:#dcfce7;color:#166534;" : "background:#fef3c7;color:#92400e;"}">${escapeHtml(r.status)}</span></td>
      <td><input type="text" class="ig-intake-input" data-field="${escapeHtml(r.field)}" value="${escapeHtml(initVal)}" placeholder="${escapeHtml(String(r.value || ""))}" style="width:100%;font-size:0.8rem;padding:5px 7px;" /></td>
    </tr>`;
  }).join("");

  const ownerChecksUi = (nextBrief.owner_approval_checks || []).length
    ? nextBrief.owner_approval_checks
    : (nextBrief.pre_flight_gates || []).slice(1, 4).map((g) => ({ check: g.gate, status: g.status, detail: g.detail }));

  const kwCombinedUiRows = [
    ...(kw.winning_keywords || []).map((k) => `<tr><td><strong>${escapeHtml(k.keyword)}</strong></td><td><span class="pill-mode">${escapeHtml(typeof k.avg_er_pct === "number" ? k.avg_er_pct + "%" : k.avg_er_pct)}</span><div class="muted-xs">${escapeHtml(k.save_multiplier || "")}</div></td><td class="muted-xs">${escapeHtml(k.rationale)}</td></tr>`),
    ...(kw.losing_keywords || []).map((k) => `<tr><td><del>${escapeHtml(k.keyword)}</del></td><td><span class="pill-mode" style="background:#fee2e2;color:#991b1b;">${escapeHtml(k.fatigue_verdict || "Drop")}</span></td><td class="muted-xs">${escapeHtml(k.rationale)}</td></tr>`),
  ].join("");

  // 14-Day Calendar Cards (Compact 2-Column Layout)
  let calReadyCnt = 0;
  let calProdCnt = 0;
  let calBlockedCnt = 0;
  const cal14CardsUi = (cal14 || []).map((c) => {
    const dayStr = escapeHtml(c.day || "");
    const timeStr = escapeHtml(c.scheduled_time || "07:30 AM IST");
    const fmtStr = escapeHtml(c.format || "REELS");
    const seriesStr = escapeHtml(c.series || c.ip_title || "-");
    const pillarStr = escapeHtml(c.pillar || "-");
    const tierStr = escapeHtml(c.tier || "Planned");
    const skuStr = escapeHtml(c.hero_sku || "");
    const hookStr = escapeHtml(c.hook || "");
    const capStr = escapeHtml(c.caption || "");
    const ctaStr = escapeHtml(c.cta || "");
    const goalStr = escapeHtml(c.goal_target || "Log 48h baseline");
    const statusStr = escapeHtml(c.status || "Needs Production");
    const hasPlaceholder = /\[(Placeholder|Verify|Blocked)/i.test(c.hook || "") || /blocked/i.test(statusStr);
    const canSchedule = verdictMetaUi.gatePassed && (c.can_schedule !== undefined ? Boolean(c.can_schedule) : !hasPlaceholder) && !hasPlaceholder;
    const requiresApproval = Boolean(c.requires_approval);

    if (hasPlaceholder || !verdictMetaUi.gatePassed) calBlockedCnt += 1;
    else if (canSchedule) calReadyCnt += 1;
    else calProdCnt += 1;

    const isItemBlocked = hasPlaceholder || !verdictMetaUi.gatePassed;
    const statusStyle = isItemBlocked
      ? "background:#fee2e2;color:#991b1b;"
      : (canSchedule ? (requiresApproval ? "background:#fef3c7;color:#92400e;" : "background:#dcfce7;color:#166534;") : "background:#f4f4f5;color:#52525b;");
    const actionBtn = canSchedule
      ? `<button type="button" class="btn-mini primary no-print" onclick="igSchedulePostFromCalendar(this, '${dayStr.replace(/'/g, "\\'")}', '${timeStr.replace(/'/g, "\\'")}', '${fmtStr.replace(/'/g, "\\'")}', '${seriesStr.replace(/'/g, "\\'")}', '${hookStr.replace(/'/g, "\\'")}', '${capStr.replace(/'/g, "\\'")}', '${ctaStr.replace(/'/g, "\\'")}', ${requiresApproval ? "true" : "false"})">${requiresApproval ? "Approve & Schedule" : "Schedule Post"}</button>`
      : `<button type="button" class="btn-mini no-print" disabled style="opacity:0.55;cursor:not-allowed;" title="${isItemBlocked ? escapeHtml(c.status || "Blocked pending catalog, price & claim input") : "Requires production assets or stock verification"}">${isItemBlocked ? "Blocked" : "Needs Production"}</button>`;

    return `<div class="cal-card">
      <div class="cal-card-head">
        <div><strong>${dayStr}</strong> <span class="muted-xs">&bull; ${timeStr}</span></div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;"><span class="pill-mode">${cleanFormatName(fmtStr)}</span><span class="pill-mode" style="${statusStyle}">${statusStr}</span></div>
      </div>
      <div style="font-size:0.82rem;"><strong>${seriesStr}</strong> <span class="muted-xs">(${pillarStr} &bull; ${tierStr})</span>${skuStr ? `<div class="muted-xs">${skuStr}</div>` : ""}</div>
      <div style="font-size:0.8rem;color:var(--ink);"><strong>Hook:</strong> ${hookStr}</div>
      <div class="muted-xs"><strong>CTA:</strong> <code>${ctaStr}</code> &bull; <strong>Goal:</strong> ${goalStr}</div>
      <div class="no-print" style="display:flex;justify-content:flex-end;margin-top:2px;">${actionBtn}</div>
    </div>`;
  }).join("");
  const calStatusSummary = `${calReadyCnt} Ready / Approval &bull; ${calProdCnt} Needs Production &bull; ${calBlockedCnt} Blocked`;

  // Storyboard rows
  const storyboardRows = (nextBrief.storyboard || []).map((s) =>
    `<tr><td><strong>Scene ${s.scene} (${escapeHtml(s.timecode || "")})</strong></td><td>${escapeHtml(s.visual_action || "")}</td><td>&ldquo;${escapeHtml(s.audio_script || "")}&rdquo;</td><td><code>${escapeHtml(s.on_screen_text || "")}</code></td></tr>`
  ).join("");

  wrap.style.display = "grid";
  wrap.style.gap = "18px";
  wrap.innerHTML = `
    <div id="ig-section-nav" class="no-print" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:8px 12px;border:1px solid var(--border);border-radius:10px;background:#fafafa;font-size:0.78rem;">
      <span class="muted-xs" style="font-weight:700;margin-right:4px;">Owner:</span>
      <a href="#ig-sec-verdict" class="pill-mode" style="text-decoration:none;cursor:pointer;">1. Verdict &amp; Next Post</a>
      <a href="#ig-sec-next_post" class="pill-mode" style="text-decoration:none;cursor:pointer;">2. Next Post Spec</a>
      <a href="#ig-sec-evidence" class="pill-mode" style="text-decoration:none;cursor:pointer;">3. What Works &amp; Doesn't</a>
      <a href="#ig-sec-calendar" class="pill-mode" style="text-decoration:none;cursor:pointer;">4. Next 14 Days</a>
      <a href="#ig-sec-roadmap" class="pill-mode" style="text-decoration:none;cursor:pointer;">5. Roadmap</a>
      <span class="muted-xs" style="font-weight:700;margin:0 4px;">Reference:</span>
      <a href="#ig-sec-profile" class="pill-mode" style="text-decoration:none;cursor:pointer;">6. Profile &amp; Catalogue</a>
      <a href="#ig-sec-competitors" class="pill-mode" style="text-decoration:none;cursor:pointer;">7. Competitors</a>
      <a href="#ig-sec-posts" class="pill-mode" style="text-decoration:none;cursor:pointer;">8. All Posts (${posts.length})</a>
      <a href="#ig-sec-appendix" class="pill-mode" style="text-decoration:none;cursor:pointer;">9. Agent Rules &amp; Glossary</a>
    </div>

    <div class="layer-divider">Owner Layer — Decision Brief, Next Post Spec, 14-Day Plan &amp; Roadmap</div>

    <!-- SECTION 1: VERDICT & NEXT POST -->
    <div class="ig-panel" id="ig-sec-verdict" data-ig-panel="verdict" style="display:grid;gap:14px;scroll-margin-top:16px;">
      ${(nextBrief.owner_card || nextBrief.product_featured || nextBrief.title) ? `
      <div class="card">
        <div class="card-head">
          <div class="card-title">1. Owner Decision Card: &ldquo;${escapeHtml(nextBrief.title || "")}&rdquo;</div>
          <span class="pill-mode">${escapeHtml(nextBrief.selected_episode || "Approval Gate")}</span>
        </div>
        ${nextBrief.owner_card ? `
        <div class="split-2" style="gap:10px;margin-bottom:10px;">
          <div style="display:flex;flex-direction:column;gap:8px;">
            <div class="row-item" style="border-left:3px solid var(--accent,#059669);background:#f0fdf4;"><strong>Post This:</strong><div class="muted-sm" style="margin-top:3px;">${escapeHtml(nextBrief.owner_card.post_this || "")}</div></div>
            <div class="row-item"><strong>Why:</strong><div class="muted-sm" style="margin-top:3px;">${escapeHtml(nextBrief.owner_card.why || "")}</div></div>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            <div class="row-item"><strong>Expected Result:</strong><div class="muted-sm" style="margin-top:3px;">${escapeHtml(nextBrief.owner_card.expected_result || "")}</div></div>
            <div class="row-item" style="border-left:3px solid #d97706;background:#fffbeb;"><strong>What We Need From You:</strong><div class="muted-sm" style="margin-top:3px;">${escapeHtml(nextBrief.owner_card.what_we_need_from_you || "")}</div></div>
          </div>
        </div>` : (nextBrief.why_this_post ? `<div class="row-item" style="margin-bottom:10px;border-left:3px solid var(--accent,#059669);background:#f0fdf4;"><strong>Why This Post Now:</strong> ${escapeHtml(nextBrief.why_this_post)}</div>` : "")}
        ${intakeUiRows ? `
        <div style="margin-top:10px;border-top:1px solid var(--border);padding-top:10px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
            <strong style="font-size:0.84rem;">Quick Owner Intake Form (One Row Per Field — Unblock Scheduling)</strong>
            <button type="button" class="btn-mini primary no-print" onclick="igApplyOwnerIntake()">Save Inputs &amp; Re-Run Analysis</button>
          </div>
          <div class="table-wrap">
            <table class="table-balanced">
              <colgroup><col style="width:32%;"><col style="width:20%;"><col style="width:48%;"></colgroup>
              <thead><tr><th>Field &amp; Check</th><th>Status</th><th>Pre-Filled Value / Enter Here</th></tr></thead>
              <tbody>${intakeUiRows}</tbody>
            </table>
          </div>
        </div>` : ""}
        ${nextBrief.product_tags ? `<div class="row-item" style="margin-top:8px;background:#eff6ff;border-color:#bfdbfe;color:#1e3a8a;"><strong>Instagram Shopping Product Tags:</strong> ${escapeHtml(nextBrief.product_tags)}</div>` : ""}
      </div>` : ""}
    </div>

    <!-- SECTION 2: THE POST SPEC -->
    <div class="ig-panel" id="ig-sec-next_post" data-ig-panel="next_post" style="display:grid;gap:14px;scroll-margin-top:16px;">
      ${(nextBrief.carousel_auto_publish_tier?.slides || []).length ? `
      <div class="card">
        <div class="card-head">
          <div class="card-title">2. ${escapeHtml(nextBrief.carousel_auto_publish_tier.tier_label || "Next Post Spec")}</div>
          <span class="pill-mode" style="${verdictMetaUi.gatePassed ? "background:#dcfce7;color:#166534;" : "background:#fee2e2;color:#991b1b;"}">${escapeHtml(nextBrief.carousel_auto_publish_tier.scheduled_slot || "Blocked (Needs Input)")}</span>
        </div>
        <div class="table-wrap">
          <table class="table-balanced">
            <colgroup><col style="width:10%;"><col style="width:32%;"><col style="width:58%;"></colgroup>
            <thead><tr><th>Slide</th><th>Overlay Headline</th><th>Visual &amp; Production Notes</th></tr></thead>
            <tbody>${nextBrief.carousel_auto_publish_tier.slides.map((s) => `<tr><td><strong>Slide ${s.slide}</strong></td><td>${escapeHtml(s.headline)}</td><td class="muted-xs">${escapeHtml(s.visual)}</td></tr>`).join("")}</tbody>
          </table>
        </div>
        <div class="split-2" style="margin-top:10px;">
          <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:#fafafa;">
            <div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;color:var(--ink);">Caption Draft (+ Pinned Comment)</div>
            <pre style="margin:0;white-space:pre-wrap;font-size:0.82rem;font-family:inherit;">${escapeHtml(nextBrief.caption_copy || "")}</pre>
            <div class="muted-xs" style="margin-top:6px;"><strong>Pinned:</strong> ${escapeHtml(nextBrief.pinned_comment || "")}</div>
          </div>
          <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:#fafafa;">
            <div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;color:var(--ink);">Auto-DM Reply ('${escapeHtml(postKwUi)}') &amp; Stories</div>
            <pre style="margin:0;white-space:pre-wrap;font-size:0.8rem;font-family:inherit;">${escapeHtml(nextBrief.dm_automation_spec?.instant_response || "")}</pre>
            ${nextBrief.story_support_plan?.frame_1 ? `<div class="muted-xs" style="margin-top:6px;"><strong>Stories Support:</strong><br>&bull; ${escapeHtml(nextBrief.story_support_plan.frame_1)}<br>&bull; ${escapeHtml(nextBrief.story_support_plan.frame_2 || "")}</div>` : ""}
          </div>
        </div>
        ${ownerChecksUi.length ? `
        <div style="margin-top:10px;">
          <strong style="font-size:0.84rem;display:block;margin-bottom:4px;">Owner Pre-Publish Checklist</strong>
          <div class="table-wrap">
            <table class="table-balanced">
              <colgroup><col style="width:24%;"><col style="width:24%;"><col style="width:52%;"></colgroup>
              <thead><tr><th>Check</th><th>Status</th><th>What to Confirm</th></tr></thead>
              <tbody>${ownerChecksUi.map((g) => `<tr><td><strong>${escapeHtml(g.check || g.gate)}</strong></td><td><span class="pill-mode" style="${String(g.status || "").startsWith("READY") || String(g.status || "").startsWith("PASS") || String(g.status || "").startsWith("ROLLED") ? "background:#dcfce7;color:#166534;" : "background:#fef3c7;color:#92400e;"}">${escapeHtml(g.status)}</span></td><td class="muted-xs">${escapeHtml(g.detail)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>` : ""}
      </div>` : ""}
    </div>

    <!-- SECTION 3: WHAT WORKS & WHAT DOESN'T -->
    <div class="ig-panel" id="ig-sec-evidence" data-ig-panel="evidence" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <div class="card">
        <div class="card-head">
          <div class="card-title">3. What Works &amp; What Doesn't</div>
          <span class="pill-mode">${isEst ? "Simulated Sample (Not Live Insights)" : escapeHtml(cleanDataSource(audit.data_source))}</span>
        </div>
        <div class="table-wrap">
          <table class="table-balanced">
            <colgroup><col style="width:22%;"><col style="width:16%;"><col style="width:14%;"><col style="width:48%;"></colgroup>
            <thead><tr><th>Format</th><th>Est. Interaction</th><th>Save Rate</th><th>Finding From Sample Posts</th></tr></thead>
            <tbody>${fmtEvidenceUiRows}</tbody>
          </table>
        </div>
        <div style="margin-top:8px;">
          <div style="font-weight:700;font-size:0.84rem;color:#991b1b;margin-bottom:2px;">Stop / Fix Now</div>
          ${(patterns.retention_failure_patterns || []).map((p) => `<div class="muted-xs">&bull; <strong>${escapeHtml(p.failure_name)}:</strong> ${escapeHtml(p.remediation)}</div>`).join("")}
          <div class="muted-xs" style="margin-top:3px;">&bull; <strong>Stories (measured by completion rate, not feed % interacted):</strong> ${storiesSum.count || 0} audited (${storiesSum.avg_completion_pct || 0}% completion, ${storiesSum.total_replies || 0} DM replies). <strong>Best-Hour Heatmap:</strong> Hidden until 20+ real feed posts.</div>
        </div>
      </div>
    </div>

    <!-- SECTION 4: NEXT 14 DAYS -->
    <div class="ig-panel" id="ig-sec-calendar" data-ig-panel="calendar" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">4. Next 14 Days (3 Feed Posts/Week + Stories)</div>
            <div class="muted-xs" style="margin-top:2px;">${escapeHtml(cmo.calendar_guardrails_note || "Schedule cadenced at ~3 feed posts/wk + Stories; posting hours are test assumptions until live Insights connects.")}</div>
          </div>
          <span class="pill-mode">${calStatusSummary}</span>
        </div>
        <div class="cal-cards-grid">${cal14CardsUi || `<div class="muted-sm">No calendar generated.</div>`}</div>
      </div>
    </div>

    <!-- SECTION 5: ROADMAP -->
    <div class="ig-panel" id="ig-sec-roadmap" data-ig-panel="roadmap" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <div class="card">
        <div class="card-head">
          <div class="card-title">5. Prioritized Roadmap</div>
          <span class="pill-mode">P0 &rarr; P1 &rarr; P2 Sequence</span>
        </div>
        <div class="table-wrap">
          <table class="table-balanced">
            <colgroup><col style="width:8%;"><col style="width:62%;"><col style="width:30%;"></colgroup>
            <thead><tr><th>Pri</th><th>Action &amp; Next Step</th><th>Owner &amp; Date</th></tr></thead>
            <tbody>${actionsHtml || `<tr><td colspan="3" class="muted-sm">No roadmap items generated.</td></tr>`}</tbody>
          </table>
        </div>
        <div style="margin-top:8px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:#fafafa;">
          <div style="font-weight:700;font-size:0.84rem;color:#059669;margin-bottom:4px;">P0 Bio Rewrite ('${escapeHtml(bioKwUi)}' Bio vs '${escapeHtml(postKwUi)}' Post)</div>
          <pre style="margin:0;white-space:pre-wrap;font-size:0.8rem;font-family:inherit;">${escapeHtml(rec.suggested_bio || "")}</pre>
        </div>
      </div>
    </div>

    <div class="ig-ref-group">
    <div id="ig-ref-layer-divider" class="layer-divider">Reference Layer (Agent Appendix — Detailed Data, Catalogue &amp; Operating Rules)</div>

    <!-- SECTION 6: CUSTOMER & PRODUCT PROFILE -->
    <div class="ig-panel" id="ig-sec-profile" data-ig-panel="profile" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <details class="card ig-ref-details" open>
        <summary style="cursor:pointer;font-weight:800;font-size:0.96rem;color:var(--ink);">6. Customer &amp; Product Profile (Segments, Objections, Catalogue &amp; Claims Register)</summary>
        <div class="split-2" style="margin-top:10px;">
          <div class="form-col">
            <div class="row-item"><strong>Target Buyer:</strong> ${escapeHtml(icp.persona_name || "")} &bull; ${escapeHtml(icp.demographics || "")}</div>
            <div class="row-item"><strong>Key Objections:</strong> ${toList(icp.core_objections).map((o) => escapeHtml(o)).join(" | ")}</div>
          </div>
          <div class="form-col">
            <div class="row-item"><strong>Positioning Gap:</strong> ${escapeHtml(pos.brand_white_space || "")}</div>
            <div class="row-item"><strong>Peers &amp; Exclusion:</strong> ${escapeHtml([pos.competitor_landscape, typeof stp.targeting === "string" ? stp.targeting : ""].filter(Boolean).join(" | "))}</div>
          </div>
        </div>
        <div class="table-wrap" style="margin-top:10px;">
          <table class="table-balanced">
            <colgroup><col style="width:24%;"><col style="width:36%;"><col style="width:40%;"></colgroup>
            <thead><tr><th>Customer Segment</th><th>Audience &amp; Timing</th><th>Hero Products &amp; Format</th></tr></thead>
            <tbody>${stpRows || `<tr><td colspan="3" class="muted-sm">No segmentation generated.</td></tr>`}</tbody>
          </table>
        </div>
        ${catalogUiRows ? `<div style="margin-top:10px;"><div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;">Product Catalogue Gate (Verify Live Store URLs, ₹ Prices &amp; Stock)</div><div class="table-wrap"><table class="table-balanced"><colgroup><col style="width:16%;"><col style="width:38%;"><col style="width:24%;"><col style="width:22%;"></colgroup><thead><tr><th>Category</th><th>Hero Item, Links &amp; Care</th><th>Composition / Origin / Specs</th><th>Price (₹) &amp; Stock</th></tr></thead><tbody>${catalogUiRows}</tbody></table></div></div>` : ""}
        ${claimsUiRows ? `<div style="margin-top:10px;"><div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;">Services &amp; Claims Register</div><div class="table-wrap"><table class="table-balanced"><colgroup><col style="width:38%;"><col style="width:20%;"><col style="width:22%;"><col style="width:20%;"></colgroup><thead><tr><th>Claim</th><th>Status</th><th>Owner to Confirm</th><th>Last Checked</th></tr></thead><tbody>${claimsUiRows}</tbody></table></div></div>` : ""}
        ${eventsUiRows ? `<div style="margin-top:10px;"><div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;">2026–2027 Key Events Calendar</div><div class="table-wrap"><table class="table-balanced"><colgroup><col style="width:24%;"><col style="width:24%;"><col style="width:28%;"><col style="width:24%;"></colgroup><thead><tr><th>Event &amp; Dates</th><th>Buying Trigger</th><th>Planned Content</th><th>Approval Gate</th></tr></thead><tbody>${eventsUiRows}</tbody></table></div></div>` : ""}
      </details>
    </div>

    <!-- SECTION 7: COMPETITORS & BENCHMARKS -->
    <div class="ig-panel" id="ig-sec-competitors" data-ig-panel="competitors" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <details class="card ig-ref-details" open>
        <summary style="cursor:pointer;font-weight:800;font-size:0.96rem;color:var(--ink);">7. Competitor Benchmarks (${escapeHtml(cb.opportunity_gap || "Peer Snapshot")})</summary>
        <div class="table-wrap" style="margin-top:10px;">
          <table class="table-balanced">
            <colgroup><col style="width:16%;"><col style="width:11%;"><col style="width:7%;"><col style="width:18%;"><col style="width:10%;"><col style="width:11%;"><col style="width:15%;"><col style="width:12%;"></colgroup>
            <thead><tr><th>Account</th><th>Followers</th><th>Items</th><th>% Who Interacted</th><th>Saved</th><th>Best Format</th><th>Top Type</th><th>Source</th></tr></thead>
            <tbody>${compRowsHtml}</tbody>
          </table>
        </div>
        <div class="table-wrap" style="margin-top:10px;">
          <table class="table-balanced">
            <colgroup><col style="width:14%;"><col style="width:18%;"><col style="width:16%;"><col style="width:10%;"><col style="width:42%;"></colgroup>
            <thead><tr><th>Format</th><th>Your Public %</th><th>Peer / Reference % (Est.)</th><th>Gap</th><th>Guidance</th></tr></thead>
            <tbody>${indRowsHtml}</tbody>
          </table>
        </div>
      </details>
    </div>

    <!-- SECTION 8: ALL AUDITED POSTS -->
    <div class="ig-panel" id="ig-sec-posts" data-ig-panel="posts" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <details class="card ig-ref-details" open>
        <summary style="cursor:pointer;font-weight:800;font-size:0.96rem;color:var(--ink);">8. All ${posts.length} Audited Posts</summary>
        <div id="ig-posts-filters" class="no-print" style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
          <select id="ig-filter-format" onchange="filterIgPostsTable()"><option value="">All Formats</option>${uniqFmts.map((f) => `<option value="${escapeHtml(f)}">${escapeHtml(cleanFormatName(f))}</option>`).join("")}</select>
          <select id="ig-filter-pillar" onchange="filterIgPostsTable()"><option value="">All Content Types</option>${uniqPils.map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join("")}</select>
          <select id="ig-filter-tier" onchange="filterIgPostsTable()"><option value="">All Results</option><option value="Top Winner">Top Winner</option><option value="High Performer">High Performer</option><option value="Solid">Solid</option><option value="Needs Optimization">Needs Optimization</option></select>
          <input type="text" id="ig-filter-search" oninput="filterIgPostsTable()" placeholder="Search captions or fixes..." style="width:180px;" />
        </div>
        <div id="ig-posts-list" class="cal-cards-grid" style="margin-top:10px;">${postCardsUi}</div>
      </details>
    </div>

    <!-- SECTION 9: AGENT OPERATING RULES, HASHTAGS & GLOSSARY -->
    <div class="ig-panel" id="ig-sec-appendix" data-ig-panel="appendix" style="display:grid;gap:14px;scroll-margin-top:16px;">
      <details class="card ig-ref-details" open>
        <summary style="cursor:pointer;font-weight:800;font-size:0.96rem;color:var(--ink);">9. Agent Operating Rules, Shoot Reel Script, Hashtags &amp; Glossary</summary>
        <div style="margin-top:10px;display:grid;gap:12px;">
          <div class="table-wrap">
            <table class="table-balanced">
              <colgroup><col style="width:20%;"><col style="width:22%;"><col style="width:18%;"><col style="width:40%;"></colgroup>
              <thead><tr><th>Series Name</th><th>Suggested Rotation</th><th>Sample Evidence (Not a Forecast)</th><th>First Episode Concept</th></tr></thead>
              <tbody>${ips.map((ip) => `<tr><td><strong>${escapeHtml(ip.ip_title)}</strong></td><td class="muted-xs">${escapeHtml(ip.recommended_cadence)}</td><td><span class="pill-mode">${escapeHtml(String(ip.target_er_pct || ""))}</span></td><td class="muted-xs">${escapeHtml(ip.first_episode_concept)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
          <div>
            <div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;">Keywords &amp; Banned Phrases</div>
            <div class="table-wrap">
              <table class="table-balanced">
                <colgroup><col style="width:26%;"><col style="width:22%;"><col style="width:52%;"></colgroup>
                <thead><tr><th>Keyword / Phrase</th><th>Status</th><th>Note</th></tr></thead>
                <tbody>${kwCombinedUiRows}</tbody>
              </table>
            </div>
          </div>
          <div>
            <div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;">Hashtag Check (${multiUseTagsUi.length} multi-post tag${multiUseTagsUi.length === 1 ? "" : "s"}; ${singleUseTagsCount} single-post tags omitted as single-post noise)</div>
            <div class="table-wrap">
              <table class="table-balanced">
                <colgroup><col style="width:26%;"><col style="width:10%;"><col style="width:16%;"><col style="width:12%;"><col style="width:14%;"><col style="width:22%;"></colgroup>
                <thead><tr><th>Hashtag</th><th>Uses</th><th>Avg % Interacted</th><th>Saves</th><th>Est. Views</th><th>Status</th></tr></thead>
                <tbody>${hashRowsHtml || `<tr><td colspan="6" class="muted-sm">No multi-post tags found.</td></tr>`}</tbody>
              </table>
            </div>
          </div>
          ${(nextBrief.pre_flight_gates || []).length ? `
          <div>
            <div style="font-weight:700;font-size:0.84rem;margin-bottom:4px;">Technical Agent Pre-Flight Gates (Including Shoot Reel Pacing &amp; URL/Claim Checks)</div>
            <div class="table-wrap">
              <table class="table-balanced">
                <colgroup><col style="width:24%;"><col style="width:24%;"><col style="width:52%;"></colgroup>
                <thead><tr><th>Gate</th><th>Status</th><th>Technical Detail</th></tr></thead>
                <tbody>${nextBrief.pre_flight_gates.map((g) => `<tr><td><strong>${escapeHtml(g.gate)}</strong></td><td><span class="pill-mode" style="${g.status.startsWith("PASS") ? "background:#dcfce7;color:#166534;" : "background:#fef3c7;color:#92400e;"}">${escapeHtml(g.status)}</span></td><td class="muted-xs">${escapeHtml(g.detail)}</td></tr>`).join("")}</tbody>
              </table>
            </div>
          </div>` : ""}
          ${bVoice.language_policy ? `<div class="split-2">
            <div class="row-item"><strong>Tone &amp; Language:</strong> ${escapeHtml((bVoice.tone_words || []).join(", "))} &bull; ${escapeHtml(bVoice.language_policy || "")}<br><strong>Emoji Rule:</strong> ${escapeHtml(bVoice.emoji_rule || "")}</div>
            <div class="row-item"><strong>Human Sign-Off Required Before Publishing:</strong>${(approvalRules.human_approval_required || []).map((r) => `<div class="muted-xs">&bull; ${escapeHtml(r)}</div>`).join("")}</div>
          </div>` : ""}
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;flex-wrap:wrap;gap:6px;">
              <strong style="font-size:0.84rem;">${escapeHtml(nextBrief.creator_shoot_tier_label || "Follow-Up Shoot Reel Shot List")}</strong>
              <span class="pill-mode">${escapeHtml(nextBrief.pacing_spec || "Timed Script <= 2.8 w/s")}</span>
            </div>
            <div class="table-wrap">
              <table class="table-balanced">
                <colgroup><col style="width:18%;"><col style="width:30%;"><col style="width:32%;"><col style="width:20%;"></colgroup>
                <thead><tr><th>Scene &amp; Timecode</th><th>Visual Direction</th><th>Timed Spoken Audio</th><th>On-Screen Text</th></tr></thead>
                <tbody>${storyboardRows || `<tr><td colspan="4" class="muted-sm">No storyboard generated.</td></tr>`}</tbody>
              </table>
            </div>
          </div>
          <div class="split-2 no-print">
            <div class="card form-col" style="padding:10px 12px;">
              <div style="font-weight:700;font-size:0.84rem;">Meta Ad Boost Candidates (Gated)</div>
              <div class="list-col">${ampHtml || `<div class="muted-sm">No candidates.</div>`}</div>
            </div>
            <div class="card form-col" style="padding:10px 12px;">
              <div style="font-weight:700;font-size:0.84rem;">Untested Creative Studio Hooks</div>
              <div class="list-col">${untappedHooksHtml || `<div class="muted-sm">No brand-matched untested hooks available yet.</div>`}</div>
            </div>
          </div>
          <div style="padding:9px 12px;border:1px solid var(--border);border-radius:8px;background:#fafafa;font-size:0.78rem;color:var(--muted);line-height:1.5;">
            <strong>Quick Key:</strong>
            <strong>% Interacted:</strong> Likes + Comments &divide; Followers (Est. adds guessed saves/shares) &bull;
            <strong>Saved for Later:</strong> Bookmarks &divide; Views &bull;
            <strong>Ready Without Shoot:</strong> Existing studio photos ready to approve &bull;
            <strong>Ad Return:</strong> Sales earned per &#8377;1 ad spend.
          </div>
        </div>
      </details>
    </div>
    </div>
  `;
}
