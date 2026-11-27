// Brouillard de guerre : vision en cône (vers la visée) + petit cercle autour de soi, bloquée par
// la muraille, les murs du labo, les portes fermées et (vu d'en bas) les falaises. Vision partagée entre alliés.
// Optimisations : polygones mis en cache tant que l'observateur ne bouge pas, voile calculé en basse
// résolution puis agrandi (bords doux sans filtre de flou).
let RAYS = 150;
let FOG_SCALE = 0.25; // résolution du voile par rapport à l'écran (en pixels CSS)
export function setFogQuality(q) {
  const lo = q === 'basse' || q === 'minimale';
  RAYS = q === 'minimale' ? 64 : q === 'basse' ? 90 : q === 'moyenne' ? 120 : 150;
  FOG_SCALE = q === 'minimale' ? 0.14 : q === 'basse' ? 0.17 : q === 'moyenne' ? 0.21 : 0.25;
  SOFT_PASSES = q === 'minimale' ? [[1, 0.5], [0.88, 1]] : lo ? [[1, 0.35], [0.94, 0.35], [0.86, 1]] : [[1, 0.2], [0.96, 0.22], [0.92, 0.28], [0.87, 1]];
  MIST = !lo;
}
let MIST = true;
// brume : nappes de bruit doux qui dérivent lentement dans les zones non vues
function mistTexture() {
  const N = 256, c = document.createElement('canvas'); c.width = c.height = N;
  const g = c.getContext('2d');
  let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  for (let i = 0; i < 60; i++) {
    const x = rnd() * N, y = rnd() * N, r = 20 + rnd() * 60, a = 0.05 + rnd() * 0.12;
    for (const [dx, dy] of [[0, 0], [N, 0], [-N, 0], [0, N], [0, -N], [N, N], [-N, -N], [N, -N], [-N, N]]) { // motif raccordable
      const gr = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, r); gr.addColorStop(0, `rgba(120,140,165,${a})`); gr.addColorStop(1, 'rgba(120,140,165,0)');
      g.fillStyle = gr; g.fillRect(x + dx - r, y + dy - r, r * 2, r * 2);
    }
  }
  return c;
}
let SOFT_PASSES = [[1, 0.2], [0.96, 0.22], [0.92, 0.28], [0.87, 1]]; // bord du champ de vision adouci (passes successives)
export const HIGH_BONUS = 1.4; // portée de vue en hauteur
export const CONE_RANGE = 980, NEAR_RANGE = 150, CONE_HALF = (58 * Math.PI) / 180;

export class Fog {
  constructor(map) {
    this.canvas = document.createElement('canvas');
    this.c = this.canvas.getContext('2d');
    const mk = (a) => ({ ax: a[0], ay: a[1], bx: a[2], by: a[3], x0: Math.min(a[0], a[2]), x1: Math.max(a[0], a[2]), y0: Math.min(a[1], a[3]), y1: Math.max(a[1], a[3]) });
    this.walls = map.wallSegs.map(mk).concat((map.labWallSegs || map.labSegs.slice(0, 5)).map((s) => ({ ...mk(s), room: map.labRect })),
      (map.shopSegs || []).slice(0, 5).map((s) => ({ ...mk(s), room: map.shopRect })),
      ((map.office && map.office.segs) || []).map((s) => ({ ...mk(s), room: map.office.rect })));
    this.ridges = (map.ridgeSegs || []).map(mk);
    // bâtiments : à l'intérieur, on voit toute la pièce, sans tenir compte du cône de vision
    this.rooms = [map.labRect, map.shopRect, map.office && map.office.rect].filter(Boolean);
    this.cliffs = [];
    for (const q of map.plateaus) {
      if (q.kind === 'watch') continue;
      const n = q.poly.length;
      for (let k = 0; k < n; k++) {
        if (k === q.ramp || k === (q.ramp + 1) % n) continue;
        this.cliffs.push(mk([...q.poly[k], ...q.poly[(k + 1) % n]]));
      }
    }
    this.gates = map.gates.map((g) => mk([...g.p1, ...g.p2]));
    this.visionMul = 1; // amélioration « Longue-vue »
    this.polys = [];
    this.cache = new Map();
    // directions des rayons précalculées
    this.dirs = [];
    this.cache = new Map();
    this.buildDirs();
  }

  buildDirs() {
    const mk = (n) => { const d = []; for (let i = 0; i < n; i++) { const a = (i / n) * Math.PI * 2; d.push([a, Math.cos(a), Math.sin(a)]); } return d; };
    this.nRays = RAYS; this.dirs = mk(RAYS);
    this.dirsSmall = mk(Math.round(RAYS * 0.45)); // observateurs à rayon fixe (soldats, installations) : moins de rayons suffisent
    this.cache.clear();
  }

  occluders(vx, vy, high, gateKey, rad, mul = 1) {
    const R = (rad ? rad * (high ? 1.6 : 1) : CONE_RANGE * HIGH_BONUS * this.visionMul * mul) + 40;
    const out = [];
    const near = (s) => !(s.x1 < vx - R || s.x0 > vx + R || s.y1 < vy - R || s.y0 > vy + R);
    // en hauteur (tour de guet, falaise) on voit par-dessus les murs, les portes et les falaises ; les crêtes bloquent toujours
    for (const s of this.ridges) if (near(s)) out.push(s);
    if (!high) {
      for (const s of this.walls) if (near(s)) out.push(s);
      for (const s of this.cliffs) if (near(s)) out.push(s);
      this.gates.forEach((g, i) => { if (gateKey[i] === '1' && near(g)) out.push(g); });
    }
    return out;
  }

  polygon(vx, vy, aim, cone, high, gateKey, rad = 0, mul = 1) {
    const segs = this.occluders(vx, vy, high, gateKey, rad, mul);
    const inRoom = (r) => vx > r[0] && vx < r[2] && vy > r[1] && vy < r[3];
    const room = rad ? null : this.rooms.find(inRoom);
    // portée qui atteint tous les murs de la pièce (au-delà, les murs arrêtent les rayons ; par la porte on voit un peu dehors)
    const roomR = room ? Math.max(...[[room[0], room[1]], [room[2], room[1]], [room[0], room[3]], [room[2], room[3]]].map(([x, y]) => Math.hypot(x - vx, y - vy))) + 30 : 0;
    if (room) cone = false;
    if (this.nRays !== RAYS) this.buildDirs();
    const dirs = rad && !cone ? this.dirsSmall : this.dirs, NR_ = dirs.length;
    const pts = new Float32Array(NR_ * 2);
    let minx = vx, maxx = vx, miny = vy, maxy = vy;
    for (let i = 0; i < NR_; i++) {
      const [a, dx, dy] = dirs[i];
      const hb = (high ? HIGH_BONUS : 1) * this.visionMul * mul, CR = CONE_RANGE * hb, NR = rad || NEAR_RANGE * (high ? 1.6 : 1);
      let range = roomR || NR;
      if (cone) {
        const d = Math.abs(((a - aim + Math.PI * 3) % (Math.PI * 2)) - Math.PI);
        if (d < CONE_HALF) range = CR;
        else if (d < CONE_HALF + 0.25) range = NR + (CR - NR) * (1 - (d - CONE_HALF) / 0.25);
      }
      let t = range, hit = false, hitSeg = null;
      for (let k = 0; k < segs.length; k++) {
        const s = segs[k];
        const ex = s.bx - s.ax, ey = s.by - s.ay;
        const den = dx * ey - dy * ex;
        if (den > -1e-9 && den < 1e-9) continue;
        const qx = s.ax - vx, qy = s.ay - vy;
        const tt = (qx * ey - qy * ex) / den;
        if (tt <= 0 || tt >= t) continue;
        const u = (qx * dy - qy * dx) / den;
        if (u >= 0 && u <= 1) { t = tt; hit = true; hitSeg = s; }
      }
      // on éclaire un peu au-delà de l'impact pour voir le mur lui-même (plus vers le haut : les murs sont dessinés en hauteur)
      // vu de l'intérieur du labo : on éclaire tout juste l'épaisseur du mur (rien de l'extérieur)
      if (hit) t = Math.min(range, hitSeg.room && inRoom(hitSeg.room) ? t + 12 + 80 * Math.max(0, -dy) : t + 26 + 64 * Math.max(0, -dy));
      const px = vx + dx * t, py = vy + dy * t;
      pts[i * 2] = px; pts[i * 2 + 1] = py;
      if (px < minx) minx = px; if (px > maxx) maxx = px; if (py < miny) miny = py; if (py > maxy) maxy = py;
    }
    return { pts, bb: [minx, miny, maxx, maxy], roomR };
  }

  // viewers : [{id, x, y, aim, cone, high}]
  update(viewers, snap) {
    const gopen = snap.gopen || [0, 0, 0], ghp = snap.gates;
    const gateKey = ghp.map((h, i) => (h > 0 && gopen[i] < 0.5 ? '1' : '0')).join('');
    const seen = new Set();
    this.polys = viewers.map((v) => {
      seen.add(v.id);
      // le polygone n'est recalculé que si l'observateur a bougé / tourné, ou si une porte a changé d'état
      const q = v.rad ? 10 : 3; // les soldats (rayon fixe, bords flous) n'ont pas besoin d'un recalcul à chaque pixel
      const key = `${Math.round(v.x / q)},${Math.round(v.y / q)},${v.cone ? Math.round(v.aim / 0.03) : 'n'},${v.high ? 1 : 0},${gateKey},${this.visionMul},${v.rad || 0},${v.mul || 1}`;
      let c = this.cache.get(v.id);
      if (!c || c.key !== key) { c = { key, ...this.polygon(v.x, v.y, v.aim, v.cone, v.high, gateKey, v.rad || 0, v.mul || 1) }; this.cache.set(v.id, c); }
      return { v, pts: c.pts, bb: c.bb, roomR: c.roomR };
    });
    for (const id of this.cache.keys()) if (!seen.has(id)) this.cache.delete(id);
  }

  visible(x, y) {
    if (this.off) return true; // cheat : brouillard désactivé
    for (const { pts, bb } of this.polys) {
      if (x < bb[0] || x > bb[2] || y < bb[1] || y > bb[3]) continue;
      let inside = false;
      const n = pts.length;
      for (let i = 0, j = n - 2; i < n; j = i, i += 2) {
        const xi = pts[i], yi = pts[i + 1], xj = pts[j], yj = pts[j + 1];
        if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
      }
      if (inside) return true;
    }
    return false;
  }

  // dessine le voile sur le canvas principal. vw/vh : taille écran en pixels CSS
  draw(ctx, vw, vh, zoom, camX, camY, shakeX, shakeY, tilt = 1, now = 0) {
    if (this.off) return;
    const c = this.c;
    const W = Math.ceil(vw * FOG_SCALE), H = Math.ceil(vh * FOG_SCALE);
    if (this.canvas.width !== W || this.canvas.height !== H) { this.canvas.width = W; this.canvas.height = H; }
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = 'source-over';
    c.clearRect(0, 0, W, H);
    c.fillStyle = 'rgb(4,7,12)'; // brouillard totalement opaque
    c.fillRect(0, 0, W, H);
    c.globalCompositeOperation = 'destination-out';
    const k = FOG_SCALE * zoom;
    c.setTransform(k, 0, 0, k * tilt, FOG_SCALE * (vw / 2 + shakeX) - camX * k, FOG_SCALE * (vh / 2 + shakeY) - camY * k * tilt);
    // partie du monde à l'écran : les polygones hors champ ne sont pas dessinés
    const hw = vw / 2 / zoom + 40, hh = vh / 2 / zoom / tilt + 40;
    for (const { v, pts, bb, roomR } of this.polys) {
      if (bb[2] < camX - hw || bb[0] > camX + hw || bb[3] < camY - hh || bb[1] > camY + hh) continue;
      const vr = Math.max(roomR ? roomR * 2 : 0, v.rad ? v.rad * 1.15 : CONE_RANGE * (v.high ? HIGH_BONUS : 1) * this.visionMul * (v.mul || 1));
      const g = c.createRadialGradient(v.x, v.y, 0, v.x, v.y, vr);
      g.addColorStop(0, 'rgba(0,0,0,1)'); g.addColorStop(0.55, 'rgba(0,0,0,1)'); g.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = g;
      // dégradé sur les bords : passages successifs de plus en plus resserrés autour de l'observateur
      for (const [sc, al] of SOFT_PASSES) {
        c.globalAlpha = al;
        c.beginPath();
        c.moveTo(v.x + (pts[0] - v.x) * sc, v.y + (pts[1] - v.y) * sc);
        for (let i = 2; i < pts.length; i += 2) c.lineTo(v.x + (pts[i] - v.x) * sc, v.y + (pts[i + 1] - v.y) * sc);
        c.closePath();
        c.fill();
      }
      c.globalAlpha = 1;
    }
    if (MIST) { // brume qui dérive, posée seulement sur le voile (source-atop)
      if (!this.mistPat) { this.mistPat = c.createPattern(mistTexture(), 'repeat'); }
      c.globalCompositeOperation = 'source-atop';
      for (const [sp, sc, al] of [[0.012, 5, 1], [-0.007, 3.2, 0.7]]) {
        const ox = (now * sp) % (256 * sc), oy = (now * sp * 0.4) % (256 * sc);
        this.mistPat.setTransform(new DOMMatrix().translate(ox, oy).scale(sc));
        c.globalAlpha = al; c.fillStyle = this.mistPat; c.fillRect(camX - hw, camY - hh, hw * 2, hh * 2);
      }
      c.globalAlpha = 1;
    }
    c.globalCompositeOperation = 'source-over';
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(this.canvas, 0, 0, ctx.canvas.width, ctx.canvas.height);
    ctx.restore();
  }
}
