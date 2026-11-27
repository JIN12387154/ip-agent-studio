"use strict";

// The editor and the exported film call the same renderer with a shot-relative clock.
const ShotMotion = (() => {
  const labels = {reveal:"入场",focus:"聚焦",flip:"翻开","slide-left":"左移","slide-right":"右移",
    progress:"推进",block:"暂停",return:"回传",complete:"完成",stamp:"盖章",tick:"转动"};
  const faces = {
    terminal:'<rect x="4" y="5" width="56" height="35" rx="4"/><path d="M5 14h54M12 21l6 4-6 4m12 0h9m-8 13h16"/>',
    folder:'<path d="M4 13h19l5 5h30v23H5z"/><path d="M5 22h55l-6 19H5z"/>',
    phone:'<rect x="19" y="2" width="27" height="44" rx="5"/><path d="M26 8h12m-8 32h6m-12-13 5-6 6 2 7-9"/>',
    beacon:'<path d="M13 36h38v6H13zM19 34V22a13 13 0 0 1 26 0v12zM32 2v4M9 11l5 3m41-3-5 3"/>',
    microphone:'<rect x="24" y="3" width="16" height="27" rx="8"/><path d="M18 21a14 14 0 0 0 28 0M32 36v8m-10 0h20"/>',
    slider:'<rect x="15" y="3" width="34" height="42" rx="3"/><path d="M31 9v30m-7-17h15v6H24z"/>',
    reel:'<circle cx="32" cy="24" r="19"/><circle cx="32" cy="24" r="5"/><path d="m21 13 7 7m16-8-8 9m7 13-8-7m-15 8 8-8"/>',
    card:'<rect x="9" y="9" width="47" height="32" rx="3"/><path d="M16 18h24m-24 8h14"/>',
    ticket:'<path d="M6 12h52v8a5 5 0 0 0 0 10v8H6v-8a5 5 0 0 0 0-10z"/><path d="M43 13v23m-28-15h18m-18 8h12"/>',
    envelope:'<path d="M5 11h54v29H5z"/><path d="m6 13 26 17 26-17M6 39l17-15m35 15L41 24"/>',
    stamp:'<path d="M16 32h32l6 7H10zM23 31l3-10c-12-15 24-15 12 0l3 10z"/><path d="M11 43h42"/>',
    dial:'<path d="M6 36a26 26 0 0 1 52 0z"/><path d="m13 28 4 2m3-13 3 4m9-9v5m12 1-3 4m11 6-4 2"/><g class="dir-needle"><path d="m32 35 15-13"/><circle cx="32" cy="35" r="2"/></g>'
  };
  const clamp = n => Math.max(0, Math.min(1,n));
  const element = (tag,cls) => Object.assign(document.createElement(tag), {className:cls});

  function buildProp(obj) {
    const box=element("div","dir-card"), caption=element("b","dir-label"), stage=element("div","dir-prop-stage");
    const prop=element("div","dir-prop"), bar=element("div","dir-track"), fill=element("i","dir-fill"), status=element("small","dir-status");
    caption.textContent=obj.label;
    prop.innerHTML='<svg viewBox="0 0 64 48" aria-hidden="true">'+(faces[obj.kind] || faces.card)+'</svg>';
    bar.append(fill); stage.append(prop); box.append(caption,stage,bar,status);
    return {box,prop,fill,status,needle:prop.querySelector(".dir-needle")};
  }

  function stateAt(events, time, initial) {
    const state={alpha:events[0]?.op==="reveal"?0:1,x:0,y:0,angle:0,flip:0,scale:1,fill:initial??0,track:initial!==undefined,flag:"",status:""};
    for (const cue of events) {
      if (time < cue.at) break;
      const p=clamp((time-cue.at)/(cue.until-cue.at)), smooth=p*p*(3-2*p), wave=Math.sin(Math.PI*p);
      switch(cue.op) {
        case "reveal": state.alpha=smooth; state.y=18*(1-smooth); break;
        case "focus": state.scale=1+.15*wave; break;
        case "flip": state.flip=180*smooth; state.y=-12*wave; break;
        case "slide-left": state.x-=30*smooth; break;
        case "slide-right": state.x+=30*smooth; break;
        case "tick": state.angle+=110*smooth; break;
        case "progress":
          state.fill+=(cue.value-state.fill)*smooth; state.track=true; state.flag="working";
          state.status=Math.round(state.fill*100)+"%"; break;
        case "block":
          if (cue.value!==undefined) state.fill+=(cue.value-state.fill)*smooth;
          state.track=true; state.flag="blocked"; state.status="暂停"; state.x+=3*Math.sin(4*Math.PI*p)*(1-p); break;
        case "return":
          state.x-=52*smooth; state.y=-14*wave; state.flag="returning"; state.status=p<1?"回传中":"已送回"; break;
        case "complete":
          state.fill+=(1-state.fill)*smooth; state.track=true; state.flag="done"; state.status=p<1?"验收中":"已完成"; break;
        case "stamp":
          state.y=p<.55?-20*(1-smooth):7*Math.sin((p-.55)/.45*Math.PI);
          state.press=p<.55?p/.55:Math.max(0,1-(p-.55)/.45);
          state.scale=1+.14*wave; state.flag="stamped"; state.status=p<.55?"":"已盖章"; break;
      }
    }
    return state;
  }

  function transfers(layer, links, points) {
    const ns="http://www.w3.org/2000/svg";
    const make=(tag,attrs,parent)=>{ const el=document.createElementNS(ns,tag); for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);parent.append(el);return el; };
    const tracks=(links||[]).map(link=>{
      const [x,y]=points[link.from], [u,v]=points[link.to], mid=(x+u)/2, top=Math.max(16,Math.min(y,v)-64);
      const group=make("g",{"class":"transfer"},layer);
      make("path",{d:`M${x} ${y} Q${mid} ${top} ${u} ${v}`,fill:"none",stroke:"#c8874d","stroke-width":3,"stroke-dasharray":"6 5"},group);
      const dot=make("circle",{r:7,fill:"#f1bd64",stroke:"#684829","stroke-width":2},group);
      const label=make("text",{x:mid,y:(y+2*top+v)/4-9,"text-anchor":"middle","font-size":16,"font-weight":700,fill:"#333e37",stroke:"#f6e5c3","stroke-width":4,"paint-order":"stroke"},group);
      label.textContent=link.label;
      return {link,x,y,u,v,mid,top,group,dot};
    });
    return time=>tracks.forEach(({link,x,y,u,v,mid,top,group,dot})=>{
      const t=clamp((time-link.at)/(link.until-link.at)), a=1-t;
      group.setAttribute("opacity",time<link.at || time>link.until ? "0":"1");
      dot.setAttribute("cx",a*a*x+2*a*t*mid+t*t*u);
      dot.setAttribute("cy",a*a*y+2*a*t*top+t*t*v);
    });
  }
  function mount(root, plan) {
    const scene=element("div","directed-scene layout-"+plan.layout), grid=element("div","dir-grid");
    scene.dataset.framing=plan.framing||"stage";
    grid.dataset.count=String(plan.objects.length);
    const props=plan.objects.map(buildProp);
    props.forEach(p=>grid.append(p.box)); scene.append(grid); root.replaceChildren(scene);
    let drawLinks;
    if(plan.links?.length){
      const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
      svg.setAttribute("viewBox","0 0 840 455");svg.setAttribute("preserveAspectRatio","none");svg.setAttribute("class","dir-links");scene.append(svg);
      const area=scene.getBoundingClientRect();
      const points=props.map(p=>{const box=p.box.getBoundingClientRect();return [(box.left+box.width/2-area.left)*840/Math.max(1,area.width),(box.top+box.height*.32-area.top)*455/Math.max(1,area.height)];});
      drawLinks=transfers(svg,plan.links,points);
    }
    const tracks=props.map((_,i)=>plan.beats.filter(b=>b.target===i));
    return time => {
      const t=clamp(time);
      if(drawLinks)drawLinks(t);
      let focus=-1;
      for (const b of plan.beats) if (b.at<=t && b.op==="focus") focus=b.target;
      props.forEach((p,i)=>{
        const s=stateAt(tracks[i],t,plan.objects[i].initial);
        p.box.style.opacity=String(s.alpha);
        p.box.dataset.state=s.flag;
        p.box.classList.toggle("dir-focused",focus===i);
        p.box.classList.toggle("dir-meter",s.track);
        p.prop.style.transform="translate("+s.x+"%,"+s.y+"%) rotateY("+s.flip+"deg) rotate("+(p.needle?0:s.angle)+"deg) scale("+s.scale+")";
        if(p.needle) p.needle.style.transform="rotate("+s.angle+"deg)";
        p.fill.style.transform="scaleX("+clamp(s.fill)+")";
        p.status.textContent=s.status;
      });
    };
  }
  function timeline(shots,index,override) {
    const current=override||shots[index], plan=current.direction;
    if (!plan?.scene) return {plan,start:current.start,end:current.end};
    const props=JSON.stringify(plan.objects);
    const same=s=>s?.direction?.scene===plan.scene && s.direction.layout===plan.layout && s.direction.framing===plan.framing && JSON.stringify(s.direction.objects)===props;
    let first=index,last=index;
    while(first>0&&same(shots[first-1]))first--;
    while(last+1<shots.length&&same(shots[last+1]))last++;
    const start=shots[first].start,end=shots[last].end,span=Math.max(.001,end-start),beats=[],links=[];
    for(let i=first;i<=last;i++){
      const shot=i===index?current:shots[i],len=shot.end-shot.start;
      for(const b of shot.direction.beats)beats.push({...b,at:(shot.start-start+b.at*len)/span,until:(shot.start-start+b.until*len)/span});
      for(const b of shot.direction.links||[])links.push({...b,at:(shot.start-start+b.at*len)/span,until:(shot.start-start+b.until*len)/span});
    }
    return {plan:{...plan,beats,...(links.length?{links}:{})},start,end};
  }
  return {mount,labels,stateAt,timeline,transfers};
})();
