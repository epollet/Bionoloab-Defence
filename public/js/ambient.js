// Ambiance : papillons, pollen, feuilles qui tombent, vols d'oiseaux, reflets sur l'eau, lucioles près de la mer.
export class Ambient {
  constructor(map, IMG, tint) {
    this.m = map; this.IMG = IMG; this.tint = tint;
    this.butterflies = [];
    this.pollen = [];
    this.leaves = [];
    this.birds = [];
    this.sparkles = [];
    this.nextBirds = performance.now() + 6000;
    this.trees = map.deco.filter((d) => d[0] === 'deco_tree' || d[0] === 'deco_pine');
    this.last = performance.now();
  }

  biome(x) { for (const b of this.m.biomes || []) if (x < b.x1) return b.k; return 'dunes'; }
  land(x, y) {
    const bk = this.biome(x);
    if (bk !== 'prairie' && bk !== 'lande') return false;
    const [x0, y0, x1, y1] = this.m.labRect;
    return x < this.m.shoreX - 520 && !(x > x0 - 40 && x < x1 + 40 && y > y0 - 40 && y < y1 + 40);
  }

  update(view, now) {
    const dt = Math.min(0.05, (now - this.last) / 1000); this.last = now;
    const [vx0, vy0, vx1, vy1] = view, W = vx1 - vx0, H = vy1 - vy0;
    const rx = () => vx0 + Math.random() * W, ry = () => vy0 + Math.random() * H;
    const outside = (o, pad) => o.x < vx0 - pad || o.x > vx1 + pad || o.y < vy0 - pad || o.y > vy1 + pad;
    // papillons
    while (this.butterflies.length < 7) {
      const x = rx(), y = ry();
      this.butterflies.push({ x, y, a: Math.random() * 6.28, t: Math.random() * 10, hue: ((Math.random() * 6) | 0) * 60, ok: this.land(x, y) });
    }
    for (const b of this.butterflies) {
      b.t += dt; b.a += Math.sin(b.t * 1.7) * dt * 2.2;
      b.x += Math.cos(b.a) * 45 * dt; b.y += Math.sin(b.a) * 45 * dt;
    }
    this.butterflies = this.butterflies.filter((b) => b.ok && !outside(b, 300) && this.land(b.x, b.y));
    // pollen
    while (this.pollen.length < 45) this.pollen.push({ x: rx(), y: ry(), ph: Math.random() * 6, s: 1 + Math.random() * 1.8 });
    for (const p of this.pollen) {
      p.x += (10 + Math.sin(now / 1500 + p.ph) * 8) * dt; p.y += Math.cos(now / 1100 + p.ph) * 6 * dt;
      if (outside(p, 50)) { p.x = rx(); p.y = ry(); }
    }
    // feuilles qui tombent des arbres visibles
    if (Math.random() < dt * 2.5) {
      const vis = this.trees.filter((t) => t[1] > vx0 && t[1] < vx1 && t[2] > vy0 && t[2] < vy1);
      if (vis.length) {
        const t = vis[(Math.random() * vis.length) | 0];
        this.leaves.push({ x: t[1] + (Math.random() - 0.5) * 120, y: t[2] - 40 - Math.random() * 60, vy: 30 + Math.random() * 20, life: 0, max: 2.2 + Math.random() * 1.5, rot: Math.random() * 6, col: ['#e88a2a', '#f2c230', '#7cc455', '#c9472b'][(Math.random() * 4) | 0] });
      }
    }
    for (const l of this.leaves) { l.life += dt; l.y += l.vy * dt; l.x += Math.sin(l.life * 3 + l.rot) * 30 * dt + 12 * dt; l.rot += dt * 3; }
    this.leaves = this.leaves.filter((l) => l.life < l.max);
    // oiseaux
    if (now > this.nextBirds) {
      this.nextBirds = now + 14000 + Math.random() * 16000;
      const dir = Math.random() < 0.5 ? 1 : -1, y = vy0 + H * (0.15 + Math.random() * 0.6), n = 3 + ((Math.random() * 4) | 0);
      for (let i = 0; i < n; i++) this.birds.push({ x: (dir > 0 ? vx0 - 80 : vx1 + 80) - dir * i * 40, y: y + (i % 2 ? 1 : -1) * i * 22, vx: dir * (170 + Math.random() * 20), ph: Math.random() * 6 });
    }
    for (const b of this.birds) { b.x += b.vx * dt; b.y += Math.sin(now / 900 + b.ph) * 8 * dt; }
    this.birds = this.birds.filter((b) => b.x > vx0 - 400 && b.x < vx1 + 400);
    // brume du marais
    this.mist = this.mist || [];
    const marsh = (this.m.biomes || []).find((b) => b.k === 'marais');
    if (marsh && vx1 > marsh.x0 && vx0 < marsh.x1) {
      while (this.mist.length < 9) this.mist.push({ x: Math.max(marsh.x0, Math.min(marsh.x1, rx())), y: ry(), r: 160 + Math.random() * 200, ph: Math.random() * 6 });
      for (const f of this.mist) { f.x += 12 * dt; f.y += Math.sin(now / 3000 + f.ph) * 4 * dt; }
      this.mist = this.mist.filter((f) => f.x < marsh.x1 + 200 && !outside(f, 500));
    } else this.mist = [];
    // reflets sur l'eau
    if (vx1 > this.m.shoreX) {
      while (this.sparkles.length < 30) this.sparkles.push({ x: Math.max(this.m.shoreX + 60, rx()), y: ry(), t: now, d: 600 + Math.random() * 900 });
      this.sparkles = this.sparkles.filter((s) => now - s.t < s.d && s.x > vx0 - 50 && s.x < vx1 + 50);
    } else this.sparkles = [];
  }

  // dessiné au niveau du sol (avant les entités)
  drawLow(ctx, now) {
    for (const s of this.sparkles) {
      const k = (now - s.t) / s.d, a = Math.sin(k * Math.PI);
      ctx.strokeStyle = `rgba(255,255,255,${0.8 * a})`; ctx.lineWidth = 2;
      const r = 3 + 4 * a;
      ctx.beginPath(); ctx.moveTo(s.x - r, s.y); ctx.lineTo(s.x + r, s.y); ctx.moveTo(s.x, s.y - r); ctx.lineTo(s.x, s.y + r); ctx.stroke();
    }
  }

  // dessiné au-dessus des entités (avant le brouillard)
  drawHigh(ctx, now) {
    if (this.mist && this.mist.length) {
      if (!this.mistImg) {
        const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
        const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, 'rgba(230,240,225,.22)'); gr.addColorStop(1, 'rgba(230,240,225,0)');
        g.fillStyle = gr; g.fillRect(0, 0, 128, 128); this.mistImg = c;
      }
      for (const f of this.mist) ctx.drawImage(this.mistImg, f.x - f.r, f.y - f.r * 0.6, f.r * 2, f.r * 1.2);
    }
    for (const p of this.pollen) { ctx.fillStyle = 'rgba(255,255,215,.45)'; ctx.beginPath(); ctx.arc(p.x, p.y, p.s, 0, 7); ctx.fill(); }
    for (const l of this.leaves) {
      const a = Math.min(1, (l.max - l.life) * 2);
      ctx.save(); ctx.globalAlpha = a; ctx.translate(l.x, l.y); ctx.rotate(l.rot);
      ctx.fillStyle = l.col; ctx.beginPath(); ctx.ellipse(0, 0, 6, 3, 0, 0, 7); ctx.fill();
      ctx.strokeStyle = 'rgba(40,30,10,.6)'; ctx.lineWidth = 1; ctx.stroke(); ctx.restore();
    }
    const bim = this.IMG.deco_butterfly;
    for (const b of this.butterflies) {
      const flap = 0.25 + Math.abs(Math.sin(b.t * 16)) * 0.75;
      ctx.save(); ctx.translate(b.x, b.y - 30 - Math.sin(b.t * 2) * 6); ctx.rotate(b.a + Math.PI / 2); ctx.scale(flap, 1);
      if (bim) ctx.drawImage(b.hue ? this.tint(bim, `hue-rotate(${b.hue}deg)`) : bim, -12, -9, 24, 18);
      ctx.restore();
    }
    ctx.strokeStyle = 'rgba(30,30,40,.85)'; ctx.lineWidth = 2.5;
    for (const b of this.birds) {
      const f = Math.sin(now / 90 + b.ph) * 7;
      ctx.beginPath(); ctx.moveTo(b.x - 12, b.y - f); ctx.quadraticCurveTo(b.x - 5, b.y - 4, b.x, b.y); ctx.quadraticCurveTo(b.x + 5, b.y - 4, b.x + 12, b.y - f); ctx.stroke();
    }
  }
}
