/* ==========================================================================
   CoreAuth AI v2.0 — Central ML Portfolio, Modular Gateway & SSO Frontend
   ========================================================================== */

(() => {
  "use strict";

  const THEME_KEY = "coreauth_theme_v1";
  const $ = (id) => document.getElementById(id);

  const state = {
    page: document.body.dataset.page || "login",
    theme: document.documentElement.getAttribute("data-theme") || "dark",
    bootstrap: {},
    authenticated: false,
    modules: [],
    selectedModuleId: "moviematch",
    pollTimer: null,
    pollTicks: 0,
    expTimer: null,
    tokenExp: 0,
    prefsCache: {},
    toastTimer: null,
  };

  const SAMPLE_PREFS = {
    moviematch: {
      watchlist_ids: [1, 2571, 79132, 318],
      default_theme: "dark",
      preferred_genres: ["Sci-Fi", "Thriller", "Animation"],
    },
    "air-quality": {
      favorite_stations: ["aotizhongxin", "changping"],
      alert_pm25_threshold: 75,
      horizon_hours: 1,
    },
    "breast-cancer": {
      decision_threshold: 0.5,
      show_confidence_interval: true,
    },
    iris: {
      saved_sample: { sepal_length: 5.1, sepal_width: 3.5, petal_length: 1.4, petal_width: 0.2 },
    },
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function showToast(msg) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => el.classList.add("hidden"), 3100);
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {}),
      },
      ...options,
    });
    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      data = null;
    }
    if (!res.ok) {
      throw new Error(data?.detail || `HTTP ${res.status}`);
    }
    return data;
  }

  function applyTheme(theme) {
    state.theme = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", state.theme);
    try {
      localStorage.setItem(THEME_KEY, state.theme);
    } catch (_) {}
    $("iconSun")?.classList.toggle("hidden", state.theme === "light");
    $("iconMoon")?.classList.toggle("hidden", state.theme !== "light");
  }

  /* ------------------------------------------------------------------------
     Smart Pre-Wake Live Status Renderer & Polling
     ------------------------------------------------------------------------ */

  function paintPrewakeStatuses(appsPayload) {
    if (!Array.isArray(appsPayload)) return;
    let warmCount = 0;
    let anyWaking = false;

    for (const app of appsPayload) {
      const rt = app.runtime || {};
      const st = rt.status || "unknown";
      if (st === "warm") warmCount += 1;
      if (st === "waking" || rt.in_flight) anyWaking = true;

      let cls = "status-unknown";
      let text = "Chưa kiểm tra";
      if (st === "warm") {
        cls = "status-warm";
        text = `Warm · ${rt.latency_ms || 0}ms`;
      } else if (st === "waking") {
        cls = "status-waking";
        text = "Đang đánh thức...";
      } else if (st === "sleeping") {
        cls = "status-sleeping";
        text = "Sleeping (Render Free)";
      }

      document
        .querySelectorAll(`[data-prewake-status="${app.app_id}"], [data-app-status="${app.app_id}"]`)
        .forEach((pill) => {
          pill.className = `status-pill ${cls}`;
          const label = pill.querySelector(".status-text");
          if (label) label.textContent = text;
        });

      document.querySelectorAll(`[data-sso-mode-badge="${app.app_id}"]`).forEach((badge) => {
        badge.textContent = app.sso_enabled ? "SSO Callback: BẬT" : "Direct + Pre-Wake";
      });
    }

    const summary = $("warmSummaryPill");
    if (summary) {
      summary.textContent = `${warmCount} / ${appsPayload.length} dịch vụ sẵn sàng`;
    }

    if (!anyWaking && state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function pollPrewakeOnce() {
    try {
      const data = await apiJson("/api/apps/status");
      paintPrewakeStatuses(data.apps || []);
    } catch (_) {}
  }

  async function triggerPrewakeAll(force = false) {
    try {
      const data = await apiJson(`/api/apps/prewake?force=${force ? "true" : "false"}`, {
        method: "POST",
      });
      paintPrewakeStatuses(data.apps || []);
      clearInterval(state.pollTimer);
      state.pollTicks = 0;
      state.pollTimer = setInterval(() => {
        state.pollTicks += 1;
        pollPrewakeOnce();
        if (state.pollTicks >= 12) {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
        }
      }, 2200);
    } catch (_) {}
  }

  /* ------------------------------------------------------------------------
     Login & Register Page Logic
     ------------------------------------------------------------------------ */

  function initLoginPage() {
    const errBox = $("authErrorBox");
    const loginForm = $("loginForm");
    const regForm = $("registerForm");

    function showError(msg) {
      if (!errBox) return;
      errBox.textContent = msg;
      errBox.classList.remove("hidden");
    }
    function clearError() {
      errBox?.classList.add("hidden");
    }

    document.querySelectorAll(".auth-mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        clearError();
        const mode = btn.dataset.authMode;
        document.querySelectorAll(".auth-mode-btn").forEach((b) => {
          const active = b === btn;
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", String(active));
        });
        loginForm?.classList.toggle("hidden", mode !== "login");
        regForm?.classList.toggle("hidden", mode !== "register");
      });
    });

    document.querySelectorAll("[data-toggle-pwd]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const inp = $(btn.dataset.togglePwd);
        if (!inp) return;
        const hidden = inp.type === "password";
        inp.type = hidden ? "text" : "password";
        btn.textContent = hidden ? "Ẩn" : "Hiện";
      });
    });

    $("fillDemoBtn")?.addEventListener("click", () => {
      if ($("loginPassword")) $("loginPassword").value = "Admin@2026!";
      showToast("Đã điền sẵn mật khẩu Admin khởi tạo.");
    });

    $("regPassword")?.addEventListener("input", (e) => {
      const val = e.target.value || "";
      let score = 0;
      if (val.length >= 8) score += 25;
      if (val.length >= 12) score += 15;
      if (/[A-Z]/.test(val)) score += 20;
      if (/[0-9]/.test(val)) score += 20;
      if (/[^A-Za-z0-9]/.test(val)) score += 20;

      const fill = $("pwdStrengthFill");
      const txt = $("pwdStrengthText");
      if (fill) {
        fill.style.width = `${score}%`;
        fill.style.backgroundColor =
          score >= 80 ? "var(--success)" : score >= 50 ? "var(--accent)" : "var(--danger)";
      }
      if (txt) {
        txt.textContent =
          score >= 80 ? "Độ mạnh: Mạnh" : score >= 50 ? "Độ mạnh: Khá" : "Độ mạnh: Yếu";
      }
    });

    loginForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearError();
      const btn = $("loginSubmitBtn");
      btn.disabled = true;
      btn.textContent = "Đang xác thực Argon2id & Ký RS256...";
      try {
        await apiJson("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: $("loginEmail").value.trim(),
            password: $("loginPassword").value,
            remember: Boolean($("loginRemember")?.checked),
          }),
        });
        window.location.href = "/";
      } catch (err) {
        showError(err.message);
        btn.disabled = false;
        btn.innerHTML = "Đăng nhập vào AI Suite &rarr;";
      }
    });

    regForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearError();
      const btn = $("registerSubmitBtn");
      btn.disabled = true;
      btn.textContent = "Đang băm Argon2id & khởi tạo tài khoản...";
      try {
        await apiJson("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: $("regName").value.trim(),
            email: $("regEmail").value.trim(),
            password: $("regPassword").value,
          }),
        });
        window.location.href = "/";
      } catch (err) {
        showError(err.message);
        btn.disabled = false;
        btn.innerHTML = "Đăng ký &amp; Vào Cổng AI &rarr;";
      }
    });

    $("loginPrewakeBtn")?.addEventListener("click", () => {
      triggerPrewakeAll(true);
      showToast("Đã gửi tín hiệu đánh thức song song 4 dịch vụ Render Free!");
    });

    triggerPrewakeAll(false);
  }

  /* ------------------------------------------------------------------------
     Central Hub Tabs & ML Gateway Playground
     ------------------------------------------------------------------------ */

  function positionSlider(activeBtn) {
    const slider = $("portalTabSlider");
    if (!slider || !activeBtn) return;
    slider.style.width = `${activeBtn.offsetWidth}px`;
    slider.style.transform = `translateX(${activeBtn.offsetLeft}px)`;
    slider.style.opacity = "1";
  }

  function switchPortalTab(tabName) {
    let activeBtn = null;
    document.querySelectorAll("#portalTabRail .tab-btn").forEach((btn) => {
      const match = btn.dataset.tab === tabName;
      btn.classList.toggle("active", match);
      btn.setAttribute("aria-selected", String(match));
      if (match) activeBtn = btn;
    });

    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.dataset.tabPanel === tabName);
    });

    if (activeBtn) requestAnimationFrame(() => positionSlider(activeBtn));

    if (tabName === "playground") {
      renderPlaygroundModule(state.selectedModuleId);
      refreshGatewaySummary();
    } else if (tabName === "architecture") {
      loadLiveArchitecture();
    } else if (tabName === "security" && state.authenticated) {
      loadJwtInspector();
      loadSessions();
      loadUserPrefs();
    } else if (tabName === "admin" && state.authenticated) {
      loadAdminOverview();
    }
  }

  function renderPlaygroundModule(moduleId) {
    const mod = state.modules.find((m) => m.module_id === moduleId) || state.modules[0];
    if (!mod) return;
    state.selectedModuleId = mod.module_id;

    document.querySelectorAll("#gwModuleTabs .gw-mod-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.gwMod === mod.module_id);
    });

    if ($("gwModTitle")) $("gwModTitle").textContent = `${mod.project_code} · ${mod.display_name}`;
    if ($("gwModMeta")) $("gwModMeta").textContent = `${mod.model_name} (${mod.model_version}) · ${mod.algorithm_summary}`;
    if ($("gwModDocsLink")) $("gwModDocsLink").href = mod.docs_url;

    const presetList = $("gwPresetList");
    const presets = mod.presets || [];
    if (presetList) {
      presetList.innerHTML = presets
        .map(
          (p, idx) =>
            `<button type="button" class="preset-chip ${idx === 0 ? "active" : ""}" data-preset-idx="${idx}">${escapeHtml(p.label)}</button>`
        )
        .join("");

      presetList.querySelectorAll("[data-preset-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          presetList.querySelectorAll(".preset-chip").forEach((x) => x.classList.remove("active"));
          btn.classList.add("active");
          const chosen = presets[Number(btn.dataset.presetIdx)];
          if (chosen && $("gwPayloadInput")) {
            $("gwPayloadInput").value = JSON.stringify(chosen.payload, null, 2);
          }
        });
      });
    }

    if (presets[0] && $("gwPayloadInput")) {
      $("gwPayloadInput").value = JSON.stringify(presets[0].payload, null, 2);
    }
  }

  async function refreshGatewaySummary() {
    try {
      const data = await apiJson("/api/modules");
      if (Array.isArray(data.modules)) state.modules = data.modules;
      const g = data.gateway || {};
      if ($("gwLiveHitPill")) {
        $("gwLiveHitPill").textContent = `Cache Hit: ${g.cache_hit_pct ?? 0}% · ${g.total_gateway_calls ?? 0} lượt gọi`;
      }
    } catch (_) {}
  }

  async function runGatewayInvoke() {
    const btn = $("gwRunBtn");
    const box = $("gwResponseBox");
    const badge = $("gwResultBadge");
    if (!btn || !box) return;

    let parsedPayload = {};
    try {
      parsedPayload = JSON.parse($("gwPayloadInput")?.value || "{}");
    } catch (_) {
      showToast("JSON đầu vào chưa hợp lệ! Hãy kiểm tra lại.");
      return;
    }

    btn.disabled = true;
    btn.textContent = "Đang gọi mô-đun ML...";
    if (badge) {
      badge.className = "status-pill status-waking";
      const t = badge.querySelector(".status-text");
      if (t) t.textContent = "Đang thực thi...";
    }

    try {
      const res = await apiJson(`/api/gateway/${encodeURIComponent(state.selectedModuleId)}/invoke`, {
        method: "POST",
        body: JSON.stringify({
          payload: parsedPayload,
          bypass_cache: Boolean($("gwBypassCache")?.checked),
        }),
      });

      if ($("gwResLatency")) $("gwResLatency").textContent = `${res.latency_ms ?? 0} ms`;
      if ($("gwResCache")) {
        $("gwResCache").textContent = res.cache_hit
          ? "LRU HIT"
          : res.coalesced
          ? "COALESCED"
          : "UPSTREAM MISS";
        $("gwResCache").style.color = res.cache_hit ? "var(--success)" : "var(--accent)";
      }
      if ($("gwResBreaker")) $("gwResBreaker").textContent = res.circuit_state || "CLOSED";
      if ($("gwResDbHeld")) $("gwResDbHeld").textContent = `${res.db_connections_held ?? 0} / 3`;

      if (badge) {
        badge.className = `status-pill ${res.ok ? "status-warm" : "status-sleeping"}`;
        const t = badge.querySelector(".status-text");
        if (t) t.textContent = res.ok ? (res.cache_hit ? "200 · CACHE HIT" : "200 · LIVE MODEL") : "Upstream Warning";
      }

      box.textContent = JSON.stringify(res.ok ? res.data : { error: res.error, circuit_state: res.circuit_state }, null, 2);
      refreshGatewaySummary();
    } catch (err) {
      if (badge) {
        badge.className = "status-pill status-sleeping";
        const t = badge.querySelector(".status-text");
        if (t) t.textContent = "Lỗi gọi Gateway";
      }
      box.textContent = JSON.stringify({ error: err.message }, null, 2);
    } finally {
      btn.disabled = false;
      btn.innerHTML = "&#9654; Gọi mô hình ML ngay";
    }
  }

  /* ------------------------------------------------------------------------
     Tab 3: Live Modular Architecture & 3 Independent DB Modules
     ------------------------------------------------------------------------ */

  async function loadLiveArchitecture() {
    const mlGrid = $("archMlModulesGrid");
    const dbGrid = $("archDbModulesGrid");
    try {
      const data = await apiJson("/api/architecture/live");
      const gw = data.gateway || {};
      if ($("archGatewaySummary")) {
        $("archGatewaySummary").textContent = `Cache Hit ${gw.cache_hit_pct ?? 0}% · ${gw.cached_entries ?? 0} mục cache · ${gw.open_breakers ?? 0} mạch ngắt`;
      }

      if (mlGrid) {
        mlGrid.innerHTML = (data.ml_modules || [])
          .map((m) => {
            const rt = m.runtime || {};
            const st = rt.status || "unknown";
            const stCls = st === "warm" ? "status-warm" : st === "waking" ? "status-waking" : "status-sleeping";
            const stTxt = st === "warm" ? `Warm · ${rt.latency_ms}ms` : st === "waking" ? "Đang đánh thức..." : "Sleeping / Ready";
            return `
              <article class="surface-card ml-mod-card">
                <div class="app-card-top">
                  <span class="project-tag">${escapeHtml(m.project_code)} · ${escapeHtml(m.model_name)}</span>
                  <span class="status-pill ${stCls}"><span class="dot"></span>${escapeHtml(stTxt)}</span>
                </div>
                <h3 class="app-title">${escapeHtml(m.display_name)}</h3>
                <p class="app-desc">${escapeHtml(m.algorithm_summary)}</p>
                <div class="muted-small"><strong>Huấn luyện &amp; Triển khai độc lập:</strong> ${escapeHtml(m.training_pipeline)}</div>
                <div class="muted-small"><strong>Kết nối DB:</strong> ${escapeHtml(m.db_dependency)}</div>
                <div class="kv-mini-list">
                  <span class="tech-chip">Breaker: ${escapeHtml(m.circuit_state)}</span>
                  <span class="tech-chip">Cache: ${m.cache_entries} mục (${m.cache_hit_pct}% hit)</span>
                  <span class="tech-chip">Gọi: ${m.stats?.total_calls || 0}</span>
                </div>
              </article>
            `;
          })
          .join("");
      }

      if (dbGrid) {
        dbGrid.innerHTML = (data.db_modules || [])
          .map((d) => {
            const mChips = Object.entries(d.metrics || {})
              .map(([k, v]) => `<span class="tech-chip">${escapeHtml(k)}: ${escapeHtml(v)}</span>`)
              .join("");
            return `
              <article class="surface-card db-mod-card">
                <div class="app-card-top">
                  <span class="project-tag">${escapeHtml(d.module_id)}</span>
                  <span class="status-pill ${d.connected ? "status-warm" : "status-sleeping"}">
                    <span class="dot"></span>${d.connected ? "Connected" : "On-Demand API"}
                  </span>
                </div>
                <h3 class="app-title" style="font-size:1rem">${escapeHtml(d.name)}</h3>
                <div class="muted-small"><strong>Engine:</strong> ${escapeHtml(d.engine)} · Schema: <code>${escapeHtml(d.schema)}</code></div>
                <div class="muted-small"><strong>Bảng:</strong> ${(d.tables || []).map((t) => `<code>${escapeHtml(t)}</code>`).join(" ")}</div>
                <div class="muted-small"><strong>API kết nối:</strong> ${escapeHtml((d.bound_apis || []).join(" · "))}</div>
                <div class="kv-mini-list">${mChips}</div>
                ${d.note ? `<div class="muted-small">${escapeHtml(d.note)}</div>` : ""}
              </article>
            `;
          })
          .join("");
      }
    } catch (err) {
      showToast(`Không tải được kiến trúc live: ${err.message}`);
    }
  }

  /* ------------------------------------------------------------------------
     SSO Launch, RS256 Inspector, Sessions, Prefs & Admin
     ------------------------------------------------------------------------ */

  async function handleAppLaunch(appId, directUrl, testOnly = false) {
    if (!state.authenticated && !testOnly) {
      window.open(directUrl, "_blank", "noopener");
      return;
    }

    try {
      const data = await apiJson(
        `/api/sso/launch/${encodeURIComponent(appId)}?test_ticket=${testOnly ? "true" : "false"}`,
        { method: "POST" }
      );

      const box = $("ssoTraceBox");
      const title = $("ssoTraceTitle");
      const sub = $("ssoTraceSub");
      const ms = $("ssoTraceMs");
      const lines = $("ssoTraceLines");

      if (box && lines) {
        box.classList.remove("hidden");
        title.textContent = `${testOnly ? "Kiểm thử SSO Ticket" : "Khởi chạy ứng dụng"} · ${data.display_name}`;
        sub.innerHTML = data.sso_enabled
          ? "Chế độ <strong>SSO Callback</strong> đang bật — chuyển hướng kèm One-Time Ticket 30 giây."
          : "Đang mở ở chế độ <strong>Direct + Pre-Wake</strong> (có thể bật SSO Callback trong tab Quản trị sau khi gắn coreauth_guard.py).";
        ms.textContent = `Mint: ${data.mint_ms} ms`;

        const steps = [
          `1. Sinh One-Time Ticket 256-bit (lưu SHA-256 vào auth.sso_tickets, TTL ${data.ticket_ttl_sec}s) · ${data.mint_ms} ms`,
          `2. URL Callback chuẩn vượt PSL *.onrender.com: ${data.callback_preview}`,
          `3. Khi app đích gọi POST /api/sso/exchange -> nhận RS256 Access JWT (15 phút) & verify cục bộ <0.3 ms`,
          `4. Địa chỉ mở thực tế: ${data.launch_url}`,
        ];
        lines.innerHTML = steps.map((s) => `<div class="trace-line">${escapeHtml(s)}</div>`).join("");
        box.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }

      if (!testOnly && data.launch_url) {
        window.open(data.launch_url, "_blank", "noopener");
      } else {
        showToast(`Đã tạo thành công One-Time Ticket thật cho ${data.display_name}!`);
      }
    } catch (err) {
      if (!testOnly && directUrl) {
        window.open(directUrl, "_blank", "noopener");
      } else {
        showToast(`Lỗi SSO: ${err.message}`);
      }
    }
  }

  function startExpCountdown(expEpoch) {
    state.tokenExp = Number(expEpoch || 0);
    clearInterval(state.expTimer);
    function tick() {
      const el = $("jwtExpCountdown");
      if (!el || !state.tokenExp) return;
      const diff = Math.max(0, state.tokenExp - Math.floor(Date.now() / 1000));
      const m = String(Math.floor(diff / 60)).padStart(2, "0");
      const s = String(diff % 60).padStart(2, "0");
      el.textContent = `TTL ${m}:${s}`;
    }
    tick();
    state.expTimer = setInterval(tick, 1000);
  }

  async function loadJwtInspector() {
    try {
      const data = await apiJson("/api/auth/me");
      if (!data.authenticated) return;
      if ($("jwtVerifyMeta")) {
        $("jwtVerifyMeta").textContent = `Thuật toán ${data.alg} · Key ID: ${data.kid} · Verify RAM: ${data.verify_ms} ms`;
      }
      if ($("jwtClaimsBox")) {
        $("jwtClaimsBox").textContent = JSON.stringify(
          { header: { alg: data.alg, typ: "JWT", kid: data.kid }, payload: data.claims },
          null,
          2
        );
      }
      startExpCountdown(data.claims?.exp);
    } catch (_) {}
  }

  async function loadSessions() {
    const list = $("sessionsList");
    if (!list) return;
    try {
      const data = await apiJson("/api/auth/sessions");
      const items = data.sessions || [];
      if (!items.length) {
        list.innerHTML = `<div class="empty-mini">Chưa có phiên nào.</div>`;
        return;
      }
      list.innerHTML = items
        .map(
          (s) => `
          <div class="session-row">
            <div class="session-info">
              <div class="session-title">
                <span>${escapeHtml(s.family_id)} · Rotation #${s.rotation_num}</span>
                <span class="status-pill ${s.active ? "status-warm" : "status-sleeping"}">
                  <span class="dot"></span>${s.active ? (s.is_current_family ? "Phiên hiện tại" : "Đang mở") : "Đã thu hồi"}
                </span>
              </div>
              <div class="session-sub">IP: ${escapeHtml(s.ip_address)} · ${escapeHtml(s.device_info.slice(0, 72))}</div>
            </div>
            ${
              s.active
                ? `<button type="button" class="btn-secondary btn-sm" data-revoke-session="${escapeHtml(s.id)}">Thu hồi</button>`
                : ""
            }
          </div>
        `
        )
        .join("");

      list.querySelectorAll("[data-revoke-session]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiJson(`/api/auth/sessions/${encodeURIComponent(btn.dataset.revokeSession)}`, {
              method: "DELETE",
            });
            showToast("Đã thu hồi toàn bộ chuỗi Refresh Token của phiên này.");
            loadSessions();
          } catch (err) {
            showToast(`Lỗi thu hồi: ${err.message}`);
          }
        });
      });
    } catch (err) {
      list.innerHTML = `<div class="empty-mini">${escapeHtml(err.message)}</div>`;
    }
  }

  function renderSelectedPref() {
    const appId = $("prefAppSelect")?.value;
    const area = $("prefJsonTextarea");
    const label = $("prefUpdatedLabel");
    if (!appId || !area) return;

    const entry = state.prefsCache[appId];
    if (entry && entry.payload) {
      area.value = JSON.stringify(entry.payload, null, 2);
      if (label) label.textContent = `Cập nhật lần cuối: ${entry.updated_at || "vừa xong"}`;
    } else {
      area.value = JSON.stringify(SAMPLE_PREFS[appId] || {}, null, 2);
      if (label) label.textContent = "Đang hiển thị cấu trúc mẫu (chưa lưu lên DB)";
    }
  }

  async function loadUserPrefs() {
    try {
      const data = await apiJson("/api/prefs");
      state.prefsCache = data.prefs || {};
      renderSelectedPref();
    } catch (_) {}
  }

  async function loadAdminOverview() {
    const appsBox = $("adminAppsList");
    const usersBody = $("adminUsersTbody");
    const logsBody = $("adminLogsTbody");
    try {
      const data = await apiJson("/api/admin/overview");
      const s = data.summary || {};
      if ($("admUsers")) $("admUsers").textContent = String(s.total_users ?? 0);
      if ($("admSessions")) $("admSessions").textContent = String(s.active_sessions ?? 0);
      if ($("admEvents")) $("admEvents").textContent = String(s.total_events ?? 0);
      if ($("admLatency")) $("admLatency").textContent = `${s.avg_latency_ms ?? 0} ms`;

      if (appsBox) {
        const hubUrl = window.location.origin;
        appsBox.innerHTML = (data.apps || [])
          .map(
            (a) => `
            <div class="admin-app-row">
              <div class="admin-app-head">
                <div>
                  <strong>${escapeHtml(a.project_label)} · ${escapeHtml(a.display_name)}</strong>
                  <div class="muted-small">${escapeHtml(a.base_url)} &middot; Callback: <code>${escapeHtml(a.callback_url)}</code></div>
                </div>
                ${
                  data.is_admin
                    ? `<button type="button" class="btn-secondary btn-sm" data-toggle-sso="${escapeHtml(a.app_id)}" data-next-sso="${a.sso_enabled ? "false" : "true"}">
                        ${a.sso_enabled ? "SSO Callback: ĐANG BẬT (Tắt)" : "SSO Callback: ĐANG TẮT (Bật)"}
                       </button>`
                    : ""
                }
              </div>
              ${
                a.client_secret
                  ? `<div class="secret-line">
                      <span><code>COREAUTH_HUB_URL=${escapeHtml(hubUrl)}</code></span>
                      <span><code>COREAUTH_APP_ID=${escapeHtml(a.app_id)}</code></span>
                      <span><code>COREAUTH_APP_SECRET=${escapeHtml(a.client_secret)}</code></span>
                      <button type="button" class="link-btn" data-copy-env="COREAUTH_HUB_URL=${escapeHtml(hubUrl)}&#10;COREAUTH_APP_ID=${escapeHtml(a.app_id)}&#10;COREAUTH_APP_SECRET=${escapeHtml(a.client_secret)}">
                        Sao chép Env
                      </button>
                    </div>`
                  : ""
              }
            </div>
          `
          )
          .join("");

        appsBox.querySelectorAll("[data-toggle-sso]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const appId = btn.dataset.toggleSso;
            const nextVal = btn.dataset.nextSso === "true";
            try {
              await apiJson(`/api/admin/apps/${encodeURIComponent(appId)}`, {
                method: "PATCH",
                body: JSON.stringify({ sso_enabled: nextVal }),
              });
              showToast(`Đã ${nextVal ? "BẬT" : "TẮT"} chế độ SSO Callback cho ${appId}.`);
              loadAdminOverview();
              pollPrewakeOnce();
            } catch (err) {
              showToast(`Không cập nhật được: ${err.message}`);
            }
          });
        });

        appsBox.querySelectorAll("[data-copy-env]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            try {
              await navigator.clipboard.writeText(btn.dataset.copyEnv);
              showToast("Đã sao chép 3 biến môi trường SDK!");
            } catch (_) {
              showToast("Hãy copy trực tiếp từ dòng mã trên màn hình.");
            }
          });
        });
      }

      if (usersBody && data.is_admin) {
        usersBody.innerHTML = (data.users || [])
          .map(
            (u) => `
            <tr>
              <td><strong>${escapeHtml(u.full_name)}</strong><div class="muted-small">${escapeHtml(u.email)}</div></td>
              <td>
                <select class="select-input" style="height:32px;width:auto" data-role-user="${escapeHtml(u.id)}">
                  <option value="user" ${u.role === "user" ? "selected" : ""}>user</option>
                  <option value="researcher" ${u.role === "researcher" ? "selected" : ""}>researcher</option>
                  <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
                </select>
              </td>
              <td><span class="status-pill ${u.is_active ? "status-warm" : "status-sleeping"}">${u.is_active ? "Active" : "Locked"}</span></td>
              <td>
                <button type="button" class="btn-secondary btn-sm" data-save-user="${escapeHtml(u.id)}" data-active="${u.is_active ? "true" : "false"}">Lưu quyền</button>
              </td>
            </tr>
          `
          )
          .join("");

        usersBody.querySelectorAll("[data-save-user]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const uid = btn.dataset.saveUser;
            const sel = usersBody.querySelector(`[data-role-user="${uid}"]`);
            if (!sel) return;
            try {
              await apiJson(`/api/admin/users/${encodeURIComponent(uid)}`, {
                method: "PATCH",
                body: JSON.stringify({ role: sel.value, is_active: btn.dataset.active === "true" }),
              });
              showToast("Đã cập nhật phân quyền RBAC thành công!");
              loadAdminOverview();
            } catch (err) {
              showToast(err.message);
            }
          });
        });
      }

      if (logsBody) {
        const logs = data.recent_logs || [];
        logsBody.innerHTML = logs.length
          ? logs
              .map(
                (r) => `
                <tr>
                  <td><code>${escapeHtml(r.app_id)}</code></td>
                  <td>${escapeHtml(r.event_type)}</td>
                  <td>${escapeHtml(r.model_version)}</td>
                  <td><code>${r.latency_ms} ms</code></td>
                  <td>${r.cache_hit ? "HIT" : "MISS"}</td>
                  <td><code>${r.status_code}</code></td>
                </tr>
              `
              )
              .join("")
          : `<tr><td colspan="6" style="text-align:center;color:var(--ink-muted)">Chưa có bản ghi nào được flush.</td></tr>`;
      }
    } catch (err) {
      showToast(`Không tải được Quản trị: ${err.message}`);
    }
  }

  function initPortalPage() {
    try {
      state.bootstrap = JSON.parse($("portalBootstrap")?.textContent || "{}");
    } catch (_) {
      state.bootstrap = {};
    }
    state.authenticated = Boolean(state.bootstrap.authenticated);
    state.modules = Array.isArray(state.bootstrap.modules) ? state.bootstrap.modules : [];

    document.querySelectorAll("#portalTabRail .tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchPortalTab(btn.dataset.tab));
    });

    window.addEventListener("resize", () => {
      const active = document.querySelector("#portalTabRail .tab-btn.active");
      if (active) positionSlider(active);
    });

    const firstBtn = document.querySelector("#portalTabRail .tab-btn.active");
    if (firstBtn) requestAnimationFrame(() => positionSlider(firstBtn));

    $("jumpPlaygroundBtn")?.addEventListener("click", () => switchPortalTab("playground"));

    $("logoutBtn")?.addEventListener("click", async () => {
      try {
        await apiJson("/api/auth/logout", { method: "POST" });
      } catch (_) {}
      window.location.href = "/";
    });

    $("wakeAllAppsBtn")?.addEventListener("click", () => {
      triggerPrewakeAll(true);
      showToast("Đang gửi ping Pre-Wake song song tới cả 4 dịch vụ Render Free...");
    });

    document.querySelectorAll("[data-launch-app]").forEach((btn) => {
      btn.addEventListener("click", () => handleAppLaunch(btn.dataset.launchApp, btn.dataset.directUrl, false));
    });

    document.querySelectorAll("[data-test-sso]").forEach((btn) => {
      btn.addEventListener("click", () => handleAppLaunch(btn.dataset.testSso, "", true));
    });

    document.querySelectorAll("[data-open-playground]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedModuleId = btn.dataset.openPlayground;
        switchPortalTab("playground");
      });
    });

    document.querySelectorAll("#gwModuleTabs .gw-mod-btn").forEach((btn) => {
      btn.addEventListener("click", () => renderPlaygroundModule(btn.dataset.gwMod));
    });

    $("gwRunBtn")?.addEventListener("click", runGatewayInvoke);
    $("refreshArchBtn")?.addEventListener("click", () => {
      loadLiveArchitecture();
      showToast("Đã làm mới trạng thái 4 mô-đun ML & 3 mô-đun DB.");
    });

    $("rotateRefreshBtn")?.addEventListener("click", async () => {
      try {
        const res = await apiJson("/api/auth/refresh", { method: "POST" });
        showToast(`Đã xoay vòng Refresh Token -> Rotation #${res.rotation_num}!`);
        loadJwtInspector();
        loadSessions();
      } catch (err) {
        showToast(`Lỗi xoay vòng phiên: ${err.message}`);
      }
    });

    $("reloadSessionsBtn")?.addEventListener("click", loadSessions);
    $("prefAppSelect")?.addEventListener("change", renderSelectedPref);

    $("loadSamplePrefBtn")?.addEventListener("click", () => {
      const appId = $("prefAppSelect")?.value;
      if (appId && $("prefJsonTextarea")) {
        $("prefJsonTextarea").value = JSON.stringify(SAMPLE_PREFS[appId] || {}, null, 2);
        showToast("Đã nạp JSON mẫu. Bấm Lưu để đồng bộ lên PostgreSQL.");
      }
    });

    $("savePrefBtn")?.addEventListener("click", async () => {
      const appId = $("prefAppSelect")?.value;
      const raw = $("prefJsonTextarea")?.value || "{}";
      let parsed = null;
      try {
        parsed = JSON.parse(raw);
      } catch (_) {
        showToast("JSON chưa đúng cú pháp! Hãy kiểm tra lại.");
        return;
      }
      try {
        const res = await apiJson(`/api/prefs/${encodeURIComponent(appId)}`, {
          method: "PUT",
          body: JSON.stringify({ payload: parsed }),
        });
        state.prefsCache[appId] = { payload: parsed, updated_at: res.updated_at };
        renderSelectedPref();
        showToast(`Đã đồng bộ dữ liệu ${appId} lên PostgreSQL!`);
      } catch (err) {
        showToast(`Lỗi lưu dữ liệu: ${err.message}`);
      }
    });

    $("profileEditForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await apiJson("/api/profile", {
          method: "PUT",
          body: JSON.stringify({
            owner_name: $("profName").value.trim(),
            organization: $("profOrg").value.trim(),
            headline: $("profHeadline").value.trim(),
            bio: $("profBio").value.trim(),
            contact_email: $("profEmail").value.trim(),
            github_url: $("profGithub").value.trim(),
            skills_csv: $("profSkills").value.trim(),
          }),
        });
        const p = res.profile;
        if (p) {
          if ($("dispOwnerName")) $("dispOwnerName").textContent = p.owner_name;
          if ($("dispHeadline")) $("dispHeadline").textContent = p.headline;
          if ($("dispBio")) $("dispBio").textContent = p.bio;
          if ($("dispSkills")) {
            $("dispSkills").innerHTML = (p.skills || [])
              .map((s) => `<span class="skill-chip">${escapeHtml(s)}</span>`)
              .join("");
          }
        }
        showToast("Đã lưu Hồ sơ Giới thiệu Bản thân vào PostgreSQL (auth.hub_profile)!");
      } catch (err) {
        showToast(`Lỗi lưu hồ sơ: ${err.message}`);
      }
    });

    $("refreshAdminBtn")?.addEventListener("click", () => {
      loadAdminOverview();
      showToast("Đã làm mới thống kê & Telemetry.");
    });

    triggerPrewakeAll(false);
  }

  function init() {
    applyTheme(state.theme);
    $("themeToggleBtn")?.addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });

    if (state.page === "portal") {
      initPortalPage();
    } else {
      initLoginPage();
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
