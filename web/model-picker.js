"use strict";

const clientModelValue = "__client_selected_model__";

function modelPreference(key, value) {
  try {
    const storageKey = "ipstudio.planner." + key;
    if (value !== undefined) localStorage.setItem(storageKey, value);
    return localStorage.getItem(storageKey) || "";
  } catch { return ""; }
}

function hasPlanner(target) {
  const a = state.agents[target];
  return Boolean(a?.planMode === "direct" && (a.configured || (a.detected && clientOrder.includes(target))));
}

function defaultPlanner() {
  const saved = modelPreference("agent");
  return hasPlanner(saved) ? saved : ["codex",...clientOrder,...apiOrder].find(hasPlanner) || "local";
}

function plannerName(route) {
  if (!route?.target) return "本机模板";
  const model = route.reportedModel || route.model || (route.mode === "queue" ? "客户端当前模型" : "客户端默认模型");
  return (providers[route.target]?.name || route.target) + " · " + model;
}

function buildPlannerFields() {
  const targets = [...clientOrder, ...apiOrder].filter(hasPlanner);
  return `<div class="planner-fields">
    <div class="pair">
      <label>自动编导来源<select id="build-planner">${targets.map(k => option(k,providers[k].full,build.plannerTarget)).join("")}${(build.demo || !targets.length) ? option("local",build.demo ? "本机模板演示" : "请先连接可自动执行的模型",build.plannerTarget) : ""}</select></label>
      <div id="build-model-box" aria-live="polite"></div>
    </div>
    <div class="small" id="build-model-help"></div>
    ${build.source==="video" && (build.plannerTarget==="codex" || apiPresets[build.plannerTarget]) ? `<label class="share-frames"><input id="share-frames" type="checkbox" ${build.shareFrames?"checked":""}> 同时把原视频关键帧交给模型参考</label>` : ""}
  </div>`;
}

function readPlanner(scope, required = true) {
  const box = $(scope + "-model-box");
  if (box?.dataset.target === "local") return null;
  const select = $(scope + "-model");
  if (!box || box.dataset.ready !== "yes" || !select) {
    if (required) throw Error("请等待模型目录加载，或点击刷新模型。");
    return null;
  }
  const manual = box.dataset.mode === "queue" && select.value === clientModelValue;
  const model = manual ? $(scope + "-model-id").value.trim() : select.value;
  if (!model && (manual || box.dataset.mode === "direct")) {
    if (required) throw Error(manual ? "请填写客户端里选用的模型标识。" : "请从目录中选择一个模型。");
    return null;
  }
  return { target: box.dataset.target, mode: box.dataset.mode, model };
}

function modelChanged(scope, save) {
  const box = $(scope + "-model-box");
  if (!box) return;
  const custom = $(scope + "-model-id");
  if (custom) custom.hidden = $(scope + "-model").value !== clientModelValue;
  const choice = readPlanner(scope, false);
  if (choice && save) modelPreference(choice.target + "." + choice.mode, choice.model);
  if (scope === "build" && build) {
    build.selectedPlanner = choice;
    updateBuildSummary();
  }
  if (scope === "revision") revisionSubmitState();
}

async function loadModelField(scope, target, mode, refresh = false) {
  const box = $(scope + "-model-box"), help = $(scope + "-model-help");
  if (!box) return;
  const ticket = Symbol();
  box.ticket = ticket;
  Object.assign(box.dataset, {target, mode, ready: "no"});
  if (scope === "revision") revisionSubmitState();
  if (scope === "build") build.selectedPlanner = null;
  const selectId = scope + "-model";
  const stub = label => `<label>模型<select id="${selectId}" disabled><option>${label}</option></select></label>`;
  if (target === "local") {
    box.innerHTML = stub(build?.demo ? "本机模板演示" : "请先选择编导模型");
    help.innerHTML = build?.demo ? "将按此示例的本机模板渲染。" : link("agents","连接 Agent 或 API","textlink");
    modelChanged(scope, false);
    return;
  }
  box.innerHTML = stub("正在读取模型…");
  help.textContent = "";
  if (scope === "build") updateBuildSummary();
  const reload = act("refresh-models","刷新模型","textlink",scope,"refresh");
  try {
    const query = new URLSearchParams({target, mode});
    if (refresh) query.set("refresh","1");
    const result = await api("/api/models?" + query);
    if (!box.isConnected || box.ticket !== ticket) return;
    const parentModel = box.dataset.parentTarget === target && box.dataset.parentModel;
    const saved = parentModel || modelPreference(target + "." + mode);
    let options, extra = "";
    if (result.kind === "client") {
      const selected = saved ? clientModelValue : "";
      options = option("", "跟随客户端当前模型", selected) + option(clientModelValue, "指定客户端模型…", selected);
      extra = `<input id="${scope}-model-id" aria-label="指定客户端模型标识" maxlength="180" placeholder="填写客户端显示的准确型号" value="${esc(saved)}" ${saved ? "" : "hidden"}>`;
      help.textContent = scope === "character" ? "在客户端领取任务，生成的图片会自动进入角色素材。" : "在客户端里选择型号并领取委托，交回时可以回报实际型号。";
    } else {
      const selected = saved || result.default;
      const found = result.models.some(m => m.id === selected);
      options = (!found ? option("", saved ? "上次型号已不可用，请重选" : "请选择模型", "") : "") +
        result.models.map(m => option(m.id, m.label, selected)).join("");
      if (result.kind === "bound") {
        help.textContent = "豆包使用此智能体绑定的模型。可在方舟更改绑定，或在连接设置中更换 Bot ID。";
      } else {
        const localApi = /^https?:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?=[:/]|$)/i.test(state.agents[target]?.base || "");
        const usage = localApi ? "由本机接口处理。" : "使用该账户额度。";
        help.innerHTML = scope==="character" ? `通过本机 CLI 启动所选 Agent，使用角色设定及母图制作视图。${reload}` : scope==="revision" ?
          `将修改意见和原分镜交给所选模型，${usage} ${reload}` : `${esc(result.source)}。制作时将本期文字交给该模型安排镜头，${usage} ${reload}`;
      }
    }
    box.innerHTML = `<label>模型<select id="${selectId}">${options}</select></label>${extra}`;
    box.dataset.ready = "yes";
    modelChanged(scope, false);
  } catch (err) {
    if (!box.isConnected || box.ticket !== ticket) return;
    box.innerHTML = stub("目录未载入");
    help.innerHTML = esc(err.message) + " " + reload;
  }
}
