// Sprites procéduraux (style cartoon, contours sombres) : remplacent les assets manquants
// tant que Gemini ne les a pas générés, + petites touffes/cailloux semés au sol.
const OUT = '#1d2a12';

function mk(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const g = c.getContext('2d');
  g.lineJoin = 'round'; g.lineCap = 'round';
  draw(g, w, h);
  return c;
}
function rnd(seed) { let s = seed; return () => ((s = (s * 16807) % 2147483647) / 2147483647); }
function blob(g, x, y, r, fill, stroke = OUT, lw = 2.5) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = fill; g.fill(); g.lineWidth = lw; g.strokeStyle = stroke; g.stroke(); }

const MAKERS = {
  deco_tallgrass: () => mk(80, 70, (g) => {
    const R = rnd(7);
    for (let i = 0; i < 16; i++) {
      const bx = 40 + (R() - 0.5) * 26, tx = 40 + (R() - 0.5) * 70, ty = 4 + R() * 26;
      g.beginPath(); g.moveTo(bx - 3, 68); g.quadraticCurveTo(bx, 40, tx, ty); g.quadraticCurveTo(bx + 2, 42, bx + 3, 68); g.closePath();
      g.fillStyle = i % 3 ? '#5fae3c' : '#3f8a2a'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1.5; g.stroke();
      if (i % 5 === 0) blob(g, tx, ty, 3.5, '#e6d58a', OUT, 1.2);
    }
  }),
  deco_fern: () => mk(90, 70, (g) => {
    for (let f = 0; f < 7; f++) {
      const a = -Math.PI / 2 + (f - 3) * 0.42, L = 34 + (f % 2) * 8;
      const ex = 45 + Math.cos(a) * L, ey = 64 + Math.sin(a) * L;
      g.strokeStyle = OUT; g.lineWidth = 3; g.beginPath(); g.moveTo(45, 66); g.quadraticCurveTo(45 + Math.cos(a) * L * 0.5, 64 + Math.sin(a) * L * 0.4, ex, ey); g.stroke();
      g.strokeStyle = '#4d9a35'; g.lineWidth = 1.6; g.stroke();
      for (let k = 2; k < 9; k++) {
        const t = k / 9, px = 45 + (ex - 45) * t, py = 66 + (ey - 66) * t, s = 7 * (1 - t) + 2;
        for (const side of [-1, 1]) {
          g.beginPath(); g.ellipse(px + Math.cos(a + side * 1.3) * s * 0.6, py + Math.sin(a + side * 1.3) * s * 0.6, s * 0.75, s * 0.35, a + side * 1.0, 0, 7);
          g.fillStyle = k % 2 ? '#5cb83f' : '#46a032'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1; g.stroke();
        }
      }
    }
  }),
  deco_pine: () => mk(190, 190, (g) => {
    const layers = [[88, '#1f5a2e', 14], [66, '#2a7038', 12], [44, '#378646', 10], [22, '#4a9d55', 8]];
    for (const [r, col, n] of layers) {
      g.beginPath();
      for (let i = 0; i <= n * 2; i++) { const a = (i / (n * 2)) * Math.PI * 2, rr = i % 2 ? r * 0.72 : r; g.lineTo(95 + Math.cos(a) * rr, 95 + Math.sin(a) * rr); }
      g.closePath(); g.fillStyle = col; g.fill(); g.strokeStyle = OUT; g.lineWidth = 2.5; g.stroke();
    }
    blob(g, 95, 95, 5, '#6b4a2a', OUT, 1.5);
  }),
  deco_berrybush: () => mk(100, 80, (g) => {
    const pts = [[30, 50, 24], [55, 40, 28], [75, 52, 22], [50, 58, 24]];
    for (const [x, y, r] of pts) blob(g, x, y, r, '#3e8f37');
    for (const [x, y, r] of pts) { g.beginPath(); g.arc(x - r * 0.3, y - r * 0.3, r * 0.5, 0, 7); g.fillStyle = 'rgba(140,220,110,.35)'; g.fill(); }
    const R = rnd(3);
    for (let i = 0; i < 14; i++) blob(g, 20 + R() * 62, 26 + R() * 40, 3.6, i % 3 ? '#d6283c' : '#3d5bd6', OUT, 1);
  }),
  deco_pebbles: () => mk(70, 44, (g) => {
    const R = rnd(11);
    for (let i = 0; i < 8; i++) {
      const x = 10 + R() * 50, y = 10 + R() * 26, rx = 4 + R() * 7, ry = rx * 0.7;
      g.beginPath(); g.ellipse(x, y, rx, ry, R() * 3, 0, 7); g.fillStyle = ['#9b9a92', '#c2b8a0', '#7d7f80'][i % 3]; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1.3; g.stroke();
      g.beginPath(); g.ellipse(x - rx * 0.3, y - ry * 0.3, rx * 0.35, ry * 0.3, 0, 0, 7); g.fillStyle = 'rgba(255,255,255,.35)'; g.fill();
    }
  }),
  deco_lilypad: () => mk(90, 70, (g) => {
    for (const [x, y, r, a] of [[30, 38, 20, 0.6], [60, 30, 16, 2.4], [55, 52, 14, 4.2]]) {
      g.beginPath(); g.moveTo(x, y); g.arc(x, y, r, a + 0.35, a + Math.PI * 2 - 0.05); g.closePath();
      g.fillStyle = '#3f9a3c'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 2; g.stroke();
      g.strokeStyle = 'rgba(20,70,20,.6)'; g.lineWidth = 1; for (let k = 0; k < 5; k++) { g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a + 1 + k) * r * 0.8, y + Math.sin(a + 1 + k) * r * 0.8); g.stroke(); }
    }
    for (let k = 0; k < 8; k++) { const a = (k / 8) * Math.PI * 2; g.beginPath(); g.ellipse(30 + Math.cos(a) * 6, 36 + Math.sin(a) * 6, 6, 3, a, 0, 7); g.fillStyle = '#ffffff'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1; g.stroke(); }
    blob(g, 30, 36, 3.5, '#ffd34d', OUT, 1);
  }),
  deco_coral: () => mk(90, 60, (g) => {
    const branch = (x, y, a, l, d) => {
      if (d === 0 || l < 4) return;
      const ex = x + Math.cos(a) * l, ey = y + Math.sin(a) * l;
      g.strokeStyle = OUT; g.lineWidth = 6 * (d / 4) + 2; g.beginPath(); g.moveTo(x, y); g.lineTo(ex, ey); g.stroke();
      g.strokeStyle = '#ff8a3d'; g.lineWidth = 6 * (d / 4); g.stroke();
      branch(ex, ey, a - 0.5, l * 0.7, d - 1); branch(ex, ey, a + 0.45, l * 0.7, d - 1);
    };
    branch(32, 56, -Math.PI / 2, 18, 4);
    for (const [x, y] of [[62, 44], [76, 52]]) {
      g.beginPath(); g.moveTo(x, y + 6); for (let k = 0; k <= 6; k++) { const a = Math.PI + (k / 6) * Math.PI; g.lineTo(x + Math.cos(a) * 11, y + 4 + Math.sin(a) * 11); } g.closePath();
      g.fillStyle = '#fff4e6'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1.5; g.stroke();
      for (let k = 1; k < 6; k++) { const a = Math.PI + (k / 6) * Math.PI; g.beginPath(); g.moveTo(x, y + 6); g.lineTo(x + Math.cos(a) * 10, y + 4 + Math.sin(a) * 10); g.stroke(); }
    }
  }),
  deco_driftwood: () => mk(120, 50, (g) => {
    g.beginPath(); g.moveTo(8, 30); g.quadraticCurveTo(40, 14, 70, 22); g.quadraticCurveTo(100, 26, 114, 18); g.lineTo(116, 28); g.quadraticCurveTo(98, 38, 70, 34); g.quadraticCurveTo(40, 32, 10, 40); g.closePath();
    g.fillStyle = '#c9bca4'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 2.5; g.stroke();
    g.strokeStyle = 'rgba(90,70,50,.5)'; g.lineWidth = 1.2; for (let k = 0; k < 4; k++) { g.beginPath(); g.moveTo(20 + k * 20, 30); g.quadraticCurveTo(40 + k * 20, 25, 60 + k * 15, 28); g.stroke(); }
    g.beginPath(); g.moveTo(70, 22); g.lineTo(80, 6); g.lineWidth = 4; g.strokeStyle = OUT; g.stroke(); g.lineWidth = 2; g.strokeStyle = '#c9bca4'; g.stroke();
  }),
  deco_leaves: () => mk(90, 60, (g) => {
    const R = rnd(5);
    for (let i = 0; i < 18; i++) {
      const x = 12 + R() * 66, y = 10 + R() * 40, a = R() * 6;
      g.beginPath(); g.ellipse(x, y, 7, 3.5, a, 0, 7); g.fillStyle = ['#e88a2a', '#f2c230', '#c9472b', '#a8b83a'][i % 4]; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1; g.stroke();
    }
  }),
  deco_clover: () => mk(80, 50, (g) => {
    const R = rnd(9);
    for (let i = 0; i < 16; i++) {
      const x = 10 + R() * 60, y = 8 + R() * 34;
      for (let k = 0; k < 3; k++) { const a = (k / 3) * Math.PI * 2 + i; blob(g, x + Math.cos(a) * 3.2, y + Math.sin(a) * 3.2, 3.2, '#4fa83a', OUT, 0.8); }
      if (i % 4 === 0) blob(g, x, y - 5, 2.5, '#ffffff', OUT, 0.8);
    }
  }),
  deco_bench: () => mk(110, 70, (g) => {
    g.fillStyle = '#444'; for (const x of [16, 90]) { g.fillRect(x, 30, 5, 36); g.strokeStyle = OUT; g.lineWidth = 1.5; g.strokeRect(x, 30, 5, 36); }
    for (let k = 0; k < 3; k++) { g.fillStyle = k % 2 ? '#a8713e' : '#bb8248'; g.fillRect(8, 36 + k * 7, 94, 6); g.strokeStyle = OUT; g.lineWidth = 1.5; g.strokeRect(8, 36 + k * 7, 94, 6); }
    for (let k = 0; k < 2; k++) { g.fillStyle = '#bb8248'; g.fillRect(8, 8 + k * 9, 94, 7); g.strokeRect(8, 8 + k * 9, 94, 7); }
    g.fillStyle = '#444'; for (const x of [16, 90]) { g.fillRect(x, 8, 5, 30); g.strokeRect(x, 8, 5, 30); }
  }),
  deco_lamp: () => mk(44, 120, (g) => {
    g.fillStyle = '#4b5560'; g.fillRect(19, 24, 6, 90); g.strokeStyle = OUT; g.lineWidth = 2; g.strokeRect(19, 24, 6, 90);
    g.fillStyle = '#3a424a'; g.fillRect(12, 108, 20, 8); g.strokeRect(12, 108, 20, 8);
    const gr = g.createRadialGradient(22, 18, 2, 22, 18, 20); gr.addColorStop(0, '#fffbe0'); gr.addColorStop(1, 'rgba(255,240,180,0)');
    g.fillStyle = gr; g.beginPath(); g.arc(22, 18, 20, 0, 7); g.fill();
    blob(g, 22, 18, 10, '#fff7cf', OUT, 2);
  }),
  deco_planter: () => mk(110, 80, (g) => {
    g.fillStyle = '#9ea3a6'; g.fillRect(8, 44, 94, 30); g.strokeStyle = OUT; g.lineWidth = 2; g.strokeRect(8, 44, 94, 30);
    g.fillStyle = '#c5c9cc'; g.fillRect(8, 36, 94, 10); g.strokeRect(8, 36, 94, 10);
    for (const [x, y, r] of [[26, 32, 16], [50, 26, 18], [76, 30, 17], [92, 36, 10]]) blob(g, x, y, r, '#4a9d3c');
    const R = rnd(2); for (let i = 0; i < 9; i++) blob(g, 16 + R() * 80, 16 + R() * 22, 3.2, '#ffd34d', OUT, 1);
  }),
  deco_butterfly: () => mk(40, 30, (g) => {
    for (const s of [-1, 1]) {
      g.beginPath(); g.ellipse(20 + s * 9, 11, 9, 8, s * 0.4, 0, 7); g.fillStyle = '#ff9a2e'; g.fill(); g.strokeStyle = OUT; g.lineWidth = 1.5; g.stroke();
      g.beginPath(); g.ellipse(20 + s * 7, 21, 6, 5, -s * 0.4, 0, 7); g.fillStyle = '#ffb85c'; g.fill(); g.stroke();
      blob(g, 20 + s * 11, 9, 2, '#222', OUT, 0.5);
    }
    g.fillStyle = '#222'; g.fillRect(19, 6, 2, 18);
  }),
};

export function fillMissingSprites(IMG) {
  for (const [name, f] of Object.entries(MAKERS)) if (!IMG[name]) IMG[name] = f();
}

// --- touffes d'herbe, cailloux et fleurettes semés au sol (très nombreux, peu coûteux)
export function makeGroundBits() {
  const tufts = [];
  for (let v = 0; v < 5; v++) {
    tufts.push(mk(30, 24, (g) => {
      const R = rnd(31 + v * 7);
      for (let i = 0; i < 7; i++) {
        const bx = 15 + (R() - 0.5) * 10, tx = 15 + (R() - 0.5) * 26, ty = 2 + R() * 10;
        g.beginPath(); g.moveTo(bx - 1.6, 23); g.quadraticCurveTo(bx, 14, tx, ty); g.quadraticCurveTo(bx + 1, 15, bx + 1.6, 23); g.closePath();
        g.fillStyle = ['#4f9b33', '#66b445', '#3e8a2c', '#7cc455'][(i + v) % 4]; g.fill();
        g.strokeStyle = 'rgba(25,45,15,.7)'; g.lineWidth = 0.8; g.stroke();
      }
      if (v === 3) { blob(g, 10, 6, 2.2, '#fff', OUT, 0.6); blob(g, 21, 9, 2.2, '#ffd34d', OUT, 0.6); }
      if (v === 4) { blob(g, 14, 5, 2.2, '#8fb6ff', OUT, 0.6); }
    }));
  }
  const stones = [];
  for (let v = 0; v < 3; v++) {
    stones.push(mk(18, 12, (g) => {
      g.beginPath(); g.ellipse(9, 6.5, 6 + v, 4 + v * 0.5, v, 0, 7); g.fillStyle = ['#8f8e86', '#b3a990', '#6f7173'][v]; g.fill(); g.strokeStyle = 'rgba(30,30,25,.7)'; g.lineWidth = 1; g.stroke();
      g.beginPath(); g.ellipse(7, 5, 2, 1.4, 0, 0, 7); g.fillStyle = 'rgba(255,255,255,.4)'; g.fill();
    }));
  }
  return { tufts, stones };
}
