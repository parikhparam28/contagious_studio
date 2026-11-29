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
    const [wsData, cmpData, crtData, pgData, outData, aprData, runData, bilData] = await Promise.all([
      apiGet("/api/v1/workspace"),
      apiGet("/api/v1/campaigns"),
      apiGet("/api/v1/creatives"),
      apiGet("/api/v1/pages"),
      apiGet("/api/v1/outreach"),
      apiGet("/api/v1/approvals"),
      apiGet("/api/v1/agent_runs"),
      apiGet("/api/v1/billing"),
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

    renderSidebar();
    renderCommandCenter();
    renderChannelChart();
    renderBrandKit();
    renderCreatives();
    renderCampaigns();
    renderPages();
    renderOutreach();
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

  refreshAll();
});
