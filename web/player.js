/* Canvas 9:16 preview player. Draws frame plans from MHAEngine using the scene JSON. */
(function () {
  'use strict';
  class Player {
    constructor(canvas, opts) {
      opts = opts || {};
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.W = canvas.width; this.H = canvas.height;
      this.project = null; this.assets = {}; this.T = 0; this.playing = false;
      this.hiddenRoles = []; this.loop = true; this.range = null; // [start,end] in absolute seconds
      this.onTime = opts.onTime || (() => {});
      this._raf = null; this._last = 0;
      this.stats = { fps: 0 };
    }
    setProject(p) {
      this.project = p;
      return this.loadAssets();
    }
    total() { return MHAEngine.timelineScenes(this.project || { scenes: [] })[1]; }
    loadAssets() {
      const names = new Set(MHAEngine.assetNames(this.project || { scenes: [] }));
      const jobs = [];
      for (const n of names) {
        if (this.assets[n]) continue;
        jobs.push(new Promise((res) => {
          const im = new Image();
          im.onload = () => { this.assets[n] = im; res(); };
          im.onerror = () => { this.assets[n] = this._missing(n); res(); };
          im.src = '/assets/' + n;
        }));
      }
      return Promise.all(jobs).then(() => this.draw());
    }
    _missing(name) {
      const c = document.createElement('canvas'); c.width = 256; c.height = 256;
      const x = c.getContext('2d');
      x.fillStyle = 'rgba(60,70,76,0.6)'; x.fillRect(0, 0, 256, 256);
      x.strokeStyle = 'rgba(200,120,120,0.9)'; x.lineWidth = 4; x.strokeRect(2, 2, 252, 252);
      x.beginPath(); x.moveTo(0, 0); x.lineTo(256, 256); x.moveTo(256, 0); x.lineTo(0, 256); x.stroke();
      c.missing = name; return c;
    }
    seek(T) { this.T = Math.max(0, Math.min(T, this.total())); this.draw(); }
    draw() {
      if (!this.project) return;
      const t0 = performance.now();
      const fp = MHAEngine.framePlan(this.project, this.T, this.W, this.H, this.hiddenRoles);
      MHAEngine.drawFrame(this.ctx, fp, this.assets, this.W, this.H);
      this.lastPlan = fp; this.drawMs = performance.now() - t0;
      this.onTime(this.T, fp);
    }
    play() {
      if (this.playing) return; this.playing = true; this._last = performance.now();
      const tick = (now) => {
        if (!this.playing) return;
        const dt = (now - this._last) / 1000; this._last = now;
        this.stats.fps = this.stats.fps * 0.9 + (dt > 0 ? 1 / dt : 0) * 0.1;
        let T = this.T + dt;
        const [a, b] = this.range || [0, this.total()];
        if (T >= b) { if (this.loop) T = a; else { T = b - 1e-3; this.pause(); } }
        if (T < a) T = a;
        this.T = T; this.draw();
        this._raf = requestAnimationFrame(tick);
      };
      this._raf = requestAnimationFrame(tick);
    }
    pause() { this.playing = false; if (this._raf) cancelAnimationFrame(this._raf); }
    toggle() { this.playing ? this.pause() : this.play(); }
  }
  window.MHAPlayer = Player;
})();
