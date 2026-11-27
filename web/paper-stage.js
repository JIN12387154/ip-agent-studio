"use strict";

// Original cut-paper instruments. Labels and event times come from the current shot.
const PaperStage = (() => {
  const ns="http://www.w3.org/2000/svg";
  const ink="#2b3d39", cream="#fae8bd", mint="#92c0ab", ochre="#d9a357", red="#d77b58";
  const bolt=(x,y,r=3)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="#e6c78f"/><path d="M${x-r/2} ${y+r/2}l${r} -${r}" stroke-width="1"/>`;
  const studs=(xs,y)=>xs.map(x=>bolt(x,y)).join("");
  function toothed(cx,cy,r,n=14) {
    const points=[];
    for(let i=0;i<n*4;i++){const a=Math.PI*2*i/(n*4),v=i%4<2?r:r*.86;points.push((cx+Math.cos(a)*v).toFixed(1)+","+(cy+Math.sin(a)*v).toFixed(1));}
    return '<polygon points="'+points.join(" ")+'" fill="#ba8b57"/>';
  }
  function dial() {
    const ticks=Array.from({length:19},(_,i)=>`<path transform="rotate(${-70+i*140/18})" d="M0 -56v${i%3?4:8}" stroke="${i>14?red:ink}" stroke-width="${i%3?1:2.4}"/>`).join("");
    return `<path d="M-81 43l5-94 11-8h128l13 12v93l-10 9H-70z" fill="#957753"/><path d="M-80 41l4-91 9-8H59l10 9v89z" fill="${mint}"/>
      <path d="M-68 32l3-74 5-6H51l7 8v72z" fill="url(#pm-face)"/><path d="m-64 26 3-66 4-4h104" fill="none" stroke="#b3a080"/>
      <text x="-5" y="19" text-anchor="middle" font-size="8" stroke="none" fill="#51513e" letter-spacing="2">LEVEL</text><circle class="part-clip" cx="48" cy="22" r="3.5" fill="#90a38c"/><g transform="translate(-3 25)">${ticks}
      <path d="M-55-21A59 59 0 0 1 54-24" fill="none" stroke="#967858" stroke-width="1"/>
      <path d="M-50-23A56 56 0 0 1 32-45" fill="none" stroke="#86a18a" stroke-width="2"/>
      <path d="M34-45A56 56 0 0 1 52-21" fill="none" stroke="${red}" stroke-width="4"/>
      <path class="part-needle" d="M-2 0L0-50 3 0z" fill="${red}"/><circle class="part-hub" r="5" fill="#dfba75"/></g>
      ${studs([-70,60],-48)}<path d="M-65 48H62" stroke="#c4a17a"/><rect x="-23" y="37" width="39" height="5" rx="2" fill="#4b6457"/>`;
  }
  function slider() {
    const ticks=Array.from({length:8},(_,i)=>`<path d="M14 ${-42+10*i}h${i%2?7:12}" stroke-width="1.4"/>`).join("");
    return `<path d="M-51 42l6-91 13-9 81 12 9 8-7 92-11 7z" fill="#9a795c"/><path d="M-52 42l7-91 92 10-7 92z" fill="url(#pm-enamel)"/>
      <path d="m-47 40 8-83 78 9" fill="none" stroke="#ebe4c6"/><path d="m-38 16 7-1m-7 5 7-1m-8 5 7-1" stroke="#687766" stroke-width="1"/>
      <g transform="rotate(5)"><rect x="-14" y="-42" width="12" height="77" rx="5" fill="${ink}"/>${ticks}
      <g class="part-slider"><path d="M-31-6l4-6h43l5 6v12l-6 5h-42l-4-5z" fill="#bb8a53"/><rect x="-31" y="-10" width="47" height="14" rx="3" fill="#f2cb87"/>
      <path d="M-25-3h35M-21 0h27" stroke="#987447" stroke-width="1.4"/></g></g>${bolt(-39,-40)}${bolt(31,43)}`;
  }
  function microphone() {
    const slots=Array.from({length:6},(_,i)=>`<path d="M-17 ${-48+i*7}q18 5 34 0" fill="none" stroke="#586058" stroke-width="2.5"/>`).join("");
    return `<path d="M4 28v17l19 8-3 6h-55l-4-5 25-9V29z" fill="#9b8d70"/>
      <g class="part-pivot"><path d="M-34-17v22q2 28 32 29 31-4 32-33v-18l-7 1v20q-5 21-25 23-20-1-25-20v-21z" fill="${mint}"/>
      <rect x="-25" y="-62" width="53" height="77" rx="24" fill="#b47e52"/><rect x="-27" y="-65" width="49" height="73" rx="23" fill="url(#pm-brass)"/>${slots}
      <path d="M-18-52q1-7 9-9m18 65 6-5" fill="none" stroke="#ffe2ac"/><path d="M-3 33v12" stroke="#edcc90"/>
      ${bolt(-30,0,4)}${bolt(25,0,4)}</g><path d="M4 53q33 12 53-3t32-5" fill="none" stroke="#705945" stroke-width="3"/>`;
  }
  function envelope() {
    return `<rect x="-66" y="-31" width="138" height="78" rx="4" fill="#9f825b"/><path d="M-68-36H63v77H-68z" fill="#f3d699"/>
      <path d="m-66 38 44-39m82 39L17 0" fill="none" stroke="#9b8055"/>
      <g class="part-flap"><path d="M-68-36H63L0 13z" fill="${cream}"/><circle cy="1" r="7" fill="${red}"/></g>
      <path d="M33-26h18m-15 4h12M-56 30h22" stroke="#a08355" stroke-width="1.5"/>`;
  }
  function stamp() {
    return `<path d="m-58 41 88-5 18 9-7 5-100 4z" fill="#937856"/><path d="m-59 36 87-4 20 8-10 6-97 3z" fill="#f5dca5"/>
      <g class="part-mark" fill="none" stroke="${red}" stroke-width="2"><ellipse cx="-7" cy="40" rx="19" ry="5"/><path d="m-17 40 6 2 11-5"/></g>
      <g class="part-plunger"><path d="M-37 0l4-6 58-3 11 5v11l-72 5z" fill="#b98055"/><path d="m-34-6 57-3 12 6-66 5z" fill="${cream}"/>
      <path d="M-12-7q-5-12-1-20c-20-16 11-34 25-17q8 11-3 19l4 17z" fill="${mint}"/></g>`;
  }
  function reel() {
    return `<path d="m-71 36 7-61 110-7 25 64-12 9H-60z" fill="#a09a78"/><path d="M-70 32l7-56 106-6 20 61z" fill="${mint}"/>
      <g class="part-wheel">${toothed(0,-9,38)}<circle cy="-9" r="27" fill="${cream}"/>
      <g fill="#735f44"><ellipse cx="0" cy="-24" rx="6" ry="8"/><ellipse cx="-13" cy="0" rx="7" ry="5"/><ellipse cx="13" cy="0" rx="7" ry="5"/></g><circle cy="-9" r="5"/></g>${studs([-53,44],21)}`;
  }
  function card(kind) {
    return `<path d="M-65-38 46-43 63-26 64 45-59 50z" fill="#ad8e65"/><g class="part-flap"><path d="M-67-43 44-49 59-31 59 39-64 45z" fill="${kind==="ticket"?"#f1cf92":cream}"/>
      <path d="m44-48-1 19 16-2" fill="#c6aa7c"/><path d="m-48-25 71-4m-70 14 48-3m-47 13 62-3" stroke="#879380" stroke-width="3"/>
      <path d="M-51 21l21-1m5 0 12-1" stroke="${red}" stroke-width="4"/><circle cx="36" cy="17" r="8" fill="${mint}"/></g>`;
  }
  function terminal() {
    return `<path d="m-63-48 127 0 8 9-4 79-10 8-120-4z" fill="#9b805c"/><rect x="-66" y="-53" width="128" height="86" rx="9" fill="url(#pm-enamel)"/>
      <rect x="-55" y="-40" width="106" height="58" rx="4" fill="#263e3c"/><path d="m-43-24 12 8-12 8m21 5h20m-1-20h36m-30 7h21" stroke="#eac989" fill="none" stroke-width="3"/>
      <path d="m-19 34 39-1 6 10-57 1z" fill="#d3b387"/>${studs([-55,51],25)}`;
  }
  function folder() {
    return `<path d="m-64-33 42-5 12 11 68-3 4 65-117 6z" fill="#c69c61"/>
      <path d="m-50-19 96-8 4 51-97 8z" fill="#fff0cf"/><path d="m-45-9 48-3m-47 10 35-2" stroke="#9e977a"/>
      <path class="part-flap" d="m-68-6 133-7-8 54-113 8z" fill="url(#pm-brass)"/><path d="m-45 18 46-3-1 12-44 4z" fill="#fbebc8"/>`;
  }
  function phone() {
    return `<path d="m-25-54 50 1 7 6-2 97-8 7-48-2z" fill="#947859"/><rect x="-29" y="-56" width="54" height="106" rx="10" fill="url(#pm-enamel)"/>
      <rect x="-22" y="-43" width="40" height="72" rx="3" fill="#274541"/><path d="m-17 6 8-10 7 3 13-17m-24 35h21" fill="none" stroke="#efd08f" stroke-width="3"/><circle cx="-2" cy="40" r="4" fill="#f1d5a1"/>`;
  }
  function beacon() {
    return `<path d="m-47 29 86-3 8 10-4 11-86 3-7-9z" fill="url(#pm-brass)"/><path d="M-32 28V-5a31 31 0 0 1 62 0v30z" fill="#d7805c"/>
      <path d="M-21 16v-19q0-19 15-22" fill="none" stroke="#ffe0ac" stroke-width="5"/><path d="M0-52v-10m-42 25-10-5m96 5 10-6" stroke="#e2b473" stroke-width="4"/>
      <path d="m-46 35 87-4m-77 11 66-3" stroke="#916e4d"/>`;
  }
  function slots(n,portrait,layout) {
    if(layout==="compare" && n===2) return [[278,219,1.39],[573,219,1.39]];
    if(layout==="compare" && n===3 && !portrait) return [[220,220,1.1],[427,220,1.1],[634,220,1.1]];
    if(layout==="focus" && n===2) return [[380,232,1.72],[630,180,.93]];
    if(layout==="focus" && n===3) return [[420,252,1.40],[218,147,.90],[632,147,.90]];
    if(n===1) return [[439,224,1.86]];
    if(n===2) return [[294,220,1.47],[581,224,1.38]];
    if(n===3) return portrait?[[284,135,1.15],[553,143,1.08],[437,267,1.18]]:[[232,215,1.26],[437,232,1.05],[632,218,1.1]];
    return Array.from({length:n},(_,i)=>[199+(i%3)*216+(i<3?23:0),i<3?146:280,i<3?.80:.91]);
  }
  function mount(root,plan,portrait=false) {
    const set=typeof PaperSet!=="undefined" ? PaperSet.get(plan.framing,plan.objects.length) : null;
    const locations=set?.locations || slots(plan.objects.length,portrait,plan.layout);
    const audioRig=plan.objects.some(o=>o.kind==="microphone")||plan.objects.some(o=>o.label==="电平表");
    const segments=Array.from({length:16},(_,i)=>`<rect x="${i*7}" y="0" width="4.8" height="4.6" rx=".7" fill="#59685b"/>`).join("");
    const kinds={dial,slider,microphone,envelope,stamp,reel,terminal,folder,phone,beacon};
    root.innerHTML=`<svg class="paper-machine" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 455" role="img" aria-label="本镜纸艺装置">
      <defs><pattern id="pm-hatch" width="8" height="7" patternUnits="userSpaceOnUse"><path d="m0 6 3-2m3-4 2-1" stroke="#775d40" stroke-width=".65" opacity=".24"/></pattern>
      <pattern id="pm-lines" width="12" height="8" patternUnits="userSpaceOnUse"><path d="M0 3h8" stroke="#6d573d" stroke-width=".8" opacity=".28"/></pattern>
      <linearGradient id="pm-face" x2=".8" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#fff4d4"/><stop offset=".65" stop-color="#f1e1b9"/><stop offset="1" stop-color="#d7bc93"/></linearGradient>
      <linearGradient id="pm-enamel"><stop stop-color="#8ba99b"/><stop offset=".35" stop-color="#d4dfc4"/><stop offset="1" stop-color="#98b6a4"/></linearGradient>
      <linearGradient id="pm-brass"><stop stop-color="#cb955e"/><stop offset=".32" stop-color="#fae2a7"/><stop offset=".6" stop-color="#e7b77a"/><stop offset="1" stop-color="#aa764f"/></linearGradient>
      <radialGradient id="pm-shadow"><stop stop-color="#081b1ee0"/><stop offset=".72" stop-color="#0b21267f"/><stop offset="1" stop-color="#0b212600"/></radialGradient></defs>
      <g stroke="${ink}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
      ${set ? set.back : `<ellipse cx="428" cy="374" rx="376" ry="45" fill="url(#pm-shadow)" stroke="none"/>
      <path d="m94 325 36 8-5 39-26 2zM662 335l41-7-4 43-30 4z" fill="#7d7258"/>
      <path d="m84 290 75-108 512-16 87 113-10 53-594 31-68-30z" fill="#927652"/>
      <path d="m84 290 75-108 512-16 88 113-592 35z" fill="#d3b789"/><path d="m98 282 66-91 498-14 74 97-569 31z" fill="#ecdbb4"/>
      <path d="m98 282 66-91 498-14 74 97-569 31z" fill="url(#pm-hatch)" stroke="none"/>
      ${portrait&&plan.objects.length===3?'<path d="m165 178 49-41 396-8 55 37-5 20-450 14-43-9z" fill="#ba9d72"/><path d="m165 178 50-40 394-8 55 36-455 17z" fill="#e2cfa6"/><path d="m217 190 432-14" stroke="#826c4e"/>':''}
      <path d="m86 301 80 30 590-36m-669 15 80 29 588-34m-669 15 81 29 586-32" fill="none" stroke="#655840" stroke-width="1.4"/>
      <path d="m176 322 535-29-4 15-532 29z" fill="#47605a"/><path d="m187 329 510-27" stroke="#c4ab7e" stroke-width="2"/>
      <g class="pm-traveler"><path d="m206 319 16-1 5 5-5 5-16 1z" fill="${red}"/></g>
      <g transform="translate(125 316)"><g class="pm-gear">${toothed(0,0,16,12)}<circle r="9" fill="#d7bb8c"/><path d="M-8 0H8M0-8V8" stroke-width="1.6"/></g></g>
      ${bolt(151,341)}${bolt(731,304)}<path d="m242 350 230-13m-205 15 73-4m39-2 88-5" stroke="#cdb58b" stroke-width="1"/>
      ${audioRig?`<g transform="translate(510 315) rotate(-3)"><rect x="-5" y="-4" rx="3" width="120" height="13" fill="#394b44"/><g class="pm-signal" stroke="none">${segments}</g></g>`:""}`}<g class="pm-objects"></g>
      </g></svg>`;
    const group=root.querySelector(".pm-objects"), gear=root.querySelector(".pm-gear"), traveler=root.querySelector(".pm-traveler"), signal=[...root.querySelectorAll(".pm-signal rect")];
    const parts=plan.objects.map((o,i)=>{
      const [x,y,scale]=locations[i], box=document.createElementNS(ns,"g");
      box.setAttribute("transform",`translate(${x} ${y}) scale(${scale})`);
      box.setAttribute("data-object",String(i));
      box.innerHTML=`<ellipse cy="47" rx="75" ry="11" fill="#503e342d" stroke="none"/>
        <g class="pm-model">${kinds[o.kind]?kinds[o.kind]():card(o.kind)}
        <g class="pm-imprint" transform="translate(28 20) rotate(-12)" opacity="0" fill="none" stroke="#a0523b"><ellipse rx="16" ry="9" stroke-width="2"/><path d="m-7 0 4 4 10-9"/></g></g>
        <g class="pm-name" transform="translate(0 55)"><path d="m-77 0 151-2 4 22-151 3z" fill="#e8cc94"/>
        <circle cx="-66" cy="10" r="2" fill="#997a53"/><circle cx="65" cy="9" r="2" fill="#997a53"/>
        <text x="0" y="16" text-anchor="middle" stroke="none" fill="#283c36" font-family="Studio, sans-serif" font-weight="750"></text></g>
        <g class="pm-meter" transform="translate(-55 84)" opacity="0"><rect width="109" height="5" rx="2" fill="#907b5f"/><rect class="pm-fill" width="106" x="1" y=".6" height="3.8" rx="1" stroke="none" fill="#5c9a80"/></g>
        <circle class="pm-lamp" cx="62" cy="64" r="3.6" fill="#a59d80"/>`;
      const label=box.querySelector(".pm-name text"); label.textContent=o.label;
      const count=Array.from(o.label).length;
      label.setAttribute("font-size",String(Math.min(17,Math.max(11,120/count))));
      if(count>10){label.setAttribute("textLength","119");label.setAttribute("lengthAdjust","spacingAndGlyphs");}
      group.append(box);
      const part=k=>box.querySelector(k);
      return {box,model:part(".pm-model"),lamp:part(".pm-lamp"),meter:part(".pm-meter"),fill:part(".pm-fill"),name:part(".pm-name path"),
        imprint:part(".pm-imprint"),clip:part(".part-clip"),needle:part(".part-needle"),fader:part(".part-slider"),mic:part(".part-pivot"),wheel:part(".part-wheel"),flap:part(".part-flap"),plunger:part(".part-plunger"),mark:part(".part-mark")};
    });
    const events=parts.map((_,i)=>plan.beats.filter(b=>b.target===i));
    const lever=root.querySelector("[data-set-lever]");
    const layer=document.createElementNS(ns,"g");group.append(layer);
    const drawLinks=ShotMotion.transfers(layer,plan.links,locations.map(([x,y,scale])=>[x,y-53*scale]));
    return (t,level=0)=>{
      t=Math.max(0,Math.min(1,t));
      drawLinks(t);
      let energy=0,focus=-1;
      for(const b of plan.beats){if(b.at<=t&&b.op==="focus")focus=b.target;if(t>=b.at)energy+=Math.min(1,(t-b.at)/(b.until-b.at));}
      gear?.setAttribute("transform","rotate("+energy*43+")");
      const carriage=energy/Math.max(1,plan.beats.length);
      traveler?.setAttribute("transform",`translate(${420*carriage} ${-23*carriage})`);
      if(lever && set.pivot) {
        const last=(plan.links||[]).findLast(b=>t>=b.at);
        const angle=set.pivot[0]===380 ? (last?.to===2 ? 52 : -12) : -110+220*carriage;
        lever.setAttribute("transform",`rotate(${angle} ${set.pivot.join(" ")})`);
      }
      signal.forEach((bar,j)=>bar.setAttribute("fill",j<Math.round(level*signal.length)?(j>12?"#ed9667":j>8?"#ebc079":"#a1cfaa"):"#59685b"));
      parts.forEach((p,i)=>{
        const s=ShotMotion.stateAt(events[i],t,plan.objects[i].initial), lift=(1-s.scale)*34;
        p.box.setAttribute("opacity",s.alpha);
        p.model.setAttribute("transform",`translate(${s.x*1.3} ${s.y+lift}) scale(${s.scale})`);
        p.lamp.setAttribute("fill",s.flag==="blocked"?"#ea7146":s.flag==="done"?"#62a87c":focus===i?"#f4bd60":"#a59d80");
        p.name.setAttribute("fill",s.flag==="blocked"?"#efb580":focus===i?"#f4dda0":"#e8cc94");
        p.meter.setAttribute("opacity",s.track?1:0);p.fill.setAttribute("width",Math.max(.1,s.fill*106));
        p.imprint.setAttribute("opacity",s.status==="已盖章"||s.status==="已完成"?1:0);
        if(p.needle){
          const radians=(-48+(s.track?s.fill*112:0)+s.angle+(audioRig?level*4:0))*Math.PI/180;
          const x=Math.cos(radians), y=Math.sin(radians);
          p.needle.setAttribute("d",`M${-2*x} ${-2*y}L${50*y} ${-50*x}L${3*x} ${3*y}z`);
        }
        if(p.clip)p.clip.setAttribute("fill",s.fill>.82?"#e77d51":"#90a38c");
        if(p.fader)p.fader.setAttribute("transform","translate(0 "+(27-63*(s.track?s.fill:.72))+")");
        if(p.mic)p.mic.setAttribute("transform","rotate("+(Math.min(1,level)*4+Math.sin(s.angle*Math.PI/180)*4)+" 0 26)");
        if(p.wheel)p.wheel.setAttribute("transform","rotate("+(s.angle+s.fill*130)+" 0 -9)");
        if(p.flap)p.flap.setAttribute("transform",plan.objects[i].kind==="envelope"?"translate(0 -36) scale(1 "+Math.cos(s.flip*Math.PI/180)+") translate(0 36)":"scale("+Math.cos(s.flip*Math.PI/180)+" 1)");
        if(p.plunger)p.plunger.setAttribute("transform","translate(0 "+(s.press||0)*27+")");
        if(p.mark)p.mark.setAttribute("opacity",s.status==="已盖章"?1:0);
        if(s.flip && !p.flap)p.model.setAttribute("transform",`translate(${s.x*1.3} ${s.y}) scale(${.3+.7*Math.abs(Math.cos(s.flip*Math.PI/180))} 1)`);
        if(s.angle && !p.needle && !p.wheel && !p.mic)p.model.setAttribute("transform",`translate(${s.x*1.3} ${s.y}) rotate(${s.angle*.15})`);
      });
    };
  }
  function bird() {
    return `<svg class="foldbird" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 178 190" aria-label="纸鸟阿折">
    <defs><linearGradient id="bird-wing-ink"><stop stop-color="#3e8179"/><stop offset=".55" stop-color="#84bca5"/><stop offset="1" stop-color="#477d76"/></linearGradient>
    <linearGradient id="bird-face-stock"><stop stop-color="#edba6c"/><stop offset=".55" stop-color="#f6d48a"/><stop offset="1" stop-color="#d4a362"/></linearGradient></defs>
    <ellipse cx="78" cy="169" rx="54" ry="8" fill="#152a2f55"/>
    <g stroke="#374137" stroke-linejoin="round" stroke-linecap="round" stroke-width="2">
    <path d="m65 143-3 17-15 4 20 2 4-20m18-2-1 20-14 4 22 1 1-25" fill="#cc8053"/>
    <path d="m57 116-46-25 14 30 30 13-35-8 17 15 34-5z" fill="#438e85"/><path d="m14 94 43 29-26-9" fill="#8ac4ac"/>
    <path d="M40 116q1-25 21-40l32 1 25 30-9 29-26 16-28-9z" fill="#eac389"/>
    <path d="m102 113-8 17-16 13m5-7 9-8" fill="none" stroke="#bc9869" stroke-width="1.3"/>
    <g class="bird-wing"><path d="m51 104 44-21-6 41-29 15-18-15z" fill="url(#bird-wing-ink)"/><path d="m51 111 38-20-11 30-18 9" fill="#92c5ad"/><path d="m53 117 15 5m-8-10 14 5m-5-13 10 4" fill="none" stroke="#658875" stroke-width="1.3"/></g>
    <path d="M56 75q-4-21 15-33l-4-18 17 12 14-17 3 19q20 2 27 20l-2 22-16 17-27 1-19-11z" fill="#d69957"/>
    <path d="m70 48 16-9 13 6 12-1 13 15-7 19-16 11-26-4-11-13z" fill="url(#bird-face-stock)"/>
    <path d="m73 48 11-10-4 21z" fill="#f8dda1"/><path d="m107 50 15 8-4 14-14-4z" fill="#f9ebc5"/>
    <ellipse cx="110" cy="61" rx="4.7" ry="6" fill="#303d36"/><circle cx="111" cy="59" r="1.5" fill="white" stroke="none"/><path d="m88 74 3 1m2-4 3 1m-4 8 3 1" fill="none" stroke="#cb985e" stroke-width="1.4"/>
    <path d="m121 66 30 7-28 4-7-5z" fill="#b96146"/><g class="bird-beak"><path d="m119 73 27 1-20 8-9-3z" fill="#d6874e"/></g>
    <path d="m62 87 26 9 18-5-8 11-14 4-21-9z" fill="#d77252"/><path d="m84 102-9 17 15-5 7-13" fill="#bd624a"/>
    </g></svg>`;
  }
  return {mount,bird};
})();
