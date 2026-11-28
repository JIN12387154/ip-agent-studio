"use strict";

let taskTimer;
let roleBase;
const expandedRoles = new Set();

function characterAgent() {
  const saved = modelPreference("character-agent");
  const ready = clientOrder.filter(k => state.agents[k]?.configured || state.agents[k]?.autoCharacter);
  return ready.includes(saved) || saved === "other" ? saved : ready.find(k => state.agents[k].autoCharacter) || ready[0] || "other";
}

function characterSettings() {
  const target = characterAgent();
  const options = [...clientOrder.filter(k => state.agents[k]?.configured || state.agents[k]?.autoCharacter), "other"];
  return `<details class="character-settings" id="character-settings"><summary>${esc(providers[target].name)} · 模型设置</summary>
    <div class="character-fields"><label>制作 Agent<select id="character-target">${options.map(k=>option(k,providers[k].full,target)).join("")}</select></label>
    <div id="character-model-box"></div><small id="character-model-help"></small></div></details>`;
}

function setCharacterModel() {
  const target=$("character-target").value;
  modelPreference("character-agent",target);
  $("character-settings").querySelector("summary").textContent=providers[target].name+" · 模型设置";
  return loadModelField("character", target, state.agents[target]?.autoCharacter ? "direct" : "queue");
}

function characterRoute() {
  const target=$("character-target").value;
  const mode=state.agents[target]?.autoCharacter ? "direct" : "queue";
  if ($("character-settings").open) return {target, model:readPlanner("character").model};
  return {target, model:modelPreference(target+"."+mode)};
}

function taskState(job) {
  if (job.status==="已领取" && job.claimedVia==="cli") return "正在出图";
  if (job.status==="已领取" && job.claimedVia==="handoff") return "等待客户端执行";
  if (job.status==="已交回" && job.kind==="ip") return "已填入素材";
  return job.status;
}

function jobButtons(job) {
  const button=(name,label,cls="textlink")=>act(name,label,cls,job.id);
  const actions=[];
  if (job.filmId && (job.status==="待领取" || job.status==="已领取")) actions.push(link("film/"+job.filmId,"查看制作进度","btn sm"));
  if (!job.filmId && job.status==="待领取") actions.push(button("claim-task","领取任务","btn sm"));
  if (!job.filmId && job.status==="已领取" && job.claimedVia!=="cli") actions.push(button("task-handoff","领取指令"));
  if (job.status==="待核对" && job.claimedVia==="cli") {
    actions.push(button("retry-character","重试制作"),button("client-character","交给客户端"));
  } else if (job.status==="待核对" && job.mode==="direct") {
    actions.push(button("retry-modal","核对后重试"));
  }
  if (job.canCancel) actions.push(button("cancel-task","取消任务","task-cancel textlink"));
  return actions.join("");
}

function taskRows(jobs, local) {
  if (!jobs.length) return '<p class="small task-empty">还没有委托任务。</p>';
  // Keep the in-context tray small. The full history remains on the Agent page.
  const lastDone=local && jobs.find(j=>!j.canCancel);
  const lastStale=local && jobs.find(j=>j.status==="原版本已更新");
  const shown=local ? jobs.filter(j=>j===lastDone || j===lastStale || (j.canCancel && j.status!=="原版本已更新")) : jobs;
  const history=shown.length<jobs.length ? link("agents/tasks","查看全部委托","textlink") : "";
  return shown.map(j=>`<div class="task-line" data-job="${esc(j.id)}">
    <div class="grow"><b>${esc(local ? providers[j.target].name : j.title)}</b>
      <small>${esc(local ? (j.reportedModel || j.model || "客户端默认模型") : plannerName(j)+" · "+(j.kind==="ip"?"角色四视图":"逐镜动作"))} · ${timestamp(j.created)}</small>
      ${j.note?`<small>${esc(j.note)}</small>`:""}</div>
    <div class="task-controls"><span class="state ${jobTone(j.status)}">${esc(taskState(j))}</span>${jobButtons(j)}
    ${local?"":j.kind==="ip"?act("open-ip","看角色","textlink",j.key):link("draft/"+j.key,"看草稿","textlink")}</div></div>`).join("")+history;
}

function countJobs(jobs) {
  const active=jobs.filter(j=>j.canCancel && j.status!=="原版本已更新");
  return active.length ? active.length+" 项待处理" : jobs.length+" 条记录";
}

function taskPanel(jobs, local=false) {
  if (local && !jobs.length) return "";
  return `<details class="task-panel ${local?"role-tasks":"all-tasks"}" id="${local?"role-task-details":"all-task-details"}"
      ${local && expandedRoles.has(ipEdit.id)?"open":""}>
    <summary><span>${local?"四视图任务":"委托任务"}</span><small data-task-count>${countJobs(jobs)}</small></summary>
    <div data-task-rows>${taskRows(jobs,local)}</div><div data-task-handoff></div></details>`;
}

function repaintTasks() {
  const local=Boolean($("role-taskbar"));
  const root=local?$("role-taskbar"):$("jobs-list");
  if (!root) return;
  const jobs=local?state.jobs.filter(j=>j.kind==="ip" && j.key===ipEdit.id):state.jobs;
  const details=root.querySelector("details");
  if (!details || (local && !jobs.length)) {
    root.innerHTML=taskPanel(jobs,local);
    return;
  }
  const body=details.querySelector("[data-task-rows]");
  const markup=taskRows(jobs,local);
  if (body._markup!==markup) {body.innerHTML=markup;body._markup=markup;}
  details.querySelector("[data-task-count]").textContent=countJobs(jobs);
  const help=details.querySelector("[data-task-handoff]");
  if (help.dataset.job && !jobs.some(j=>j.id===help.dataset.job && j.canCancel && j.status!=="原版本已更新")) help.replaceChildren();
}

function receiveCharacter(ip) {
  if (!ip || ipEdit?.id!==ip.id) return;
  const old=roleBase?.id===ip.id ? roleBase : state.ips.find(x=>x.id===ip.id);
  if (!old || old.rev===ip.rev) return;
  captureIp();
  // Keep in-progress typing and manual uploads while an Agent delivers new images.
  let conflict=false;
  for (const field of ["name","look","tone","bio"]) {
    if (ipEdit[field]===old[field]) {
      ipEdit[field]=ip[field];
      if ($("ip-"+field)?.value!==ip[field]) $("ip-"+field).value=ip[field];
    } else if (ip[field]!==old[field] && ip[field]!==ipEdit[field]) conflict=true;
  }
  for (const key of Object.keys(slotNames)) {
    if (ipEdit.views[key]===old.views[key]) {
      if (ip.views[key]) ipEdit.views[key]=ip.views[key];
      else delete ipEdit.views[key];
    } else if (ip.views[key]!==old.views[key] && ip.views[key]!==ipEdit.views[key]) conflict=true;
  }
  if (!conflict && ipEdit.rev===old.rev) ipEdit.rev=ip.rev;
  const listed=state.ips.find(x=>x.id===ip.id);
  if (listed) Object.assign(listed,ip);
  roleBase=structuredClone(ip);
  $("ip-view-tiles").innerHTML=viewTiles(ipEdit);
  const count=Object.keys(slotNames).filter(k=>ipEdit.views[k]).length;
  $("ip-view-count").textContent=count+" / 4";
  $("ip-view-progress").style.width=(25*count)+"%";
  const make=document.querySelector('[data-act="character-task"]');
  if (make) make.innerHTML=icon("plug")+(count===4?"重新制作视图":"制作四视图");
  if (ipEdit.views.front && $("ip-portrait")) $("ip-portrait").innerHTML=`<div class="portrait-box"><img src="${esc(ipEdit.views.front)}" alt="当前角色母图"></div>`;
}

let pollTicket=0;
async function refreshTasks() {
  const turn=routeTurn, ticket=++pollTicket;
  const key=route()==="ip" ? ipEdit?.id : "";
  const next=await api("/api/tasks"+(key?"?ip="+encodeURIComponent(key):""));
  if (turn!==routeTurn || ticket!==pollTicket || (key && key!==ipEdit?.id)) return;
  receiveCharacter(next.ip);
  state.jobs=next.jobs;
  repaintTasks();
}

function watchTasks(turn) {
  clearTimeout(taskTimer);
  taskTimer=setTimeout(async()=>{
    if (turn!==routeTurn) return;
    try { if (!document.hidden && !uploading) await refreshTasks(); }
    catch { /* The next poll retries a temporarily unavailable local service. */ }
    if (turn===routeTurn) watchTasks(turn);
  },1600);
}

function handoff(job) {
  const model=job.model ? "，使用模型 "+job.model+"，在 model_used 回报该型号" : "";
  const instruction="请使用本项目的 ip-studio MCP，调用 claim_assignment 领取任务 "+job.id+model+
    (job.kind==="ip"?"。按 requestedViews 绘制视图，把图片按英文视角名存入 deliverTo，工作台会自动填入角色素材。":"。按任务要求完成逐镜指令并调用 deliver_storyboard 交回。");
  const body=`<div class="task-instruction"><p class="small">在 ${esc(providers[job.target].name)} 打开项目 ${esc(state.project)}，发送这条指令。</p>
    <textarea id="task-instruction" aria-label="领取指令" rows="3" readonly>${esc(instruction)}</textarea>${act("copy-task","复制领取指令","btn sm")}</div>`;
  const inline=$("role-task-details")?.querySelector("[data-task-handoff]");
  if (inline) {inline.dataset.job=job.id;inline.innerHTML=body;}
  else modal("在 "+providers[job.target].name+" 领取任务",body);
}
