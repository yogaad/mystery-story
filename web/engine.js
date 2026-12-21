/* Mystery History Animator - browser preview engine.
 * Mirrors mha/engine/evaluate.py exactly (frame plan contract).
 * Reads the SAME scene JSON as the Python renderer. Do not change math here
 * without changing evaluate.py; tests/test_parity.py compares both via node. */
(function (root) {
  'use strict';
  const PI = Math.PI;
  const clamp01 = (t) => (t < 0 ? 0 : t > 1 ? 1 : t);
  const SPRING_K = 5.5, SPRING_W = 7.0, SPRING_N = 1 - Math.exp(-SPRING_K) * Math.cos(SPRING_W);
  const DAMP_K = 7.0, DAMP_N = 1 - (1 + DAMP_K) * Math.exp(-DAMP_K);
  const EASINGS = {
    linear: (t) => t,
    easeInOutSine: (t) => -(Math.cos(PI * t) - 1) / 2,
    easeInOutCubic: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
    easeOutCubic: (t) => 1 - Math.pow(1 - t, 3),
    easeInCubic: (t) => t * t * t,
    easeOutQuint: (t) => 1 - Math.pow(1 - t, 5),
    easeInOutQuad: (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    gentleSpring: (t) => (1 - Math.exp(-SPRING_K * t) * Math.cos(SPRING_W * t)) / SPRING_N,
    smoothDamped: (t) => (1 - (1 + DAMP_K * t) * Math.exp(-DAMP_K * t)) / DAMP_N,
  };
  function ease(name, t, version = 1) {
    t = clamp01(t);
    const opts = name && typeof name === 'object' ? name : {};
    name = opts.type || name;
    if (version === 2) {
      if (t === 0 || t === 1) return t;
      if (name === 'easeInQuad') return t*t;
      if (name === 'easeInOutQuart') return t < .5 ? 8*t**4 : 1-8*(1-t)**4;
      if (name === 'easeOutBack') return 1+(t-1)**2*(t-1+(opts.overshoot ?? 1.7)*t);
      if (name === 'spring') return 1-(1-t*t)*Math.exp(-Math.max(0,opts.damping ?? 6)*t)*Math.cos(Math.sqrt(Math.max(0,opts.stiffness ?? 81))*t);
      if (name === 'cubic-bezier') {
        const [x,y,u,v] = opts.points, curve = (a,b,q) => 3*q*(1-q)*((1-q)*a+q*b)+q**3;
        let lo = 0, hi = 1;
        for (let i=0; i<28; i++) {
          const mid = (lo+hi)/2;
          if (curve(x,u,mid)<t) lo=mid; else hi=mid;
        }
        return curve(y,v,(lo+hi)/2);
      }
    }
    const fn = EASINGS[name || 'easeInOutSine'] || EASINGS.easeInOutSine;
    return fn(t);
  }

  // ---- deterministic value noise (identical to noise.py) ----
  function hash01(i, seed) {
    let h = (Math.imul(i >>> 0, 374761393) + Math.imul(seed >>> 0, 668265263)) >>> 0;
    h = Math.imul((h ^ (h >>> 13)) >>> 0, 1274126177) >>> 0;
    h = (h ^ (h >>> 16)) >>> 0;
    return h / 4294967295;
  }
  function noise1(x, seed) {
    seed = seed || 0;
    const i = Math.floor(x), f = x - i;
    const a = hash01(i, seed), b = hash01(i + 1, seed);
    const u = f * f * (3 - 2 * f);
    return a + (b - a) * u;
  }
  function fbm(x, seed) {
    seed = seed || 0;
    return noise1(x, seed) * 0.67 + noise1(x * 2.13 + 11.7, seed + 7) * 0.33;
  }

  const lerp = (a, b, u) => a + (b - a) * u;
  function evalKeyframes(keyframes, prop, base, t) {
    const kfs = (keyframes || []).filter((k) => k.property === prop);
    if (!kfs.length) return base;
    kfs.sort((a, b) => (a.start || 0) - (b.start || 0));
    if (t < (kfs[0].start || 0)) return kfs[0].from;
    let cur = kfs[0];
    for (const k of kfs) if ((k.start || 0) <= t) cur = k;
    const s = cur.start || 0, e = cur.end || 0;
    if (e <= s || t >= e) return cur.to;
    const u = ease(cur.easing || 'easeInOutSine', (t - s) / (e - s), cur.motion_version);
    if (Array.isArray(cur.from)) return cur.from.map((a, i) => lerp(a, cur.to[i], u));
    return lerp(cur.from, cur.to, u);
  }
  const smoothstep = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };

  function evalMotions(motions, t) {
    const add = {}; let mul = 1.0;
    const put = (p, v) => { add[p] = (add[p] || 0) + v; };
    for (const m of motions || []) {
      if (m.enabled === false) continue;
      const typ = m.type, start = m.start || 0;
      const inten = m.intensity === undefined ? 1.0 : m.intensity;
      const ramp = m.ramp || 0;
      if (typ === 'oscillate' || typ === 'noise' || typ === 'drift') {
        if (t < start) continue;
        const env = ramp > 0 ? smoothstep((t - start) / ramp) : 1.0;
        for (const ch of m.channels || []) {
          if (typ === 'oscillate') {
            const lt = t - (ch.lag || 0);
            put(ch.prop, ch.amp * Math.sin(2 * PI * (lt / ch.period + (ch.phase || 0))) * inten * env);
          } else if (typ === 'noise') {
            const n = noise1(t * (ch.speed === undefined ? 1 : ch.speed), (m.seed || 0) + (ch.seed || 0)) * 2 - 1;
            put(ch.prop, ch.amp * n * inten * env);
          } else {
            put(ch.prop, ch.velocity * (t - start) * inten);
          }
        }
      } else if (typ === 'flicker') {
        if (t < start) continue;
        const n = fbm(t * (m.speed === undefined ? 3 : m.speed), m.seed || 0);
        mul *= 1 - (m.amount === undefined ? 0.2 : m.amount) * inten * n;
      } else if (typ === 'spin_settle') {
        if (t < start) continue;
        const lt = t - start;
        const v = m.amp * Math.exp(-(m.decay === undefined ? 2 : m.decay) * lt) * Math.cos(2 * PI * (m.freq === undefined ? 1 : m.freq) * lt);
        put(m.prop || 'rotation', v * inten);
      } else if (typ === 'flash') {
        let last = null;
        for (const ti of m.times || []) if (ti <= t) last = ti;
        if (last !== null) put(m.prop || 'opacity', (m.amount === undefined ? 1 : m.amount) * inten * Math.exp(-(m.decay === undefined ? 8 : m.decay) * (t - last)));
      } else if (typ === 'envelope') {
        const dur = Math.max(1e-6, m.duration === undefined ? 1 : m.duration);
        const p = ease(m.easing || 'easeOutQuint', (t - start) / dur);
        const w = (m.mode || 'in') === 'in' ? 1 - p : p;
        for (const [prop, d] of Object.entries(m.delta || {})) {
          if (prop === 'opacity_mul') mul *= 1 - (1 - d) * w;
          else put(prop, d * w * inten);
        }
      }
    }
    return [add, mul];
  }

  function evalLayer(layer, t) {
    const kf = layer.keyframes;
    const pos = evalKeyframes(kf, 'position', layer.position || [0.5, 0.5], t);
    const st = {
      x: pos[0], y: pos[1],
      scale: evalKeyframes(kf, 'scale', layer.scale === undefined ? 1 : layer.scale, t),
      rotation: evalKeyframes(kf, 'rotation', layer.rotation || 0, t),
      opacity: evalKeyframes(kf, 'opacity', layer.opacity === undefined ? 1 : layer.opacity, t),
      blur: evalKeyframes(kf, 'blur', layer.blur || 0, t),
      reveal: evalKeyframes(kf, 'reveal', layer.reveal === undefined ? 1 : layer.reveal, t),
    };
    const off = evalKeyframes(kf, 'offset', layer.offset || [0, 0], t);
    st.offset_x = off[0]; st.offset_y = off[1];
    const [add, mul] = evalMotions(layer.motions, t);
    for (const k of Object.keys(add)) if (k in st) st[k] += add[k];
    st.opacity = Math.max(0, Math.min(1, st.opacity * mul));
    st.blur = Math.max(0, st.blur);
    st.reveal = Math.max(0, Math.min(1, st.reveal));
    return st;
  }

  function evalCamera(camera, t) {
    camera = camera || {};
    const kf = camera.keyframes;
    const c = evalKeyframes(kf, 'center', camera.center || [0.5, 0.5], t);
    const st = {
      x: c[0], y: c[1],
      zoom: evalKeyframes(kf, 'zoom', camera.zoom === undefined ? 1 : camera.zoom, t),
      rotation: evalKeyframes(kf, 'rotation', camera.rotation || 0, t),
      focus_depth: evalKeyframes(kf, 'focus_depth', camera.focus_depth === undefined ? 0.5 : camera.focus_depth, t),
      dof: evalKeyframes(kf, 'dof', camera.dof || 0, t),
    };
    const [add] = evalMotions(camera.motions, t);
    for (const k of Object.keys(add)) if (k in st) st[k] += add[k];
    return st;
  }

  const parallaxOf = (l) => (l.parallax !== undefined ? l.parallax : l.depth !== undefined ? l.depth : 0.5);
  function project(layer, st, cam, W, H) {
    const p = parallaxOf(layer);
    const z = cam.zoom > 0 ? Math.pow(cam.zoom, p) : 1.0;
    const ccx = 0.5 + (cam.x - 0.5) * p, ccy = 0.5 + (cam.y - 0.5) * p;
    let sx = (0.5 + (st.x - ccx) * z) * W;
    let sy = (0.5 + (st.y - ccy) * z) * H;
    let rot = st.rotation;
    const cr = cam.rotation * p;
    if (cr) {
      const a = (cr * PI) / 180, dx = sx - W / 2, dy = sy - H / 2;
      sx = W / 2 + dx * Math.cos(a) - dy * Math.sin(a);
      sy = H / 2 + dx * Math.sin(a) + dy * Math.cos(a);
      rot += cr;
    }
    const depth = layer.depth === undefined ? 0.5 : layer.depth;
    const blur = st.blur + cam.dof * Math.abs(depth - cam.focus_depth) * 10;
    return {
      id: layer.id, kind: 'image', asset: layer.asset,
      x: sx, y: sy, w: (layer.width === undefined ? 1 : layer.width) * st.scale * z * W,
      anchor: (layer.anchor || [0.5, 0.5]).slice(), rot,
      opacity: st.opacity, blur: (blur * W) / 1080,
      blend: layer.blend || 'normal', tile: layer.tile || false,
      offset_x: st.offset_x, offset_y: st.offset_y, reveal: st.reveal,
    };
  }

  // ------------------------------------------------------------------ rig (mirrors mha/engine/rig.py)
  const RIG_AXIS = { down: 90, up: -90, right: 0 };
  function blendAngle(a, b, w) {
    let d = b - a;
    d -= 360 * Math.floor((d + 180) / 360);
    return a + d * w;
  }
  function contactState(track, t) {
    const plants = (track || {}).plants || [];
    if (!plants.length) return [0, null, 0, 0];
    const mode = track.mode || 'always';
    const blend = track.blend === undefined ? 0.15 : track.blend;
    for (const c of plants) if (c.t0 <= t && t <= c.t1) return [1, c.pos.slice(), c.angle || 0, 0];
    let prev = null, nxt = null;
    for (const c of plants) {
      if (c.t1 < t) prev = c;
      else if (c.t0 > t && nxt === null) nxt = c;
    }
    if (mode === 'always') {
      if (prev === null) return [1, nxt.pos.slice(), nxt.angle || 0, 0];
      if (nxt === null) return [1, prev.pos.slice(), prev.angle || 0, 0];
      const span = nxt.t0 - prev.t1;
      const u = ease(nxt.easing || 'easeInOutSine', span > 0 ? (t - prev.t1) / span : 1);
      const arc = Math.sin(PI * u);
      const x = prev.pos[0] + (nxt.pos[0] - prev.pos[0]) * u;
      const y = prev.pos[1] + (nxt.pos[1] - prev.pos[1]) * u;
      const a0 = prev.angle || 0, a1 = nxt.angle || 0;
      const toe = nxt.toe === undefined ? 22 : nxt.toe;
      return [1, [x, y], a0 + (a1 - a0) * u + toe * arc * (1 - 1.6 * u), (nxt.lift || 0) * arc];
    }
    const wOut = prev !== null && blend > 0 ? 1 - (t - prev.t1) / blend : 0;
    const wIn = nxt !== null && blend > 0 ? 1 - (nxt.t0 - t) / blend : 0;
    if (wOut <= 0 && wIn <= 0) return [0, null, 0, 0];
    const c = wOut >= wIn ? prev : nxt;
    let w = Math.max(wOut, wIn);
    w = w * w * (3 - 2 * w);
    return [w, c.pos.slice(), c.angle || 0, 0];
  }
  function rigNum(kfs, add, prop, base, t) { return evalKeyframes(kfs, prop, base, t) + (add[prop] || 0); }

  function evalRig(layer, st, t, W, H) {
    const rig = layer.rig;
    const f = (layer.facing === undefined ? 1 : layer.facing) < 0 ? -1 : 1;
    const s = st.scale;
    const kfs = layer.keyframes;
    const [add] = evalMotions(layer.motions, t);
    const rootx = st.x * W, rooty = st.y * H;
    const limbOf = {}, ik = {};
    for (const [lid, limb] of Object.entries(rig.limbs || {})) {
      const [w, pos, ang, lift] = contactState((layer.contacts || {})[lid], t);
      ik[lid] = { w, angle: ang };
      if (pos !== null) {
        ik[lid].world = [pos[0] * W, pos[1] * H - lift * W];
        ik[lid].local = [(ik[lid].world[0] - rootx) * f, ik[lid].world[1] - rooty];
      }
      limb.bones.forEach((b, i) => { limbOf[b] = [lid, i]; });
      if (limb.effector) limbOf[limb.effector] = [lid, 2];
    }
    const bones = {};
    for (const b of rig.bones) {
      const bid = b.id;
      const rot = rigNum(kfs, add, 'rot.' + bid, 0, t);
      const length = (b.length || 0) * W * s;
      let x, y, a;
      if (b.parent === undefined || b.parent === null) { x = 0; y = 0; a = (b.rest || 0) + rot; }
      else {
        const p = bones[b.parent];
        const pa = (p.a * PI) / 180;
        const at = (b.at === undefined ? 1 : b.at) * p.len;
        let [ox, oy] = b.offset || [0, 0];
        ox *= W * s; oy *= W * s;
        x = p.x + Math.cos(pa) * (at + ox) - Math.sin(pa) * oy;
        y = p.y + Math.sin(pa) * (at + ox) + Math.cos(pa) * oy;
        a = p.a + (b.rest || 0) + rot;
      }
      if (limbOf[bid]) {
        const [lid, idx] = limbOf[bid];
        const info = ik[lid];
        if (info.w > 0 && info.local) {
          if (idx === 0) {
            const limb = rig.limbs[lid];
            const b2 = rig.bones.find((bb) => bb.id === limb.bones[1]);
            const L1 = length, L2 = (b2.length || 0) * W * s;
            const [tx, ty] = info.local;
            const dx = tx - x, dy = ty - y;
            const d = Math.hypot(dx, dy);
            const lo = Math.abs(L1 - L2) + 1e-6, hi = L1 + L2 - 1e-6;
            const dc = Math.min(Math.max(d, lo), hi);
            const base = Math.atan2(dy, dx);
            const cosA = L1 > 0 && dc > 0 ? (L1 * L1 + dc * dc - L2 * L2) / (2 * L1 * dc) : 1;
            const A = Math.acos(Math.max(-1, Math.min(1, cosA)));
            const a1 = base - (limb.bend === undefined ? 1 : limb.bend) * A;
            const kx = x + L1 * Math.cos(a1), ky = y + L1 * Math.sin(a1);
            const ex = x + dc * Math.cos(base), ey = y + dc * Math.sin(base);
            info.a1 = (a1 * 180) / PI;
            info.a2 = (Math.atan2(ey - ky, ex - kx) * 180) / PI;
            info.reach_error = Math.abs(d - dc);
            a = blendAngle(a, info.a1, info.w);
          } else if (idx === 1 && info.a2 !== undefined) a = blendAngle(a, info.a2, info.w);
          else if (idx === 2) a = blendAngle(a, info.angle, info.w);
        }
      }
      bones[bid] = { x, y, a, len: length };
    }
    const out = {};
    for (const [bid, bn] of Object.entries(bones)) {
      const ea = (bn.a * PI) / 180;
      out[bid] = { x: rootx + f * bn.x, y: rooty + bn.y, angle: f > 0 ? bn.a : 180 - bn.a,
        end: [rootx + f * (bn.x + bn.len * Math.cos(ea)), rooty + bn.y + bn.len * Math.sin(ea)], local_angle: bn.a };
    }
    const chans = {};
    for (const k of rig.channels || []) chans[k] = rigNum(kfs, add, 'ch.' + k, 0, t);
    const limbs = {};
    for (const [lid, v] of Object.entries(ik)) limbs[lid] = { w: v.w, target: v.world || null, reach_error: v.reach_error || 0 };
    return { bones: out, facing: f, channels: chans, limbs, scale: s };
  }

  function rigOps(layer, st, cam, W, H, t) {
    const pose = evalRig(layer, st, t, W, H);
    const f = pose.facing, skin = layer.skin || '';
    const allp = (layer.rig.parts || []).concat((layer.attach || []).map((a) => Object.assign({}, a, { attached: true })));
    const parts = allp.map((p, i) => [i, p]);
    parts.sort((A, B) => ((A[1].z || 0) - (B[1].z || 0)) || (A[0] - B[0]));
    const [add] = evalMotions(layer.motions, t);
    const ops = [];
    for (const [, part] of parts) {
      const bn = pose.bones[part.bone];
      if (!bn) continue;
      let alpha = 1;
      const conds = Array.isArray(part.show) ? part.show : (part.show ? [part.show] : []);
      for (const c of conds) {
        const v = pose.channels[c.channel] || 0;
        if (c.mode === 'swap') alpha *= Math.abs(v - c.center) < c.width / 2 ? 1 : 0;
        else alpha *= Math.max(0, 1 - Math.abs(v - c.center) / c.width);
      }
      if (alpha <= 0.001) continue;
      let rot = f * (bn.local_angle - RIG_AXIS[part.axis || 'down']);
      let x = bn.x, y = bn.y;
      if (part.attached) {
        const extra = evalKeyframes(layer.keyframes, 'rot.' + part.id, 0, t) + (add['rot.' + part.id] || 0);
        const base = part.orient === 'world' ? (part.angle === undefined ? 90 : part.angle) : bn.local_angle;
        rot = f * (base + extra - RIG_AXIS[part.axis || 'down']);
        const at = part.at === undefined ? 1 : part.at;
        x = bn.x + (bn.end[0] - bn.x) * at;
        y = bn.y + (bn.end[1] - bn.y) * at;
      }
      const depth = layer.depth === undefined ? 0.5 : layer.depth;
      const pl = { id: layer.id + '.' + part.id, asset: part.asset.split('{skin}').join(skin), width: part.width,
        anchor: part.pivot || [0.5, 0], depth, parallax: layer.parallax !== undefined ? layer.parallax : depth, blend: 'normal' };
      const pst = { x: x / W, y: y / H, scale: pose.scale, rotation: rot, opacity: st.opacity * alpha, blur: st.blur,
        offset_x: 0, offset_y: 0, reveal: 1 };
      const op = project(pl, pst, cam, W, H);
      op.flip = Boolean(part.flip || false) !== (f < 0);
      op.layer = layer.id;
      ops.push(op);
    }
    return ops;
  }

  // every image a project needs (image layers, rig parts per skin, transition masks)
  function assetNames(project) {
    const names = new Set();
    for (const sc of project.scenes || []) {
      for (const l of sc.layers || []) {
        if (l.asset) names.add(l.asset);
        if (l.type === 'rig' && l.rig) for (const part of l.rig.parts || []) names.add(part.asset.split('{skin}').join(l.skin || ''));
        if (l.type === 'rig') for (const a of l.attach || []) names.add(a.asset);
      }
      for (const k of ['transition_in', 'transition_out']) if (sc[k] && sc[k].mask) names.add(sc[k].mask);
    }
    return [...names];
  }

  function subtitleAt(scene, t) {
    const sub = scene.subtitles || {};
    for (const ch of sub.chunks || []) {
      if (ch.start <= t && t < ch.end) {
        const fade = sub.fade === undefined ? 0.15 : sub.fade;
        const a = Math.min(1, fade ? (t - ch.start) / fade : 1, fade ? (ch.end - t) / fade : 1);
        return { kind: 'subtitle', text: ch.text, opacity: Math.max(0, a), y: sub.y === undefined ? 0.8 : sub.y,
          size: sub.size === undefined ? 0.042 : sub.size, max_width: sub.max_width === undefined ? 0.84 : sub.max_width,
          color: sub.color || '#f2efe6' };
      }
    }
    return null;
  }

  function routeOps(layer, st, cam, t, W, H) {
    const r = layer.route, pts = r.points, L = r.lengths, total = L[L.length-1];
    const dist = total*ease(r.easing,(t-r.start)/(r.end-r.start),2);
    function sample(d) {
      let i=1;
      while (i<L.length-1 && L[i]<d) i++;
      const u=(d-L[i-1])/(L[i]-L[i-1]);
      return [i, pts[i-1].map((a,j)=>lerp(a,pts[i][j],u))];
    }
    const [i,tip]=sample(dist), [ax,ay]=sample(Math.max(0,dist-16))[1], [bx,by]=sample(Math.min(total,dist+16))[1];
    st.x=tip[0]/1080; st.y=tip[1]/1920; st.rotation+=Math.atan2(by-ay,bx-ax)*180/PI;
    const points=pts.slice(0,i).concat([tip]).map(([x,y])=>{
      const op=project(layer,{...st,x:x/1080,y:y/1920},cam,W,H);
      return [op.x,op.y];
    });
    return [{kind:'trail',id:layer.id+'_trail',points,w:7*W/1080,color:r.hypothesis?'#e0533a':'#f2c46b'},project(layer,st,cam,W,H)];
  }

  function scenePlan(scene, t, W, H, hiddenRoles) {
    hiddenRoles = hiddenRoles || [];
    const cam = evalCamera(scene.camera, t);
    const images = [], texts = [];
    for (const layer of scene.layers || []) {
      if (layer.visible === false || hiddenRoles.includes(layer.role)) continue;
      const st = evalLayer(layer, t);
      if (layer.route) {
        const [line,icon]=routeOps(layer,st,cam,t,W,H);
        if (t>=layer.route.start) images.push(line);
        if (st.opacity>.001) images.push(icon);
        continue;
      }
      if (st.opacity <= 0.001) continue;
      if ((layer.type || 'image') === 'text') {
        texts.push({ id: layer.id, kind: 'text', text: layer.text || '', x: st.x * W, y: st.y * H,
          size: (layer.size === undefined ? 0.03 : layer.size) * W, color: layer.color || '#ffffff',
          opacity: st.opacity, align: layer.align || 'center', font: layer.font || 'sans', tracking: layer.tracking || 0,
          weight: layer.weight || 0, stroke: layer.stroke || 0, stroke_color: layer.stroke_color || '#000000' });
      } else if (layer.type === 'rig') images.push(...rigOps(layer, st, cam, W, H, t));
      else images.push(project(layer, st, cam, W, H));
    }
    const sub = hiddenRoles.includes('subtitle') ? null : subtitleAt(scene, t);
    return { camera: cam, images, grade: scene.grade || {}, texts, subtitle: sub };
  }

  function timelineScenes(project) {
    let t = 0; const out = [];
    for (const sc of project.scenes || []) {
      const d = Number(sc.duration === undefined ? 4 : sc.duration);
      out.push([t, t + d, sc]); t += d;
    }
    return [out, t];
  }

  function framePlan(project, T, W, H, hiddenRoles) {
    const [spans, total] = timelineScenes(project);
    if (!spans.length) return { scenes: [], transition: null };
    T = Math.max(0, Math.min(T, total - 1e-6));
    let idx = 0;
    for (let i = 0; i < spans.length; i++) if (spans[i][0] <= T && T < spans[i][1]) { idx = i; break; }
    const [s, , sc] = spans[idx];
    const cur = scenePlan(sc, T - s, W, H, hiddenRoles);
    const tr = sc.transition_in || {};
    const d = Number(tr.duration || 0);
    const typ = tr.type || 'cut';
    if (idx > 0 && d > 0 && !['cut', 'match_cut', 'sound_bridge'].includes(typ) && tr.render_as !== 'cut' && T - s < d) {
      const [ps, , prev] = spans[idx - 1];
      const prevPlan = scenePlan(prev, T - ps, W, H, hiddenRoles);
      const progress = ease(tr.easing || 'easeInOutSine', (T - s) / d);
      return { scenes: [prevPlan, cur], transition: { type: typ, render_as: tr.render_as || typ, progress, mask: tr.mask || null,
        softness: tr.softness === undefined ? 0.15 : tr.softness, color: tr.color || null, direction:tr.direction }, scene_index: idx, local_time: T - s };
    }
    return { scenes: [cur], transition: null, scene_index: idx, local_time: T - s };
  }

  // ------------------------------------------------------------------ drawing
  function wrapLines(ctx, text, maxW) {
    const words = String(text).split(/\s+/).filter(Boolean);
    const lines = []; let line = '';
    for (const w of words) {
      const test = line ? line + ' ' + w : w;
      if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; } else line = test;
    }
    if (line) lines.push(line);
    return lines;
  }

  function drawImageOp(ctx, op, img, W, H) {
    if (op.kind === 'trail') {
      ctx.save(); ctx.strokeStyle=op.color; ctx.lineWidth=op.w; ctx.lineJoin='round';
      ctx.beginPath(); op.points.forEach(([x,y])=>ctx.lineTo(x,y)); ctx.stroke(); ctx.restore();
      return;
    }
    if (!img || !img.width) return;
    const w = op.w, h = w * img.height / img.width;
    ctx.save();
    ctx.globalAlpha = op.opacity;
    ctx.globalCompositeOperation = op.blend === 'screen' ? 'screen' : op.blend === 'multiply' ? 'multiply' : 'source-over';
    if (op.blur > 0.3) ctx.filter = 'blur(' + op.blur.toFixed(2) + 'px)';
    if (op.tile) {
      const fx = op.offset_x - Math.floor(op.offset_x);
      let left = op.x - op.anchor[0] * w + fx * w;
      while (left > 0) left -= w;
      const top = op.y - op.anchor[1] * h + op.offset_y * h;
      for (let x = left; x < W; x += w) ctx.drawImage(img, x, top, w + 1, h);
    } else {
      ctx.translate(op.x, op.y);
      if (op.rot) ctx.rotate((op.rot * PI) / 180);
      if (op.flip) ctx.scale(-1, 1);
      const rv = op.reveal === undefined ? 1 : op.reveal;
      if (rv >= 0.999) ctx.drawImage(img, -op.anchor[0] * w + op.offset_x * w, -op.anchor[1] * h + op.offset_y * h, w, h);
      else if (rv > 0.001) ctx.drawImage(img, 0, 0, img.width * rv, img.height,
        -op.anchor[0] * w + op.offset_x * w, -op.anchor[1] * h + op.offset_y * h, w * rv, h);
    }
    ctx.restore();
  }

  // Montserrat (assets/fonts/Montserrat-VF.ttf, loaded in style.css) for sans and serif, same as the Python renderer
  const FONT_STACK = { sans: 'Montserrat, "Helvetica Neue", Helvetica, Arial, sans-serif', serif: 'Montserrat, Georgia, serif', mono: 'Menlo, monospace' };
  const DEFAULT_WEIGHT = { sans: 600, serif: 700, mono: 400 };

  function drawScenePlan(ctx, plan, assets, W, H) {
    ctx.save();
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
    for (const op of plan.images) drawImageOp(ctx, op, assets[op.asset], W, H);
    const g = plan.grade || {};
    if (g.saturation !== undefined && g.saturation !== 1) {
      const tmp = document.createElement('canvas'); tmp.width = W; tmp.height = H;
      const tc = tmp.getContext('2d'); tc.filter = 'saturate(' + g.saturation + ')'; tc.drawImage(ctx.canvas, 0, 0);
      ctx.clearRect(0, 0, W, H); ctx.drawImage(tmp, 0, 0);
    }
    if (g.tint && g.tint_opacity) {
      ctx.globalCompositeOperation = 'multiply'; ctx.globalAlpha = g.tint_opacity;
      ctx.fillStyle = g.tint; ctx.fillRect(0, 0, W, H);
      ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
    }
    for (const tx of plan.texts) {
      ctx.globalAlpha = tx.opacity; ctx.fillStyle = tx.color;
      ctx.font = (tx.weight || DEFAULT_WEIGHT[tx.font] || 600) + ' ' + Math.round(tx.size) + 'px ' + (FONT_STACK[tx.font] || FONT_STACK.sans);
      ctx.textAlign = tx.align; ctx.textBaseline = 'middle';
      if (tx.tracking && 'letterSpacing' in ctx) ctx.letterSpacing = (tx.tracking * tx.size).toFixed(1) + 'px';
      const sw = Math.round((tx.stroke || 0) * tx.size);
      if (sw > 0) {
        ctx.lineJoin = 'round'; ctx.lineWidth = 2 * sw; ctx.strokeStyle = tx.stroke_color || '#000';
        ctx.strokeText(tx.text, tx.x, tx.y);
      }
      ctx.fillText(tx.text, tx.x, tx.y);
      if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    }
    const s = plan.subtitle;
    if (s) {
      const size = s.size * W;
      ctx.font = '600 ' + Math.round(size) + 'px ' + FONT_STACK.sans;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      const lines = wrapLines(ctx, s.text, s.max_width * W);
      const lh = size * 1.28;
      let y = s.y * H - ((lines.length - 1) * lh) / 2;
      ctx.globalAlpha = s.opacity;
      // soft scrim so subtitles stay readable over light art (paper, maps, sky)
      const tw = Math.max(...lines.map((ln) => ctx.measureText(ln).width));
      ctx.fillStyle = 'rgba(0,0,0,0.34)';
      ctx.fillRect(W / 2 - tw / 2 - size * 0.6, y - lh / 2 - size * 0.25, tw + size * 1.2, lh * lines.length + size * 0.5);
      for (const ln of lines) {
        ctx.fillStyle = 'rgba(0,0,0,0.55)'; ctx.fillText(ln, W / 2 + size * 0.05, y + size * 0.07);
        ctx.fillStyle = s.color; ctx.fillText(ln, W / 2, y); y += lh;
      }
    }
    ctx.restore();
  }

  const _maskCache = {};
  function maskData(maskImg, W, H) {
    const key = (maskImg && maskImg.src) + W + 'x' + H;
    if (_maskCache[key]) return _maskCache[key];
    const c = document.createElement('canvas'); c.width = W; c.height = H;
    const x = c.getContext('2d'); x.drawImage(maskImg, 0, 0, W, H);
    const d = x.getImageData(0, 0, W, H).data; const m = new Float32Array(W * H);
    for (let i = 0; i < m.length; i++) m[i] = d[i * 4] / 255;
    return (_maskCache[key] = m);
  }

  function drawFrame(ctx, fp, assets, W, H) {
    if (!fp.scenes.length) { ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H); return; }
    if (!fp.transition) { drawScenePlan(ctx, fp.scenes[0], assets, W, H); return; }
    const mk = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
    const a = mk(), b = mk();
    drawScenePlan(a.getContext('2d'), fp.scenes[0], assets, W, H);
    drawScenePlan(b.getContext('2d'), fp.scenes[1], assets, W, H);
    const tr = fp.transition, p = tr.progress, kind = tr.render_as || tr.type;
    if (kind === 'dissolve') {
      ctx.globalAlpha = 1; ctx.drawImage(a, 0, 0); ctx.globalAlpha = p; ctx.drawImage(b, 0, 0); ctx.globalAlpha = 1; return;
    }
    if (kind === 'dip' || kind === 'light_fade') {
      const col = tr.color || (kind === 'light_fade' ? '#f3e6c8' : '#000000');
      ctx.globalAlpha = 1; ctx.drawImage(p < 0.5 ? a : b, 0, 0);
      ctx.globalAlpha = p < 0.5 ? p * 2 : (1 - p) * 2; ctx.fillStyle = col; ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1; return;
    }
    // mask wipe (fog_wipe, page_turn, ink, radio_interference, shadow, water_ripple ...)
    const maskImg = assets[tr.mask];
    if (!maskImg) { ctx.drawImage(p < 0.5 ? a : b, 0, 0); return; }
    const m = maskData(maskImg, W, H), s = Math.max(1e-3, tr.softness);
    const da = a.getContext('2d').getImageData(0, 0, W, H), db = b.getContext('2d').getImageData(0, 0, W, H);
    const out = da.data, bd = db.data, thr = p * (1 + s);
    for (let i = 0; i < m.length; i++) {
      const mi = tr.direction === 'left' ? i+W-1-2*(i%W) : i;
      let al = (thr - m[mi]) / s; al = al < 0 ? 0 : al > 1 ? 1 : al;
      const j = i * 4;
      out[j] += (bd[j] - out[j]) * al; out[j + 1] += (bd[j + 1] - out[j + 1]) * al; out[j + 2] += (bd[j + 2] - out[j + 2]) * al;
    }
    ctx.putImageData(da, 0, 0);
  }

  const API = { EASINGS, ease, hash01, noise1, fbm, evalKeyframes, evalMotions, evalLayer, evalCamera, project,
    subtitleAt, routeOps, scenePlan, timelineScenes, framePlan, evalRig, rigOps, contactState, assetNames, drawFrame, drawScenePlan, wrapLines };
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
  else root.MHAEngine = API;
})(typeof window !== 'undefined' ? window : globalThis);
