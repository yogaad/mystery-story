/* MHA scene runtime for HyperFrames: turns a scene spec (background + beats with absolute local seconds a -> b) into one
   paused GSAP timeline. Every visible thing is a function of timeline time: no timers, no random, no repeat:-1.
   spec = {dur, bg:{t,...}, beats:[{type,t0,t1,...}]}; world coordinates are map pixels (1080x1920 base). */
window.MHA = (function () {
  var NS = "http://www.w3.org/2000/svg", SW = 1080, SH = 1920, FY = 940;   // FY: screen row the map camera centres on (between the top labels and the captions)
  function H(tag, cls, parent, html, css) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    if (css) e.style.cssText = css;
    if (parent) parent.appendChild(e);
    return e;
  }
  function S(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  var ICON = {
    ship: '<svg viewBox="0 0 120 84" width="100%" height="100%"><path d="M4 48H116L100 70H22Z" fill="#efe6d2"/><path d="M4 48H116L112 54H8Z" fill="#a9402c"/><rect x="40" y="28" width="36" height="20" fill="#d9c9a3"/><rect x="54" y="12" width="9" height="16" fill="#c4553a"/><path d="M26 48V10M88 48V14" stroke="#efe6d2" stroke-width="3"/><path d="M26 12L10 44H26ZM88 16L72 44H88Z" fill="#e8dcc0" opacity=".85"/></svg>',
    plane: '<svg viewBox="0 0 100 100" width="100%" height="100%"><path d="M50 4C54 4 56 10 56 18V38L96 60V70L56 58V80L70 90V96L50 91L30 96V90L44 80V58L4 70V60L44 38V18C44 10 46 4 50 4Z" fill="#efe6d2"/></svg>',
    phone: '<svg viewBox="0 0 100 100" width="100%" height="100%"><path d="M22 14C30 10 36 14 40 24L44 34C45 38 43 41 40 43L35 46C39 56 46 63 56 68L60 63C62 60 65 59 69 61L79 66C88 70 92 76 88 84C84 92 74 94 62 90C38 82 18 62 10 38C6 26 12 18 22 14Z" fill="#efe6d2"/></svg>',
    radio: '<svg viewBox="0 0 120 100" width="100%" height="100%"><rect x="6" y="26" width="108" height="66" rx="8" fill="#3a2d20" stroke="#efe6d2" stroke-width="3"/><circle cx="36" cy="60" r="18" fill="#171310" stroke="#d9a35a" stroke-width="3"/><path d="M36 60L46 50" stroke="#ffd9a0" stroke-width="3"/><rect x="64" y="42" width="40" height="14" rx="3" fill="#ffd9a0" opacity=".9"/><path d="M68 70H100M68 78H100" stroke="#efe6d2" stroke-width="3"/><path d="M96 26L104 4" stroke="#efe6d2" stroke-width="3"/></svg>',
    person: '<svg viewBox="0 0 40 70" width="100%" height="100%"><circle cx="20" cy="12" r="10" fill="#efe6d2"/><path d="M6 68V34C6 26 12 24 20 24S34 26 34 34V68Z" fill="#efe6d2"/></svg>',
    berg: '<svg viewBox="0 0 300 220" width="100%" height="100%"><path d="M0 220L40 110L80 130L120 40L160 90L200 20L250 120L300 220Z" fill="#cfe3ee"/><path d="M120 40L160 90L130 120L100 100ZM200 20L250 120L215 130L190 70Z" fill="#fff" opacity=".7"/><path d="M0 220L60 170L120 200L180 160L300 220Z" fill="#8fb4c8" opacity=".6"/></svg>',
    car: '<svg viewBox="0 0 160 70" width="100%" height="100%"><path d="M8 48V36C8 30 12 26 18 25L44 22L58 8H108L126 22L148 26C154 27 156 31 156 36V48Z" fill="#c9433a"/><path d="M62 12H104L118 22H52Z" fill="#cfe3ee" opacity=".85"/><circle cx="40" cy="50" r="13" fill="#15110d"/><circle cx="124" cy="50" r="13" fill="#15110d"/><circle cx="40" cy="50" r="5" fill="#9aa3a8"/><circle cx="124" cy="50" r="5" fill="#9aa3a8"/><rect x="146" y="32" width="10" height="7" fill="#ffe9a8"/></svg>',
    plane_side: '<svg viewBox="0 0 250 96" width="100%" height="100%"><path d="M8 40L2 8H40L58 36Z" fill="#cfc9ba"/><path d="M8 40L2 8H16L26 38Z" fill="#c4553a"/><path d="M16 52L4 70H46L66 52Z" fill="#aaa493"/><path d="M12 38C40 31 120 29 192 31C222 32 244 41 244 49C244 57 222 64 192 65C120 67 40 64 12 56Z" fill="#ece8de"/><path d="M12 52C60 58 150 60 238 54C230 62 210 66 192 66C120 68 40 65 12 58Z" fill="#c9c3b3"/><path d="M14 46H236" stroke="#c4553a" stroke-width="4"/><path d="M196 36H222C226 38 228 42 226 44H196Z" fill="#23303a"/><g fill="#33404a"><rect x="60" y="38" width="8" height="7" rx="2"/><rect x="76" y="38" width="8" height="7" rx="2"/><rect x="92" y="38" width="8" height="7" rx="2"/><rect x="108" y="38" width="8" height="7" rx="2"/><rect x="124" y="38" width="8" height="7" rx="2"/><rect x="140" y="38" width="8" height="7" rx="2"/><rect x="156" y="38" width="8" height="7" rx="2"/></g><path d="M104 58L86 92H132L156 60Z" fill="#b2ac9b"/><rect x="128" y="62" width="40" height="15" rx="7" fill="#7f7a6c"/><ellipse cx="170" cy="69" rx="3" ry="19" fill="#d9d4c4" opacity=".55"/></svg>',
    hiker: '<svg viewBox="0 0 40 70" width="100%" height="100%"><circle cx="20" cy="11" r="8" fill="#efe6d2"/><path d="M8 66V32C8 26 13 23 20 23S32 26 32 32V66Z" fill="#c4553a"/><rect x="26" y="26" width="12" height="22" rx="4" fill="#4a5a3a"/><path d="M4 70L36 20" stroke="#8c6a3a" stroke-width="3"/></svg>',
    tent: '<svg viewBox="0 0 120 80" width="100%" height="100%"><path d="M4 76L60 8L116 76Z" fill="#e0a13a"/><path d="M60 8L80 76H40Z" fill="#b47a22"/><path d="M60 76V44" stroke="#3a2a14" stroke-width="3"/></svg>',
    hull: '<svg viewBox="0 0 520 300" width="100%" height="100%"><path d="M10 170H510L460 250H70Z" fill="#1c2630"/><path d="M10 170H510L500 190H20Z" fill="#a9402c"/><path d="M90 170V10M190 170V0M290 170V6M390 170V16" stroke="#0f161d" stroke-width="7"/><path d="M90 16L50 150H90ZM190 6L140 150H190ZM290 12L240 150H290ZM390 22L350 150H390Z" fill="#d9c9a3" opacity=".9"/><path d="M110 22L150 150H110ZM210 12L250 150H210ZM310 18L350 150H310Z" fill="#c9b78e" opacity=".85"/></svg>',
    steamhull: '<svg viewBox="0 0 520 300" width="100%" height="100%"><path d="M10 170H510L460 250H70Z" fill="#1c2630"/><path d="M10 170H510L500 190H20Z" fill="#a9402c"/><path d="M150 170V128H380V170Z" fill="#d9c9a3"/><path d="M170 140h16M210 140h16M250 140h16M290 140h16M330 140h16" stroke="#1c2630" stroke-width="8"/><path d="M240 128V40H290V128Z" fill="#1c2630"/><path d="M240 60H290V76H240Z" fill="#a9402c"/><path d="M110 170V30M420 170V40" stroke="#0f161d" stroke-width="6"/><path d="M110 50H60M420 58H470" stroke="#0f161d" stroke-width="4"/></svg>'
  };
  function C(e) { gsap.set(e, { xPercent: -50, yPercent: -50 }); return e; }   // centre an absolutely placed element on its left/top
  function vbox(kind, size) { return "width:" + size + "px;height:" + Math.round(size * (kind === "plane" ? 1 : kind === "car" ? 0.44 : kind === "hiker" ? 1.75 : 0.58)) + "px"; }   // ships use the five-masted hull icon (same ship as the side view)
  function ease(e) { return e || "power2.inOut"; }
  function fade(tl, e, a, b, y) {
    tl.fromTo(e, { opacity: 0, y: y == null ? 14 : y }, { opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }, a);
    if (b) tl.to(e, { opacity: 0, duration: 0.35, ease: "power1.in" }, b - 0.35);
  }

  gsap.config({ force3D: true });   // keep transforms on the GPU path: sub-pixel motion, no snapping to whole pixels
  function build(tl, root, spec) {
    var dur = spec.dur, bg = spec.bg || {}, B = spec.beats || [];
    const motion = spec.motion, engine = window.MHAEngine;
    // Property setters run even on HyperFrames seeks that suppress GSAP callbacks.
    function track(draw) {
      const clock = {get time() { return 0; }, set time(t) { draw(t); }};
      draw(0);
      tl.to(clock, {time:dur, duration:dur, ease:'none'}, 0);
    }
    function enter(node, at, scale) {
      tl.fromTo(node,{opacity:0,scale:scale*.94},{opacity:1,scale:scale*.91,duration:.1,ease:'power1.in'},at);
      tl.to(node,{scale:scale,duration:.45,ease:'back.out('+motion.overshoot+')'},at+.1);
    }
    var stage = H("div", "mha-stage", root);
    var world = H("div", "mha-world", stage);      // moves with the map camera
    var ui = H("div", "mha-ui", stage);            // screen-fixed layer
    var map = null, camGoTo = null, trailSvg = null;
    stage.style.background = bg.color || "#0d1620";   // on the stage (wiped in), never on the root: the previous scene must stay visible underneath

    /* ---------- backgrounds ---------- */
    if (bg.t === 'navigation') {
      const nodes = new Map();
      for (const layer of bg.scene.layers) {
        if (layer.route) {
          const svg = S('svg',{width:SW,height:SH,class:'mha-svg'},world);
          nodes.set(layer.id+'_trail',S('polyline',{stroke:'#f2c46b',fill:'none','stroke-linejoin':'round','stroke-width':7},svg));
        }
        const el = H(layer.type==='text'?'div':'img','',world,null,'position:absolute;left:0;top:0;transform-origin:0 0;white-space:nowrap');
        if (layer.asset) el.src=layer.asset;
        else el.textContent=layer.text || '';
        nodes.set(layer.id,el);
      }
      track(t=>{
        const plan=engine.scenePlan(bg.scene,t,SW,SH);
        nodes.forEach(el=>el.style.visibility='hidden');
        for (const op of plan.images.concat(plan.texts)) {
          const el=nodes.get(op.id), css=el.style;
          css.visibility='visible';
          if (op.kind==='trail') { el.setAttribute('points',op.points.join(' ')); el.setAttribute('stroke',op.color); continue; }
          css.opacity=op.opacity;
          const anchor=op.anchor || [op.align==='left'?0:op.align==='right'?1:.5,.5];
          css.transform=`translate(${op.x}px,${op.y}px) rotate(${op.rot||0}deg) translate(${100*((op.offset_x||0)-anchor[0])}%,${100*((op.offset_y||0)-anchor[1])}%)`;
          if (op.kind==='text') { css.fontSize=op.size+'px'; css.color=op.color; }
          else css.width=op.w+'px';
        }
      });
    } else if (bg.t === "image") {
      var im = H("div", "mha-img", world, "", "background-image:url(" + bg.src + ")");
      var k = bg.kb || [1.06, 1.16, 0, 0, 0, 0];     // zoom a->b, x a->b, y a->b (px)
      if (motion && motion.picture) {
        track(t=>{
          const pos=engine.evalKeyframes(motion.picture,'position',[.5,.5],t);
          im.style.transform=`translate(${(pos[0]-.5)*SW}px,${(pos[1]-.5)*SH}px) scale(${engine.evalKeyframes(motion.picture,'scale',1,t)})`;
          if (wb) wb.style.transform=im.style.transform+` translateY(${5*Math.sin(Math.max(0,t-motion.lag)*6.283/motion.period)}px)`;
        });
      } else tl.fromTo(im, { scale: k[0], x: k[2], y: k[4] }, { scale: k[1], x: k[3], y: k[5], duration: dur, ease: "sine.inOut" }, 0);
      if (bg.water) {   // the water band heaves on its own
        var wb = H("div", "mha-img", world, "", "background-image:url(" + bg.src + ");-webkit-mask-image:linear-gradient(transparent 70%,#000 78%);mask-image:linear-gradient(transparent 70%,#000 78%)");
        if (motion && motion.picture) wb.style.transform=im.style.transform;
        else {
        tl.fromTo(wb, { scale: k[0], x: k[2], y: k[4] }, { scale: k[1], x: k[3], y: k[5], duration: dur, ease: "sine.inOut" }, 0);
        for (var i = 0; i < Math.ceil(dur / 3); i++) tl.fromTo(wb, { y: k[4] + (i ? -10 : 0) }, { y: k[4] + 10, duration: 1.5, ease: "sine.inOut" }, i * 3);
      }
        }
      if (bg.rain) {
        var rain = H("div", "mha-rain", ui);
        tl.fromTo(rain, { backgroundPosition: "0px 0px" }, { backgroundPosition: "-160px 900px", duration: dur, ease: "none" }, 0);
      }
      if (bg.fog) {
        var fog = H("div", "mha-fog", ui);
        tl.fromTo(fog, { x: -80, opacity: 0.25 }, { x: 80, opacity: 0.4, duration: dur, ease: "sine.inOut" }, 0);
      }
    } else if (bg.t === "map") {
      map = H("div", "mha-img", world, "", "background-image:url(" + bg.src + ")");
      world.style.transformOrigin = "0 0";
      var c0 = bg.cam || { cx: 540, cy: 760, z: 1 };
      var cam = function (c) {   // the view never leaves the map: centre clamped so no blank edge shows
        var cx = Math.min(Math.max(c.cx, 540 / c.z), SW - 540 / c.z), cy = Math.min(Math.max(c.cy, FY / c.z), SH - FY / c.z);
        return { x: 540 - cx * c.z, y: FY - cy * c.z, scale: c.z };
      };
      gsap.set(world, cam(c0));
      var last = c0;
      camGoTo = function (c, a, b, e) {   // a -> b seconds
        tl.fromTo(world, cam(last), Object.assign(cam(c), { duration: b - a, ease: ease(e) }), a);
        last = c;
      };
      bg.grid !== false && H("div", "mha-grid", ui);
    } else if (bg.t === "sea") {
      var sky = H("div", "mha-sky", world);
      var sea = H("div", "mha-sea", world);
    } else if (bg.t === "sky") {
      var ridgeSky = function (color, y0, amp, seed, depthx) {
        var sv = S("svg", { width: SW, height: SH, viewBox: "0 0 " + SW + " " + SH, class: "mha-svg" }, world), pts = ["0," + SH], X;
        for (X = 0; X <= SW; X += 40) pts.push(X + "," + Math.round(y0 - (Math.sin(X * 0.007 + seed) * amp + Math.sin(X * 0.019 + seed * 2.3) * amp * 0.45 + Math.abs(Math.sin(X * 0.043 + seed * 3.1)) * amp * 0.25)));
        pts.push(SW + "," + SH);
        S("polygon", { points: pts.join(" "), fill: color }, sv);
        tl.fromTo(sv, { x: -depthx }, { x: depthx, duration: dur, ease: "none" }, 0);
      };   // sky gradient by tone, drifting cloud banks (deterministic), optional stars
      var tone = { day: ["#5b8fc4", "#a9cbe6", "#e8f0f3"], dusk: ["#2a2f5a", "#b0587a", "#f2b36b"], storm: ["#1d2630", "#41505c", "#6d7d88"], night: ["#050914", "#0f1c3a", "#25406a"] }[bg.tone || "dusk"];
      H("div", "mha-img", world, "", "background:linear-gradient(" + tone[0] + "," + tone[1] + " 55%," + tone[2] + ")");
      if (bg.tone === "night") for (var st = 0; st < 60; st++) H("div", "mha-star", world, "", "left:" + Math.round(((st * 0.618 + 0.1) % 1) * 1080) + "px;top:" + Math.round(((st * 0.377 + 0.2) % 1) * 900) + "px;opacity:" + (0.3 + (st % 5) / 8));
      if (bg.land !== false) {   // far land and a sea line low in the frame: the plane has a horizon to fly over
        var hz = { day: ["#6e8fa8", "#4d6f8a"], dusk: ["#4a3f66", "#2e2a4c"], storm: ["#3a4651", "#28323c"], night: ["#0d1830", "#08101f"] }[bg.tone || "dusk"];
        ridgeSky(hz[0], 1500, 90, 1.7, 30); ridgeSky(hz[1], 1620, 70, 4.1, 55);
        H("div", "mha-haze", world, "", "top:1380px");
      }
      for (var c = 0; c < 8; c++) {
        var cw = 460 + (c % 3) * 180, ch = 190 + (c % 2) * 40;
        var cl = H("div", "mha-cloud", world, "", "top:" + (230 + c * 150 + (c % 2) * 70) + "px;width:" + cw + "px;height:" + ch + "px;opacity:" + (bg.tone === "night" ? 0.25 : bg.tone === "storm" ? 0.55 : 0.9));
        var csv = S("svg", { width: cw, height: ch, viewBox: "0 0 " + cw + " " + ch }, cl);
        S("ellipse", { cx: cw * 0.5, cy: ch * 0.8, rx: cw * 0.44, ry: ch * 0.2, fill: "#b9c8d6" }, csv);   // the flat grey belly first, the white puffs over it
        [[0.18, 0.66, 0.2], [0.34, 0.46, 0.26], [0.52, 0.4, 0.3], [0.7, 0.5, 0.25], [0.84, 0.66, 0.18]].forEach(function (cc) { S("circle", { cx: cc[0] * cw, cy: cc[1] * ch, r: cc[2] * ch * 1.15, fill: "#ffffff" }, csv); });
        tl.fromTo(cl, { x: -300 + ((c * 377) % 1200) }, { x: -300 + ((c * 377) % 1200) - 300 - c * 50, duration: dur, ease: "none" }, 0);
      }
    } else if (bg.t === "mountain") {   // a sky, far ridges and one big peak (bg.peak) drawn with a seeded jagged edge; slow parallax drift
      var mt = { dusk: ["#1d2547", "#7a5a8a", "#f0a870"], day: ["#4f86bf", "#a9cbe6", "#e8f0f3"], night: ["#04070f", "#0c1a34", "#21365a"], storm: ["#1b2229", "#3d4a55", "#6b7a85"] }[bg.tone || "dusk"];
      H("div", "mha-img", world, "", "background:linear-gradient(" + mt[0] + "," + mt[1] + " 60%," + mt[2] + ")");
      var pk = bg.peak || { x: 540, y: 620, w: 980, base: 1500 };
      function ridge(color, y0, amp, seed, snow, depthx) {
        var sv = S("svg", { width: SW, height: SH, viewBox: "0 0 " + SW + " " + SH, class: "mha-svg" }, world), pts = ["0," + SH], X;
        for (X = 0; X <= SW; X += 40) {
          var h = Math.sin(X * 0.007 + seed) * amp + Math.sin(X * 0.019 + seed * 2.3) * amp * 0.45 + Math.abs(Math.sin(X * 0.043 + seed * 3.1)) * amp * 0.25;
          pts.push(X + "," + Math.round(y0 - h));
        }
        pts.push(SW + "," + SH);
        S("polygon", { points: pts.join(" "), fill: color }, sv);
        tl.fromTo(sv, { x: -depthx }, { x: depthx, duration: dur, ease: "none" }, 0);
      }
      ridge("#2a3558", 1050, 170, 1.1, 0, 30); ridge("#1d2745", 1180, 150, 2.7, 0, 55);
      var peak = S("svg", { width: SW, height: SH, viewBox: "0 0 " + SW + " " + SH, class: "mha-svg" }, world);
      var L1 = [], R1 = [], k2;
      for (k2 = 0; k2 <= 10; k2++) { var u = k2 / 10, jag = (k2 % 2 ? 1 : -1) * (14 + 10 * Math.sin(k2 * 1.9)) * (1 - u * 0.4); L1.push([pk.x - (pk.w / 2) * u + jag, pk.y + (pk.base - pk.y) * u]); R1.push([pk.x + (pk.w / 2) * u - jag, pk.y + (pk.base - pk.y) * u]); }
      S("polygon", { points: [[pk.x, pk.y]].concat(R1.slice(1), L1.slice(1).reverse()).map(function (p) { return p.join(","); }).join(" "), fill: "#34415f" }, peak);
      S("polygon", { points: [[pk.x, pk.y], [pk.x + 90, pk.y + 170], [pk.x + 30, pk.y + 150], [pk.x - 20, pk.y + 220], [pk.x - 60, pk.y + 160], [pk.x - 110, pk.y + 190]].map(function (p) { return p.join(","); }).join(" "), fill: "#eef3f7" }, peak);
      S("polygon", { points: [[pk.x, pk.y], [pk.x + pk.w * 0.5, pk.base], [pk.x + 30, pk.base]].map(function (p) { return p.join(","); }).join(" "), fill: "rgba(0,0,0,.28)" }, peak);
      H("div", "mha-ground", world, "", "top:1480px");
      if (bg.fog !== false) { var mf = H("div", "mha-fog", ui, "", "top:900px"); tl.fromTo(mf, { x: -120, opacity: 0.2 }, { x: 120, opacity: 0.45, duration: dur, ease: "sine.inOut" }, 0); }
    } else if (bg.t === "road") {   // night road in side view: sky, far ridge, a road whose centre line streams past
      H("div", "mha-img", world, "", "background:linear-gradient(#050914,#0f1c3a 55%,#25406a)");
      for (var st3 = 0; st3 < 50; st3++) H("div", "mha-star", world, "", "left:" + Math.round(((st3 * 0.618 + 0.1) % 1) * 1080) + "px;top:" + Math.round(((st3 * 0.377 + 0.2) % 1) * 800) + "px;opacity:" + (0.3 + (st3 % 5) / 8));
      var rsv = S("svg", { width: SW, height: SH, viewBox: "0 0 " + SW + " " + SH, class: "mha-svg" }, world), rp2 = ["0," + SH];
      for (var x6 = 0; x6 <= SW; x6 += 40) rp2.push(x6 + "," + Math.round(1060 - Math.abs(Math.sin(x6 * 0.006 + 1)) * 190 - Math.sin(x6 * 0.02) * 30));
      rp2.push(SW + "," + SH); S("polygon", { points: rp2.join(" "), fill: "#0b1426" }, rsv);
      tl.fromTo(rsv, { x: -20 }, { x: 20, duration: dur, ease: "none" }, 0);
      H("div", "mha-road", world, "");
      var cl2 = H("div", "mha-roadline", world, "");
      tl.fromTo(cl2, { backgroundPositionX: "0px" }, { backgroundPositionX: "-1200px", duration: dur, ease: "none" }, 0);
    } else if (bg.t === "video") {   // a shot only the Python engine draws (ship vanish), rendered to a clip (static video markup)
      var vid = root.querySelector("video");   // markup in the template so HyperFrames seeks it; moved into the world so the wipe reveals it
      if (vid) { vid.className = "mha-video"; world.appendChild(vid); }
    } else if (bg.t === "paper") {
      H("div", "mha-desk", world);
    } else if (bg.t === "night") {
      H("div", "mha-night", world);
    }
    if (bg.open && motion) {
      const tr=spec.transition, duration=Math.min(.8,tr.duration || 0);
      if (tr.render_as==='mask') tl.fromTo(stage,{clipPath:motion.direction==='left'?'inset(0% 0% 0% 100%)':'inset(0% 100% 0% 0%)'}, {clipPath:'inset(0% 0% 0% 0%)',duration,ease:'sine.inOut'},0);
      else if (duration) tl.fromTo(stage,{opacity:0},{opacity:1,duration,ease:'sine.inOut'},0);
    } else if (bg.open) {   // wipe up over the previous scene (it stays underneath): the picture settles from a slight zoom
      tl.fromTo(stage, { clipPath: "inset(100% 0% 0% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 0.7, ease: "power3.inOut" }, 0);
      if (bg.t !== "map") tl.fromTo(world, { scale: 1.07 }, { scale: 1, duration: 0.9, ease: "power2.out", transformOrigin: "50% 50%" }, 0);   // (a map's world scale belongs to its camera)
    }
    if (bg.frame) H("div", "mha-frame", stage);   // photo-print border: the picture reads as an archive print
    if (bg.t !== "video") {   // the clip already has its own vignette and grain
      H("div", "mha-vig", stage);
      var grain = H("div", "mha-grain", stage);
      tl.fromTo(grain, { backgroundPosition: "0px 0px" }, { backgroundPosition: "90px 60px", duration: dur, ease: "none" }, 0);
    }

    if (spec.thumb) {   // frame 0 is the thumbnail: a hook picture with big type, gone after 0.3 s
      var th = H("div", "mha-thumb", stage, "", "background-image:url(" + spec.thumb.src + ")");
      var box = H("div", "mha-thumbtext", th);
      spec.thumb.lines.forEach(function (ln) {
        var tx = H("div", "mha-thumbline", box, ln.text);
        tx.style.color = ln.color;
        var fs = ln.size || 150;
        tx.style.fontSize = fs + "px";
        while (tx.scrollWidth > 900 && fs > 40) { fs -= 6; tx.style.fontSize = fs + "px"; }
      });
      tl.set(th, { opacity: 0 }, spec.thumb.hold || 0.3);
    }
    function late(el, from, to, at) {   // an effect that only exists from its own beat on: invisible before, no pre-roll state
      gsap.set(el, { opacity: 0 });
      to.immediateRender = false;   // (fromTo reads it from the end vars)
      tl.fromTo(el, from, to, at);
    }
    /* ---------- helpers bound to this scene ---------- */
    function pathLen(pts) { var L = [0]; for (var i = 1; i < pts.length; i++) L.push(L[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); return L; }
    function at(pts, L, f) {   // position + heading along a polyline at fraction f
      var d = L[L.length - 1] * f, i = 1;
      while (i < L.length - 1 && L[i] < d) i++;
      var u = (d - L[i - 1]) / Math.max(1e-6, L[i] - L[i - 1]);
      return { x: pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * u, y: pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * u,
               a: Math.atan2(pts[i][1] - pts[i - 1][1], pts[i][0] - pts[i - 1][0]) * 180 / Math.PI };
    }
    function pill(parent, text, x, y, o) {
      o = o || {};
      return C(H("div", "mha-pill" + (o.gold ? " gold" : ""), parent, text, "left:" + x + "px;top:" + y + "px"));
    }

    // Scene-local GSAP tracks; absolute seeks must reproduce every part without callbacks.
    for (const layer of spec.motifs || []) {
      const el = H('img','',world,null,'position:absolute;left:0;top:0;pointer-events:none');
      el.src = layer.asset;
      const [ax,ay] = layer.anchor;
      gsap.set(el,{width:layer.width*SW,xPercent:-100*ax,yPercent:-100*ay,
        transformOrigin:`${100*ax}% ${100*ay}%`,x:layer.position[0]*SW,y:layer.position[1]*SH,opacity:0});
      for (const key of layer.keyframes) {
        const props = value => {
          if (key.property==='position') return {x:value[0]*SW,y:value[1]*SH};
          if (key.property==='reveal') return {clipPath:`inset(0% ${100*(1-value)}% 0% 0%)`};
          return {[key.property]:value};
        };
        const from = props(key.from);
        if (key.property==='reveal') gsap.set(el,from);
        tl.fromTo(el,from,{...props(key.to),duration:key.end-key.start,immediateRender:false,
          ease:u=>engine.ease(key.easing,u,2)},key.start);
      }
    }

    /* ---------- beats ---------- */
    var titleBottom = null;
    B.forEach(function (b) {
      var a = b.t0, e = b.t1 || dur;
      if (b.type === "title") {
        var t = H("div", "mha-title", ui, b.text, "top:" + (b.y || 420) + "px");
        var tfs = 92; while ((t.scrollHeight > 230 || t.scrollWidth > 900) && tfs > 44) { tfs -= 4; t.style.fontSize = tfs + "px"; }   // a long title shrinks to at most three lines
        tl.fromTo(t, { opacity: 0, scale: 1.18, y: 20 }, { opacity: 1, scale: 1, y: 0, duration: 1.1, ease: "power3.out" }, a);
        if (t.scrollHeight > 130) { t.style.lineHeight = "1.08"; t.style.letterSpacing = ".08em"; var scr = H("div", "mha-scrim", ui, "", "top:" + ((b.y || 420) - 150) + "px"); ui.insertBefore(scr, t); fade(tl, scr, a, b.t1 || 0, 0); }   // a long, wrapped title gets a dark band behind it
        titleBottom = (b.y || 420) + Math.max(110, t.scrollHeight + 20) + 50;
        if (b.sub) { var s = H("div", "mha-sub", ui, b.sub, "top:" + ((b.y || 420) + Math.max(110, t.scrollHeight + 20)) + "px"); fade(tl, s, a + 0.5); }
        if (b.t1) tl.to([t].concat(s ? [s] : []), { opacity: 0, duration: 0.5 }, b.t1 - 0.5);
      } else if (b.type === "label") {
        var l = pill(b.world ? world : ui, b.text, b.x == null ? 540 : b.x, b.after_title && titleBottom != null ? Math.max(b.y, titleBottom + 70) : b.y, { gold: b.gold });
        if (b.zs) gsap.set(l, { scale: b.zs });
        if (motion) {
          enter(l,a,b.zs||1);
          if (b.t1) tl.to(l,{opacity:0,duration:.35},b.t1-.35);
        } else fade(tl, l, a, b.t1);
      } else if (b.type === "cam") {
        camGoTo && camGoTo({ cx: b.cx, cy: b.cy, z: b.z }, a, e, b.ease);
      } else if (b.type === "marker") {
        var m = C(H("div", "mha-marker" + (b.kind === "q" ? " q" : ""), world, b.kind === "q" ? "?" : "<i></i>", "left:" + b.x + "px;top:" + b.y + "px"));
        if (motion) enter(m,a,1);
        else tl.fromTo(m, { opacity: 0, scale: 2.4 }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2)" }, a);
        if (b.text) { var ml = pill(world, b.text, b.x, b.y + (b.dy == null ? 64 : b.dy)); gsap.set(ml, { scale: b.zs || 1 }); fade(tl, ml, a + 0.2); }
      } else if (b.type === "plan") {   // the planned route, dashed and faint: where the vehicle was heading
        var psv = S("svg", { width: SW, height: SH, viewBox: "0 0 " + SW + " " + SH, class: "mha-svg" }, world);
        var pp = S("path", { d: "M" + b.pts.map(function (p) { return p[0] + " " + p[1]; }).join("L"), fill: "none", stroke: "#efe6d2", "stroke-width": 5, "stroke-dasharray": "18 16", "stroke-linecap": "round" }, psv);
        tl.fromTo(pp, { opacity: 0 }, { opacity: 0.55, duration: 0.8 }, a);
      } else if (b.type === "sail") {
        var pts = b.pts, L = pathLen(pts), total = L[L.length - 1], z = b.z || 1;
        var svg = S("svg", { width: SW, height: SH, viewBox: "0 0 " + SW + " " + SH, class: "mha-svg" }, world);
        if (b.road) S("path", { d: "M" + pts.map(function (p) { return p[0] + " " + p[1]; }).join("L"), fill: "none", stroke: "#1b1f25", "stroke-width": (b.w || 9) * 2.6, "stroke-linecap": "round", "stroke-linejoin": "round", opacity: 0.85 }, svg);
        var trail = S("path", { d: "M" + pts.map(function (p) { return p[0] + " " + p[1]; }).join("L"), fill: "none", stroke: b.color || "#f2c46b",
          "stroke-width": b.w || 9, "stroke-linecap": "round", "stroke-linejoin": "round", "stroke-dasharray": total + " " + (total + 40) }, svg);
        var glow = S("path", { d: trail.getAttribute("d"), fill: "none", stroke: b.color || "#f2c46b", "stroke-width": (b.w || 9) * 3, opacity: 0.18, "stroke-linecap": "round",
          "stroke-dasharray": total + " " + (total + 40) }, svg);
        tl.fromTo([trail, glow], { strokeDashoffset: total }, { strokeDashoffset: 0, duration: e - a, ease: "none" }, a);
        var vk = b.vehicle === "plane" ? "plane" : b.vehicle === "car" ? "car" : b.vehicle === "hiker" ? "hiker" : "hull";
        var v = H("div", "mha-vehicle", world, ICON[vk], vbox(b.vehicle, b.size || 150));
        var head = H("div", "mha-head", world);
        var n = Math.max(2, Math.ceil((e - a) * 6)), p0 = at(pts, L, 0), keys = [], hk = [];
        for (var i = 1; i <= n; i++) {
          var q = at(pts, L, i / n), flip = (pts[pts.length - 1][0] < pts[0][0]);
          keys.push({ x: q.x, y: q.y - (b.vehicle === "plane" ? 0 : 6), rotation: b.vehicle === "plane" ? q.a + 90 : 0, duration: (e - a) / n, ease: "none" });
          hk.push({ x: q.x, y: q.y, duration: (e - a) / n, ease: "none" });
        }
        gsap.set([v, head], { xPercent: -50, yPercent: -80 });
        gsap.set(head, { yPercent: -50 });
        if (pts[pts.length - 1][0] < pts[0][0] && b.vehicle !== "plane" && b.vehicle !== "hiker") gsap.set(v.firstChild, { scaleX: -1 });
        tl.fromTo(v, { opacity: 0, x: p0.x, y: p0.y }, { opacity: 1, x: p0.x, y: p0.y, duration: 0.3 }, a - 0.3);
        tl.fromTo(head, { opacity: 0, x: p0.x, y: p0.y }, { opacity: b.vehicle === "plane" ? 1 : 0, x: p0.x, y: p0.y, duration: 0.3 }, a - 0.3);
        tl.to(v, { keyframes: keys }, a);
        tl.to(head, { keyframes: hk }, a);
        tl.fromTo(head, { scale: 1 }, { scale: 1.5, duration: 0.5, yoyo: true, repeat: Math.max(1, Math.floor((e - a) / 0.5)) * 1 - 0 }, a);
        if (b.bob !== false) tl.fromTo(v.firstChild, { rotation: -2 }, { rotation: 2, duration: 1.2, yoyo: true, repeat: Math.max(1, Math.floor((e - a) / 1.2)), ease: "sine.inOut" }, a);
        if (b.follow && camGoTo) {   // camera sails with the vehicle: sampled along the route
          var steps = Math.max(2, Math.ceil((e - a) / 0.4));
          for (var s2 = 0; s2 < steps; s2++) {
            var qa = at(pts, L, s2 / steps), qb = at(pts, L, (s2 + 1) / steps);
            camGoTo({ cx: qb.x, cy: qb.y, z: b.follow }, a + (e - a) * s2 / steps, a + (e - a) * (s2 + 1) / steps, "none");
          }
        }
        if (b.fadeAt != null) tl.to([v, head], { opacity: 0, duration: 0.12 }, b.fadeAt);
      } else if (b.type === "sink") {   // top-view marker goes down: tilt, shrink, ripples, bubbles, red question mark
        var cx = b.x, cy = b.y;
        var sv = H("div", "mha-vehicle", world, ICON[b.vehicle === "plane" ? "plane" : "hull"], "left:0;top:0;" + vbox(b.vehicle, b.size || 150));
        gsap.set(sv, { xPercent: -50, yPercent: -80, x: cx, y: cy - 6 });
        gsap.set(sv, { opacity: 0 });
        tl.set(sv, { opacity: 1 }, a);   // the sinking copy only exists from its own beat on
        tl.fromTo(sv, { rotation: 0, scale: 1 }, { rotation: 26, scale: 0.8, duration: 0.7, ease: "power2.out" }, a);
        tl.to(sv, { y: cy + 70, rotation: 48, scale: 0.35, opacity: 0, duration: e - a - 0.7, ease: "power2.in" }, a + 0.7);
        for (var r = 0; r < 4; r++) {
          var ring = C(H("div", "mha-ripple", world, "", "left:" + cx + "px;top:" + cy + "px"));
          late(ring, { scale: 0.2, opacity: 0.9 }, { scale: 2.6 + r * 0.4, opacity: 0, duration: 1.8, ease: "power2.out" }, a + 0.3 + r * 0.45);
        }
        for (var q2 = 0; q2 < 7; q2++) {
          var bub = C(H("div", "mha-bubble", world, "", "left:" + (cx + (q2 - 3) * 14) + "px;top:" + cy + "px"));
          tl.fromTo(bub, { y: 0, opacity: 0, scale: 0.4 }, { y: -50 - (q2 % 3) * 26, opacity: 0.85, scale: 1, duration: 1.4, ease: "power1.out" }, a + 0.8 + q2 * 0.18);
          tl.to(bub, { opacity: 0, duration: 0.4 }, a + 1.8 + q2 * 0.18);
        }
        var qm = C(H("div", "mha-q", world, "?", "left:" + cx + "px;top:" + (cy - 10) + "px"));
        tl.fromTo(qm, { opacity: 0, scale: 1.8 }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2)" }, e - 0.2);
        tl.fromTo(qm, { scale: 1 }, { scale: 1.12, duration: 0.9, yoyo: true, repeat: Math.max(1, Math.floor((dur - e) / 0.9)), ease: "sine.inOut" }, e + 0.3);
      } else if (b.type === "wave") {   // radio / phone signal rings leaving a point
        var wx = b.x, wy = b.y, cnt = Math.max(3, Math.floor((e - a) / 0.55));
        for (var w = 0; w < cnt; w++) {
          var wr = C(H("div", "mha-ripple sig", b.world === false ? ui : world, "", "left:" + wx + "px;top:" + wy + "px"));
          late(wr, { scale: 0.15, opacity: 0.9 }, { scale: b.scale || 3.2, opacity: 0, duration: 1.6, ease: "power1.out" }, a + w * 0.55);
        }
      } else if (b.type === "call") {   // ringing phone / radio: icon shakes, rings expand, waveform runs, message is typed, then the signal drops
        var panel = H("div", "mha-call", ui);
        var ic = H("div", "mha-callicon", panel, ICON[b.kind === "radio" ? "radio" : "phone"]);
        for (var g = 0; g < 4; g++) { var rg = H("div", "mha-ring", panel); tl.fromTo(rg, { scale: 0.4, opacity: 0.8 }, { scale: 2.4, opacity: 0, duration: 1.5, ease: "power1.out" }, a + 0.2 + g * 0.4); }
        tl.fromTo(panel, { opacity: 0 }, { opacity: 1, duration: 0.3 }, a);
        var sh = []; for (var j = 0; j < 14; j++) sh.push({ rotation: j % 2 ? 7 : -7, duration: 0.07, ease: "none" });
        tl.fromTo(ic, { scale: 0.6, rotation: 0 }, { scale: 1, duration: 0.4, ease: "back.out(2)" }, a);
        tl.to(ic, { keyframes: sh }, a + 0.3);
        var bars = H("div", "mha-bars", panel), nb = 28, barEls = [];
        for (var u = 0; u < nb; u++) barEls.push(H("i", "", bars));
        var tEnd = b.lost ? e - 1.0 : e;
        for (var u2 = 0; u2 < nb; u2++) {
          var kf = [], T = Math.max(1, Math.floor((tEnd - a - 0.6) / 0.18));
          for (var m2 = 0; m2 < T; m2++) kf.push({ scaleY: 0.15 + 0.85 * Math.abs(Math.sin(u2 * 1.7 + m2 * 0.9 + Math.sin(m2 * 0.37) * 2)), duration: 0.18, ease: "sine.inOut" });
          gsap.set(barEls[u2], { transformOrigin: "50% 50%", scaleY: 0.15 });
          tl.to(barEls[u2], { keyframes: kf }, a + 0.6);
          if (b.lost) tl.to(barEls[u2], { scaleY: 0.04, duration: 0.25, ease: "power2.in" }, tEnd);
        }
        if (b.label) { var cl = H("div", "mha-calllabel", panel, b.label); fade(tl, cl, a + 0.2); }
        var msg = H("div", "mha-msg", panel, "");
        var txt = b.text || "", chars = [];
        var words = txt.split(" ");   // letters typed one by one; a long line wraps between words, never off the frame
        words.forEach(function (w, wi) {
          var ws = H("span", "mha-word", msg, "");
          for (var ci = 0; ci < w.length; ci++) chars.push(H("span", "", ws, w[ci]));
          if (wi < words.length - 1) chars.push(H("span", "", msg, " "));
        });
        gsap.set(chars, { opacity: 0 });
        var t0m = a + (b.type_at || 1.0), per = Math.min(0.07, Math.max(0.02, (b.type_for || 1.6) / Math.max(1, chars.length)));
        chars.forEach(function (c, i3) { tl.set(c, { opacity: 1 }, t0m + i3 * per); });
        if (b.lost) {
          var lost = H("div", "mha-lost", panel, "SINYAL HILANG");
          tl.fromTo(lost, { opacity: 0, scale: 1.3 }, { opacity: 1, scale: 1, duration: 0.25, ease: "power2.out" }, tEnd);
          tl.fromTo(panel, { x: 0 }, { keyframes: [{ x: -14, duration: 0.05 }, { x: 12, duration: 0.05 }, { x: -8, duration: 0.05 }, { x: 0, duration: 0.05 }] }, tEnd);
          tl.to(msg, { opacity: 0.25, duration: 0.3 }, tEnd);
        }
        tl.to(panel, { opacity: 0, duration: 0.4 }, e - 0.4);
      } else if (b.type === "stamp") {
        var st = H("div", "mha-stamp" + (b.red === false ? " ink" : ""), ui, b.text, "top:" + (b.y || 1050) + "px");
        st.setAttribute("data-layout-allow-overlap", "");   // a stamp lands on top of the page on purpose
        if (motion) {
          tl.fromTo(st,{opacity:0,scale:1.18,rotation:-3},{opacity:1,scale:.98,rotation:-7,duration:.2,ease:'power2.in'},a);
          tl.to(st,{scale:1,duration:.32,ease:'back.out('+motion.overshoot+')'},a+.2);
        } else {
          tl.fromTo(st, { opacity: 0, scale: 2.2, rotation: -2 }, { opacity: 1, scale: 1, rotation: -7, duration: 0.22, ease: "power4.in" }, a);
          tl.fromTo(world, { x: 0 }, { keyframes: [{ x: -4, duration: 0.06 }, { x: 4, duration: 0.06 }, { x: -2, duration: 0.06 }, { x: 0, duration: 0.06 }] }, a + 0.2);
        }
      } else if (b.type === "count") {
        var cn = H("div", "mha-count", ui, "0", "top:" + (b.y || 360) + "px"), o = { v: b.from || 0 };
        tl.fromTo(cn, { opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1, duration: 0.3 }, a);
        var steps2 = 24;
        for (var s3 = 1; s3 <= steps2; s3++) tl.set(cn, { textContent: String(Math.round((b.from || 0) + (b.to - (b.from || 0)) * (1 - Math.pow(1 - s3 / steps2, 2)))).replace(/\B(?=(\d{3})+(?!\d))/g, ".") }, a + (e - a) * s3 / steps2);
        tl.fromTo(cn, { scale: 1.12 }, { scale: 1, duration: 0.4, ease: "back.out(2)" }, e);
        if (b.label) { var cl2 = H("div", "mha-sub big", ui, b.label, "top:" + ((b.y || 360) + 240) + "px"); fade(tl, cl2, a + 0.6); }
      } else if (b.type === "people") {   // silhouettes appear in rows; optional fade-out one by one (never found)
        var wrap = H("div", "mha-people", b.world ? world : ui, "", "left:" + (b.x || 540) + "px;top:" + (b.y || 1000) + "px;");
        var per2 = Math.min(b.n, 22), cols = Math.ceil(per2 / (b.rows || 2)), out = [];
        for (var pi = 0; pi < per2; pi++) {
          var row = Math.floor(pi / cols), col = pi % cols, px = (col - (cols - 1) / 2) * (b.gap || 54) + (row % 2) * 20, py = row * (b.rowgap || 70);
          if (b.ring) { var ang = -Math.PI / 2 + 2 * Math.PI * pi / per2; px = Math.cos(ang) * b.ring; py = Math.sin(ang) * b.ring * 1.1; }
          var psc = b.scale || 1, pe = H("div", "mha-person", wrap, ICON.person, "left:" + px + "px;top:" + py + "px;transform-origin:50% 100%;width:" + 38 * psc + "px;height:" + 66 * psc + "px;margin-left:" + (-19 * psc) + "px");
          const arrival=motion?a+Math.max(0,e-a-.4)*(pi+Math.abs(motion.stagger[pi]))/per2:a+(e-a)*((pi*7)%per2)/per2;
          if (motion) enter(pe,arrival,1);
          else tl.fromTo(pe, { opacity: 0, y: 14, scale: 1.3 }, { opacity: b.op || 0.95, y: 0, scale: 1, duration: 0.35, ease: "back.out(2)" }, arrival);
          tl.fromTo(pe, { y: 0 }, { y: -3, duration: 1.4 + (pi % 5) * 0.2, yoyo: true, repeat: 3, ease: "sine.inOut" }, motion?arrival+motion.lag:a+0.5);
          out.push(pe);
        }
        if (b.fade_at != null) out.forEach(function (pe, i4) { tl.to(pe, { opacity: 0, y: -18, duration: 0.7, ease: "power1.in" }, b.fade_at + (b.fade_for || 2.5) * ((i4 * 5) % per2) / per2); });
      } else if (b.type === "paper") {   // newspaper page with real text; lands, sways; the myth stamp follows as its own beat
        var pg = H("div", "mha-paper", ui, '<div class="mast">' + (b.masthead || "KABAR HARIAN") + '</div><h2>' + b.headline + '</h2><div class="deck">' + (b.deck || "") + '</div><div class="cols"><i></i><i></i><i></i></div>');
        tl.fromTo(pg, { y: 140, opacity: 0, rotation: -6 }, { y: 0, opacity: 1, rotation: -1.5, duration: 0.8, ease: motion?'back.out('+motion.overshoot*.6+')':'power4.out' }, a);
        if (motion) tl.fromTo(pg.querySelector('.deck'),{opacity:0,y:8},{opacity:1,y:0,duration:.5,ease:'sine.inOut'},a+motion.lag);
        tl.fromTo(pg, { rotation: -1.5 }, { rotation: -0.5, duration: Math.max(1, dur - a - 0.8), ease: "sine.inOut" }, a + 0.8);
      } else if (b.type === "flash") {
        var fl = H("div", "mha-flash", ui);
        tl.fromTo(fl, { opacity: 0 }, { keyframes: [{ opacity: 0.4, duration: 0.1, ease: "power2.out" }, { opacity: 0.12, duration: 0.14 }, { opacity: 0.25, duration: 0.1 }, { opacity: 0, duration: 0.7, ease: "power2.out" }] }, a);
      } else if (b.type === "tent") {   // a tent with a warm flickering light
        var glow = C(H("div", "mha-fire", world, "", "left:" + b.x + "px;top:" + (b.y - 10) + "px;width:" + (b.size || 120) * 2.2 + "px;height:" + (b.size || 120) * 2.2 + "px;opacity:.0;z-index:7"));
        var tn = H("div", "mha-vehicle", world, ICON.tent, "width:" + (b.size || 120) + "px;height:" + Math.round((b.size || 120) * 0.66) + "px");
        gsap.set(tn, { xPercent: -50, yPercent: -90, x: b.x, y: b.y, opacity: 0 });
        tl.fromTo(tn, { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2)", immediateRender: false }, a);
        for (var fk2 = 0; fk2 < Math.max(2, Math.floor((e - a) / 0.5)); fk2++) tl.to(glow, { opacity: fk2 % 2 ? 0.32 : 0.46, duration: 0.5, ease: "sine.inOut" }, a + fk2 * 0.5);
      } else if (b.type === "shake") {   // damped handheld shake of the whole stage
        var amp = b.amp || 18, kfs = [], n3 = Math.max(4, Math.round((e - a) / 0.05));
        for (var q3 = 0; q3 < n3; q3++) { var dk = Math.pow(1 - q3 / n3, 1.5); kfs.push({ x: Math.sin(q3 * 2.3 + 1) * amp * dk, y: Math.cos(q3 * 3.1) * amp * dk, rotation: Math.sin(q3 * 1.7) * 0.8 * dk, duration: 0.05, ease: "none" }); }
        kfs.push({ x: 0, y: 0, rotation: 0, duration: 0.05 });
        tl.to(stage, { keyframes: kfs }, a);
      } else if (b.type === "explode") {   // fireball, shock ring, flash, debris with gravity, smoke, shake
        var layer = b.world ? world : ui, ex = b.x, ey = b.y, es = b.scale || 1;
        var fire = C(H("div", "mha-fire", layer, "", "left:" + ex + "px;top:" + ey + "px"));
        late(fire, { scale: 0.1 * es, opacity: 1 }, { scale: 1.5 * es, opacity: 0, duration: 1.4, ease: "power2.out" }, a);
        tl.fromTo(fire, { filter: "brightness(2)" }, { filter: "brightness(1)", duration: 0.5, ease: "power2.out", immediateRender: false }, a);
        for (var r2 = 0; r2 < 2; r2++) { var sk = C(H("div", "mha-shock", layer, "", "left:" + ex + "px;top:" + ey + "px")); late(sk, { scale: 0.2, opacity: 0.9 }, { scale: (3.4 + r2) * es, opacity: 0, duration: 1.2 + r2 * 0.3, ease: "power2.out" }, a + r2 * 0.12); }
        var fl2 = H("div", "mha-flash", ui); late(fl2, { opacity: 0.8 }, { opacity: 0, duration: 0.5, ease: "power2.out" }, a);
        var deb = [], nd = 26, dst = { p: 0 };
        for (var d2 = 0; d2 < nd; d2++) { var dv = C(H("div", "mha-debris", layer, "", "left:" + ex + "px;top:" + ey + "px")); gsap.set(dv, { opacity: 0 }); deb.push(dv); }
        tl.to(dst, { p: 1, duration: 1.6, ease: "none", onUpdate: function () {
          var tt = dst.p * 1.6;
          deb.forEach(function (dv, i5) {
            var ang = i5 * 2.399963, sp = (160 + (i5 * 53) % 260) * es;
            gsap.set(dv, { opacity: tt <= 0.01 ? 0 : Math.max(0, 1 - tt / 1.6), x: Math.cos(ang) * sp * tt, y: Math.sin(ang) * sp * tt * 0.8 - 120 * tt + 420 * tt * tt, rotation: i5 * 40 + tt * 300, scale: 0.6 + (i5 % 4) * 0.35 });
          });
        } }, a);
        for (var sm = 0; sm < 5; sm++) { var sp2 = C(H("div", "mha-smoke", layer, "", "left:" + (ex + (sm - 2) * 50) + "px;top:" + (ey + 20) + "px")); late(sp2, { scale: 0.3 * es, opacity: 0, y: 0 }, { scale: (1.1 + sm * 0.15) * es, opacity: 0.9, y: -140 - sm * 30, duration: 2.2, ease: "power1.out" }, a + 0.25 + sm * 0.12); tl.to(sp2, { opacity: 0, duration: 1.2, ease: "power1.in" }, a + 1.6 + sm * 0.12); }
        tl.to(stage, { keyframes: [{ x: -16, y: 10, duration: 0.05 }, { x: 14, y: -12, duration: 0.05 }, { x: -10, y: 8, duration: 0.05 }, { x: 8, y: -6, duration: 0.06 }, { x: -4, y: 3, duration: 0.07 }, { x: 0, y: 0, duration: 0.08 }] }, a);
      } else if (b.type === "fall") {   // a vehicle drops along a curve, spinning, trailing smoke; (x0,y0) -> (x1,y1)
        var lay2 = b.world ? world : ui, vk2 = b.vehicle === "plane" ? "plane_side" : b.vehicle === "car" ? "car" : "hull";
        var fv = H("div", "mha-vehicle", lay2, ICON[vk2], "width:" + (b.size || 200) + "px;height:" + Math.round((b.size || 200) * (vk2 === "plane_side" ? 0.36 : vk2 === "car" ? 0.44 : 0.58)) + "px");
        gsap.set(fv, { xPercent: -50, yPercent: -50, opacity: 0 });
        tl.set(fv, { opacity: 1, x: b.x0, y: b.y0, rotation: b.r0 != null ? b.r0 : (b.vehicle === "plane" ? 4 : 0) }, a);
        tl.to(fv, { x: b.x1, duration: e - a, ease: "none" }, a);
        tl.to(fv, { y: b.y1, duration: e - a, ease: "power2.in" }, a);
        tl.to(fv, { rotation: (b.r0 || 0) + (b.spin != null ? b.spin : (b.vehicle === "plane" ? 62 : 120)), duration: e - a, ease: "power2.in" }, a);
        tl.set(fv, { opacity: 0 }, e + 0.02);
        var nt = Math.max(8, Math.round((e - a) / 0.12));
        for (var m3 = 1; m3 <= nt; m3++) {
          var f3 = m3 / nt, tm = a + (e - a) * f3, yy = b.y0 + (b.y1 - b.y0) * f3 * f3, xx = b.x0 + (b.x1 - b.x0) * f3;
          var pf = C(H("div", "mha-smoke", lay2, "", "left:" + xx + "px;top:" + yy + "px;width:120px;height:120px"));
          late(pf, { scale: 0.3, opacity: 0.8 }, { scale: 1.6, opacity: 0, duration: 1.1, ease: "power1.out" }, tm);
        }
      } else if (b.type === "radar") {   // scope with a sweeping line and a contact; the contact disappears and the text says so
        var rd = H("div", "mha-radar", ui), sw = H("div", "mha-sweep", rd), turns = Math.max(1, Math.round((e - a) / 2));
        tl.fromTo(rd, { opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(1.6)" }, a);
        tl.fromTo(sw, { rotation: 0 }, { rotation: 360 * turns, duration: e - a, ease: "none" }, a);
        var bp = H("div", "mha-blip", rd, "", "left:" + (b.bx || 430) + "px;top:" + (b.by || 250) + "px");
        var lostAt = Math.min(Math.max(b.lost_at == null ? e - 1.5 : b.lost_at, a + 1.2), e - 0.7);
        gsap.set(bp, { opacity: 0 });
        for (var k3 = 0; k3 < turns; k3++) { var tt3 = a + 0.6 + k3 * 2; if (tt3 < lostAt) { tl.set(bp, { opacity: 1 }, tt3); tl.to(bp, { opacity: 0.25, duration: 1.6, ease: "power1.out" }, tt3 + 0.1); } }
        var rt = H("div", "mha-radartext", ui, b.text || "KONTAK HILANG"); gsap.set(rt, { opacity: 0 });
        tl.fromTo(rt, { opacity: 0, scale: 1.2 }, { opacity: 1, scale: 1, duration: 0.25, immediateRender: false }, lostAt);
        tl.to(rd, { opacity: 0, duration: 0.4 }, e - 0.4);
        tl.to(rt, { opacity: 0, duration: 0.3 }, e - 0.3);
      } else if (b.type === "snow" || b.type === "whiteout") {   // seek-safe falling snow (a phase tween redraws every flake); whiteout also fades a white veil in
        var cnt = b.type === "whiteout" ? 260 : (b.n || 120), flakes = [], ph = { p: 0 }, PHI = 0.6180339887498949;
        function fr(x) { return x - Math.floor(x); }
        for (var f4 = 0; f4 < cnt; f4++) { var dpt = Math.abs(Math.sin(f4 * 12.9898) * 43758.5453) % 1, szf = 3 + dpt * dpt * 16; flakes.push({ el: H("div", "mha-flake", ui, "", "width:" + szf + "px;height:" + szf + "px;opacity:" + (0.35 + dpt * 0.55)), lane: fr(f4 * PHI + 0.07), cyc: 3 + (dpt < 0.33 ? 0 : dpt < 0.66 ? 1 : 2) + (b.type === "whiteout" ? 2 : 0), phi: fr(f4 * 0.4142 + 0.37), sway: 8 + dpt * 30 }); }
        var span = e - a;
        tl.to(ph, { p: 1, duration: span, ease: "none", onUpdate: function () {
          flakes.forEach(function (fk) { var y = (-0.02 + fr(fk.cyc * ph.p + fk.phi) * 1.04) * SH, x = fk.lane * SW + fk.sway * Math.sin(2 * Math.PI * (fk.cyc + 1) * ph.p + fk.phi * 6); gsap.set(fk.el, { x: x, y: y }); });
        } }, a);
        flakes.forEach(function (fk) { gsap.set(fk.el, { opacity: 0 }); tl.set(fk.el, { opacity: parseFloat(fk.el.style.opacity) }, a); tl.set(fk.el, { opacity: 0 }, e); });
        if (b.type === "whiteout") { var wv = H("div", "mha-white", ui); gsap.set(wv, { opacity: 0 }); tl.fromTo(wv, { opacity: 0 }, { opacity: 0.88, duration: Math.min(2.4, span * 0.7), ease: "power2.in", immediateRender: false }, a); }
      } else if (b.type === "vanish") {   // the vehicle dissolves into nothing: fades and shrinks with a ring of dust
        var vv = H("div", "mha-vehicle", b.world === false ? ui : world, ICON[b.vehicle === "plane" ? "plane_side" : b.vehicle === "car" ? "car" : "hull"], "left:0;top:0;width:" + (b.size || 190) + "px;height:" + Math.round((b.size || 190) * (b.vehicle === "plane" ? 0.36 : b.vehicle === "car" ? 0.44 : 0.58)) + "px");
        gsap.set(vv, { xPercent: -50, yPercent: -50, x: b.x, y: b.y, opacity: 0 });
        tl.set(vv, { opacity: 1 }, a);
        tl.to(vv, { opacity: 0, scale: 0.4, duration: e - a, ease: "power2.in" }, a);
        for (var r5 = 0; r5 < 3; r5++) { var rg2 = C(H("div", "mha-ripple", b.world === false ? ui : world, "", "left:" + b.x + "px;top:" + b.y + "px")); late(rg2, { scale: 0.2, opacity: 0.8 }, { scale: 2.6, opacity: 0, duration: 1.6, ease: "power2.out" }, a + r5 * 0.4); }
      } else if (b.type === "sidevehicle") {   // side view crossing the frame: plane through clouds or car on a road, with a gentle bob
        var sk2 = b.vehicle === "plane" ? "plane_side" : "car", sz = b.size || 340;
        var sv2 = H("div", "mha-vehicle", world, ICON[sk2], "width:" + sz + "px;height:" + Math.round(sz * (sk2 === "car" ? 0.44 : 0.36)) + "px");
        gsap.set(sv2, { xPercent: -50, yPercent: -50 });
        var span2 = e - a, ns = Math.max(4, Math.round(span2 / 0.4)), ky = [], kr = [];
        for (var q4 = 1; q4 <= ns; q4++) {
          var u4 = q4 / ns, yb = (b.y1 == null ? b.y0 : b.y0 + (b.y1 - b.y0) * u4), wob = sk2 === "car" ? Math.sin(u4 * 40) * 1.2 : Math.sin(u4 * Math.PI * 3) * 16;
          ky.push({ x: b.x0 + (b.x1 - b.x0) * u4, y: yb + wob, duration: span2 / ns, ease: "sine.inOut" });
          kr.push({ rotation: sk2 === "car" ? 0 : Math.cos(u4 * Math.PI * 3) * 2.4 + ((b.y1 == null ? 0 : b.y1 - b.y0) / Math.abs(b.x1 - b.x0)) * 18, duration: span2 / ns, ease: "sine.inOut" });
        }
        gsap.set(sv2, { x: b.x0, y: b.y0 });
        tl.to(sv2, { keyframes: ky }, a);
        tl.fromTo(sv2.firstChild, { rotation: 0 }, { keyframes: kr }, a);
        if (b.until != null) tl.set(sv2, { opacity: 0 }, b.until);
      } else if (b.type === "sideship") {   // side view: ship sails, optional impact with an iceberg, then sinks behind the waves
        var skyh = bg.horizon || 1180;
        var ship = H("div", "mha-hull", world, b.steam ? ICON.steamhull : ICON.hull, "top:" + (skyh - 250) + "px");
        var berg = b.berg ? H("div", "mha-berg", world, ICON.berg, "top:" + (skyh - 190) + "px") : null;
        var front = H("div", "mha-sea-front", world, "", "top:" + skyh + "px");
        tl.fromTo(front, { backgroundPositionX: "0px" }, { backgroundPositionX: "-420px", duration: dur, ease: "none" }, 0);
        tl.fromTo(ship, { x: b.x0 != null ? b.x0 : -560 }, { x: b.x1 || 300, duration: (b.hit || e) - a, ease: "none" }, a);
        tl.fromTo(ship.firstChild, { y: 0, rotation: -1.2, transformOrigin: "50% 80%" }, { y: 6, rotation: 1.2, duration: 1.3, yoyo: true, repeat: Math.max(1, Math.floor((e - a) / 1.3)), ease: "sine.inOut" }, a);
        if (berg) tl.fromTo(berg, { x: 1180 }, { x: (b.x1 || 300) + 480, duration: (b.hit || e) - a, ease: "power1.out" }, a);
        if (b.hit) {
          var h = b.hit;
          tl.to(ship, { x: "+=40", duration: 0.2, ease: "power3.out" }, h);
          tl.fromTo(ship.firstChild, { rotation: 0 }, { rotation: 16, transformOrigin: "50% 100%", duration: 1.4, ease: "power2.inOut" }, h + 0.1);
          tl.to(ship, { y: 330, duration: Math.max(1, e - h - 0.4), ease: "power2.in" }, h + 0.9);
          tl.to(ship.firstChild, { rotation: 38, duration: Math.max(1, e - h - 0.4), ease: "power1.in" }, h + 1.4);
          for (var sp = 0; sp < 14; sp++) {
            var dr = C(H("div", "mha-drop", world, "", "left:" + ((b.x1 || 300) + 480 + sp * 6) + "px;top:" + (skyh - 20) + "px"));
            late(dr, { x: 0, y: 0, opacity: 1 }, { x: (sp - 7) * 26, y: -90 - (sp % 4) * 40, opacity: 0, duration: 1.2, ease: "power2.out" }, h + 0.05);
          }
          for (var bb = 0; bb < 9; bb++) {
            var bu = C(H("div", "mha-bubble", world, "", "left:" + ((b.x1 || 300) + 160 + bb * 36) + "px;top:" + (skyh + 20) + "px"));
            tl.fromTo(bu, { y: 0, opacity: 0 }, { y: -140 - (bb % 3) * 30, opacity: 0.8, duration: 1.8, ease: "power1.out" }, h + 1.8 + bb * 0.22);
            tl.to(bu, { opacity: 0, duration: 0.4 }, h + 3.2 + bb * 0.22);
          }
        }
        tl.to(ship, { opacity: 0, duration: 0.01 }, e);
      }
    });
    return { world: world, ui: ui };
  }
  return { build: build };
})();
