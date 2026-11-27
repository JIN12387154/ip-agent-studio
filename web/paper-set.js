"use strict";

// Original paper sets share the executable props, timing and links used by the film.
const PaperSet = (() => {
  const shadow='<ellipse cx="432" cy="397" rx="382" ry="40" fill="url(#pm-shadow)" stroke="none"/>';
  const screw=(x,y)=>`<g transform="translate(${x} ${y})"><circle r="5" fill="#d8c397"/><path d="m-2 2 4-4" stroke-width="1.2"/></g>`;
  const screws=(points)=>points.map(([x,y])=>screw(x,y)).join("");
  const seam=(d)=>`<path d="${d}" fill="none" stroke="#fff0cc" stroke-width="2" opacity=".7"/>`;
  const rail=(d,accent)=>`<path d="${d}" fill="none" stroke="#4e5145" stroke-width="26"/>
    <path d="${d}" fill="none" stroke="${accent}" stroke-width="20"/><path d="${d}" fill="none" stroke="#fff2cf" stroke-width="2.4" stroke-dasharray="6 9"/>`;
  const ticks=Array.from({length:37},(_,i)=>`<path transform="rotate(${-136+i*7.5} 211 202)" d="M211 78v${i%3?6:13}" stroke="${i>28?"#c1684b":"#586b5e"}" stroke-width="${i%3?1.8:3.5}"/>`).join("");

  function consoleSet() {
    return shadow+`<path d="m41 311 50-178 512-56 179 129-13 112-553 76-161-40z" fill="#9a7651"/>
      <path d="m42 306 51-175 509-55 177 129-557 79-156 67z" fill="url(#pm-face)"/>
      <path d="m218 286 561-81-10 84-549 82z" fill="#98a998"/><path d="m226 298 539-75-4 49-526 78z" fill="#60786b"/>
      <path d="m47 325 151 44m34-11 518-77" stroke="#e4c28a" stroke-width="3"/>
      ${rail("M310 206Q406 197 463 157T679 138","#d6ae67")}
      ${rail("M467 170Q560 206 661 289","#a8bca5")}
      <circle cx="216" cy="211" r="148" fill="#795f47"/><circle cx="211" cy="200" r="146" fill="url(#pm-brass)"/>
      <circle cx="211" cy="200" r="133" fill="url(#pm-face)"/>${ticks}
      <circle cx="211" cy="202" r="102" fill="#52685e"/><circle cx="211" cy="202" r="93" fill="#789081"/>
      <g data-set-lever><path d="M203 92l8-13 8 13-6 14h-5z" fill="#d27554"/></g>
      ${screws([[87,300],[331,278],[755,237],[597,98]])}${seam("m63 312 139 42m30-63 535-75")}`;
  }
  function sorter() {
    return shadow+`<path d="m65 333 18-239 50-37 580 22 37 38 10 209-72 58-574-7z" fill="#9d805a"/>
      <path d="m72 329 14-234 49-35 575 22 36 35-63 230-565 26z" fill="url(#pm-face)"/>
      <path d="m97 114 34-33 561 17 26 25-580 1z" fill="#adc0a7"/><path d="m138 125 579-2-9 143-578 17z" fill="#435c53"/>
      <path d="m139 134 558-2-4 116-551 18z" fill="#748c77"/>
      <path d="m152 147 510-3m-516 73 497-15m-496 40 524-27" opacity=".35" stroke="#dae3c1" stroke-width="2"/>
      <g fill="#dac39a"><path d="m108 251 574-28 38 19-583 38z"/><path d="m133 278 586-36-4 18-579 38z" fill="#a68c63"/></g>
      <path d="m85 323 62-43 582-31 22 53-69 52-560 15z" fill="url(#pm-enamel)"/>
      <path d="m119 341 563-19 62-24-50 62-564 13z" fill="#789581"/>
      <path d="m168 310 133-13 17 7-131 16zM470 291l181-14 17 6-176 17z" fill="#435a4f"/>
      <path d="m98 114 16 6-9 118-14 10z" fill="url(#pm-brass)"/><path d="m718 122 14-8-6 123-16 8z" fill="#c39d6b"/>
      ${rail("M175 174Q336 111 424 192T660 258","#d4aa67")}
      ${screws([[110,103],[699,105],[119,335],[699,332]])}${seam("m134 88 550 16m-541 253 532-18")}`;
  }
  function gate() {
    return shadow+`<path d="m53 291 57-80 184-25 87-111 258-22 97 68 45 195-60 49-284 32-56-46-249 17z" fill="#907858"/>
      <path d="m53 282 54-78 180-25L377 66l260-22 96 66 44 194-59 47-285 31-56-46-250 19z" fill="url(#pm-face)"/>
      <path d="m53 282 72 58 249-19 61 47 273-29" fill="none" stroke="#c5a277" stroke-width="4"/>
      <path d="m390 120 48-42 192-19 63 40-29 42-226 28z" fill="#a6b8a1"/>
      <path d="m439 168 224-26 29-42 2 18-27 39-226 30z" fill="#79937f"/>
      <path d="m456 277 34-30 167-21 75 57-39 37-181 28z" fill="#d8a485"/>
      ${rail("M122 265Q276 261 380 217Q488 167 585 127","#a1bda5")}
      ${rail("M380 217Q460 205 533 274T690 297","#cc8b6a")}
      <circle cx="380" cy="217" r="35" fill="url(#pm-brass)"/><circle cx="380" cy="217" r="24" fill="#516c60"/>
      <g data-set-lever><path d="m373 212 60-24 7 10-59 27z" fill="#db9e6c"/><circle cx="380" cy="217" r="7" fill="#ead8ae"/></g>
      <path d="m661 90 6 8 13-19" fill="none" stroke="#376c55" stroke-width="5"/><path d="M679 267q24-1 20 15t-24 13m0 0 8-9m-8 9 10 6" fill="none" stroke="#995c44" stroke-width="4"/>
      ${screws([[99,301],[378,96],[718,300]])}`;
  }
  const forms={
    hero:{draw:consoleSet, points:[[211,200,1.32],[539,134,1.12],[663,262,1.18]],pivot:[211,202]},
    cutaway:{draw:sorter, points:[[237,141,1.04],[547,154,1.14],[428,275,.99]],pivot:null},
    fork:{draw:gate, points:[[201,220,1.19],[570,104,1.05],[622,274,1.10]],pivot:[380,217]}
  };
  function get(framing,count) {
    const form=forms[framing];
    if(!form || count>3) return null;
    return {back:form.draw(),locations:form.points.slice(0,count),pivot:form.pivot};
  }
  return {get};
})();
