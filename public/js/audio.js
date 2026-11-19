const LOOPS = ['ambient', 'amb_land', 'amb_lab', 'music_explore', 'music_combat'];
// Sons : fichiers ElevenLabs (assets/sfx/*.mp3) si présents, sinon synthèse WebAudio de secours.
export class Sfx {
  constructor() {
    this.ac = null;
    this.buf = {};
    this.files = [];
    this.last = {};
    this.listener = { x: 0, y: 0 };
    this.master = null;
    this.ambient = null;
    this.volume = 0.6;
  }
  async load(manifest) {
    this.files = manifest.sfx || [];
    this.ver = manifest.ver || 0;
  }
  unlock() {
    if (this.ac) { if (this.ac.state === 'suspended') this.ac.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    this.ac = new AC();
    this.master = this.ac.createGain();
    this.master.gain.value = this.volume;
    this.master.connect(this.ac.destination);
    for (const n of this.files) {
      fetch(`assets/sfx/${n}.mp3?v=${this.ver}`).then((r) => r.arrayBuffer()).then((b) => this.ac.decodeAudioData(b)).then((d) => {
        this.buf[n] = d;
        if (LOOPS.includes(n)) this.startLoop(n);
      }).catch(() => { });
    }
  }
  startLoop(n) {
    this.loops = this.loops || {};
    if (this.loops[n] || !this.buf[n]) return;
    const s = this.ac.createBufferSource();
    s.buffer = this.buf[n]; s.loop = true;
    const g = this.ac.createGain(); g.gain.value = 0;
    // filtre passe-bas : supprime le souffle aigu des boucles d'ambiance (la musique garde plus d'aigus)
    const f = this.ac.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = n.startsWith('music_') ? 11000 : 4500; f.Q.value = 0.5;
    s.connect(f).connect(g).connect(this.master); s.start();
    this.loops[n] = g;
  }
  // mix : { ambient (mer), amb_land, amb_lab, music_explore, music_combat } -> volumes cibles
  setMix(mix) {
    if (!this.ac || !this.loops) return;
    const t = this.ac.currentTime;
    for (const [n, g] of Object.entries(this.loops)) {
      let v = mix[n] || 0;
      if (n.startsWith('music_') && this.musicOff) v = 0;
      g.gain.setTargetAtTime(v, t, 0.6);
    }
  }
  at(name, x, y, vol = 1, minGap = 50) {
    const d = Math.hypot(x - this.listener.x, y - this.listener.y);
    const att = Math.max(0, 1 - d / 1800);
    if (att <= 0.02) return;
    this.play(name, vol * att, minGap);
  }
  atId(name, id, vol = 1) { this.play(name, vol * 0.7); }
  play(name, vol = 1, minGap = 50) {
    if (!this.ac || this.ac.state !== 'running') return;
    const now = performance.now();
    if (now - (this.last[name] || 0) < minGap) return;
    this.last[name] = now;
    if (this.buf[name]) {
      const s = this.ac.createBufferSource();
      s.buffer = this.buf[name];
      s.playbackRate.value = 0.94 + Math.random() * 0.12;
      const g = this.ac.createGain(); g.gain.value = vol;
      s.connect(g).connect(this.master); s.start();
      return;
    }
    this.synth(name, vol);
  }
  // --- synthèse de secours
  synth(name, vol) {
    const ac = this.ac, t = ac.currentTime;
    const env = (g, a, d, peak) => { g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak * vol, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + d); };
    const osc = (type, f0, f1, a, d, peak = 0.3) => {
      const o = ac.createOscillator(), g = ac.createGain();
      o.type = type; o.frequency.setValueAtTime(f0, t); o.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + a + d);
      env(g, a, d, peak); o.connect(g).connect(this.master); o.start(t); o.stop(t + a + d + 0.05);
    };
    const noise = (a, d, peak = 0.3, freq = 1200, q = 1, type = 'bandpass') => {
      const len = Math.ceil(ac.sampleRate * (a + d + 0.05));
      const b = ac.createBuffer(1, len, ac.sampleRate), ch = b.getChannelData(0);
      for (let i = 0; i < len; i++) ch[i] = Math.random() * 2 - 1;
      const s = ac.createBufferSource(); s.buffer = b;
      const f = ac.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q;
      const g = ac.createGain(); env(g, a, d, peak);
      s.connect(f).connect(g).connect(this.master); s.start(t);
    };
    const notes = (fs, step = 0.09, type = 'triangle', peak = 0.2) => fs.forEach((f, i) => {
      const o = ac.createOscillator(), g = ac.createGain(); o.type = type; o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t + i * step); g.gain.exponentialRampToValueAtTime(peak * vol, t + i * step + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t + i * step + step * 2.5);
      o.connect(g).connect(this.master); o.start(t + i * step); o.stop(t + i * step + step * 3);
    });
    switch (name) {
      case 'shoot': osc('square', 900, 300, 0.005, 0.08, 0.08); break;
      case 'shoot_heavy': osc('sawtooth', 220, 60, 0.005, 0.18, 0.2); noise(0.005, 0.1, 0.15, 400); break;
      case 'heal': osc('sine', 600, 1200, 0.02, 0.2, 0.1); break;
      case 'cryo': noise(0.02, 0.2, 0.08, 4000, 0.5, 'highpass'); break;
      case 'freeze': notes([1800, 2400, 3000], 0.04, 'sine', 0.08); noise(0.01, 0.3, 0.1, 5000, 1, 'highpass'); break;
      case 'explosion': noise(0.01, 0.6, 0.5, 300, 0.7, 'lowpass'); osc('sine', 120, 40, 0.01, 0.4, 0.4); break;
      case 'squish': osc('sine', 400, 80, 0.005, 0.12, 0.15); noise(0.005, 0.08, 0.1, 800, 2); break;
      case 'hurt': osc('sawtooth', 200, 90, 0.01, 0.2, 0.15); break;
      case 'tower_destroyed': noise(0.02, 1.4, 0.6, 250, 0.5, 'lowpass'); osc('sine', 90, 30, 0.02, 1.2, 0.5); break;
      case 'gate_hit': osc('square', 160, 120, 0.003, 0.1, 0.12); noise(0.003, 0.08, 0.15, 2500, 3); break;
      case 'level_up': notes([523, 659, 784, 1047], 0.08, 'triangle', 0.22); break;
      case 'boss_roar': osc('sawtooth', 90, 45, 0.2, 1.5, 0.35); noise(0.2, 1.4, 0.25, 200, 0.6, 'lowpass'); break;
      case 'threat_up': notes([880, 660, 880, 660], 0.18, 'square', 0.1); break;
      case 'build': notes([300, 450, 300, 600], 0.06, 'square', 0.08); break;
      case 'eat': notes([500, 700, 900], 0.1, 'sine', 0.15); break;
      case 'spit': noise(0.005, 0.12, 0.15, 1500, 3); break;
      case 'mortar': osc('sine', 150, 50, 0.005, 0.25, 0.3); break;
      case 'dash': noise(0.03, 0.2, 0.15, 1800, 0.8); break;
      case 'taunt': osc('sawtooth', 180, 140, 0.03, 0.5, 0.2); osc('square', 90, 70, 0.03, 0.5, 0.1); break;
      case 'revive': notes([392, 523, 659, 784, 1047], 0.07, 'sine', 0.2); break;
      case 'victory': notes([523, 659, 784, 1047, 784, 1047, 1319], 0.15, 'triangle', 0.25); break;
      case 'defeat': notes([392, 370, 349, 262], 0.35, 'triangle', 0.25); break;
      case 'ping': notes([1200, 1600], 0.07, 'sine', 0.12); break;
      case 'hit': osc('triangle', 420, 140, 0.002, 0.07, 0.14); noise(0.002, 0.04, 0.08, 1800, 2); break;
      case 'hitmarker': osc('square', 1800, 1200, 0.001, 0.035, 0.06); break;
      case 'emerge': noise(0.02, 0.3, 0.15, 500, 1.5); osc('sine', 180, 90, 0.01, 0.25, 0.12); break;
      case 'step_grass': noise(0.003, 0.05, 0.05, 2500, 0.8); break;
      case 'step_dirt': noise(0.003, 0.06, 0.07, 1400, 1); break;
      case 'step_sand': noise(0.005, 0.08, 0.05, 900, 0.7); break;
      case 'step_water': noise(0.005, 0.12, 0.08, 1800, 2); break;
      case 'step_floor': osc('triangle', 260, 120, 0.002, 0.04, 0.06); break;
      case 'ui': osc('sine', 800, 1000, 0.005, 0.05, 0.06); break;
    }
  }
}
