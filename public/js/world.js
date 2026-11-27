// Rendu du monde : murailles, portes, plateaux/falaises, sol, bâtiment du labo + collisions côté client.
import { makeGroundBits } from './proc.js';
const WALL_HALF = 26, WALL_H = 58, PILLAR_R = 34, CLIFF_H = 66, LABWALL_H = 78;

// sacs de sable : trois teintes de toile de jute
const SAND_FACE = [['#a88d5c', 'rgba(0,0,0,.2)'], ['#b39866', 'rgba(0,0,0,.2)'], ['#9c8253', 'rgba(0,0,0,.2)']];
const SAND_TOP = [['#d4bd8a'], ['#dcc795'], ['#c9b27e']];
// découpe un muret de sacs de sable en pans : vue de face (deco_sandwall) s'il est plutôt est-ouest,
// vue de côté (deco_sandwall_side, qui s'éloigne vers le haut à droite) s'il est plutôt nord-sud ; les pans se chevauchent
export function wallPieces(ax, ay, bx, by, sc) {
  const dx = bx - ax, dy = by - ay, L = Math.hypot(dx, dy) || 1, out = [];
  if (Math.abs(dy) > Math.abs(dx) * 0.9) {
    const n = Math.max(1, Math.round(L / (62 * sc)));
    const fl = (dy < 0 ? dx : -dx) < 0; // l'image monte vers la droite : retournée si le bout éloigné (en haut) est à gauche
    for (let i = 0; i < n; i++) { const t = (i + 0.5) / n; out.push({ x: ax + dx * t, y: ay + dy * t, w: 44 * sc, fl, side: true }); }
    out.sort((p, q) => p.y - q.y);
    return out;
  }
  const n = Math.max(1, Math.round(L / (70 * sc)));
  const w = Math.min(86 * sc, Math.max(48 * sc, Math.abs(dx) / n * 1.2 + 26 * sc));
  for (let i = 0; i < n; i++) { const t = (i + 0.5) / n; out.push({ x: ax + dx * t, y: ay + dy * t, w, fl: i % 2 === 1 }); }
  return out;
}
export class World {
  constructor(G, map) {
    this.G = G; // { ctx, IMG, drawSprite, shadow, hpBar, label }
    this.m = map;
    const ctx = G.ctx;
    this.patImg = new Map(); // motif -> image source (pour caler le motif sur les faces des volumes)
    const pat = (n) => { if (!G.IMG[n]) return null; const p = ctx.createPattern(G.IMG[n], 'repeat'); this.patImg.set(p, G.IMG[n]); return p; };
    this.P = {
      grass: pat('tile_grass'), sand: pat('tile_sand'), path: pat('tile_path'), water: pat('tile_water'),
      floor: pat('tile_floor'), stone: pat('tile_wallstone'), cliff: pat('tile_cliff'), hazard: this.hazardPattern(ctx),
    };
    // géométrie précalculée
    this.wallBoxes = map.wallSegs.map(([ax, ay, bx, by]) => this.box(ax, ay, bx, by, WALL_HALF, WALL_H));
    this.buildLab(map);
    if (map.shopRect) this.buildShop(map);
    this.buildGround(map);
    this.plateaus = map.plateaus.map((q) => {
      const n = q.poly.length, r0 = q.ramp, r2 = (q.ramp + 2) % n;
      const xs = q.poly.map((p) => p[0]), ys = q.poly.map((p) => p[1]);
      const a = q.poly[r0], c = q.poly[r2];
      let ox = (a[0] + c[0]) / 2 - q.c[0], oy = (a[1] + c[1]) / 2 - q.c[1];
      const ol = Math.hypot(ox, oy) || 1; ox /= ol; oy /= ol;
      const RL = q.kind === 'watch' ? 70 : 115; // longueur de l'escalier
      const ramp = [a, q.poly[(q.ramp + 1) % n], c, [c[0] + ox * RL, c[1] + oy * RL + CLIFF_H], [a[0] + ox * RL, a[1] + oy * RL + CLIFF_H]];
      return { ...q, bb: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys) + CLIFF_H], ramp, rampEdges: [q.ramp, (q.ramp + 1) % n] };
    });
    // collisions
    this.segs = [];
    for (const s of map.wallSegs) this.segs.push([...s, WALL_HALF]);
    // niveaux : 1 = ne bloque que le sol (rebord sous la passerelle), 2 = ne bloque que ce qui est en hauteur (garde-corps de la passerelle)
    this.segLayer = [];
    for (const q of map.plateaus) {
      const n = q.poly.length;
      for (let k = 0; k < n; k++) if (k !== q.ramp && k !== (q.ramp + 1) % n) {
        this.segLayer[this.segs.length] = (q.open || []).includes(k) ? 1 : 0;
        this.segs.push([...q.poly[k], ...q.poly[(k + 1) % n], 6]);
      }
    }
    if (map.overpass) {
      const [a, b, c, d] = map.overpass.poly;
      for (const sg of [[...a, ...d], [...b, ...c]]) { this.segLayer[this.segs.length] = 2; this.segs.push([...sg, 6]); }
    }
    for (const s of map.labSegs) this.segs.push([...s, 12]);
    for (const s of map.shopSegs || []) this.segs.push([...s, 12]);
    for (const s of map.ridgeSegs || []) this.segs.push([...s, 30]);
    for (const s of map.riverSegs || []) this.segs.push(s.length > 4 ? [...s] : [...s, (map.riverHalf || 50) - 8]);
    for (const b of map.bridges || []) for (const sd of [-1, 1]) { // garde-corps des ponts
      const nx = -b.dy, ny = b.dx, cx = b.x + nx * b.w * sd, cy = b.y + ny * b.w * sd, hl = b.l / 2;
      this.segs.push([cx - b.dx * hl, cy - b.dy * hl, cx + b.dx * hl, cy + b.dy * hl, 8]);
    }
    this.circles = [];
    for (const g of map.gates) { this.circles.push([...g.p1, PILLAR_R], [...g.p2, PILLAR_R]); }
    for (const o of map.obstacles || []) this.circles.push(o);
    // crêtes rocheuses : boîtes en relief
    this.ridgeBoxes = (map.ridgeSegs || []).map(([ax, ay, bx, by]) => this.box(ax, ay, bx, by, 30, 72));
    // sacs de sable : chaque rangée est découpée en sacs (petites boîtes arrondies), deux couches décalées
    this.sandBoxes = []; this.sandWalls = [];
    for (const [ax, ay, bx, by] of map.sandbags || []) {
      this.sandWalls.push(...wallPieces(ax, ay, bx, by, 1));
      const L = Math.hypot(bx - ax, by - ay), n = Math.max(1, Math.round(L / 30));
      for (let i = 0; i < n; i++) {
        const t0 = i / n, t1 = (i + 1) / n;
        this.sandBoxes.push({ b: this.box(ax + (bx - ax) * t0, ay + (by - ay) * t0, ax + (bx - ax) * (t1 - 0.04), ay + (by - ay) * (t1 - 0.04), 13, 16), v: i % 3 });
        if (i < n - 1) { const u0 = t0 + 0.5 / n, u1 = t1 + 0.5 / n - 0.04; this.sandBoxes.push({ b: this.box(ax + (bx - ax) * u0, ay + (by - ay) * u0 + 1, ax + (bx - ax) * u1, ay + (by - ay) * u1 + 1, 10, 30), v: (i + 1) % 3, top: true }); }
      }
    }
    this.roofAlpha = null;
    this.gateShake = [0, 0, 0];
  }

  hazardPattern(ctx) {
    const c = document.createElement('canvas'); c.width = c.height = 32;
    const g = c.getContext('2d');
    g.fillStyle = '#f2c200'; g.fillRect(0, 0, 32, 32);
    g.fillStyle = '#222';
    for (let i = -32; i < 64; i += 16) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i + 8, 0); g.lineTo(i + 8 - 32, 32); g.lineTo(i - 32, 32); g.fill(); }
    return ctx.createPattern(c, 'repeat');
  }

  box(ax, ay, bx, by, half, hgt) {
    const dx = bx - ax, dy = by - ay, l = Math.hypot(dx, dy) || 1;
    const nx = -dy / l * half, ny = dx / l * half;
    const base = [[ax + nx, ay + ny], [bx + nx, by + ny], [bx - nx, by - ny], [ax - nx, ay - ny]];
    return { base, top: base.map(([x, y]) => [x, y - hgt]), y: Math.max(ay, by), x: (ax + bx) / 2, hgt };
  }

  drawBox(b, face, top, rim, alpha = 1) {
    const ctx = this.G.ctx;
    if (this.shdRec && b.hgt > 6 && alpha > 0.3) this.shdRec.push([b.base, b.hgt]); // ombre portée (dessinée à l'image suivante)
    ctx.globalAlpha = alpha;
    const K = this.tk || 1, y0 = this.ty0 || 0;
    const base = K === 1 ? b.base : b.base.map(([x, y]) => [x, y0 + (y - y0) * K]);
    // faces peintes de l'arrière vers l'avant (sinon, sur une boîte en diagonale, une face cachée recouvre la face visible)
    const order = [0, 1, 2, 3].sort((i, j) => (base[i][1] + base[(i + 1) % 4][1]) - (base[j][1] + base[(j + 1) % 4][1]));
    for (const i of order) {
      const p = base[i], q = base[(i + 1) % 4];
      ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.lineTo(q[0], q[1] - b.hgt); ctx.lineTo(p[0], p[1] - b.hgt); ctx.closePath();
      // face verticale : le motif suit l'arête (joints alignés sur le haut et le bas du mur, et dans le sens du pan)
      for (const f of face) this.fillAligned(f, [p[0], p[1] - b.hgt], q[0] - p[0], q[1] - p[1], 0, b.hgt);
    }
    ctx.beginPath(); base.forEach(([x, y], i) => (i ? ctx.lineTo(x, y - b.hgt) : ctx.moveTo(x, y - b.hgt))); ctx.closePath();
    // dessus : motif dans le sens de la longueur, calé sur le bord
    for (const f of top) this.fillAligned(f, [base[0][0], base[0][1] - b.hgt], base[1][0] - base[0][0], base[1][1] - base[0][1], base[3][0] - base[0][0], base[3][1] - base[0][1]);
    if (rim) { ctx.strokeStyle = rim; ctx.lineWidth = 2; ctx.stroke(); }
    ctx.globalAlpha = 1;
  }

  // remplit le chemin courant ; un motif de texture est calé sur la face : origine en o, axe u (longueur) et axe v
  // (hauteur, vertical si vx = 0). Deux rangées de pierres dans la hauteur, un nombre entier de pierres dans la longueur.
  fillAligned(f, o, ux, uy, vx, vy) {
    const ctx = this.G.ctx, im = f instanceof CanvasPattern ? this.patImg.get(f) : null;
    if (!im) { ctx.fillStyle = f; ctx.fill(); return; }
    const L = Math.hypot(ux, uy) || 1, vl = vx ? Math.hypot(vx, vy) : vy;
    if (vl < 2) { ctx.fillStyle = f; ctx.fill(); return; }
    const B = 10, R = 2; // la tuile compte 10 × 10 pierres ; deux rangées de pierres dans la hauteur de la face
    const sv = (vl * B) / (R * im.height);
    const n = Math.max(1, Math.round(L / (im.width / B * sv))); // un nombre entier de pierres dans la longueur
    const su = L / (n * im.width / B);
    const vxu = vx ? vx / vl : 0, vyu = vx ? vy / vl : 1;
    f.setTransform(new DOMMatrix([ux / L * su, uy / L * su, vxu * sv, vyu * sv, o[0], o[1]]));
    ctx.fillStyle = f; ctx.fill();
    f.setTransform(new DOMMatrix()); // les autres usages du motif gardent leur calage
  }

  // ------------------------------------------------------------------ bâtiment : murs raccordés
  buildShop(map) {
    const [x0, y0, x1, y1] = map.shopRect, [dl, dr] = map.shopDoor, h = 14, HG = 70;
    const P = [];
    const add = (ax, ay, bx, by, kind, hh = h, hgt = HG) => P.push({ b: this.box(ax, ay, bx, by, hh, hgt), kind, ax, bx, ay });
    add(x0 - h, y0, x1 + h, y0, 'north');
    for (let y = y0 + h; y < y1 - h; y += 40) { const yb = Math.min(y + 40, y1 - h); add(x0, y, x0, yb, 'side'); add(x1, y, x1, yb, 'side'); }
    add(x0 - h, y1, dl, y1, 'south');
    add(dr, y1, x1 + h, y1, 'south');
    add(dl - 10, y1, dl + 6, y1, 'post', h + 5, HG + 14);
    add(dr - 6, y1, dr + 10, y1, 'post', h + 5, HG + 14);
    this.shopPieces = P;
  }

  drawShopPiece(pc) {
    const ctx = this.G.ctx;
    const fade = (pc.kind === 'south' || pc.kind === 'post') ? (this.shopFade ?? 1) : 1;
    const face = pc.kind === 'post' ? ['#5b3d1f'] : [this.woodPattern(), 'rgba(40,20,0,.25)'];
    const top = pc.kind === 'post' ? ['#7a5230'] : ['#c9955a', 'rgba(255,240,200,.15)'];
    this.drawBox(pc.b, face, top, 'rgba(40,20,5,.7)', fade);
    if (pc.kind === 'south') {
      ctx.globalAlpha = fade;
      const yb = pc.ay + 14, ax = Math.min(pc.ax, pc.bx), bx = Math.max(pc.ax, pc.bx);
      for (let x = ax + 22; x + 30 < bx - 8; x += 58) { ctx.fillStyle = '#ffe9b0'; ctx.fillRect(x, yb - pc.b.hgt * 0.8, 30, 22); ctx.strokeStyle = '#3d2610'; ctx.lineWidth = 2; ctx.strokeRect(x, yb - pc.b.hgt * 0.8, 30, 22); }
      ctx.globalAlpha = 1;
    }
  }

  drawShopFloor() {
    if (!this.m.shopRect) return;
    const ctx = this.G.ctx, [x0, y0, x1, y1] = this.m.shopRect;
    ctx.fillStyle = this.woodPattern(); ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    ctx.fillStyle = 'rgba(255,230,180,.12)'; ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    // tapis
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2 + 30;
    ctx.fillStyle = '#7a2f2f'; ctx.fillRect(cx - 110, cy - 50, 220, 100);
    ctx.strokeStyle = '#e8c070'; ctx.lineWidth = 4; ctx.strokeRect(cx - 100, cy - 40, 200, 80);
    const [dl, dr] = this.m.shopDoor;
    ctx.fillStyle = '#6b4a2a'; ctx.fillRect(dl + 8, y1 - 8, dr - dl - 16, 32);
  }

  drawShopDoorSign() {
    const ctx = this.G.ctx, [x0, , x1, y1] = this.m.shopRect, [dl, dr] = this.m.shopDoor, dc = (dl + dr) / 2;
    ctx.save(); ctx.globalAlpha = this.shopFade ?? 1;
    const sy = y1 + 5 - 70 - 32;
    ctx.fillStyle = '#3d2610'; ctx.fillRect(dl - 50, sy, dr - dl + 100, 26);
    ctx.strokeStyle = '#e8c070'; ctx.lineWidth = 3; ctx.strokeRect(dl - 50, sy, dr - dl + 100, 26);
    this.G.label('BOUTIQUE', dc, sy + 19, '#ffe9a8', 16);
    ctx.restore();
  }

  buildLab(map) {
    const [x0, y0, x1, y1] = map.labRect, [dl, dr] = map.labDoor, h = 14;
    const P = [];
    const add = (ax, ay, bx, by, kind, hh = h, hgt = LABWALL_H) => P.push({ b: this.box(ax, ay, bx, by, hh, hgt), kind, ax, bx, ay });
    add(x0 - h, y0, x1 + h, y0, 'north');
    const balc = map.balconies || [];
    for (let y = y0 + h; y < y1 - h; y += 40) {
      const yb = Math.min(y + 40, y1 - h);
      const od = map.office && map.office.door;
      if (!(od && yb > od[0] && y < od[1])) add(x0, y, x0, yb, 'side'); // passage vers le bureau du gérant
      if (!balc.some(([a, b]) => yb > a && y < b)) add(x1, y, x1, yb, 'side'); // ouvertures vers les balcons
    }
    add(x0 - h, y1, dl, y1, 'south');
    add(dr, y1, x1 + h, y1, 'south');
    add(dl - 10, y1, dl + 6, y1, 'post', h + 5, LABWALL_H + 14);
    add(dr - 6, y1, dr + 10, y1, 'post', h + 5, LABWALL_H + 14);
    for (const [a, b] of balc) {
      const ya = y0 + h + Math.floor((a - y0 - h) / 40) * 40, yb = y0 + h + Math.ceil((b - y0 - h) / 40) * 40; // bords réels de l'ouverture
      add(x1, ya - 8, x1, ya + 8, 'bpost', h + 5, LABWALL_H + 14);
      add(x1, Math.min(yb, y1 - h) - 8, x1, Math.min(yb, y1 - h) + 8, 'bpost', h + 5, LABWALL_H + 14);
    }
    this.labPieces = P;
    this.labDoorOpen = 0;
  }

  drawLabPiece(pc) {
    const ctx = this.G.ctx;
    const isPost = pc.kind === 'post' || pc.kind === 'bpost';
    const face = isPost ? ['#2f8f86', 'rgba(0,0,0,.15)'] : ['#eef3f3', 'rgba(0,40,40,.12)'];
    const top = isPost ? ['#3fb3a8'] : ['#d8e4e6', 'rgba(63,179,168,.25)'];
    const fade = (pc.kind === 'south' || pc.kind === 'post') ? (this.southFade ?? 1) : 1;
    this.drawBox(pc.b, face, top, 'rgba(20,40,40,.55)', fade);
    ctx.globalAlpha = fade;
    if (pc.kind === 'north' || pc.kind === 'south') {
      const hgt = pc.b.hgt, yb = pc.ay + 14, ax = Math.min(pc.ax, pc.bx), bx = Math.max(pc.ax, pc.bx);
      // bandeau turquoise
      ctx.fillStyle = '#3fb3a8'; ctx.fillRect(ax, yb - hgt * 0.32, bx - ax, 7);
      if (pc.kind === 'south') {
        // fenêtres côté extérieur
        for (let x = ax + 26; x + 34 < bx - 10; x += 62) {
          ctx.fillStyle = '#9fd8e6'; ctx.fillRect(x, yb - hgt * 0.85, 34, 24);
          ctx.fillStyle = 'rgba(255,255,255,.55)'; ctx.fillRect(x + 4, yb - hgt * 0.85 + 3, 8, 18);
          ctx.strokeStyle = '#2a4d55'; ctx.lineWidth = 2; ctx.strokeRect(x, yb - hgt * 0.85, 34, 24);
        }
      } else {
        // logo sur le mur du fond (vu de l'intérieur)
        const cx = (ax + bx) / 2;
        ctx.fillStyle = '#16343a'; ctx.fillRect(cx - 120, yb - hgt * 0.9, 240, 34);
        ctx.strokeStyle = '#3fb3a8'; ctx.lineWidth = 3; ctx.strokeRect(cx - 120, yb - hgt * 0.9, 240, 34);
        this.helix(cx - 98, yb - hgt * 0.9 + 17, 26, 12);
        this.G.label('BIONOLABS', cx + 14, yb - hgt * 0.9 + 25, '#7fffe9', 20);
      }
    }
    ctx.globalAlpha = 1;
  }

  helix(x, y, w, hgt) {
    const ctx = this.G.ctx;
    for (const [ph, col] of [[0, '#7fffe9'], [Math.PI, '#3fb3a8']]) {
      ctx.strokeStyle = col; ctx.lineWidth = 2.5; ctx.beginPath();
      for (let i = 0; i <= 20; i++) { const t = i / 20; const px = x - w / 2 + t * w, py = y + Math.sin(t * Math.PI * 2 + ph) * hgt / 2; i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); }
      ctx.stroke();
    }
  }

  drawLabDoor(now, players) {
    const ctx = this.G.ctx;
    ctx.save(); ctx.globalAlpha = this.southFade ?? 1;
    const [, , , y1] = this.m.labRect, [dl, dr] = this.m.labDoor, dc = (dl + dr) / 2;
    const near = players.some(([x, y]) => Math.abs(x - dc) < 110 && Math.abs(y - y1) < 110);
    this.labDoorOpen += ((near ? 1 : 0) - this.labDoorOpen) * 0.2;
    const L = (dr - dl) / 2 - 6, o = this.labDoorOpen * (L - 6);
    const glass = ['rgba(170,230,240,.55)', 'rgba(255,255,255,.08)'], top = ['#3fb3a8'];
    this.drawBox(this.box(dl + 6 - o, y1, dc - o, y1, 5, LABWALL_H - 10), glass, top, 'rgba(20,60,60,.6)');
    this.drawBox(this.box(dc + o, y1, dr - 6 + o, y1, 5, LABWALL_H - 10), glass, top, 'rgba(20,60,60,.6)');
    // enseigne au-dessus de l'entrée
    const sy = y1 + 5 - LABWALL_H - 34;
    ctx.fillStyle = '#16343a'; ctx.fillRect(dl - 40, sy, dr - dl + 80, 26);
    ctx.strokeStyle = '#3fb3a8'; ctx.lineWidth = 3; ctx.strokeRect(dl - 40, sy, dr - dl + 80, 26);
    this.G.label('BIONOLABS', dc, sy + 19, '#7fffe9', 16);
    // voyant
    ctx.fillStyle = near ? '#5dff6e' : '#7fffe9'; ctx.beginPath(); ctx.arc(dc, sy - 6, 3, 0, 7); ctx.fill();
    ctx.restore();
  }

  // ------------------------------------------------------------------ sol : cour pavée adoucie + herbe semée
  buildGround(map) {
    // cour : ellipse pavée aux bords irréguliers et fondus (pré-rendue une fois)
    const W = 1700, H = 1360, cx = W / 2, cy = H / 2;
    const c = document.createElement('canvas'); c.width = W; c.height = H;
    const g = c.getContext('2d');
    const im = this.G.IMG.tile_floor;
    if (im) {
      g.save(); g.translate(-(map.lab[0] - cx) % 256, -((map.lab[1] + 40) - cy) % 256);
      g.fillStyle = g.createPattern(im, 'repeat'); g.fillRect(-256, -256, W + 512, H + 512); g.restore();
    } else { g.fillStyle = '#bbb'; g.fillRect(0, 0, W, H); }
    g.fillStyle = 'rgba(60,50,30,.12)'; g.fillRect(0, 0, W, H);
    g.globalCompositeOperation = 'destination-in';
    g.save(); g.translate(cx, cy); g.scale(1, 0.78);
    const gr = g.createRadialGradient(0, 0, 0, 0, 0, 760);
    gr.addColorStop(0, 'rgba(0,0,0,1)'); gr.addColorStop(0.82, 'rgba(0,0,0,1)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.beginPath(); g.arc(0, 0, 800, 0, 7); g.fill(); g.restore();
    g.globalCompositeOperation = 'destination-out';
    let sd = 17; const R = () => ((sd = (sd * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < 90; i++) { const a = R() * 6.283, r = 640 + R() * 100; g.beginPath(); g.arc(cx + Math.cos(a) * r, cy + Math.sin(a) * r * 0.78, 20 + R() * 40, 0, 7); g.fillStyle = 'rgba(0,0,0,.6)'; g.fill(); }
    g.globalCompositeOperation = 'source-over';
    this.court = { c, x: map.lab[0] - cx, y: map.lab[1] + 40 - cy };

    // herbe semée : touffes et cailloux, indexés sur une grille pour l'affichage
    this.bits = makeGroundBits();
    const pg = new Map(), PC = 100;
    for (const pl of [map.trunk, ...map.branches, map.shopPath || [], map.armory?.path || []]) for (const [x, y] of pl) { const k = `${Math.floor(x / PC)},${Math.floor(y / PC)}`; if (!pg.has(k)) pg.set(k, []); pg.get(k).push([x, y]); }
    const pathDist = (x, y) => {
      let best = 1e9; const gx = Math.floor(x / PC), gy = Math.floor(y / PC);
      for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) for (const [px, py] of pg.get(`${gx + i},${gy + j}`) || []) { const d = (px - x) ** 2 + (py - y) ** 2; if (d < best) best = d; }
      return Math.sqrt(best);
    };
    const [lx0, ly0, lx1, ly1] = map.labRect;
    const inCourt = (x, y) => ((x - map.lab[0]) / 760) ** 2 + ((y - map.lab[1] - 40) / 600) ** 2 < 1;
    const wallNear = (x, y) => map.wall.some(([wx, wy]) => Math.abs(wx - x) < 50 && Math.abs(wy - y) < 50);
    this.bitGrid = new Map(); const BC = 300;
    const put = (o) => { const k = `${Math.floor(o[0] / BC)},${Math.floor(o[1] / BC)}`; if (!this.bitGrid.has(k)) this.bitGrid.set(k, []); this.bitGrid.get(k).push(o); };
    sd = 99;
    const landX = map.shoreX - 480;
    const area = (map.w * map.h) / (12000 * 2400);
    for (let i = 0; i < 11000 * area; i++) {
      const x = R() * landX, y = R() * map.h;
      if (inCourt(x, y) || wallNear(x, y)) continue;
      const pd = pathDist(x, y);
      if (pd < 92) continue;
      if (pd < 125 && R() < 0.6) { put([x, y, (R() * 3) | 0, 1, R() * 6]); continue; } // cailloux en bord de chemin
      put([x, y, (R() * 5) | 0, 0, R() * 6]);
    }
    for (let i = 0; i < 700 * (map.h / 2400); i++) { const x = landX + R() * 470, y = R() * map.h; if (pathDist(x, y) > 90) put([x, y, (R() * 3) | 0, 1, 0]); }
    this.BC = BC;
    this.pathDist = pathDist;
  }

  drawCourt() { if (this.court) this.G.ctx.drawImage(this.court.c, this.court.x, this.court.y); }

  drawBits(view, now, half = false) {
    const ctx = this.G.ctx, BC = this.BC;
    const wind = Math.sin(now / 2300) * 0.6 + 0.6;
    for (let gx = Math.floor(view[0] / BC); gx <= Math.floor(view[2] / BC); gx++) {
      for (let gy = Math.floor((view[1] - 40) / BC); gy <= Math.floor((view[3] + 40) / BC); gy++) {
        const arr = this.bitGrid.get(`${gx},${gy}`);
        if (!arr) continue;
        for (let n = 0; n < arr.length; n += half ? 2 : 1) {
          const [x, y, v, t, ph] = arr[n];
          if (t === 0) { const im = this.bits.tufts[v]; const sw = Math.sin(now / 650 + ph + x * 0.01) * 1.6 * wind; ctx.drawImage(im, x - 15 + sw, y - 22, 30, 24); }
          else { const im = this.bits.stones[v]; ctx.drawImage(im, x - 9, y - 6); }
        }
      }
    }
  }

  // ------------------------------------------------------------------ collisions (prédiction locale)
  push(x, y, r, high = false) {
    const skip = high ? 1 : 2, L = this.segLayer || [];
    for (let it = 0; it < 2; it++) {
      for (let i = 0; i < this.segs.length; i++) {
        const [ax, ay, bx, by, h] = this.segs[i];
        if (x < Math.min(ax, bx) - 80 || x > Math.max(ax, bx) + 80 || y < Math.min(ay, by) - 80 || y > Math.max(ay, by) + 80 || L[i] === skip) continue;
        const m = r + h, dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
        const t = l2 ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l2)) : 0;
        const qx = ax + t * dx, qy = ay + t * dy, d = Math.hypot(x - qx, y - qy);
        if (d < m && d > 1e-6) { x = qx + (x - qx) / d * m; y = qy + (y - qy) / d * m; }
      }
      for (const [cx, cy, cr] of this.allCircles || this.circles) {
        if (Math.abs(x - cx) > cr + r || Math.abs(y - cy) > cr + r) continue;
        const d = Math.hypot(x - cx, y - cy);
        if (d > 0 && d < cr + r) { x = cx + (x - cx) / d * (cr + r); y = cy + (y - cy) / d * (cr + r); }
      }
    }
    return [x, y];
  }
  insideShop(x, y) { const r = this.m.shopRect; return !!r && x > r[0] && x < r[2] && y > r[1] && y < r[3]; }
  insideLab(x, y) {
    const [x0, y0, x1, y1] = this.m.labRect;
    if (x > x0 && x < x1 && y > y0 && y < y1) return true;
    const o = this.m.office && this.m.office.rect;
    return !!o && x > o[0] && x < o[2] && y > o[1] && y < o[3];
  }

  // ------------------------------------------------------------------ sol
  drawGroundDetails(view, now) {
    const { ctx } = this.G;
    const m = this.m;
    // taches de sol
    if (!this.blotchImgs) {
      this.blotchImgs = ['30,70,25,0.28', '190,180,90,0.2', '110,80,45,0.2'].map((c) => {
        const cv = document.createElement('canvas'); cv.width = cv.height = 128;
        const g = cv.getContext('2d'), parts = c.split(','), rgb = parts.slice(0, 3).join(','), al = parts[3];
        const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, `rgba(${rgb},${al})`); gr.addColorStop(1, `rgba(${rgb},0)`);
        g.fillStyle = gr; g.fillRect(0, 0, 128, 128); return cv;
      });
    }
    for (const [x, y, r, k] of m.blotches) {
      if (x + r < view[0] || x - r > view[2] || y + r < view[1] || y - r > view[3]) continue;
      ctx.drawImage(this.blotchImgs[k], x - r, y - r * 0.75, r * 2, r * 1.5);
    }
  }

  drawLabFloor() {
    const { ctx } = this.G;
    this.drawShopFloor();
    const [x0, y0, x1, y1] = this.m.labRect;
    ctx.fillStyle = this.P.floor || '#ccc'; ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    // aile du gérant : parquet + tapis
    if (this.m.office) {
      const [ox0, oy0, ox1, oy1] = this.m.office.rect;
      ctx.fillStyle = '#8a6440'; ctx.fillRect(ox0, oy0, ox1 - ox0 + 2, oy1 - oy0);
      ctx.strokeStyle = 'rgba(60,35,15,.35)'; ctx.lineWidth = 2;
      for (let y = oy0 + 18; y < oy1; y += 18) { ctx.beginPath(); ctx.moveTo(ox0, y); ctx.lineTo(ox1, y); ctx.stroke(); }
      for (let y = oy0, r = 0; y < oy1; y += 18, r++) for (let x = ox0 + (r % 3) * 37; x < ox1; x += 110) { ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, y + 18); ctx.stroke(); }
      const [sx, sy] = this.m.office.seat;
      ctx.fillStyle = '#7a1f2b'; ctx.fillRect(sx - 120, sy - 95, 240, 150);
      ctx.strokeStyle = '#d9b44a'; ctx.lineWidth = 4; ctx.strokeRect(sx - 112, sy - 87, 224, 134);
      // seuil entre le labo et le bureau
      const [d0, d1] = this.m.office.door;
      ctx.fillStyle = '#5c6b6d'; ctx.fillRect(ox1 - 10, d0, 20, d1 - d0);
    }
    ctx.fillStyle = 'rgba(255,240,210,.12)'; ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    // coin cuisine : carrelage damier
    ctx.save(); ctx.beginPath(); ctx.rect(x0, y0, 380, 300); ctx.clip();
    for (let i = 0; i < 16; i++) for (let j = 0; j < 13; j++) { ctx.fillStyle = (i + j) % 2 ? 'rgba(180,60,50,.35)' : 'rgba(255,255,255,.35)'; ctx.fillRect(x0 + i * 26, y0 + j * 26, 26, 26); }
    ctx.restore();
    // zone du comptoir : on y mange pour se soigner
    const [hx, hy] = this.m.healPos, hr = this.m.healR;
    ctx.fillStyle = 'rgba(255,211,77,.16)'; ctx.beginPath(); ctx.ellipse(hx, hy, hr, hr * 0.62, 0, 0, 7); ctx.fill();
    ctx.strokeStyle = 'rgba(255,211,77,.55)'; ctx.lineWidth = 3; ctx.setLineDash([10, 8]); ctx.stroke(); ctx.setLineDash([]);
    this.G.label('COMPTOIR — on mange ici', hx, hy + hr * 0.62 - 10, 'rgba(255,225,140,.85)', 13);
    // logo au sol
    const lcx = (x0 + x1) / 2 + 40, lcy = (y0 + y1) / 2 + 60;
    ctx.save(); ctx.globalAlpha = 0.28; ctx.strokeStyle = '#2a8f86'; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.ellipse(lcx, lcy, 95, 62, 0, 0, 7); ctx.stroke();
    this.helix(lcx, lcy - 12, 90, 30);
    this.G.label('BIONOLABS', lcx, lcy + 34, '#2a8f86', 22);
    ctx.restore();
    for (const q of this.plateaus) if (q.balcony) this.drawWatch(q);
    // paillasson devant la porte
    const [dl, dr] = this.m.labDoor;
    ctx.fillStyle = '#6b4a2a'; ctx.fillRect(dl + 10, y1 - 8, dr - dl - 20, 36);
    ctx.strokeStyle = '#3d2a17'; ctx.lineWidth = 3; ctx.strokeRect(dl + 10, y1 - 8, dr - dl - 20, 36);
  }

  drawPlateaus(view) {
    const { ctx } = this.G;
    // falaises et plateaux d'abord, tours de guet ensuite : le dessus d'une falaise ne recouvre pas le plancher des tours posées dessus
    for (const q of this.plateaus) if (q.kind === 'watch' && !(q.bb[2] < view[0] || q.bb[0] > view[2] || q.bb[3] < view[1] || q.bb[1] - 60 > view[3])) this.watchLater = (this.watchLater || []).concat([q]);
    for (const q of this.plateaus) {
      if (q.kind === 'watch') continue;
      if (q.bb[2] < view[0] || q.bb[0] > view[2] || q.bb[3] < view[1] || q.bb[1] - 60 > view[3]) continue;
      const poly = q.poly, n = poly.length;
      // ombre portée
      ctx.fillStyle = 'rgba(0,0,0,.28)';
      ctx.beginPath(); poly.forEach(([x, y], i) => (i ? ctx.lineTo(x + 30, y + CLIFF_H + 22) : ctx.moveTo(x + 30, y + CLIFF_H + 22))); ctx.closePath(); ctx.fill();
      // escalier de pierre
      this.drawStairs(q, 'stone');
      // faces de falaise
      for (let k = 0; k < n; k++) {
        if (q.rampEdges.includes(k)) continue;
        const p = poly[k], o = poly[(k + 1) % n];
        if (o[0] - p[0] > 0 && false) continue;
        // bord presque nord-sud : sa face ne se verrait pas de face ; on l'incline un peu vers l'extérieur pour lire la hauteur
        const vert = Math.abs(o[0] - p[0]) < Math.abs(o[1] - p[1]) * 0.5;
        const sx = vert ? Math.sign((p[0] + o[0]) / 2 - q.c[0]) * 18 : 0;
        ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(o[0], o[1]); ctx.lineTo(o[0] + sx, o[1] + CLIFF_H); ctx.lineTo(p[0] + sx, p[1] + CLIFF_H); ctx.closePath();
        ctx.fillStyle = this.P.cliff || '#7a6550'; ctx.fill();
        // ombrage selon l'orientation
        const sh = 0.15 + 0.3 * Math.max(0, (p[0] - o[0]) / (Math.hypot(o[0] - p[0], o[1] - p[1]) || 1));
        ctx.fillStyle = `rgba(20,10,0,${sh})`; ctx.fill();
      }
      // dessus
      ctx.beginPath(); poly.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath();
      ctx.fillStyle = this.P.grass || '#5a8f45'; ctx.fill();
      ctx.fillStyle = q.cliff ? 'rgba(255,248,205,.24)' : 'rgba(255,250,200,.16)'; ctx.fill(); // dessus ensoleillé
      ctx.save(); ctx.clip(); ctx.strokeStyle = 'rgba(0,0,0,.12)'; ctx.lineWidth = 26; ctx.stroke(); ctx.restore();
      // bord
      ctx.lineWidth = 5; ctx.strokeStyle = 'rgba(200,220,120,.95)';
      ctx.beginPath();
      for (let k = 0; k < n; k++) {
        if (q.rampEdges.includes(k)) continue;
        const p = poly[k], o = poly[(k + 1) % n];
        ctx.moveTo(p[0], p[1]); ctx.lineTo(o[0], o[1]);
      }
      ctx.stroke();
    }
    for (const q of this.watchLater || []) this.drawWatch(q);
    this.watchLater = null;
  }

  // passerelle de pierre entre les deux falaises du couloir, au-dessus du chemin (dessinée dans le repère du sol)
  drawOverpass(ov) {
    const ctx = this.G.ctx, [a, b, c, d] = ov.poly, T = 14; // T : épaisseur du tablier
    const poly = (pts, fill) => { ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath(); ctx.fillStyle = fill; ctx.fill(); };
    // ombre portée sur le fond du couloir, à droite du pont (soleil en haut à gauche)
    poly([[b[0], b[1] + 30], [b[0] + 34, b[1] + 44], [c[0] + 34, c[1] - 4], [c[0], c[1]]], 'rgba(0,0,0,.28)');
    // épaisseur du tablier, vue sur ses deux flancs (comme les bords nord-sud des falaises)
    poly([a, d, [d[0] - 9, d[1] + T], [a[0] - 9, a[1] + T]], this.P.stone || '#8a8378');
    poly([a, d, [d[0] - 9, d[1] + T], [a[0] - 9, a[1] + T]], 'rgba(255,240,210,.12)');
    poly([b, c, [c[0] + 9, c[1] + T], [b[0] + 9, b[1] + T]], this.P.stone || '#8a8378');
    poly([b, c, [c[0] + 9, c[1] + T], [b[0] + 9, b[1] + T]], 'rgba(20,12,5,.4)');
    // tablier
    poly([a, b, c, d], this.P.stone || '#9a9386');
    poly([a, b, c, d], 'rgba(255,245,220,.12)');
    ctx.strokeStyle = 'rgba(40,30,20,.35)'; ctx.lineWidth = 1.5;
    for (let y = Math.min(a[1], b[1]) + 22; y < Math.max(c[1], d[1]) - 6; y += 22) { ctx.beginPath(); ctx.moveTo(a[0] + 4, y); ctx.lineTo(b[0] - 4, y); ctx.stroke(); } // dalles
    ctx.strokeStyle = 'rgba(30,20,10,.7)'; ctx.lineWidth = 3; // arêtes des deux flancs (le tablier rejoint les falaises au nord et au sud)
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(d[0], d[1]); ctx.moveTo(b[0], b[1]); ctx.lineTo(c[0], c[1]); ctx.stroke();
  }

  woodPattern() {
    if (this._wood) return this._wood;
    const c = document.createElement('canvas'); c.width = 64; c.height = 64;
    const g = c.getContext('2d');
    for (let i = 0; i < 4; i++) { g.fillStyle = ['#a8743f', '#9a6a38', '#b27c44', '#946434'][i]; g.fillRect(0, i * 16, 64, 16); g.fillStyle = 'rgba(40,25,10,.55)'; g.fillRect(0, i * 16 + 15, 64, 1.5); g.fillRect((i * 23) % 64, i * 16, 1.5, 16); }
    this._wood = this.G.ctx.createPattern(c, 'repeat');
    return this._wood;
  }

  // escalier entre le bord du plateau (a-c) et le sol (e-d) : marches, bordures, rochers ou rampes en bois
  drawStairs(q, kind) {
    const ctx = this.G.ctx;
    const [a, , c, d, e] = q.ramp;
    const L = (p, r, t) => [p[0] + (r[0] - p[0]) * t, p[1] + (r[1] - p[1]) * t];
    const wood = kind === 'wood';
    if (wood) { // escalier de bois des tours de guet : marches dessinées en pente
      const N = 5;
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(c[0], c[1]); ctx.lineTo(d[0], d[1] + 6); ctx.lineTo(e[0], e[1] + 6); ctx.closePath();
      ctx.fillStyle = '#3d2610'; ctx.fill();
      for (let i = 0; i < N; i++) {
        const t0 = i / N, t1 = (i + 1) / N;
        const p0 = L(a, e, t0), p1 = L(c, d, t0), p2 = L(c, d, t1), p3 = L(a, e, t1);
        ctx.beginPath(); ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]); ctx.lineTo(p2[0], p2[1]); ctx.lineTo(p3[0], p3[1]); ctx.closePath();
        ctx.fillStyle = i % 2 ? '#a8743f' : '#b27c44'; ctx.fill();
        const q0 = L(p3, p0, 0.38), q1 = L(p2, p1, 0.38);
        ctx.beginPath(); ctx.moveTo(q0[0], q0[1]); ctx.lineTo(q1[0], q1[1]); ctx.lineTo(p2[0], p2[1]); ctx.lineTo(p3[0], p3[1]); ctx.closePath();
        ctx.fillStyle = 'rgba(60,35,15,.55)'; ctx.fill();
        ctx.strokeStyle = 'rgba(40,25,10,.8)'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(p3[0], p3[1]); ctx.lineTo(p2[0], p2[1]); ctx.stroke();
      }
      ctx.strokeStyle = '#5b3d1f'; ctx.lineWidth = 6; // limons (les rampes sont dessinées debout, voir railItems)
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(e[0], e[1]); ctx.moveTo(c[0], c[1]); ctx.lineTo(d[0], d[1]); ctx.stroke();
      return;
    }
    // escalier de pierre en vraies marches : chaque marche est un palier horizontal, un cran plus bas que la précédente
    const N = 7, H = CLIFF_H;
    const ea = [e[0], e[1] - H], dc = [d[0], d[1] - H]; // bas de l'escalier au niveau du haut (avant de descendre)
    const A = (t, k) => { const p = L(a, ea, t); return [p[0], p[1] + H * k / N]; }; // bord « a », descendu de k crans
    const C = (t, k) => { const p = L(c, dc, t); return [p[0], p[1] + H * k / N]; };
    const poly = (pts, fill) => { ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath(); ctx.fillStyle = fill; ctx.fill(); };
    const front = a[1] >= c[1] ? A : C; // côté visible (le plus au sud)
    // joue (flanc) en escalier, côté visible : on lit la hauteur de chaque marche
    const cheek = [front(0, 0)];
    for (let i = 0; i < N; i++) { cheek.push(front(i / N, i + 1)); cheek.push(front((i + 1) / N, i + 1)); }
    cheek.push(front(1, N)); cheek.push(front(0, N));
    poly(cheek, this.P.cliff || '#7a6550'); poly(cheek, 'rgba(20,10,0,.3)');
    for (let i = 0; i < N; i++) {
      const t0 = i / N, t1 = (i + 1) / N, k = i + 1;
      // contremarche (visible quand l'escalier descend vers le bas de l'écran), puis marche
      poly([A(t0, k - 1), C(t0, k - 1), C(t0, k), A(t0, k)], '#6f685d');
      poly([A(t0, k), C(t0, k), C(t1, k), A(t1, k)], i % 2 ? '#bdb6a7' : '#c9c2b3');
      const [p0, p1] = [A(t1, k), C(t1, k)];
      ctx.strokeStyle = 'rgba(50,45,38,.75)'; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]); ctx.stroke(); // nez de marche
    }
    // ombre au pied de la joue
    const f0 = front(0, N), f1 = front(1, N);
    poly([f0, f1, [f1[0] + 8, f1[1] + 10], [f0[0] + 14, f0[1] + 10]], 'rgba(0,0,0,.22)');
    // bordure du côté visible et rochers au pied et en haut
    ctx.strokeStyle = 'rgba(30,25,20,.6)'; ctx.lineWidth = 2;
    ctx.beginPath(); cheek.slice(0, 2 * N + 1).forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke();
    for (const [p, s] of [[A(1, N), 15], [C(1, N), 15], [a, 11], [c, 11]]) {
      ctx.beginPath(); ctx.ellipse(p[0], p[1] - 4, s, s * 0.75, 0.3, 0, 7); ctx.fillStyle = '#8d877c'; ctx.fill();
      ctx.strokeStyle = 'rgba(30,25,20,.7)'; ctx.lineWidth = 2; ctx.stroke();
      ctx.beginPath(); ctx.ellipse(p[0] - s * 0.3, p[1] - 4 - s * 0.3, s * 0.35, s * 0.25, 0, 0, 7); ctx.fillStyle = 'rgba(255,255,255,.25)'; ctx.fill();
    }
  }

  drawWatch(q) {
    const ctx = this.G.ctx, poly = q.poly, n = poly.length, H = CLIFF_H;
    // escalier en bois
    this.drawStairs(q, 'wood');
    // pieds / faces
    for (let k = 0; k < n; k++) {
      if (q.rampEdges.includes(k)) continue;
      const p = poly[k], o = poly[(k + 1) % n];
      ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(o[0], o[1]); ctx.lineTo(o[0], o[1] + H); ctx.lineTo(p[0], p[1] + H); ctx.closePath();
      ctx.fillStyle = '#6b4626'; ctx.fill(); ctx.fillStyle = 'rgba(0,0,0,.25)'; ctx.fill();
    }
    for (const p of poly) { ctx.fillStyle = '#4a2f16'; ctx.fillRect(p[0] - 5, p[1], 10, H + 4); }
    // plancher
    ctx.beginPath(); poly.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath();
    ctx.fillStyle = this.woodPattern(); ctx.fill();
    ctx.strokeStyle = '#3d2610'; ctx.lineWidth = 4; ctx.stroke();
  }

  // garde-corps en bois debout d'une plateforme (tour de guet, balcon) : petits tronçons en volume.
  // Ils sont précalculés puis peints une fois dans deux petites toiles (moitié arrière, moitié avant) : un joueur
  // sur la plateforme reste dessiné entre les deux, et chaque image ne fait plus que deux drawImage par tour.
  railPieces(q) {
    if (q._rails) return q._rails;
    const poly = q.poly, n = poly.length, P = [];
    const veil = this.G.decoVeil || 'rgba(0,0,0,0)';
    const face = ['#7a5230', 'rgba(0,0,0,.15)', veil], top = ['#9a6a3c', veil], pface = ['#4a2f16', 'rgba(0,0,0,.2)', veil], ptop = ['#7a5230', veil];
    const rail = (b) => P.push({ b, face, top, rim: 'rgba(40,20,5,.5)', y: b.y });
    const post = (b) => P.push({ b, face: pface, top: ptop, rim: 'rgba(30,15,5,.6)', y: b.y + 0.5 });
    for (let k = 0; k < n; k++) {
      if (q.rampEdges.includes(k)) continue;
      const [ax, ay] = poly[k], [bx, by] = poly[(k + 1) % n];
      const L = Math.hypot(bx - ax, by - ay), m = Math.max(1, Math.round(L / 32));
      for (let i = 0; i < m; i++) rail(this.box(ax + (bx - ax) * i / m, ay + (by - ay) * i / m, ax + (bx - ax) * (i + 1) / m, ay + (by - ay) * (i + 1) / m, 3, 18));
    }
    for (let k = 0; k < n; k++) {
      if (q.rampEdges.includes(k) && q.rampEdges.includes((k + n - 1) % n)) continue;
      const [px, py] = poly[k];
      post(this.box(px, py - 5, px, py + 5, 5, 24));
    }
    if (q.ramp) { // rampes de l'escalier, de chaque côté
      const [a, , c, d, e] = q.ramp;
      for (const [p, r] of [[a, e], [c, d]]) {
        const L = Math.hypot(r[0] - p[0], r[1] - p[1]), m = Math.max(1, Math.round(L / 28));
        for (let i = 0; i < m; i++) rail(this.box(p[0] + (r[0] - p[0]) * i / m, p[1] + (r[1] - p[1]) * i / m, p[0] + (r[0] - p[0]) * (i + 1) / m, p[1] + (r[1] - p[1]) * (i + 1) / m, 2.5, 18));
        post(this.box(r[0], r[1] - 4, r[0], r[1] + 4, 4.5, 22));
      }
    }
    P.sort((u, v) => u.y - v.y);
    const cy = q.c[1], back = P.filter((p) => p.y < cy), front = P.filter((p) => p.y >= cy);
    q._rails = [back, front].filter((g) => g.length).map((pieces) => ({ pieces, Y: pieces[pieces.length - 1].y }));
    return q._rails;
  }

  drawRailGroup(g) {
    const ctx = this.G.ctx, K = this.tk || 1;
    if (!g.cv || g.k !== K) { // (re)peinture du groupe dans sa toile, dans le repère « debout » ancré en g.Y
      const R = 2, Y = g.Y;
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (const p of g.pieces) for (const [x, y] of p.b.base) {
        const yl = Y + (y - Y) * K;
        x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, yl - p.b.hgt); y1 = Math.max(y1, yl);
      }
      x0 -= 4; y0 -= 4; x1 += 4; y1 += 4;
      const cv = document.createElement('canvas');
      cv.width = Math.ceil((x1 - x0) * R); cv.height = Math.ceil((y1 - y0) * R);
      const c = cv.getContext('2d');
      c.setTransform(R, 0, 0, R, -x0 * R, -y0 * R);
      const savedCtx = this.G.ctx, savedY = this.ty0, savedRec = this.shdRec;
      this.G.ctx = c; this.ty0 = Y; this.shdRec = null;
      try { for (const p of g.pieces) this.drawBox(p.b, p.face, p.top, p.rim); } finally { this.G.ctx = savedCtx; this.ty0 = savedY; this.shdRec = savedRec; }
      Object.assign(g, { cv, k: K, x0, y0, w: x1 - x0, h: y1 - y0 });
    }
    ctx.drawImage(g.cv, g.x0, g.y0, g.w, g.h);
    if (this.shdRec) for (const p of g.pieces) this.shdRec.push([p.b.base, p.b.hgt]); // ombres portées
  }

  railItems(q, list) {
    for (const g of this.railPieces(q)) list.push({ y: g.Y, f: () => this.drawRailGroup(g) });
  }

  // toit plat d'un bâtiment, vu depuis l'extérieur (cache l'intérieur) ; dessiné à la hauteur des murs
  drawRoof(r, hgt, alpha, kind) {
    if (alpha < 0.02) return;
    const ctx = this.G.ctx, K = this.tk || 1, y0 = this.ty0 || 0;
    const [rx0, ry0, rx1, ry1] = r, w = rx1 - rx0, h = ry1 - ry0, M = 14;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.transform(1, 0, 0, K, 0, y0 * (1 - K) - hgt); // repère du toit : coordonnées au sol, relevées de la hauteur des murs
    const shop = kind === 'shop';
    ctx.fillStyle = shop ? '#8a4a32' : '#93a9ac'; ctx.fillRect(rx0 - M, ry0 - M, w + 2 * M, h + 2 * M);           // acrotère
    ctx.fillStyle = shop ? '#b9603f' : '#c9d4d5'; ctx.fillRect(rx0 - M + 8, ry0 - M + 8, w + 2 * M - 16, h + 2 * M - 16);
    ctx.strokeStyle = shop ? 'rgba(90,30,15,.35)' : 'rgba(0,30,30,.08)'; ctx.lineWidth = 2;
    const step = shop ? 26 : 64;
    for (let y = ry0 - M + 8 + step; y < ry1 + M - 8; y += step) { ctx.beginPath(); ctx.moveTo(rx0 - M + 8, y); ctx.lineTo(rx1 + M - 8, y); ctx.stroke(); }
    if (!shop) for (let x = rx0 - M + 8 + step; x < rx1 + M - 8; x += step) { ctx.beginPath(); ctx.moveTo(x, ry0 - M + 8); ctx.lineTo(x, ry1 + M - 8); ctx.stroke(); }
    ctx.strokeStyle = shop ? '#e8c070' : '#3fb3a8'; ctx.lineWidth = 5; ctx.strokeRect(rx0 - M + 4, ry0 - M + 4, w + 2 * M - 8, h + 2 * M - 8);
    if (kind === 'lab') {
      // panneaux solaires (rangée nord)
      for (let i = 0; i < 6; i++) {
        const px = rx0 + 40 + i * 120, py = ry0 + 26;
        if (px + 100 > rx1 - 20) break;
        ctx.fillStyle = '#1f3a66'; ctx.fillRect(px, py, 100, 60);
        ctx.strokeStyle = '#9fc4ff'; ctx.lineWidth = 1.5; ctx.strokeRect(px, py, 100, 60);
        for (let gx = 1; gx < 4; gx++) { ctx.beginPath(); ctx.moveTo(px + gx * 25, py); ctx.lineTo(px + gx * 25, py + 60); ctx.stroke(); }
        ctx.beginPath(); ctx.moveTo(px, py + 30); ctx.lineTo(px + 100, py + 30); ctx.stroke();
      }
      // logo peint
      const cx = (rx0 + rx1) / 2 + 60, cy = (ry0 + ry1) / 2 + 40;
      ctx.strokeStyle = 'rgba(42,143,134,.75)'; ctx.lineWidth = 8; ctx.beginPath(); ctx.ellipse(cx, cy, 150, 95, 0, 0, 7); ctx.stroke();
      this.helix(cx, cy - 18, 150, 46);
      ctx.fillStyle = 'rgba(42,143,134,.9)'; ctx.font = '700 44px Fredoka, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('BIONOLABS', cx, cy + 56);
    }
    // blocs de climatisation et aérations
    const units = kind === 'lab' ? [[rx0 + 70, ry1 - 110], [rx0 + 190, ry1 - 110], [rx1 - 120, ry0 + 130]] : kind === 'office' ? [[rx0 + 40, ry0 + 40]] : [[rx1 - 90, ry0 + 40]];
    for (const [ux, uy] of units) {
      ctx.fillStyle = 'rgba(0,0,0,.25)'; ctx.fillRect(ux + 6, uy + 8, 70, 56);
      ctx.fillStyle = '#e4e9ea'; ctx.fillRect(ux, uy, 70, 56); ctx.strokeStyle = '#6d7f82'; ctx.lineWidth = 2; ctx.strokeRect(ux, uy, 70, 56);
      ctx.fillStyle = '#2b3436'; ctx.beginPath(); ctx.arc(ux + 35, uy + 28, 19, 0, 7); ctx.fill();
      ctx.strokeStyle = '#8a9a9c'; ctx.lineWidth = 3;
      for (let k = 0; k < 3; k++) { const a = k * 2.09 + (performance.now() / 300); ctx.beginPath(); ctx.moveTo(ux + 35, uy + 28); ctx.lineTo(ux + 35 + Math.cos(a) * 16, uy + 28 + Math.sin(a) * 16); ctx.stroke(); }
    }
    const vents = kind === 'lab' ? [[rx1 - 60, ry1 - 60], [rx1 - 110, ry1 - 60], [rx0 + 330, ry1 - 80]] : [[rx0 + 30, ry1 - 30]];
    for (const [vx, vy] of vents) { ctx.fillStyle = '#7d8c8e'; ctx.beginPath(); ctx.arc(vx, vy, 13, 0, 7); ctx.fill(); ctx.fillStyle = '#3a4648'; ctx.beginPath(); ctx.arc(vx, vy, 7, 0, 7); ctx.fill(); }
    ctx.restore();
  }

  // ------------------------------------------------------------------ objets triés en profondeur
  collect(list, view, snap, now, localInside) {
    const m = this.m;
    const inView = (x, y, pad = 300) => x > view[0] - pad && x < view[2] + pad && y > view[1] - pad && y < view[3] + pad;
    const stoneFace = [this.P.stone || '#888', 'rgba(0,0,0,.38)'];
    const stoneTop = [this.P.stone || '#aaa', 'rgba(255,255,255,.12)'];
    for (const b of this.wallBoxes) if (inView(b.x, b.y)) list.push({ y: b.y, f: () => this.drawBox(b, stoneFace, stoneTop, 'rgba(0,0,0,.35)') });
    const veil = this.G.decoVeil || 'rgba(0,0,0,0)';
    const rockFace = [this.P.cliff || '#7a6550', 'rgba(20,10,0,.3)', veil], rockTop = [this.P.cliff || '#8a7560', 'rgba(110,140,60,.35)', veil];
    for (const b of this.ridgeBoxes) if (inView(b.x, b.y)) list.push({ y: b.y, f: () => this.drawBox(b, rockFace, rockTop, 'rgba(30,20,10,.5)') });
    for (const q of this.plateaus) if (q.kind === 'watch' && inView(q.c[0], q.c[1], 200)) this.railItems(q, list);
    if (this.G.IMG.deco_sandwall) { // murets de sacs de sable (image d'un pan de mur)
      for (const s of this.sandWalls) if (inView(s.x, s.y, 120)) list.push({ y: s.y, f: () => this.G.drawSprite(s.side ? 'deco_sandwall_side' : 'deco_sandwall', s.x, s.y + 6, s.w, { flip: s.fl }) });
    } else for (const s of this.sandBoxes) if (inView(s.b.x, s.b.y, 100)) list.push({ y: s.b.y + (s.top ? 0.3 : 0), f: () => this.drawBox(s.b, SAND_FACE[s.v], SAND_TOP[s.v], 'rgba(70,50,20,.55)') });
    // portes
    m.gates.forEach((g, i) => {
      if (!inView(g.x, g.y, 400)) return;
      const hp = snap.gates[i], open = snap.gopen ? snap.gopen[i] : 0;
      const sh = this.gateShake[i] > now ? (Math.random() - 0.5) * 6 : 0;
      const [p1x, p1y] = g.p1, [p2x, p2y] = g.p2;
      const L = Math.hypot(p2x - p1x, p2y - p1y), tx = (p2x - p1x) / L, ty = (p2y - p1y) / L;
      const leaf = L / 2 - PILLAR_R + 4, vis = leaf * (1 - open);
      list.push({ y: g.y, f: () => {
        if (hp > 0) {
          if (vis > 4) {
            const a1 = [p1x + tx * (PILLAR_R - 6) + sh, p1y + ty * (PILLAR_R - 6)];
            const a2 = [p2x - tx * (PILLAR_R - 6) + sh, p2y - ty * (PILLAR_R - 6)];
            const face = ['#6f7a83', 'rgba(0,0,0,.15)'], top = [this.P.hazard, 'rgba(0,0,0,.05)'];
            this.drawBox(this.box(a1[0], a1[1], a1[0] + tx * vis, a1[1] + ty * vis, 13, 62), face, top, '#222');
            this.drawBox(this.box(a2[0] - tx * vis, a2[1] - ty * vis, a2[0], a2[1], 13, 62), face, top, '#222');
          }
        } else {
          const { ctx } = this.G;
          for (let k = 0; k < 7; k++) {
            const t = (k + 0.5) / 7, x = p1x + (p2x - p1x) * t + Math.sin(k * 7.3) * 18, y = p1y + (p2y - p1y) * t + Math.cos(k * 5.1) * 12;
            ctx.fillStyle = k % 2 ? '#4a4f55' : '#6f6a3a'; ctx.beginPath(); ctx.ellipse(x, y, 14 + (k % 3) * 4, 8, k, 0, 7); ctx.fill();
          }
        }
      } });
      for (const [px, py] of [g.p1, g.p2]) {
        list.push({ y: py + 2, f: () => {
          this.G.shadow(px, py + 4, 36);
          this.G.drawSprite('gate_pillar', px + sh, py + 26, 64, { fallback: '#777' });
          const ok = hp > 0, lamp = !ok ? '#555' : open > 0.5 ? '#5dff6e' : '#ff4040';
          const ctx = this.G.ctx;
          if (ok) { ctx.globalAlpha = 0.35; ctx.fillStyle = lamp; ctx.beginPath(); ctx.arc(px + sh, py - 95, 14, 0, 7); ctx.fill(); ctx.globalAlpha = 1; }
          ctx.fillStyle = lamp; ctx.beginPath(); ctx.arc(px + sh, py - 95, 7, 0, 7); ctx.fill();
        } });
      }
      list.push({ y: g.y + 1, f: () => this.G.hpBar(g.x, g.y - 150, 110, hp / ((snap.gmax && snap.gmax[i]) || 1500), '#ffb347', 7) });
    });
    // bâtiment du labo
    const [x0, y0, x1, y1] = m.labRect;
    const showInterior = true; // labo toujours vu de l'intérieur (toit retiré)
    // vu de l'intérieur, le mur sud (façade) devient semi-transparent pour ne pas cacher les joueurs
    this.southFade = (this.southFade ?? 1) + ((localInside ? 0.4 : 1) - (this.southFade ?? 1)) * 0.2;
    // boutique : dessinée indépendamment du labo (elle en est éloignée)
    if (m.shopRect && inView((m.shopRect[0] + m.shopRect[2]) / 2, (m.shopRect[1] + m.shopRect[3]) / 2, 600)) {
      const lp = this.localPos, inShop = lp && this.insideShop(lp.x, lp.y);
      this.shopFade = (this.shopFade ?? 1) + ((inShop ? 0.4 : 1) - (this.shopFade ?? 1)) * 0.2;
      for (const pc of this.shopPieces) list.push({ y: pc.b.y, f: () => this.drawShopPiece(pc) });
      this.shopRoof = (this.shopRoof ?? 1) + ((inShop ? 0 : 1) - (this.shopRoof ?? 1)) * 0.15;
      const sr = m.shopRect;
      list.push({ y: sr[3] + 1, f: () => this.drawRoof(sr, 70, this.shopRoof, 'shop') });
      list.push({ y: m.shopRect[3] + 15, f: () => this.drawShopDoorSign() });
      for (const [k, x, y, w] of m.shopInterior) list.push({ y, f: () => this.G.drawSprite(k, x, y + 14, w, { fallback: '#8a7', filter: this.G.decoFilter }) });
      const [vx, vy] = m.vendor;
      list.push({ y: vy, f: () => {
        const im = this.G.IMG.class_engineer;
        if (im) { const H = 100 * (m.charScale || 0.72), w = im.width * H / im.height; this.G.drawSprite('class_engineer', vx, vy + 8, w, { flip: true, filter: 'hue-rotate(120deg) saturate(.8)' }); }
        this.G.label('Marchand Gérard', vx, vy - 74, '#ffe9a8', 13);
        const near = lp && inShop && Math.hypot(lp.x - vx, lp.y - vy) < m.vendorR;
        if (near) this.G.label('[E] Acheter des améliorations', vx, vy - 92 - Math.abs(Math.sin(now / 300)) * 3, '#7dff8a', 15);
      } });
    }
    if (inView((x0 + x1) / 2, (y0 + y1) / 2, 600)) {
      const white = ['#e9f1f2', 'rgba(0,40,40,.18)'], teal = ['#3fb3a8'];
      for (const pc of this.labPieces) list.push({ y: pc.b.y, f: () => this.drawLabPiece(pc) });
      this.labRoof = (this.labRoof ?? 1) + ((localInside ? 0 : 1) - (this.labRoof ?? 1)) * 0.15;
      list.push({ y: y1 + 1, f: () => this.drawRoof(m.labRect, LABWALL_H, this.labRoof, 'lab') });
      if (m.office) { const orc = m.office.rect; list.push({ y: orc[3] + 1, f: () => this.drawRoof([orc[0], orc[1], orc[2] - 14, orc[3]], 74, this.labRoof, 'office') }); }
      const ppos = snap.p.map((q) => [q[1], q[2]]);
      list.push({ y: y1 + 15, f: () => this.drawLabDoor(now, ppos) });
      if (showInterior) for (const [k, x, y, w] of m.interior) list.push({ y, f: () => { this.G.shadow(x, y + 6, w * 0.4, 12); this.G.drawSprite(k, x, y + 14, w, { fallback: '#8a7', filter: this.G.decoFilter }); } });
      const chefFrame = IMGOK(this.G.IMG, 'chef_olivier_stir') && Math.floor(now / 600) % 2 ? 'chef_olivier_stir' : 'chef_olivier';
      if (showInterior) list.push({ y: m.chef[1], f: () => {
        // même hauteur que les personnages des joueurs (+10 % pour la toque)
        const cim = this.G.IMG[chefFrame], CH = 100 * (m.charScale || 0.72) * 1.1;
        if (cim) this.G.drawSprite(chefFrame, m.chef[0], m.chef[1] + 4, cim.width * CH / cim.height);
        // vapeur
        const ctx = this.G.ctx;
        for (let i = 0; i < 3; i++) {
          const t = ((now / 1400 + i / 3) % 1);
          ctx.fillStyle = `rgba(255,255,255,${0.35 * (1 - t)})`;
          ctx.beginPath(); ctx.arc(m.chef[0] + 18 + Math.sin(t * 6 + i) * 5, m.chef[1] - 26 - t * 40, 4 + t * 7, 0, 7); ctx.fill();
        }
        this.G.label('Chef Olivier', m.chef[0], m.chef[1] - 92, '#ffd34d', 13);
        // bulle de dialogue
        if (this.chefSay && now < this.chefSay.until) {
          const txt = this.chefSay.text, a = Math.min(1, (this.chefSay.until - now) / 400);
          ctx.save(); ctx.globalAlpha = a; ctx.font = '600 15px Fredoka, sans-serif';
          const words = txt.split(' '), lines = []; let cur = '';
          for (const w of words) { const t = cur ? cur + ' ' + w : w; if (ctx.measureText(t).width > 260) { lines.push(cur); cur = w; } else cur = t; }
          lines.push(cur);
          const bw = Math.max(...lines.map((l) => ctx.measureText(l).width)) + 24, bh = lines.length * 19 + 16;
          const bx = m.chef[0] - bw / 2 + 40, by = m.chef[1] - 112 - bh;
          ctx.fillStyle = '#fffdf3'; ctx.strokeStyle = '#3d2a17'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.roundRect ? ctx.roundRect(bx, by, bw, bh, 12) : ctx.rect(bx, by, bw, bh); ctx.fill(); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(m.chef[0] + 10, by + bh - 2); ctx.lineTo(m.chef[0] + 4, by + bh + 16); ctx.lineTo(m.chef[0] + 28, by + bh - 2); ctx.closePath(); ctx.fill(); ctx.stroke();
          ctx.fillStyle = '#2b1d10'; ctx.textAlign = 'left';
          lines.forEach((l, i) => ctx.fillText(l, bx + 12, by + 24 + i * 19));
          ctx.restore();
        }
      } });
      // enseigne + vie du labo au-dessus du mur nord
      list.push({ y: y0 - 1, f: () => {
        this.G.hpBar((x0 + x1) / 2, y0 - LABWALL_H - 26, 260, snap.lab / snap.labMax, '#7dff8a', 10);
      } });
    }
  }
}
function IMGOK(IMG, n) { return !!IMG[n]; }
