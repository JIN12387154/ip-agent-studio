"use strict";

const app = document.querySelector("#app");
const dialog = document.querySelector("#dialog");
const toastEl = document.querySelector("#toast");

// 矢量图标路径集合
const paths = {
  earth: "M3 13c1-6 8-10 14-8 3 1 4 4 2 8-2 5-7 8-12 7-4-1-5-4-4-7z M2 17c4 3 17-4 20-10 M8 5c-2 6 2 13 6 14",
  home: "M3 4h8v7H3z M14 4h7v4h-7z M14 11h7v9h-7z M3 14h8v6H3z",
  host: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4 21v-1a8 6 0 0 1 16 0v1",
  library: "M3 5h6l2 3h10v11H3z M4 4h7l2 2h6",
  plug: "M9 4v6 M15 4v6 M6 10h12v2a6 6 0 0 1-12 0z M12 18v4",
  arrow: "M4 12h15 M14 6l6 6-6 6",
  plus: "M12 5v14 M5 12h14",
  monitor: "M3 4h18v13H3z M8 21h8 M12 17v4",
  play: "M8 4l12 8-12 8z",
  pause: "M8 5v14 M16 5v14",
  film: "M3 5h18v15H3z M3 9h18 M8 5l3 4 M14 5l3 4",
  back: "M20 12H5 M10 6l-6 6 6 6",
  file: "M6 3h9l4 5v13H6z M15 3v6h4",
  check: "M4 12l5 5L20 6",
  edit: "M4 16L16 4l4 4L8 20H4z M14 6l4 4",
  upload: "M12 16V5 M7 10l5-5 5 5 M4 19h16",
  download: "M12 4v11 M7 10l5 5 5-5 M4 19h16",
  refresh: "M20 12a8 8 0 1 1-2.3-5.6 M20 4v5h-5",
  trash: "M4 7h16 M9 7V4h6v3 M6 7l1 13h10l1-13 M10 10v7 M14 10v7",
  spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z",
  prev: "M15 6l-6 6 6 6",
  next: "M9 6l6 6-6 6"
};

const icon = k => `<svg aria-hidden="true" viewBox="0 0 24 24" class="icon"><path d="${paths[k] || ""}"/></svg>`;
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const slotNames = { front: "正面母图", threequarter: "四分之三侧面", side: "侧面", back: "背面" };
const motionNames = { enter: "推入", focus: "聚焦", compare: "分栏揭示", recap: "落版" };
const sideNames = { left: "画面左侧", right: "画面右侧", off: "暂离画面" };

const providers = {
  codex: { name: "Codex", full: "OpenAI Codex", sub: "本机 CLI / 项目 MCP", mark: "Cx", doc: "https://developers.openai.com/codex/mcp/", help: "可在工具箱直接提交文字任务，也可在受信任的项目中加载 .codex/config.toml。" },
  claude: { name: "Claude Code", full: "Claude Code", sub: "项目 MCP", mark: "Cl", doc: "https://code.claude.com/docs/en/mcp", help: "在项目中使用 .mcp.json，首次按客户端提示启用。" },
  cursor: { name: "Cursor", full: "Cursor", sub: "项目 MCP", mark: "Cu", doc: "https://cursor.com/docs/context/mcp", help: "在 Cursor 打开这个项目，加载 .cursor/mcp.json。" },
  gemini: { name: "Gemini CLI", full: "Gemini CLI", sub: "项目 MCP", mark: "Ge", doc: "https://geminicli.com/docs/tools/mcp-server/", help: "在项目中运行 Gemini CLI，加载 .gemini/settings.json。" },
  copilot: { name: "GitHub Copilot", full: "GitHub Copilot · VS Code", sub: "VS Code 项目 MCP", mark: "Co", doc: "https://code.visualstudio.com/docs/agent-customization/mcp-servers", help: "在支持 Copilot 的 VS Code 工作区中启用 .vscode/mcp.json。" },
  google: { name: "Google", full: "Google Antigravity", sub: "Antigravity · CLI / MCP", mark: "G", doc: "https://antigravity.google/docs/mcp?tab=cli", help: "从工作台直接调用 Antigravity CLI 排分镜，也可以在客户端中通过 MCP 领取任务。" },
  doubao: { name: "豆包", full: "豆包 · 方舟智能体", sub: "火山方舟 · Bot API", mark: "豆", doc: "https://docs.volcengine.com/docs/ark/bot-api?lang=zh", help: "在工具箱里将本期台词提交给你自己的方舟智能体，收回逐镜动作和角色站位。" },
  workbuddy: { name: "WorkBuddy", full: "WorkBuddy", sub: "桌面客户端 · 项目 MCP", mark: "W", doc: "https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide", help: "在 WorkBuddy 打开本项目，直接制作角色设定或领取一集分镜，结果回到创作台。" },
  other: { name: "其他 Agent", full: "其他 MCP 客户端", sub: "本机 stdio", mark: "+", help: "将通用配置添加到支持本机 stdio 的 Agent。" }
};

const apiPresets = {
  openai: ["OpenAI API", "https://api.openai.com/v1", "OA"],
  deepseek: ["DeepSeek API", "https://api.deepseek.com/v1", "DS"],
  qwen: ["通义千问 API", "https://dashscope.aliyuncs.com/compatible-mode/v1", "千"],
  localapi: ["本地模型 API", "http://127.0.0.1:11434/v1", "本"],
  customapi: ["自定义兼容 API", "", "API"]
};

for (const [k, [name, , markTxt]] of Object.entries(apiPresets)) {
  providers[k] = { name, full: name, sub: "兼容 Chat Completions", mark: markTxt, help: "用接口地址和模型标识连接。" };
}

const clientOrder = ["codex", "google", "workbuddy", "claude", "cursor", "gemini", "copilot"];
const apiOrder = ["doubao", ...Object.keys(apiPresets)];
const connectTitle = k => providers[k]?.name || "本地 MCP";

const statusLabel = {
  sample_running: "小样制作中",
  needs_attention: "制作已暂停",
  awaiting_agent: "等待客户端领取",
  look_review: "等待生成小样",
  sample_ready: "待确认小样",
  full_running: "全片制作中",
  complete: "全片已生成",
  output_deleting: "成片待清理",
  sample_failed: "小样待重试",
  full_failed: "全片待重试"
};

let film = null, filmTimer = null, connectReport = [];
let state, routeTurn = 0, currentIp = "xiaojing", ipEdit = null, build = null, draft = null;
let activeShot = 0, clock = 0, playing = false, raf = 0, lastFrame = 0, audio = null, toastTimer, uploading = false;
let libraryFilter = "all";
let shotDirty = false;
let shotPreviewPlan = null, drawShotParts = null, previewTimer = 0, previewTicket = 0;

const $ = id => document.getElementById(id);
const act = (name, txt, cls = "btn", value = "", ico = "") =>
  `<button type="button" class="${cls}" data-act="${name}" data-value="${esc(value)}">${ico ? icon(ico) : ""}${txt}</button>`;
const link = (name, txt, cls = "btn", ico = "") =>
  `<a href="#${esc(name)}" class="${cls}">${ico ? icon(ico) : ""}${txt}</a>`;
const option = (v, n, sel) => `<option value="${esc(v)}"${sel === v ? " selected" : ""}>${esc(n)}</option>`;
const timestamp = t => t ? new Date(t * 1000).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }) : "";
const seconds = t => Math.floor(Math.max(0, t) / 60) + ":" + String(Math.floor(Math.max(0, t) % 60)).padStart(2, "0");
const mark = k => `<span class="provider-mark ${k}" aria-hidden="true">${providers[k].mark}</span>`;
const templateName = id => state.templates.find(t => t.id === id)?.name || id;
const aspectLabel = a => a === "16:9" ? "横屏 16:9" : "竖屏 9:16";
const route = () => location.hash.slice(1) || "home";

// 估算口播稿时长（按中文 4 字/秒估算）
function estimateScript(text) {
  const clean = String(text || "").replace(/\s+/g, "");
  const chars = clean.length;
  const estSec = chars ? Math.max(3, Math.round(chars / 4)) : 0;
  return { chars, estSec };
}

// 统一计算 Agent / API 连接状态文本及语义级别
function agentStatus(k) {
  const receipt = state.receipts.find(x => x.id === k);
  if (receipt) return { text: "有调用回执", tone: "ok" };
  const a = state.agents[k] || {};
  if (a.verified) return { text: "模型列表已验证", tone: "ok" };
  if (a.configured) return { text: k === "doubao" || apiPresets[k] ? "已配置参数" : "项目已配置", tone: "ok" };
  if (a.detected) return { text: "本机已安装", tone: "ready" };
  return { text: "待配置", tone: "idle" };
}

// 统一计算项目/视频状态的语义颜色
function filmTone(st) {
  if (st === "complete") return "ok";
  if (st === "needs_attention" || st === "awaiting_agent" || st === "look_review" || st === "output_deleting") return "ready";
  if (st === "sample_ready") return "ready";
  if (st === "sample_running" || st === "full_running") return "running";
  if (st === "sample_failed" || st === "full_failed") return "error";
  return "idle";
}

function jobTone(st) {
  if (/已完成|已交回|已更新/.test(st)) return "ok";
  if (/待核对|失败/.test(st)) return "error";
  if (/提交中|进行中|已领取/.test(st)) return "running";
  if (/待领取/.test(st)) return "ready";
  return "idle";
}

// 统一归并项目列表（优先展示 film，再补充未生成 film 的草稿）
function allProjects() {
  const films = state.films || [];
  const seen = new Set();
  const items = [];
  for (const f of films) {
    if (f.draft) seen.add(f.draft);
    items.push({
      id: f.id,
      kind: "film",
      deleteMode: f.deleteMode,
      canDeleteOutput: f.canDeleteOutput,
      rev: f.rev,
      state: f.state,
      title: f.title,
      url: "film/" + f.id,
      aspect: f.aspect,
      statusText: statusLabel[f.state] || f.state,
      tone: filmTone(f.state),
      time: f.updated
    });
  }
  for (const d of state.drafts) {
    if (!seen.has(d.id)) {
      items.push({
        id: d.id,
        kind: "draft",
        state: "draft",
        title: d.title,
        url: "draft/" + d.id,
        aspect: d.aspect,
        statusText: "草稿 · 未制作小样",
        tone: "idle",
        time: d.updated
      });
    }
  }
  items.sort((a, b) => (b.time || 0) - (a.time || 0));
  return items;
}

function note(message) {
  toastEl.textContent = message;
  toastEl.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("on"), 3400);
}

async function api(path, data, opts = {}) {
  const config = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Studio-Request": "1" },
    body: JSON.stringify(data)
  };
  const res = await fetch(path, { ...config, ...opts });
  const body = await res.json().catch(() => ({ error: "本地服务未能返回结果。" }));
  if (!res.ok) throw Error(body.error || "请求未完成。");
  return body;
}

async function refresh() { state = await api("/api/state"); }
function stop() { playing = false; cancelAnimationFrame(raf); if (audio) audio.pause(); lastFrame = 0; }
function go(where) { if (route() === where) render(); else location.hash = where; }
function closeModal() { if (dialog.open) dialog.close(); dialog.innerHTML = ""; dialog.removeAttribute("aria-busy"); }

function modal(titleTxt, body) {
  closeModal();
  dialog.innerHTML = `<div class="drawer-head"><h2>${esc(titleTxt)}</h2>${act("close", "×", "close")}</div>${body}<p class="form-error" id="modal-error" role="alert"></p>`;
  dialog.showModal();
}

dialog.addEventListener("click", e => {
  if (e.target === dialog) {
    const r = dialog.getBoundingClientRect();
    if (dialog.getAttribute("aria-busy") !== "true" && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) closeModal();
  }
});
dialog.addEventListener("cancel", e => { if (dialog.getAttribute("aria-busy") === "true") e.preventDefault(); });
dialog.addEventListener("close", () => dialog.querySelectorAll("video,audio").forEach(el => el.pause()));

function title(h, desc = "", actions = "") {
  return `<div class="titleline"><div class="grow"><h1>${esc(h)}</h1>${desc ? `<p>${esc(desc)}</p>` : ""}</div>${actions ? `<div class="actions">${actions}</div>` : ""}</div>`;
}

function ipAvatar(ip, cls = "side-host-avatar") {
  const src = ip?.views?.front;
  const initials = (ip?.name || "IP").slice(0, 1);
  return `<span class="${cls}">${src ? `<img src="${esc(src)}" alt="${esc(ip.name)}">` : esc(initials)}</span>`;
}

// ==========================================================================
// 应用全局壳层
// ==========================================================================

const navs = [
  ["home", "创作台", "home"],
  ["ip", "IP 角色", "host"],
  ["library", "栏目与项目", "library"],
  ["agents", "Agent 与 API", "plug"]
];

function shell(area, content) {
  const group = area === "create" ? "home" : (area === "draft" || area === "film") ? "library" : area;
  const label = ({
    home: "创作台", ip: "IP 角色", library: "栏目与项目",
    agents: "Agent 与 API", create: "制作项目", draft: "镜头编辑", film: "视频审片"
  })[area] || "创作台";

  const ip = state.ips.find(i => i.id === currentIp) || state.ips[0];
  const projCount = allProjects().length;
  const connectedAgents = [...clientOrder, ...apiOrder].filter(k => agentStatus(k).tone === "ok").length;
  const badges = {
    ip: state.ips.length > 1 ? String(state.ips.length) : "",
    library: projCount ? String(projCount) : "",
    agents: connectedAgents ? String(connectedAgents) : ""
  };

  const quickNew = area !== "create" ? act("new-draft", "新建项目", "btn primary sm", ip.id, "plus") : "";

  app.innerHTML = `<div class="layout">
    <aside class="side">
      <a href="#home" class="brand">
        <span class="brandmark">${icon("earth")}</span>
        <span class="brand-text"><strong>地球工具箱</strong><span>不露脸 IP 创作台</span></span>
      </a>
      <nav class="nav" aria-label="工作台导航">
        ${navs.map(([id, text, ico]) =>
          `<a href="#${id}" class="navlink"${id === group ? ' aria-current="page"' : ""}>${icon(ico)}<span>${text}</span>${badges[id] ? `<span class="nav-badge">${badges[id]}</span>` : ""}</a>`
        ).join("")}
      </nav>
      <div class="side-bottom">
        <a href="#ip" class="side-host-card" title="切换或管理当前主持人">
          ${ipAvatar(ip, "side-host-avatar")}
          <span class="side-host-meta"><small>当前主持人</small><b>${esc(ip.name)}</b></span>
          ${icon("arrow")}
        </a>
        <div class="sidefoot">${icon("monitor")}<span><b>本机工作区</b>工具作者 · 地球带货日记</span></div>
      </div>
    </aside>
    <main class="main">
      <header class="top">
        <div class="crumb"><a href="#home">不露脸 IP 工作台</a><span class="sep">/</span><b>${label}</b></div>
        <div class="top-right">${quickNew}<span class="status"><i class="dot"></i>本机运行中</span></div>
      </header>
      <div class="wrap">${content}</div>
      <footer class="mobile-author">工具作者 · 地球带货日记</footer>
    </main>
  </div>`;
}

// ==========================================================================
// 动画模板画廊与项目列表组件
// ==========================================================================

const paperExcerpt = {
  title: "小智纸艺剧场 · 编排工坊",
  video: "/sample/paper.mp4?v=workshop-voice",
  poster: "/assets/paper.webp?v=workshop-voice"
};

function paperPlayer() {
  return `<video class="video" controls autoplay playsinline preload="metadata" aria-label="${paperExcerpt.title}" poster="${paperExcerpt.poster}" src="${paperExcerpt.video}"></video>`;
}

function art(id) {
  if (id === "paper") return `<div class="artbox paper"><img src="${paperExcerpt.poster}" decoding="async" alt="小智在纸艺工坊分派工单"></div>`;
  if (id === "editorial") return `<div class="artbox editorial" aria-hidden="true"><b class="typeart"><em>把复杂的事</em>讲简单。</b></div>`;
  return `<div class="artbox poster" aria-hidden="true"><b class="typeart">说重点！</b></div>`;
}

function cards(mode = "show-template", selected = "") {
  const isPick = mode === "pick-template";
  return `<div class="template-grid ${isPick ? "compact" : ""}">${state.templates.map(t =>
    `<button type="button" class="template-card ${selected === t.id ? "selected" : ""}" data-act="${mode}" data-value="${t.id}" aria-label="${esc(t.name)}">
      ${art(t.id)}
      <span class="card-caption">
        <span class="card-caption-top"><b>${esc(t.name)}</b><small class="kind">${esc(t.kind)}</small></span>
        ${!isPick && t.description ? `<p>${esc(t.description)}</p>` : ""}
      </span>
    </button>`
  ).join("")}</div>`;
}

function renderProjectList(items, limit = Infinity, emptyText = "制作的项目会保存在这里。", manage = false) {
  const sliced = items.slice(0, limit);
  if (!sliced.length) return `<div class="empty">${esc(emptyText)}</div>`;
  return `<div class="list">${sliced.map(j => {
    const isWide = j.aspect === "16:9";
    const remove = manage && j.deleteMode ? act("remove-proof","删除小样","proof-delete",j.id,"trash") : "";
    const removeOutput = manage && j.canDeleteOutput ? act("remove-output","删除成片","proof-delete",j.id,"trash") : "";
    return `<div class="project-list-item"><a class="list-row" style="text-decoration:none" href="#${j.url}">
      <div class="row grow">
        <span class="project-badge" title="${aspectLabel(j.aspect)}"><i class="ratio-mini ${isWide ? "wide" : "tall"}"></i></span>
        <div class="grow">
          <b>${esc(j.title)}</b>
          <div class="project-meta">
            <span>${aspectLabel(j.aspect)}</span>
            ${j.rev ? `<span>· v${esc(j.rev)}</span>` : ""}
            ${j.time ? `<span>· 更新于 ${timestamp(j.time)}</span>` : ""}
          </div>
        </div>
      </div>
      <div class="list-right">
        <span class="state ${j.tone}">${esc(j.statusText)}</span>
        <span class="row-arrow">${icon("arrow")}</span>
      </div>
    </a>${remove || removeOutput ? `<div class="list-delete-actions">${remove}${removeOutput}</div>` : ""}</div>`;
  }).join("")}</div>`;
}

// ==========================================================================
// 首页 (#home)
// ==========================================================================

function home() {
  const ip = state.ips.find(i => i.id === currentIp) || state.ips[0];
  const projects = allProjects();
  const pendingReview = projects.filter(p => p.state === "sample_ready").length;
  const connectedCount = [...clientOrder, ...apiOrder].filter(k => agentStatus(k).tone === "ok").length;
  const mcpOk = Boolean(state.tests.find(t => t.id === "stdio"));

  return title("创作台", "选定主持人与画面模板，从一段口播快速生成可审看的有声视频。") +
    `<section class="home-hero-grid">
      <div class="cover">
        <div class="cover-copy">
          <span class="cover-label">当前主持人 · ${esc(ip.name)}</span>
          <h2>${esc(ip.name)}的创作间</h2>
          <p>写一段口播或上传录音视频，先看关键片段的有声小样，满意后再渲染全片。</p>
          <div class="cover-actions">
            ${act("new-draft", `开始制作项目 ${icon("arrow")}`, "btn lime start-project", ip.id, "film")}
            ${link("ip", "管理角色档案", "btn on-dark", "host")}
          </div>
        </div>
        ${ip.views.front ? `<div class="cover-stage"><img class="cover-art" src="${esc(ip.views.front)}" decoding="async" alt="${esc(ip.name)}的角色母图"></div>` : ""}
      </div>
      <aside class="panel overview-card">
        <div>
          <div class="section-head" style="margin-bottom:12px"><h3>工作台速览</h3><span class="small">本机 SQLite</span></div>
          <div class="stat-grid">
            <a href="#library" class="stat-tile"><span>全部项目</span><strong>${projects.length}</strong></a>
            <a href="#library" class="stat-tile ${pendingReview ? "highlight" : ""}"><span>待确认小样</span><strong>${pendingReview}</strong></a>
            <a href="#library" class="stat-tile"><span>固定栏目</span><strong>${state.series.length}</strong></a>
            <a href="#agents" class="stat-tile"><span>已配 Agent</span><strong>${connectedCount}</strong></a>
          </div>
        </div>
        <div class="overview-foot">
          <span>${mcpOk ? "本机 MCP 握手正常" : "MCP 服务待自检"}</span>
          ${link("agents", `管理连接 ${icon("arrow")}`, "textlink")}
        </div>
      </aside>
    </section>` +
    `<section class="section">
      <div class="section-head"><h2>动画模板</h2><span class="small">点击卡片查看详情或直接开新集</span></div>
      ${cards()}
    </section>` +
    `<section class="section">
      <div class="section-head"><h2>最近项目</h2>${link("library", `全部项目 ${icon("arrow")}`, "textlink")}</div>
      ${renderProjectList(projects, 5)}
    </section>`;
}

// ==========================================================================
// 制作项目页 (#create)
// ==========================================================================

function newBuild(ip = currentIp, series = null, template = "paper") {
  build = {
    ip: series?.ip || ip || state.ips[0].id,
    series: series?.id || "",
    template: series?.template || template,
    aspect: series?.aspect || "9:16",
    title: "",
    text: "",
    source: "text",
    sampleMode: "highlights",
    enableAudioFx: true,
    keepFootage: true,
    media: null,
    plannerTarget: defaultPlanner(),
    selectedPlanner: null,
    request: crypto.randomUUID()
  };
}

function sourceBox() {
  if (build.source === "text") {
    const { chars, estSec } = estimateScript(build.text);
    return `<div class="field">
      <div class="field-head">
        <span>口播稿正文</span>
        <div class="row" style="gap:8px">
          <span class="small mono" id="script-stats">${chars} 字${estSec ? ` · 约 ${estSec} 秒` : ""}</span>
          ${act("use-example", "试用示例口播", "btn sm soft", "", "spark")}
        </div>
      </div>
      <textarea id="build-text" rows="6" maxlength="5000" placeholder="把这一集想说的话粘贴或写在这里，支持自动按句分段并配音…">${esc(build.text)}</textarea>
    </div>`;
  }
  const isAudio = build.source === "audio";
  const m = build.media;
  if (m) {
    return `<div class="media-ready">
      <div class="row grow">
        ${icon("check")}
        <div class="grow">
          <b>${esc(m.name)}</b>
          <small>时长 ${seconds(m.duration)} · 本机已就绪，将自动识别台词并保留原声</small>
        </div>
      </div>
      <label class="btn sm">更换文件<input type="file" id="source-file" hidden accept="${isAudio ? "audio/*,.m4a" : "video/*"}"></label>
    </div>`;
  }
  return `<label class="dropzone" id="media-dropzone">
    <span class="dz-icon">${icon("upload")}</span>
    <strong>点击选择或拖拽${isAudio ? "录音文件" : "带人声的视频"}到这里</strong>
    <span>${isAudio ? "支持 WAV / MP3 / M4A / FLAC / AAC" : "支持 MP4 / MOV / MKV / WebM"} · 最大 ${uploadLimitLabel("media")} · 自动识别字幕并保留原声</span>
    <input type="file" id="source-file" accept="${isAudio ? "audio/*,.m4a" : "video/*"}">
  </label>`;
}

function aspectPicker() {
  const options = [
    ["16:9", "横屏 16:9", "1280 × 720 · 适合 B站 / 西瓜 / 知识长片"],
    ["9:16", "竖屏 9:16", "720 × 1280 · 适合抖音 / 视频号 / 小红书"]
  ];
  return `<fieldset class="aspect-select"><legend>输出画幅</legend><div>${options.map(([v, n, desc]) =>
    `<label>
      <input name="build-aspect" type="radio" value="${v}" ${build.aspect === v ? "checked" : ""}>
      <span class="aspect-icon ${v === "16:9" ? "landscape" : "portrait"}"></span>
      <span><strong>${n}</strong><small>${desc}</small></span>
    </label>`
  ).join("")}</div></fieldset>`;
}

function buildSummaryInner() {
  const ip = state.ips.find(i => i.id === build.ip) || state.ips[0];
  const tpl = state.templates.find(t => t.id === build.template) || state.templates[0];
  const { chars, estSec } = estimateScript(build.text);
  let sourceSummary = "等待输入口播稿";
  if (build.source === "text") {
    sourceSummary = chars ? `${chars} 字（约 ${estSec} 秒 · 本机配音）` : "尚未填写口播稿";
  } else if (build.media) {
    sourceSummary = `${build.source === "audio" ? "录音" : "视频"} · ${seconds(build.media.duration)}`;
  } else {
    sourceSummary = `待上传${build.source === "audio" ? "录音" : "视频"}素材`;
  }
  return `<div class="summary-head">
      <h2>制作预览单</h2>
      <span class="tag">30 fps</span>
    </div>
    <div class="summary-rows">
      <div class="summary-row"><span>主持人</span><b class="row" style="gap:6px">${ipAvatar(ip, "ip-chip-avatar")}${esc(ip.name)}</b></div>
      <div class="summary-row"><span>输出画幅</span><b>${aspectLabel(build.aspect)} (${build.aspect === "16:9" ? "1280×720" : "720×1280"})</b></div>
      <div class="summary-row"><span>画面风格</span><b>${esc(tpl.name)}</b></div>
      <div class="summary-row"><span>本期模型</span><b>${esc(build.selectedPlanner ? plannerName(build.selectedPlanner) : (build.plannerTarget === "local" ? "本机模板" : providers[build.plannerTarget].name + " · 待选型号"))}</b></div>
      <div class="summary-row"><span>内容来源</span><b>${esc(sourceSummary)}</b></div>
      <div class="summary-row"><span>增强选项</span><b>${[build.enableAudioFx ? "拟音+BGM" : "", build.keepFootage ? "保留实录" : ""].filter(Boolean).join(" · ") || "纯动画与原声"}</b></div>
    </div>
    <div class="flow-steps">
      <div class="flow-item"><span class="flow-dot">1</span><div><b>拆解全片，按风格编导</b><p>模型先读完整期，再把每镜的主体、动作和结果交给代码绘制。</p></div></div>
      <div class="flow-item"><span class="flow-dot">2</span><div><b>自动制作${build.sampleMode === "opening" ? "片头" : "关键片段"}有声小样</b><p>分镜完成后直接渲染，可查看逐步进度。</p></div></div>
      <div class="flow-item secondary"><span class="flow-dot">3</span><div><b>确认后再渲染全片</b><p>沿用小样的分镜、画幅和原声时间线。</p></div></div>
    </div>
    <p class="form-error" id="page-error" role="alert"></p>
    ${act("build", "开始制作视频小样", "btn primary make-sample", "", "film")}`;
}

function updateBuildSummary() {
  const el = $("build-summary");
  if (el && build) {
    captureBuild();
    el.innerHTML = buildSummaryInner();
  }
}

function compose() {
  if (!build) newBuild();
  const srs = state.series.find(s => s.id === build.series);
  return title(srs ? `${srs.name} · 新一集` : "制作项目", "选好内容、模型和风格，工作台会自动编导并制作有声小样。", link("home", "返回创作台", "btn sm", "back")) +
    `<div class="columns">
      <div class="panel pad form">
        <div class="form-step">
          <div class="step-heading"><h3><span class="step-num">01</span>基本信息与画幅</h3></div>
          <label>本期标题<input id="build-title" maxlength="90" value="${esc(build.title)}" placeholder="例如：为什么竖屏视频导出后两边有黑边？（留空将自动取首句）"></label>
          <div class="field">
            <span>选择主持人</span>
            <div class="ip-picker">${state.ips.map(i =>
              `<button type="button" class="ip-chip ${build.ip === i.id ? "on" : ""}" data-act="pick-build-ip" data-value="${esc(i.id)}">${ipAvatar(i, "ip-chip-avatar")}<span>${esc(i.name)}</span></button>`
            ).join("")}</div>
          </div>
          ${aspectPicker()}
          ${buildPlannerFields()}
        </div>
        <div class="form-step">
          <div class="step-heading">
            <h3><span class="step-num">02</span>准备口播内容</h3>
            <div class="tabset">${[["text", "口播稿"], ["audio", "上传录音"], ["video", "上传视频"]].map(([v, n]) => act("source", n, build.source === v ? "on" : "", v)).join("")}</div>
          </div>
          <div id="source-box">${sourceBox()}</div>
        </div>
        <div class="form-step">
          <div class="step-heading">
            <h3><span class="step-num">03</span>选择画面风格</h3>
            ${build.template === "paper" && state.sample ? act("sample", "播放模板样片", "textlink", "", "play") : ""}
          </div>
          ${cards("pick-template", build.template)}
        </div>
        <div class="form-step">
          <div class="step-heading"><h3><span class="step-num">04</span>声画增强选项</h3></div>
          <div class="enhance-toggles">
            <button type="button" class="enhance-btn ${build.enableAudioFx ? "on" : ""}" data-act="toggle-build-opt" data-value="enableAudioFx" aria-pressed="${Boolean(build.enableAudioFx)}">
              <span class="enhance-head"><strong>Foley 拟音 + 轻快 BGM</strong><span class="enhance-pill">${build.enableAudioFx ? "已开启" : "未开启"}</span></span>
              <small>切镜自动叠加纸艺拟音，并混入人声自动避让的轻快背景乐</small>
            </button>
            <button type="button" class="enhance-btn ${build.keepFootage ? "on" : ""}" data-act="toggle-build-opt" data-value="keepFootage" aria-pressed="${Boolean(build.keepFootage)}">
              <span class="enhance-head"><strong>真实操作录屏片段保留</strong><span class="enhance-pill">${build.keepFootage ? "已开启" : "未开启"}</span></span>
              <small>上传视频时，自动保留操作演示镜头的原片录屏并嵌入实证窗</small>
            </button>
          </div>
        </div>
        <fieldset class="sample-choice"><legend>小样取哪一段？</legend>
          <div>${[
            ["highlights","关键片段集锦","从开场、讲解重点和结果中选段","film"],
            ["opening","只看片头","连续播放开头最多 10 秒","play"]
          ].map(([value,label,help,ico])=>`<label><input type="radio" name="sample-mode" value="${value}" ${build.sampleMode===value?"checked":""}><span class="choice-icon">${icon(ico)}</span><span><strong>${label}</strong><small>${help}</small></span></label>`).join("")}</div>
        </fieldset>
      </div>
      <aside class="summary-sticky">
        <div class="panel summary-card" id="build-summary">${buildSummaryInner()}</div>
      </aside>
    </div>`;
}

function captureBuild() {
  if (!build || !$("build-title")) return;
  build.title = $("build-title").value;
  build.aspect = document.querySelector('input[name="build-aspect"]:checked')?.value || build.aspect;
  if ($("build-text")) build.text = $("build-text").value;
  if ($("share-frames")) build.shareFrames = $("share-frames").checked;
  build.sampleMode = document.querySelector('input[name="sample-mode"]:checked')?.value || build.sampleMode;
}

// ==========================================================================
// IP 角色页 (#ip)
// ==========================================================================

function viewTiles(ip) {
  return Object.entries(slotNames).map(([k,n])=>
    `<div class="view-tile ${ip.views[k]?"filled":""}" data-view="${k}">
      ${ip.views[k]?`<img src="${esc(ip.views[k])}" alt="${n}">`:'<span class="void">待补图</span>'}
      <p>${n}</p><label class="file">${ip.views[k]?"更换图片":"导入图片"}<input type="file" accept="image/png,image/jpeg,image/webp" data-slot="${k}"></label></div>`).join("");
}

function profileForm() {
  const ip = ipEdit;
  const saved=state.ips.find(x=>x.id===ip.id);
  if (saved?.rev===ip.rev || roleBase?.id!==ip.id) roleBase=saved?structuredClone(saved):null;
  const filledCount = Object.keys(slotNames).filter(k => Boolean(ip.views[k])).length;
  const pct = Math.round((filledCount / 4) * 100);
  const portrait = ip.views.front
    ? `<div class="portrait-box"><img src="${esc(ip.views.front)}" alt="当前角色母图"></div>`
    : `<div class="portrait-box missing">${icon("host")}<span>等待导入正面母图</span></div>`;

  return `<div class="panel pad form">
    <div class="profile">
      <div class="portrait-card">
        <div id="ip-portrait">${portrait}</div>
        <div>
          <div class="portrait-meta">
            <span>四视图完整度</span>
            <strong class="mono" id="ip-view-count">${filledCount} / 4</strong>
          </div>
          <div class="progress-bar" style="margin-top:6px"><i id="ip-view-progress" style="width:${pct}%"></i></div>
        </div>
      </div>
      <div class="form">
        <div class="pair">
          <label>角色名<input id="ip-name" maxlength="28" value="${esc(ip.name)}" placeholder="给主持人取个名字"></label>
          <label>说话方式<input id="ip-tone" maxlength="90" value="${esc(ip.tone)}" placeholder="例如亲切、直截了当"></label>
        </div>
        <label>通常给谁讲什么<input id="ip-bio" maxlength="220" value="${esc(ip.bio)}" placeholder="例如帮第一次剪视频的人解决一个具体问题"></label>
        <label>外观与标志物<textarea id="ip-look" maxlength="400" placeholder="脸型、发型、眼镜、衣服、固定配色、标志性动作…">${esc(ip.look)}</textarea></label>
      </div>
    </div>
    <div class="field" style="margin-top:4px">
      <div class="field-head"><span>角色四视图素材</span><span class="small">生成的视图将自动填入对应位置</span></div>
      <div class="views" id="ip-view-tiles">${viewTiles(ip)}</div>
    </div>
    <p class="form-error" id="page-error" role="alert"></p>
    <div class="actions">
      ${act("save-ip", "保存角色档案", "btn primary", "", "check")}
      ${act("character-task", filledCount===4?"重新制作视图":"制作四视图", "btn", "", "plug")}
      ${characterSettings()}
    </div>
    <div id="role-taskbar">${taskPanel(state.jobs.filter(j=>j.kind==="ip" && j.key===ip.id),true)}</div>
  </div>`;
}

function characters() {
  if (!ipEdit) ipEdit = structuredClone(state.ips.find(i => i.id === currentIp) || state.ips[0]);
  return title("IP 角色", "每期视频统一从档案读取主持人形象与说话风格，保持频道人设一致。", act("add-ip", "新建角色", "btn primary", "", "plus")) +
    `<div class="char-tabs">
      ${state.ips.map(i =>
        `<button type="button" class="ip-chip ${i.id === ipEdit.id ? "on" : ""}" data-act="switch-ip" data-value="${esc(i.id)}">${ipAvatar(i, "ip-chip-avatar")}<span>${esc(i.name)}</span></button>`
      ).join("")}
      ${ipEdit.id ? "" : `<span class="ip-chip on"><span class="ip-chip-avatar">+</span><span>新角色（未保存）</span></span>`}
    </div>` +
    profileForm() +
    (ipEdit.id === "xiaojing"
      ? `<details class="section panel pad"><summary>查看项目已有的六状态设定图（自然 / 讲解 / 微笑 / 思考 / 指向 / 点赞）</summary><img class="expr" src="/assets/expressions.webp" alt="自然、讲解、微笑、思考、指向和点赞的角色设定"></details>`
      : "");
}

function captureIp() {
  if (!$("ip-name")) return;
  Object.assign(ipEdit, {
    name: $("ip-name").value,
    bio: $("ip-bio").value,
    tone: $("ip-tone").value,
    look: $("ip-look").value
  });
}

// ==========================================================================
// 栏目与项目页 (#library)
// ==========================================================================

function library() {
  const projects = allProjects();
  const counts = {
    all: projects.length,
    sample_ready: projects.filter(p => p.state === "sample_ready").length,
    running: projects.filter(p => p.state === "sample_running" || p.state === "full_running").length,
    needs_attention: projects.filter(p => p.state === "needs_attention").length,
    awaiting_agent: projects.filter(p => p.state === "awaiting_agent").length,
    complete: projects.filter(p => p.state === "complete").length,
    draft: projects.filter(p => p.state === "draft").length
  };
  const filtered = projects.filter(p => {
    if (libraryFilter === "all") return true;
    if (libraryFilter === "running") return p.state === "sample_running" || p.state === "full_running";
    return p.state === libraryFilter;
  });

  const filters = [
    ["all", "全部"],
    ["sample_ready", "待确认小样"],
    ["running", "制作中"],
    ...["needs_attention","awaiting_agent"].filter(key => counts[key]).map(key => [key, statusLabel[key]]),
    ["complete", "全片已生成"],
    ["draft", "仅草稿"]
  ];

  const seriesHtml = state.series.length
    ? `<div class="series-grid">${state.series.map(s => {
        const ip = state.ips.find(i => i.id === s.ip);
        return `<div class="panel series-card">
          <div class="series-card-head">
            ${ipAvatar(ip, "side-host-avatar")}
            <div class="grow"><b>${esc(s.name)}</b><span class="small">${esc(ip?.name || "未指定角色")}</span></div>
          </div>
          <div class="series-tags">
            <span class="tag">${esc(templateName(s.template))}</span>
            <span class="tag">${aspectLabel(s.aspect)}</span>
          </div>
          <div>${act("next-episode", "沿用配置做下一集", "btn sm primary", s.id, "plus")}</div>
        </div>`;
      }).join("")}</div>`
    : `<div class="empty">还没有固定栏目。在任意草稿的「镜头编辑」页点击「存为栏目」，即可一键沉淀主持人、模板与画幅。</div>`;

  return title("栏目与项目", "沿用固定栏目开新集，或打开历史项目审看小样与成片。", act("new-draft", "开始制作项目", "btn primary", "", "plus")) +
    `<section><div class="section-head"><h2>我的栏目</h2><span class="small">${state.series.length} 个固定栏目</span></div>${seriesHtml}</section>` +
    `<section class="section">
      <div class="section-head"><h2>全部项目</h2>${act("refresh", "刷新列表", "textlink", "", "refresh")}</div>
      <div class="filter-bar">
        <div class="filter-pills">${filters.map(([k, n]) =>
          `<button type="button" class="filter-pill ${libraryFilter === k ? "on" : ""}" data-act="filter-library" data-value="${k}">${n}<span>${counts[k]}</span></button>`
        ).join("")}</div>
      </div>
      ${renderProjectList(filtered, Infinity, libraryFilter === "all" ? "制作的项目会保存在这里。" : "当前筛选条件下暂无项目。", true)}
    </section>`;
}

// ==========================================================================
// Agent 与 API 页 (#agents)
// ==========================================================================

function agents() {
  const test = state.tests.find(t => t.id === "stdio");
  const clientsOk = clientOrder.filter(k => agentStatus(k).tone === "ok").length;
  const apisOk = apiOrder.filter(k => agentStatus(k).tone === "ok").length;

  const line = k => {
    const st = agentStatus(k);
    return `<div class="compact-agent">
      <div class="provider">${mark(k)}<div><b>${esc(providers[k].name)}</b></div></div>
      <span class="small protocol">${esc(providers[k].sub)}</span>
      <span class="state ${st.tone}">${esc(st.text)}</span>
      <div class="agent-row-actions">${hasPlanner(k) ? act("use-agent","选模型","textlink",k) : ""}${act("provider", "设置", "btn sm", k)}</div>
    </div>`;
  };

  const found = connectReport.length
    ? `<details class="scan-result" open><summary>本次自动连接结果（共检查 ${connectReport.length} 项）</summary>${connectReport.map(r => `<div><b>${esc(connectTitle(r.id))}</b><span>${esc(r.message)}</span></div>`).join("")}</details>`
    : "";

  return title("Agent 与 API", "自动识别本机支持的客户端与模型接口，按需委托分镜或四视图任务。", act("auto-connect", "一键连接 Agent 和 API", "btn primary", "", "plug")) +
    `<div class="metrics-strip">
      <div class="panel metric-box"><div><small>Agent 客户端</small><strong>${clientsOk} / ${clientOrder.length} 已配置</strong></div><span class="state ${clientsOk ? "ok" : "idle"}">${clientsOk ? "可用" : "待配置"}</span></div>
      <div class="panel metric-box"><div><small>模型与智能体 API</small><strong>${apisOk} / ${apiOrder.length} 已连接</strong></div><span class="state ${apisOk ? "ok" : "idle"}">${apisOk ? "就绪" : "按需接入"}</span></div>
      <div class="panel metric-box"><div><small>本机 MCP 服务</small><strong>${test ? `${test.tools.length} 个工具` : "尚未自检"}</strong></div>${act("probe", "自检握手", "btn sm", "", "refresh")}</div>
    </div>` +
    found +
    `<section class="section">
      <div class="section-head"><h2>Agent 客户端</h2>${act("provider", `通用 MCP 配置 ${icon("arrow")}`, "textlink", "other")}</div>
      <div class="list">${clientOrder.map(line).join("")}</div>
    </section>` +
    `<section class="section">
      <div class="section-head"><h2>模型与智能体 API</h2>${act("provider", "添加自定义 API", "textlink", "customapi", "plus")}</div>
      <div class="list">${apiOrder.map(line).join("")}</div>
    </section>` +
    `<section class="section" id="jobs-list">${taskPanel(state.jobs)}</section>`;
}

function providerDialog(k) {
  const p = providers[k], a = state.agents[k] || {}, receipt = state.receipts.find(r => r.id === k);
  let body = `<div class="connect-detail stack"><div class="provider">${mark(k)}<div><b>${esc(p.full)}</b><small>${esc(p.sub)}</small></div></div>`;
  if (apiPresets[k]) {
    body += `<p class="small">填写兼容接口。连接时读取模型列表，提交任务时才发送口播内容。</p>
      <label class="field">Base URL<input id="api-base" placeholder="https://…/v1" value="${esc(a.base || apiPresets[k][1])}"></label>
      <label class="field">模型标识（可留空自动选择）<input id="api-model" value="${esc(a.model || "")}"></label>
      <label class="field">API Key（本机免鉴权接口可留空）<input type="password" id="api-key" autocomplete="off"></label>
      <div>${act("save-api", "连接此 API", "btn primary", k)}</div>
      <span class="small">手动填写的密钥仅在本次服务运行期间使用，不会写入磁盘。</span>`;
  } else if (k === "doubao") {
    body += `<p class="small">本版对接你在火山方舟创建的智能体。填写 Bot ID 和 API Key 后，在草稿里明确提交一次。凭据只在本次服务运行期间使用。</p>
      <label class="field">Bot ID<input id="ark-bot" value="${esc(a.bot || "")}" placeholder="填写控制台中的智能体 ID"></label>
      <label class="field">API Key<input id="ark-key" type="password" autocomplete="off" placeholder="本次会话使用"></label>
      <div>${act("save-ark", "保存本次连接参数", "btn primary")}</div>
      <span class="small">豆包 App 的对话插件需要单独的开放平台接入。<a href="https://open.doubao.com/document" target="_blank" rel="noreferrer">豆包插件文档 ↗</a></span>`;
  } else {
    body += (k !== "other"
      ? `<div class="notice">${a.configured ? `本项目配置已写入。请在 ${esc(p.full)} 打开下面的项目目录，按客户端提示启用工具。` : "将连接配置写入这个项目的目录，只对打开该项目的客户端生效。"}</div>
         <div class="path">${esc(state.project)}</div>
         ${!a.configured ? `<div>${act("install-config", "启用本项目接入", "btn primary", k)}</div>` : ""}`
      : `<p class="small">在客户端的 MCP 设置中添加以下本机连接配置。</p>`) +
      `<details${k === "other" ? " open" : ""}><summary>查看连接配置</summary><pre>${esc(configText(k))}</pre>${act("copy-config", "复制配置", "btn sm", k)}</details>
       <div><span class="label">在客户端试一句</span><div class="notice" style="margin-top:6px">用 IP 创作台列出模板，然后查看分配给你的任务。</div></div>`;
  }
  if (k === "google") {
    body += `<span class="small">直接派分镜时，在草稿里选择「立即调用 CLI」。使用这台电脑已登录的 Antigravity。<a target="_blank" rel="noreferrer" href="https://antigravity.google/docs/cli/headless/">官方 CLI 说明 ↗</a></span>`;
  }
  body += `<span class="small">${receipt ? `最近一次实际调用回执 · ${timestamp(receipt.at)}` : "当前还没有这个接入端的实际调用回执。"}</span>` +
    (p.doc ? `<a class="textlink" target="_blank" rel="noreferrer" href="${p.doc}">官方接入说明 ↗</a>` : "") + `</div>`;
  modal(p.full, body);
}

function configText(k) {
  return typeof state.configs[k] === "string" ? state.configs[k] : JSON.stringify(state.configs[k], null, 2);
}

function templateDialog(id) {
  const t = state.templates.find(x => x.id === id);
  const hasExcerpt = id === "paper" && state.sample;
  const preview = hasExcerpt ? paperPlayer() : `<div class="dialog-art">${art(id)}</div>`;
  modal(t.name, `<div class="stack">
    ${preview}
    <p>${esc(t.description)}</p>
    <span class="small">${hasExcerpt ? "小智在「编排工坊」分派工单，节选自《Google AI Pro 与反重力》说话声波版。" : "用本期内容生成有声 MP4，确认小样后再出全片。"}</span>
    <div class="actions">
      ${act("start-template", "用这个模板做一集", "btn primary", id, "film")}
      ${id==="paper"?act("open-original-demo","看工作台原创小样","btn"):""}
    </div>
  </div>`);
}

// ==========================================================================
// 镜头编辑页 (#draft/:key)
// ==========================================================================

function rawDraft(d) {
  return !d.director && !d.planner && d.shots.some(s=>!["manual","agent"].includes(s.directionSource));
}

function editorView() {
  const d = draft;
  const raw=rawDraft(d);
  const lookId=new URLSearchParams(route().split("?")[1]).get("look");
  const fromLook=/^[a-f0-9]{32}$/.test(lookId||"");
  return title(d.title, `${raw ? "原始素材" : "镜头编辑"} · v${d.rev} · ${raw ? "待模型编导" : d.by} · ${aspectLabel(d.aspect)}`,
    `<div class="draft-menu">
      ${fromLook ? `<a class="btn primary" href="/lookbook.html?film=${lookId}">返回美术校样</a>` : act("proof-draft", raw ? "模型编导并制作小样" : "制作这版视频小样", "btn primary", "", "film")}
      ${act("assign", "交给 Agent", "btn", "", "plug")}
      ${act("series-modal", "存为栏目", "btn")}
      ${act("export", "导出分镜稿", "btn", "", "download")}
    </div>`) +
    `${d.director ? `<div class="notice"><b>${esc(templateName(d.template))} · 全片编导</b>　${esc(d.director.theme)}<br>${d.director.sourceCount} 段原话编为 ${d.shots.length} 镜</div>` : ""}
    <div class="editor">
      <section class="panel viewer">
        <div class="monitor-bar">
          <span class="monitor-pill">${esc(templateName(d.template))} · ${esc(d.aspect)}</span>
          <span id="live-preview-flag">${d.timed ? "原声时码" : "文稿估时"}</span>
        </div>
        <div class="stage-wrap" id="stage-wrap"></div>
        <div class="control-bar">
          <div class="row" style="gap:6px">
            ${act("prev-shot", icon("prev"), "btn sm", "", "")}
            ${act("play", `${icon("play")} 播放预演`, "btn sm lime")}
            ${act("next-shot", icon("next"), "btn sm", "", "")}
          </div>
          <span class="small mono" style="color:#d8e8dc" id="timer"></span>
          <input aria-label="分镜时间" id="scrub" type="range" min="0" step=".05" max="${duration()}">
        </div>
        <div class="monitor-foot">
          <span>${raw ? "原始素材按字幕定位，模型会跨字幕段安排画面。" : "用本镜的可执行指令预演角色、物件与动作"}</span>
          <span>共 ${d.shots.length} ${raw ? "段原话" : "镜"}</span>
        </div>
      </section>
      <section class="panel pad form">
        <div class="section-head" style="margin-bottom:0">
          <h2 class="subhead" style="font-size:17px">${raw?"全片素材拆分":"逐镜修改"}</h2>
          <span class="small">点击镜头即可定位并编辑</span>
        </div>
        <div class="shot-list" id="shot-list">${d.shots.map((a, i) =>
          `<button type="button" data-act="shot" data-value="${i}">
            <span class="code-num">${String(i + 1).padStart(2, "0")}</span>
            <span class="shot-text">${esc(a.directionSource==="agent" && a.direction?.title || a.text)}</span>
            <span class="shot-tags mono">${a.start.toFixed(1)}s · ${esc(motionNames[a.motion || "enter"] || "推入")}</span>
          </button>`
        ).join("")}</div>
        <div id="shot-form"></div>
        <div class="actions" style="justify-content:space-between">
          ${act("save-shot", "保存这一镜", "btn primary", "", "check")}
          <span class="small" id="shot-dirty-tip"></span>
        </div>
        <p class="form-error" id="page-error" role="alert"></p>
      </section>
    </div>`;
}

function duration() { return Math.max(draft.shots.at(-1).end, draft.media?.duration || 0); }

function currentShotPreview() {
  const base = draft.shots[activeShot];
  if (!shotDirty || !$("shot-text")) return base;
  return {
    ...base,
    ...shotPreviewPlan,
    text: $("shot-text").value,
    action: $("shot-action").value,
    side: $("shot-side").value,
    motion: $("shot-motion").value
  };
}

function paintStage(animate = false) {
  const s = currentShotPreview(), ip = draft.host, img = ip.views.front;
  if (rawDraft(draft) && draft.source==="video") {
    const wrap=$("stage-wrap");
    if (!$("source-preview")) wrap.innerHTML=`<div class="stage source-stage" style="--ar:${draft.aspect.replace(":","/")}"><video id="source-preview" src="/media/${esc(draft.media.file)}" preload="auto" muted playsinline></video><span class="source-legend">原视频素材</span></div>`;
    const video=$("source-preview");
    drawShotParts=t=>{if(video.readyState && Math.abs(video.currentTime-t)>.2)video.currentTime=t;};
    video.onloadedmetadata=()=>drawShotParts?.(clock);
    drawShotParts(clock);
    return;
  }
  const showText = !draft.timed || (clock >= s.start && clock < s.end);
  const ratio = /黑边|画布比例|九比十六/.test(draft.title+draft.shots.map(x => x.text).join("")) && /黑边|画布|横屏|竖屏|九比十六|画面边缘/.test(s.text);
  const directed = s.direction && (s.directionSource!=="preset" || !ratio);
  drawShotParts = null;
  $("stage-wrap").innerHTML = `<div class="stage ${esc(draft.template)} motion-${esc(s.motion || "enter")}${ratio ? " ratio-lesson" : ""}${draft.aspect === "16:9" ? " wide" : ""}${animate ? " animate" : ""}" style="--ar:${draft.aspect.replace(":", "/")}">
    <span class="stage-k">${esc(ip.name)}　/　${esc(draft.title)}</span>
    ${s.direction?.title ? `<div class="cue-card">${esc(s.direction.title)}</div>` : showText ? `<div class="cue-card">${esc(s.text)}</div>` : ""}
    ${directed ? '<div class="editor-directed" id="shot-parts"></div>' : ratio && showText ? `<div class="ratio-diagram ${activeShot === draft.shots.length - 1 ? "fixed-ratio" : ""}" aria-label="横竖画布比例示意"><div class="ratio-frame"><i></i></div><small>画布示意　${activeShot === draft.shots.length - 1 ? "9:16" : "16:9"}</small></div>` : ""}
    ${img ? `<img class="stage-host ${s.side}" src="${esc(img)}" alt="${esc(ip.name)}">` : ""}
    ${s.sourceCues ? '<span class="movement" id="preview-caption"></span>' : showText ? `<span class="movement">${esc(s.action)}</span>` : ""}
  </div>`;
  if (directed) {
    const timeline=ShotMotion.timeline(draft.shots,activeShot,s);
    const draw=draft.template==="paper"?PaperStage.mount($("shot-parts"),timeline.plan,draft.aspect==="9:16"):ShotMotion.mount($("shot-parts"),timeline.plan);
    drawShotParts=time=>{
      draw((time-timeline.start)/Math.max(.001,timeline.end-timeline.start));
      const cap=$("preview-caption");
      if (cap) {
        const p=(time-s.start)/Math.max(.001,s.end-s.start);
        cap.textContent=p<0 || p>=1 ? "" : (s.captions?.findLast(c=>c.at<=p)?.text ?? s.sourceCues.find(c=>time>=c.start && time<c.end)?.text ?? "");
      }
    };
    drawShotParts(clock);
  }
}

function directionSummary(shot) {
  const box=$("shot-direction-summary"), plan=shot.direction;
  if (!box || !plan) return;
  const prefix=shot.directionSource==="fallback" ? "这段描述采用所选代码动效。 " : "";
  box.textContent=prefix+plan.beats.map(b=>Math.round(100*b.at)+"–"+Math.round(100*b.until)+"% "+plan.objects[b.target].label+" · "+ShotMotion.labels[b.op]).join("　/　");
}

function directionInput() {
  const value=$("shot-direction")?.value.trim();
  if (!value) return undefined;
  try {
    const plan=JSON.parse(value);
    if (!plan || Array.isArray(plan) || typeof plan!=="object") throw Error();
    return plan;
  } catch { throw Error("逐镜指令需要有效的 JSON 对象。"); }
}

function previewEditedDirection() {
  const ticket=++previewTicket;
  clearTimeout(previewTimer);
  previewTimer=setTimeout(async()=>{
    if (ticket!==previewTicket || !$("shot-direction")) return;
    try {
      const shot=currentShotPreview();
      const result=await api("/api/shot/preview",{id:draft.id,rev:draft.rev,index:activeShot,text:shot.text,action:shot.action,side:shot.side,motion:shot.motion,direction:directionInput()});
      if (ticket!==previewTicket || !$("shot-direction")) return;
      shotPreviewPlan=result;
      directionSummary(result); paintStage(false);
    } catch (err) {
      if (ticket===previewTicket && $("shot-direction-summary")) $("shot-direction-summary").textContent=err.message;
    }
  },120);
}

function shotForm() {
  const s = draft.shots[activeShot];
  shotDirty = false;
  shotPreviewPlan=null; ++previewTicket; clearTimeout(previewTimer);
  $("shot-form").innerHTML = `<div class="form">
    <div class="field-head">
      <span class="tag mono">${rawDraft(draft) ? "原话" : "镜头"} ${String(activeShot + 1).padStart(2, "0")} · ${s.start.toFixed(1)} – ${s.end.toFixed(1)} s</span>
      <span class="small" id="shot-meta-live" ${rawDraft(draft)?"hidden":""}>${esc(sideNames[s.side] || s.side)} · ${esc(motionNames[s.motion || "enter"] || "推入")}</span>
    </div>
    ${s.purpose ? `<div class="notice"><b>本镜要讲清什么</b><p>${esc(s.purpose)}</p><b>画面设计</b><p>${esc(s.visual)}</p></div>` : ""}
    <label>${rawDraft(draft)?"本段原话":"本镜字幕"}<textarea id="shot-text" maxlength="${s.sourceCues?5000:500}">${esc(s.text)}</textarea></label>
    <div class="form" ${rawDraft(draft)?"hidden":""}>
    <label>画面动作<input id="shot-action" maxlength="220" value="${esc(s.action)}"></label>
    ${s.direction?`<label>画面构图<select id="shot-framing">${Object.entries({stage:"常规舞台",hero:"主物特写",cutaway:"展开结构",fork:"判断与分岔"}).map(([k,v])=>option(k,v,s.direction.framing||"stage")).join("")}</select></label>`:""}
    <details><summary>查看或编辑逐镜指令</summary>
      <p class="small" id="shot-direction-summary"></p>
      ${act("load-direction","载入本镜指令","textlink")}
      <label>自定义动作（可选）<textarea id="shot-direction" spellcheck="false" placeholder="留空可直接改画面动作，例如：让「信封」退回，让「印章」落下。"></textarea></label>
    </details>
    <div class="pair">
      <label>代码动效<select id="shot-motion">${Object.entries(motionNames).map(([k, n]) => option(k, n, s.motion || "enter")).join("")}</select></label>
      <label>主持人位置<select id="shot-side">${option("left", "画面左侧", s.side)}${option("right", "画面右侧", s.side)}${option("off", "暂时让出画面", s.side)}</select></label>
    </div>
    </div>
  </div>`;
  directionSummary(s);
  if ($("shot-dirty-tip")) $("shot-dirty-tip").textContent = "";
  $("shot-list").querySelectorAll("button").forEach((b, i) => b.classList.toggle("active", i === activeShot));
}

function paintTime() {
  if ($("timer")) {
    $("timer").textContent = `${seconds(clock)} / ${seconds(duration())}`;
    $("scrub").value = clock;
  }
}

let prevVisible = false;
function seek(t, editor = true) {
  clock = Math.max(0, Math.min(duration(), t));
  let index = draft.shots.findLastIndex(s => s.start <= clock);
  if (index < 0) index = 0;
  const cue = draft.shots[index], visible = !draft.timed || (clock >= cue.start && clock < cue.end);
  if (activeShot !== index || prevVisible !== visible || !$("stage-wrap").firstChild) {
    activeShot = index; prevVisible = visible;
    if (editor) shotForm();
    paintStage(true);
  }
  if (drawShotParts) drawShotParts(clock);
  paintTime();
}

function playLabel() {
  const b = app.querySelector('[data-act="play"]');
  if (b) b.innerHTML = icon(playing ? "pause" : "play") + (playing ? " 暂停" : " 播放预演");
}

function tick(now) {
  if (!playing) return;
  const dt = lastFrame ? (now - lastFrame) / 1000 : 0; lastFrame = now;
  seek(audio ? audio.currentTime : clock + dt);
  if (clock >= duration() - 0.03 || audio?.ended) { stop(); playLabel(); return; }
  raf = requestAnimationFrame(tick);
}

// ==========================================================================
// 视频审片页 (#film/:key)
// ==========================================================================

function filmStepper(st) {
  let s1 = "done", s2 = "pending", s3 = "pending";
  if (st === "sample_running") { s1 = "active"; }
  else if (st === "needs_attention" || st === "awaiting_agent" || st === "look_review") { s1 = "waiting"; }
  else if (st === "sample_failed") { s1 = "failed"; }
  else if (st === "sample_ready") { s1 = "done"; s2 = "active"; }
  else if (st === "full_running") { s1 = "done"; s2 = "done"; s3 = "active"; }
  else if (st === "full_failed") { s1 = "done"; s2 = "done"; s3 = "failed"; }
  else if (st === "complete") { s1 = "done"; s2 = "done"; s3 = "done"; }

  const steps = [
    [s1, "1", "制作有声小样", "分镜完成后自动渲染"],
    [s2, "2", "审看小样效果", "检查画面、声音和字幕"],
    [s3, "3", "输出完整成片", "确认后沿用原配置渲染"]
  ];
  return `<div class="stepper">${steps.map(([cls, num, name, sub]) =>
    `<div class="step-card ${cls}">
      <span class="step-badge">${cls === "done" ? "✓" : cls === "failed" || cls === "waiting" ? "!" : num}</span>
      <div><b>${name}</b><small>${sub}</small></div>
    </div>`
  ).join("")}</div>`;
}

function filmDuration(value) {
  const n = Math.max(0, Math.floor(value));
  if (n < 60) return n + " 秒";
  if (n < 3600) return Math.floor(n / 60) + " 分 " + n % 60 + " 秒";
  return Math.floor(n / 3600) + " 小时 " + Math.floor(n % 3600 / 60) + " 分";
}

function filmClock(value) {
  const d = new Date(value * 1000);
  const options = {hour:"2-digit", minute:"2-digit", second:"2-digit", hourCycle:"h23"};
  if (d.toDateString() !== new Date().toDateString()) Object.assign(options, {month:"2-digit", day:"2-digit"});
  return d.toLocaleString("zh-CN", options);
}

function watchingFilm(f) {
  return f.state.endsWith("_running") || ["needs_attention","awaiting_agent","look_review"].includes(f.state);
}

function activityPanel(f) {
  const warn = f.state === "needs_attention" || f.state === "awaiting_agent" || f.state.endsWith("_failed");
  return `<section class="film-activity${warn ? " attention" : ""}" aria-label="制作动态">
    <div class="activity-head"><div><span class="activity-caption">制作动态</span>
      <h3 id="activity-title" role="status"></h3></div><small id="activity-elapsed"></small></div>
    <ol id="production-steps" class="production-steps" aria-label="实际制作进度"></ol>
    <p id="activity-detail"></p><p id="activity-silence" hidden></p>
    <div id="activity-frames" hidden><span id="frame-count"></span><progress aria-label="当前渲染阶段的帧数"></progress></div>
    <div class="activity-foot"><details id="activity-history"><summary>查看制作记录</summary>
      <ol id="activity-events" aria-label="最近反馈在前"></ol></details><small id="activity-last"></small></div>
  </section>`;
}

function paintFilmActivity(f, offline = false) {
  const p = f.progress;
  if (!p || !$("activity-title")) return;
  const setText = (id, value) => { const el = $(id); if (el.textContent !== value) el.textContent = value; };
  const planning = f.state === "sample_running" && f.planPending && !f.planComplete;
  const worker = f.state.endsWith("_running") ? p.worker?.state || (planning ? "unknown" : "") : "";
  const workerTitles = {
    cli_alive:"编导进程仍在运行", render_alive:"渲染进程仍在运行", api_waiting:"本机正在等待编导 API 回复",
    unknown:planning ? "暂时无法确认编导是否仍在运行" : "暂时无法确认渲染进程是否仍在运行"
  };
  setText("activity-title", offline ? "正在重新连接工作台" : workerTitles[worker] || p.title);
  setText("activity-detail", p.detail);
  $("activity-detail").hidden = !p.detail;
  const live = f.state.endsWith("_running") || f.state === "awaiting_agent";
  const end = live ? p.now : p.lastAt;
  setText("activity-elapsed", (live ? "已用 " : "本次用时 ") + filmDuration(end - p.started));
  const age = Math.max(0, p.now - p.lastAt);
  const lastOutput = planning && p.lastOutputAt ? "上次分镜产出 " + filmClock(p.lastOutputAt) + " · " : "";
  setText("activity-last", lastOutput + "最近制作记录 " + filmClock(p.lastAt) + (live && age >= 5 ? " · " + filmDuration(age) + "前" : ""));
  const quiet = f.state.endsWith("_running") && age >= (p.silenceAfter || 45);
  const stages = $("production-steps");
  const stamp = JSON.stringify([p.steps, offline, quiet, worker]);
  if (stamp !== stages.dataset.stamp) {
    const names = {done:"已完成",active:"进行中",pending:"未开始",waiting:"等待中",stopped:"已停止"};
    const waitingLabel = offline ? "连接中断" : worker === "api_waiting" ? "等待 API 回复" : worker === "unknown" ? "状态待核实" : quiet && !worker ? "等待新进展" : "";
    stages.innerHTML = (p.steps || []).map((step, i) => {
      const active = step.state === "active";
      const stale = active && Boolean(waitingLabel);
      const label = stale ? waitingLabel : names[step.state];
      const count = Number.isFinite(step.done) && step.total > 0 ? ` · ${step.done}/${step.total}` : "";
      return `<li data-state="${stale ? "waiting" : esc(step.state)}" ${active ? 'aria-current="step"' : ""}><span class="node" aria-hidden="true">${step.state==="done"?"✓":step.state==="stopped"?"!":i+1}</span><div><b>${esc(step.label)}</b><small>${esc(label || "")}${count}</small></div></li>`;
    }).join("");
    stages.dataset.stamp = stamp;
  }
  const checked = p.worker?.checkedAt ? "最近核实 " + filmClock(p.worker.checkedAt) : "";
  let message = "";
  if (offline) message = "暂时连不上本机工作台，下面是上一次的制作记录。";
  else if (worker === "cli_alive" || worker === "render_alive") message = checked;
  else if (worker === "api_waiting") message = [checked, "服务端未提供模型运行状态。"].filter(Boolean).join(" · ");
  else if (quiet && !worker) message = "最近 " + filmDuration(age) + " 尚无新的制作记录。";
  $("activity-silence").classList.toggle("activity-notice", offline || (quiet && !worker));
  setText("activity-silence", message);
  $("activity-silence").hidden = !message;
  const badge = $("film-badge");
  badge.className = "state " + (offline ? "ready" : filmTone(f.state));
  setText("film-badge", offline ? "连接中断 · 显示上次状态" : statusLabel[f.state]);
  const frames = p.frames;
  $("activity-frames").hidden = !(frames && frames.total > 0);
  if (frames?.total) {
    const bar = $("activity-frames").querySelector("progress");
    bar.max = frames.total;
    bar.value = frames.done;
    setText("frame-count", frames.done + " / " + frames.total + " 帧");
  }
  const list = $("activity-events"), key = JSON.stringify(p.events);
  if (list.dataset.key !== key) {
    list.innerHTML = p.events.slice().reverse().map(e => `<li><time>${esc(filmClock(e.at))}</time><span>${esc(e.label)}</span></li>`).join("");
    list.dataset.key = key;
  }
}

function reviewView() {
  if (film.state === "output_deleting") {
    return title(film.title, "本版文件尚未清理完毕。关闭占用文件的播放器后可继续删除。", link("library","返回项目列表","btn sm","back")) +
      act("remove-output","删除成片","btn",film.id,"trash");
  }
  const f = film, full = f.state === "complete", url = full ? f.fullUrl : f.sampleUrl, working = f.state.endsWith("_running");
  const width = f.width || (f.aspect === "16:9" ? 1280 : 720);
  const height = f.height || (f.aspect === "16:9" ? 720 : 1280);
  const meta = `${aspectLabel(f.aspect)} · ${width} × ${height} · 30 fps` + (f.planner ? " · 分镜 " + plannerName(f.planner) : "");
  const term = full ? "完整视频" : "视频小样";
  const bad = f.state.endsWith("_failed");
  let elapsedFrames = 0;
  const ranges = !full && url && (f.sampleSegments || []).map(seg => {
    const offset = elapsedFrames / 30;
    elapsedFrames += seg.endFrame - seg.startFrame;
    return act("sample-seek", `第 ${Number(seg.shot)} 镜 · 原片 ${seconds(seg.startFrame/30)}`, "btn sm", offset, "play");
  }).join("");

  const content = url
    ? `<div class="theater"><video class="proof-video ${width < height ? "vertical" : "horizontal"}" src="${esc(url)}" controls playsinline preload="metadata" aria-label="${term}"></video></div>${ranges ? `<nav class="sample-chapters" aria-label="小样片段"><b>小样选段</b>${ranges}</nav>` : ""}`
    : "";

  let reviewControls = "";
  let primaryControls = "";
  let secondaryControls = "";
  if (f.canDeleteOutput) secondaryControls += act("remove-output","删除成片","btn",f.id,"trash");
  if (f.hasLookboard) {
    secondaryControls+=`<a class="btn" href="/lookbook.html?film=${encodeURIComponent(f.id)}">查看分镜画面</a>`;
  }
  if (f.planPending) {
    if (f.current && f.progress.canRetryAgent) primaryControls += act("retry-modal", "重试未完成的委托", "btn primary", f.assignment, "refresh");
    if (f.current && f.progress.canChoosePlanner) primaryControls += act("resume-auto", "选择自动执行模型", "btn primary", "", "plug");
    secondaryControls += link("agents", "查看模型委托", "btn");
    if (f.assignment && !f.planComplete) secondaryControls += act("cancel-task","取消委托","textlink",f.assignment);
  }
  if (!full && f.sampleUrl && f.current && !working) {
    reviewControls += act("approve-film", bad ? "按已确认小样重试全片" : "确认小样，生成全片", "btn primary", "", "check");
  }
  if (f.state === "sample_ready" && f.sampleUrl) {
    reviewControls += act("revise-film", "让 AI 重做小样", "btn revise-proof", "", "refresh");
  }
  if (bad && !f.sampleUrl) {
    primaryControls += act("retry-film", "重新制作小样", "btn primary", "", "refresh");
  }
  if (!f.current && f.draft && f.state!=="look_review") {
    primaryControls += act("latest-proof", "制作最新版本的小样", "btn primary", "", "film");
  }
  if (url) {
    const dlCls = full ? "btn primary" : "btn";
    const dlBtn = `<a class="${dlCls}" href="${esc(url)}" download="${esc(f.title + (full ? "-全片" : "-小样") + ".mp4")}">${icon("download")}下载${term}</a>`;
    if (full) primaryControls += dlBtn;
    else secondaryControls += dlBtn;
  }
  if (f.draft && !working && !f.planPending) secondaryControls += link("draft/" + f.draft, "调整镜头", "btn", "edit");
  if (f.draft && !working && !f.planPending) secondaryControls += act("aspect-variant", "更改输出画幅", "btn");

  const previous = f.revision && state.films.find(item => item.id === f.revision.parentId);
  const revisionNote = f.revision ? `<div class="revision-note"><details>
      <summary>本次修改意见</summary><p>${esc(f.revision.prompt)}</p></details>
      ${previous ? link("film/" + previous.id, "查看上一版", "btn sm", "back") : ""}</div>` : "";
  const decisions = reviewControls ? `<div class="review-decisions" role="group" aria-label="审看小样后选择">${reviewControls}</div>` : "";
  return title(f.title, meta, link("library", "返回项目列表", "btn sm", "back")) +
    filmStepper(f.state) +
    `<section class="film-review panel pad">
      <div class="section-head" style="margin-bottom:0">
        <h2>${term}</h2>
        <span id="film-badge" class="state ${filmTone(f.state)}">${esc(statusLabel[f.state])}</span>
      </div>
      ${revisionNote}
      ${f.state === "full_running" || f.state === "full_failed" ? activityPanel(f) + content + decisions : content + decisions + activityPanel(f)}
      ${(primaryControls || secondaryControls || f.sampleUrl) ? `<div class="review-bar">
        ${f.sampleUrl ? `<div class="review-info"><span>小样 ${f.sampleSeconds.toFixed(1)} 秒 · 全片 ${f.total.toFixed(1)} 秒</span></div>` : ""}
        <div class="actions">${primaryControls}${secondaryControls}</div>
      </div>` : ""}
      ${!f.current ? `<div class="notice warn">草稿已有修改，生成全片前请制作最新版本的小样。</div>` : ""}
      <p class="form-error" id="page-error"></p>
    </section>`;
}

function revisionSubmitState() {
  const form = $("sample-revision");
  if (!form) return;
  const hasFeedback = Boolean($("revision-prompt").value.trim());
  $("revision-submit").disabled = dialog.getAttribute("aria-busy") === "true" || !hasFeedback || !readPlanner("revision", false);
}

function reviseSampleDialog(source) {
  const targets = [...clientOrder, ...apiOrder].filter(hasPlanner);
  const target = targets.includes(source.planner?.target) ? source.planner.target : defaultPlanner();
  const fields = targets.length ? `<div class="pair">
      <label>编导来源<select id="revision-target">${targets.map(k => option(k, providers[k].full, target)).join("")}</select></label>
      <div id="revision-model-box" data-parent-target="${esc(source.planner?.target)}" data-parent-model="${esc(source.planner?.model)}" aria-live="polite"></div>
    </div><div class="small" id="revision-model-help"></div>` :
    `<p class="small">重做小样需要先连接一个能自动编导的模型。 ${link("agents", "连接 Agent 或 API", "textlink")}</p>`;
  modal("让 AI 重做小样", `<form class="form" id="sample-revision">
    <label>修改意见<textarea id="revision-prompt" rows="4" maxlength="2000" required autofocus
      placeholder="例如：第 1 镜标题缩成一行，人物移到左下角；第 12 镜用两张卡片演示任务交接。"></textarea></label>
    ${fields}
    <p class="small">AI 会根据本版分镜和你的意见生成新小样。原版仍可播放，新版审看通过后再生成全片。</p>
    <div class="actions"><button type="submit" id="revision-submit" class="btn primary" disabled>${icon("refresh")}提交并重做小样</button>
      ${act("close", "取消", "btn")}</div>
  </form>`);
  const form = $("sample-revision");
  let lastBody = "", request = "";
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if ($("revision-submit").disabled) return;
    const feedback = $("revision-prompt").value.trim();
    if (!feedback) return;
    const planner = readPlanner("revision");
    const body = {id:source.id, rev:source.rev, sampleHash:source.sampleHash, prompt:feedback, planner, confirmed:true};
    const serialized = JSON.stringify(body);
    if (serialized !== lastBody) { lastBody = serialized; request = crypto.randomUUID(); }
    const submit = $("revision-submit");
    dialog.setAttribute("aria-busy", "true");
    form.inert = true;
    dialog.querySelector(".close").disabled = true;
    submit.textContent = "正在提交…";
    submit.disabled = true;
    $("modal-error").textContent = "";
    try {
      const next = await api("/api/film/revise", {...body, request}, {signal:AbortSignal.timeout(30000)});
      if (form.isConnected && dialog.open && route() === "film/" + source.id) {
        closeModal();
        go("film/" + next.id);
      }
      note("已提交修改意见，可以在项目列表查看新小样");
      await refresh();
    } catch (err) {
      if (form.isConnected && dialog.open) showError(err.name === "TimeoutError" ? Error("工作台尚未返回提交结果。可用相同意见再次提交以查询这次任务。") : err);
    } finally {
      if (form.isConnected) {
        dialog.removeAttribute("aria-busy");
        form.inert = false;
        dialog.querySelector(".close").disabled = false;
        submit.innerHTML = icon("refresh") + "提交并重做小样";
        revisionSubmitState();
      }
    }
  });
  if (targets.length) loadModelField("revision", target, "direct");
}

function watchFilm(key, turn) {
  if (!watchingFilm(film)) return;
  filmTimer = setTimeout(async () => {
    if (turn !== routeTurn) return;
    try {
      const next = await api("/api/film/" + key, undefined, {signal: AbortSignal.timeout(8000)});
      if (turn !== routeTurn) return;
      const changed = ["state","current","assignment","planComplete","planPending","sampleUrl","fullUrl"].some(k => film[k] !== next[k])
        || film.progress?.canChoosePlanner !== next.progress?.canChoosePlanner;
      if (next.state !== film.state && (next.state==="needs_attention" || next.state.endsWith("_failed"))) {
        note("制作已停止 · " + (next.progress.detail || next.progress.title));
      }
      film = next;
      if (changed) shell("film", reviewView());
      paintFilmActivity(film);
      if (changed && !watchingFilm(next)) await refresh();
    } catch {
      if (turn === routeTurn) paintFilmActivity(film,true);
    }
    if (turn === routeTurn) watchFilm(key, turn);
  }, film.state === "needs_attention" ? 3500 : 1000);
}

// ==========================================================================
// 委托弹窗与路由渲染
// ==========================================================================

function assignDialog(key, makeFilm=false, resume=false) {
  const targets=makeFilm ? [...clientOrder,...apiOrder].filter(hasPlanner) : Object.keys(providers);
  if (!targets.length) {
    modal("连接自动编导模型",`<div class="stack"><p>可以使用本机 Codex、Antigravity 或已接入的模型 API 自动制作小样。</p>${link("agents","打开 Agent 与 API","btn primary")}</div>`);
    return;
  }
  const preferred=resume && hasPlanner(film.planner?.target) ? film.planner.target : defaultPlanner();
  modal(resume ? "继续制作这版小样" : makeFilm ? "选择模型并制作小样" : "委托 Agent 编导全片",
    `<div class="stack">
      <p class="small">${resume?"沿用这期已经整理好的素材和转写，选好模型即可继续。":"模型先拆解整期素材，再按所选风格分批编导。每批通过校验后会保存。"}</p>
      <label class="field">执行端<select id="assign-target">${targets
        .map(k => option(k, providers[k].full, preferred)).join("")}</select></label>
      ${makeFilm?"":`<label class="field" id="mode-row">委托方式<select id="assign-mode"><option value="direct">立即调用 CLI</option><option value="queue">在客户端通过 MCP 领取</option></select></label>`}
      <div id="assign-model-box" aria-live="polite"></div><div id="assign-model-help" class="small"></div>
      <div id="assign-info" class="notice"></div>
      <div class="actions">${act("send-task", "", "btn primary", (resume?"resume/":makeFilm?"proof/":"draft/") + key)}${act("close", "取消", "btn")}</div>
    </div>`);
  assignInfo();
}

function assignInfo() {
  const k = $("assign-target").value, b = dialog.querySelector('[data-act="send-task"]');
  const googleText = (k === "google" || k === "codex");
  const makeFilm=!$("mode-row");
  if (!makeFilm) $("mode-row").hidden = !googleText;
  const mode = makeFilm || k === "doubao" || apiPresets[k] ? "direct" : googleText ? $("assign-mode").value : "queue";
  loadModelField("assign", k, mode);
  if (k === "doubao" || apiPresets[k]) {
    $("assign-info").textContent = "将把本期台词发给所选接口，按你的账户规则计费。音视频原文件保留在本机。";
    b.textContent = "发送到 " + providers[k].name;
  } else if (googleText && mode === "direct") {
    $("assign-info").textContent = "通过本机 CLI 提交本期文字，使用当前 " + providers[k].name + " 账户额度。";
    b.textContent = "发送到 " + providers[k].name;
  } else {
    $("assign-info").textContent = "任务先保存到本机。在 " + providers[k].full + " 中说「领取 IP 创作台任务并交回」，客户端才会读取这项委托。";
    b.textContent = "放入该 Agent 的任务队列";
  }
  if (makeFilm) b.textContent="自动编导并制作小样";
}

async function render() {
  const turn = ++routeTurn;
  clearTimeout(filmTimer);
  clearTimeout(taskTimer);
  stop(); audio = null; closeModal();
  const [requested, key] = route().split("/");
  let area = requested;
  if (area === "film" && key) {
    try {
      const result = await api("/api/film/" + encodeURIComponent(key));
      if (turn !== routeTurn) return;
      film = result;
      shell("film", reviewView());
      paintFilmActivity(film);
      watchFilm(key, turn);
    } catch (err) {
      if (turn === routeTurn) shell("library", title("项目未能打开", err.message, link("library", "返回项目列表", "btn")));
    }
  } else if (area === "draft" && key) {
    try {
      const item = await api("/api/draft/" + encodeURIComponent(key));
      if (turn !== routeTurn) return;
      draft = item;
      activeShot = Math.max(0, Math.min(item.shots.length-1, Number.parseInt(route().split("/")[2],10) || 0));
      clock = activeShot ? item.shots[activeShot].start : 0;
      shell("draft", editorView());
      shotForm(); paintStage(); paintTime();
      if (draft.media) { audio = new Audio("/media/" + draft.media.file); if (clock) audio.currentTime=clock; }
    } catch (err) {
      if (turn === routeTurn) shell("library", title("草稿未能打开", err.message, link("library", "返回项目列表", "btn")));
    }
  } else {
    const pages = { home, ip: characters, library, agents, create: compose };
    if (!Object.hasOwn(pages, area)) area = "home";
    if (area === "create" && key && hasPlanner(key)) {
      if (!build) newBuild();
      build.plannerTarget = key;
      modelPreference("agent",key);
      history.replaceState(null, "", "#create");
    }
    shell(area, pages[area]());
    if (area==="agents" && key==="tasks") {
      $("all-task-details").open=true;
      requestAnimationFrame(()=>$("all-task-details")?.scrollIntoView({block:"nearest"}));
    }
    if (area==="ip" || area==="agents") watchTasks(turn);
    if (area === "create") loadModelField("build", build.plannerTarget, state.agents[build.plannerTarget]?.planMode || "local");
  }
  window.scrollTo(0, 0);
}

// ==========================================================================
// 上传与交互事件处理
// ==========================================================================

function uploadLimitLabel(group) {
  const bytes = state.uploadLimits[group];
  return bytes >= 1e9 ? (bytes / 1e9) + " GB" : (bytes / 1e6) + " MB";
}

async function upload(file, kind) {
  const group = kind === "image" ? "image" : "media";
  if (file.size > state.uploadLimits[group]) throw Error(`文件超过 ${uploadLimitLabel(group)} 上限。`);
  return api("/api/upload?" + new URLSearchParams({ kind, name: file.name }), null, {
    method: "POST",
    headers: { "X-Studio-Request": "1", "Content-Type": "application/octet-stream" },
    body: file
  });
}

async function handleSourceFile(file) {
  if (!file || !build) return;
  uploading = true;
  note("正在保存素材到本机…");
  try {
    captureBuild();
    const target = build, kind = build.source;
    const r = await upload(file, kind);
    if (build === target && build.source === kind) {
      build.media = r;
      if (!build.title) build.title = file.name.replace(/\.[^.]+$/, "");
      if (route() === "create") await render();
      note("素材已就绪");
    }
  } catch (err) {
    showError(err);
  } finally {
    uploading = false;
  }
}

async function action(name, value, el) {
  if (name === "close") { closeModal(); return; }
  if (name === "remove-output") {
    const f = route()==="film/"+value ? film : state.films.find(item=>item.id===value);
    if (!f?.canDeleteOutput) throw Error("成片状态已变化，请刷新项目列表。");
    modal("删除这版成片？",`<div class="stack"><p><b>${esc(f.title)}</b> · ${aspectLabel(f.aspect)}${f.rev ? " · v"+esc(f.rev) : ""}</p><p class="small">将从磁盘永久删除本版完整视频、小样和渲染文件，并从项目列表移除。上传的原素材、草稿和其他版本会保留。</p><div class="actions">${act("close","保留成片","btn")}${act("confirm-remove-output","确认删除成片","btn proof-danger",value)}</div></div>`);
    return;
  }
  if (name === "confirm-remove-output") {
    const player = route()==="film/"+value && document.querySelector(".proof-video");
    if (player) { player.pause(); player.removeAttribute("src"); player.load(); }
    await api("/api/film/delete-output",{id:value,confirmed:true});
    closeModal(); await refresh();
    if (route()==="library") await render(); else go("library");
    note("成片及本版生成文件已删除");
    return;
  }
  if (name === "remove-proof") {
    const f = state.films.find(item => item.id === value);
    if (!f?.deleteMode) throw Error("制作状态已变化，请刷新项目列表。");
    const effects = f.deleteMode === "cancel" ? "将同时取消这次分镜委托。" : f.deleteMode === "stop" ? "确认后会立即移出小样列表，后台释放文件后自动清理。" : "";
    const keep = f.state === "complete" ? "删除后，列表里仍可打开完整成片。" : "这版会从项目列表消失。原素材和草稿保存在本机。";
    modal("删除这版小样？",`<div class="stack"><p><b>${esc(f.title)}</b> · ${aspectLabel(f.aspect)} · ${timestamp(f.updated)}</p><p class="small">${effects}${keep}</p><div class="actions">${act("close","保留小样","btn")}${act("confirm-remove-proof","确认删除","btn proof-danger",f.id+"|"+f.deleteMode)}</div></div>`);
    return;
  }
  if (name === "confirm-remove-proof") {
    const [id, mode] = value.split("|");
    await api("/api/film/delete-sample",{id,mode,confirmed:true});
    closeModal(); await refresh(); await render(); note("这版小样已删除"); return;
  }
  if (name === "use-agent") {
    if (!build) newBuild();
    build.plannerTarget = value;
    modelPreference("agent",value);
    go("create");
    return;
  }
  if (name === "refresh-models") {
    const box = $(value + "-model-box");
    if (box) await loadModelField(value,box.dataset.target,box.dataset.mode,true);
    return;
  }
  if (name === "new-draft") { newBuild(value || currentIp); go("create"); return; }
  if (name === "show-template") { templateDialog(value); return; }
  if (name === "sample") { modal(paperExcerpt.title, paperPlayer()); return; }
  if (name === "sample-seek") {
    const player = document.querySelector(".proof-video");
    if (player) { player.currentTime = Number(value); await player.play(); }
    return;
  }
  if (name === "open-original-demo") {
    const vertical = value === "return-receipt";
    const selected = vertical ? "return-receipt" : "recording-headroom";
    modal(vertical ? "回执怎样回到发件人" : "给录音留点余量", `<div class="stack">
      <div class="actions">${act("open-original-demo","横屏 · 录音电平",vertical?"btn":"btn primary","recording-headroom")}
        ${act("open-original-demo","竖屏 · 回执流转",vertical?"btn primary":"btn","return-receipt")}</div>
      <video class="video" controls playsinline preload="metadata" src="/sample/${selected}.mp4" style="max-height:52vh"></video>
      ${act("recreate-original","用同一段口播重新制作","btn primary",selected)}</div>`);
    return;
  }
  if (name === "recreate-original") {
    const example=await api("/api/examples/" + (value==="return-receipt" ? "return-receipt" : "recording-headroom"));
    newBuild(example.ip,null,example.template);
    Object.assign(build,example,{plannerTarget:"local",selectedPlanner:null,demo:true});
    closeModal();
    if(route()==="create")await render();else go("create");
    return;
  }
  if (name === "start-template") { newBuild(currentIp, null, value); go("create"); return; }
  if (name === "pick-template") { captureBuild(); build.template = value; await render(); return; }
  if (name === "pick-build-ip") { captureBuild(); build.ip = value; await render(); return; }
  if (name === "toggle-build-opt") { captureBuild(); build[value] = !build[value]; await render(); return; }
  if (name === "source") { captureBuild(); if (value !== build.source) build.media = null; build.source = value; await render(); return; }
  if (name === "use-example") {
    captureBuild();
    build.text = state.example;
    if (!build.title) build.title = "为什么竖屏视频会有黑边？";
    await render();
    note("已填入示例口播稿");
    return;
  }
  if (name === "build") {
    captureBuild();
    if (build.source === "text" && !build.text.trim()) throw Error("请先写一段口播，或点击「试用示例口播」。");
    if (build.source !== "text" && !build.media) throw Error("请先上传录音或视频素材。");
    const t = build.title.trim() || build.text.trim().slice(0, 25) || build.media.name.slice(0, 60);
    const planner = readPlanner("build");
    if (!planner && !build.demo) throw Error("请选择编导模型。未接入时，可从「Agent 与 API」连接现有客户端。");
    if (planner && $("share-frames")?.checked) planner.shareFrames=true;
    const {plannerTarget, selectedPlanner, ...input} = build;
    const job = await api("/api/film/start", { ...input, title: t, media: build.media?.id, planner, localTemplate:!planner && !!build.demo, confirmed: Boolean(planner) });
    currentIp = build.ip; build = null; await refresh(); go("film/" + job.id); return;
  }
  if (name === "proof-draft" || name === "latest-proof") {
    const d = name === "proof-draft" ? draft : await api("/api/draft/" + film.draft);
    if (rawDraft(d)) {
      const pending=state.jobs.find(j=>j.key===d.id && j.rev===d.rev && j.filmId && j.canCancel);
      if (pending) { go("film/"+pending.filmId); return; }
      assignDialog(d.id,true); return;
    }
    const j = await api("/api/film/start", { draft: d.id, rev: d.rev, sampleMode: name === "latest-proof" ? film.sampleMode || "highlights" : "highlights", request: crypto.randomUUID() });
    await refresh(); go("film/" + j.id); return;
  }
  if (name === "approve-film") {
    await api("/api/film/approve", { id: film.id, rev: film.rev, sampleHash: film.sampleHash, confirmed: true });
    await render(); return;
  }
  if (name === "revise-film") { reviseSampleDialog(film); return; }
  if (name === "retry-film") {
    const j = await api("/api/film/retry", { id: film.id, request: crypto.randomUUID() });
    await refresh(); go("film/" + j.id); return;
  }
  if (name === "aspect-variant") {
    const next = film.aspect === "16:9" ? "9:16" : "16:9";
    modal("更改输出画幅", `<div class="stack"><p class="small">当前为 ${aspectLabel(film.aspect)}。切换后保留原项目，使用相同内容另做一版 ${aspectLabel(next)} 小样。</p><div class="actions">${act("create-variant", `制作 ${aspectLabel(next)} 小样`, "btn primary", next)}${act("close", "取消", "btn")}</div></div>`);
    return;
  }
  if (name === "create-variant") {
    const d = await api("/api/draft/" + film.draft);
    const j = await api("/api/film/start", { draft: d.id, rev: d.rev, aspect: value, sampleMode: film.sampleMode || "highlights", request: crypto.randomUUID() });
    await refresh(); go("film/" + j.id); return;
  }
  if (name === "add-ip") { ipEdit = { id: "", name: "", bio: "", look: "", tone: "", views: {} }; await render(); return; }
  if (name === "switch-ip" || name === "open-ip") { currentIp = value; ipEdit = structuredClone(state.ips.find(i => i.id === value)); go("ip"); return; }
  if (name === "save-ip" || name === "character-task") {
    captureIp();
    if (!ipEdit.name.trim()) throw Error("请先填写角色名。");
    const artist=name==="character-task"?characterRoute():null;
    if (artist && !ipEdit.look.trim() && !ipEdit.views.front) throw Error("请导入母图或描述角色外观。");
    const out = await api("/api/ip", ipEdit);
    const scroll=window.scrollY;
    ipEdit = structuredClone(out); currentIp = out.id;
    if (artist) {
      const job=await api("/api/character/start",{id:out.id,...artist});
      expandedRoles.add(out.id);
      await refresh();
      ipEdit=structuredClone(state.ips.find(x=>x.id===out.id)||out);
      await render();
      window.scrollTo(0,scroll);
      $("role-task-details")?.scrollIntoView({block:"nearest"});
      if (job.status==="待领取") handoff(job);
    } else { await refresh(); await render(); window.scrollTo(0,scroll); note("角色档案已保存到本机"); }
    return;
  }
  if (name==="claim-task" || name==="retry-character" || name==="client-character") {
    const job=await api("/api/task/claim",{id:value,retry:name!=="claim-task",client:name==="client-character"});
    await refreshTasks();
    if (job.claimedVia!=="cli") handoff(job);
    return;
  }
  if (name==="cancel-task") {
    await api("/api/task/cancel",{id:value});
    if (route().startsWith("film/")) { await refresh(); await render(); }
    else await refreshTasks();
    note("这条任务已取消"); return;
  }
  if (name==="task-handoff") {
    if (route().startsWith("film/")) await refresh();
    const job = state.jobs.find(j=>j.id===value);
    if (job) handoff(job);
    return;
  }
  if (name==="copy-task") { await navigator.clipboard.writeText($("task-instruction").value); note("已复制领取指令"); return; }
  if (name === "filter-library") { libraryFilter = value; await render(); return; }
  if (name === "provider") { providerDialog(value); return; }
  if (name === "auto-connect") {
    const oldHtml = el.innerHTML;
    el.textContent = "正在识别并连接…";
    try {
      connectReport = await api("/api/connect", {});
      await refresh(); await render(); note("连接结果已更新");
    } finally { el.innerHTML = oldHtml; }
    return;
  }
  if (name === "save-api") {
    const r = await api("/api/model-api", { target: value, base: $("api-base").value, model: $("api-model").value, key: $("api-key").value });
    await refresh(); await render(); note(r.message); return;
  }
  if (name === "install-config") {
    await api("/api/config", { target: value });
    await refresh(); await render(); providerDialog(value); note("项目连接配置已写入"); return;
  }
  if (name === "copy-config") { await navigator.clipboard.writeText(configText(value)); note("已复制连接配置"); return; }
  if (name === "save-ark") {
    await api("/api/ark", { bot: $("ark-bot").value, key: $("ark-key").value });
    await refresh(); await render(); note("本次会话的连接参数已保存"); return;
  }
  if (name === "probe") {
    el.textContent = "自检中…";
    await api("/api/probe", {});
    await refresh(); await render(); note("本地 MCP 已返回工具清单与模板"); return;
  }
  if (name === "refresh") { await refresh(); if (route() === "ip") ipEdit = null; await render(); note("状态已刷新"); return; }
  if (name === "retry-modal") {
    if (route().startsWith("film/")) await refresh();
    const job = state.jobs.find(j => j.id === value);
    if (!job || job.status !== "待核对") { await render(); note("委托状态已更新"); return; }
    modal("重新提交这一单", `<div class="stack"><p class="small">${esc(job.note)}</p><p class="small">确认已核对上一次请求后，按原版本将本期文字再次发送给 ${esc(providers[job.target].full)}，使用对应账户额度。</p><div class="actions">${act("retry-job", "已核对，重新发送", "btn primary", value)}${act("close", "取消", "btn")}</div></div>`);
    return;
  }
  if (name === "retry-job") { await api("/api/retry", { id: value, confirmed: true }); await refresh(); await render(); note("已重新提交，请等待回执"); return; }
  if (name === "next-episode") { newBuild(currentIp, state.series.find(s => s.id === value)); go("create"); return; }
  if (name === "shot") {
    stop(); playLabel(); activeShot = Number(value); clock = draft.shots[activeShot].start;
    if (audio) audio.currentTime = clock;
    shotForm(); paintStage(true); paintTime(); return;
  }
  if (name === "prev-shot" || name === "next-shot") {
    const next = name === "prev-shot" ? Math.max(0, activeShot - 1) : Math.min(draft.shots.length - 1, activeShot + 1);
    if (next !== activeShot) {
      stop(); playLabel(); activeShot = next; clock = draft.shots[activeShot].start;
      if (audio) audio.currentTime = clock;
      shotForm(); paintStage(true); paintTime();
    }
    return;
  }
  if (name === "play") {
    if (playing) { stop(); playLabel(); return; }
    if (clock >= duration() - 0.08) seek(0);
    if (audio) { audio.currentTime = clock; await audio.play(); }
    playing = true; lastFrame = 0; playLabel(); raf = requestAnimationFrame(tick); return;
  }
  if (name === "load-direction") {
    $("shot-direction").value=JSON.stringify(currentShotPreview().direction,null,2);
    return;
  }
  if (name === "save-shot") {
    stop(); playLabel();
    draft = await api("/api/shot", {
      id: draft.id, rev: draft.rev, index: activeShot,
      text: $("shot-text").value, action: $("shot-action").value,
      side: $("shot-side").value, motion: $("shot-motion").value, direction:directionInput()
    });
    shotDirty = false;
    await refresh(); shell("draft", editorView()); shotForm(); paintStage(true); paintTime();
    note("已保存这一镜 · v" + draft.rev); return;
  }
  if (name === "assign") { stop(); playLabel(); assignDialog(draft.id); return; }
  if (name === "resume-auto") { assignDialog(film.id,true,true); return; }
  if (name === "send-task") {
    const [kind, id] = value.split("/"), target = $("assign-target").value;
    const mode = kind !== "draft" || target === "doubao" || apiPresets[target] ? "direct" : (target === "google" || target === "codex") ? $("assign-mode").value : "queue";
    if (target !== "other" && !(["google", "codex"].includes(target) && mode === "direct") && !state.agents[target]?.configured) {
      providerDialog(target); note("先完成这个执行端的接入，再回来委托"); return;
    }
    const planner = readPlanner("assign");
    if (kind==="resume") {
      await api("/api/film/auto-plan",{id,rev:film.rev,planner,confirmed:true});
      await refresh();await render();return;
    }
    if (kind==="proof") {
      const d=await api("/api/draft/"+id);
      const j=await api("/api/film/start",{draft:id,rev:d.rev,planner,confirmed:true,request:crypto.randomUUID()});
      await refresh();go("film/"+j.id);return;
    }
    const result = await api("/api/queue", { kind, id, target, mode, model:planner.model, confirmed: mode === "direct" });
    await refresh(); go("agents/tasks"); note("任务状态 · " + result.status); return;
  }
  if (name === "series-modal") {
    modal("存为固定栏目", `<div class="form"><label>栏目名<input id="series-name" maxlength="45" placeholder="例如：剪辑急救室"></label><p class="small">保留本集的主持人、画面模板与画幅，下一集直接换口播内容。</p><div class="actions">${act("save-series", "保存栏目", "btn primary")}${act("close", "取消", "btn")}</div></div>`);
    return;
  }
  if (name === "save-series") { await api("/api/series", { draft: draft.id, name: $("series-name").value }); await refresh(); go("library"); note("栏目已保存"); return; }
  if (name === "export") {
    const blob = new Blob([JSON.stringify(draft, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob), a = document.createElement("a");
    a.href = url; a.download = draft.title.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_") + "-分镜-v" + draft.rev + ".json";
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 1500); note("分镜稿 JSON 已导出"); return;
  }
}

function showError(err) {
  const target = dialog.open ? $("modal-error") : $("page-error");
  if (target) target.textContent = err.message; else note(err.message);
}

document.addEventListener("click", async e => {
  const el = e.target.closest("[data-act]");
  if (!el || el.disabled) return;
  if (uploading) { note("图片或素材正在存入本机，请稍候"); return; }
  if (dialog.open && $("modal-error")) $("modal-error").textContent = "";
  else if ($("page-error")) $("page-error").textContent = "";
  const label = el.innerHTML;
  el.disabled = true;
  try { await action(el.dataset.act, el.dataset.value, el); }
  catch (err) { if (el.dataset.act === "probe") el.innerHTML = label; showError(err); }
  finally { el.disabled = false; }
});

document.addEventListener("change", async e => {
  const el = e.target;
  if (el.id === "build-planner") {
    captureBuild();
    build.plannerTarget = el.value;
    modelPreference("agent",el.value);
    await render();
    return;
  }
  if (el.name==="sample-mode") { updateBuildSummary();return; }
  if (el.id==="shot-framing") {
    try {
      const plan=directionInput() || currentShotPreview().direction;
      $("shot-direction").value=JSON.stringify({...plan,framing:el.value},null,2);
      shotDirty=true;
      previewEditedDirection();
    } catch (err) { showError(err); }
    return;
  }
  if (el.id==="character-target") { await setCharacterModel(); return; }
  if (el.id === "revision-target") { await loadModelField("revision", el.value, "direct"); return; }
  if (el.id === "build-model" || el.id === "assign-model" || el.id === "character-model" || el.id === "revision-model") {
    modelChanged(el.id.split("-")[0], true);
    return;
  }
  if (el.id === "assign-target" || el.id === "assign-mode") { assignInfo(); return; }
  if (el.name === "build-aspect") { updateBuildSummary(); return; }
  if (el.id === "shot-motion" || el.id === "shot-side") {
    if (playing) { stop(); playLabel(); }
    shotDirty = true;
    if ($("shot-dirty-tip")) $("shot-dirty-tip").textContent = "实时预演中 · 记得点击保存";
    if ($("shot-meta-live")) $("shot-meta-live").textContent = `${sideNames[$("shot-side").value] || $("shot-side").value} · ${motionNames[$("shot-motion").value] || "推入"}`;
    paintStage(true);
    if (el.id==="shot-motion") previewEditedDirection();
    return;
  }
  if (el.type !== "file" || !el.files?.length) return;
  const file = el.files[0];
  if (el.dataset.slot) {
    uploading = true; el.disabled = true;
    try {
      captureIp();
      const editing = ipEdit, r = await upload(file, "image");
      editing.views[el.dataset.slot] = r.url;
      if (route() === "ip" && ipEdit === editing) await render();
      note("视角图已导入，点击「保存角色档案」后生效");
    } catch (err) { showError(err); }
    finally { uploading = false; el.disabled = false; }
  } else if (el.id === "source-file") {
    el.disabled = true;
    await handleSourceFile(file);
    el.disabled = false;
  }
});

// 拖拽上传支持
document.addEventListener("dragover", e => {
  const dz = e.target.closest("#media-dropzone");
  if (!dz) return;
  e.preventDefault();
  dz.classList.add("drag-over");
});
document.addEventListener("dragleave", e => {
  const dz = e.target.closest("#media-dropzone");
  if (!dz) return;
  dz.classList.remove("drag-over");
});
document.addEventListener("drop", async e => {
  const dz = e.target.closest("#media-dropzone");
  if (!dz) return;
  e.preventDefault();
  dz.classList.remove("drag-over");
  const file = e.dataTransfer?.files?.[0];
  if (file && !uploading) await handleSourceFile(file);
});

document.addEventListener("input", e => {
  const id = e.target.id;
  if (id === "revision-prompt") { revisionSubmitState(); return; }
  if (id === "build-model-id" || id === "assign-model-id" || id === "character-model-id") {
    modelChanged(id.split("-")[0], true);
    return;
  }
  if (id === "scrub") {
    stop(); playLabel(); seek(Number(e.target.value));
    if (audio) audio.currentTime = clock;
    return;
  }
  if (id === "build-text") {
    const { chars, estSec } = estimateScript(e.target.value);
    if ($("script-stats")) $("script-stats").textContent = `${chars} 字${estSec ? ` · 约 ${estSec} 秒` : ""}`;
    updateBuildSummary();
    return;
  }
  if (id === "build-title") { updateBuildSummary(); return; }
  if (id === "shot-action" || id === "shot-text" || id === "shot-direction") {
    if (playing) { stop(); playLabel(); }
    shotDirty = true;
    if ($("shot-dirty-tip")) $("shot-dirty-tip").textContent = "实时预演中 · 记得点击保存";
    paintStage(false);
    previewEditedDirection();
  }
});

window.addEventListener("hashchange", () => { captureBuild(); captureIp(); render(); });
document.addEventListener("toggle",e=>{
  if (!e.target.isConnected) return;
  if (e.target.id==="character-settings" && e.target.open && !$("character-model-box").dataset.target) setCharacterModel();
  if (e.target.id==="role-task-details" && ipEdit?.id) {
    if (e.target.open) expandedRoles.add(ipEdit.id); else expandedRoles.delete(ipEdit.id);
  }
},true);

async function boot() {
  try {
    await refresh();
    const active = state.tests.find(item => item.id === "studio-server");
    if (active?.apiVersion >= 13 && /^http:\/\/127\.0\.0\.1:\d+$/.test(active.url) && active.url !== location.origin) {
      location.replace(active.url + location.search + location.hash);
      return;
    }
    if ((state.apiVersion || 0) < 13) {
      throw Error("请双击项目里的「打开工作台.cmd」载入新版。");
    }
    await Promise.all(["/model-picker.js","/shot-motion.js","/paper-set.js","/paper-stage.js","/task-panel.js"].map(src => new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = () => reject(Error("模型选择组件未载入，请刷新工作台。"));
      document.head.append(script);
    })));
    currentIp = state.ips[0].id;
    await render();
  } catch (err) {
    app.innerHTML = `<div class="fatal panel"><h1>工作台未能载入</h1><p class="small" style="margin-top:8px">${esc(err.message)}</p></div>`;
  }
}

boot();

let checkingTasks = false;
setInterval(async () => {
  if (checkingTasks || !state || dialog.open || document.hidden) return;
  const area = route().split("/")[0];
  if (area==="film" || (area!=="agents" && !(state.films || []).some(f => f.state.endsWith("_running") || f.state==="awaiting_agent"))) return;
  checkingTasks = true;
  try {
    const latest = await api("/api/state");
    if (route().split("/")[0] !== area || dialog.open) return;
    const paused = latest.films.find(f => (f.state==="needs_attention" || f.state.endsWith("_failed")) &&
      state.films.some(old=>old.id===f.id && old.state!==f.state));
    const changed = area==="agents"
      ? JSON.stringify([latest.jobs,latest.receipts]) !== JSON.stringify([state.jobs,state.receipts])
      : JSON.stringify(latest.films.map(f=>[f.id,f.state])) !== JSON.stringify(state.films.map(f=>[f.id,f.state]));
    if (area==="agents" || area==="home" || area==="library") {
      state=latest;
      if (changed) { const y=scrollY;await render();window.scrollTo(0,y); }
    } else { state.films=latest.films; }
    if (paused) note("《"+paused.title+"》制作已暂停，可在项目列表查看原因。");
  } catch {}
  finally { checkingTasks = false; }
}, 5000);
