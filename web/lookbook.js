"use strict";
const $=id=>document.getElementById(id);
const key=new URLSearchParams(location.search).get("film");
const labels=["开场","讲解难点","判断与结果"];
let draft, frame, shot, span, draw, clock=0, raf=0, previous=0;
const write=(id,value)=>{$(id).textContent=value;};
function stop(){cancelAnimationFrame(raf);raf=previous=0;write("play","播放本镜动作");}
function seek(t){
  clock=Math.min(1,Math.max(0,t));
  const time=shot.start+span*clock;
  draw(time);
  $("scrub").value=Math.round(clock*1000);
  write("clock",(span*clock).toFixed(1)+" / "+span.toFixed(1)+" 秒");
  const spoken=shot.captions?.findLast(c=>c.at<=clock)?.text ?? shot.sourceCues?.find(c=>time>=c.start && time<c.end)?.text ?? shot.text;
  write("subtitle",spoken);
}
function select(i){
  stop();
  frame=draft.director.art.frames[i];shot=draft.shots[frame.shot-1];span=Math.max(.01,shot.end-shot.start);
  for(const [n,b] of [...$("frames").children].entries())b.setAttribute("aria-pressed",String(n===i));
  write("counter","第 "+frame.shot+" 镜　/　"+draft.shots.length+" 镜");
  write("focus",frame.focus);write("before",frame.before);write("after",frame.after);
  write("headline",shot.direction.title||shot.purpose);
  $("screen").className=[draft.template,draft.aspect==="9:16"?"portrait":"",shot.side==="right"?"right":"",$("blind").checked?"blind":""].join(" ");
  $("screen").dataset.framing=shot.direction.framing || "stage";
  $("host").hidden=shot.side==="off";$("host").src=draft.host.views.front;
  $("edit").href="/#draft/"+draft.id+"/"+(frame.shot-1)+"?look="+key;
  const timeline=ShotMotion.timeline(draft.shots,frame.shot-1), area=$("stage");
  const painter=draft.template==="paper"?PaperStage.mount(area,timeline.plan,draft.aspect==="9:16"):ShotMotion.mount(area,timeline.plan);
  draw=t=>painter((t-timeline.start)/Math.max(.01,timeline.end-timeline.start));
  seek(0);
}
function tick(now){
  if(previous) seek(clock+(now-previous)/1000/span);
  previous=now;
  if(clock>=1)stop();else raf=requestAnimationFrame(tick);
}
async function load(){
  if(!/^[a-f0-9]{32}$/.test(key||""))throw Error("请从视频审片页打开本期美术校样。");
  const res=await fetch("/api/film/"+key+"/look");
  draft=await res.json();if(!res.ok)throw Error(draft.error);
  $("back").href="/#film/"+key;write("title",draft.title);write("theme",draft.director.theme);
  const art=draft.director.art;write("motif",art.motif);write("light",art.light);write("blocking",art.host);
  write("credit",draft.host.name+"　/　"+({paper:"立体纸艺剧场",editorial:"现代图文",poster:"活力海报"})[draft.template]);
  for(const [i,f] of art.frames.entries()){
    const b=document.createElement("button");b.textContent=labels[i]+" · "+(draft.shots[f.shot-1].direction.title||("第 "+f.shot+" 镜"));
    b.onclick=()=>select(i);$("frames").append(b);
  }
  $("review").hidden=$("bible").hidden=false;$("accept").hidden=!draft.canAccept;
  write("status","可执行美术校样 · v"+draft.rev+" · 静音检查构图与动作");
  $("play").onclick=()=>{if(raf){stop();return;}if(clock>=1)seek(0);write("play","暂停动作");raf=requestAnimationFrame(tick);};
  $("scrub").oninput=()=>{stop();seek(Number($("scrub").value)/1000);};
  $("blind").onchange=()=>$("screen").classList.toggle("blind",$("blind").checked);
  $("accept").onclick=async()=>{
    $("accept").disabled=true;
    try{
      const r=await fetch("/api/film/accept-look",{method:"POST",headers:{"Content-Type":"application/json","X-Studio-Request":"1"},body:JSON.stringify({id:key,rev:draft.rev,confirmed:true})});
      if(!r.ok)throw Error((await r.json()).error);
      location.assign("/#film/"+key);
    }catch(e){write("error",e.message);$("accept").disabled=false;}
  };
  select(0);
}
load().catch(err=>write("error",err.message));
