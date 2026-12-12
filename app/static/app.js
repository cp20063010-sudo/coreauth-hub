/* ==========================================================================
   CoreAuth AI v2.1 — Sakura Rose Canvas, Animated Pets, Forgot Password OTP,
   Admin User Account Directory & Modular ML Gateway Frontend
   ========================================================================== */

(() => {
  "use strict";

  const THEME_KEY = "coreauth_theme_v2";
  const MOTION_KEY = "coreauth_motion_v1";
  const $ = (id) => document.getElementById(id);

  const state = {
    page: document.body.dataset.page || "login",
    theme: document.documentElement.getAttribute("data-theme") || "light",
    motionOn: document.documentElement.getAttribute("data-motion") !== "off",
    bootstrap: {},
    authenticated: false,
    modules: [],
    selectedModuleId: "moviematch",
    adminUsers: [],
    pollTimer: null,
    pollTicks: 0,
    expTimer: null,
    tokenExp: 0,
    prefsCache: {},
    toastTimer: null,
    lastForgotEmail: "",
    lastDemoOtp: "",
  };

  const SAMPLE_PREFS = {
    moviematch: {
      watchlist_ids: [1, 2571, 79132, 318],
      default_theme: "light",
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

  function formatDateShort(iso) {
    if (!iso) return "Chưa đăng nhập";
    try {
      const d = new Date(iso);
      return d.toLocaleString("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_) {
      return String(iso).slice(0, 16);
    }
  }

  function showToast(msg) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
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
    state.theme = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", state.theme);
    try {
      localStorage.setItem(THEME_KEY, state.theme);
    } catch (_) {}
    $("iconSun")?.classList.toggle("hidden", state.theme === "light");
    $("iconMoon")?.classList.toggle("hidden", state.theme !== "light");
  }

  function applyMotion(on) {
    state.motionOn = Boolean(on);
    if (state.motionOn) {
      document.documentElement.removeAttribute("data-motion");
    } else {
      document.documentElement.setAttribute("data-motion", "off");
    }
    try {
      localStorage.setItem(MOTION_KEY, state.motionOn ? "on" : "off");
    } catch (_) {}
    const btn = $("motionToggleBtn");
    if (btn) btn.textContent = state.motionOn ? "Nền động: Bật" : "Nền động: Tắt";
  }

  /* ------------------------------------------------------------------------
     Live Animated Sakura Petals & Soft Rose Bokeh Canvas Background
     ------------------------------------------------------------------------ */

  function initSakuraCanvas() {
    const canvas = $("sakuraBgCanvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = window.innerHeight);

    const orbs = Array.from({ length: 6 }, (_, i) => ({
      x: Math.random() * w,
      y: Math.random() * h,
      r: 130 + (i % 3) * 70,
      vx: (Math.random() - 0.5) * 0.28,
      vy: (Math.random() - 0.5) * 0.22,
      hue: i % 2 === 0 ? 338 : 12,
    }));

    const petals = Array.from({ length: 28 }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      size: 6 + Math.random() * 8,
      speedY: 0.45 + Math.random() * 0.85,
      speedX: -0.35 + Math.random() * 0.9,
      angle: Math.random() * Math.PI * 2,
      spin: (Math.random() - 0.5) * 0.025,
      swayPhase: Math.random() * Math.PI * 2,
      swaySpeed: 0.014 + Math.random() * 0.02,
      alpha: 0.32 + Math.random() * 0.46,
    }));

    const sparkles = Array.from({ length: 20 }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      r: 1.2 + Math.random() * 2.1,
      phase: Math.random() * Math.PI * 2,
      speed: 0.02 + Math.random() * 0.03,
    }));

    window.addEventListener("resize", () => {
      w = canvas.width = window.innerWidth;
      h = canvas.height = window.innerHeight;
    });

    function drawPetal(p, isDark) {
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.angle);
      const flutter = 0.65 + 0.35 * Math.sin(p.swayPhase * 1.4);
      ctx.scale(1, flutter);
      ctx.globalAlpha = isDark ? p.alpha * 0.72 : p.alpha * 0.95;

      const grad = ctx.createRadialGradient(0, 0, 1, 0, 0, p.size);
      if (isDark) {
        grad.addColorStop(0, "#fda4af");
        grad.addColorStop(1, "#f472b6");
      } else {
        grad.addColorStop(0, "#fff1f5");
        grad.addColorStop(0.55, "#fbcfe8");
        grad.addColorStop(1, "#f472b6");
      }

      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(0, -p.size);
      ctx.bezierCurveTo(p.size * 0.85, -p.size * 0.65, p.size * 0.8, p.size * 0.55, 0, p.size);
      ctx.bezierCurveTo(-p.size * 0.8, p.size * 0.55, -p.size * 0.85, -p.size * 0.65, 0, -p.size);
      ctx.fill();
      ctx.restore();
    }

    function tick() {
      ctx.clearRect(0, 0, w, h);
      if (!state.motionOn) {
        requestAnimationFrame(tick);
        return;
      }

      const isDark = state.theme === "dark";

      // Soft breathing pastel rose orbs
      for (const o of orbs) {
        o.x += o.vx;
        o.y += o.vy;
        if (o.x < -o.r) o.x = w + o.r;
        if (o.x > w + o.r) o.x = -o.r;
        if (o.y < -o.r) o.y = h + o.r;
        if (o.y > h + o.r) o.y = -o.r;

        const g = ctx.createRadialGradient(o.x, o.y, 0, o.x, o.y, o.r);
        g.addColorStop(0, `hsla(${o.hue}, 92%, ${isDark ? 58 : 74}%, ${isDark ? 0.11 : 0.16})`);
        g.addColorStop(1, "transparent");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(o.x, o.y, o.r, 0, Math.PI * 2);
        ctx.fill();
      }

      // Gentle starlight shimmer
      for (const s of sparkles) {
        s.phase += s.speed;
        const a = (0.2 + 0.8 * Math.abs(Math.sin(s.phase))) * (isDark ? 0.55 : 0.45);
        ctx.fillStyle = isDark ? `rgba(251, 207, 232, ${a})` : `rgba(236, 72, 153, ${a})`;
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fill();
      }

      // Falling sakura petals
      for (const p of petals) {
        p.swayPhase += p.swaySpeed;
        p.y += p.speedY;
        p.x += p.speedX + Math.sin(p.swayPhase) * 0.45;
        p.angle += p.spin;
        if (p.y > h + 20) {
          p.y = -20;
          p.x = Math.random() * w;
        }
        if (p.x > w + 25) p.x = -25;
        if (p.x < -25) p.x = w + 25;
        drawPetal(p, isDark);
      }

      requestAnimationFrame(tick);
    }

    requestAnimationFrame(tick);
  }

  function bindInteractivePets() {
    document.querySelectorAll("[data-pet-interactive]").forEach((el) => {
      el.addEventListener("click", () => {
        el.classList.remove("is-happy");
        void el.offsetWidth;
        el.classList.add("is-happy");
        setTimeout(() => el.classList.remove("is-happy"), 900);
      });
    });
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
        if (state.pollTicks >= 24) {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
        }
      }, 2200);
    } catch (_) {}
  }

  /* ------------------------------------------------------------------------
     Login, Register & 2-Step Forgot/Reset Password Page
     ------------------------------------------------------------------------ */

  function initLoginPage() {
    const errBox = $("authErrorBox");
    const okBox = $("authSuccessBox");
    const loginForm = $("loginForm");
    const regForm = $("registerForm");
    const forgotPanel = $("forgotPanel");
    const modeTabs = $("authModeTabs");

    function showError(msg) {
      okBox?.classList.add("hidden");
      if (!errBox) return;
      errBox.textContent = msg;
      errBox.classList.remove("hidden");
    }
    function showSuccess(msg) {
      errBox?.classList.add("hidden");
      if (!okBox) return;
      okBox.textContent = msg;
      okBox.classList.remove("hidden");
    }
    function clearAlerts() {
      errBox?.classList.add("hidden");
      okBox?.classList.add("hidden");
    }

    function setAuthView(view) {
      clearAlerts();
      const isForgot = view === "forgot";
      modeTabs?.classList.toggle("hidden", isForgot);
      loginForm?.classList.toggle("hidden", view !== "login");
      regForm?.classList.toggle("hidden", view !== "register");
      forgotPanel?.classList.toggle("hidden", !isForgot);

      document.querySelectorAll(".auth-mode-btn").forEach((b) => {
        const active = b.dataset.authMode === view;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", String(active));
      });
    }

    document.querySelectorAll(".auth-mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => setAuthView(btn.dataset.authMode));
    });

    $("openForgotBtn")?.addEventListener("click", () => {
      const currentEmail = $("loginEmail")?.value.trim() || "";
      if (currentEmail && $("forgotEmail")) $("forgotEmail").value = currentEmail;
      $("forgotDemoCodeBox")?.classList.add("hidden");
      $("resetPasswordForm")?.classList.add("hidden");
      setAuthView("forgot");
    });

    $("backToLoginBtn")?.addEventListener("click", () => setAuthView("login"));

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
      clearAlerts();
      const btn = $("loginSubmitBtn");
      btn.disabled = true;
      btn.textContent = "Đang xác thực Argon2id & Đồng bộ 4 CSDL dự án...";
      try {
        const res = await apiJson("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: $("loginEmail").value.trim(),
            password: $("loginPassword").value,
            remember: Boolean($("loginRemember")?.checked),
          }),
        });
        const okDbs = (res.provisioned_dbs || []).filter((d) => d.ok).map((d) => d.db_name);
        if (okDbs.length) {
          showSuccess(`Đăng nhập thành công & đã đồng bộ ${okDbs.length} CSDL riêng (${okDbs.join(", ")})! Đang mở cổng...`);
          setTimeout(() => {
            window.location.href = "/";
          }, 650);
        } else {
          window.location.href = "/";
        }
      } catch (err) {
        showError(err.message);
        btn.disabled = false;
        btn.innerHTML = "Đăng nhập vào AI Suite &rarr;";
      }
    });

    regForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlerts();
      const selected = Array.from(document.querySelectorAll('input[name="regProjects"]:checked')).map((el) => el.value);
      const btn = $("registerSubmitBtn");
      btn.disabled = true;
      btn.textContent = "Đang băm Argon2id & tự tạo CSDL cho từng dự án...";
      try {
        const res = await apiJson("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: $("regName").value.trim(),
            email: $("regEmail").value.trim(),
            password: $("regPassword").value,
            selected_projects: selected.length ? selected : ["iris", "breast-cancer", "air-quality", "moviematch"],
          }),
        });
        const okDbs = (res.provisioned_dbs || []).filter((d) => d.ok).map((d) => d.db_name);
        if (okDbs.length) {
          showSuccess(`Đã tạo tài khoản & tự khởi tạo ${okDbs.length} CSDL riêng: ${okDbs.join(", ")}! Đang vào cổng...`);
          setTimeout(() => {
            window.location.href = "/";
          }, 1100);
        } else {
          window.location.href = "/";
        }
      } catch (err) {
        showError(err.message);
        btn.disabled = false;
        btn.innerHTML = "Đăng ký &amp; Tự tạo CSDL từng Dự án &rarr;";
      }
    });

    async function loadLoginProjectDbs() {
      const grid = $("loginProjectDbsGrid");
      if (!grid) return;
      try {
        const data = await apiJson("/api/project-dbs/public-status");
        const items = data.project_dbs || [];
        grid.innerHTML = items
          .map(
            (d) => `
            <div class="prewake-item">
              <div class="prewake-meta">
                <span class="prewake-num">${escapeHtml(d.project_code)} · ${escapeHtml(d.schema)}</span>
                <strong class="prewake-name">${escapeHtml(d.engine)}</strong>
              </div>
              <span class="status-pill ${d.connected ? "status-warm" : "status-sleeping"}">
                <span class="dot"></span>
                <span class="status-text">${d.connected ? `${d.metrics?.provisioned_users ?? 0} users` : "Offline"}</span>
              </span>
            </div>
          `
          )
          .join("");
      } catch (_) {}
    }

    // Forgot Password Step 1: Send 6-digit OTP
    $("forgotRequestForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlerts();
      const email = $("forgotEmail").value.trim();
      const btn = $("forgotSendBtn");
      btn.disabled = true;
      btn.textContent = "Đang khởi tạo mã OTP 6 số...";
      try {
        const res = await apiJson("/api/auth/forgot-password", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        state.lastForgotEmail = email;
        showSuccess(res.message);
        $("resetPasswordForm")?.classList.remove("hidden");
        if (res.demo_code) {
          state.lastDemoOtp = res.demo_code;
          if ($("forgotDemoCodeVal")) $("forgotDemoCodeVal").textContent = res.demo_code;
          $("forgotDemoCodeBox")?.classList.remove("hidden");
        } else {
          $("forgotDemoCodeBox")?.classList.add("hidden");
        }
      } catch (err) {
        showError(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "Gửi lại mã khôi phục 6 số";
      }
    });

    $("autoFillOtpBtn")?.addEventListener("click", () => {
      if ($("resetCode") && state.lastDemoOtp) {
        $("resetCode").value = state.lastDemoOtp;
        $("resetNewPassword")?.focus();
      }
    });

    // Forgot Password Step 2: Confirm OTP & New Password
    $("resetPasswordForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlerts();
      const btn = $("resetConfirmBtn");
      btn.disabled = true;
      btn.textContent = "Đang cập nhật mật khẩu mới...";
      try {
        const email = ($("forgotEmail")?.value || state.lastForgotEmail || "").trim();
        const res = await apiJson("/api/auth/reset-password", {
          method: "POST",
          body: JSON.stringify({
            email,
            code: $("resetCode").value.trim(),
            new_password: $("resetNewPassword").value,
          }),
        });
        if ($("loginEmail")) $("loginEmail").value = email;
        if ($("loginPassword")) $("loginPassword").value = "";
        setAuthView("login");
        showSuccess(res.message);
        showToast("Đổi mật khẩu thành công! Bạn có thể đăng nhập ngay.");
      } catch (err) {
        showError(err.message);
      } finally {
        btn.disabled = false;
        btn.innerHTML = "Xác nhận đổi mật khẩu &rarr;";
      }
    });

    $("loginPrewakeBtn")?.addEventListener("click", () => {
      triggerPrewakeAll(true);
      showToast("Đã gửi tín hiệu đánh thức song song 4 dịch vụ Render Free!");
    });

    triggerPrewakeAll(false);
    loadLoginProjectDbs();
  }

  /* ------------------------------------------------------------------------
     Central Hub Tabs, ML Gateway Playground & Live Architecture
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
    } else if (tabName === "databases") {
      loadProjectDbsDirectory();
    } else if (tabName === "admin") {
      loadAdminOverview();
    }
  }

  let _projDbAccounts = [];

  function renderProjectDbAccountsTable() {
    const tbody = $("projectDbAccountsTbody");
    const countEl = $("projDbAccountsCount");
    if (!tbody) return;

    const q = ($("projDbUserSearch")?.value || "").trim().toLowerCase();
    const proj = $("projDbProjectFilter")?.value || "";

    const filtered = _projDbAccounts.filter((r) => {
      if (proj && r.app_id !== proj) return false;
      if (q) {
        const hay = `${r.project_code} ${r.db_name} ${r.full_name} ${r.email} ${r.role}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (countEl) countEl.textContent = `${filtered.length} / ${_projDbAccounts.length} tài khoản`;

    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--ink-muted)">Chưa có tài khoản nào khớp bộ lọc — hãy đăng ký trên trang Đăng nhập của từng dự án DA1–DA4!</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map(
        (r) => `
        <tr>
          <td>
            <span class="project-tag">${escapeHtml(r.project_code)}</span>
            <div class="muted-small" style="margin-top:4px"><code>${escapeHtml(r.db_name)}</code></div>
          </td>
          <td>
            <strong>${escapeHtml(r.full_name)}</strong>
            <div class="muted-small">${escapeHtml(r.email)}</div>
          </td>
          <td><span class="tech-chip">${escapeHtml(r.role || "user")}</span></td>
          <td><code style="font-size:0.74rem">${escapeHtml(r.host || "--")}</code></td>
          <td><span class="muted-small">${escapeHtml(formatDateShort(r.last_synced_at || r.provisioned_at))}</span></td>
        </tr>
      `
      )
      .join("");
  }

  async function loadProjectDbsDirectory() {
    const grid = $("projectDbsCardsGrid");
    const badge = $("projDbTotalBadge");
    try {
      const data = await apiJson("/api/project-dbs/directory");
      const dbs = data.project_dbs || [];
      _projDbAccounts = data.accounts || [];

      const okCount = dbs.filter((d) => d.connected).length;
      if (badge) badge.textContent = `${okCount} / ${dbs.length} CSDL Độc lập Online`;

      if (grid) {
        grid.innerHTML = dbs
          .map((d) => {
            const m = d.metrics || {};
            return `
              <article class="surface-card db-mod-card">
                <div class="app-card-top">
                  <span class="project-tag">${escapeHtml(d.project_code)} · ${escapeHtml(d.schema)}</span>
                  <span class="status-pill ${d.connected ? "status-warm" : "status-sleeping"}">
                    <span class="dot"></span>${d.connected ? "Connected" : "Chưa gắn URL"}
                  </span>
                </div>
                <h3 class="app-title" style="font-size:0.98rem">${escapeHtml(d.name)}</h3>
                <div class="muted-small"><strong>Engine:</strong> ${escapeHtml(d.engine)}</div>
                <div class="muted-small"><strong>Host:</strong> <code>${escapeHtml(d.host || m.host || "--")}</code></div>
                <div class="kv-mini-list" style="margin-top:8px">
                  <span class="tech-chip">${m.provisioned_users ?? 0} tài khoản</span>
                  <span class="tech-chip">${m.ml_records ?? 0} bản ghi ML</span>
                  ${m.isolation ? `<span class="tech-chip">${escapeHtml(m.isolation)}</span>` : ""}
                </div>
                ${d.note ? `<div class="muted-small" style="margin-top:6px">${escapeHtml(d.note)}</div>` : ""}
              </article>
            `;
          })
          .join("");
      }

      renderProjectDbAccountsTable();
    } catch (err) {
      if (grid) grid.innerHTML = `<div class="empty-mini">Không tải được 4 CSDL dự án: ${escapeHtml(err.message)}</div>`;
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
     SSO Launch, RS256 Inspector, Sessions, Prefs & Rich Admin User Directory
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
      if (label) label.textContent = `Cập nhật lần cuối: ${formatDateShort(entry.updated_at)}`;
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

  function renderProjectDbCards(items) {
    if (!items || !items.length) {
      return `<div class="empty-mini">Chưa có dữ liệu CSDL dự án.</div>`;
    }
    return items
      .map((d) => {
        const recentHtml = (d.recent_records || []).length
          ? `<div class="trace-lines" style="margin-top:8px">${d.recent_records
              .map(
                (r) =>
                  `<div class="trace-line" style="font-size:0.72rem">[${escapeHtml(formatDateShort(r.created_at))}] v${escapeHtml(r.model_version)} · ${r.latency_ms}ms · ${r.cache_hit ? "CACHE HIT" : "LIVE"}</div>`
              )
              .join("")}</div>`
          : `<div class="muted-small" style="margin-top:6px">Chưa có lịch sử suy luận ML — hãy thử gọi ${escapeHtml(d.project_code)} ở tab ML Gateway!</div>`;

        return `
          <article class="surface-card db-mod-card">
            <div class="app-card-top">
              <span class="project-tag">${escapeHtml(d.project_code)} · ${escapeHtml(d.db_name)}</span>
              <span class="status-pill ${d.provisioned ? "status-warm" : "status-sleeping"}">
                <span class="dot"></span>${d.provisioned ? "Đã khởi tạo" : "Chưa khởi tạo"}
              </span>
            </div>
            <h3 class="app-title" style="font-size:0.96rem">${escapeHtml(d.display_name)}</h3>
            <div class="muted-small"><strong>Lưu trữ:</strong> ${escapeHtml(d.location || d.mode || "--")}</div>
            <div class="kv-mini-list" style="margin-top:6px">
              <span class="tech-chip">${d.record_count ?? 0} bản ghi ML</span>
              <span class="tech-chip">Tạo: ${escapeHtml(formatDateShort(d.provisioned_at))}</span>
              <span class="tech-chip">Đồng bộ: ${escapeHtml(formatDateShort(d.last_synced_at))}</span>
            </div>
            ${d.error ? `<div class="muted-small" style="color:var(--danger)">${escapeHtml(d.error)}</div>` : recentHtml}
          </article>
        `;
      })
      .join("");
  }

  async function loadMyProjectDbs() {
    const grid = $("myProjectDbsGrid");
    if (!grid) return;
    try {
      const data = await apiJson("/api/project-dbs/mine");
      grid.innerHTML = renderProjectDbCards(data.project_dbs || []);
    } catch (err) {
      grid.innerHTML = `<div class="empty-mini">Không tải được 4 CSDL dự án: ${escapeHtml(err.message)}</div>`;
    }
  }

  function closeUserModal() {
    $("userDetailModal")?.classList.add("hidden");
    document.body.style.overflow = "";
  }

  async function openUserDetailModal(userId) {
    const modal = $("userDetailModal");
    const body = $("userModalBody");
    const title = $("userModalTitle");
    const sub = $("userModalSub");
    if (!modal || !body) return;

    modal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    body.innerHTML = `<div class="empty-mini">Đang tải hồ sơ chi tiết từ PostgreSQL...</div>`;

    try {
      const data = await apiJson(`/api/admin/users/${encodeURIComponent(userId)}/detail`);
      const u = data.user || {};
      if (title) title.textContent = `${u.full_name} (${String(u.role || "user").toUpperCase()})`;
      if (sub) sub.textContent = `${u.email} · ID: ${u.id}`;

      const sessionsHtml = (data.sessions || []).length
        ? (data.sessions || [])
            .map(
              (s) => `
              <div class="session-row">
                <div class="session-info">
                  <div class="session-title">
                    <span>${escapeHtml(s.family_id)} · Rot #${s.rotation_num}</span>
                    <span class="status-pill ${s.active ? "status-warm" : "status-sleeping"}">${s.active ? "Đang mở" : "Đã thu hồi"}</span>
                  </div>
                  <div class="session-sub">IP: ${escapeHtml(s.ip_address)} · ${escapeHtml(s.device_info.slice(0, 75))}</div>
                </div>
              </div>`
            )
            .join("")
        : `<div class="empty-mini">Chưa có phiên thiết bị nào.</div>`;

      const prefsJson = JSON.stringify(data.prefs || {}, null, 2);
      const projectDbsHtml = (data.project_dbs || []).length
        ? `<div class="kv-mini-list">${(data.project_dbs || [])
            .map(
              (pd) =>
                `<span class="tech-chip">${escapeHtml(pd.project_code)} (${escapeHtml(pd.db_name)}): ${
                  pd.provisioned ? `Đã tạo · ${pd.record_count ?? 0} ML` : "Chưa tạo"
                }</span>`
            )
            .join("")}</div>`
        : `<div class="empty-mini">Chưa khởi tạo CSDL dự án nào.</div>`;

      const logsHtml = (data.recent_logs || []).length
        ? (data.recent_logs || [])
            .map(
              (l) =>
                `<div class="trace-line">[${escapeHtml(formatDateShort(l.created_at))}] <strong>${escapeHtml(l.app_id)}</strong> · ${escapeHtml(l.event_type)} · ${l.latency_ms}ms · HTTP ${l.status_code}</div>`
            )
            .join("")
        : `<div class="empty-mini">Chưa có nhật ký hoạt động nào.</div>`;

      body.innerHTML = `
        <div class="user-detail-grid">
          <div class="mini-metric">
            <span class="mini-metric-val">${escapeHtml(u.role || "user")}</span>
            <span class="mini-metric-label">Vai trò (${u.rpm || 30} req/phút)</span>
          </div>
          <div class="mini-metric">
            <span class="mini-metric-val">${u.is_active ? "Hoạt động" : "Đang khóa"}</span>
            <span class="mini-metric-label">Trạng thái tài khoản</span>
          </div>
          <div class="mini-metric">
            <span class="mini-metric-val" style="font-size:0.86rem">${escapeHtml(formatDateShort(u.created_at))}</span>
            <span class="mini-metric-label">Ngày tạo tài khoản</span>
          </div>
          <div class="mini-metric">
            <span class="mini-metric-val" style="font-size:0.86rem">${escapeHtml(formatDateShort(u.last_login_at))}</span>
            <span class="mini-metric-label">Đăng nhập gần nhất</span>
          </div>
        </div>

        <div class="modal-section">
          <h4>CSDL Riêng theo từng Dự án đã khởi tạo (DA1 &rarr; DA4)</h4>
          ${projectDbsHtml}
        </div>

        <div class="modal-section">
          <h4>Đặt lại mật khẩu trực tiếp cho tài khoản này (Admin Support)</h4>
          <form id="adminDirectResetForm" class="inline-actions" style="width:100%">
            <input id="adminDirectNewPwd" type="text" required minlength="8" placeholder="Nhập mật khẩu tạm mới (tối thiểu 8 ký tự)..." style="flex:1;height:36px;padding:0 12px;border-radius:8px;border:1px solid var(--border-strong);background:var(--bg-canvas);color:var(--ink-primary)" />
            <button type="submit" class="btn-primary btn-sm">Cập nhật mật khẩu mới</button>
          </form>
        </div>

        <div class="modal-section">
          <h4>Phiên &amp; Thiết bị đăng nhập gần đây</h4>
          <div class="session-list">${sessionsHtml}</div>
        </div>

        <div class="modal-section">
          <h4>Dữ liệu đồng bộ đa dự án (<code>auth.user_project_prefs</code>)</h4>
          <pre class="code-box" style="max-height:170px">${escapeHtml(prefsJson)}</pre>
        </div>

        <div class="modal-section">
          <h4>Hoạt động gần nhất</h4>
          <div class="trace-lines">${logsHtml}</div>
        </div>
      `;

      $("adminDirectResetForm")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const np = $("adminDirectNewPwd")?.value.trim() || "";
        if (np.length < 8) return;
        try {
          await apiJson(`/api/admin/users/${encodeURIComponent(userId)}/reset-password`, {
            method: "POST",
            body: JSON.stringify({ new_password: np }),
          });
          showToast(`Đã đổi mật khẩu thành công cho ${u.email} và thu hồi mọi phiên cũ!`);
          if ($("adminDirectNewPwd")) $("adminDirectNewPwd").value = "";
        } catch (err) {
          showToast(`Lỗi đổi mật khẩu: ${err.message}`);
        }
      });
    } catch (err) {
      body.innerHTML = `<div class="alert-box alert-error">${escapeHtml(err.message)}</div>`;
    }
  }

  function renderAdminUsersTable() {
    const usersBody = $("adminUsersTbody");
    const countPill = $("adminUserCountPill");
    if (!usersBody) return;

    const q = ($("adminUserSearch")?.value || "").trim().toLowerCase();
    const roleFilter = $("adminUserRoleFilter")?.value || "";

    const filtered = state.adminUsers.filter((u) => {
      if (roleFilter && u.role !== roleFilter) return false;
      if (q) {
        const hay = `${u.full_name} ${u.email} ${u.id}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (countPill) countPill.textContent = `${filtered.length} / ${state.adminUsers.length} tài khoản`;

    if (!filtered.length) {
      usersBody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--ink-muted)">Không tìm thấy tài khoản nào khớp bộ lọc.</td></tr>`;
      return;
    }

    const myId = state.bootstrap?.user?.id || "";

    usersBody.innerHTML = filtered
      .map(
        (u) => `
        <tr>
          <td>
            <strong>${escapeHtml(u.full_name)}</strong>
            <div class="muted-small">${escapeHtml(u.email)}</div>
            <div class="mono-muted" style="font-size:0.68rem">ID: ${escapeHtml(String(u.id).slice(0, 12))}...</div>
          </td>
          <td>
            <select class="select-input" style="height:32px;width:auto" data-role-user="${escapeHtml(u.id)}">
              <option value="user" ${u.role === "user" ? "selected" : ""}>user</option>
              <option value="researcher" ${u.role === "researcher" ? "selected" : ""}>researcher</option>
              <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
            </select>
          </td>
          <td>
            <div class="muted-small">Tạo: <strong>${escapeHtml(formatDateShort(u.created_at))}</strong></div>
            <div class="muted-small">Cuối: ${escapeHtml(formatDateShort(u.last_login_at))}</div>
          </td>
          <td>
            <div class="kv-mini-list">
              <span class="tech-chip">${u.active_sessions ?? 0} phiên</span>
              <span class="tech-chip">${u.total_events ?? 0} lượt</span>
              <span class="tech-chip">${u.synced_apps ?? 0} sync</span>
            </div>
          </td>
          <td>
            <span class="status-pill ${u.is_active ? "status-warm" : "status-sleeping"}">
              <span class="dot"></span>${u.is_active ? "Hoạt động" : "Đang khóa"}
            </span>
          </td>
          <td>
            <div class="inline-actions">
              <button type="button" class="btn-primary btn-sm" data-inspect-user="${escapeHtml(u.id)}">Chi tiết</button>
              <button type="button" class="btn-secondary btn-sm" data-save-user="${escapeHtml(u.id)}" data-active="${u.is_active ? "true" : "false"}">Lưu</button>
              ${
                u.id !== myId
                  ? `<button type="button" class="btn-ghost btn-sm" data-toggle-lock="${escapeHtml(u.id)}" data-next-active="${u.is_active ? "false" : "true"}">${u.is_active ? "Khóa" : "Mở"}</button>
                     <button type="button" class="btn-ghost btn-sm btn-logout" data-delete-user="${escapeHtml(u.id)}" data-del-email="${escapeHtml(u.email)}">Xóa</button>`
                  : ""
              }
            </div>
          </td>
        </tr>
      `
      )
      .join("");

    usersBody.querySelectorAll("[data-inspect-user]").forEach((btn) => {
      btn.addEventListener("click", () => openUserDetailModal(btn.dataset.inspectUser));
    });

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
          showToast("Đã cập nhật phân quyền RBAC!");
          loadAdminOverview();
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    usersBody.querySelectorAll("[data-toggle-lock]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uid = btn.dataset.toggleLock;
        const nextActive = btn.dataset.nextActive === "true";
        const sel = usersBody.querySelector(`[data-role-user="${uid}"]`);
        try {
          await apiJson(`/api/admin/users/${encodeURIComponent(uid)}`, {
            method: "PATCH",
            body: JSON.stringify({ role: sel ? sel.value : "user", is_active: nextActive }),
          });
          showToast(nextActive ? "Đã mở khóa tài khoản!" : "Đã khóa tài khoản & thu hồi toàn bộ phiên.");
          loadAdminOverview();
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    usersBody.querySelectorAll("[data-delete-user]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uid = btn.dataset.deleteUser;
        const email = btn.dataset.delEmail;
        if (!window.confirm(`Bạn chắc chắn muốn xóa vĩnh viễn tài khoản ${email}?`)) return;
        try {
          await apiJson(`/api/admin/users/${encodeURIComponent(uid)}`, { method: "DELETE" });
          showToast(`Đã xóa tài khoản ${email}.`);
          loadAdminOverview();
        } catch (err) {
          showToast(err.message);
        }
      });
    });
  }

  async function loadAdminOverview() {
    const appsBox = $("adminAppsList");
    const logsBody = $("adminLogsTbody");
    const resetsBox = $("adminPendingResetsBox");
    try {
      const data = await apiJson("/api/admin/overview");
      const s = data.summary || {};
      if ($("admUsers")) $("admUsers").textContent = String(s.total_users ?? 0);
      if ($("admSessions")) $("admSessions").textContent = String(s.active_sessions ?? 0);
      if ($("admEvents")) $("admEvents").textContent = String(s.total_events ?? 0);
      if ($("admLatency")) $("admLatency").textContent = `${s.avg_latency_ms ?? 0} ms`;

      if (data.is_admin) {
        state.adminUsers = data.users || [];
        renderAdminUsersTable();

        const resets = data.pending_resets || [];
        if (resetsBox) {
          if (resets.length) {
            resetsBox.classList.remove("hidden");
            resetsBox.innerHTML = `
              <div style="font-weight:700;margin-bottom:6px">Yêu cầu Quên mật khẩu đang chờ xử lý (${resets.length}):</div>
              ${resets
                .map(
                  (r) =>
                    `<div class="muted-small" style="margin:3px 0"><strong>${escapeHtml(r.email)}</strong> (${escapeHtml(r.full_name)}) · Mã OTP 6 số: <code>${escapeHtml(r.code_preview)}</code> · Hết hạn: ${escapeHtml(formatDateShort(r.expires_at))}</div>`
                )
                .join("")}
            `;
          } else {
            resetsBox.classList.add("hidden");
          }
        }
      }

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
                data.is_admin
                  ? `<div class="url-edit-row">
                      <input type="url" class="url-edit-input" data-app-url-input="${escapeHtml(a.app_id)}" value="${escapeHtml(a.base_url)}" placeholder="https://your-service.onrender.com" />
                      <button type="button" class="btn-primary btn-sm" data-save-app-url="${escapeHtml(a.app_id)}">Lưu URL</button>
                    </div>`
                  : ""
              }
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

        appsBox.querySelectorAll("[data-save-app-url]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const appId = btn.dataset.saveAppUrl;
            const inp = appsBox.querySelector(`[data-app-url-input="${appId}"]`);
            const rawUrl = (inp?.value || "").trim().replace(/\/+$/, "");
            if (!/^https?:\/\/.+/i.test(rawUrl)) {
              showToast("URL không hợp lệ! Hãy nhập đầy đủ https://...");
              return;
            }
            const healthUrl = appId === "iris" ? `${rawUrl}/` : `${rawUrl}/health`;
            btn.disabled = true;
            btn.textContent = "Đang lưu...";
            try {
              await apiJson(`/api/admin/apps/${encodeURIComponent(appId)}`, {
                method: "PATCH",
                body: JSON.stringify({ base_url: rawUrl, health_url: healthUrl }),
              });
              // Update Tab 1 project card link immediately in DOM
              const card = document.querySelector(`[data-app-card="${appId}"]`);
              if (card) {
                const urlEl = card.querySelector(".app-url");
                if (urlEl) urlEl.textContent = rawUrl;
                const launchBtn = card.querySelector("[data-launch-app]");
                if (launchBtn) launchBtn.dataset.directUrl = rawUrl;
              }
              showToast(`Đã cập nhật URL mới cho ${appId}: ${rawUrl}`);
              loadAdminOverview();
              triggerPrewakeAll(true);
            } catch (err) {
              showToast(`Không lưu được URL: ${err.message}`);
            } finally {
              btn.disabled = false;
              btn.textContent = "Lưu URL";
            }
          });
        });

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
      showToast("Đã làm mới trạng thái 4 mô-đun ML & 7 mô-đun CSDL.");
    });

    $("provisionMyDbsBtn")?.addEventListener("click", async () => {
      const btn = $("provisionMyDbsBtn");
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Đang khởi tạo 4 CSDL...";
      }
      try {
        const res = await apiJson("/api/project-dbs/provision", {
          method: "POST",
          body: JSON.stringify({
            project_ids: ["iris", "breast-cancer", "air-quality", "moviematch"],
          }),
        });
        const grid = $("myProjectDbsGrid");
        if (grid && Array.isArray(res.project_dbs)) {
          grid.innerHTML = renderProjectDbCards(res.project_dbs);
        } else {
          loadMyProjectDbs();
        }
        const okCount = (res.provisioned || []).filter((p) => p.ok).length;
        showToast(`Đã khởi tạo & đồng bộ thành công ${okCount}/4 CSDL riêng cho tài khoản của bạn!`);
      } catch (err) {
        showToast(`Lỗi khởi tạo CSDL: ${err.message}`);
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.textContent = "Khởi tạo / Đồng bộ đủ 4 CSDL";
        }
      }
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

    $("refreshProjectDbsDirBtn")?.addEventListener("click", () => {
      loadProjectDbsDirectory();
      showToast("Đã làm mới 4 CSDL độc lập & danh sách tài khoản DA1–DA4.");
    });
    $("projDbUserSearch")?.addEventListener("input", renderProjectDbAccountsTable);
    $("projDbProjectFilter")?.addEventListener("change", renderProjectDbAccountsTable);

    $("adminUserSearch")?.addEventListener("input", renderAdminUsersTable);
    $("adminUserRoleFilter")?.addEventListener("change", renderAdminUsersTable);

    $("refreshAdminBtn")?.addEventListener("click", () => {
      loadAdminOverview();
      showToast("Đã làm mới cấu hình 4 Dự án & Telemetry.");
    });

    $("userModalClose")?.addEventListener("click", closeUserModal);
    $("userModalBackdrop")?.addEventListener("click", closeUserModal);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeUserModal();
    });

    triggerPrewakeAll(false);
  }

  function init() {
    applyTheme(state.theme);
    applyMotion(state.motionOn);
    initSakuraCanvas();
    bindInteractivePets();

    $("themeToggleBtn")?.addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });

    $("motionToggleBtn")?.addEventListener("click", () => {
      applyMotion(!state.motionOn);
      showToast(state.motionOn ? "Đã bật nền động hoa anh đào & thú cưng!" : "Đã tạm dừng chuyển động nền.");
    });

    initPortalPage();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
