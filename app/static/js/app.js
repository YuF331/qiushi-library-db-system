/**
 * 求实图书馆 · 高校图书管理系统前端主控制器
 * 设计规范：Apple Liquid Glass & HIG（浅色默认 / 深色双外观 + ECharts 配色联动）
 */

const state = {
  token: localStorage.getItem("lib_token") || "",
  theme: localStorage.getItem("lib_theme") || "light",
  user: null,
  categories: [],
  booksPage: 1,
  borrowsPage: 1,
  usersPage: 1,
  currentReaderLookup: null,
  lastDashboardData: null,
  charts: {},
  modalCloseTimer: null,
  apiCache: new Map(),
  inFlight: new Map(),
};

const CLIENT_CACHE_TTL_MS = 20_000;

function clearClientReadCache() {
  state.apiCache.clear();
  state.lastDashboardData = null;
}

const NAV_ICONS = {
  dashboard: `<svg class="icon-svg" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>`,
  books: `<svg class="icon-svg" viewBox="0 0 24 24"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
  workbench: `<svg class="icon-svg" viewBox="0 0 24 24"><polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/></svg>`,
  borrows: `<svg class="icon-svg" viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
  users: `<svg class="icon-svg" viewBox="0 0 24 24"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
  reminders: `<svg class="icon-svg" viewBox="0 0 24 24"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>`,
  profile: `<svg class="icon-svg" viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
};

const KPI_ICONS = {
  species: `<svg class="icon-svg icon-svg-sm" viewBox="0 0 24 24"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
  copies: `<svg class="icon-svg icon-svg-sm" viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
  avail: `<svg class="icon-svg icon-svg-sm" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>`,
  borrowed: `<svg class="icon-svg icon-svg-sm" viewBox="0 0 24 24"><polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/></svg>`,
  overdue: `<svg class="icon-svg icon-svg-sm" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`,
  readers: `<svg class="icon-svg icon-svg-sm" viewBox="0 0 24 24"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>`,
};

const CHART_THEMES = {
  light: {
    text: "#6e6e73",
    titleText: "#1d1d1f",
    axis: "rgba(0, 0, 0, 0.10)",
    split: "rgba(0, 0, 0, 0.055)",
    tooltipBg: "rgba(255, 255, 255, 0.96)",
    tooltipBorder: "rgba(0, 0, 0, 0.08)",
    tooltipText: "#1d1d1f",
    barPrimary: "#0071e3",
    barSecondary: "#c7c7cc",
    barHotStart: "#0071e3",
    barHotEnd: "#389bff",
    line1: "#0071e3",
    line1Area: "rgba(0, 113, 227, 0.10)",
    line2: "#1c7d36",
    donutBorder: "#ffffff",
    donutLabel: "#3a3a3c",
    donutHoverShadow: "rgba(15, 23, 42, 0.18)",
    donutColors: [
      "#2563eb",
      "#16a34a",
      "#d97706",
      "#7c3aed",
      "#0891b2",
      "#e11d48",
      "#4f46e5",
      "#0d9488",
      "#ea580c",
      "#0284c7",
    ],
  },
  dark: {
    text: "#98989d",
    titleText: "#f5f5f7",
    axis: "rgba(255, 255, 255, 0.12)",
    split: "rgba(255, 255, 255, 0.065)",
    tooltipBg: "rgba(28, 28, 30, 0.96)",
    tooltipBorder: "rgba(255, 255, 255, 0.14)",
    tooltipText: "#f5f5f7",
    barPrimary: "#0a84ff",
    barSecondary: "#48484a",
    barHotStart: "#0a84ff",
    barHotEnd: "#5ac8fa",
    line1: "#0a84ff",
    line1Area: "rgba(10, 132, 255, 0.16)",
    line2: "#32d74b",
    donutBorder: "#1c1c1e",
    donutLabel: "#d1d1d6",
    donutHoverShadow: "rgba(0, 0, 0, 0.52)",
    donutColors: [
      "#0a84ff",
      "#30d158",
      "#ff9f0a",
      "#bf5af2",
      "#5ac8fa",
      "#ff375f",
      "#5e5ce6",
      "#40c8e0",
      "#ff6961",
      "#64d2ff",
    ],
  },
};

const TAB_META = {
  dashboard: { title: "数据统计大屏", subtitle: "图书馆藏、借阅热度、读者排行与逾期态势实时分析", roles: ["SUPER_ADMIN", "ADMIN"], section: "概览" },
  books: { title: "馆藏图书管理", subtitle: "支持书号、书名、ISBN、作者、出版社、分类多条件模糊检索与库存联动", roles: ["SUPER_ADMIN", "ADMIN", "READER"], section: "馆藏与流通" },
  workbench: { title: "借还业务工作台", subtitle: "读者借阅资格校验（8本上限 / 60天借期 / 无逾期）与库存原子事务办理", roles: ["SUPER_ADMIN", "ADMIN"], section: "馆藏与流通" },
  borrows: { title: "借阅记录查询", subtitle: "支持按借书证号、书名、借阅日期与归还状态组合筛选", roles: ["SUPER_ADMIN", "ADMIN", "READER"], section: "馆藏与流通" },
  users: { title: "用户与权限管理", subtitle: "三角色分级权限管理、账号锁定解锁与读者档案维护", roles: ["SUPER_ADMIN", "ADMIN"], section: "系统与账户" },
  reminders: { title: "到期与逾期提醒", subtitle: "基于 APScheduler 定时巡检自动生成即将到期与已逾期提醒", roles: ["SUPER_ADMIN", "ADMIN", "READER"], section: "系统与账户" },
  profile: { title: "个人中心与安全", subtitle: "维护个人基本信息及验证原密码修改登录密码", roles: ["SUPER_ADMIN", "ADMIN", "READER"], section: "系统与账户" },
};

/* ==================== Apple Fluid Physics Helpers (WWDC Designing Fluid Interfaces) ==================== */
function appleProject(initialVelocityPxPerSec, decelerationRate = 0.998) {
  return (initialVelocityPxPerSec / 1000) * decelerationRate / (1 - decelerationRate);
}

function appleRubberband(overshoot, dimension, constant = 0.55) {
  return (overshoot * dimension * constant) / (dimension + constant * Math.abs(overshoot));
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* Sonner-style Interruptible Toast with Hover-Pause & Swipe Velocity Dismiss */
function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.innerHTML = `<span class="toast-dot"></span><span>${escapeHtml(message)}</span>`;
  container.appendChild(el);
  requestAnimationFrame(() => el.setAttribute("data-mounted", "true"));

  let remaining = 3400;
  let timerStart = performance.now();
  let timerId = null;
  let dismissed = false;

  const dismiss = () => {
    if (dismissed) return;
    dismissed = true;
    clearTimeout(timerId);
    el.setAttribute("data-removing", "true");
    setTimeout(() => el.remove(), 240);
  };

  const startTimer = () => {
    timerStart = performance.now();
    timerId = setTimeout(dismiss, remaining);
  };
  const pauseTimer = () => {
    clearTimeout(timerId);
    remaining = Math.max(400, remaining - (performance.now() - timerStart));
  };

  startTimer();
  el.addEventListener("pointerenter", pauseTimer);
  el.addEventListener("pointerleave", () => { if (!dismissed) startTimer(); });

  // Swipe-right to dismiss with velocity check (> 0.11 px/ms) + rubber-band left
  let startX = 0;
  let startTime = 0;
  let dragging = false;
  el.addEventListener("pointerdown", (e) => {
    dragging = true;
    startX = e.clientX;
    startTime = performance.now();
    pauseTimer();
    el.setPointerCapture(e.pointerId);
    el.style.transition = "none";
  });
  el.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const dx = e.clientX - startX;
    const offset = dx < 0 ? appleRubberband(dx, 140, 0.35) : dx;
    el.style.transform = `translate3d(${offset}px, 0, 0)`;
    el.style.opacity = String(Math.max(0.25, 1 - Math.max(0, dx) / 220));
  });
  el.addEventListener("pointerup", (e) => {
    if (!dragging) return;
    dragging = false;
    const dx = e.clientX - startX;
    const elapsed = Math.max(1, performance.now() - startTime);
    const velocity = Math.abs(dx) / elapsed;
    el.style.transition = "";
    if (dx > 72 || (dx > 18 && velocity > 0.11)) {
      el.style.transform = "";
      el.style.opacity = "";
      dismiss();
    } else {
      el.style.transform = "";
      el.style.opacity = "";
      startTimer();
    }
  });
}

/* ==================== Physically Sliding Segmented Control & Sidebar Indicator ==================== */
function syncAllSegmentedControls() {
  document.querySelectorAll(".seg-control").forEach((ctrl) => {
    const thumb = ctrl.querySelector(".seg-thumb");
    const activeBtn = ctrl.querySelector(".seg-btn.active");
    if (!thumb || !activeBtn || ctrl.offsetParent === null) return;
    thumb.style.width = `${activeBtn.offsetWidth}px`;
    thumb.style.transform = `translate3d(${activeBtn.offsetLeft}px, 0, 0)`;
    thumb.classList.add("ready");
  });
}

function moveSidebarIndicator() {
  const indicator = document.getElementById("sidebar-nav-indicator");
  const activeNav = document.querySelector("#sidebar-nav .nav-item.active");
  if (!indicator || !activeNav) return;
  indicator.style.height = `${activeNav.offsetHeight}px`;
  indicator.style.transform = `translate3d(0, ${activeNav.offsetTop}px, 0)`;
  indicator.classList.add("ready");
}

/* ==================== 外观模式切换（浅色默认 / 深色） ==================== */
function initThemeSystem() {
  const valid = ["light", "dark"];
  const initial = valid.includes(state.theme) ? state.theme : "light";
  setTheme(initial, false);
}

function setTheme(themeName, notify = true) {
  const resolved = themeName === "dark" ? "dark" : "light";
  state.theme = resolved;
  document.documentElement.setAttribute("data-theme", resolved);
  localStorage.setItem("lib_theme", resolved);

  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.setTheme === resolved);
    btn.setAttribute("aria-pressed", String(btn.dataset.setTheme === resolved));
  });
  requestAnimationFrame(syncAllSegmentedControls);

  if (state.lastDashboardData && !document.getElementById("tab-dashboard").classList.contains("hidden")) {
    renderCategoryChart(state.lastDashboardData.category_stats);
    renderHotBooksChart(state.lastDashboardData.hot_books);
    renderTrendChart(state.lastDashboardData.monthly_trend);
  }
  if (notify) {
    showToast(`已切换为${resolved === "dark" ? "深色" : "浅色"}外观`);
  }
}

function bindScrollEdgeEffect() {
  const topbar = document.getElementById("app-topbar");
  if (!topbar) return;
  const update = () => topbar.classList.toggle("scrolled", window.scrollY > 8);
  window.addEventListener("scroll", update, { passive: true });
  update();
}

function animateCountUp(el, targetVal) {
  const target = Number(targetVal) || 0;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || target === 0) {
    el.textContent = String(target);
    return;
  }
  const duration = 520;
  const start = performance.now();
  function step(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = String(Math.round(target * eased));
    if (t < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

/* ==================== API 封装（智能客户端短缓存 + 请求去重 + 写后自动失效） ==================== */
async function apiRequest(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const isGet = method === "GET";
  const forceFresh = Boolean(options.fresh);
  const fetchOptions = { ...options };
  delete fetchOptions.fresh;

  const headers = { "Content-Type": "application/json", ...(fetchOptions.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  if (forceFresh) {
    headers["X-Refresh"] = "1";
  }

  const cacheKey = `${state.token ? state.token.slice(-12) : "anon"}::${url}`;
  if (isGet && !forceFresh) {
    const cached = state.apiCache.get(cacheKey);
    if (cached && (Date.now() - cached.ts) < CLIENT_CACHE_TTL_MS) {
      return cached.data;
    }
    const pending = state.inFlight.get(cacheKey);
    if (pending) return pending;
  }

  const runFetch = (async () => {
    const resp = await fetch(url, { ...fetchOptions, headers });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      if (resp.status === 401 && state.token) {
        logout(false);
      }
      throw new Error(data.detail || `请求失败 (${resp.status})`);
    }
    if (isGet) {
      state.apiCache.set(cacheKey, { ts: Date.now(), data });
    } else {
      // 任何写操作成功后立即清空前端只读缓存，确保后续视图与 TiDB 强一致
      clearClientReadCache();
    }
    return data;
  })();

  if (isGet && !forceFresh) {
    state.inFlight.set(cacheKey, runFetch);
    runFetch.finally(() => state.inFlight.delete(cacheKey));
  }
  return runFetch;
}

function fillDemoLogin(username, password) {
  document.getElementById("login-username").value = username;
  document.getElementById("login-password").value = password;
}

async function checkHealth() {
  try {
    const res = await fetch("/api/health").then((r) => r.json());
    const dbText = res.status === "ok"
      ? `${res.database.backend} · ${res.database.database}`
      : `数据库连接异常：${res.error}`;
    document.getElementById("login-db-status").innerHTML = `<span class="db-live-dot"></span><span>引擎状态：${escapeHtml(dbText)}</span>`;
    document.getElementById("sidebar-db-tag").textContent = res.database?.backend?.split(" ")[0] || "DB";
    document.getElementById("topbar-db-text").textContent = dbText;
  } catch {
    document.getElementById("login-db-status").textContent = "无法连接到后端服务";
  }
}

async function initApp() {
  initThemeSystem();
  bindScrollEdgeEffect();
  bindStaticEvents();
  // 非阻塞后台探测数据库状态，绝不拖慢首屏渲染与登录校验
  checkHealth();
  if (state.token) {
    try {
      state.user = await apiRequest("/api/auth/me");
      await enterMainApp();
      return;
    } catch {
      state.token = "";
      localStorage.removeItem("lib_token");
    }
  }
  document.getElementById("login-view").classList.remove("hidden");
  document.getElementById("app-view").classList.add("hidden");
  requestAnimationFrame(syncAllSegmentedControls);
}

function bindStaticEvents() {
  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = document.getElementById("login-error");
    errBox.classList.add("hidden");
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    try {
      const res = await apiRequest("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      state.token = res.access_token;
      state.user = res.user;
      localStorage.setItem("lib_token", state.token);
      showToast(`欢迎回来，${state.user.real_name}（${state.user.role_name}）`);
      await enterMainApp();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("book-search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    state.booksPage = 1;
    loadBooks();
  });

  document.getElementById("borrow-search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    state.borrowsPage = 1;
    loadBorrows();
  });

  document.getElementById("user-search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    state.usersPage = 1;
    loadUsers();
  });

  document.getElementById("reader-lookup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await performReaderLookup(document.getElementById("wb-card-no").value.trim());
  });

  document.getElementById("borrow-submit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.currentReaderLookup) return;
    const bookId = Number(document.getElementById("wb-book-select").value);
    const remark = document.getElementById("wb-borrow-remark").value.trim();
    try {
      const res = await apiRequest("/api/borrows", {
        method: "POST",
        body: JSON.stringify({
          card_no: state.currentReaderLookup.reader.card_no,
          book_id: bookId,
          remark,
        }),
      });
      showToast(res.message);
      document.getElementById("wb-borrow-remark").value = "";
      await performReaderLookup(state.currentReaderLookup.reader.card_no);
      await loadWorkbenchBooks();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      state.user = await apiRequest("/api/auth/profile", {
        method: "PUT",
        body: JSON.stringify({
          real_name: document.getElementById("pf-real-name").value.trim(),
          gender: document.getElementById("pf-gender").value,
          phone: document.getElementById("pf-phone").value.trim(),
          email: document.getElementById("pf-email").value.trim(),
          department: document.getElementById("pf-dept").value.trim(),
        }),
      });
      renderUserHeader();
      showToast("个人基本信息已更新");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const old_password = document.getElementById("pw-old").value;
    const new_password = document.getElementById("pw-new").value;
    const confirm = document.getElementById("pw-confirm").value;
    if (new_password !== confirm) {
      showToast("两次输入的新密码不一致", "error");
      return;
    }
    try {
      const res = await apiRequest("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ old_password, new_password }),
      });
      showToast(res.message);
      e.target.reset();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

async function enterMainApp() {
  document.getElementById("login-view").classList.add("hidden");
  document.getElementById("app-view").classList.remove("hidden");

  renderUserHeader();
  applyRoleVisibility();
  buildSidebarNav();

  const defaultTab = isAdmin() ? "dashboard" : "books";
  // 并发拉取分类、未读提醒与默认工作区数据，消除串行请求瀑布
  await Promise.all([
    loadCategories(),
    refreshUnreadReminders(),
    switchTab(defaultTab),
  ]);
  // 登录后静默预热其余高频页面数据，实现左侧菜单零延迟秒切
  prefetchCommonViews();
}

function prefetchCommonViews() {
  const urls = isAdmin()
    ? [
        "/api/books?page=1&page_size=10",
        "/api/books?only_available=true&page=1&page_size=100",
        "/api/borrows?page=1&page_size=12",
        "/api/users?page=1&page_size=12",
        "/api/reminders",
      ]
    : [
        "/api/borrows?page=1&page_size=12",
        "/api/reminders",
      ];
  urls.forEach((u) => {
    apiRequest(u).catch(() => {});
  });
}

function isAdmin() {
  return state.user && (state.user.role_code === "SUPER_ADMIN" || state.user.role_code === "ADMIN");
}

function isSuperAdmin() {
  return state.user && state.user.role_code === "SUPER_ADMIN";
}

function renderUserHeader() {
  document.getElementById("sidebar-user-name").textContent = state.user.real_name;
  document.getElementById("sidebar-user-role").textContent =
    state.user.role_name + (state.user.card_no ? ` · ${state.user.card_no}` : "");
  document.getElementById("sidebar-avatar").textContent = state.user.real_name.slice(0, 1).toUpperCase();
}

function applyRoleVisibility() {
  document.querySelectorAll(".admin-only").forEach((el) => {
    el.classList.toggle("hidden", !isAdmin());
  });
  document.querySelectorAll(".super-only").forEach((el) => {
    el.classList.toggle("hidden", !isSuperAdmin());
  });
}

function buildSidebarNav() {
  const nav = document.getElementById("sidebar-nav");
  const indicator = document.getElementById("sidebar-nav-indicator");
  nav.innerHTML = "";
  if (indicator) nav.appendChild(indicator);

  let currentSection = "";
  Object.entries(TAB_META).forEach(([key, meta]) => {
    if (!meta.roles.includes(state.user.role_code)) return;
    if (meta.section && meta.section !== currentSection) {
      currentSection = meta.section;
      const heading = document.createElement("div");
      heading.className = "nav-section-label";
      heading.textContent = meta.section;
      nav.appendChild(heading);
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "nav-item";
    btn.dataset.tab = key;
    btn.innerHTML = `${NAV_ICONS[key] || ""}<span>${meta.title}</span>`;
    btn.addEventListener("click", () => switchTab(key));
    nav.appendChild(btn);
  });
}

async function switchTab(tabKey) {
  const meta = TAB_META[tabKey];
  if (!meta || !meta.roles.includes(state.user.role_code)) return;

  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.tab === tabKey);
  });
  document.querySelectorAll(".tab-panel").forEach((el) => el.classList.add("hidden"));
  const panel = document.getElementById(`tab-${tabKey}`);
  panel.classList.add("tab-entering");
  panel.classList.remove("hidden");
  requestAnimationFrame(() => {
    panel.classList.remove("tab-entering");
    moveSidebarIndicator();
    syncAllSegmentedControls();
  });

  document.getElementById("page-title").textContent = meta.title;
  document.getElementById("page-subtitle").textContent = meta.subtitle;

  if (tabKey === "dashboard") await loadDashboard();
  else if (tabKey === "books") await loadBooks();
  else if (tabKey === "workbench") await loadWorkbenchBooks();
  else if (tabKey === "borrows") await loadBorrows();
  else if (tabKey === "users") await loadUsers();
  else if (tabKey === "reminders") await loadReminders();
  else if (tabKey === "profile") fillProfileForm();
}

function logout(notify = true) {
  state.token = "";
  state.user = null;
  state.booksPage = 1;
  state.borrowsPage = 1;
  state.usersPage = 1;
  state.currentReaderLookup = null;
  clearClientReadCache();
  state.inFlight.clear();
  localStorage.removeItem("lib_token");
  ["book-search-form", "borrow-search-form", "user-search-form"].forEach((id) => {
    const f = document.getElementById(id);
    if (f) f.reset();
  });
  document.getElementById("app-view").classList.add("hidden");
  document.getElementById("login-view").classList.remove("hidden");
  requestAnimationFrame(syncAllSegmentedControls);
  if (notify) showToast("已安全退出登录");
}

// ==================== 分类 ====================
async function loadCategories() {
  state.categories = await apiRequest("/api/categories");
  const select = document.getElementById("q-book-category");
  select.innerHTML = `<option value="">全部分类</option>` + state.categories
    .map((c) => `<option value="${c.category_id}">${escapeHtml(c.category_code)} · ${escapeHtml(c.category_name)}</option>`)
    .join("");
}

function renderDashboardData(data, animate = true) {
  const ov = data.overview;
  const kpiDefs = [
    { label: "馆藏图书种类", value: ov.book_species_count, cls: "", icon: KPI_ICONS.species },
    { label: "馆藏总册数", value: ov.total_copies, cls: "", icon: KPI_ICONS.copies },
    { label: "当前可借册数", value: ov.available_copies, cls: "success", icon: KPI_ICONS.avail },
    { label: "当前在借册数", value: ov.borrowed_copies, cls: "accent", icon: KPI_ICONS.borrowed },
    { label: "逾期未还记录", value: ov.overdue_unreturned_count, cls: "danger", icon: KPI_ICONS.overdue },
    { label: "注册读者人数", value: ov.total_readers, cls: "", icon: KPI_ICONS.readers },
  ];
  const kpiGrid = document.getElementById("kpi-grid");
  kpiGrid.innerHTML = kpiDefs
    .map((k, i) => `
      <div class="kpi-cell ${k.cls}">
        <div class="kpi-top">
          <span class="kpi-label">${k.label}</span>
          <span class="kpi-icon">${k.icon}</span>
        </div>
        <div class="kpi-value" id="kpi-val-${i}">${animate ? 0 : k.value}</div>
      </div>`)
    .join("");

  if (animate) {
    kpiDefs.forEach((k, i) => animateCountUp(document.getElementById(`kpi-val-${i}`), k.value));
  }

  renderCategoryChart(data.category_stats);
  renderHotBooksChart(data.hot_books);
  renderTrendChart(data.monthly_trend);

  document.getElementById("stats-reader-rank-body").innerHTML = data.reader_rankings
    .map((r) => `
      <tr>
        <td class="mono">#${r.rank}</td>
        <td class="mono">${escapeHtml(r.card_no)}</td>
        <td><strong>${escapeHtml(r.real_name)}</strong></td>
        <td>${escapeHtml(r.department)}</td>
        <td class="mono"><strong>${r.total_borrow_count}</strong></td>
        <td class="mono">${r.active_borrow_count}</td>
        <td>${r.overdue_count > 0 ? `<span class="badge badge-red">${r.overdue_count} 本逾期</span>` : `<span class="badge badge-green">良好</span>`}</td>
      </tr>`)
    .join("");

  document.getElementById("stats-overdue-body").innerHTML = data.overdue_details.length
    ? data.overdue_details.map((o) => `
        <tr>
          <td class="mono">${escapeHtml(o.card_no)}</td>
          <td><strong>${escapeHtml(o.reader_name)}</strong></td>
          <td class="mono">${escapeHtml(o.phone || "-")}</td>
          <td>《${escapeHtml(o.book_title)}》</td>
          <td class="mono">${escapeHtml(o.due_date)}</td>
          <td><span class="badge badge-red">逾期 ${o.overdue_days} 天</span></td>
        </tr>`).join("")
    : `<tr><td colspan="6" class="empty-hint">当前无逾期未还记录</td></tr>`;
}

// ==================== 1. 统计大屏 ====================
async function loadDashboard(forceFresh = false) {
  const hadCache = Boolean(state.lastDashboardData);
  if (hadCache && !forceFresh) {
    renderDashboardData(state.lastDashboardData, false);
  }
  try {
    const data = await apiRequest("/api/stats/dashboard", { fresh: forceFresh });
    state.lastDashboardData = data;
    renderDashboardData(data, !hadCache);
    if (forceFresh) showToast("统计数据已实时刷新");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function getOrInitChart(id) {
  if (typeof echarts === "undefined") return null;
  const el = document.getElementById(id);
  if (!el) return null;
  const existing = state.charts[id];
  if (existing && !existing.isDisposed()) {
    existing.resize();
    return existing;
  }
  const instance = echarts.init(el);
  state.charts[id] = instance;
  return instance;
}

function chartPalette() {
  return CHART_THEMES[state.theme] || CHART_THEMES.light;
}

function renderCategoryChart(rows) {
  const chart = getOrInitChart("chart-category");
  if (!chart) return;
  const t = chartPalette();
  chart.setOption({
    tooltip: {
      trigger: "axis",
      backgroundColor: t.tooltipBg,
      borderColor: t.tooltipBorder,
      textStyle: { color: t.tooltipText },
    },
    legend: { bottom: 0, textStyle: { color: t.text } },
    grid: { left: 56, right: 18, top: 18, bottom: 52, containLabel: true },
    xAxis: {
      type: "category",
      data: rows.map((r) => r.category_name),
      axisLine: { lineStyle: { color: t.axis } },
      axisLabel: { rotate: 22, interval: 0, fontSize: 11, color: t.text, margin: 10 },
    },
    yAxis: {
      type: "value",
      axisLabel: { color: t.text },
      splitLine: { lineStyle: { color: t.split } },
    },
    series: [
      { name: "可借册数", type: "bar", stack: "copies", barMaxWidth: 32, data: rows.map((r) => r.available_copies), itemStyle: { color: t.barPrimary, borderRadius: [0, 0, 3, 3] } },
      { name: "在借册数", type: "bar", stack: "copies", barMaxWidth: 32, data: rows.map((r) => r.borrowed_copies), itemStyle: { color: t.barSecondary, borderRadius: [5, 5, 0, 0] } },
    ],
  });
}

function shortenBookTitle(title, maxLen = 8) {
  const clean = String(title || "").replace(/（.*?）|\(.*?\)/g, "").trim() || String(title || "");
  return clean.length > maxLen ? `${clean.slice(0, maxLen)}…` : clean;
}

function renderHotBooksChart(rows) {
  const chart = getOrInitChart("chart-hot-books");
  if (!chart) return;
  const t = chartPalette();
  const summaryEl = document.getElementById("hot-books-summary");

  if (!rows || !rows.length) {
    if (summaryEl) summaryEl.textContent = "暂无图书借阅排行数据";
    chart.clear();
    return;
  }

  const totalBorrows = rows.reduce((acc, r) => acc + Number(r.borrow_times || 0), 0) || 1;
  const topBook = rows[0];
  const topPct = Math.round((Number(topBook.borrow_times || 0) / totalBorrows) * 100);
  if (summaryEl) {
    summaryEl.textContent = `《${shortenBookTitle(topBook.title, 12)}》最热门，${topBook.borrow_times} 次，占 Top ${rows.length} 的 ${topPct}%`;
  }

  const seriesData = rows.map((r, idx) => {
    const shortTitle = shortenBookTitle(r.title, 8);
    const val = Number(r.borrow_times || 0);
    const pct = ((val / totalBorrows) * 100).toFixed(1);
    return {
      name: shortTitle,
      value: val,
      rank: idx + 1,
      pct,
      raw: r,
      itemStyle: {
        color: t.donutColors[idx % t.donutColors.length],
      },
    };
  });

  const makeCenterTitle = (mainText, subText, accentColor = t.titleText) => ({
    text: mainText,
    subtext: subText,
    left: "center",
    top: "38%",
    itemGap: 4,
    textStyle: {
      fontSize: 19,
      fontWeight: 700,
      color: accentColor,
      fontFamily: "var(--font-sans, -apple-system, BlinkMacSystemFont, sans-serif)",
    },
    subtextStyle: {
      fontSize: 11,
      fontWeight: 500,
      color: t.text,
      lineHeight: 15,
    },
  });

  chart.setOption(
    {
      color: t.donutColors,
      animation: true,
      animationDuration: 520,
      animationEasing: "cubicOut",
      animationDurationUpdate: 280,
      animationEasingUpdate: "cubicOut",
      title: makeCenterTitle(`${totalBorrows} 次`, `Top ${rows.length} 累计借阅`),
      tooltip: {
        trigger: "item",
        appendToBody: true,
        confine: false,
        position: (point, _params, _dom, _rect, size) => {
          const [px, py] = point;
          const [boxW, boxH] = size.contentSize;
          const [viewW, viewH] = size.viewSize;
          const rect = chart.getDom().getBoundingClientRect();
          const cx = viewW * 0.5;
          const outerR = (Math.min(viewW, viewH) * 0.63) / 2;
          const gap = 16;
          // 锚定在圆环外侧（优先鼠标同侧；若右侧贴近视口边缘，直接停靠在圆环整圆左侧），永不遮挡圆环与中央读数
          const rightX = cx + outerR + gap;
          const leftX = cx - outerR - gap - boxW;
          const canPlaceRight = rect.left + rightX + boxW <= window.innerWidth - 12;
          const canPlaceLeft = rect.left + leftX >= 12;
          let x;
          if (px >= cx && canPlaceRight) {
            x = rightX;
          } else if (canPlaceLeft) {
            x = leftX;
          } else if (canPlaceRight) {
            x = rightX;
          } else {
            x = Math.max(12 - rect.left, Math.min(px - boxW / 2, window.innerWidth - 12 - rect.left - boxW));
          }
          let y = py - boxH / 2;
          if (rect.top + y < 12) y = 12 - rect.top;
          if (rect.top + y + boxH > window.innerHeight - 12) {
            y = window.innerHeight - 12 - rect.top - boxH;
          }
          return [x, Math.min(y, viewH - 12)];
        },
        backgroundColor: t.tooltipBg,
        borderColor: t.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: t.tooltipText, fontSize: 12.5 },
        extraCssText:
          "z-index: 9999; border-radius: 12px; backdrop-filter: saturate(180%) blur(16px); -webkit-backdrop-filter: saturate(180%) blur(16px); box-shadow: 0 12px 32px rgba(0,0,0,0.16); padding: 10px 14px;",
        formatter: (params) => {
          const d = params.data;
          if (!d || !d.raw) return "";
          const b = d.raw;
          const dot = `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${params.color};margin-right:6px;vertical-align:middle;"></span>`;
          return `
            <div style="min-width:196px;line-height:1.55;">
              <div style="font-weight:600;margin-bottom:6px;color:${t.titleText};">
                ${dot}Top #${d.rank} · ${escapeHtml(b.title)}
              </div>
              <div style="display:flex;justify-content:space-between;gap:14px;">
                <span style="color:${t.text};">累计借阅</span>
                <strong style="font-variant-numeric:tabular-nums;">${d.value} 次（${d.pct}%）</strong>
              </div>
              <div style="display:flex;justify-content:space-between;gap:14px;">
                <span style="color:${t.text};">作者</span>
                <span>${escapeHtml(b.author || "-")}</span>
              </div>
              <div style="display:flex;justify-content:space-between;gap:14px;">
                <span style="color:${t.text};">图书分类</span>
                <span>${escapeHtml(b.category_name || "-")}</span>
              </div>
              <div style="display:flex;justify-content:space-between;gap:14px;">
                <span style="color:${t.text};">可借 / 馆藏</span>
                <span style="font-variant-numeric:tabular-nums;">${b.available_stock} / ${b.total_stock} 册</span>
              </div>
              <div style="display:flex;justify-content:space-between;gap:14px;">
                <span style="color:${t.text};">馆藏书号</span>
                <span style="font-family:ui-monospace,Consolas,monospace;font-size:11.5px;">${escapeHtml(b.book_code || "-")}</span>
              </div>
            </div>
          `;
        },
      },
      legend: {
        type: "scroll",
        bottom: 2,
        left: 8,
        right: 8,
        icon: "circle",
        itemWidth: 8,
        itemHeight: 8,
        itemGap: 10,
        pageButtonGap: 10,
        pageIconSize: 10,
        pageIconColor: t.titleText,
        pageIconInactiveColor: t.axis,
        pageTextStyle: { color: t.text, fontSize: 11 },
        textStyle: { color: t.text, fontSize: 11.5 },
        formatter: (name) => (name.length > 6 ? `${name.slice(0, 6)}…` : name),
        data: seriesData.map((d) => d.name),
      },
      series: [
        {
          name: "热门图书借阅排行",
          type: "pie",
          radius: ["40%", "63%"],
          center: ["50%", "45%"],
          startAngle: 90,
          avoidLabelOverlap: true,
          stillShowZeroSum: false,
          itemStyle: {
            borderColor: t.donutBorder,
            borderWidth: 2.5,
            borderRadius: 4,
          },
          label: {
            show: true,
            alignTo: "none",
            distanceToLabelLine: 4,
            formatter: (p) => `{name|${p.name}}\n{val|${p.value} 次}`,
            rich: {
              name: {
                color: t.donutLabel,
                fontSize: 11.5,
                fontWeight: 500,
                lineHeight: 16,
              },
              val: {
                color: t.text,
                fontSize: 11,
                fontWeight: 500,
                lineHeight: 15,
              },
            },
          },
          labelLine: {
            show: true,
            length: 8,
            length2: 10,
            smooth: 0.14,
            lineStyle: { width: 1.25 },
          },
          labelLayout: {
            hideOverlap: true,
          },
          emphasis: {
            scale: true,
            scaleSize: 9,
            focus: "self",
            itemStyle: {
              shadowBlur: 18,
              shadowOffsetX: 0,
              shadowOffsetY: 6,
              shadowColor: t.donutHoverShadow,
            },
            label: {
              show: true,
              rich: {
                name: {
                  color: t.titleText,
                  fontSize: 12,
                  fontWeight: 700,
                  lineHeight: 16,
                },
                val: {
                  color: t.titleText,
                  fontSize: 11.5,
                  fontWeight: 600,
                  lineHeight: 15,
                },
              },
            },
            labelLine: {
              lineStyle: { width: 2 },
            },
          },
          blur: {
            itemStyle: { opacity: 0.36 },
            label: { opacity: 0.35 },
            labelLine: { opacity: 0.25 },
          },
          data: seriesData,
        },
      ],
    },
    true
  );

  chart.off("mouseover");
  chart.off("globalout");
  chart.on("mouseover", (params) => {
    if (params.componentType !== "series" || !params.data) return;
    const d = params.data;
    chart.setOption({
      title: makeCenterTitle(`${d.value} 次`, `#${d.rank} · 占 ${d.pct}%`, params.color || t.titleText),
    });
  });
  chart.on("globalout", () => {
    chart.setOption({
      title: makeCenterTitle(`${totalBorrows} 次`, `Top ${rows.length} 累计借阅`),
    });
  });
}

function renderTrendChart(rows) {
  const chart = getOrInitChart("chart-trend");
  if (!chart) return;
  const t = chartPalette();
  chart.setOption({
    tooltip: {
      trigger: "axis",
      backgroundColor: t.tooltipBg,
      borderColor: t.tooltipBorder,
      textStyle: { color: t.tooltipText },
    },
    legend: { bottom: 0, textStyle: { color: t.text } },
    grid: { left: 46, right: 26, top: 20, bottom: 44 },
    xAxis: {
      type: "category",
      data: rows.map((r) => r.borrow_month),
      axisLine: { lineStyle: { color: t.axis } },
      axisLabel: { color: t.text },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      axisLabel: { color: t.text },
      splitLine: { lineStyle: { color: t.split } },
    },
    series: [
      { name: "当月借出笔数", type: "line", smooth: true, symbolSize: 7, data: rows.map((r) => r.borrow_count), itemStyle: { color: t.line1 }, areaStyle: { color: t.line1Area } },
      { name: "其中已归还", type: "line", smooth: true, symbolSize: 7, data: rows.map((r) => r.returned_count), itemStyle: { color: t.line2 } },
    ],
  });
}

window.addEventListener("resize", () => {
  Object.values(state.charts).forEach((c) => c && c.resize());
  syncAllSegmentedControls();
  moveSidebarIndicator();
});

async function triggerOverdueScan() {
  try {
    const res = await apiRequest("/api/scheduler/scan-overdue", { method: "POST" });
    showToast(res.message);
    await refreshUnreadReminders();
    if (!document.getElementById("tab-dashboard").classList.contains("hidden")) await loadDashboard();
    if (!document.getElementById("tab-reminders").classList.contains("hidden")) await loadReminders();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==================== 2. 图书管理 ====================
async function loadBooks() {
  const params = new URLSearchParams({ page: String(state.booksPage), page_size: "10" });
  const fields = [
    ["book_code", "q-book-code"],
    ["title", "q-book-title"],
    ["isbn", "q-book-isbn"],
    ["author", "q-book-author"],
    ["publisher", "q-book-publisher"],
    ["category_id", "q-book-category"],
  ];
  fields.forEach(([param, id]) => {
    const val = document.getElementById(id).value.trim();
    if (val) params.set(param, val);
  });
  if (document.getElementById("q-book-avail").checked) params.set("only_available", "true");

  const data = await apiRequest(`/api/books?${params.toString()}`);
  const tbody = document.getElementById("books-table-body");
  tbody.innerHTML = data.items.length
    ? data.items.map((b) => `
        <tr>
          <td class="mono">${escapeHtml(b.book_code)}</td>
          <td>
            <strong>${escapeHtml(b.title)}</strong>
            <div class="muted-text">${escapeHtml((b.description || "").slice(0, 42))}${b.description && b.description.length > 42 ? "…" : ""}</div>
          </td>
          <td class="mono">${escapeHtml(b.isbn)}</td>
          <td>${escapeHtml(b.author)}<div class="muted-text">${escapeHtml(b.publisher)} · ${escapeHtml(b.publish_date)}</div></td>
          <td><span class="badge badge-slate">${escapeHtml(b.category_name)}</span></td>
          <td class="mono">¥${Number(b.price).toFixed(2)}</td>
          <td>
            <span class="badge ${b.available_stock > 0 ? "badge-green" : "badge-red"}">
              ${b.available_stock} / ${b.total_stock}
            </span>
          </td>
          <td>${escapeHtml(b.location || "-")}</td>
          ${isAdmin() ? `
            <td>
              <div class="btn-group">
                <button type="button" class="btn btn-outline btn-sm" onclick="openRestockModal(${b.book_id}, '${escapeHtml(b.title)}')">入库</button>
                <button type="button" class="btn btn-outline btn-sm" onclick="openEditBookModal(${b.book_id})">编辑</button>
                <button type="button" class="btn btn-danger btn-sm" onclick="handleDeleteBook(${b.book_id}, '${escapeHtml(b.title)}')">删除</button>
              </div>
            </td>` : ""}
        </tr>`).join("")
    : `<tr><td colspan="9" class="empty-hint">未检索到符合条件的图书，可点击“重置”恢复全部馆藏</td></tr>`;

  renderPagination("books-pagination", data.total, data.page, data.page_size, (p) => {
    state.booksPage = p;
    loadBooks();
  });
}

function resetBookSearch() {
  document.getElementById("book-search-form").reset();
  state.booksPage = 1;
  loadBooks();
}

function openBookModal(existing = null) {
  const isEdit = Boolean(existing);
  const catOptions = state.categories
    .map((c) => `<option value="${c.category_id}" ${existing && existing.category_id === c.category_id ? "selected" : ""}>${escapeHtml(c.category_code)} · ${escapeHtml(c.category_name)}</option>`)
    .join("");

  openModal(isEdit ? "编辑图书信息" : "新书采购入库", `
    <form id="modal-book-form" class="stack-form">
      <div class="form-row">
        <div class="form-group"><label>书号 *</label><input name="book_code" required value="${escapeHtml(existing?.book_code || "")}" placeholder="如 BK-TP-010" /></div>
        <div class="form-group"><label>ISBN *</label><input name="isbn" required value="${escapeHtml(existing?.isbn || "")}" placeholder="如 978-7-111-00000-0" /></div>
      </div>
      <div class="form-group"><label>书名 *</label><input name="title" required value="${escapeHtml(existing?.title || "")}" /></div>
      <div class="form-row">
        <div class="form-group"><label>作者 *</label><input name="author" required value="${escapeHtml(existing?.author || "")}" /></div>
        <div class="form-group"><label>出版社 *</label><input name="publisher" required value="${escapeHtml(existing?.publisher || "")}" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>出版日期 *</label><input type="date" name="publish_date" required value="${escapeHtml(existing?.publish_date || "2026-01-01")}" /></div>
        <div class="form-group"><label>图书分类 *</label><select name="category_id" required>${catOptions}</select></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>定价（元）*</label><input type="number" step="0.01" min="0" name="price" required value="${existing?.price ?? 68.0}" /></div>
        <div class="form-group"><label>馆藏总册数 *</label><input type="number" min="0" name="total_stock" required value="${existing?.total_stock ?? 5}" /></div>
      </div>
      <div class="form-group"><label>馆藏架位</label><input name="location" value="${escapeHtml(existing?.location || "")}" placeholder="如 三楼计算机区 A-08" /></div>
      <div class="form-group"><label>内容简介</label><textarea name="description" rows="2">${escapeHtml(existing?.description || "")}</textarea></div>
      <div class="btn-group" style="justify-content:flex-end;">
        <button type="button" class="btn btn-outline" onclick="closeModal()">取消</button>
        <button type="submit" class="btn btn-primary">${isEdit ? "保存修改" : "确认入库"}</button>
      </div>
    </form>
  `);

  document.getElementById("modal-book-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      book_code: fd.get("book_code"),
      title: fd.get("title"),
      isbn: fd.get("isbn"),
      author: fd.get("author"),
      publisher: fd.get("publisher"),
      publish_date: fd.get("publish_date"),
      category_id: Number(fd.get("category_id")),
      price: Number(fd.get("price")),
      total_stock: Number(fd.get("total_stock")),
      location: fd.get("location"),
      description: fd.get("description"),
    };
    try {
      if (isEdit) {
        await apiRequest(`/api/books/${existing.book_id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("图书信息修改成功");
      } else {
        await apiRequest("/api/books", { method: "POST", body: JSON.stringify(payload) });
        showToast("新书入库成功，已自动记录库存审计日志");
      }
      closeModal();
      await loadBooks();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

async function openEditBookModal(bookId) {
  const book = await apiRequest(`/api/books/${bookId}`);
  openBookModal(book);
}

function openRestockModal(bookId, title) {
  openModal(`追加采购入库 · 《${title}》`, `
    <form id="modal-restock-form" class="stack-form">
      <div class="form-group"><label>新增入库册数</label><input type="number" name="quantity" min="1" max="500" value="3" required /></div>
      <div class="form-group"><label>入库备注</label><input name="note" placeholder="如：2026秋季批次补货" /></div>
      <div class="btn-group" style="justify-content:flex-end;">
        <button type="button" class="btn btn-outline" onclick="closeModal()">取消</button>
        <button type="submit" class="btn btn-primary">确认入库</button>
      </div>
    </form>
  `);
  document.getElementById("modal-restock-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await apiRequest(`/api/books/${bookId}/restock`, {
        method: "POST",
        body: JSON.stringify({ quantity: Number(fd.get("quantity")), note: fd.get("note") }),
      });
      showToast("追加入库成功，可借库存与审计流水已同步更新");
      closeModal();
      await loadBooks();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

async function handleDeleteBook(bookId, title) {
  if (!confirm(`确定要删除图书《${title}》吗？\n系统将自动检查是否存在未归还记录。`)) return;
  try {
    const res = await apiRequest(`/api/books/${bookId}`, { method: "DELETE" });
    showToast(res.message);
    await loadBooks();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openInventoryLogsModal() {
  const logs = await apiRequest("/api/inventory-logs?limit=30");
  const rows = logs.map((l) => `
    <tr>
      <td class="mono">${escapeHtml(l.book_code)}</td>
      <td>${escapeHtml(l.title)}</td>
      <td><span class="badge ${l.change_delta > 0 ? "badge-green" : "badge-amber"}">${escapeHtml(l.change_type)} (${l.change_delta > 0 ? "+" : ""}${l.change_delta})</span></td>
      <td class="mono">${l.before_stock} → ${l.after_stock}</td>
      <td>${escapeHtml(l.note)}</td>
    </tr>`).join("");
  openModal("库存变更审计流水（原子事务联动记录）", `
    <div class="table-wrap">
      <table>
        <thead><tr><th>书号</th><th>书名</th><th>变更类型</th><th>可借库存变化</th><th>说明</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="5" class="empty-hint">暂无日志</td></tr>`}</tbody>
      </table>
    </div>
  `);
}

// ==================== 3. 借还办理工作台 ====================
async function loadWorkbenchBooks() {
  const data = await apiRequest("/api/books?only_available=true&page=1&page_size=100");
  const sel = document.getElementById("wb-book-select");
  sel.innerHTML = data.items
    .map((b) => `<option value="${b.book_id}">[${escapeHtml(b.book_code)}] ${escapeHtml(b.title)}（余 ${b.available_stock} 册）</option>`)
    .join("");
}

function quickLookup(cardNo) {
  document.getElementById("wb-card-no").value = cardNo;
  performReaderLookup(cardNo);
}

function switchWorkbenchMode(mode) {
  document.getElementById("subtab-btn-borrow").classList.toggle("active", mode === "borrow");
  document.getElementById("subtab-btn-return").classList.toggle("active", mode === "return");
  document.getElementById("wb-mode-borrow").classList.toggle("hidden", mode !== "borrow");
  document.getElementById("wb-mode-return").classList.toggle("hidden", mode !== "return");
  requestAnimationFrame(syncAllSegmentedControls);
}

async function performReaderLookup(cardNo) {
  if (!cardNo) return;
  try {
    const res = await apiRequest(`/api/borrows/reader-lookup?card_no=${encodeURIComponent(cardNo)}`);
    state.currentReaderLookup = res;
    const r = res.reader;
    const panel = document.getElementById("wb-reader-panel");
    panel.classList.remove("hidden");
    panel.innerHTML = `
      <div><strong>${escapeHtml(r.real_name)}</strong> <span class="mono">(${escapeHtml(r.card_no)})</span> · ${escapeHtml(r.department || "未填写院系")}</div>
      <div class="muted-text" style="margin-top:4px;">电话：${escapeHtml(r.phone || "-")} | 当前在借：<strong>${res.active_borrow_count} / ${res.max_borrow_count}</strong> 本 | 逾期未还：<strong>${res.overdue_count}</strong> 本</div>
      <div class="eligibility-banner ${res.eligible ? "ok" : "fail"}">
        ${res.eligible
          ? `借阅资格校验通过（还可借阅 ${res.remaining_quota} 本，单本借期 60 天）`
          : `暂不可借阅：${res.ineligible_reasons.join("；")}`}
      </div>
    `;
    document.getElementById("wb-borrow-btn").disabled = !res.eligible;

    const emptyBox = document.getElementById("wb-return-empty");
    const listBox = document.getElementById("wb-return-list");
    if (res.unreturned_books.length === 0) {
      emptyBox.textContent = res.return_hint || "该读者无待归还图书";
      emptyBox.classList.remove("hidden");
      listBox.innerHTML = "";
    } else {
      emptyBox.classList.add("hidden");
      listBox.innerHTML = res.unreturned_books.map((item) => `
        <div class="return-item">
          <div>
            <strong>《${escapeHtml(item.title)}》</strong> <span class="mono">(${escapeHtml(item.book_code)})</span>
            <div class="muted-text">借阅：${escapeHtml(item.borrow_date)} | 应还：${escapeHtml(item.due_date)}
              ${item.status === "OVERDUE" ? `<span class="badge badge-red">已逾期 ${item.overdue_days} 天</span>` : `<span class="badge badge-amber">未归还</span>`}
            </div>
          </div>
          <button type="button" class="btn btn-accent btn-sm" onclick="handleReturnBook(${item.record_id})">办理归还</button>
        </div>`).join("");
    }
  } catch (err) {
    state.currentReaderLookup = null;
    document.getElementById("wb-reader-panel").classList.add("hidden");
    document.getElementById("wb-borrow-btn").disabled = true;
    showToast(err.message, "error");
  }
}

async function handleReturnBook(recordId) {
  try {
    const res = await apiRequest(`/api/borrows/${recordId}/return`, { method: "POST" });
    showToast(res.message);
    if (state.currentReaderLookup) {
      await performReaderLookup(state.currentReaderLookup.reader.card_no);
    }
    await loadWorkbenchBooks();
    await refreshUnreadReminders();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==================== 4. 借阅记录查询 ====================
async function loadBorrows() {
  const params = new URLSearchParams({ page: String(state.borrowsPage), page_size: "12" });
  const map = [
    ["card_no", "q-br-card"],
    ["reader_name", "q-br-reader"],
    ["book_code", "q-br-code"],
    ["book_title", "q-br-title"],
    ["status", "q-br-status"],
    ["date_from", "q-br-from"],
    ["date_to", "q-br-to"],
  ];
  map.forEach(([k, id]) => {
    const el = document.getElementById(id);
    if (el && el.value.trim()) params.set(k, el.value.trim());
  });

  const data = await apiRequest(`/api/borrows?${params.toString()}`);
  const statusMap = {
    UNRETURNED: `<span class="badge badge-amber">未归还</span>`,
    OVERDUE: `<span class="badge badge-red">逾期</span>`,
    RETURNED: `<span class="badge badge-green">已归还</span>`,
  };
  document.getElementById("borrows-table-body").innerHTML = data.items.length
    ? data.items.map((r) => `
        <tr>
          <td class="mono">#${r.record_id}</td>
          <td><span class="mono">${escapeHtml(r.card_no || "-")}</span> · ${escapeHtml(r.reader_name)}</td>
          <td><span class="mono">${escapeHtml(r.book_code)}</span> · 《${escapeHtml(r.book_title)}》</td>
          <td class="mono">${escapeHtml(r.borrow_date)}</td>
          <td class="mono">${escapeHtml(r.due_date)}</td>
          <td class="mono">${escapeHtml(r.return_date || "-")}</td>
          <td>${statusMap[r.status] || r.status}</td>
          <td class="mono">${r.overdue_days > 0 ? `<strong style="color:var(--red)">${r.overdue_days} 天</strong>` : "0"}</td>
          <td>${escapeHtml(r.operator_name || "-")}</td>
        </tr>`).join("")
    : `<tr><td colspan="9" class="empty-hint">暂无符合条件的借阅记录</td></tr>`;

  renderPagination("borrows-pagination", data.total, data.page, data.page_size, (p) => {
    state.borrowsPage = p;
    loadBorrows();
  });
}

function resetBorrowSearch() {
  document.getElementById("borrow-search-form").reset();
  state.borrowsPage = 1;
  loadBorrows();
}

// ==================== 5. 用户与权限管理 ====================
async function loadUsers() {
  const params = new URLSearchParams({ page: String(state.usersPage), page_size: "12" });
  const kw = document.getElementById("q-user-kw").value.trim();
  const role = document.getElementById("q-user-role").value;
  if (kw) params.set("keyword", kw);
  if (role && isSuperAdmin()) params.set("role_code", role);

  const data = await apiRequest(`/api/users?${params.toString()}`);
  document.getElementById("users-table-body").innerHTML = data.items.length
    ? data.items.map((u) => {
        const locked = u.locked_until && new Date(u.locked_until.replace(" ", "T")) > new Date();
        return `
          <tr>
            <td class="mono">${escapeHtml(u.username)}</td>
            <td><strong>${escapeHtml(u.real_name)}</strong> (${escapeHtml(u.gender)})</td>
            <td><span class="badge ${u.role_code === "SUPER_ADMIN" ? "badge-amber" : u.role_code === "ADMIN" ? "badge-slate" : "badge-green"}">${escapeHtml(u.role_name)}</span></td>
            <td class="mono">${escapeHtml(u.card_no || "-")}</td>
            <td>${escapeHtml(u.department || "-")}</td>
            <td class="mono">${escapeHtml(u.phone || "-")}</td>
            <td class="mono">${u.active_borrows} / ${u.max_borrow_count}</td>
            <td>
              ${u.status === "ACTIVE" ? `<span class="badge badge-green">正常</span>` : `<span class="badge badge-red">禁用</span>`}
              ${locked ? `<span class="badge badge-red">已锁定</span>` : ""}
            </td>
            <td>
              <div class="btn-group">
                <button type="button" class="btn btn-outline btn-sm" onclick='openUserModal(${JSON.stringify(u).replace(/'/g, "&#39;")})'>编辑</button>
                ${locked ? `<button type="button" class="btn btn-accent btn-sm" onclick="unlockUser(${u.user_id})">解锁</button>` : ""}
                <button type="button" class="btn btn-danger btn-sm" onclick="handleDeleteUser(${u.user_id}, '${escapeHtml(u.real_name)}')">删除</button>
              </div>
            </td>
          </tr>`;
      }).join("")
    : `<tr><td colspan="9" class="empty-hint">暂无用户数据</td></tr>`;

  renderPagination("users-pagination", data.total, data.page, data.page_size, (p) => {
    state.usersPage = p;
    loadUsers();
  });
}

function openUserModal(existing = null) {
  const isEdit = Boolean(existing);
  const roleSelectHtml = isSuperAdmin()
    ? `<div class="form-group"><label>角色权限 *</label>
        <select name="role_code">
          <option value="READER" ${(!existing || existing.role_code === "READER") ? "selected" : ""}>读者 (READER)</option>
          <option value="ADMIN" ${existing?.role_code === "ADMIN" ? "selected" : ""}>普通管理员 (ADMIN)</option>
          <option value="SUPER_ADMIN" ${existing?.role_code === "SUPER_ADMIN" ? "selected" : ""}>超级管理员 (SUPER_ADMIN)</option>
        </select></div>`
    : `<input type="hidden" name="role_code" value="READER" />`;

  openModal(isEdit ? `编辑用户 · ${existing.username}` : "新增用户 / 读者", `
    <form id="modal-user-form" class="stack-form">
      <div class="form-row">
        <div class="form-group"><label>登录账号 *</label><input name="username" required ${isEdit ? "disabled" : ""} value="${escapeHtml(existing?.username || "")}" /></div>
        <div class="form-group"><label>${isEdit ? "重置密码（留空不改）" : "初始密码 *"}</label><input type="password" name="password" ${isEdit ? "" : "required"} minlength="6" placeholder="至少 6 位" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>真实姓名 *</label><input name="real_name" required value="${escapeHtml(existing?.real_name || "")}" /></div>
        <div class="form-group"><label>性别</label>
          <select name="gender">
            <option value="男" ${existing?.gender === "男" ? "selected" : ""}>男</option>
            <option value="女" ${existing?.gender === "女" ? "selected" : ""}>女</option>
            <option value="保密" ${(!existing || existing.gender === "保密") ? "selected" : ""}>保密</option>
          </select>
        </div>
      </div>
      ${roleSelectHtml}
      <div class="form-row">
        <div class="form-group"><label>借书证号（读者必填）</label><input name="card_no" value="${escapeHtml(existing?.card_no || "")}" placeholder="如 R2024009" /></div>
        <div class="form-group"><label>最大借阅上限</label><input type="number" name="max_borrow_count" min="1" max="30" value="${existing?.max_borrow_count ?? 8}" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>联系电话</label><input name="phone" value="${escapeHtml(existing?.phone || "")}" /></div>
        <div class="form-group"><label>电子邮箱</label><input name="email" value="${escapeHtml(existing?.email || "")}" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>院系 / 部门</label><input name="department" value="${escapeHtml(existing?.department || "")}" /></div>
        ${isEdit ? `<div class="form-group"><label>账号状态</label>
          <select name="status">
            <option value="ACTIVE" ${existing.status === "ACTIVE" ? "selected" : ""}>正常 (ACTIVE)</option>
            <option value="DISABLED" ${existing.status === "DISABLED" ? "selected" : ""}>禁用 (DISABLED)</option>
          </select></div>` : ""}
      </div>
      <div class="btn-group" style="justify-content:flex-end;">
        <button type="button" class="btn btn-outline" onclick="closeModal()">取消</button>
        <button type="submit" class="btn btn-primary">${isEdit ? "保存修改" : "确认创建"}</button>
      </div>
    </form>
  `);

  document.getElementById("modal-user-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      if (isEdit) {
        const body = {
          role_code: fd.get("role_code"),
          real_name: fd.get("real_name"),
          gender: fd.get("gender"),
          card_no: fd.get("card_no"),
          max_borrow_count: Number(fd.get("max_borrow_count")),
          phone: fd.get("phone"),
          email: fd.get("email"),
          department: fd.get("department"),
          status: fd.get("status"),
        };
        if (fd.get("password")) body.new_password = fd.get("password");
        await apiRequest(`/api/users/${existing.user_id}`, { method: "PUT", body: JSON.stringify(body) });
        showToast("用户信息更新成功");
      } else {
        await apiRequest("/api/users", {
          method: "POST",
          body: JSON.stringify({
            username: fd.get("username"),
            password: fd.get("password"),
            role_code: fd.get("role_code"),
            real_name: fd.get("real_name"),
            gender: fd.get("gender"),
            card_no: fd.get("card_no"),
            max_borrow_count: Number(fd.get("max_borrow_count")),
            phone: fd.get("phone"),
            email: fd.get("email"),
            department: fd.get("department"),
          }),
        });
        showToast("用户创建成功（密码已加密存储）");
      }
      closeModal();
      await loadUsers();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

async function unlockUser(userId) {
  try {
    await apiRequest(`/api/users/${userId}`, { method: "PUT", body: JSON.stringify({ unlock: true }) });
    showToast("账号已解除锁定");
    await loadUsers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function handleDeleteUser(userId, name) {
  if (!confirm(`确定删除用户 ${name} 吗？`)) return;
  try {
    const res = await apiRequest(`/api/users/${userId}`, { method: "DELETE" });
    showToast(res.message);
    await loadUsers();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==================== 6. 提醒与个人中心 ====================
async function refreshUnreadReminders() {
  try {
    const items = await apiRequest("/api/reminders?only_unread=true");
    document.getElementById("unread-reminder-count").textContent = String(items.length);
  } catch {
    /* ignore */
  }
}

async function loadReminders() {
  const items = await apiRequest("/api/reminders");
  const box = document.getElementById("reminders-list");
  box.innerHTML = items.length
    ? items.map((r) => `
        <div class="reminder-item ${r.is_read ? "" : "unread"}">
          <div>
            <span class="badge ${r.reminder_type === "OVERDUE" ? "badge-red" : "badge-amber"}">${r.reminder_type === "OVERDUE" ? "已逾期" : "即将到期"}</span>
            <strong style="margin-left:6px;">${escapeHtml(r.reader_name)} (${escapeHtml(r.card_no)})</strong>
            <div style="margin-top:4px;">${escapeHtml(r.message)}</div>
            <div class="muted-text" style="margin-top:2px;">生成时间：${escapeHtml(r.created_at)}</div>
          </div>
          ${r.is_read ? `<span class="muted-text">已读</span>` : `<button type="button" class="btn btn-outline btn-sm" onclick="markReminderRead(${r.reminder_id})">标为已读</button>`}
        </div>`).join("")
    : `<div class="empty-hint">暂无到期或逾期提醒</div>`;
  await refreshUnreadReminders();
}

async function markReminderRead(id) {
  await apiRequest(`/api/reminders/${id}/read`, { method: "POST" });
  await loadReminders();
}

function fillProfileForm() {
  document.getElementById("pf-username").value = state.user.username || "";
  document.getElementById("pf-card-no").value = state.user.card_no || "管理员无借书证号";
  document.getElementById("pf-real-name").value = state.user.real_name || "";
  document.getElementById("pf-gender").value = state.user.gender || "保密";
  document.getElementById("pf-phone").value = state.user.phone || "";
  document.getElementById("pf-email").value = state.user.email || "";
  document.getElementById("pf-dept").value = state.user.department || "";
}

// ==================== 分页与模态框 ====================
function renderPagination(containerId, total, page, pageSize, onPageChange) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const el = document.getElementById(containerId);
  el.innerHTML = `
    <span>共 <strong>${total}</strong> 条记录，第 ${page} / ${totalPages} 页</span>
    <div class="btn-group">
      <button type="button" class="btn btn-outline btn-sm" ${page <= 1 ? "disabled" : ""} id="${containerId}-prev">上一页</button>
      <button type="button" class="btn btn-outline btn-sm" ${page >= totalPages ? "disabled" : ""} id="${containerId}-next">下一页</button>
    </div>
  `;
  const prev = document.getElementById(`${containerId}-prev`);
  const next = document.getElementById(`${containerId}-next`);
  if (prev) prev.onclick = () => onPageChange(page - 1);
  if (next) next.onclick = () => onPageChange(page + 1);
}

function openModal(title, html) {
  if (state.modalCloseTimer) {
    clearTimeout(state.modalCloseTimer);
    state.modalCloseTimer = null;
  }
  const backdrop = document.getElementById("modal-backdrop");
  const dialog = document.getElementById("modal-dialog");
  if (dialog) dialog.style.transform = "";
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = html;
  backdrop.classList.remove("hidden");
  document.body.classList.add("modal-open");
  requestAnimationFrame(() => backdrop.classList.add("open"));
}

function closeModal() {
  const backdrop = document.getElementById("modal-backdrop");
  const dialog = document.getElementById("modal-dialog");
  backdrop.classList.remove("open");
  document.body.classList.remove("modal-open");
  state.modalCloseTimer = setTimeout(() => {
    backdrop.classList.add("hidden");
    if (dialog) dialog.style.transform = "";
    state.modalCloseTimer = null;
  }, 260);
}

/* 1:1 Pointer-Capture Drag-to-Dismiss on Modal Grabber with Momentum Projection & Rubber-Banding */
function initModalDragPhysics() {
  const grabArea = document.getElementById("modal-grab-area");
  const dialog = document.getElementById("modal-dialog");
  if (!grabArea || !dialog) return;

  let dragging = false;
  let startY = 0;
  let currentDy = 0;
  let history = [];

  grabArea.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    dragging = true;
    startY = e.clientY;
    currentDy = 0;
    history = [{ y: e.clientY, t: performance.now() }];
    grabArea.setPointerCapture(e.pointerId);
    dialog.classList.add("dragging");
  });

  grabArea.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const rawDy = e.clientY - startY;
    // Soft rubber-band resistance if pulled upward past top edge
    currentDy = rawDy < 0 ? appleRubberband(rawDy, 220, 0.55) : rawDy;
    dialog.style.transform = `translate3d(0, ${currentDy}px, 0)`;
    const now = performance.now();
    history.push({ y: e.clientY, t: now });
    if (history.length > 5) history.shift();
  });

  const finishDrag = () => {
    if (!dragging) return;
    dragging = false;
    dialog.classList.remove("dragging");

    let velocityPxPerSec = 0;
    if (history.length >= 2) {
      const first = history[0];
      const last = history[history.length - 1];
      const dt = Math.max(1, (last.t - first.t) / 1000);
      velocityPxPerSec = (last.y - first.y) / dt;
    }

    const projected = currentDy + appleProject(velocityPxPerSec, 0.992);
    if (currentDy > 110 || (currentDy > 24 && projected > 160)) {
      dialog.style.transform = `translate3d(0, ${Math.max(currentDy + 80, 160)}px, 0) scale(0.96)`;
      closeModal();
    } else {
      dialog.style.transform = "";
    }
  };

  grabArea.addEventListener("pointerup", finishDrag);
  grabArea.addEventListener("pointercancel", finishDrag);
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !document.getElementById("modal-backdrop").classList.contains("hidden")) {
    closeModal();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  const backdrop = document.getElementById("modal-backdrop");
  if (backdrop) {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModal();
    });
  }
  initModalDragPhysics();
  initApp();
});
