// Bionolabs Defense — client
import { Sfx } from './audio.js';
import { World } from './world.js';
import { Fog, setFogQuality, HIGH_BONUS } from './fog.js';
import { Ambient } from './ambient.js';
import { fillMissingSprites } from './proc.js';

const $ = (id) => document.getElementById(id);
const cv = $('game'), mainCtx = cv.getContext('2d');
let ctx = mainCtx; // réassigné temporairement pour dessiner le sol dans des tuiles en cache
// décor plus terne que ce qui compte (joueurs, unités, larves, tours, effets) : même réglage pour le sol et les sprites de décor
// DULL : degré de ternissage du décor (0 = couleurs d'origine, 1 = gris)
const DULL = 0.6;
let DECO_FILTER = '', DECO_VEIL = '', GROUND_FILTER = '';
function dullFilters() {
  const d = Math.max(0, Math.min(1, DULL));
  DECO_FILTER = d ? `saturate(${(1 - d).toFixed(2)}) brightness(${(1 - 0.26 * d).toFixed(3)})` : '';
  GROUND_FILTER = DECO_FILTER; // appliqué une seule fois à chaque tuile de sol mise en cache
  DECO_VEIL = `rgba(120,120,110,${(0.74 * d).toFixed(2)})`; // voile des volumes de décor vectoriels (crêtes, garde-corps)
}
dullFilters();
function dullCanvas(cvs) { // atténue une toile sur place (coût unique, à la création de la tuile)
  if (!GROUND_FILTER) return;
  const g = cvs.getContext('2d');
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'copy'; g.filter = GROUND_FILTER;
  g.drawImage(cvs, 0, 0); g.restore();
}
const mm = $('minimap'), mctx = mm.getContext('2d');

const CLASS_INFO = {
  gunner: { name: 'Gunner', role: 'Dégâts à distance', desc: 'Tir rapide à la pipette-blaster, grenades, rafales et tir perçant. Le meilleur pour nettoyer les vagues et abattre les tours.' },
  tank: { name: 'Rempart', role: 'Défenseur', desc: 'Armure lourde et bouclier. Coups de vapeur en cône, provoque les larves pour protéger l\'équipe, charge et séisme étourdissant.' },
  healer: { name: 'Biomédic', role: 'Soin', desc: 'Le sérum soigne les alliés touchés. Zones de soin, bulles, soin de groupe et ange gardien qui relève les alliés ; ou, côté offensif, poison et adrénaline. La vie est rare : il est précieux !' },
  cryo: { name: 'Cryogéniste', role: 'Contrôle', desc: 'Jet d\'azote qui ralentit, grenade cryogénique qui gèle tout un groupe, murs de glace qui bloquent les larves et blizzard dévastateur.' },
  engineer: { name: 'Ingénieur', role: 'Défense', desc: 'Pose des tourelles automatiques et des mines, répare les portes et le labo. Idéal pour tenir une porte.' },
  bioreactor: { name: 'Bioréacteur', role: 'Défenseur à surchauffe', desc: 'Encaisser et frapper fait monter sa jauge de pression : au-delà de 70 % il frappe plus fort, à 100 % il surchauffe. La Purge libère toute la pression en une onde dévastatrice — à déclencher au bon moment.' },
  pyro: { name: 'Pyrotechnicien', role: 'Explosifs & feu', desc: 'Lance-flammes à réservoir qui embrase le sol touché, cocktails Molotov qui laissent une nappe de feu (même sur le chemin), barils de fluide et feux d\'artifice. Le feu se propage dans l\'herbe… et ne fait pas de différence entre amis et ennemis.' },
  alchemist: { name: 'Alchimiste', role: 'Combos chimiques', desc: 'Lance des fioles rouges, bleues ou vertes (touche F pour changer). Deux couleurs qui se touchent réagissent : vapeur explosive, gel collant, nuage acide… et les trois ensemble, une réaction en chaîne. Son clic droit fait exploser ses flaques.' },
  geneticist: { name: 'Généticien', role: 'Marionnettiste', desc: 'Son marqueur (clic droit) rend une larve vulnérable : si elle meurt dans les 8 s, elle se relève dans votre camp et combat pour vous jusqu\'à sa mort. Il fait muter ses larves en brutes, les clone et attire l\'essaim avec des phéromones.' },
  pharma: { name: 'Pharmacologue', role: 'Soutien à distance', desc: 'Tire des fléchettes de produits sur ses alliés : adrénaline, stéroïde ou anesthésiant (touche F pour changer). Son pulvérisateur (clic droit) arrose tous les alliés devant lui. Deux produits = cocktail, trois = overdose ! Antidote, nuage de dispersion et sérum expérimental.' },
  manager: { name: 'Gérant de laboratoire', role: 'Commandement (unique)', desc: 'Un seul joueur peut le prendre. Assis à son bureau (E), il passe en vue stratégique : il produit des soldats (points de recherche), les sélectionne et leur donne des ordres. Ses talents débloquent de nouveaux types de soldats et augmentent leur nombre.' },
  radio: { name: 'Radiologue', role: 'Émetteurs tactiques', desc: 'Pose jusqu\'à 3 émetteurs qui amplifient les dégâts, protègent les alliés ou brouillent les larves et les tours. Trois émetteurs en triangle doublent l\'effet à l\'intérieur. Surcharge pour un pic de puissance.' },
};
const PCOLORS = ['#ffd34d', '#4dd2ff', '#ff7ad9', '#7dff8a', '#ff9a4d', '#b78bff', '#ff5d5d', '#4dffd2'];
// détails affichés sous la description dans le menu Tab
const CLASS_EXTRA = {
  alchemist: `<span class="tal-extra">
<span><b style="color:#ff5d4d">● Rouge</b> : flaque brûlante, dégâts continus</span>
<span><b style="color:#4d9bff">● Bleue</b> : flaque gluante, ralentit de 30 %</span>
<span><b style="color:#5dd65d">● Verte</b> : flaque acide, +25 % de dégâts subis et légers dégâts</span>
<span></span>
<span><b style="color:#ff9a4d">Rouge + Bleue</b> : vapeur explosive, gros dégâts de zone et repousse les larves</span>
<span><b style="color:#7fd6c8">Bleue + Verte</b> : gel collant, étourdit 1,5 s puis ralentit de 60 % pendant 6 s</span>
<span><b style="color:#c8e04d">Rouge + Verte</b> : nuage acide, +25 % de dégâts subis et dégâts continus pendant 6 s</span>
<span><b style="color:#d9a8ff">Les trois</b> : réaction en chaîne, énormes dégâts dans une grande zone et étourdit 1 s</span>
</span>`,
};
// liseré des Élites : silhouettes colorées (filtres mis en cache par image), du rouge au jaune
const ELITE_RIM = ['brightness(0) invert(.5) sepia(1) saturate(60) hue-rotate(-20deg)', 'brightness(0) invert(.6) sepia(1) saturate(60) hue-rotate(0deg)',
  'brightness(0) invert(1) sepia(1) saturate(30) hue-rotate(-50deg)', 'brightness(0) invert(1) sepia(1) saturate(30) hue-rotate(-30deg)',
  'brightness(0) invert(1) sepia(1) saturate(30) hue-rotate(-15deg)'];
const LSIZE = { larva_1dpf: 48, larva_3dpf: 56, larva_5dpf: 62, mutant_spitter: 66, mutant_brute: 110, mutant_artillery: 86 };

// ------------------------------------------------------------------ assets
const IMG = {};
let manifest = { img: [], imgExt: {}, sfx: [] };
async function loadAssets() {
  try { manifest = await (await fetch('assets/manifest.json')).json(); } catch (e) { }
  await Promise.all(manifest.img.map((n) => new Promise((res) => {
    const im = new Image();
    im.onload = () => { IMG[n] = im; res(); };
    im.onerror = res;
    im.src = `assets/img/${n}${manifest.imgExt[n] || '.png'}?v=${manifest.ver || 0}`;
  })));
}
const sfx = new Sfx();

// ------------------------------------------------------------------ état
const S = {
  ws: null, you: null, map: null, classes: null, kinds: [], phase: 'lobby', roster: {},
  snaps: [], me: null, cam: { x: 0, y: 0 }, mouse: { x: 0, y: 0, l: false, r: false },
  keys: 0, projs: new Map(), lobs: [], fx: [], texts: [], decals: [], pings: [], tlights: [], recentBooms: [], burnt: new Set(),
  pred: null, selCls: 'gunner', talentsOpen: false, chatOpen: false, shake: 0,
  lastSnap: null, stats: null, chefState: {}, an: new Map(), corpses: [], seenL: new Set(), world: null, userZoom: 2.1, // vue imposée par défaut (on peut zoomer, pas dézoomer au-delà)
};
if (new URLSearchParams(location.search).has("dbg")) window.__S = S; // tests automatisés
// couleur des noms : joueurs en jaune, mercenaires en gris ; soldats du labo en bleu (bleu clair si un gérant est là)
const NAME_PLAYER = '#ffd34d', NAME_MERC = '#b9bec7';
const nameColor = (id) => (S.roster[id]?.ai ? NAME_MERC : NAME_PLAYER);
const soldierColor = () => (Object.values(S.roster).some((r) => r.cls === 'manager' && !r.off) ? '#9fd8ff' : '#3f8cff');
const playerColor = (id) => PCOLORS[(Object.keys(S.roster).indexOf(String(id)) + 8) % 8];

// ------------------------------------------------------------------ menu
// arbre de déblocage (même règle que le serveur) : monter les personnages listés au niveau 20 débloque le suivant.
// Un personnage peut en ouvrir deux, et certains en demandent deux. Comme dans l'arbre des talents, une case suivante
// n'est montrée (masquée, « ??? ») que si l'un des personnages qui y mènent est déjà débloqué.
const BASE_CLASSES = ['tank', 'gunner', 'healer'];
const UNLOCK_TREE = [
  [['tank'], 'bioreactor'],
  [['gunner'], 'engineer'], [['gunner'], 'pyro'],
  [['healer'], 'cryo'], [['healer'], 'pharma'],
  [['engineer'], 'radio'],
  [['pharma'], 'geneticist'],
  [['pyro', 'cryo'], 'alchemist'],
  [['tank', 'gunner', 'healer'], 'manager'], // le Gérant : les trois personnages de départ au niveau 20
];
const NEEDS = Object.fromEntries(UNLOCK_TREE.map(([ps, c]) => [c, ps]));
// position dans l'arbre : [colonne, ligne]
const TREE_POS = { tank: [0, 0], gunner: [0, 2.4], healer: [0, 4.9], bioreactor: [1, 0], engineer: [1, 1.6], pyro: [1, 3.05], cryo: [1, 4.25], pharma: [1, 5.7],
  radio: [2, 1.6], alchemist: [2, 3.65], geneticist: [2, 5.7], manager: [-1, 2.45] }; // Gérant à gauche, au milieu de ses trois prérequis
const TREE_W = 152, TREE_H = 96, TREE_GX = 54, TREE_RY = 100;
function isUnlocked(k) { return (S.prog ? S.prog.unlocked : BASE_CLASSES).includes(k); }
function reached(k) { return !!(S.prog && S.prog.l30.includes(k)); } // niveau 20 atteint avec ce personnage
function treeVisible(k) { return isUnlocked(k) || (NEEDS[k] || []).some(isUnlocked); }
function unlockHint(k) {
  const ps = NEEDS[k] || [];
  const names = ps.map((q) => (isUnlocked(q) ? CLASS_INFO[q].name : '???'));
  return `Niveau 20 : ${names.join(' + ')}${ps.length > 1 ? ` (${ps.filter(reached).length}/${ps.length})` : ''}`;
}
let progTimer = 0;
function askProg() { // personnages débloqués pour le pseudo saisi (mémorisés côté serveur)
  clearTimeout(progTimer);
  progTimer = setTimeout(() => send({ t: 'prog', name: $('name').value.trim() }), 250);
}
function buildMenu() {
  const box = $('classes');
  if (!CLASS_INFO[S.selCls]) S.selCls = 'gunner';
  const ks = Object.keys(TREE_POS).filter(treeVisible);
  // places prises en compte : cases visibles + prérequis des cases visibles (d'où partent leurs flèches, même cachés)
  const span = ks.concat(...ks.map((k) => NEEDS[k] || []));
  const c0 = Math.min(...span.map((k) => TREE_POS[k][0]));
  const px = (k) => (TREE_POS[k][0] - c0) * (TREE_W + TREE_GX), py = (k) => TREE_POS[k][1] * TREE_RY;
  const W = Math.max(...span.map(px)) + TREE_W, H = Math.max(...span.map(py)) + TREE_H;
  // flèches : vers chaque case visible, depuis tous ses prérequis. Une case qui en demande plusieurs montre donc
  // une flèche venant de chacun, même d'un personnage encore masqué ou caché (on voit la flèche, pas la classe).
  // Un personnage non débloqué ne mène jamais seul à une case visible : ce qu'il ouvre seul reste invisible.
  let paths = '';
  for (const [ps, c] of UNLOCK_TREE) {
    if (!ks.includes(c)) continue;
    for (const q of ps) {
      const on = reached(q), qi = ps.indexOf(q), dy = ps.length > 1 ? (qi - (ps.length - 1) / 2) * 24 : 0;
      const y0 = py(q) + TREE_H / 2, y1 = py(c) + TREE_H / 2 + dy;
      // case à gauche (Gérant) : la flèche part du bord gauche ; sinon, du bord droit
      const d = TREE_POS[c][0] < TREE_POS[q][0]
        ? `M${px(q)},${y0} H${px(q) - TREE_GX / 2 + 4} V${y1} H${px(c) + TREE_W + 6}`
        : `M${px(q) + TREE_W},${y0} H${px(q) + TREE_W + TREE_GX / 2 - 4} V${y1} H${px(c) - 6}`;
      paths += `<path class="${on ? 'on' : ''}" d="${d}" marker-end="url(#${on ? 'uarrOn' : 'uarr'})"/>`;
    }
  }
  let html = `<svg class="ulinks" width="${W}" height="${H}"><defs>
    <marker id="uarr" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" style="fill:rgba(255,255,255,.4);stroke:none"/></marker>
    <marker id="uarrOn" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" style="fill:#7dff8a;stroke:none"/></marker>
  </defs>${paths}</svg>`;
  for (const k of ks) {
    const taken = k === 'manager' && (S.menuPlayers || []).some((q) => q.cls === 'manager');
    const locked = !isUnlocked(k);
    if ((taken || locked) && S.selCls === k) S.selCls = 'gunner';
    const cls = 'cls' + (k === S.selCls ? ' sel' : '') + (taken ? ' taken' : '') + (locked ? ' locked' : '') + (!locked && reached(k) ? ' done' : '');
    const inner = locked
      ? `<div class="lockimg"><img src="assets/img/class_${k}.png" alt="" onerror="this.style.visibility='hidden'"><span>?</span></div><b>???</b><small>🔒 ${unlockHint(k)}</small>`
      : `<img src="assets/img/class_${k}.png" alt="" onerror="this.style.visibility='hidden'"><b>${CLASS_INFO[k].name}</b><small>${taken ? 'Déjà pris' : CLASS_INFO[k].role}${reached(k) ? ' · ✔ niv. 20' : ''}</small>`;
    html += `<div class="${cls}" data-k="${k}" style="left:${px(k)}px;top:${py(k)}px;width:${TREE_W}px;height:${TREE_H}px">${inner}</div>`;
  }
  box.innerHTML = `<div class="utree" style="width:${W}px;height:${H}px">${html}</div>`;
  for (const d of box.querySelectorAll('.cls')) {
    const k = d.dataset.k;
    d.onclick = () => { if (d.classList.contains('taken') || d.classList.contains('locked')) return; S.selCls = k; buildMenu(); };
  }
  $('classDesc').textContent = CLASS_INFO[S.selCls].desc;
  { const n = S.prog ? S.prog.unlocked.length : BASE_CLASSES.length, tot = Object.keys(CLASS_INFO).length;
    $('progInfo').textContent = n < tot ? `${n} / ${tot} personnages débloqués pour ce pseudo · montez un personnage au niveau 20 pour ouvrir la suite de l'arbre` : 'Tous les personnages sont débloqués pour ce pseudo'; }
  renderMenuTeam();
}
// ---- admin (PC du serveur) : joueurs connus, personnages accordés ou retirés, oubli d'un pseudo
function renderAdmin() {
  const box = $('admPanel'), list = S.admPlayers || [];
  const order = Object.keys(TREE_POS).filter((k) => CLASS_INFO[k]);
  const ago = (t) => { if (!t) return 'date inconnue'; const d = Date.now() / 1000 - t; return d < 3600 ? `il y a ${Math.max(1, Math.round(d / 60))} min` : d < 86400 ? `il y a ${Math.round(d / 3600)} h` : `il y a ${Math.round(d / 86400)} j`; };
  box.innerHTML = `<div class="adm-h">Joueurs connus (${list.length}) · cochez les personnages auxquels chacun a droit</div>` + (list.length ? list.map((r) => `
    <div class="adm-row" data-key="${esc(r.key)}">
      <div class="adm-name"><b>${esc(r.name)}</b><small>${ago(r.seen)} · ${r.unlocked.length} / ${order.length}</small></div>
      <div class="adm-cls">${order.map((k) => `<label title="${CLASS_INFO[k].name}${r.l30.includes(k) ? ' · niveau 20 atteint' : ''}" class="${r.unlocked.includes(k) ? 'on' : ''}${r.l30.includes(k) ? ' l20' : ''}"><input type="checkbox" data-cls="${k}" ${r.unlocked.includes(k) ? 'checked' : ''}><img src="assets/img/class_${k}.png" alt="${CLASS_INFO[k].name}"></label>`).join('')}</div>
      <button class="adm-reset" data-reset="1">Réinitialiser</button>
    </div>`).join('') : '<div class="empty">Aucun pseudo mémorisé.</div>');
}
$('admBtn').onclick = () => { const p = $('admPanel'); p.classList.toggle('hidden'); if (!p.classList.contains('hidden')) send({ t: 'adm_list' }); };
$('admPanel').addEventListener('change', (e) => {
  const c = e.target.dataset && e.target.dataset.cls, row = e.target.closest('.adm-row');
  if (c && row) send({ t: 'adm_cls', key: row.dataset.key, cls: c });
});
$('admPanel').addEventListener('click', (e) => {
  const b = e.target.closest('[data-reset]'), row = e.target.closest('.adm-row');
  if (!b || !row) return;
  const name = row.querySelector('b').textContent;
  if (confirm(`Réinitialiser « ${name} » ? Sa progression (personnages débloqués, niveaux 20) est supprimée. Le pseudo reste utilisable.`)) send({ t: 'adm_reset', key: row.dataset.key });
});
// joueurs déjà dans l'équipe, visibles pendant le choix de classe
function renderMenuTeam() {
  const ps = (S.menuPlayers || []).filter((p) => p.id !== S.you);
  const html = `<h3>👥 Dans l'équipe (${ps.length})</h3>` + (S.menuPhase === 'play' ? '<div class="empty" style="margin-bottom:8px">Partie en cours</div>' : '') +
    (ps.length ? ps.map((p) => `<div class="mt"><img src="assets/img/class_${p.cls}.png" alt="" onerror="this.style.visibility='hidden'"><div><b>${esc(p.name)}</b><br><small>${CLASS_INFO[p.cls]?.name || p.cls}${p.off ? ' · déconnecté' : ''}</small></div></div>`).join('')
      : '<div class="empty">Personne pour l’instant : vous serez le premier !</div>');
  if ($('menuTeam').innerHTML !== html) $('menuTeam').innerHTML = html;
}
$('name').value = localStorage.getItem('bd_name') || '';
try { S.selCls = localStorage.getItem('bd_cls') || 'gunner'; } catch (e) { }
buildMenu();

$('joinBtn').onclick = () => {
  const name = $('name').value.trim() || 'Chercheur' + Math.floor(Math.random() * 100);
  try { localStorage.setItem('bd_name', name); localStorage.setItem('bd_cls', S.selCls); } catch (e) { }
  sfx.unlock();
  if (!isUnlocked(S.selCls)) S.selCls = 'gunner';
  send({ t: 'join', name, cls: S.selCls });
};
$('name').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('joinBtn').click(); });
$('name').addEventListener('input', askProg);
$('startBtn').onclick = () => send({ t: 'start' });
$('restartBtn').onclick = () => send({ t: 'restart' });
$('talBtn').onclick = () => toggleTalents();
$('escChar').onclick = () => {
  if (!confirm('Changer de personnage ? Vous recommencerez au niveau 1 avec la classe de votre choix.')) return;
  toggleEsc(false);
  send({ t: 'leave' });
  try { localStorage.removeItem('bd_token'); } catch (err) { }
  backToMenu();
};
function backToMenu() {
  S.you = null; S.map = null; S.pred = null; S.snaps = []; S.rts = null; $('rts').classList.add('hidden');
  toggleTalents(false); if (S.shopOpen) toggleShop(false); if (S.escOpen) toggleEsc(false);
  $('hud').classList.add('hidden'); $('lobby').classList.add('hidden'); $('end').classList.add('hidden');
  $('menu').classList.remove('hidden');
}
// ---- menu Échap : qualité graphique, changer de personnage, cheats (admin)
function toggleEsc(v = !S.escOpen) {
  S.escOpen = v;
  $('escMenu').classList.toggle('hidden', !v);
  if (v) { S.mouse.l = S.mouse.r = false; renderEsc(); sfx.play('ui'); }
}
function renderEsc() {
  if (!S.escOpen) return;
  for (const b of $('escQual').children) b.classList.toggle('on', b.dataset.q === (qualAuto ? 'auto' : QUAL));
  for (const b of $('escShake').children) b.classList.toggle('on', (b.dataset.s === '1') === SHAKE_ON);
  $('escAdmin').classList.toggle('hidden', !S.admin);
  const ch = (S.me && S.me.ch) || {};
  for (const b of document.querySelectorAll('#cheatPanel [data-c]')) b.classList.toggle('on', !!ch[b.dataset.c]);
  for (const b of $('cheatSpd').children) b.classList.toggle('on', Number(b.dataset.s) === (ch.spd || 1));
  $('cheatTh').textContent = S.lastSnap ? S.lastSnap.th[0] : '?';
}
$('escBtn').onclick = () => toggleEsc(true);
$('escResume').onclick = () => toggleEsc(false);
$('escQual').addEventListener('click', (e) => {
  const q = e.target.dataset && e.target.dataset.q; if (!q) return;
  if (q === 'auto') { qualAuto = true; try { localStorage.removeItem('bd_quality'); } catch (err) { } announce('Qualité graphique : automatique', '#9fe0ff'); }
  else setQuality(q);
  renderEsc();
});
$('escShake').addEventListener('click', (e) => {
  const s = e.target.dataset && e.target.dataset.s; if (s === undefined) return;
  SHAKE_ON = s === '1'; try { localStorage.setItem('bd_shake', s); } catch (err) { }
  renderEsc();
});
$('escCheats').onclick =() => $('cheatPanel').classList.toggle('hidden');
$('cheatUnlock').onclick = (e) => { e.stopPropagation(); send({ t: 'cheat', k: 'unlock' }); };
$('cheatPanel').addEventListener('click', (e) => {
  const d = e.target.dataset || {}, ch = (S.me && S.me.ch) || {};
  if (d.c) send({ t: 'cheat', k: d.c, v: !ch[d.c] });
  else if (d.s) send({ t: 'cheat', k: 'spd', v: Number(d.s) });
  else if (d.th) { const cur = S.lastSnap ? S.lastSnap.th[0] : 1; send({ t: 'cheat', k: 'threat', v: Math.max(1, Math.min(30, cur + Number(d.th))) }); }
  else return;
  sfx.play('ui');
});
$('shopList').addEventListener('pointerdown', (e) => { const b = e.target.closest('button[data-buy]'); if (b && !b.disabled) { send({ t: 'buy', id: b.dataset.buy }); sfx.play('ui'); } });
$('shopClose').onclick = () => toggleShop(false);
$('talGrid').addEventListener('pointerdown', (e) => {
  const zb = e.target.closest('[data-z]');
  if (zb) { const z = Number(zb.dataset.z), g = $('talGrid'); if (z) zoomTal(z, g.clientWidth / 2, g.clientHeight / 2); else fitTalView(); return; }
  const sw = e.target.closest('.rbox.swap'); // équiper l'autre sort de l'emplacement
  if (sw) { send({ t: 'pick', slot: Number(sw.dataset.id[1]), v: sw.dataset.id[0] }); sfx.play('ui'); return; }
  const el = e.target.closest('.tal.can');
  if (!el) { TV.drag = { mx: e.clientX, my: e.clientY, x: TV.x, y: TV.y }; return; }
  if (el && el.dataset.excl && !e.confirmed) { // choix définitif : confirmation (sans nommer les sorts fermés)
    talConfirm(() => el.dispatchEvent(Object.assign(new PointerEvent('pointerdown', { bubbles: true }), { confirmed: true })));
    return;
  }
  if (el) { send({ t: 'tal', id: el.dataset.id }); sfx.play('ui'); el.classList.remove('can'); setTimeout(() => { S.talHtml = ''; renderTalents(); }, 400); }
});
function talConfirm(ok) {
  let m = document.getElementById('talConfirm');
  if (!m) {
    m = document.createElement('div'); m.id = 'talConfirm';
    m.innerHTML = '<div class="tcbox"><b>Choix définitif</b><p>Prendre ce sort fermera d’autres sorts de l’arbre, pour toute la partie.</p>' +
      '<div class="tcbtn"><button data-c="1">Confirmer</button><button data-c="0">Annuler</button></div></div>';
    document.body.appendChild(m);
  }
  m.style.display = 'flex';
  m.onpointerdown = (ev) => { const b = ev.target.closest('button'); ev.stopPropagation(); if (!b && ev.target !== m) return; m.style.display = 'none'; if (b && b.dataset.c === '1') ok(); };
}
$('lvlBox').onclick = () => toggleTalents();
$('joinUrl').textContent = location.host;

// ------------------------------------------------------------------ réseau
const NET = { bytes: 0, kbps: 0, rtt: 0, snapDt: 66, snapMax: 0, lastSnapT: 0, maxWin: [] };
setInterval(() => { NET.kbps = NET.bytes / 1024; NET.bytes = 0; NET.snapMax = Math.max(0, ...NET.maxWin); NET.maxWin = []; }, 1000);
function connect() {
  const ws = new WebSocket(`ws://${location.host}/ws`);
  S.ws = ws;
  ws.onmessage = (m) => { NET.bytes += m.data.length; onMsg(JSON.parse(m.data)); };
  setInterval(() => send({ t: 'pp', c: performance.now() }), 2000);
  ws.onclose = () => { $('online').textContent = 'Connexion perdue… reconnexion'; setTimeout(() => location.reload(), 2000); };
}
function send(o) { if (S.ws && S.ws.readyState === 1) S.ws.send(JSON.stringify(o)); }

function onMsg(m) {
  switch (m.t) {
    case 'adm_players': S.admPlayers = m.players; renderAdmin(); break;
    case 'prog_changed': if (!S.you) askProg(); break;
    case 'hello':
      if (S.you) backToMenu(); // personnage repris depuis un autre onglet
      S.menuPlayers = m.players; S.menuPhase = m.phase; buildMenu(); askProg();
      S.menuAdmin = !!m.admin; $('admBtn').classList.toggle('hidden', !S.menuAdmin);
      { // reprise automatique du personnage après un rafraîchissement / une coupure
        let tok = null; try { tok = localStorage.getItem('bd_token'); } catch (err) { }
        if (tok && !S.resumeTried && !new URLSearchParams(location.search).get('auto')) { S.resumeTried = true; send({ t: 'resume', token: tok }); }
      }
      $('online').textContent = m.players.length ? `En ligne : ${m.players.map((p) => p.name).join(', ')} (${m.phase === 'play' ? 'partie en cours' : 'en préparation'})` : 'Aucun joueur connecté pour l\'instant';
      break;
    case 'init':
      S.you = m.you; S.admin = !!m.admin; S.map = m.map;
      try { if (m.token) localStorage.setItem('bd_token', m.token); } catch (err) { } S.classes = m.classes; S.kinds = m.kinds; S.shopItems = m.shop; S.unitDefs = m.units || [];
      S.snaps = []; S.projs.clear(); S.lobs = []; S.fx = []; S.decals = []; S.pred = null; S.lFull = null;
      prepareMap();
      $('menu').classList.add('hidden');
      $('end').classList.add('hidden');
      buildAbilities();
      setPhase(m.phase);
      if (S.autoDbg) { const d = S.autoDbg; S.autoDbg = null; setTimeout(() => send({ t: 'dbg', ...d }), 150); }
      break;
    case 'roster': {
      S.menuPlayers = m.players; S.menuPhase = m.phase;
      if (!$('menu').classList.contains('hidden')) buildMenu();
      S.roster = {};
      for (const p of m.players) S.roster[p.id] = p;
      setPhase(m.phase);
      renderLobby();
      break;
    }
    case 's': onSnap(m); break;
    case 'me':
      S.me = m;
      if (m.tp !== S.lastTp) { S.lastTp = m.tp; if (S.pred) { S.pred.x = m.x; S.pred.y = m.y; } }
      updateMeHud(); renderEsc(); break;
    case 'pp': NET.rtt = NET.rtt ? NET.rtt * 0.7 + (performance.now() - m.c) * 0.3 : performance.now() - m.c; break;
    case 'chat': addChat(`<b style="color:${playerColorByName(m.name)}">${esc(m.name)}</b> : ${esc(m.m)}`); sfx.play('ui'); break;
    case 'end': showEnd(m); break;
    case 'prog': // personnages débloqués (pour le pseudo du menu, ou après un niveau 30)
      if (!S.you && m.name.trim().toLowerCase() !== $('name').value.trim().toLowerCase()) break;
      S.prog = { unlocked: m.unlocked, l30: m.l30 };
      if (!S.you) buildMenu();
      break;
    case 'locked': announce(`${CLASS_INFO[m.cls]?.name || m.cls} n'est pas encore débloqué pour ce pseudo`, '#ff8080'); break;
    case 'resume_fail': try { localStorage.removeItem('bd_token'); } catch (err) { } break;
  }
}
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function playerColorByName(n) { const p = Object.values(S.roster).find((r) => r.name === n); return p ? nameColor(p.id) : '#fff'; }

function setPhase(ph) {
  S.phase = ph;
  if (!S.you) return;
  $('lobby').classList.toggle('hidden', ph !== 'lobby');
  $('hud').classList.toggle('hidden', ph === 'lobby');
  if (ph === 'play') $('end').classList.add('hidden');
}
function renderLobby() {
  const el = $('lobbyList');
  el.innerHTML = Object.values(S.roster).map((p) => `<div class="lp"><img src="assets/img/class_${p.cls}.png"><div><b style="color:${nameColor(p.id)}">${esc(p.name)}</b><br><small>${CLASS_INFO[p.cls].name}${p.off ? ' · déconnecté' : ''}</small></div></div>`).join('');
  renderParty();
}

// ------------------------------------------------------------------ snapshots & interpolation
function onSnap(s) {
  s.recv = performance.now();
  if (NET.lastSnapT) { const d = s.recv - NET.lastSnapT; NET.snapDt = NET.snapDt * 0.9 + d * 0.1; NET.maxWin.push(d); }
  NET.lastSnapT = s.recv;
  // larves : instantané complet ("l"), ou seulement les nouvelles / modifiées ("ld"), les déplacements ("lv" : id, dx, dy) et les disparues ("lr")
  if (s.ld) {
    const m = new Map(S.lFull || []);
    for (const id of s.lr || []) m.delete(id);
    for (const a of s.ld) m.set(a[0], a);
    const lm = s.lv || [];
    for (let i = 0; i < lm.length; i += 3) { const o = m.get(lm[i]); if (o) m.set(lm[i], [o[0], o[1], o[2] + lm[i + 1], o[3] + lm[i + 2], o[4], o[5], o[6]]); }
    s.l = [...m.values()]; S.lFull = m;
  } else S.lFull = new Map(s.l.map((a) => [a[0], a]));
  s.pm = new Map(s.p.map((a) => [a[0], a]));
  s.lm = S.lFull;
  s.tm = new Map(s.tu.map((a) => [a[0], a]));
  S.snaps.push(s);
  while (S.snaps.length > 30) S.snaps.shift();
  S.lastSnap = s;
  S.nSnap = (S.nSnap || 0) + 1;
  if (S.benchFn && S.nSnap >= 4 && S.map && S.snaps.length >= 3) { const f = S.benchFn; S.benchFn = null; setTimeout(f, 0); }
  if (s.phase !== S.phase) setPhase(s.phase);
  // prédiction locale
  const me = s.pm.get(S.you);
  if (me) {
    // déplacement géré localement : on ne se recale sur le serveur qu'à terre, pendant un dash ou sur téléportation
    if (!S.pred || me[6] !== 0) S.pred = { x: me[1], y: me[2] };
    else if (me[8] & 8) { S.pred.x += (me[1] - S.pred.x) * 0.7; S.pred.y += (me[2] - S.pred.y) * 0.7; }
    S.pred.spd = me[10];
  }
  for (const e of s.ev) handleEvent(e);
  if (S.map) {
    const seen = new Set();
    for (const l of s.l) {
      seen.add(l[0]);
      if (!S.seenL.has(l[0]) && l[2] > S.map.shoreX - 200 && S.snaps.length > 2) { burst(l[2], l[3], '#bfeeff', 8, 140); S.fx.push({ k: 'ring', x: l[2], y: l[3], r: 50, c: '#e8fbff', t0: s.recv, d: 500 }); }
    }
    for (const id of S.seenL) if (!seen.has(id)) S.an.delete('l' + id);
    S.seenL = seen;
  }
  updateHud(s);
}

function interp() {
  const rt = performance.now() - 110;
  const sn = S.snaps;
  if (!sn.length) return null;
  let a = sn[0], b = sn[0];
  for (let i = sn.length - 1; i >= 0; i--) { if (sn[i].recv <= rt) { a = sn[i]; b = sn[i + 1] || sn[i]; break; } }
  const t = b === a ? 0 : Math.min(1, Math.max(0, (rt - a.recv) / (b.recv - a.recv)));
  return { a, b, t };
}
const lerp = (a, b, t) => a + (b - a) * t;
function lerpAng(a, b, t) { let d = ((b - a + Math.PI * 3) % (Math.PI * 2)) - Math.PI; return a + d * t; }

// ------------------------------------------------------------------ événements
function handleEvent(e) {
  const now = performance.now();
  switch (e.e) {
    case 'p': {
      const pr = { ...e, t0: now, ox: 0, oy: 0 };
      // tir d'un joueur : on l'affiche depuis le bout du canon puis il rejoint sa vraie trajectoire (partie des pieds côté serveur)
      const r = e.o != null ? S.roster[e.o] : null;
      if (false && r) { // les tirs partent désormais réellement du canon (serveur)
        const a = Math.atan2(e.vy, e.vx), H = (r.cls === 'tank' ? 112 : 100) * CS();
        pr.ox = Math.cos(a) * (H * 0.5 - 30); pr.oy = -H * 0.5 + Math.sin(a) * (H * 0.3 - 30);
      }
      S.projs.set(e.id, pr);
    } if (e.k === 'acid' && S.lastSnap) { let best = null, bd = 60; for (const l of S.lastSnap.l) { const d = Math.hypot(l[2] - e.x, l[3] - e.y); if (d < bd) { bd = d; best = l; } } if (best) an('l' + best[0]).atk = now; } if (e.k === 'acid') sfx.at('spit', e.x, e.y, 0.4); else if (e.k === 'tower') sfx.at('shoot_heavy', e.x, e.y, 0.5); break;
    case 'px': { const p = S.projs.get(e.id); if (p) { burst(e.x, e.y, projColor(p.k), 6, 120); S.projs.delete(e.id); if (p.k === 'acid') addDecal('acid', e.x, e.y, 13 + Math.random() * 6); } break; }
    case 'lob': {
      S.lobs.push({ ...e, t0: now }); sfx.at(e.k === 'mortar' ? 'mortar' : 'shoot_heavy', e.x0, e.y0, 0.6);
      const dm = e.k === 'shell' && S.world?.m.defenses?.find((d) => Math.abs(d.x - e.x0) < 2 && Math.abs(d.y - 60 - e.y0) < 2);
      if (dm) an('df' + dm.x + '_' + dm.y).fire = now; // recul du mortier
      break;
    }
    case 'dfire': an('df' + e.x + '_' + e.y).fire = now; flashLight(e.x, e.y - 40, 110, '255,200,110', 0.55, 110); break; // tir d'une tourelle de muraille
    case 'flak': { // tir anti-aérien sur un obus en vol
      const l = S.lobs.find((q) => q.id === e.id);
      an('df' + e.x + '_' + e.y).fire = now;
      if (!l) break;
      const tt = Math.min(1, (now - l.t0) / 1000 / l.d), lx = lerp(l.x0, l.x1, tt), ly = lerp(l.y0, l.y1, tt) - Math.sin(tt * Math.PI) * 220;
      S.fx.push({ k: 'tracer', x0: e.x, y0: e.y - 96, x1: lx, y1: ly, t0: now, d: 220 });
      sfx.at('shoot_heavy', e.x, e.y, 0.5);
      if (e.h) {
        S.lobs = S.lobs.filter((q) => q !== l);
        burst(lx, ly, '#ffd34d', 14, 170); burst(lx, ly, '#555', 8, 90); flashLight(lx, ly, 160, '255,190,90', 0.7, 300);
        S.fx.push({ k: 'ring', x: lx, y: ly, r: 60, c: '#ffb347', t0: now, d: 300 });
        sfx.at('explosion', lx, ly, 0.5);
      } else burst(lx + 30, ly - 20, '#888', 6, 60);
      break;
    }
    case 'boom': {
      if (e.k === 'whirl' || e.k === 'blaze' || e.k === 'scald') { // effets continus (4 fois par seconde) : visuels légers, sans traces au sol
        const c = { whirl: '#e8f4ff', blaze: '#ff7a2e', scald: '#f4f4f4' }[e.k];
        S.fx.push({ k: 'ring', x: e.x, y: e.y, r: e.r, c, t0: now, d: 300 });
        burst(e.x, e.y, c, e.k === 'blaze' ? 12 : 6, e.r * 1.2);
        if (e.k === 'blaze' && Math.random() < 0.4) sfx.at('explosion', e.x, e.y, 0.4);
        if (e.k === 'whirl' && Math.random() < 0.3) sfx.at('shoot_heavy', e.x, e.y, 0.3);
        break;
      }
      const col = { flare: '#ffd27a', geyser: '#bfe9ff', cluster: '#ffb347', bomblet: '#ffcf8a', molotov: '#ff7a2e', purge: '#f4f4f4', overheat: '#ff7a2e', barrel: '#ff8a3d', sticky: '#ffb347', jet: '#ffcf8a', firework: '#ffd34d', vapor: '#f0f0ff', gel: '#8fe8ff', acidcloud: '#a6ff3c', chain: '#c78bff', mutation: '#7dff8a', clone: '#3fe0d0', flask0: '#ff5d4d', flask1: '#4d9bff', flask2: '#5dd65d', flaskall: '#d9a8ff', pcloud0: '#ff6b6b', pcloud1: '#5aa0ff', pcloud2: '#7dff8a', cryonade: '#bff4ff', grenade: '#ffb347', mortar: '#b07bff', slam: '#e8d9a8', freeze: '#aef3ff', tower: '#7fd7ff', gate: '#ffb347', boss: '#ff7ad9', lab: '#ff5d5d', small: '#ccc' }[e.k] || '#fff';
      S.fx.push({ k: 'ring', x: e.x, y: e.y, r: e.r, c: col, t0: now, d: 450 });
      burst(e.x, e.y, col, Math.min(40, 8 + e.r / 8), e.r * 2);
      { // lumière de l'explosion et trace au sol selon le type
        const hx = col.replace('#', ''), rgb = [0, 2, 4].map((i) => parseInt(hx.length === 3 ? hx[i / 2] + hx[i / 2] : hx.slice(i, i + 2), 16)).join(',');
        const BLAST = ['grenade', 'cluster', 'bomblet', 'barrel', 'sticky', 'jet', 'mortar', 'tower', 'gate', 'boss', 'lab', 'chain', 'small'];
        const FIRE = ['molotov', 'overheat', 'firework'], ICE = ['freeze', 'cryonade', 'gel'], ACID = ['acidcloud', 'flask2', 'pcloud2'];
        const dk = BLAST.includes(e.k) ? 'blast' : FIRE.includes(e.k) ? 'fire' : ICE.includes(e.k) ? 'ice' : ACID.includes(e.k) ? 'acid' : null;
        if (dk && dk !== 'acid') flashLight(e.x, e.y, Math.max(120, e.r * 1.8), rgb, dk === 'blast' || dk === 'fire' ? 0.85 : 0.5, 420);
        if (dk) { S.recentBooms.push({ x: e.x, y: e.y, r: e.r, t: now, kind: dk }); if (S.recentBooms.length > 20) S.recentBooms.shift(); }
        if (dk === 'blast') addDecal(e.r > 70 ? 'crater' : 'scorch', e.x, e.y, Math.max(26, e.r * 0.55));
        else if (dk === 'fire') addDecal('burn', e.x, e.y, Math.max(26, e.r * 0.6));
        else if (dk === 'ice') addDecal('frost', e.x, e.y, Math.max(26, e.r * 0.6));
        else if (dk === 'acid') addDecal('acid', e.x, e.y, Math.max(22, e.r * 0.45));
      }
      if (e.k === 'freeze' || e.k === 'cryonade') sfx.at('freeze', e.x, e.y); else if (e.k === 'slam') sfx.at('shoot_heavy', e.x, e.y); else sfx.at('explosion', e.x, e.y);
      if (['tower', 'boss', 'lab', 'gate'].includes(e.k)) S.shake = 18; else if (nearCam(e.x, e.y, 700)) S.shake = Math.max(S.shake, e.r / 30);
      break;
    }
    case 'die': larvaDeath(e, now); break;
    case 'dmg': if (e.i) an('l' + e.i).hit = now; if (e.ti !== undefined) an('t' + e.ti).hit = now; if (e.bi) an('boss').hit = now;
      if (e.v > 0) impact(e, now);
      if (e.v > 0 || e.c === 2 || e.c === 3) S.texts.push({ x: e.x + (Math.random() - .5) * 20, y: e.y, s: e.c === 2 ? 'BOUCLIER' : e.c === 3 ? 'PARADE' : String(e.v), c: e.c === 1 ? '#ffd34d' : e.c === 2 ? '#c78bff' : e.c === 3 ? '#9fe0ff' : e.c === 4 ? '#a8ff6a' : e.o === S.you ? '#ffffff' : 'rgba(255,255,255,.65)', big: e.c === 1 || e.c === 3, own: e.o === S.you, t0: now }); break;
    case 'heal': S.texts.push({ x: e.x, y: e.y - 40, s: '+' + e.v, c: '#7dff8a', t0: now }); break;
    case 'hurt': an('p' + e.id).hurt = now; if (e.id === S.you) { S.shake = Math.max(S.shake, 6); S.hurtFlash = now; sfx.play('hurt', 0.5); } break;
    case 'lvl': S.fx.push({ k: 'lvl', id: e.id, x: e.x, y: e.y, t0: now, d: 1500 }); if (e.id === S.you) { sfx.play('level_up'); announce('NIVEAU SUPÉRIEUR ! (Tab : talents)', '#b78bff'); } break;
    case 'cone': an('p' + e.id).atk = now; S.fx.push({ ...e, kind: e.k, k: 'cone', t0: now, d: e.k === 'cryo' ? 160 : e.k === 'water' ? 850 : 220 });
      if (e.k === 'fire' || e.k === 'cryo') { let x = e.x, y = e.y; if (e.id === S.you && S.pred) { x = S.pred.x; y = S.pred.y; } if (nearCam(x, y, 1400)) emitStream(e.k, x, y - (e.id < 0 ? 26 : 30), e.a, e.w, e.r); } if (e.k === 'cryo') sfx.at('cryo', e.x, e.y, 0.25, 220); else sfx.at('shoot_heavy', e.x, e.y, 0.4); break;
    case 'shot': { an('p' + e.id).atk = now; const r = S.roster[e.id]; const p = S.lastSnap?.pm.get(e.id);
      if (p) {
        sfx.at(r?.cls === 'healer' ? 'heal' : 'shoot', p[1], p[2], r?.cls === 'healer' ? 0.25 : 0.35, 70);
        let x = p[1], y = p[2], a = p[5]; if (e.id === S.you && S.pred) { x = S.pred.x; y = S.pred.y; const wm = screenToWorld(S.mouse.x, S.mouse.y); a = Math.atan2(wm.y - y, wm.x - x); }
        if (r?.cls !== 'healer') flashLight(x + Math.cos(a) * 30, y + Math.sin(a) * 20, 80, '255,210,120', 0.5, 90);
        if (r?.cls === 'gunner' && nearCam(x, y, 900) && !LOWQ) { // douille éjectée sur le côté, qui reste un instant au sol
          const sd = a + Math.PI / 2 * (Math.cos(a) >= 0 ? -1 : 1), v = 70 + Math.random() * 50;
          S.fx.push({ k: 'chunk', x, y: y - 2, vx: Math.cos(sd) * v, vy: Math.sin(sd) * v * 0.6, vz: 120 + Math.random() * 60, c: '#d9a640', s: 2.6, shape: 'casing', rot: Math.random() * 6, vr: 18, t0: now, d: 2200 });
        }
      }
      break; }
    case 'cast': { an('p' + e.id).cast = now; const p = S.lastSnap?.pm.get(e.id); if (p) S.fx.push({ k: 'cast', x: p[1], y: p[2], t0: now, d: 400, c: playerColor(e.id) }); break; }
    case 'buff': S.fx.push({ k: 'buff', id: e.id, b: e.k, t0: now, d: e.d * 1000 }); if (e.k === 'bubble') sfx.atId('heal', e.id); if (e.k === 'shield' || e.k === 'overload') sfx.atId('build', e.id, 0.5); break;
    case 'fx':
      if (e.k === 'convert') { burst(e.x, e.y, '#7dff8a', 14, 160); sfx.at('heal', e.x, e.y); }
      if (e.k === 'overdose') { burst(e.x, e.y, '#ffe14d', 12, 140); sfx.at('hurt', e.x, e.y); }
      if (e.k === 'sticky' || e.k === 'beacon' || e.k === 'barrel') sfx.at('build', e.x, e.y, 0.5);
      if (e.k === 'pheromone') sfx.at('emerge', e.x, e.y, 0.6);
      if (e.k === 'rally') sfx.at('taunt', e.x, e.y, 0.5);
      if (e.k === 'cover') { burst(e.x, e.y, '#c8b48a', 10, 110); burst(e.x, e.y, '#a6ff3c', 4, 60); break; } // crachat arrêté par un abri
      S.fx.push({ ...e, k: 'fx_' + e.k, t0: now, d: 700 });
      if (e.k === 'dash') sfx.at('dash', e.x, e.y);
      if (e.k === 'taunt') sfx.at('taunt', e.x, e.y);
      if (e.k === 'groupheal' || e.k === 'repair') sfx.at(e.k === 'repair' ? 'build' : 'heal', e.x, e.y);
      if (e.k === 'revive' || e.k === 'revived') sfx.at('revive', e.x, e.y);
      if (e.k === 'build' || e.k === 'wall') sfx.at(e.k === 'wall' ? 'freeze' : 'build', e.x, e.y);
      if (e.k === 'eat' && e.id === S.you) { sfx.play('eat'); S.chefState.ate = true; chefSay('chef_eat', now, 3000); }
      break;
    case 'bite': if (e.i) an('l' + e.i).bite = now; if (Math.random() < 0.3) sfx.at('gate_hit', e.x, e.y, 0.25); break;
    case 'shatter': burst(e.x, e.y, '#bff4ff', 20, 200); sfx.at('freeze', e.x, e.y, 0.5); break;
    case 'tw': an('t' + e.i).fire = now; break;
    case 'tf': { an('tu' + e.i).fire = now; const tu = S.lastSnap?.tm?.get(e.i); if (tu) flashLight(tu[1], tu[2] - 20, 70, '255,210,120', 0.45, 90); break; }
    case 'ba': { const A = an('boss'); A.cast = now; A.pat = e.k; break; }
    case 'gh': if (S.world) S.world.gateShake[e.i] = now + 160; S.gateHitT = now; { const g = S.map?.gates?.[e.i]; if (g && nearCam((g.p1[0] + g.p2[0]) / 2, (g.p1[1] + g.p2[1]) / 2, 600)) S.shake = Math.max(S.shake, 2.5); } break;
    case 'emerge': burst(e.x, e.y, '#7a6a3a', 10, 160); burst(e.x, e.y, '#c9e86a', 4, 120); S.fx.push({ k: 'ring', x: e.x, y: e.y, r: 40, c: '#a89060', t0: now, d: 400 }); sfx.at('emerge', e.x, e.y, 0.5, 120); break;
    case 'order': (S.orders ||= []).push({ ...e, t0: now }); S.orders = S.orders.filter((o) => now - o.t0 < 800); break;
    case 'ushot': an('u' + e.i).fire = now; { const u = S.lastSnap?.un?.find((q) => q[0] === e.i); if (u) sfx.at('shoot', u[2], u[3], 0.2, 60); } break;
    case 'ping': S.pings.push({ ...e, t0: now }); sfx.play('ping'); break;
    case 'snd': sfx.at(e.s, e.x, e.y, 1, 2500); break;
    case 'ann': announce(e.m, e.c, ['threat_up', 'gate_hit', 'explosion', 'tower_destroyed', 'boss_roar', 'defeat'].includes(e.s)); if (e.s) sfx.play(e.s, 0.8); break;
  }
}
function nearCam(x, y, r) { return Math.hypot(x - S.cam.x, y - S.cam.y) < r; }
const CONE_COL = { cryo: '#bff4ff', fire: '#ff8a2e', water: '#1f7fd8', spray0: '#ff6b6b', spray1: '#5aa0ff', spray2: '#7dff8a', xray: '#c8f7ff' };
function burst(x, y, c, n, sp) {
  const now = performance.now();
  if (LOWQ) n = Math.max(1, Math.round(n * (MINQ ? 0.25 : 0.5)));
  for (let i = 0; i < n; i++) {
    const a = Math.random() * 6.283, v = sp * (0.3 + Math.random() * 0.7);
    S.fx.push({ k: 'part', x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, c, t0: now, d: 350 + Math.random() * 300, s: 3 + Math.random() * 4 });
  }
}
function impact(e, now) {
  if (!nearCam(e.x, e.y, 1300)) return;
  const crit = e.c === 1;
  const spark = (x, y, cols, n, sp, d = 260, s = 3) => { for (let i = 0; i < n; i++) { const a = Math.random() * 6.283, v = sp * (0.4 + Math.random() * 0.6); S.fx.push({ k: 'part', x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 40, c: cols[i % cols.length], t0: now, d: d + Math.random() * 120, s: s + Math.random() * 2 }); } };
  if (e.ti !== undefined) { spark(e.x, e.y + 40, ['#9a8b7a', '#6f655a', '#c9b79c'], 8, 260, 420, 4); spark(e.x, e.y, ['#9fe3ff', '#ffffff'], 5, 180); }
  else if (e.bi) spark(e.x, e.y, ['#d9a8ff', '#ff7ad9', '#ffffff'], 10, 300, 380, 4);
  else spark(e.x, e.y + 10, ['#fff2a8', '#ffffff', '#c9e86a'], crit ? 12 : 6, crit ? 300 : 210);
  S.fx.push({ k: 'hitring', x: e.x, y: e.y + 10, r: crit ? 46 : 22, c: crit ? '#ffd34d' : '#ffffff', t0: now, d: crit ? 260 : 160 });
  if (crit) { S.shake = Math.max(S.shake, 3); S.texts.push({ x: e.x, y: e.y - 26, s: 'CRITIQUE !', c: '#ffd34d', big: true, t0: now }); }
  sfx.at('hit', e.x, e.y, crit ? 0.6 : 0.35, 45);
  if (e.o === S.you) { S.fx.push({ k: 'hitmark', x: e.x, y: e.y + 10, t0: now, d: 200, c: crit }); sfx.play('hitmarker', 0.45, 35); }
}
const CHEF_LINES = {
  chef_hello: "Ah, bienvenue au Bionolab ! Venez donc au comptoir, j'ai une bonne soupe bien chaude !",
  chef_hurt: 'Oh là là, vous êtes tout amoché ! Venez vite au comptoir, je vous sers un bol !',
  chef_eat: "Bon appétit ! Rien de tel qu'une soupe du chef Olivier pour repartir au combat !",
  chef_full: 'Allez, retournez défendre le labo, je garde la marmite au chaud !',
  chef_danger: 'Les larves attaquent les portes ! Mangez vite et filez les repousser !',
  chef_idle: 'Hmm, encore un peu de sel... Parfait ! Qui veut goûter ?',
};
function chefSay(key, now, cooldown = 6000) {
  const C = S.chefState;
  if (now - (C.last || 0) < cooldown) return;
  C.last = now;
  S.world.chefSay = { text: CHEF_LINES[key], until: now + 5200 };
}
// le chef réagit à ce que fait le joueur local
function chefUpdate(now, localInside, me) {
  const C = S.chefState;
  if (!me || me[6] !== 0) { C.wasInside = localInside; return; }
  const frac = me[3] / me[4];
  if (localInside && !C.wasInside) {
    C.enterT = now;
    if (frac < 0.6) chefSay('chef_hurt', now, 4000);
    else if (now - (S.gateHitT || -1e9) < 15000) chefSay('chef_danger', now, 4000);
    else chefSay('chef_hello', now, 20000);
  }
  if (!localInside && C.wasInside && C.ate) { chefSay('chef_full', now, 3000); C.ate = false; }
  if (localInside && now - (C.last || 0) > 40000 && now - (C.enterT || 0) > 15000) chefSay('chef_idle', now, 40000);
  C.wasInside = localInside;
}
function terrainAt(x, y) {
  const m = S.map, W = S.world;
  if (x > m.shoreX + 30) return 'water';
  if (W.insideLab(x, y) || W.insideShop(x, y)) return 'floor';
  if (x > m.shoreX - 560 + Math.sin(y * 0.011) * 34) return 'sand';
  if (W.pathDist && W.pathDist(x, y) < 88) return 'dirt';
  if (((x - m.lab[0]) / 760) ** 2 + ((y - m.lab[1] - 40) / 600) ** 2 < 1) return 'floor';
  return 'grass';
}
function footstep(id, x, y, face, left, now) {
  const t = terrainAt(x, y);
  const side = left ? 1 : -1, px = x + Math.cos(face + Math.PI / 2) * 5 * side, py = y + Math.sin(face + Math.PI / 2) * 3 * side;
  const p = (c, n, sp, s = 3, d = 380) => { for (let i = 0; i < n; i++) S.fx.push({ k: 'part', x: px + (Math.random() - 0.5) * 10, y: py - 2, vx: (Math.random() - 0.5) * sp, vy: -8 - Math.random() * sp * 0.5, c, t0: now, d, s }); };
  if (t === 'water') { S.fx.push({ k: 'ring', x: px, y: py, r: 24, c: '#e8fbff', t0: now, d: 650 }); p('rgba(220,245,255,.9)', 3, 70, 3, 300); }
  else if (t === 'sand' && !LOWQ) { S.decals.push({ k: 'print', x: px, y: py, a: face, t0: now, c: 'rgba(120,95,55,.55)' }); p('rgba(225,200,140,.9)', 2, 40); }
  else if (t === 'dirt' && !LOWQ) { S.decals.push({ k: 'print', x: px, y: py, a: face, t0: now, c: 'rgba(70,45,25,.45)' }); p('rgba(170,140,100,.75)', 3, 46, 4, 450); }
  else if (t === 'grass') p(Math.random() < 0.5 ? 'rgba(110,170,70,.9)' : 'rgba(80,140,50,.9)', 2, 36, 2.5, 300);
  sfx.at('step_' + t, x, y, id === S.you ? 0.32 : 0.18, 0);
}
const LOB_COL = { flask0: '#ff5d4d', flask1: '#4d9bff', flask2: '#5dd65d', flaskall: '#d9a8ff', firework: '#ffd34d', pcloud0: '#ff6b6b', pcloud1: '#5aa0ff', pcloud2: '#7dff8a' };
function projColor(k) { return { bullet: '#ffb347', pierce: '#ffe14d', serum: '#7dff8a', ice: '#aef3ff', nail: '#ffe9a8', acid: '#a6ff3c', tower: '#5ab8ff', syringe: '#3fe0d0', marker: '#ffe14d', dart: '#ffffff', antidote: '#7dff8a', serumx: '#ffd34d', wave: '#ffe14d' }[k] || '#fff'; }

function announce(msg, color = '#fff', warn = false) {
  const box = $('announce');
  const d = document.createElement('div');
  d.className = 'ann' + (warn ? ' warn' : ''); d.textContent = (warn ? '⚠ ' : '') + msg; d.style.color = warn ? '#ffe0e0' : color;
  box.appendChild(d);
  while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => { d.style.opacity = 0; }, 3500);
  setTimeout(() => d.remove(), 4600);
}
function addChat(html) {
  const box = $('chatlog');
  const d = document.createElement('div');
  d.className = 'cl'; d.innerHTML = html;
  box.appendChild(d);
  while (box.children.length > 6) box.firstChild.remove();
  setTimeout(() => { d.style.opacity = 0; }, 12000);
  setTimeout(() => d.remove(), 13000);
}

// ------------------------------------------------------------------ HUD
function updateHud(s) {
  $('thLvl').textContent = s.th[0];
  $('thBar').style.width = (100 * s.th[1] / s.th[2]) + '%';
  const t = Math.max(0, s.time | 0);
  $('clock').textContent = `${String(t / 60 | 0).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
  $('labBar').style.width = (100 * s.lab / s.labMax) + '%';
  if (s.cr !== undefined) $('credits').textContent = s.cr;
  if (S.shopOpen) renderShop();
  $('gatesHud').innerHTML = s.gates.map((h, i) => `<div class="pip" title="Porte"><div style="width:${100 * h / ((s.gmax && s.gmax[i]) || 1500)}%"></div></div>`).join('');
  $('towersHud').innerHTML = s.towers.map((h, i) => `<div class="pip"><div style="width:${100 * h / s.towersMax[i]}%"></div></div>`).join('');
  const meP = s.pm.get(S.you);
  const nearBoss = meP && S.map && meP[1] > S.map.shoreX - 1500;
  $('bossbar').classList.toggle('hidden', !(nearBoss || !s.boss[2]));
  $('bossBar').style.width = (100 * s.boss[0] / s.boss[1]) + '%';
  $('bossShield').textContent = s.boss[2] ? '— protégée par les tours' : '';
  if (meP) {
    $('hpFill').style.width = (100 * meP[3] / meP[4]) + '%';
    $('hpTxt').textContent = `${meP[3]} / ${meP[4]}`;
    $('lvl').textContent = meP[7];
    const dm = $('downmsg');
    renderBuffs(meP[6] === 0 ? meP[8] : 0, S.roster[S.you]?.cls === 'pharma' ? (meP[12] || 0) : -1);
    if (meP[6] === 1) {
      dm.classList.remove('hidden');
      const tdown = meP[11] || 0, left = Math.max(0, 60 - tdown);
      const can = tdown >= 30;
      const html = `À TERRE !<br><small>Un allié doit rester près de vous${meP[9] > 0 ? ' · réanimation ' + Math.round(meP[9] * 100) + '%' : ''}<br>Rapatriement automatique dans ${left} s</small><br>` +
        (can ? `<button id="giveupBtn">Retourner au labo (R)</button>` : `<small class="muted">Retour au labo possible dans ${30 - tdown} s</small>`);
      if (dm.dataset.h !== html) { dm.innerHTML = html; dm.dataset.h = html; const bt = $('giveupBtn'); if (bt) bt.onclick = () => send({ t: 'giveup' }); }
    }
    else if (meP[6] === 2) { dm.classList.remove('hidden'); dm.innerHTML = `K.O.<br><small>Retour au labo dans ${meP[9]} s</small>`; }
    else { dm.classList.add('hidden'); dm.dataset.h = ''; }
    for (let i = 0; i < 5; i++) {
      const el = document.getElementById('ab' + i);
      if (!el) continue;
      el.classList.toggle('active', (i === 2 && S.roster[S.you]?.cls === 'gunner' && (meP[8] & 4)) || (i === 1 && S.roster[S.you]?.cls === 'tank' && (meP[8] & 2)));
    }
  }
  renderParty(s);
}
function renderParty(s = S.lastSnap) {
  const box = $('party');
  const ids = Object.keys(S.roster).map(Number);
  box.innerHTML = ids.map((id) => {
    const r = S.roster[id], p = s?.pm.get(id);
    const st = p ? p[6] : 0;
    const hp = p ? 100 * p[3] / p[4] : 100;
    const stTxt = st === 1 ? `<div class="st">À TERRE — ${Math.max(0, 60 - (p[11] || 0))} s · réanimation ${Math.round(100 * Math.min(1, p[9]))}%</div>` : st === 2 ? `<div class="st">K.O. (${p[9]} s)</div>` : '';
    return `<div class="pm ${st === 1 ? 'down' : st === 2 ? 'dead' : ''}"><img src="assets/img/class_${r.cls}.png"><div class="info"><div class="nm" style="color:${nameColor(id)}">${esc(r.name)}${id === S.you ? ' (vous)' : ''} <small>niv ${p ? p[7] : 1}</small></div><div class="bar"><div style="width:${hp}%;background:${hp < 30 ? '#ff5d5d' : ''}"></div></div>${stTxt}</div></div>`;
  }).join('');
}
// l'emplacement n utilise-t-il l'alternative ? (même règle que le serveur : la dernière apprise ou celle choisie)
function altOn(me, n) { const t = me?.tal || {}; return !!t['b' + n]; } // second sort de la touche n (choix exclusif dans l'arbre)
function slotDef(c, n) { // emplacement n (1..3) : sort de base ou compétence alternative choisie dans l'arbre
  const alt = altOn(S.me, n) && c.talents.find((t) => t.id === 'b' + n);
  return alt ? { icon: alt.icon, name: alt.name } : { icon: c.icons[n - 1], name: c.anames[n - 1] };
}
function buildAbilities() {
  const cls = S.roster[S.you]?.cls || S.selCls;
  const c = S.classes[cls];
  const rAlt = !!(S.me?.tal?.r1 && c.rmbAlt); // second sort de clic droit choisi dans l'arbre
  S.abKey = cls + (rAlt ? 'R' : 'r') + [1, 2, 3].map((n) => (altOn(S.me, n) ? 'b' : 'a')).join('');
  const defs = [
    { key: 'LMB', icon: `class_${cls}`, name: c.abil[0] },
    rAlt ? { key: 'RMB', icon: c.rmbAlt[2], name: c.rmbAlt[0] } : { key: 'RMB', icon: c.rmbIcon, name: c.abil[1] },
    ...[1, 2, 3].map((n) => ({ key: String(n), ...slotDef(c, n) })),
  ];
  $('abilities').innerHTML = defs.map((d, i) => `<div class="ab" id="ab${i}" data-tip="${esc(d.name)}"><img src="assets/img/${d.icon}.png"><span class="key">${d.key === 'LMB' ? '🖱G' : d.key === 'RMB' ? '🖱D' : d.key}</span><div class="cdo"></div><div class="cdt"></div></div>`).join('');
  for (const el of document.querySelectorAll('[data-tip]')) {
    el.onmouseenter = (e) => { const t = $('tooltip'); t.textContent = el.dataset.tip; t.classList.remove('hidden'); const r = el.getBoundingClientRect(); t.style.left = r.left + 'px'; t.style.top = (r.top - 34) + 'px'; };
    el.onmouseleave = () => $('tooltip').classList.add('hidden');
  }
}
// ---- buffs : icônes en bas à droite de la barre de sorts, détail au survol (bonus personnels et alliés, malus en rouge)
const BUFFS = [ // [bit du joueur, icône, nom, détail, malus ?]
  [131072, 'deco_sandwall', 'À couvert', 'Abrité derrière un obstacle bas : 3 crachats sur 4 qui le frôlent sont arrêtés. Les obus de mortier passent par-dessus.'],
  [524288, 'icon_st_sight', 'Très haut', 'Tour de guet posée sur une falaise : les deux hauteurs se cumulent, la vision est encore multipliée par 1,4.'],
  [16, 'icon_st_sight', 'Position surélevée', '+40 % de vision, +30 % de portée et +15 % de dégâts ; hors d’atteinte des larves au corps à corps.'],
  [32768, 'icon_revive', 'Invincible', 'Vous venez d’être relevé : aucun dégât pendant 5 s.'],
  [262144, 'icon_angel', 'Ange gardien', 'Vous ne pouvez pas tomber à terre (il vous reste au moins 1 PV).'],
  [1, 'icon_bubble', 'Bouclier', 'Un bouclier absorbe les dégâts jusqu’à épuisement.'],
  [2, 'icon_shield', 'Bouclier du Rempart', '−65 % de dégâts subis.'],
  [1024, 'icon_anchor', 'Ancrage', 'Inamovible, −40 % de dégâts subis ; attire les larves.'],
  [65536, 'icon_shieldwave', 'Protection des émetteurs', 'Les émetteurs du Radiologue réduisent vos dégâts subis (−25 %, plus dans le triangle).'],
  [2048, 'icon_amplify', 'Amplification des émetteurs', 'Les émetteurs du Radiologue augmentent vos dégâts (+25 %, plus dans le triangle).'],
  [4, 'icon_burst', 'Rafale', 'Cadence de tir ×2,5.'],
  [4096, 'icon_surge', 'Surpuissance', 'Puissance maximale : cœur de réacteur, grand œuvre ou surcharge en cours.'],
  [64, 'icon_syringe', 'Adrénaline', '+35 % de vitesse de déplacement, −26 % de recharge des sorts.'],
  [128, 'icon_st_pow', 'Stéroïde', '+40 % de dégâts, mais +15 % de dégâts subis (sans sérum).'],
  [256, 'icon_antidote', 'Anesthésiant', '−50 % de dégâts subis, −25 % de vitesse.'],
  [8192, 'icon_st_spd', 'Fatigue', 'Contrecoup de l’adrénaline : −20 % de vitesse.', true],
  [512, 'icon_slam', 'Étourdi', 'Vous ne pouvez ni bouger ni attaquer.', true],
];
// Pharmacologue : le produit chargé (celui que la prochaine fléchette injecte), toujours affiché en premier
const PRODUCTS = [['icon_syringe', 'Adrénaline', '#ff6b6b', 'vitesse et cadence, puis fatigue'],
  ['icon_st_pow', 'Stéroïde', '#5aa0ff', '+40 % de dégâts'], ['icon_antidote', 'Anesthésiant', '#7dff8a', '−50 % de dégâts subis mais plus lent']];
let buffKey = '';
function renderBuffs(fl, prod = -1) {
  const key = fl + ':' + prod;
  if (key === buffKey) return;
  buffKey = key;
  const pr = PRODUCTS[prod];
  $('buffs').innerHTML = (pr ? `<div class="buff prod" style="border-color:${pr[2]};box-shadow:0 0 8px ${pr[2]}"><img src="assets/img/${pr[0]}.png"><span class="pdot" style="background:${pr[2]}"></span><div class="btip"><b style="color:${pr[2]}">Produit chargé : ${esc(pr[1])}</b><br>Votre prochaine fléchette l’injecte à l’allié touché (${esc(pr[3])}). Touche F pour changer.</div></div>` : '') +
    BUFFS.filter((b) => fl & b[0]).map(([, ic, nm, ds, bad]) =>
    `<div class="buff${bad ? ' bad' : ''}"><img src="assets/img/${ic}.png" onerror="this.style.visibility='hidden'"><div class="btip"><b>${esc(nm)}</b><br>${esc(ds)}</div></div>`).join('');
}
function updateMeHud() {
  const m = S.me;
  $('xpFill').style.width = (100 * m.xp / m.xpn) + '%';
  {
    const meP = S.lastSnap?.pm.get(S.you), cls = S.roster[S.you]?.cls, v = meP ? meP[12] || 0 : 0, sp = $('special');
    const TXT = {
      bioreactor: () => `Pression <b style="color:${v > 90 ? '#ff3c3c' : v > 70 ? '#ff9a4d' : '#7fd7ff'}">${v}%</b>${v > 70 ? ' · PUISSANCE' : ''}`,
      pyro: () => {
        const f = v % 1000, dry = v >= 1000, c = dry ? '#ff3c3c' : f < 30 ? '#ff9a4d' : '#ffc84d';
        return `Combustible <span class="fuelbar"><i style="width:${f}%;background:${c}"></i></span> <b style="color:${c}">${f}%</b>${dry ? ' · À SEC' : ''}`;
      },
      alchemist: () => `Fiole : <b style="color:${['#ff5d4d', '#4d9bff', '#5dd65d'][v]}">${['ROUGE', 'BLEUE', 'VERTE'][v]}</b> (touche F pour changer)`,
      pharma: () => `Produit : <b style="color:${['#ff6b6b', '#5aa0ff', '#7dff8a'][v]}">${['Adrénaline', 'Stéroïde', 'Anesthésiant'][v]}</b> (touche F pour changer)`,
      radio: () => `Mode des émetteurs : <b style="color:${['#ff6b6b', '#5aa0ff', '#e6e678'][v]}">${['Amplification', 'Protection', 'Brouillage'][v]}</b>`,
      geneticist: () => `Larves converties : <b style="color:#7dff8a">${(m.conv || [0, 3])[0]} / ${(m.conv || [0, 3])[1]}</b> · une larve marquée (clic droit) qui meurt dans les 8 s rejoint votre camp`,
    }[cls];
    sp.classList.toggle('hidden', !TXT);
    if (TXT) sp.innerHTML = TXT();
  }
  $('tpts').textContent = m.pts > 0 ? '+' + m.pts : '';
  $('talBtn').classList.toggle('glow', m.pts > 0);
  $('talBtn').textContent = m.pts > 0 ? `Talents (Tab) · ${m.pts} point${m.pts > 1 ? 's' : ''}` : 'Talents (Tab)';
  { const cls = S.roster[S.you]?.cls; if (cls && S.abKey !== cls + (m.tal?.r1 && S.classes[cls]?.rmbAlt ? 'R' : 'r') + [1, 2, 3].map((n) => (altOn(m, n) ? 'b' : 'a')).join('')) buildAbilities(); }
  for (let i = 0; i < 5; i++) {
    const el = document.getElementById('ab' + i);
    if (!el) continue;
    const locked = i === 1 ? !(m.tal.r0 || m.tal.r1) : i >= 2 && !m.tal['a' + (i - 1)] && !m.tal['b' + (i - 1)];
    el.classList.toggle('locked', locked);
    const cd = m.cd[i], max = m.cdm[i];
    el.querySelector('.cdo').style.setProperty('--p', (cd > 0 && i > 0 ? 100 * cd / max : 0) + '%');
    el.querySelector('.cdt').textContent = cd > 0.05 && i > 0 ? (cd < 10 ? cd.toFixed(1) : Math.ceil(cd)) : '';
  }
  if (S.talentsOpen) renderTalents();
  if (S.rts) renderRts();
}

// ------------------------------------------------------------------ talents
// arbre de talents : chaque rang est une case ; un talent enfant part d'un rang précis de son parent (embranchement)
// la vue se déplace en glissant (clic maintenu) et se zoome à la molette
const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI'];
const reqList = (t) => (t.req ? (Array.isArray(t.req) ? t.req : [t.req]) : []);
function talCheck(t, tal, lvl, tree) { // même règle que le serveur (tal_ok) ; renvoie '' si le rang suivant est prenable, sinon la raison
  const r = tal[t.id] || 0, nm = (id) => tree.find((q) => q.id === id)?.name || id;
  if (r >= t.max) return 'max';
  if (t.excl && (tal[t.excl] || 0) > 0) return `Exclusif avec ${nm(t.excl)}`;
  if (lvl < (t.lvl || 1)) return `Niveau ${t.lvl} requis`;
  const rq = reqList(t);
  if (rq.length && !rq.some((q) => (tal[q] || 0) >= (t.reqr || 1))) return `Requiert ${rq.map(nm).join(' ou ')}${(t.reqr || 1) > 1 ? ' rang ' + t.reqr : ''}`;
  if (t.need && !t.need.some((q) => (tal[q] || 0) > 0)) return `Requiert ${t.need.map(nm).join(' ou ')}`;
  return '';
}
const TV = { x: 30, y: 20, z: 1, w: 0, h: 0, drag: null }; // vue de l'arbre (déplacement / zoom)
function applyTalView() {
  const inner = document.querySelector('#talGrid .tinner');
  if (inner) inner.style.transform = `translate(${TV.x}px,${TV.y}px) scale(${TV.z})`;
}
function renderTalents() {
  const cls = S.roster[S.you]?.cls;
  if (!cls || !S.me) return;
  const tree = S.classes[cls].talents, tal = S.me.tal;
  const lvl = S.lastSnap?.pm.get(S.you)?.[7] || 1;
  { const ci = CLASS_INFO[cls]; const dh = (ci ? `<b>${esc(ci.role)}</b> · ${esc(ci.desc)}` : '') + (CLASS_EXTRA[cls] || ''); const td = $('talDesc'); if (td.dataset.cls !== cls) { td.dataset.cls = cls; td.innerHTML = dh; } }
  $('talPts').innerHTML = `— <b class="tcls">${esc(CLASS_INFO[cls]?.name || cls)}</b> — ${S.me.pts} point${S.me.pts > 1 ? 's' : ''} disponible${S.me.pts > 1 ? 's' : ''}`;
  // arbre « classique » : tronc commun au centre (de bas en haut), choix de sorts de part et d'autre, branches qui montent.
  // Chaque talent a une place [colonne, étage] donnée par le serveur ; ses rangs sont des cases côte à côte.
  const BW = 60, BS = 68, RH = 118, HDR = 22, TOP = 16;
  const hand = tree.some((t) => t.pos); // arbre placé à la main par le serveur (Gunner) : positions [x du centre, étage]
  const rowOf = (t) => (t.pos ? t.pos[1] : t.lay[1]);
  const maxRow = Math.max(...tree.map(rowOf));
  const rank = (id) => tal[id] || 0;
  const visible = (t) => { const p = reqList(t); return !p.length || p.some((q) => rank(q) >= (t.reqr || 1)) || rank(t.id) > 0; };
  const nm = (id) => tree.find((q) => q.id === id)?.name || id;
  const wOf = (t) => (t.max - 1) * BS + BW;
  // placement : tronc au centre ; chaque branche s'étend horizontalement vers l'extérieur, à son étage
  // (placement automatique : seulement pour les arbres sans positions données par le serveur)
  const auto = hand ? [] : tree;
  const TW = Math.max(BW, ...auto.filter((t) => !t.lay[0]).map(wOf)) / 2, GAP0 = 110, GAP = 120;
  const off = {}; // id -> [côté, distance du centre au bord intérieur]
  const groups = {};
  for (const t of auto) if (t.lay[0]) (groups[t.lay[1] + ':' + Math.sign(t.lay[0])] ||= []).push(t);
  let ext = TW;
  for (const g of Object.values(groups)) {
    let o = TW + GAP0;
    for (const t of g.sort((a, b) => Math.abs(a.lay[0]) - Math.abs(b.lay[0]))) { off[t.id] = [Math.sign(t.lay[0]), o]; o += wOf(t) + GAP; }
    ext = Math.max(ext, o - GAP);
  }
  const CX0 = hand ? 40 - Math.min(...tree.map((t) => t.pos[0] - wOf(t) / 2)) : ext + 40;
  const geo = (t) => {
    const w = wOf(t), y = TOP + (maxRow - rowOf(t)) * RH + HDR;
    if (t.pos) return { x: CX0 + t.pos[0] - w / 2, y, w, mir: !!t.mir };
    if (!t.lay[0]) return { x: CX0 - w / 2, y, w, mir: false };
    const [sd, o] = off[t.id];
    return { x: sd > 0 ? CX0 + o : CX0 - o - w, y, w, mir: sd < 0 }; // à gauche, les rangs vont aussi vers l'extérieur (rang I près du tronc)
  };
  const boxX = (g, k) => (g.mir ? g.x + g.w - BW - (k - 1) * BS : g.x + (k - 1) * BS);
  const pos = {};
  let svg = '', nodes = '';
  const closed = (t) => t.excl && rank(t.excl) > 0; // choix : l'autre sort a été pris
  for (const t of tree) {
    const g = geo(t);
    pos[t.id] = g;
    if (!visible(t)) continue; // pas encore atteignable : seul un pointillé signale la suite (voir plus bas)
    const { x, y } = g;
    const r = rank(t.id), off_ = closed(t), why = off_ ? 'fermé' : talCheck(t, tal, lvl, tree), can = !why && S.me.pts > 0;
    const tag = t.base ? 'Acquis' : off_ ? 'Fermé' : t.choice && !r ? 'Au choix' : t.evo ? 'Évolution' : '';
    // titre : sur une branche, limité à la largeur de la case + l'écart (le nom complet est dans l'info-bulle)
    const side = t.pos ? t.pos[0] !== 0 : !!t.lay[0];
    const hw = side ? g.w + GAP - 14 : 340;
    nodes += `<div class="trow-h${off_ ? ' off' : ''}${t.evo ? ' evo' : ''}${t.choice ? ' alt' : ''}${side ? ' clip' : ''}" title="${esc(t.name)}" style="left:${g.mir ? x + g.w - hw : x}px;top:${y - HDR}px;width:${hw}px;${g.mir ? 'text-align:right' : ''}">${esc(t.name)} <small>${r}/${t.max}</small>${tag ? ` <i>${esc(tag)}</i>` : ''}</div>`;
    for (let k = 1; k <= t.max; k++) {
      const st = k <= r ? 'own' : k === r + 1 ? (can ? 'can' : 'next') : 'future';
      const lockTxt = off_ ? `<br><b class="why">🔒 Choix fait : ${esc(nm(t.excl))}</b>` : k === r + 1 && why && why !== 'max' ? `<br><b class="why">🔒 ${esc(why)}</b>` : k === r + 1 && !why && S.me.pts <= 0 ? '<br><b class="why">Aucun point disponible</b>' : '';
      const act = /^(l0|r[01]|[ab][123])$/.test(t.id); // sort actif (clic gauche/droit, touches 1 à 3)
      nodes += `<div class="tal rbox ${st}${off_ ? ' off' : ''}${t.evo ? ' evo' : ''}${t.choice ? ' alt' : ''}${act ? ' act' : ''}"${t.excl && !r ? ' data-excl="1"' : ''} data-id="${t.id}" style="left:${boxX(g, k)}px;top:${y}px">` +
        `<img src="assets/img/${t.icon || 'class_' + cls}.png" onerror="this.style.visibility='hidden'"><span class="rn">${t.max > 1 ? ROMAN[k - 1] : ''}</span>${act ? `<span class="tkey">${t.id === 'l0' ? 'G' : t.id[0] === 'r' ? 'D' : t.id[1]}</span>` : ''}` +
        `<div class="tdesc"><b>${esc(t.name)}${t.max > 1 ? ' ' + ROMAN[k - 1] : ''}</b><br>${esc(t.desc)}${lockTxt}</div></div>`;
    }
  }
  // liens : dans le tronc, vertical ; du tronc vers un choix, un coude par l'espace au-dessus du talent qui l'ouvre ;
  // dans une branche, horizontal d'un talent au suivant. Chaque choix a son étage : aucun lien n'en croise un autre.
  for (const t of tree) {
    const q = reqList(t)[0];
    if (!q || !pos[q]) continue;
    const P = pos[q], C = pos[t.id], par = tree.find((o) => o.id === q), k = Math.min(t.reqr || 1, par?.max || 1);
    const pbx = boxX(P, k);
    if (!visible(t)) { // suite cachée : petit pointillé à partir de la case d'où elle partira
      if (!visible(par)) continue;
      if (rowOf(t) === rowOf(par)) { const sx = P.mir ? pbx - 4 : pbx + BW + 4, dx = P.mir ? -14 : 14; svg += `<path class="stub" d="M${sx},${P.y + BW / 2} L${sx + dx},${P.y + BW / 2}"/><circle class="stubdot" cx="${sx + dx * 1.4}" cy="${P.y + BW / 2}" r="3.5"/>`; }
      else svg += `<path class="stub" d="M${pbx + BW / 2},${P.y - HDR - 2} L${pbx + BW / 2},${P.y - HDR - 14}"/><circle class="stubdot" cx="${pbx + BW / 2}" cy="${P.y - HDR - 19}" r="3.5"/>`;
      continue;
    }
    let d;
    if (t.pos && par.pos) { // arbre placé à la main : même rangée → horizontal ; case entièrement à gauche ou à droite → depuis
      // le flanc ; sinon → du rang requis vers le haut. (Placement vérifié pour qu'aucun lien n'en croise un autre.)
      const cb = boxX(C, 1) + BW / 2;
      if (t.pos[1] === par.pos[1]) { const yy = C.y + BW / 2; d = C.x > P.x ? `M${pbx + BW},${yy} L${C.x - 7},${yy}` : `M${pbx},${yy} L${C.x + C.w + 7},${yy}`; }
      else if (C.x + C.w < P.x) { const yy = P.y + BW / 2; d = `M${P.x},${yy} L${cb},${yy} L${cb},${C.y + BW + 7}`; }
      else if (C.x > P.x + P.w) { const yy = P.y + BW / 2; d = `M${P.x + P.w},${yy} L${cb},${yy} L${cb},${C.y + BW + 7}`; }
      else { const bx = pbx + BW / 2, my = C.y + BW + 12; d = `M${bx},${P.y} L${bx},${my} L${cb},${my} L${cb},${C.y + BW + 7}`; }
    } else if (t.lay[1] === par.lay[1]) { // dans une branche : du rang requis vers la case suivante, à l'horizontale
      const sx = P.mir ? pbx : pbx + BW, ex = C.mir ? C.x + C.w + 7 : C.x - 7, yy = C.y + BW / 2;
      d = `M${sx},${yy} L${ex},${yy}`;
    } else if (!par.lay[0] && t.lay[0]) { // du tronc vers un choix : part du flanc de la case du tronc, hors de la colonne du tronc
      const sx = t.lay[0] < 0 ? P.x : P.x + P.w, yy = P.y + BW / 2, cb = boxX(C, 1) + BW / 2;
      d = `M${sx},${yy} L${cb},${yy} L${cb},${C.y + BW + 7}`;
    } else { // dans le tronc : coude juste sous la case suivante
      const bx = pbx + BW / 2, by = P.y - HDR, cb = boxX(C, 1) + BW / 2, my = C.y + BW + 10;
      d = `M${bx},${by} L${bx},${my} L${cb},${my} L${cb},${C.y + BW + 7}`;
    }
    const on = rank(q) >= k && !closed(t);
    // pris : doré plein ; disponible (un point à placer) : flux lumineux animé ; ouvert mais sans point : doré pointillé
    const st = !on ? '' : rank(t.id) > 0 ? 'on' : (S.me.pts > 0 && !talCheck(t, tal, lvl, tree)) ? 'avail' : 'open';
    if (st === 'avail') svg += `<path class="glow" d="${d}"/>`;
    svg += `<path class="under" d="${d}"/><path class="${st}${closed(t) ? ' off' : ''}" marker-end="url(#${st === 'avail' ? 'tarrAv' : on ? 'tarrOn' : 'tarr'})" d="${d}"/>`;
  }
  const right = hand ? CX0 + Math.max(...tree.map((t) => t.pos[0] + wOf(t) / 2)) + 40 : 2 * CX0, bottom = TOP + (maxRow + 1) * RH + 10;
  TV.rootX = CX0; TV.rootY = TOP + maxRow * RH + HDR + BW; // bas du clic gauche (pied du tronc) : point de départ de la vue
  TV.w = right; TV.h = bottom;
  const defs = '<defs>' + [['tarr', 'rgba(160,200,210,.75)'], ['tarrOn', '#ffd34d'], ['tarrAv', '#b8ff6a']].map(([id, c]) =>
    `<marker id="${id}" viewBox="0 0 10 10" refX="2" refY="5" markerWidth="4" markerHeight="4" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L10,5 L0,10 z" style="fill:${c};stroke:none"/></marker>`).join('') + '</defs>';
  const html = `<div class="tinner" style="width:${TV.w}px;height:${TV.h}px"><svg class="tlinks" width="${TV.w}" height="${TV.h}">${defs}${svg}</svg>${nodes}</div>` +
    '<div class="tzoom"><button data-z="1.2">＋</button><button data-z="0.83">－</button><button data-z="0">⟲</button></div>';
  const g = $('talGrid');
  if (html !== S.talHtml) { S.talHtml = html; g.innerHTML = html; if (talTip.style.display === 'block') showTalTip(g.querySelector('.rbox:hover')); }
  if (!TV.fitted && S.talentsOpen) { TV.fitted = true; fitTalView(); return; } // premier affichage : vue de départ (zoom ×4, pied du tronc)
  applyTalView();
}
function fitTalView() { // vue de départ : zoom ×4 par rapport à l'arbre entier, centrée sur le pied du tronc (on monte en glissant)
  const g = $('talGrid'), W = g.clientWidth, H = g.clientHeight;
  if (!TV.w || !W) return;
  const whole = Math.min(W / TV.w, H / TV.h);
  TV.z = Math.max(0.3, Math.min(3, whole * 4));
  const rx = TV.rootX ?? TV.w / 2, ry = TV.rootY ?? TV.h;
  TV.x = W / 2 - rx * TV.z; TV.y = H - 40 - ry * TV.z;
  applyTalView();
}
function zoomTal(f, cx, cy) {
  const nz = Math.max(0.3, Math.min(3, TV.z * f));
  TV.x = cx - (cx - TV.x) * nz / TV.z; TV.y = cy - (cy - TV.y) * nz / TV.z; TV.z = nz;
  applyTalView();
}
$('talGrid').addEventListener('wheel', (e) => {
  e.preventDefault(); e.stopPropagation();
  const r = $('talGrid').getBoundingClientRect();
  zoomTal(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX - r.left, e.clientY - r.top);
}, { passive: false });
$('talGrid').addEventListener('pointermove', (e) => {
  if (!TV.drag) return;
  TV.x = TV.drag.x + e.clientX - TV.drag.mx; TV.y = TV.drag.y + e.clientY - TV.drag.my;
  if (Math.abs(e.clientX - TV.drag.mx) + Math.abs(e.clientY - TV.drag.my) > 4) $('talGrid').classList.add('panning');
  applyTalView();
});
const endTalDrag = () => { TV.drag = null; $('talGrid').classList.remove('panning'); };
// info-bulle de l'arbre : un seul élément flottant, toujours au premier plan (plus de description cachée derrière un titre ou une icône)
const talTip = document.createElement('div');
talTip.className = 'taltip'; document.body.appendChild(talTip);
function showTalTip(box) {
  const d = box?.querySelector('.tdesc');
  if (!d || TV.drag || !S.talentsOpen) { talTip.style.display = 'none'; return; }
  talTip.innerHTML = d.innerHTML; talTip.style.display = 'block';
  const r = box.getBoundingClientRect(), w = talTip.offsetWidth, h = talTip.offsetHeight;
  let x = r.left + r.width / 2 - w / 2, y = r.bottom + 8;
  if (y + h > innerHeight - 8) y = r.top - h - 8;
  talTip.style.left = Math.max(8, Math.min(innerWidth - w - 8, x)) + 'px'; talTip.style.top = Math.max(8, y) + 'px';
}
$('talGrid').addEventListener('pointerover', (e) => showTalTip(e.target.closest('.rbox')));
$('talGrid').addEventListener('pointerleave', () => { talTip.style.display = 'none'; });
$('talGrid').addEventListener('wheel', () => { talTip.style.display = 'none'; }, { passive: true });
$('talGrid').addEventListener('pointerup', endTalDrag);
$('talGrid').addEventListener('pointerleave', endTalDrag);
// sorts lancés en cloche : [emplacement, portée maximale, rayon d'impact]
const THROWS = { gunner: [1, 520, 125], cryo: [1, 520, 140], pyro: [1, 480, 110], alchemist: [0, 520, 90] };
function drawThrowMarker(now) {
  const cls = S.roster[S.you]?.cls, th = THROWS[cls], me = S.pred;
  if (!th || !me || !S.me || S.rts || (th[0] === 1 && !S.me.tal.r0 && !S.me.tal.r1)) return;
  const wm = screenToWorld(S.mouse.x, S.mouse.y), dx = wm.x - me.x, dy = wm.y - me.y, d = Math.hypot(dx, dy);
  const far = d > th[1], k = far ? th[1] / d : 1, tx = me.x + dx * k, ty = me.y + dy * k;
  ctx.save();
  if (far) { // au-delà de la portée : on montre la limite
    ctx.strokeStyle = 'rgba(255,170,80,.35)'; ctx.lineWidth = 3; ctx.setLineDash([10, 12]);
    ctx.beginPath(); ctx.arc(me.x, me.y, th[1], Math.atan2(dy, dx) - 0.5, Math.atan2(dy, dx) + 0.5); ctx.stroke();
  }
  ctx.setLineDash([8, 8]); ctx.lineDashOffset = -now / 60;
  ctx.strokeStyle = far ? 'rgba(255,170,80,.8)' : 'rgba(255,255,255,.28)'; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.arc(tx, ty, th[2], 0, 7); ctx.stroke();
  ctx.setLineDash([]); ctx.fillStyle = far ? 'rgba(255,170,80,.9)' : 'rgba(255,255,255,.6)';
  ctx.beginPath(); ctx.arc(tx, ty, 6, 0, 7); ctx.fill();
  ctx.restore();
}
function nearVendor() {
  const m = S.map;
  if (!m || !m.vendor || !S.pred) return false;
  return S.world.insideShop(S.pred.x, S.pred.y) && Math.hypot(S.pred.x - m.vendor[0], S.pred.y - m.vendor[1]) < m.vendorR;
}
function toggleShop(v) {
  S.shopOpen = v;
  $('shop').classList.toggle('hidden', !v);
  if (v) { S.shopHtml = ''; renderShop(); sfx.play('ui'); }
}
function renderShop() {
  const s = S.lastSnap;
  if (!s || !S.shopItems) return;
  const up = s.up || {}, cr = s.cr || 0;
  $('shopCr').textContent = cr;
  // arbre d'achat : chaque objet a une position [colonne, étage] et peut demander un autre objet à un certain niveau
  const CW = 196, RH = 156, BW = 176, BH = 128, by = (it) => it.pos || [0, 0];
  const cols = Math.max(...S.shopItems.map((it) => by(it)[0])) + 1, rows = Math.max(...S.shopItems.map((it) => by(it)[1])) + 1;
  const W = cols * CW, H = rows * RH + 34, X = (it) => by(it)[0] * CW + (CW - BW) / 2, Y = (it) => H - (by(it)[1] + 1) * RH + (RH - BH) / 2;
  const nm = Object.fromEntries(S.shopItems.map((it) => [it.id, it]));
  const open_ = (it) => !it.req || (up[it.req[0]] || 0) >= it.req[1];
  let svg = '';
  for (const it of S.shopItems) {
    if (!it.req || !nm[it.req[0]]) continue;
    const P = nm[it.req[0]], px = X(P) + BW / 2, py = Y(P), cx = X(it) + BW / 2, cy = Y(it) + BH, my = (py + cy) / 2;
    if (!open_(it)) { // comme dans l'arbre de talents : la suite reste cachée, un petit pointillé signale qu'elle existe
      if (open_(P)) svg += `<path class="stub" d="M${px},${py - 2} L${px},${py - 16}"/><circle cx="${px}" cy="${py - 22}" r="4"/>`;
      continue;
    }
    svg += `<path class="on" d="M${px},${py} L${px},${my} L${cx},${my} L${cx},${cy + 6}"/>`;
  }
  const BR = [['Fortifications', 0, 3], ['Garnison', 3, 5], ['Reconnaissance', 5, 6]].filter(([, c0]) => c0 < cols);
  const heads = BR.map(([n, c0, c1]) => `<div class="shead" style="left:${c0 * CW + 6}px;width:${(Math.min(c1, cols) - c0) * CW - 12}px">${n}</div>`).join('');
  const html = `<div class="stree" style="width:${W}px;height:${H}px"><svg width="${W}" height="${H}">${svg}</svg>${heads}` + S.shopItems.filter(open_).map((it) => {
    const lvl = up[it.id] || 0, max = it.cost.length, done = lvl >= max, cost = done ? 0 : it.cost[lvl];
    const pips = max > 1 ? `<div class="pips">${Array.from({ length: max }, (_, k) => `<i class="${k < lvl ? 'f' : ''}"></i>`).join('')}</div>` : '';
    const btn = done ? '<button disabled>Acheté</button>' : `<button data-buy="${it.id}" ${cr < cost ? 'disabled' : ''}>${cost} 🧪</button>`;
    const st = done ? 'done' : cr >= cost ? 'can' : '';
    return `<div class="sitem ${st}" title="${esc(it.desc)}" style="left:${X(it)}px;top:${Y(it)}px;width:${BW}px;height:${BH}px"><div class="sinfo"><b>${esc(it.name)}</b>${pips}<small>${esc(it.desc)}</small></div>${btn}</div>`;
  }).join('') + '</div>';
  if (html !== S.shopHtml) { S.shopHtml = html; $('shopList').innerHTML = html; }
}
// ---------------------------------------------------------------- vue stratégique (Gérant)
const UNIT_SPR = ['unit_rifle', 'unit_heavy', 'unit_cryo', 'unit_medic', 'unit_guard', 'unit_lab']; // index = type envoyé par le serveur
const UNIT_FALLBACK = [['class_gunner', 'saturate(.3) brightness(.9)'], ['class_tank', 'saturate(.4)'], ['class_cryo', 'saturate(.5)'], ['class_healer', 'saturate(.6)'], ['class_gunner', 'hue-rotate(185deg) saturate(.7)'], ['class_healer', 'saturate(.2) brightness(1.1)']];
const UNIT_TYPE_IDS = ['rifle', 'heavy', 'cryo', 'medic', 'guard', 'lab'];
const ARMORY_COST = [100, 240], ARMORY_TIME = [20, 30];
function supplyMul() { const t = S.me?.tal || {}; return t.a1 ? 1 - 0.15 * (1 + 0.25 * (t.a1p || 0)) : 1; } // Intendance
function nearSeat() {
  const o = S.map?.office;
  return !!(o && S.pred && Math.hypot(S.pred.x - o.seat[0], S.pred.y - o.seat[1]) < 90);
}
// anneaux au sol des émetteurs du Radiologue (1 amplification rouge, 2 protection bleue)
function radioRing(bits, x, y, rx, ry, now) {
  if (!bits) return;
  const pul = 0.55 + Math.sin(now / 150) * 0.2;
  if (bits & 1) { ctx.strokeStyle = `rgba(255,90,90,${pul})`; ctx.lineWidth = 2; ctx.setLineDash([6, 5]); ctx.beginPath(); ctx.ellipse(x, y, rx, ry, 0, 0, 7); ctx.stroke(); ctx.setLineDash([]); }
  if (bits & 2) { ctx.strokeStyle = `rgba(90,160,255,${pul})`; ctx.lineWidth = 3; ctx.beginPath(); ctx.ellipse(x, y, rx * 1.1, ry * 1.1, 0, 0, 7); ctx.stroke(); }
}
function drawUnit(u, x, y, now) {
  const [uid, ut, , , ua, uhp, uown] = u;
  const A = an('u' + uid);
  const dx = A.lx === undefined ? 0 : x - A.lx, dy = A.ly === undefined ? 0 : y - A.ly;
  A.lx = x; A.ly = y; A.ph = (A.ph || 0) + Math.hypot(dx, dy);
  const moving = Math.hypot(dx, dy) > 0.3;
  const H = 92 * CS();
  const sel = S.rts && S.rts.sel.has(uid), mine = uown === S.you;
  ctx.strokeStyle = sel ? '#7dff8a' : mine ? 'rgba(125,255,138,.45)' : 'rgba(200,220,255,.35)'; ctx.lineWidth = sel ? 3 : 2;
  ctx.beginPath(); ctx.ellipse(x, y, H * 0.32, H * 0.12, 0, 0, 7); ctx.stroke();
  radioRing(u[8], x, y, H * 0.42, H * 0.16, now);
  if (u[8] & 4) { ctx.strokeStyle = `rgba(160,220,255,${0.55 + Math.sin(now / 200) * 0.15})`; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.ellipse(x, y - H * 0.45, H * 0.38, H * 0.55, 0, 0, 7); ctx.stroke(); ctx.fillStyle = 'rgba(160,220,255,.12)'; ctx.fill(); } // bulle / cri de ralliement
  { const pc = [[8, '255,90,60'], [16, '255,220,80'], [32, '120,170,255']].filter(([bit]) => u[8] & bit); // produits du Pharmacologue
    pc.forEach(([, c], i) => { ctx.fillStyle = `rgb(${c})`; ctx.beginPath(); ctx.arc(x - (pc.length - 1) * 5 + i * 10, y - H - 22, 3.5, 0, 7); ctx.fill(); }); }
  let spr = UNIT_SPR[ut], filt;
  if (!IMG[spr]) { [spr, filt] = UNIT_FALLBACK[ut]; }
  const im = IMG[spr];
  if (im) { const w = im.width * H / im.height, bob = moving ? Math.abs(Math.sin(A.ph / 14)) * 3 : 0; drawSprite(spr, x, y - bob, w, { flip: Math.cos(ua) < 0, filter: filt }); }
  if (A.fire && now - A.fire < 80) { ctx.fillStyle = 'rgba(255,230,120,.9)'; ctx.beginPath(); ctx.arc(x + Math.cos(ua) * H * 0.45, y - H * 0.42 + Math.sin(ua) * 8, 5, 0, 7); ctx.fill(); }
  label(ut === 4 ? (u[7] ? 'Garde' : 'Garde (hors poste)') : (S.unitDefs?.find((d) => d.id === UNIT_TYPE_IDS[ut])?.name || 'Soldat'), x, y - H - 14, soldierColor(), 11);
  hpBar(x, y - H - 6, 36, uhp / 100, '#7dff8a', 4);
}
const RTS_ZMIN = 0.24; // vue stratégique : dézoom maximal par défaut
function rtsPan(now) {
  const R = S.rts, dt = Math.min(0.05, (now - (R.lt || now)) / 1000); R.lt = now;
  let vx = ((S.keys & 8) ? 1 : 0) - ((S.keys & 2) ? 1 : 0), vy = ((S.keys & 4) ? 1 : 0) - ((S.keys & 1) ? 1 : 0);
  if (S.mouse.x < 18) vx = -1; else if (S.mouse.x > VW - 18) vx = 1;
  if (S.mouse.y < 18) vy = -1; else if (S.mouse.y > VH - 18) vy = 1;
  const sp = 1100 / R.zoom;
  R.cam.x = Math.max(0, Math.min(S.map.w, R.cam.x + vx * sp * dt));
  R.cam.y = Math.max(0, Math.min(S.map.h, R.cam.y + vy * sp * dt));
}
// soldats commandables : ceux produits par le gérant + la garnison des tours de guet (sans propriétaire)
function myUnits() { return (S.lastSnap?.un || []).filter((u) => u[6] === S.you); } // les gardes des tours (sans propriétaire) sont autonomes
let RTS_VIEWERS = null;
function rtsStaticViewers(m) {
  if (RTS_VIEWERS) return RTS_VIEWERS;
  const V = [], add = (x, y, rad) => V.push({ id: 'st' + V.length, x, y, aim: 0, cone: false, high: true, rad });
  add(m.lab[0], m.lab[1], 900);
  if (m.office) add((m.office.rect[0] + m.office.rect[2]) / 2, (m.office.rect[1] + m.office.rect[3]) / 2, 450);
  if (m.shopRect) add((m.shopRect[0] + m.shopRect[2]) / 2, (m.shopRect[1] + m.shopRect[3]) / 2, 600);
  for (const g of m.gates) add(g.x, g.y, 520);
  for (const q of m.plateaus) if (q.kind === 'watch') add(q.c[0], q.c[1], 560);
  // le long des murailles : un point de vue tous les ~380 px (les segments sont courts, on cumule la distance)
  let acc = 1e9, last = null;
  for (const [ax, ay, bx, by] of m.wallSegs) {
    const L = Math.hypot(bx - ax, by - ay);
    if (last && Math.hypot(ax - last[0], ay - last[1]) > 60) acc = 1e9; // nouveau tronçon
    for (let d = 0; d <= L; d += 40) {
      const x = ax + (bx - ax) * (L ? d / L : 0), y = ay + (by - ay) * (L ? d / L : 0);
      if (acc >= 380) { add(x, y, 400); acc = 0; }
      acc += 40;
    }
    last = [bx, by];
  }
  return (RTS_VIEWERS = V);
}
function rtsMouseDown(e) {
  if (e.button === 0) S.rts.drag = { x0: e.clientX, y0: e.clientY, add: e.shiftKey };
  if (e.button === 2) {
    const wm = screenToWorld(e.clientX, e.clientY);
    const ids = [...S.rts.sel];
    if (ids.length) send({ t: 'rts_order', ids, x: wm.x, y: wm.y, mode: e.shiftKey ? 'amove' : 'move' }); // clic droit : aller d'abord au point (en tirant sur ce qui est à portée) ; Maj : attaque-déplacement
    else { send({ t: 'rts_rally', x: wm.x, y: wm.y }); announce('Point de ralliement défini', '#7dff8a'); }
  }
}
function rtsMouseUp(e) {
  const d = S.rts.drag; S.rts.drag = null;
  if (!d) return;
  const a = screenToWorld(Math.min(d.x0, e.clientX), Math.min(d.y0, e.clientY)), b = screenToWorld(Math.max(d.x0, e.clientX), Math.max(d.y0, e.clientY));
  if (!d.add) S.rts.sel.clear();
  const mine = myUnits();
  if (Math.abs(e.clientX - d.x0) < 6 && Math.abs(e.clientY - d.y0) < 6) {
    const wm = screenToWorld(e.clientX, e.clientY);
    const best = mine.reduce((acc, u) => { const dd = Math.hypot(u[2] - wm.x, u[3] - 25 - wm.y); return dd < (acc ? acc.d : 45 / Math.max(0.4, ZOOM)) ? { u, d: dd } : acc; }, null);
    if (best) S.rts.sel.add(best.u[0]);
  } else for (const u of mine) if (u[2] >= a.x && u[2] <= b.x && u[3] >= a.y && u[3] <= b.y) S.rts.sel.add(u[0]);
  renderRts();
}
function rtsKey(e) {
  if (e.code === 'KeyT') { send({ t: 'rts_order', ids: [...S.rts.sel], x: 0, y: 0, mode: 'hold' }); announce('Position tenue', '#7dff8a'); } // T : tenir (S sert à la caméra)
  if (e.code === 'Space') { for (const u of myUnits()) S.rts.sel.add(u[0]); renderRts(); e.preventDefault(); }
  if (e.code === 'KeyH') { S.rts.cam.x = S.map.lab[0]; S.rts.cam.y = S.map.lab[1]; }
  // groupes : Ctrl + chiffre = mémoriser la sélection ; chiffre = sélectionner le groupe (deux fois = centrer la caméra)
  // production : Maj + 1-5
  const g = /^(Digit|Numpad)([0-9])$/.exec(e.code);
  if (!g) return;
  const k = Number(g[2]);
  if (e.shiftKey) { const n = k - 1; if (n >= 0 && S.unitDefs?.[n]) send({ t: 'rts_prod', u: S.unitDefs[n].id }); e.preventDefault(); return; }
  S.groups = S.groups || {};
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault();
    S.groups[k] = [...S.rts.sel];
    announce(S.groups[k].length ? `Groupe ${k} : ${S.groups[k].length} soldat${S.groups[k].length > 1 ? 's' : ''}` : `Groupe ${k} vidé`, '#7dff8a');
    renderRts();
    return;
  }
  const alive = new Set(myUnits().map((u) => u[0]));
  const ids = (S.groups[k] || []).filter((id) => alive.has(id));
  if (!ids.length) return;
  S.groups[k] = ids;
  S.rts.sel = new Set(ids);
  const now = performance.now();
  if (S.lastGroupKey === k && now - S.lastGroupT < 400) { // double appui : la caméra va sur le groupe
    const us = myUnits().filter((u) => S.rts.sel.has(u[0]));
    S.rts.cam.x = us.reduce((a, u) => a + u[2], 0) / us.length; S.rts.cam.y = us.reduce((a, u) => a + u[3], 0) / us.length;
  }
  S.lastGroupKey = k; S.lastGroupT = now;
  renderRts();
}
function rtsGroupsHtml() {
  const alive = new Set(myUnits().map((u) => u[0]));
  const gs = Object.entries(S.groups || {}).map(([k, ids]) => [k, ids.filter((id) => alive.has(id)).length]).filter(([, n]) => n > 0);
  return gs.length ? ' · groupes ' + gs.map(([k, n]) => `<b class="grp">${k}</b>×${n}`).join(' ') : '';
}
function renderRts() {
  if (!S.rts || !S.unitDefs) return;
  const me = S.me || {}, tal = me.tal || {}, cr = S.lastSnap?.cr || 0;
  const q = me.q || [];
  const cur = q.length ? S.unitDefs.find((d) => d.id === q[0]) : null;
  const prog = cur ? Math.max(0, Math.min(1, 1 - (me.qt || 0) / cur.time)) : 0;
  const [alvl, aprog] = S.lastSnap?.arm || [0, -1], sm = supplyMul();
  const armBtn = aprog >= 0
    ? `<button class="armb" disabled><img src="assets/img/icon_armory.png" onerror="this.style.visibility='hidden'"><b>Centre d'armement</b><small>${alvl ? 'modernisation' : 'construction'} ${Math.round(aprog * 100)} %</small></button>`
    : alvl >= ARMORY_COST.length
      ? `<button class="armb" disabled><img src="assets/img/icon_armory.png" onerror="this.style.visibility='hidden'"><b>Centre d'armement</b><small>niveau ${alvl} (max)</small></button>`
      : `<button class="armb" data-build="1" ${cr < Math.round(ARMORY_COST[alvl] * sm) ? 'disabled' : ''} title="${alvl ? 'Moderniser : débloque les gardes blindés' : 'Construire entre les deux murailles : débloque les défenseurs du labo'}"><img src="assets/img/icon_armory.png" onerror="this.style.visibility='hidden'"><b>${alvl ? 'Moderniser' : 'Construire'} le centre d'armement</b><small>${Math.round(ARMORY_COST[alvl] * sm)} 🧪 · ${Math.round(ARMORY_TIME[alvl] * sm)} s</small></button>`;
  const html = `<div class="rts-head"><b>👔 Vue stratégique</b> · soldats ${me.nu ?? 0}/${me.cap ?? 6} · gardes ${(S.lastSnap?.un || []).filter((u) => u[6] === null).length} · sélection ${S.rts.sel.size} · 🧪 ${cr}${rtsGroupsHtml()}</div>
    <div class="rts-prod">${S.unitDefs.map((d, i) => {
      const lock = d.unlock === 'armory1' ? (alvl < 1 ? '🔒 centre d\'armement' : '') : d.unlock === 'armory2' ? (alvl < 2 ? '🔒 centre modernisé' : '') : d.unlock && !tal[d.unlock] ? '🔒 talent requis' : '';
      const cost = Math.round(d.cost * sm);
      return `<button data-u="${d.id}" ${lock || cr < cost ? 'disabled' : ''} title="${esc(d.name)}"><span class="k">⇧${i + 1}</span><img src="assets/img/${d.icon}.png" onerror="this.style.visibility='hidden'"><b>${esc(d.name)}</b><small>${lock || `${cost} 🧪 · ${Math.round(d.time * sm)} s`}</small></button>`;
    }).join('')}${armBtn}</div>
    <div class="rts-queue">${q.length ? `Production : <b>${esc(cur.name)}</b> <span class="bar"><i style="width:${prog * 100}%"></i></span> ${q.length > 1 ? '+' + (q.length - 1) + ' en file' : ''}` : 'Aucune production en cours'}</div>
    <div class="rts-help">Clic gauche / cadre : sélection · Clic droit : y aller d'abord, puis combattre (Maj : attaque-déplacement, ils poursuivent les larves en route) · sans sélection : point de ralliement · T : tenir · Espace : tout sélectionner · Ctrl+chiffre : créer un groupe, chiffre : le sélectionner (2× : y aller) · Maj+1-5 : produire · H : base · ZQSD / bords : caméra · E : se lever</div>`;
  if (html !== S.rtsHtml) { S.rtsHtml = html; $('rts').innerHTML = html; }
}
$('rts').addEventListener('pointerdown', (e) => {
  const b = e.target.closest('button[data-u]'); if (b && !b.disabled) { send({ t: 'rts_prod', u: b.dataset.u }); sfx.play('ui'); }
  const bb = e.target.closest('button[data-build]'); if (bb && !bb.disabled) { send({ t: 'rts_build' }); sfx.play('ui'); }
  e.stopPropagation();
});
function toggleTalents(v = !S.talentsOpen) {
  S.talentsOpen = v;
  $('talents').classList.toggle('hidden', !v);
  if (v) { renderTalents(); if (!TV.fitted && TV.rootX !== undefined) { TV.fitted = true; fitTalView(); } }
  else talTip.style.display = 'none';
}

function showEnd(m) {
  $('end').classList.remove('hidden');
  $('endTitle').textContent = m.win ? '🏆 Victoire !' : '💀 Le Bionolab est tombé';
  $('endTitle').style.color = m.win ? '#7dff8a' : '#ff5d5d';
  $('endSub').textContent = `Durée ${Math.floor(m.time / 60)} min ${m.time % 60} s · Menace atteinte : niveau ${m.threat}`;
  $('endTable').innerHTML = '<tr><th>Joueur</th><th>Classe</th><th>Niv</th><th>Larves</th><th>Dégâts</th><th>Soins</th><th>À terre</th></tr>' +
    m.results.map((r) => `<tr><td>${esc(r.name)}</td><td>${CLASS_INFO[r.cls].name}</td><td>${r.lvl}</td><td>${r.kills}</td><td>${r.dmg}</td><td>${r.heal}</td><td>${r.downs}</td></tr>`).join('');
}

// ------------------------------------------------------------------ entrées
const KEYMAP = { KeyW: 1, ArrowUp: 1, KeyA: 2, ArrowLeft: 2, KeyS: 4, ArrowDown: 4, KeyD: 8, ArrowRight: 8 };
let lastInput = 0, lastSent = '';
addEventListener('keydown', (e) => {
  if (!S.you) return;
  if (S.chatOpen) {
    if (e.key === 'Enter') { const v = $('chatin').value.trim(); if (v) send({ t: 'chat', m: v }); $('chatin').value = ''; closeChat(); }
    if (e.key === 'Escape') closeChat();
    return;
  }
  if (document.activeElement?.tagName === 'INPUT') return;
  if (S.escOpen && e.code !== 'Escape') return; // menu ouvert : on ne joue pas
  if (KEYMAP[e.code]) { S.keys |= KEYMAP[e.code]; e.preventDefault(); }
  if (e.repeat) return;
  const wm = screenToWorld(S.mouse.x, S.mouse.y);
  if (!S.rts && (e.code === 'Digit1' || e.code === 'Digit2' || e.code === 'Digit3' || e.code === 'Numpad1' || e.code === 'Numpad2' || e.code === 'Numpad3')) {
    send({ t: 'ab', s: 1 + Number(e.code.slice(-1)), mx: wm.x, my: wm.y });
  }
  if (e.code === 'Tab') { e.preventDefault(); toggleTalents(); }
  if (e.code === 'Escape') { if (S.talentsOpen) toggleTalents(false); else if (S.shopOpen) toggleShop(false); else toggleEsc(); }
  if (e.code === 'KeyG') send({ t: 'ping', x: wm.x, y: wm.y });
  if (e.code === 'KeyR') send({ t: 'giveup' });
  if (e.code === 'KeyF') send({ t: 'special' });
  if (e.code === 'KeyE') { if (S.shopOpen) toggleShop(false); else if (nearVendor()) toggleShop(true); else if (S.rts || nearSeat()) send({ t: 'sit' }); }
  if (S.rts) { rtsKey(e); }
  if (e.code === 'KeyM') { sfx.musicOff = !sfx.musicOff; announce(sfx.musicOff ? 'Musique coupée (M)' : 'Musique activée (M)', '#9fe0ff'); }
  if (e.code === 'F4') { setQuality(QUALS[(QUALS.indexOf(QUAL) + 1) % QUALS.length]); e.preventDefault(); }
  if (e.code === 'F3') { perfShow = !perfShow; $('perf').classList.toggle('hidden', !perfShow); e.preventDefault(); }
  if (e.key === 'Enter') { S.chatOpen = true; $('chatin').classList.remove('hidden'); $('chatin').focus(); S.keys = 0; e.preventDefault(); }
});
function closeChat() { S.chatOpen = false; $('chatin').classList.add('hidden'); $('chatin').blur(); }
addEventListener('keyup', (e) => { if (KEYMAP[e.code]) S.keys &= ~KEYMAP[e.code]; });
addEventListener('blur', () => { S.keys = 0; S.mouse.l = S.mouse.r = false; });
cv.addEventListener('mousemove', (e) => { S.mouse.x = e.clientX; S.mouse.y = e.clientY; });
cv.addEventListener('mousedown', (e) => {
  sfx.unlock();
  if (S.rts) { rtsMouseDown(e); return; }
  if (e.button === 0) S.mouse.l = true;
  if (e.button === 2) S.mouse.r = true;
  if (e.button === 1) { const wm = screenToWorld(e.clientX, e.clientY); send({ t: 'ping', x: wm.x, y: wm.y }); e.preventDefault(); }
});
addEventListener('mouseup', (e) => { if (S.rts && e.button === 0) rtsMouseUp(e); if (e.button === 0) S.mouse.l = false; if (e.button === 2) S.mouse.r = false; });
addEventListener('contextmenu', (e) => e.preventDefault());
mm.style.pointerEvents = 'auto';
mm.addEventListener('mousedown', (e) => {
  if (!S.map) return;
  const r = mm.getBoundingClientRect();
  const c = mmCenter();
  if (S.rts) { S.rts.cam.x = c.x - MM_RANGE / 2 + (e.clientX - r.left) / r.width * MM_RANGE; S.rts.cam.y = c.y - MM_RANGE / 2 + (e.clientY - r.top) / r.height * MM_RANGE; e.stopPropagation(); return; }
  send({ t: 'ping', x: c.x - MM_RANGE / 2 + (e.clientX - r.left) / r.width * MM_RANGE, y: c.y - MM_RANGE / 2 + (e.clientY - r.top) / r.height * MM_RANGE });
  e.stopPropagation();
});

function sendInput(now) {
  if (!S.you || S.phase !== 'play') return;
  const wm = screenToWorld(S.mouse.x, S.mouse.y);
  const blk = S.talentsOpen || S.escOpen;
  const o = { t: 'in', k: S.chatOpen || blk || S.rts ? 0 : S.keys, mx: Math.round(wm.x), my: Math.round(wm.y), l: S.mouse.l && !blk ? 1 : 0, r: S.mouse.r && !blk ? 1 : 0 };
  const meP = S.lastSnap?.pm.get(S.you);
  if (S.pred && meP && meP[6] === 0 && !(meP[8] & 8)) { o.px = Math.round(S.pred.x * 10) / 10; o.py = Math.round(S.pred.y * 10) / 10; }
  const key = JSON.stringify(o);
  const moving = o.k !== 0;
  if ((key !== lastSent && now - lastInput > 30) || (moving && now - lastInput > 33) || now - lastInput > 200) { send(o); lastSent = key; lastInput = now; }
}

// ------------------------------------------------------------------ rendu
let VW = 0, VH = 0, DPR = 1, ZOOM = 1, BASEZOOM = 1;
// caméra inclinée : le sol est écrasé verticalement (TK < 1), les objets debout restent droits.
// TMODE : 'g' = repère du sol (écrasé), 'u' = repère « debout » d'un objet posé en ITEM_Y0.
let TK = 0.55, TMODE = 'g', ITEM_Y0 = 0; // inclinaison verticale (écrasement du sol)
function upright(y0, fn) { // dessine fn() debout, ancré au point de sol d'ordonnée y0 (depuis le repère du sol)
  if (TK === 1 || TMODE === 'u') return fn();
  const m = ctx.getTransform();
  TMODE = 'u'; ITEM_Y0 = y0;
  if (S.world) { S.world.tk = TK; S.world.ty0 = y0; }
  ctx.scale(1, 1 / TK); ctx.translate(0, y0 * TK - y0);
  try { fn(); } finally { ctx.setTransform(m); TMODE = 'g'; if (S.world) S.world.tk = 1; }
}
const DEFAULT_ZOOM = 2.1; // dézoom maximal autorisé à la molette
const MM_SIZE = 210, MM_RANGE = 3400; // minimap locale : taille à l'écran (px) et largeur couverte (unités du monde)
// ---- qualité graphique : haute / moyenne / basse (auto si les FPS restent bas, F4 pour changer)
// modes graphiques : haute, moyenne, basse (sans ombres, lumières, météo ni détails du sol), minimale (en plus :
// résolution réduite, brouillard simplifié, ni traces au sol ni débris, peu de particules) pour les machines modestes
const QUALS = ['haute', 'moyenne', 'basse', 'minimale'];
let QUAL = 'haute', qualAuto = true, slowSince = 0, fastSince = 0, lastQualChange = 0, LOWQ = false, MINQ = false;
const qualDown = {}; // niveau -> instant où le mode automatique l'a quitté parce que trop lent (pas de va-et-vient)
let SHAKE_ON = true; // tremblements d'écran (désactivables dans le menu Échap)
try { SHAKE_ON = localStorage.getItem('bd_shake') !== '0'; } catch (e) { }
try { const q = localStorage.getItem('bd_quality'); if (QUALS.includes(q)) { QUAL = q; qualAuto = false; } } catch (e) { }
function setQuality(q, auto = false) {
  QUAL = q; LOWQ = q === 'basse' || q === 'minimale'; MINQ = q === 'minimale'; setFogQuality(q); resize();
  if (!auto) { qualAuto = false; try { localStorage.setItem('bd_quality', q); } catch (e) { } }
  announce(`Qualité graphique : ${q}${auto ? ' (réglée automatiquement, F4 pour changer)' : ''}`, '#9fe0ff');
}
function autoQuality(ts) {
  if (!qualAuto || !S.map) return;
  // trop lent (moins de 37 images/s pendant 4 s) : on descend d'un cran
  if (perfAvg > 27) { if (!slowSince) slowSince = ts; } else slowSince = 0;
  if (slowSince && ts - slowSince > 4000 && ts - lastQualChange > 6000 && QUAL !== 'minimale') {
    lastQualChange = ts; slowSince = 0; qualDown[QUAL] = ts; setQuality(QUALS[QUALS.indexOf(QUAL) + 1], true); return;
  }
  // très à l'aise (plus de 75 images/s pendant 20 s) : on remonte d'un cran, sauf si ce cran a été quitté il y a peu
  if (perfAvg < 13.3) { if (!fastSince) fastSince = ts; } else fastSince = 0;
  const up = QUALS[QUALS.indexOf(QUAL) - 1];
  if (up && fastSince && ts - fastSince > 20000 && ts - lastQualChange > 20000 && !(qualDown[up] && ts - qualDown[up] < 120000)) {
    lastQualChange = ts; fastSince = 0; setQuality(up, true);
  }
}
setFogQuality(QUAL); LOWQ = QUAL === 'basse' || QUAL === 'minimale'; MINQ = QUAL === 'minimale';
function resize() {
  DPR = QUAL === 'haute' ? Math.min(1.25, devicePixelRatio || 1) : QUAL === 'moyenne' ? 1 : QUAL === 'basse' ? 0.75 : 0.6;
  VW = innerWidth; VH = innerHeight;
  cv.width = VW * DPR; cv.height = VH * DPR;
  BASEZOOM = Math.max(0.6, Math.min(1.1, Math.min(VW / 1600, VH / 900)));
  ZOOM = BASEZOOM * (S.userZoom || 1);
  mm.width = MM_SIZE * DPR; mm.height = MM_SIZE * DPR; mm.style.width = MM_SIZE + 'px'; mm.style.height = MM_SIZE + 'px';
  if (S.map) buildMinimap();
}
addEventListener('resize', resize); resize();
addEventListener('wheel', (e) => {
  if (!S.map || e.target !== cv) return;
  if (S.rts) { S.rts.zoom = Math.max(RTS_ZMIN, Math.min(1.2, S.rts.zoom * (e.deltaY > 0 ? 0.9 : 1.1))); return; }
  S.userZoom = Math.max(DEFAULT_ZOOM, Math.min(3.2, S.userZoom * (e.deltaY > 0 ? 0.92 : 1.08)));
  resize();
}, { passive: true });
function screenToWorld(sx, sy) { return { x: (sx - VW / 2) / ZOOM + S.cam.x, y: (sy - VH / 2) / (ZOOM * TK) + S.cam.y }; }

const PAT = {};
let mapCanvas = null;
function mmCenter() { if (S.rts) return { x: S.rts.cam.x, y: S.rts.cam.y }; return S.pred ? { x: S.pred.x, y: S.pred.y } : { x: S.cam.x, y: S.cam.y }; }
function prepareMap() {
  for (const n of ['tile_grass', 'tile_sand', 'tile_path', 'tile_water', 'tile_floor']) {
    PAT[n] = IMG[n] ? ctx.createPattern(IMG[n], 'repeat') : null;
  }
  PAT.sea = IMG.tile_water ? ctx.createPattern((GROUND_FILTER ? tinted(IMG.tile_water, GROUND_FILTER) : IMG.tile_water), 'repeat') : null;
  S.world = new World({ ctx, IMG, drawSprite, shadow, hpBar, label, decoFilter: DECO_FILTER, decoVeil: DECO_VEIL }, S.map);
  S.fog = new Fog(S.map);
  S.ambient = new Ambient(S.map, IMG, tinted);
  S.an.clear(); S.corpses = []; S.seenL.clear();
  RTS_VIEWERS = null; GT.q = null; // caches liés à la carte (vision stratégique, tuiles de sol)
  // minimap statique
  const m = S.map;
  buildMinimap();
}
function buildMinimap() {
  const m = S.map;
  const k = (MM_SIZE * DPR) / MM_RANGE;
  mapCanvas = document.createElement('canvas');
  mapCanvas.width = Math.ceil(m.w * k); mapCanvas.height = Math.ceil(m.h * k);
  const c = mapCanvas.getContext('2d');
  const sx = mapCanvas.width / m.w, sy = mapCanvas.height / m.h;
  c.fillStyle = '#3d6b35'; c.fillRect(0, 0, mapCanvas.width, mapCanvas.height);
  c.fillStyle = '#d8c48a'; c.fillRect((m.shoreX - 500) * sx, 0, 500 * sx, mapCanvas.height);
  c.fillStyle = '#2a8fb0'; c.fillRect(m.shoreX * sx, 0, mapCanvas.width, mapCanvas.height);
  c.strokeStyle = '#a07c4c'; c.lineWidth = 3 * DPR; c.lineJoin = 'round';
  for (const pl of [m.trunk, ...m.branches, m.shopPath || [], m.armory?.path || []]) { c.beginPath(); pl.forEach(([x, y], i) => i ? c.lineTo(x * sx, y * sy) : c.moveTo(x * sx, y * sy)); c.stroke(); }
  c.strokeStyle = c.fillStyle = '#2a8fb0'; c.lineWidth = 2.5 * DPR; c.lineCap = 'round';
  for (const rv of m.rivers || []) { c.beginPath(); rv.pts.forEach(([x, y], i) => (i ? c.lineTo(x * sx, y * sy) : c.moveTo(x * sx, y * sy))); c.stroke(); const e_ = rv.hole || rv.pond; c.fillStyle = '#1a2a2a'; c.beginPath(); c.arc(e_[0] * sx, e_[1] * sy, Math.max(2, 3 * DPR), 0, 7); c.fill(); c.fillStyle = '#2a8fb0'; }
  c.fillStyle = '#6f6a55';
  for (const q of m.plateaus) { c.beginPath(); q.poly.forEach(([x, y], i) => (i ? c.lineTo(x * sx, y * sy) : c.moveTo(x * sx, y * sy))); c.fill(); }
  c.strokeStyle = '#cfcfcf'; c.lineWidth = 2 * DPR;
  for (const [ax, ay, bx, by] of m.wallSegs) { c.beginPath(); c.moveTo(ax * sx, ay * sy); c.lineTo(bx * sx, by * sy); c.stroke(); }
  c.strokeStyle = '#5a4632'; c.lineWidth = 2.5 * DPR;
  for (const [ax, ay, bx, by] of m.ridgeSegs || []) { c.beginPath(); c.moveTo(ax * sx, ay * sy); c.lineTo(bx * sx, by * sy); c.stroke(); }
  for (const bm of m.biomes || []) { const col = BIOME_TINT[bm.k]; if (col) { c.fillStyle = `rgba(${col})`; c.fillRect(bm.x0 * sx, 0, (bm.x1 - bm.x0) * sx, mapCanvas.height); } }
  if (m.shopRect) { const r = m.shopRect; c.fillStyle = '#e8c070'; c.fillRect(r[0] * sx, r[1] * sy, (r[2] - r[0]) * sx, (r[3] - r[1]) * sy); }
  const [x0, y0, x1, y1] = m.labRect;
  c.fillStyle = '#7fffe9'; c.fillRect(x0 * sx, y0 * sy, (x1 - x0) * sx, (y1 - y0) * sy);
  if (m.office) { const r = m.office.rect; c.fillRect(r[0] * sx, r[1] * sy, (r[2] - r[0]) * sx, (r[3] - r[1]) * sy); }
  c.font = `700 ${9 * DPR}px Fredoka, sans-serif`; c.fillStyle = '#ffffff'; c.textAlign = 'left';
  c.fillText('BIONOLAB', (x1 + 60) * sx, (m.lab[1] + 300) * sy);
}

const TINT = new Map();
export function tinted(im, filter) {
  let m = TINT.get(im);
  if (!m) { m = new Map(); TINT.set(im, m); }
  let c = m.get(filter);
  if (!c) {
    c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.filter = filter; g.drawImage(im, 0, 0);
    m.set(filter, c);
  }
  return c;
}
// décalage horizontal des pieds par rapport au centre de l'image (en px image, mis en cache)
function feetOff(name) {
  const im = IMG[name];
  if (!im) return 0;
  if (im._feet !== undefined) return im._feet;
  im._feet = 0;
  try {
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, im.width, im.height).data;
    let y1 = -1, y0 = -1;
    for (let y = im.height - 1; y >= 0 && y1 < 0; y--) for (let x = 0; x < im.width; x++) if (d[(y * im.width + x) * 4 + 3] > 40) { y1 = y; break; }
    for (let y = 0; y < im.height && y0 < 0; y++) for (let x = 0; x < im.width; x++) if (d[(y * im.width + x) * 4 + 3] > 40) { y0 = y; break; }
    if (y1 >= 0) {
      let sx = 0, n = 0;
      for (let y = Math.round(y1 - (y1 - y0) * 0.25); y <= y1; y++) for (let x = 0; x < im.width; x++) if (d[(y * im.width + x) * 4 + 3] > 40) { sx += x; n++; }
      if (n) im._feet = sx / n - im.width / 2;
    }
  } catch (e) { /* image non lisible */ }
  return im._feet;
}

function drawSprite(name, x, y, w, opts = {}) {
  if (TMODE === 'g' && TK !== 1) return upright(y, () => drawSprite(name, x, y, w, opts));
  const im = IMG[name];
  if (!im) { ctx.fillStyle = opts.fallback || '#f0f'; ctx.beginPath(); ctx.arc(x, y - w / 2, w / 2, 0, 7); ctx.fill(); return; }
  const h = w * im.height / im.width;
  ctx.save();
  ctx.translate(x, y);
  if (opts.rot !== undefined) ctx.rotate(opts.rot);
  if (opts.flip) ctx.scale(-1, 1);
  if (opts.sy) ctx.scale(1, opts.sy);
  if (opts.alpha !== undefined) ctx.globalAlpha = opts.alpha;
  const src = opts.filter ? tinted(im, opts.filter) : im;
  if (opts.center) ctx.drawImage(src, -w / 2, -h / 2, w, h);
  else ctx.drawImage(src, -w / 2, -h, w, h);
  ctx.restore();
}
function shadow() { /* ombres circulaires retirées */ }
function hpBar(x, y, w, frac, col = '#7dff8a', h = 6) {
  ctx.fillStyle = 'rgba(0,0,0,.6)'; ctx.fillRect(x - w / 2 - 1, y - 1, w + 2, h + 2);
  ctx.fillStyle = frac < 0.3 ? '#ff5d5d' : col; ctx.fillRect(x - w / 2, y, w * Math.max(0, frac), h);
}
function polyline(pl) { ctx.beginPath(); pl.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); }

// ---------------------------------------------------------------- sol : tuiles en cache
// Tout ce qui est statique (herbe, sable, détails, cour, chemins, touffes, plateaux, teintes de biome, sols intérieurs)
// est rendu une seule fois par tuile de 512 px monde, à une résolution adaptée au zoom ; chaque image ne fait plus
// que quelques drawImage. Près de la mer, la tuile a deux couches pour que l'eau animée reste entre les deux.
const GT = { size: 512, cache: new Map(), bytes: 0, MAX_BYTES: 110e6 };
function groundLevel() { const z = ZOOM * DPR; return z <= 0.55 ? 0.5 : z <= 1.1 ? 1 : z <= 1.7 ? 1.5 : 2; }
function groundStaticA(c, view) { // couche sous l'eau
  const m = S.map, [x0, y0, x1, y1] = view;
  c.fillStyle = PAT.tile_grass || '#4b7d3c'; c.fillRect(x0, y0, x1 - x0, y1 - y0);
  if (x1 > m.shoreX - 700) {
    const ys = Math.floor(y0 / 30) * 30;
    c.fillStyle = PAT.tile_sand || '#d8c48a';
    for (let k = 0; k < 6; k++) {
      c.globalAlpha = k === 5 ? 1 : 0.22;
      c.beginPath(); c.moveTo(x1 + 20, y0 - 30);
      for (let y = ys - 30; y <= y1 + 30; y += 30) {
        const bx = m.shoreX - 640 + k * 26 + Math.sin(y * 0.011 + k * 1.7) * 34 + Math.sin(y * 0.037 + k) * 14;
        c.lineTo(bx, y);
      }
      c.lineTo(x1 + 20, y1 + 30); c.closePath(); c.fill();
    }
    c.globalAlpha = 1;
    const wg = c.createLinearGradient(m.shoreX - 160, 0, m.shoreX + 60, 0);
    wg.addColorStop(0, 'rgba(90,70,40,0)'); wg.addColorStop(1, 'rgba(90,70,40,.35)');
    c.fillStyle = wg; c.fillRect(m.shoreX - 160, y0, 240, y1 - y0);
  }
}
function groundStaticB(c, view) { // couche au-dessus de l'eau
  const m = S.map;
  if (!LOWQ) S.world.drawGroundDetails(view, 0);
  S.world.drawCourt();
  c.lineCap = 'round'; c.lineJoin = 'round';
  c.strokeStyle = PAT.tile_path || '#9c7a4f';
  const runs = [];
  for (const pl of [m.trunk, ...m.branches, m.shopPath || [], m.armory?.path || []]) {
    let run = null;
    for (const pt of pl) {
      const vis = pt[0] > view[0] - 260 && pt[0] < view[2] + 260 && pt[1] > view[1] - 260 && pt[1] < view[3] + 260;
      if (vis) { if (!run) { run = []; runs.push(run); } run.push(pt); } else run = null;
    }
  }
  for (const [lw, al] of (QUAL === 'haute' ? [[214, 0.25], [192, 0.45], [172, 0.75], [150, 1]] : [[200, 0.45], [156, 1]])) {
    c.globalAlpha = al; c.lineWidth = lw;
    for (const r of runs) { polyline(r); c.stroke(); }
  }
  c.globalAlpha = 1;
  if (!LOWQ) { drawGroundVariation(c, view); S.world.drawBits(view, 0, QUAL === 'moyenne'); }
  drawRivers(c, view);
  S.world.drawPlateaus([view[0] - 300, view[1] - 300, view[2] + 300, view[3] + 400]);
  for (const bm of m.biomes || []) {
    const col = BIOME_TINT[bm.k];
    if (!col || bm.x1 < view[0] - 300 || bm.x0 > view[2] + 300) continue;
    const F = 260, y0v = view[1] - 50, hv = view[3] - view[1] + 100;
    c.fillStyle = `rgba(${col})`; c.fillRect(bm.x0 + F, y0v, Math.max(0, bm.x1 - bm.x0 - 2 * F), hv);
    for (const [a, b, inv] of [[bm.x0 - F, bm.x0 + F, false], [bm.x1 - F, bm.x1 + F, true]]) {
      const g = c.createLinearGradient(a, 0, b, 0), c0 = `rgba(${col.replace(/,[^,]*$/, ',0')})`, c1 = `rgba(${col})`;
      g.addColorStop(0, inv ? c1 : c0); g.addColorStop(1, inv ? c0 : c1);
      c.fillStyle = g; c.fillRect(a, y0v, b - a, hv);
    }
  }
  S.world.drawLabFloor();
}
// cours d'eau, étangs et ponts (statiques, rendus dans les tuiles de sol)
// géométrie d'une rivière (largeur variable) : normales, bords décalés, boîte englobante
function riverGeo(rv, RH) {
  if (rv._g) return rv._g;
  const P = rv.pts, n = P.length, W = rv.w || P.map(() => RH);
  const N = P.map((_, i) => { const a = P[Math.max(0, i - 1)], b = P[Math.min(n - 1, i + 1)]; const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [-(b[1] - a[1]) / l, (b[0] - a[0]) / l]; });
  const wob = (i, d, k) => d > 0 ? (Math.sin(i * 0.73 + d * 1.3 + k) * 0.55 + Math.sin(i * 1.91 + d * 0.7 - k) * 0.35) * d * 0.9 : 0; // bords irréguliers
  const edge = (k, d) => P.map(([x, y], i) => { const o = W[i] * k + d + wob(i, Math.abs(d), Math.sign(k)); return [x + N[i][0] * o, y + N[i][1] * o]; });
  const xs = P.map((p) => p[0]), ys = P.map((p) => p[1]);
  rv._g = { P, N, W, edge, bb: [Math.min(...xs) - 120, Math.min(...ys) - 120, Math.max(...xs) + 120, Math.max(...ys) + 120] };
  return rv._g;
}
const rhash = (i, k) => { const v = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453; return v - Math.floor(v); };
function drawRivers(c, view) {
  const m = S.map, RH = m.riverHalf || 50;
  for (const rv of m.rivers || []) {
    const g = riverGeo(rv, RH), [px, py, pr] = rv.hole || rv.pond;
    if (g.bb[2] < view[0] || g.bb[0] > view[2] || g.bb[3] < view[1] || g.bb[1] > view[3]) continue;
    // bande d'eau de demi-largeur W*k + d, prolongée par l'étang
    const band = (k, d) => {
      const L = g.edge(k, d), R = g.edge(-k, -d);
      c.beginPath(); L.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
      for (let i = R.length - 1; i >= 0; i--) c.lineTo(R[i][0], R[i][1]);
      c.closePath(); c.fill();
    };
    c.fillStyle = 'rgba(45,60,25,.35)'; band(1, 24);                 // herbe plus sombre et humide au bord
    c.fillStyle = 'rgba(60,45,25,.5)'; band(1, 17);                  // ombre de berge
    c.fillStyle = PAT.tile_sand || '#c9b27a'; band(1, 12);           // sable
    c.fillStyle = 'rgba(110,85,50,.45)'; band(1, 7);                 // sable mouillé
    c.fillStyle = 'rgba(70,52,30,.6)'; band(1, 3);                   // vase
    c.fillStyle = PAT.tile_water || '#2a8fb0'; band(1, 0);          // eau
    c.fillStyle = 'rgba(120,210,235,.22)'; band(1, 0);              // eau peu profonde (bords clairs)
    c.fillStyle = PAT.tile_water || '#2a8fb0'; band(0.78, 0);
    c.fillStyle = 'rgba(0,40,90,.24)'; band(0.45, 0);               // chenal profond
    // liseré d'écume contre les berges
    c.strokeStyle = 'rgba(235,250,255,.5)'; c.lineWidth = 2.5; c.lineJoin = 'round';
    for (const sd of [1, -1]) { c.beginPath(); g.edge(sd, -sd * 3).forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.stroke(); }
    // galets et touffes posés sur les berges (positions fixes, tirées de l'index)
    for (let i = 1; i < g.P.length - 1; i++) {
      for (const sd of [1, -1]) {
        const h = rhash(i, sd), h2 = rhash(i + 0.5, sd * 3);
        if (h > 0.62) continue;
        const off = g.W[i] + 5 + h2 * 9, along = (h - 0.3) * 30;
        const ax = g.N[i][1], ay = -g.N[i][0]; // tangente
        const x = g.P[i][0] + g.N[i][0] * off * sd + ax * along, y = g.P[i][1] + g.N[i][1] * off * sd + ay * along;
        if (x < view[0] - 30 || x > view[2] + 30 || y < view[1] - 30 || y > view[3] + 30) continue;
        if (h < 0.12) { // gros galet à moitié dans l'eau
          const r = 9 + h2 * 7, wx = g.P[i][0] + g.N[i][0] * (g.W[i] - 2) * sd, wy = g.P[i][1] + g.N[i][1] * (g.W[i] - 2) * sd;
          c.fillStyle = 'rgba(255,255,255,.35)'; c.beginPath(); c.ellipse(wx, wy + r * 0.45, r * 1.3, r * 0.45, 0, 0, 7); c.fill(); // écume autour
          c.fillStyle = '#7d786c'; c.beginPath(); c.ellipse(wx, wy, r, r * 0.72, h * 5, 0, 7); c.fill();
          c.fillStyle = 'rgba(120,150,70,.55)'; c.beginPath(); c.ellipse(wx - r * 0.2, wy - r * 0.3, r * 0.6, r * 0.3, 0, 0, 7); c.fill(); // mousse
          continue;
        }
        if (h < 0.4) { // galet
          const r = 4 + h2 * 6;
          c.fillStyle = 'rgba(40,30,20,.35)'; c.beginPath(); c.ellipse(x + 1.5, y + 2, r, r * 0.7, 0, 0, 7); c.fill();
          c.fillStyle = h2 > 0.5 ? '#9a968a' : '#857f72'; c.beginPath(); c.ellipse(x, y, r, r * 0.7, h * 3, 0, 7); c.fill();
          c.fillStyle = 'rgba(255,255,255,.35)'; c.beginPath(); c.ellipse(x - r * 0.25, y - r * 0.25, r * 0.4, r * 0.25, 0, 0, 7); c.fill();
        } else { // touffe d'herbe qui déborde sur la berge
          c.strokeStyle = h2 > 0.5 ? '#4f8a35' : '#3d7a2c'; c.lineWidth = 2; c.lineCap = 'round';
          for (let b = -2; b <= 2; b++) { c.beginPath(); c.moveTo(x + b * 2, y); c.quadraticCurveTo(x + b * 3, y - 6, x + b * 4.5, y - 10 - Math.abs(b) * -1); c.stroke(); }
        }
      }
    }
  }
  // gouffres : l'eau disparaît dans un trou bordé de rochers
  for (const rv of m.rivers || []) {
    if (!rv.hole || !IMG.deco_sinkhole) continue;
    const [hx, hy, hr] = rv.hole, w = hr * 2.7, h = w * IMG.deco_sinkhole.height / IMG.deco_sinkhole.width;
    if (hx + w < view[0] || hx - w > view[2] || hy + h < view[1] || hy - h > view[3]) continue;
    c.drawImage(IMG.deco_sinkhole, hx - w / 2, hy - h / 2, w, h);
  }
  for (const b of m.bridges || []) {
    if (b.x < view[0] - 300 || b.x > view[2] + 300 || b.y < view[1] - 300 || b.y > view[3] + 300) continue;
    const hl = b.l / 2, w = b.w, rot = Math.atan2(b.dy, b.dx);
    const deck = (ox, oy, fill) => { c.save(); c.translate(b.x + ox, b.y + oy); c.rotate(rot); c.fillStyle = fill; c.fillRect(-hl, -w, b.l, w * 2); c.restore(); };
    deck(4, 26, 'rgba(0,30,50,.30)');                                                       // ombre portée sur l'eau
    for (let k = 14; k > 0; k -= 2) deck(0, k, k > 8 ? '#3e2410' : '#4f2f15');                // épaisseur du tablier (face visible)
    c.save(); c.translate(b.x, b.y); c.rotate(rot);
    c.fillStyle = '#8a5a2e'; c.fillRect(-hl, -w, b.l, w * 2);                              // tablier
    for (let x = -hl; x < hl; x += 17) { c.fillStyle = ((x / 17) | 0) % 2 ? '#a06a38' : '#966232'; c.fillRect(x + 1, -w + 4, 15, w * 2 - 8); }
    c.strokeStyle = 'rgba(50,28,10,.6)'; c.lineWidth = 2;
    for (let x = -hl; x <= hl; x += 17) { c.beginPath(); c.moveTo(x, -w + 4); c.lineTo(x, w - 4); c.stroke(); }
    c.fillStyle = 'rgba(40,22,8,.55)'; c.fillRect(-hl, -w, b.l, 5); c.fillRect(-hl, w - 5, b.l, 5); // longerons
    c.restore();
  }
}
// courant des rivières : traînées d'écume animées, de la source vers l'étang (masquées sous les ponts)
const FLOW_LANES = [[-0.62, 0.9, 3, 0.28, [18, 70]], [-0.3, 1.25, 4, 0.4, [34, 90]], [0, 1.5, 5, 0.5, [50, 120]], [0.28, 1.2, 4, 0.4, [28, 80]], [0.6, 0.85, 3, 0.28, [16, 66]]];
function riverLanes(rv, RH) {
  if (rv._lanes) return rv._lanes;
  const g = riverGeo(rv, RH);
  rv._lanes = FLOW_LANES.map(([o]) => g.edge(o, 0).slice(0, rv.hole ? -2 : undefined));
  rv._bb = g.bb;
  return rv._lanes;
}
function drawRiverFlow(now, view) {
  const m = S.map, RH = m.riverHalf || 50;
  if (!m.rivers || !m.rivers.length) return;
  let clipped = false;
  for (const rv of m.rivers) {
    const lanes = riverLanes(rv, RH), bb = rv._bb;
    if (bb[2] < view[0] || bb[0] > view[2] || bb[3] < view[1] || bb[1] > view[3]) continue;
    if (!clipped) { // tout sauf les tabliers des ponts
      clipped = true; ctx.save(); ctx.beginPath(); ctx.rect(view[0] - 50, view[1] - 50, view[2] - view[0] + 100, view[3] - view[1] + 100);
      for (const b of m.bridges || []) {
        const hl = b.l / 2 + 4, w = b.w + 12, nx = -b.dy, ny = b.dx;
        ctx.moveTo(b.x - b.dx * hl - nx * w, b.y - b.dy * hl - ny * w); ctx.lineTo(b.x - b.dx * hl + nx * w, b.y - b.dy * hl + ny * w);
        ctx.lineTo(b.x + b.dx * hl + nx * w, b.y + b.dy * hl + ny * w); ctx.lineTo(b.x + b.dx * hl - nx * w, b.y + b.dy * hl - ny * w); ctx.closePath();
      }
      ctx.clip('evenodd'); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    }
    // reflets sombres/clairs qui ondulent + écume qui file avec le courant
    FLOW_LANES.forEach(([, sp, lw, al, dash], k) => {
      const pl = lanes[k];
      const i0 = Math.max(0, pl.findIndex(([x, y]) => y > view[1] - 200 && y < view[3] + 200 && x > view[0] - 200 && x < view[2] + 200) - 1);
      if (i0 < 0) return;
      ctx.beginPath(); let started = false, i = i0;
      for (; i < pl.length; i++) {
        const [x, y] = pl[i];
        if (started && (y < view[1] - 200 || y > view[3] + 200)) { ctx.lineTo(x, y); break; }
        if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
      }
      ctx.setLineDash(dash);
      // décalage cumulé depuis la source : le motif reste continu quel que soit le premier point dessiné
      let off = 0; for (let j = 1; j <= i0; j++) off += Math.hypot(pl[j][0] - pl[j - 1][0], pl[j][1] - pl[j - 1][1]);
      ctx.lineDashOffset = off - now * 0.06 * sp;
      ctx.strokeStyle = `rgba(235,250,255,${al * (0.8 + 0.2 * Math.sin(now / 700 + k))})`; ctx.lineWidth = lw; ctx.stroke();
    });
  }
  if (clipped) {
    ctx.setLineDash([]); ctx.lineDashOffset = 0;
    // reflets qui scintillent au fil de l'eau
    ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.6;
    for (const rv of m.rivers) {
      const lanes = riverLanes(rv, RH), bb = rv._bb;
      if (bb[2] < view[0] || bb[0] > view[2] || bb[3] < view[1] || bb[1] > view[3]) continue;
      for (let k = 0; k < lanes.length; k++) {
        const pl = lanes[k];
        for (let i = 0; i < pl.length; i++) {
          const h = rhash(i, k + 0.3);
          if (h > 0.22) continue;
          const [x, y] = pl[i];
          if (x < view[0] || x > view[2] || y < view[1] || y > view[3]) continue;
          const a = Math.pow(Math.max(0, Math.sin(now / (500 + h * 900) + i * 2.1 + k)), 10);
          if (a < 0.05) continue;
          const r = 2 + 4 * a; ctx.globalAlpha = 0.85 * a;
          ctx.beginPath(); ctx.moveTo(x - r, y); ctx.lineTo(x + r, y); ctx.moveTo(x, y - r * 0.7); ctx.lineTo(x, y + r * 0.7); ctx.stroke();
        }
      }
    }
    ctx.globalAlpha = 1;
    ctx.restore();
  }
}
function renderGroundTile(tx, ty, lv, wet) {
  const Z = GT.size, px = Math.ceil(Z * lv);
  const mk = () => { const cv_ = document.createElement('canvas'); cv_.width = cv_.height = px; return cv_; };
  const view = [tx * Z, ty * Z, tx * Z + Z, ty * Z + Z];
  const tile = { a: mk(), b: wet ? mk() : null, bytes: px * px * 4 * (wet ? 2 : 1) };
  const saved = ctx, savedW = S.world.G.ctx, savedMode = TMODE;
  TMODE = 'u'; S.world.tk = 1; // tuiles : repère du monde, sans inclinaison
  try {
    for (const [cvs, fns] of wet ? [[tile.a, [groundStaticA]], [tile.b, [groundStaticB]]] : [[tile.a, [groundStaticA, groundStaticB]]]) {
      const c = cvs.getContext('2d');
      c.setTransform(lv, 0, 0, lv, -view[0] * lv, -view[1] * lv);
      ctx = c; S.world.G.ctx = c;
      for (const f of fns) f(c, view);
      dullCanvas(cvs);
    }
  } finally { ctx = saved; S.world.G.ctx = savedW; TMODE = savedMode; }
  return tile;
}
function drawGround(now, view) {
  const m = S.map, Z = GT.size, lv = groundLevel();
  const x0 = S.cam.x - VW / 2 / ZOOM - 10, y0 = S.cam.y - VH / 2 / ZOOM / TK - 10, x1 = S.cam.x + VW / 2 / ZOOM + 10, y1 = S.cam.y + VH / 2 / ZOOM / TK + 10;
  const qk = QUAL + lv;
  if (GT.q !== qk) { GT.q = qk; GT.cache.clear(); GT.bytes = 0; GT.MAX_BYTES = MINQ ? 40e6 : LOWQ ? 60e6 : 110e6; } // moins de mémoire en qualité basse
  const tiles = [];
  let budget = GT.cache.size ? 2 : 99; // tuiles rendues au plus par image (sauf la toute première) : lisse les à-coups
  for (let tx = Math.floor(x0 / Z); tx <= Math.floor(x1 / Z); tx++) {
    for (let ty = Math.floor(y0 / Z); ty <= Math.floor(y1 / Z); ty++) {
      const k = tx + ',' + ty;
      let t = GT.cache.get(k);
      if (t) { GT.cache.delete(k); GT.cache.set(k, t); } // LRU
      else if (budget-- > 0) {
        t = renderGroundTile(tx, ty, lv, (tx + 1) * Z > m.shoreX - 100);
        GT.cache.set(k, t); GT.bytes += t.bytes;
        while (GT.bytes > GT.MAX_BYTES && GT.cache.size > 1) { const [ok, ov] = GT.cache.entries().next().value; GT.cache.delete(ok); GT.bytes -= ov.bytes; }
      }
      tiles.push([tx, ty, t]);
    }
  }
  ctx.fillStyle = '#4b7d3c'; ctx.fillRect(x0, y0, x1 - x0, y1 - y0); // tuiles encore en préparation
  ctx.imageSmoothingEnabled = true;
  for (const [tx, ty, t] of tiles) if (t) ctx.drawImage(t.a, tx * Z, ty * Z, Z + 0.5, Z + 0.5);
  // mer animée
  if (x1 > m.shoreX - 100) {
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(m.shoreX + 40, y0);
    for (let y = Math.floor(y0 / 40) * 40; y <= y1 + 40; y += 40) ctx.lineTo(m.shoreX + 40 + Math.sin(y * 0.01 + now * 0.0012) * 30, y);
    ctx.lineTo(x1 + 10, y1 + 40); ctx.lineTo(x1 + 10, y0); ctx.closePath();
    ctx.clip();
    ctx.translate(Math.sin(now * 0.0005) * 20, now * 0.01 % 256);
    ctx.fillStyle = PAT.sea || PAT.tile_water || '#2a8fb0'; ctx.fillRect(x0 - 40, y0 - 300, x1 - x0 + 80, y1 - y0 + 600);
    ctx.restore();
    ctx.fillStyle = 'rgba(0,60,120,.18)'; ctx.fillRect(m.shoreX + 600, y0, x1, y1 - y0);
    for (let w = 0; w < 3; w++) {
      const ph = (now / 2600 + w / 3) % 1;
      ctx.strokeStyle = `rgba(255,255,255,${0.55 * (1 - ph)})`; ctx.lineWidth = 6 - w;
      ctx.beginPath();
      for (let y = Math.floor(y0 / 40) * 40; y <= y1 + 40; y += 40) ctx.lineTo(m.shoreX + 40 + ph * 160 + Math.sin(y * 0.01 + now * 0.0012 + w) * 30, y);
      ctx.stroke();
    }
  }
  for (const [tx, ty, t] of tiles) if (t && t.b) ctx.drawImage(t.b, tx * Z, ty * Z, Z + 0.5, Z + 0.5);
  if (!LOWQ) drawRiverFlow(now, [x0, y0, x1, y1]);
  drawDecals(now);
}

const BIOME_TINT = { foret: '8,40,20,0.34', marais: '55,70,25,0.32', rocailles: '120,112,95,0.34', lande: '160,135,70,0.26', dunes: '215,195,130,0.42' };
const BIOME_NAME = { prairie: 'Prairie du Bionolab', foret: 'Forêt des Pins', marais: 'Marais Brumeux', rocailles: 'Rocailles', lande: 'Lande Sèche', dunes: 'Dunes du Rivage' };
function biomeAt(x) { for (const b of S.map?.biomes || []) if (x < b.x1) return b.k; return 'dunes'; }
const DECO_W2 = { deco_spring: 190, deco_fern: 90, deco_tallgrass: 80, deco_pine: 150, deco_berrybush: 100, deco_pebbles: 70, deco_lilypad: 90, deco_coral: 90, deco_driftwood: 120, deco_leaves: 90, deco_clover: 80, deco_bench: 110, deco_lamp: 50, deco_planter: 110 };
const SWAY = { deco_tree: [1300, 0.02], deco_pine: [1500, 0.015], deco_reeds: [700, 0.06], deco_tallgrass: [600, 0.07], deco_fern: [900, 0.04], deco_bush: [1100, 0.02], deco_berrybush: [1100, 0.02], deco_flowers: [800, 0.03] };
const DECO_W = { deco_tree: 200, deco_crate: 64, deco_flowers: 80, deco_log: 130, deco_mushrooms: 60, deco_stump: 80, deco_barrel: 52, deco_signpost: 90, deco_puddle: 110, deco_reeds: 100, deco_bush: 100, deco_rock: 100, deco_aquarium: 100 };
const FLAT_DECO = new Set(['deco_puddle', 'deco_flowers', 'deco_pebbles', 'deco_leaves', 'deco_clover', 'deco_lilypad']);
// secteur (0 = droite, sens horaire) -> [suffixe du sprite, miroir]
const DIRMAP = [['', false], ['_frontright', false], ['_front', false], ['_frontright', true], ['', true], ['_backright', true], ['_back', false], ['_backright', false]];
function an(key) { let o = S.an.get(key); if (!o) { o = {}; S.an.set(key, o); } return o; }
const CS = () => (S.map?.charScale || 0.72);
const LS = () => (S.map?.larvaScale || 0.95);

function render(now) {
  const m = S.map;
  const ip = interp();
  if (!m || !ip) return;
  const { a, b, t } = ip;
  const W = S.world;
  // caméra sur le joueur prédit
  const meB = b.pm.get(S.you);
  if (S.pred && meB) {
    if (meB[6] === 0 && !S.chatOpen && !S.talentsOpen && !S.escOpen) {
      const mvx = ((S.keys & 8) ? 1 : 0) - ((S.keys & 2) ? 1 : 0), mvy = ((S.keys & 4) ? 1 : 0) - ((S.keys & 1) ? 1 : 0);
      if ((mvx || mvy) && !(meB[8] & (8 | 512 | 1024))) {
        const l = Math.hypot(mvx, mvy), dt = Math.min(0.05, (now - (S.lastFrame || now)) / 1000);
        S.pred.x = Math.max(20, Math.min(m.w - 20, S.pred.x + mvx / l * S.pred.spd * dt));
        S.pred.y = Math.max(20, Math.min(m.h - 20, S.pred.y + mvy / l * S.pred.spd * dt));
        if (!(S.me && S.me.ch && S.me.ch.fly)) [S.pred.x, S.pred.y] = W.push(S.pred.x, S.pred.y, 17, !!(meB[8] & 16));
      }
    }
    if (S.rts) { S.cam.x = S.rts.cam.x; S.cam.y = S.rts.cam.y; } else { S.cam.x = S.pred.x; S.cam.y = S.pred.y - 20; }
  }
  S.lastFrame = now;
  const halfW = VW / 2 / ZOOM, halfH = VH / 2 / ZOOM / TK;
  S.cam.x = Math.max(halfW, Math.min(m.w - halfW, S.cam.x));
  S.cam.y = Math.max(halfH - 200, Math.min(m.h - halfH + 200, S.cam.y));
  const inView = (x, y, pad = 200) => Math.abs(x - S.cam.x) < halfW + pad && Math.abs(y - S.cam.y) < halfH + pad;
  const view = [S.cam.x - halfW, S.cam.y - halfH, S.cam.x + halfW, S.cam.y + halfH];
  const localInside = S.pred ? W.insideLab(S.pred.x, S.pred.y) : false;
  const viewers = [];
  for (const p of b.p) {
    if (p[6] === 2) continue;
    const pa = a.pm.get(p[0]) || p;
    let vx = lerp(pa[1], p[1], t), vy = lerp(pa[2], p[2], t), aim = lerpAng(pa[5], p[5], t);
    if (p[0] === S.you && S.pred) { vx = S.pred.x; vy = S.pred.y; const wm = screenToWorld(S.mouse.x, S.mouse.y); aim = Math.atan2(wm.y - vy, wm.x - vx); }
    // tour posée sur une falaise : les deux hauteurs se cumulent (second bonus de vision)
    viewers.push({ id: p[0], x: vx, y: vy, aim, cone: p[6] === 0, high: !!(p[8] & 16), mul: (p[0] === S.you ? sightMul() : 1) * (p[8] & 524288 ? HIGH_BONUS : 1) });
  }
  // soldats et gardes : en hauteur (tour de guet, falaise), ils voient plus loin et par-dessus les murs, et le Gérant aussi
  for (const u of b.un || []) { const hi = !!(u[7] || u[9]); viewers.push({ id: 'u' + u[0], x: u[2], y: u[3], aim: 0, cone: false, high: hi, rad: hi ? (u[9] >= 2 ? 620 * HIGH_BONUS : 620) : 420 }); }
  // vue stratégique du gérant : on voit aussi autour de toutes nos installations (labo, boutique, murailles, portes, tours de guet)
  if (S.rts) for (const v of rtsStaticViewers(m)) viewers.push(v);
  for (const z of b.z) if (z[1] === 'flare') viewers.push({ id: 'z' + z[0], x: z[2], y: z[3], aim: 0, cone: false, high: true, rad: z[4] * 1.8 });
  S.fog.visionMul = teamVision();
  S.fog.off = !!(S.me && S.me.ch && S.me.ch.fog);
  if (!S.fog.off) S.fog.update(viewers, b);
  W.localPos = S.pred;

  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.fillStyle = '#1d3a24'; ctx.fillRect(0, 0, VW, VH);
  const sh = SHAKE_ON ? S.shake : 0; S.shake *= 0.88;
  const shx = (Math.random() - .5) * sh, shy = (Math.random() - .5) * sh;
  ctx.translate(VW / 2 + shx, VH / 2 + shy);
  ctx.scale(ZOOM, ZOOM * TK);
  ctx.translate(-S.cam.x, -S.cam.y);
  TMODE = 'g';
  const PF = S.prof; let pt = performance.now(); const mark = (k) => { if (PF) { const n = performance.now(); PF[k] = (PF[k] || 0) + n - pt; pt = n; } };
  mark('debut');
  drawGround(now, view);
  mark('sol');

  // zones au sol
  for (const z of b.z) {
    const [, k, x, y, r] = z;
    if (!inView(x, y, r)) continue;
    const pul = 1 + Math.sin(now / 200) * 0.03;
    if (k === 'poison') { // poison (grenade, traînée toxique) : nappe verte et violette qui bouillonne, sans contour
      const gp = ctx.createRadialGradient(x, y, 0, x, y, r);
      gp.addColorStop(0, 'rgba(140,255,90,.38)'); gp.addColorStop(0.65, 'rgba(120,60,170,.22)'); gp.addColorStop(1, 'rgba(120,60,170,0)');
      ctx.fillStyle = gp; ctx.beginPath(); ctx.ellipse(x, y, r, r * 0.75, 0, 0, 7); ctx.fill();
      for (let i = 0; i < 3; i++) { const t_ = (now / 900 + i / 3 + x * 0.01) % 1, ox_ = Math.sin(i * 2.1 + x) * r * 0.45, oy_ = Math.cos(i * 1.7 + y) * r * 0.3;
        ctx.strokeStyle = `rgba(170,255,120,${0.6 * (1 - t_)})`; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x + ox_, y + oy_ - t_ * 14, 3 + t_ * 5, 0, 7); ctx.stroke(); }
      continue;
    }
    if (k === 'flare') { // fusée éclairante : halo chaud et vacillant, fusée rouge au centre
      const fl_ = 0.85 + Math.sin(now / 70 + x) * 0.08 + Math.sin(now / 23) * 0.05;
      const gf = ctx.createRadialGradient(x, y, 0, x, y, r * fl_);
      gf.addColorStop(0, 'rgba(255,240,200,.6)'); gf.addColorStop(0.45, 'rgba(255,150,80,.26)'); gf.addColorStop(1, 'rgba(255,90,60,0)');
      ctx.fillStyle = gf; ctx.beginPath(); ctx.ellipse(x, y, r * fl_, r * fl_ * 0.75, 0, 0, 7); ctx.fill();
      ctx.strokeStyle = 'rgba(255,120,80,.45)'; ctx.lineWidth = 2; ctx.setLineDash([6, 12]); ctx.lineDashOffset = now / 50;
      ctx.beginPath(); ctx.ellipse(x, y, r, r * 0.75, 0, 0, 7); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#fff1d0'; ctx.beginPath(); ctx.arc(x, y, 7, 0, 7); ctx.fill();
      ctx.fillStyle = 'rgba(255,70,50,.9)'; ctx.beginPath(); ctx.arc(x, y, 4, 0, 7); ctx.fill();
      if (!LOWQ && Math.random() < 0.2) burst(x, y - 6, '#ffd27a', 1, 70);
      continue;
    }
    if (k === 'firenado') { // tornade de feu : entonnoir d'anneaux de flammes qui tournent, plus large en haut
      ctx.fillStyle = 'rgba(255,110,30,.14)'; ctx.beginPath(); ctx.ellipse(x, y, r * 2.2, r * 1.65, 0, 0, 7); ctx.fill();
      const gb = ctx.createRadialGradient(x, y, 0, x, y, r);
      gb.addColorStop(0, 'rgba(255,230,150,.75)'); gb.addColorStop(1, 'rgba(255,90,20,0)');
      ctx.fillStyle = gb; ctx.beginPath(); ctx.ellipse(x, y, r, r * 0.6, 0, 0, 7); ctx.fill();
      const nL = LOWQ ? 6 : 11, H = r * 2.4;
      ctx.lineCap = 'round';
      for (let j = 0; j < nL; j++) {
        const f_ = j / (nL - 1), rr = r * (0.18 + 0.62 * f_), yy = y - f_ * H + Math.sin(now / 160 + j) * 4, xx = x + Math.sin(now / 260 + f_ * 3) * r * 0.18 * f_;
        const a0 = now / (90 + 20 * f_) + j * 0.9;
        ctx.strokeStyle = `rgba(255,${Math.round(200 - 140 * f_)},${Math.round(60 - 40 * f_)},${0.85 - 0.4 * f_})`;
        ctx.lineWidth = 7 + 6 * (1 - f_);
        ctx.beginPath(); ctx.ellipse(xx, yy, rr, rr * 0.32, 0, a0, a0 + 4.2); ctx.stroke();
      }
      ctx.lineCap = 'butt';
      if (!LOWQ && Math.random() < 0.5) burst(x + (Math.random() - .5) * r, y - Math.random() * H, '#ff9a3c', 1, 120);
      continue;
    }
    if (k === 'iv') { // perfusion : anneau vert qui pulse autour de l'allié relié, croix qui montent
      const ph = (now / 700) % 1;
      ctx.strokeStyle = `rgba(125,255,138,${0.8 - 0.6 * ph})`; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.ellipse(x, y, 26 + 24 * ph, (26 + 24 * ph) * 0.6, 0, 0, 7); ctx.stroke();
      ctx.fillStyle = '#7dff8a';
      for (let i = 0; i < 2; i++) { const t_ = (now / 900 + i / 2) % 1; ctx.globalAlpha = 1 - t_; ctx.fillRect(x - 12 + i * 24 - 2, y - 40 - t_ * 30 - 7, 4, 14); ctx.fillRect(x - 12 + i * 24 - 7, y - 40 - t_ * 30 - 2, 14, 4); }
      ctx.globalAlpha = 1;
      continue;
    }
    if (k === 'laugh') { // gaz hilarant : nuage rose qui ondule
      const gl = ctx.createRadialGradient(x, y, 0, x, y, r);
      gl.addColorStop(0, 'rgba(255,140,220,.34)'); gl.addColorStop(0.7, 'rgba(220,120,255,.18)'); gl.addColorStop(1, 'rgba(220,120,255,0)');
      ctx.fillStyle = gl; ctx.beginPath(); ctx.ellipse(x, y, r, r * 0.75, 0, 0, 7); ctx.fill();
      for (let i = 0; i < (LOWQ ? 3 : 6); i++) { const an_ = now / 900 + i * 1.05, rr = r * (0.3 + 0.12 * (i % 3));
        ctx.fillStyle = 'rgba(255,170,235,.35)'; ctx.beginPath(); ctx.arc(x + Math.cos(an_) * rr, y + Math.sin(an_) * rr * 0.7, r * 0.18, 0, 7); ctx.fill(); }
      continue;
    }
    if (k === 'steamzone') { // nuage brûlant du Bioréacteur : vapeur blanche et rougeoyante
      const gs = ctx.createRadialGradient(x, y, r * 0.2, x, y, r);
      gs.addColorStop(0, 'rgba(255,240,230,.30)'); gs.addColorStop(0.75, 'rgba(255,170,130,.16)'); gs.addColorStop(1, 'rgba(255,170,130,0)');
      ctx.fillStyle = gs; ctx.beginPath(); ctx.ellipse(x, y, r, r * 0.75, 0, 0, 7); ctx.fill();
      for (let i = 0; i < (LOWQ ? 4 : 9); i++) { const t_ = (now / 1400 + i / 9) % 1, an_ = i * 2.4;
        ctx.fillStyle = `rgba(250,250,250,${0.35 * (1 - t_)})`; ctx.beginPath(); ctx.arc(x + Math.cos(an_) * r * 0.6, y + Math.sin(an_) * r * 0.45 - t_ * 40, 18 + 20 * t_, 0, 7); ctx.fill(); }
      continue;
    }
    if (k === 'adren') { // champ d'adrénaline : anneau orange qui suit le Biomédic
      ctx.fillStyle = 'rgba(255,150,60,.08)'; ctx.beginPath(); ctx.ellipse(x, y, r, r * 0.75, 0, 0, 7); ctx.fill();
      ctx.strokeStyle = 'rgba(255,160,70,.75)'; ctx.lineWidth = 3; ctx.setLineDash([16, 10]); ctx.lineDashOffset = now / 30; ctx.stroke(); ctx.setLineDash([]);
      continue;
    }
    const g = ctx.createRadialGradient(x, y, 0, x, y, r * pul);
    if (k === 'heal') { g.addColorStop(0, 'rgba(125,255,138,.35)'); g.addColorStop(1, 'rgba(125,255,138,.08)'); }
    else { g.addColorStop(0, 'rgba(190,240,255,.45)'); g.addColorStop(1, 'rgba(120,200,255,.12)'); }
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r * pul, 0, 7); ctx.fill();
    ctx.strokeStyle = k === 'heal' ? '#7dff8a' : '#bff4ff'; ctx.lineWidth = 3; ctx.setLineDash([12, 10]); ctx.lineDashOffset = -now / 40; ctx.stroke(); ctx.setLineDash([]);
    if (k === 'blizzard') for (let i = 0; i < 14; i++) { const an_ = now / 300 + i * 0.45, rr = (i * 37 + now / 8) % r; ctx.fillStyle = '#fff'; ctx.fillRect(x + Math.cos(an_) * rr, y + Math.sin(an_) * rr, 4, 4); }
  }
  // zone de soin du chef (visible à l'intérieur)
  chefUpdate(now, localInside, b.pm.get(S.you));
  if (S.pred) { const bk = biomeAt(S.pred.x); if (S.curBiome && bk !== S.curBiome) announce(`— ${BIOME_NAME[bk]} —`, '#cfe8b0'); S.curBiome = bk; }
  // flaques de l'Alchimiste
  const PCOL = ['255,80,60', '70,150,255', '80,210,90'];
  for (const [ux, uy, ur, uc] of b.pu || []) {
    if (!inView(ux, uy, ur)) continue;
    const g = ctx.createRadialGradient(ux, uy, 5, ux, uy, ur);
    g.addColorStop(0, `rgba(${PCOL[uc]},.6)`); g.addColorStop(1, `rgba(${PCOL[uc]},0)`);
    ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(ux, uy, ur, ur * 0.7, 0, 0, 7); ctx.fill();
    for (let k = 0; k < 4; k++) { const t_ = (now / 900 + k / 4) % 1; ctx.fillStyle = `rgba(${PCOL[uc]},${0.8 * (1 - t_)})`; ctx.beginPath(); ctx.arc(ux + Math.cos(k * 1.7) * ur * 0.45, uy + Math.sin(k * 1.7) * ur * 0.3 - t_ * 14, 3 + t_ * 3, 0, 7); ctx.fill(); }
  }
  // zones de réaction (gel collant, nuage acide)
  for (const [zx, zy, zr, zk] of b.rz || []) {
    if (!inView(zx, zy, zr)) continue;
    const col = zk === 'gel' ? '140,230,255' : '160,255,60';
    for (let k = 0; k < 3; k++) { const a_ = now / (1400 + k * 300) + k * 2; ctx.fillStyle = `rgba(${col},.18)`; ctx.beginPath(); ctx.arc(zx + Math.cos(a_) * zr * 0.3, zy + Math.sin(a_) * zr * 0.2, zr * 0.75, 0, 7); ctx.fill(); }
  }
  // phéromones
  for (const [lx, ly, lr] of b.lu || []) {
    for (let k = 0; k < 3; k++) { const t_ = (now / 900 + k / 3) % 1; ctx.strokeStyle = `rgba(230,200,90,${0.7 * (1 - t_)})`; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(lx, ly, lr * (1 - t_), 0, 7); ctx.stroke(); }
  }
  // émetteurs du Radiologue
  const EMC = ['255,90,90', '90,170,255', '230,230,120'];
  const emByOwner = {};
  for (const e_ of b.em || []) (emByOwner[e_[3]] ||= []).push(e_);
  for (const list of Object.values(emByOwner)) {
    const [, , mode, , act] = list[0];
    const col = EMC[mode], R = act === 2 ? 300 : 220;
    if (list.length === 3 && act) { ctx.fillStyle = `rgba(${col},.12)`; ctx.beginPath(); list.forEach(([ex, ey], i) => (i ? ctx.lineTo(ex, ey) : ctx.moveTo(ex, ey))); ctx.closePath(); ctx.fill(); ctx.strokeStyle = `rgba(${col},.5)`; ctx.lineWidth = 2; ctx.stroke(); }
    for (const [ex, ey] of list) {
      if (!inView(ex, ey, R)) continue;
      if (act) { ctx.strokeStyle = `rgba(${col},${0.35 + Math.sin(now / 200) * 0.1})`; ctx.lineWidth = 2; ctx.setLineDash([8, 8]); ctx.lineDashOffset = -now / 50; ctx.beginPath(); ctx.arc(ex, ey, R, 0, 7); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = `rgba(${col},.07)`; ctx.fill(); }
      if (act) light(ex, ey - 10, 90, col, 0.3);
      if (IMG.icon_beacon) drawSprite('icon_beacon', ex, ey + 4, 38); else { ctx.fillStyle = '#ffd34d'; ctx.fillRect(ex - 4, ey - 26, 8, 26); }
      ctx.fillStyle = act ? `rgb(${col})` : '#555'; ctx.beginPath(); ctx.arc(ex, ey - 30, 4, 0, 7); ctx.fill();
    }
  }
  // barils de fluide
  for (const [bx, by, br] of b.bar || []) {
    if (!inView(bx, by, br)) continue;
    ctx.fillStyle = 'rgba(120,60,20,.35)'; ctx.beginPath(); ctx.ellipse(bx, by, br, br * 0.65, 0, 0, 7); ctx.fill();
    if (IMG.deco_barrel) drawSprite('deco_barrel', bx, by + 6, 40, { filter: 'hue-rotate(-60deg) saturate(1.6)' });
  }
  // charges collantes
  for (const [cx_, cy_] of b.chg || []) { ctx.fillStyle = '#333'; ctx.beginPath(); ctx.arc(cx_, cy_ - 6, 7, 0, 7); ctx.fill(); ctx.fillStyle = ((now / 200) | 0) % 2 ? '#ff3c3c' : '#ffb347'; ctx.beginPath(); ctx.arc(cx_, cy_ - 9, 3, 0, 7); ctx.fill(); }
  for (const [gx, gy, gr] of b.goo || []) {
    if (!inView(gx, gy, gr)) continue;
    const g = ctx.createRadialGradient(gx, gy, 10, gx, gy, gr);
    g.addColorStop(0, 'rgba(120,160,40,.75)'); g.addColorStop(0.75, 'rgba(90,120,30,.55)'); g.addColorStop(1, 'rgba(90,120,30,0)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(gx, gy, gr, gr * 0.7, 0, 0, 7); ctx.fill();
    for (let k = 0; k < 6; k++) { const t = (now / 1500 + k / 6) % 1, a = k * 1.7; ctx.strokeStyle = `rgba(210,240,140,${0.6 * (1 - t)})`; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(gx + Math.cos(a) * gr * 0.5, gy + Math.sin(a) * gr * 0.3, 3 + t * 6, 0, 7); ctx.stroke(); }
  }
  if (!LOWQ) { S.ambient.update(view, now); S.ambient.drawLow(ctx, now); }
  // mines
  for (const [, x, y] of b.mi) { ctx.fillStyle = '#333'; ctx.beginPath(); ctx.arc(x, y, 10, 0, 7); ctx.fill(); ctx.fillStyle = (now / 300 | 0) % 2 ? '#ff3c3c' : '#600'; ctx.beginPath(); ctx.arc(x, y, 3.5, 0, 7); ctx.fill(); }
  // cadavres de larves (ventre en l'air, qui se dissolvent)
  S.corpses = S.corpses.filter((c) => now - c.t0 < 1400);
  for (const c of S.corpses) {
    if (!inView(c.x, c.y) || !S.fog.visible(c.x, c.y)) continue;
    const k = (now - c.t0) / 1400, sz = (LSIZE[c.k] || 50) * LS();
    ctx.save(); ctx.translate(c.x, c.y); ctx.rotate(c.a + k * 0.6); ctx.scale(1 - k * 0.3, -(1 - k * 0.3));
    drawFish(c.k, 0, 0, sz, 0, now / 400, c.dk === 'fire' ? 0 : sz * 0.03 * (1 - k), CORPSE_FILTER[c.dk] || CORPSE_FILTER.pop, 1 - k);
    ctx.restore();
  }

  // ---- objets triés par y
  const list = [];
  for (const [k, x, y, s] of m.deco) {
    if (!IMG[k] || !inView(x, y)) continue;
    const w = (DECO_W[k] || DECO_W2[k] || 100) * s, flat = FLAT_DECO.has(k);
    const sw = SWAY[k], sway = sw ? Math.sin(now / sw[0] + x * 0.013) * sw[1] * (0.7 + 0.5 * Math.sin(now / 2300)) : 0;
    const canopy = k === 'deco_tree' || k === 'deco_pine';
    if (!flat && !LOWQ) { const im = IMG[k]; shadowBlob(x, y + (canopy ? 4 : 0), w * (canopy ? 0.42 : 0.6), w * im.height / im.width * (canopy ? 0.9 : 0.7)); }
    if (k === 'deco_lamp') light(x, y - 20, 110, '255,230,160', 0.22 + Math.sin(now / 400 + x) * 0.03);
    list.push({ y: flat ? y - 400 : y, by: y, f: () => {
      if (k === 'deco_lilypad') drawSprite(k, x, y + Math.sin(now / 900 + x) * 3, w, { center: true, rot: Math.sin(now / 2000 + y) * 0.15, filter: DECO_FILTER });
      else if (flat) drawSprite(k, x, y, w, { center: true, filter: DECO_FILTER });
      else if (canopy) { // feuillage translucide si le joueur est caché derrière
        const lp = S.pred, h = w * IMG[k].height / IMG[k].width;
        const hid = lp && lp.y < y - 4 && lp.y > y - h * 0.95 && Math.abs(lp.x - x) < w * 0.45;
        drawSprite(k, x, y + 6, w, { rot: sway || undefined, alpha: hid ? 0.45 : undefined, filter: DECO_FILTER });
      } else drawSprite(k, x, y, w, { rot: sway || undefined, filter: DECO_FILTER });
      if (k === 'deco_lamp') {
        const g = ctx.createRadialGradient(x, y - 102, 4, x, y - 102, 70);
        g.addColorStop(0, `rgba(255,245,200,${0.35 + Math.sin(now / 400 + x) * 0.05})`); g.addColorStop(1, 'rgba(255,245,200,0)');
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y - 102, 70, 0, 7); ctx.fill();
      }
    } });
  }
  for (const br of m.bridges || []) {
    if (!inView(br.x, br.y, br.l)) continue;
    const hl = br.l / 2, nx = -br.dy, ny = br.dx, n = Math.max(2, Math.round(br.l / 32));
    const railFace = ['#6b4423', 'rgba(0,0,0,.18)', DECO_VEIL], railTop = ['#9a6634', DECO_VEIL], postFace = ['#4a2a10', 'rgba(0,0,0,.2)', DECO_VEIL], postTop = ['#8c5a2c', DECO_VEIL];
    for (const sd of [-1, 1]) {
      const ox = br.x + nx * br.w * sd, oy = br.y + ny * br.w * sd;
      const P = (t) => [ox + br.dx * (t - hl), oy + br.dy * (t - hl)];
      for (let i = 0; i < n; i++) {
        const [ax, ay] = P(br.l * i / n), [bx, by] = P(br.l * (i + 1) / n);
        const bx_ = W.box(ax, ay, bx, by, 3.5, 20);
        list.push({ y: bx_.y, f: () => W.drawBox(bx_, railFace, railTop, 'rgba(40,20,5,.6)') });
      }
      const np = Math.max(2, Math.round(br.l / 70));
      for (let i = 0; i <= np; i++) {
        const [px, py] = P(br.l * i / np);
        const pb = W.box(px - br.dx * 5, py - br.dy * 5, px + br.dx * 5, py + br.dy * 5, 5.5, 28);
        list.push({ y: pb.y + 0.5, f: () => W.drawBox(pb, postFace, postTop, 'rgba(30,15,5,.7)') });
      }
    }
  }
  // passerelle entre les deux falaises du couloir : les larves passent dessous, les joueurs montés par une falaise dessus
  const ov = m.overpass, ovY = ov ? Math.max(ov.poly[2][1], ov.poly[3][1]) : 0;
  if (ov && inView(ov.x, ovY, 400)) {
    list.push({ y: ovY, ground: true, f: () => W.drawOverpass(ov) });
    const [a_, b_, c_, d_] = ov.poly, rf = ['#6f6a62', 'rgba(0,0,0,.18)', DECO_VEIL], rt = ['#9a9386', DECO_VEIL];
    for (const [p0, p1] of [[a_, d_], [b_, c_]]) { // garde-corps de pierre, en petits tronçons
      const n = Math.max(2, Math.round(Math.abs(p1[1] - p0[1]) / 40));
      for (let i = 0; i < n; i++) {
        const bx_ = W.box(p0[0], p0[1] + (p1[1] - p0[1]) * i / n, p0[0], p0[1] + (p1[1] - p0[1]) * (i + 1) / n, 5, 16);
        list.push({ y: Math.min(bx_.y, ovY - 0.5), f: () => W.drawBox(bx_, rf, rt, 'rgba(30,25,20,.6)') });
      }
    }
  }
  const onOverpass = (x, y) => ov && x > ov.poly[0][0] && x < ov.poly[1][0] && y > Math.min(ov.poly[0][1], ov.poly[1][1]) - 4 && y < ovY + 4;
  W.collect(list, view, b, now, localInside);
  // tours zebrafish
  m.towers.forEach(([x, y], i) => {
    if (!inView(x, y, 300)) return;
    const hp = b.towers[i], mx = b.towersMax[i], A = an('t' + i);
    if (hp <= 0 && !A.deadAt) A.deadAt = now;
    if (hp > 0) A.deadAt = 0;
    if (hp > 0) shadowBlob(x, y + 10, 120, 200);
    list.push({ y, f: () => drawTower(x, y, i, hp, mx, A, now) });
  });
  // bureau du gérant
  if (m.office) {
    const o = m.office, [ox0, oy0, ox1, oy1] = o.rect;
    if (inView((ox0 + ox1) / 2, (oy0 + oy1) / 2, 400)) {
      for (const [ax, ay, bx, by] of o.segs) {
        const bx_ = W.box(ax, ay, bx, by, 14, 74), south = ay === by && ay === oy1;
        list.push({ y: Math.max(ay, by), f: () => W.drawBox(bx_, ['#eef3f3', 'rgba(0,40,40,.12)'], ['#d8e4e6', 'rgba(63,179,168,.25)'], 'rgba(20,40,40,.55)', south ? (W.southFade ?? 1) : 1) });
      }
      list.push({ y: o.desk[1], f: () => {
        if (IMG.int_desk) drawSprite('int_desk', o.desk[0], o.desk[1] + 28, 150); else { ctx.fillStyle = '#7a5230'; ctx.fillRect(o.desk[0] - 65, o.desk[1] - 20, 130, 40); }
        label('BUREAU DU GÉRANT', (ox0 + ox1) / 2, oy0 - 50, '#ffe9a8', 12);
        const me_ = b.pm.get(S.you);
        if (S.roster[S.you]?.cls === 'manager' && me_ && !(me_[8] & 16384) && nearSeat()) label('[E] S\'asseoir au bureau (vue stratégique)', o.seat[0], o.seat[1] - 80 - Math.abs(Math.sin(now / 300)) * 3, '#7dff8a', 14);
      } });
    }
  }
  // soldats du gérant
  for (const u of b.un || []) {
    const [uid, ut, ux, uy, ua, uhp, uown] = u;
    if (!inView(ux, uy) || !S.fog.visible(ux, uy) && uown !== S.you) continue;
    const ua_ = a.un ? (a.un.find((q) => q[0] === uid) || u) : u;
    const x = lerp(ua_[2], ux, t), y = lerp(ua_[3], uy, t);
    shadowBlob(x, y, 30, 70);
    list.push({ y, f: () => drawUnit(u, x, y, now) });
  }
  for (const o of S.orders || []) { const k = (now - o.t0) / 700; if (k < 1) { ctx.strokeStyle = o.k === 'move' ? `rgba(120,200,255,${1 - k})` : `rgba(255,120,90,${1 - k})`; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(o.x, o.y, 10 + 30 * k, 0, 7); ctx.stroke(); } }
  if (S.rts && S.me && S.me.rally) { }
  // boss
  {
    const [bx, by] = m.boss;
    if (inView(bx, by, 600)) list.push({ y: by, f: () => drawBoss(bx, by, b, now) });
  }
  // centre d'armement (gérant) : chantier, bâtiment, bâtiment modernisé
  if (m.armory && inView(m.armory.x, m.armory.y, 400)) {
    const A = m.armory, [alvl, aprog] = b.arm || [0, -1], by = A.y + 95;
    list.push({ y: by, f: () => {
      const spr = 'bld_armory' + alvl, im = IMG[spr];
      if (im) drawSprite(spr, A.x, by + 6, [300, 330, 350][alvl], {});
      if (aprog >= 0) { // chantier en cours : poussière et barre de progression
        if (Math.random() < 0.3) S.fx.push({ k: 'part', x: A.x + (Math.random() - 0.5) * 220, y: by - 40 - Math.random() * 80, vx: (Math.random() - 0.5) * 30, vy: -20, c: '#c8b48a', t0: now, d: 900, s: 5 });
        hpBar(A.x, by - 250, 120, aprog, '#ffd34d', 7);
      }
      const hasMgr = Object.values(S.roster).some((r) => r.cls === 'manager' && !r.off);
      const txt = aprog >= 0 ? `Centre d'armement · ${alvl ? 'modernisation' : 'construction'} ${Math.round(aprog * 100)} %`
        : alvl ? `Centre d'armement${alvl > 1 ? ' (modernisé)' : ''}` : (hasMgr ? 'Centre d\'armement · à construire (vue stratégique)' : 'Chantier du centre d\'armement');
      label(txt, A.x, by - 262, soldierColor(), 12);
    } });
  }
  // défenses automatiques des murailles (tourelles, anti-aérien, mortiers)
  // défenses : seules celles achetées sont posées (et bloquent le passage dans la prédiction locale)
  if (b.dfa && W.dfaKey !== b.dfa.join('')) { W.dfaKey = b.dfa.join(''); W.allCircles = W.circles.concat((m.defenses || []).filter((d, i) => b.dfa[i]).map((d) => [d.x, d.y, 36])); }
  (m.defenses || []).forEach((d, i) => {
    if (b.dfa && !b.dfa[i]) return;
    if (inView(d.x, d.y, 200)) { shadowBlob(d.x, d.y, 56, 90); list.push({ y: d.y, f: () => drawDefense({ ...d, i }, b.df?.[i] ?? Math.PI, now) }); }
  });
  // murs de glace (et barricades de métal de l'Ingénieur)
  for (const [, x1, y1, x2, y2, hp, wk] of b.w) list.push({ y: (y1 + y2) / 2, f: () => {
    if (wk === 1) { // barricade
      ctx.lineCap = 'butt'; ctx.strokeStyle = '#4a4f55'; ctx.lineWidth = 30; ctx.beginPath(); ctx.moveTo(x1, y1 - 12); ctx.lineTo(x2, y2 - 12); ctx.stroke();
      ctx.strokeStyle = `rgba(150,158,165,${0.6 + hp / 250})`; ctx.lineWidth = 20; ctx.stroke();
      ctx.strokeStyle = '#ffd34d'; ctx.lineWidth = 4; ctx.setLineDash([14, 12]); ctx.beginPath(); ctx.moveTo(x1, y1 - 26); ctx.lineTo(x2, y2 - 26); ctx.stroke(); ctx.setLineDash([]);
      return;
    }
    ctx.lineCap = 'round'; ctx.strokeStyle = 'rgba(120,200,255,.6)'; ctx.lineWidth = 34; ctx.beginPath(); ctx.moveTo(x1, y1 - 10); ctx.lineTo(x2, y2 - 10); ctx.stroke();
    ctx.strokeStyle = `rgba(230,250,255,${0.5 + hp / 200})`; ctx.lineWidth = 18; ctx.stroke();
    ctx.strokeStyle = 'rgba(255,255,255,.8)'; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(x1, y1 - 24); ctx.lineTo(x2, y2 - 24); ctx.stroke();
  } });
  // tourelles
  for (const tu of b.tu) {
    const ta = a.tm.get(tu[0]) || tu;
    const x = lerp(ta[1], tu[1], t), y = lerp(ta[2], tu[2], t);
    if (!inView(x, y)) continue;
    list.push({ y, f: () => drawTurret(tu, x, y, now) });
  }
  // larves
  for (const l of b.l) {
    const la = a.lm.get(l[0]) || l;
    const x = lerp(la[2], l[2], t), y = lerp(la[3], l[3], t);
    if (!inView(x, y) || !S.fog.visible(x, y)) continue;
    const ang = lerpAng(la[4], l[4], t), lsz = (LSIZE[S.kinds[l[1]]] || 50) * LS();
    shadowBlob(x, y + lsz * 0.12, lsz * 0.55, lsz * 0.35);
    list.push({ y, f: () => drawLarva(l, x, y, ang, now) });
  }
  // joueurs
  const pdraw = [];
  for (const p of b.p) {
    const pa = a.pm.get(p[0]) || p;
    let x = lerp(pa[1], p[1], t), y = lerp(pa[2], p[2], t);
    if (p[0] === S.you && S.pred) { x = S.pred.x; y = S.pred.y; }
    if (p[6] === 2) continue;
    const r = S.roster[p[0]];
    if (!r) continue;
    let aim = lerpAng(pa[5], p[5], t);
    if (p[0] === S.you) { const wm = screenToWorld(S.mouse.x, S.mouse.y); aim = Math.atan2(wm.y - y, wm.x - x); }
    if (!(p[8] & 16)) shadowBlob(x, y, 34, 90 * CS());
    list.push({ y: (p[8] & 16) && onOverpass(x, y) ? ovY + 1 : y, by: y, f: () => drawPlayer(p, r, x, y, aim, now) }); // sur la passerelle : dessiné par-dessus
    pdraw.push([p, r, x, y, aim]);
  }
  mark('collecte');
  if (!LOWQ) drawShadows(shx, shy); else SHD.blobs.length = 0;
  list.sort((u, v) => u.y - v.y);
  W.shdRec = !LOWQ ? SHD.boxes : null;
  for (const o of list) { if (o.ground) o.f(); else upright(o.by ?? o.y, o.f); }
  W.shdRec = null; SHD.prevBoxes = SHD.boxes; SHD.boxes = [];
  mark('objets');
  drawThrowMarker(now);
  // coéquipiers dans le labo vus à travers le toit


  // projectiles
  for (const [id, p] of S.projs) {
    const tt = (now - p.t0) / 1000;
    if (tt > p.l + 0.1) { S.projs.delete(id); continue; }
    const conv = Math.max(0, 1 - tt / 0.15);
    const x = p.x + p.vx * tt + p.ox * conv, y = p.y + p.vy * tt + p.oy * conv;
    if (!inView(x, y, 60)) continue;
    const c = projColor(p.k);
    if (QUAL === 'haute' && (p.k === 'acid' || p.k === 'tower' || p.k === 'pierce' || p.k === 'ice')) light(x, y, 50, p.k === 'acid' ? '150,255,60' : p.k === 'tower' ? '90,180,255' : p.k === 'ice' ? '170,240,255' : '255,225,80', 0.3);
    const big = p.k === 'pierce' ? 16 : p.k === 'acid' || p.k === 'tower' ? 10 : p.k === 'ice' ? 9 : p.k === 'nail' ? 6 : 5;
    const tl = p.k === 'pierce' ? 0.06 : 0.025;
    ctx.lineCap = 'round'; ctx.strokeStyle = c;
    ctx.globalAlpha = 0.3; ctx.lineWidth = big * 2.4;
    ctx.beginPath(); ctx.moveTo(x - p.vx * tl, y - p.vy * tl); ctx.lineTo(x, y); ctx.stroke();
    ctx.globalAlpha = 1; ctx.lineWidth = big; ctx.stroke();
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(x, y, big * 0.45, 0, 7); ctx.fill();
  }
  // tirs en cloche
  S.lobs = S.lobs.filter((l) => {
    const tt = (now - l.t0) / 1000 / l.d;
    if (tt >= 1) return false;
    const x = lerp(l.x0, l.x1, tt), y = lerp(l.y0, l.y1, tt) - Math.sin(tt * Math.PI) * 220;
    ctx.strokeStyle = l.k === 'mortar' ? 'rgba(200,120,255,.7)' : 'rgba(255,180,70,.7)'; ctx.lineWidth = 3; ctx.setLineDash([8, 8]);
    ctx.beginPath(); ctx.arc(l.x1, l.y1, l.r * (0.4 + 0.6 * tt), 0, 7); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = 'rgba(0,0,0,.25)'; ctx.beginPath(); ctx.ellipse(lerp(l.x0, l.x1, tt), lerp(l.y0, l.y1, tt), 12, 5, 0, 0, 7); ctx.fill();
    if ((l.k === 'grenade' || l.k === 'cluster') && IMG.icon_grenade) drawSprite('icon_grenade', x, y, l.k === 'cluster' ? 36 : 30, { center: true, rot: tt * 12 });
    else if (l.k === 'molotov') { // bouteille qui tournoie, mèche enflammée
      ctx.save(); ctx.translate(x, y); ctx.rotate(tt * 14);
      ctx.fillStyle = 'rgba(120,200,110,.85)'; ctx.strokeStyle = '#2d4a2a'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.ellipse(0, 4, 7, 10, 0, 0, 7); ctx.fill(); ctx.stroke();
      ctx.fillRect(-3, -12, 6, 9); ctx.strokeRect(-3, -12, 6, 9);
      ctx.fillStyle = '#ffd34d'; ctx.beginPath(); ctx.ellipse(0, -16, 4 + Math.random() * 2, 6 + Math.random() * 3, 0, 0, 7); ctx.fill();
      ctx.restore();
      light(x, y, 60, '255,160,60', 0.35);
      if (Math.random() < 0.6) S.fx.push({ k: 'part', x, y, vx: (Math.random() - 0.5) * 40, vy: -30 - Math.random() * 40, s: 4, c: Math.random() < 0.5 ? '#ffb347' : '#ff6a2a', t0: now, d: 350 });
    }
    else { ctx.fillStyle = LOB_COL[l.k] || (l.k === 'mortar' ? '#b07bff' : l.k === 'cryonade' ? '#bff4ff' : '#ffb347'); ctx.beginPath(); ctx.arc(x, y, 11, 0, 7); ctx.fill(); if (l.k === 'cryonade') { ctx.strokeStyle = '#2a8fb0'; ctx.lineWidth = 2; ctx.stroke(); } }
    return true;
  });
  // feux du Pyrotechnicien
  for (const [fx_, fy_, fr] of b.fi || []) {
    const fk = Math.round(fx_ / 60) + ',' + Math.round(fy_ / 60);
    if (!S.burnt.has(fk)) { S.burnt.add(fk); addDecal('burn', fx_, fy_, fr * 0.8); if (S.burnt.size > 300) S.burnt.clear(); }
    if (!inView(fx_, fy_, fr)) continue;
    light(fx_, fy_ - 10, fr * 2.2, '255,140,50', 0.35 + Math.random() * 0.1);
    const g = ctx.createRadialGradient(fx_, fy_, 4, fx_, fy_, fr);
    g.addColorStop(0, 'rgba(255,200,80,.55)'); g.addColorStop(1, 'rgba(255,80,20,0)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(fx_, fy_, fr, fr * 0.7, 0, 0, 7); ctx.fill();
    for (let k = 0; k < 5; k++) {
      const t_ = (now / 600 + k / 5 + fx_ * 0.001) % 1, ox_ = Math.sin(k * 2.3 + fx_) * fr * 0.5;
      ctx.fillStyle = `rgba(255,${140 + 100 * (1 - t_)},40,${0.85 * (1 - t_)})`;
      ctx.beginPath(); ctx.ellipse(fx_ + ox_, fy_ - t_ * 40, 7 * (1 - t_) + 3, 12 * (1 - t_) + 4, 0, 0, 7); ctx.fill();
    }
  }
  mark('tirs');
  drawFx(now, b);
  drawStreams(now);
  drawLights(now);
  mark('effets');
  if (!LOWQ) S.ambient.drawHigh(ctx, now);
  mark('ambiance');
  drawTexts(now);
  mark('textes');
  S.fog.draw(ctx, VW, VH, ZOOM, S.cam.x, S.cam.y, shx, shy, TK, now);
  drawWeather(now, b);
  drawGrade(b, b.pm.get(S.you), now);
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.translate(VW / 2 + shx, VH / 2 + shy); ctx.scale(ZOOM, ZOOM * TK); ctx.translate(-S.cam.x, -S.cam.y);
  for (const [p, r, x, y, aim] of pdraw) upright(y, () => { const H = 100 * CS(); label(`${p[8] & 16 ? '▲ ' : ''}${r.name}  ·  ${p[7]}`, x, y - H - 16, nameColor(p[0]), 13); });
  mark('brouillard');
  drawPings(now);
  // indicateurs hors écran
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  drawOffscreen(b, now);
  if (S.hurtFlash && now - S.hurtFlash < 300) { ctx.fillStyle = `rgba(255,0,0,${0.25 * (1 - (now - S.hurtFlash) / 300)})`; ctx.fillRect(0, 0, VW, VH); }
  const me = b.pm.get(S.you);
  if (me && me[3] / me[4] < 0.3 && me[6] === 0) {
    const g = ctx.createRadialGradient(VW / 2, VH / 2, Math.min(VW, VH) * 0.35, VW / 2, VH / 2, Math.max(VW, VH) * 0.7);
    g.addColorStop(0, 'rgba(255,0,0,0)'); g.addColorStop(1, `rgba(255,0,0,${0.25 + Math.sin(now / 200) * 0.1})`);
    ctx.fillStyle = g; ctx.fillRect(0, 0, VW, VH);
  }
  if (S.rts && S.rts.drag) { const d_ = S.rts.drag; ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.strokeStyle = '#7dff8a'; ctx.lineWidth = 1.5; ctx.fillStyle = 'rgba(125,255,138,.1)'; const rx = Math.min(d_.x0, S.mouse.x), ry = Math.min(d_.y0, S.mouse.y), rw = Math.abs(S.mouse.x - d_.x0), rh = Math.abs(S.mouse.y - d_.y0); ctx.fillRect(rx, ry, rw, rh); ctx.strokeRect(rx, ry, rw, rh); }
  drawMinimap(b, now);
  mark('hud');
}

function label(txt, x, y, col = '#fff', size = 15) {
  if (TMODE === 'g' && TK !== 1) return upright(y, () => label(txt, x, y, col, size));
  ctx.font = `600 ${size}px Fredoka, sans-serif`; ctx.textAlign = 'center';
  ctx.lineWidth = 4; ctx.strokeStyle = 'rgba(0,0,0,.75)'; ctx.strokeText(txt, x, y);
  ctx.fillStyle = col; ctx.fillText(txt, x, y);
}

// poisson ondulant : le sprite est découpé en tranches décalées par une onde (queue à gauche, tête à droite)
function drawFish(name, x, y, w, ang, phase, amp, filter, alpha = 1, N = 7) {
  const im = IMG[name];
  if (!im) return;
  const h = w * im.height / im.width;
  ctx.save();
  ctx.translate(x, y); ctx.rotate(ang);
  const src = filter ? tinted(im, filter) : im;
  if (alpha < 1) ctx.globalAlpha *= alpha;
  const sw = im.width / N, dw = w / N;
  for (let i = 0; i < N; i++) {
    const tail = 1 - i / N;
    const off = Math.sin(phase - i * 0.75) * amp * tail * tail;
    ctx.drawImage(src, i * sw, 0, sw + 1, im.height, -w / 2 + i * dw, -h / 2 + off, dw + 1, h);
  }
  ctx.restore();
}

function drawLarva(l, x, y, ang, now) {
  const kind = S.kinds[l[1]], elite = (l[6] & 512) ? 2 : (l[6] & 256) ? 1 : 0, sz = (LSIZE[kind] || 50) * LS() * (elite === 2 ? 1.4 : elite ? 1.2 : 1);
  const A = an('l' + l[0]);
  const frozen = l[6] & 1, slowed = l[6] & 2;
  if (A.hit && now - A.hit < 110) { x += (Math.random() - 0.5) * 5; y += (Math.random() - 0.5) * 3; }
  // élan de morsure
  if (A.bite && now - A.bite < 240) { const k = (now - A.bite) / 240, d = Math.sin(k * Math.PI) * sz * 0.4; x += Math.cos(ang) * d; y += Math.sin(ang) * d; }
  shadow(x, y + sz * 0.18, sz * 0.38, sz * 0.13);
  const speed = frozen ? 0 : slowed ? 0.5 : 1;
  A.ph = (A.ph || l[0]) + speed * 0.25 * (kind === 'mutant_brute' ? 0.6 : 1);
  let filter = frozen ? 'hue-rotate(150deg) brightness(1.4) saturate(.6)' : (l[6] & 64) ? 'hue-rotate(70deg) saturate(1.6) brightness(.9)' : slowed ? 'hue-rotate(160deg) saturate(.7)' : undefined; // gelée, empoisonnée, ralentie
  const hitAge = A.hit ? now - A.hit : 1e9;
  if (hitAge < 60) filter = 'brightness(0) invert(1)'; // flash blanc pur au moment du coup
  else if (hitAge < 110) filter = 'brightness(2.2) saturate(.3)';
  else if (elite === 2) filter = 'sepia(1) saturate(3.2) hue-rotate(-38deg) brightness(.95)' + (filter ? ' ' + filter : ''); // Élite 2 : teinte rouge
  // écrasement / étirement : la larve s'allonge en filant et se tasse en ralentissant ; recul quand elle encaisse
  const dtf = Math.max(1, now - (A.lt || now - 16));
  const v = A.lx !== undefined ? Math.hypot(x - A.lx, y - A.ly) / dtf * 1000 : 0;
  A.lx = x; A.ly = y; A.lt = now;
  const vs = A.vs = (A.vs || 0) + (v - (A.vs || 0)) * 0.2, acc = vs - (A.pvs ?? vs); A.pvs = vs;
  let st = 1 + Math.min(0.16, vs * 0.0009) + Math.max(-0.1, Math.min(0.06, acc * 0.01));
  if (hitAge < 140) { const kb = Math.sin(hitAge / 140 * Math.PI); st *= 1 - 0.12 * kb; x -= Math.cos(ang) * kb * (kind === 'mutant_brute' ? 6 : 3); y -= Math.sin(ang) * kb * (kind === 'mutant_brute' ? 6 : 3); }
  const deform = !LOWQ && Math.abs(st - 1) > 0.01;
  if (deform) { ctx.save(); ctx.translate(x, y); ctx.rotate(ang); ctx.scale(st, 1 / Math.sqrt(st)); ctx.rotate(-ang); ctx.translate(-x, -y); }
  const amp_ = frozen || LOWQ ? 0 : sz * 0.09, nseg = QUAL === 'haute' ? 7 : QUAL === 'moyenne' ? 4 : 1;
  if (elite && LOWQ) { // qualité basse : un simple anneau coloré au lieu du liseré
    ctx.strokeStyle = elite === 2 ? '#ff3b2e' : '#ff9a2e'; ctx.lineWidth = elite === 2 ? 4 : 2.5;
    ctx.beginPath(); ctx.ellipse(x, y, sz * 0.52, sz * 0.32, 0, 0, 7); ctx.stroke();
  } else if (elite) { // liseré des Élites : silhouette colorée qui passe du rouge à l'orange puis au jaune (plus épaisse pour l'Élite 2)
    const sil = ELITE_RIM[Math.round((Math.sin(now / 260 + l[0]) + 1) * 2)]; // rouge → orange → jaune → orange → rouge
    const w = elite === 2 ? 3.2 : 1.8;
    for (const [ox, oy] of [[w, 0], [-w, 0], [0, w], [0, -w]]) drawFish(kind, x + ox, y + oy, sz, ang, A.ph, amp_, sil, 1, nseg);
  }
  drawFish(kind, x, y, sz, ang, A.ph, amp_, filter, 1, nseg);
  if (deform) ctx.restore();
  if (frozen) { ctx.strokeStyle = 'rgba(200,245,255,.8)'; ctx.lineWidth = 2; ctx.strokeRect(x - sz * 0.45, y - sz * 0.3, sz * 0.9, sz * 0.6); }
  if (l[6] & 8) { ctx.strokeStyle = '#7dff8a'; ctx.lineWidth = 3; ctx.beginPath(); ctx.ellipse(x, y + sz * 0.15, sz * 0.5, sz * 0.2, 0, 0, 7); ctx.stroke(); label('allié', x, y - sz * 0.62, '#7dff8a', 11); }
  if (l[6] & 32) { // piquée par la seringue : sera convertie si elle meurt
    ctx.strokeStyle = '#7dff8a'; ctx.lineWidth = 3; ctx.setLineDash([7, 5]); ctx.lineDashOffset = -now / 40;
    ctx.beginPath(); ctx.arc(x, y, sz * 0.62, 0, 7); ctx.stroke(); ctx.setLineDash([]); ctx.lineDashOffset = 0;
    ctx.fillStyle = '#7dff8a'; ctx.font = '700 16px Fredoka, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('🧬', x, y - sz * 0.62);
  }
  if (l[6] & 16) { ctx.strokeStyle = '#ffe14d'; ctx.lineWidth = 2; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.arc(x, y, sz * 0.55, 0, 7); ctx.stroke(); ctx.setLineDash([]); }
  if (l[6] & 128) { ctx.strokeStyle = `rgba(176,112,255,${0.6 + Math.sin(now / 140) * 0.25})`; ctx.lineWidth = 2.5; ctx.setLineDash([3, 5]); ctx.beginPath(); ctx.arc(x, y, sz * 0.6, 0, 7); ctx.stroke(); ctx.setLineDash([]); } // malade (Épidémie)
  if (l[6] & 4) label('!', x, y - sz * 0.5 - Math.abs(Math.sin(now / 150)) * 4, '#ff5d5d', 16);
  // lueur des mutants
  if (kind === 'mutant_spitter' && A.atk && now - A.atk < 300) { ctx.fillStyle = 'rgba(166,255,60,.5)'; ctx.beginPath(); ctx.arc(x + Math.cos(ang) * sz * 0.45, y + Math.sin(ang) * sz * 0.45, 10, 0, 7); ctx.fill(); }
  if (l[5] < 100) hpBar(x, y - sz * 0.55, Math.max(26, sz * 0.6), l[5] / 100, '#ff6b6b', 4);
}

function drawTower(x, y, i, hp, mx, A, now) {
  shadow(x, y, 95, 28);
  if (hp > 0) {
    const firing = A.fire && now - A.fire < 300 ? 1 - (now - A.fire) / 300 : 0;
    const breathe = 1 + Math.sin(now / 520 + i) * 0.012;
    const flash = A.hit && now - A.hit < 90;
    drawSprite('zebra_tower', x, y + 20, 220 * (1 + firing * 0.04), { sy: breathe * (1 - firing * 0.05), filter: flash ? 'brightness(1.8)' : undefined });
    // bulle : reflets et charge de tir
    const bx = x, by = y - 165;
    ctx.save();
    ctx.globalAlpha = 0.35 + Math.sin(now / 300 + i) * 0.1;
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(bx - 12, by - 8, 28, Math.PI * 1.1 + Math.sin(now / 700) * 0.2, Math.PI * 1.45 + Math.sin(now / 700) * 0.2); ctx.stroke();
    ctx.restore();
    const charge = A.fire ? Math.min(1, (now - A.fire) / 1150) : 0;
    if (charge > 0.6 && charge < 1) { ctx.fillStyle = `rgba(90,184,255,${(charge - 0.6) * 1.5})`; ctx.beginPath(); ctx.arc(bx, by + 20, 10 + charge * 12, 0, 7); ctx.fill(); }
    if (firing) { ctx.fillStyle = `rgba(160,220,255,${firing})`; ctx.beginPath(); ctx.arc(bx, by + 20, 30 * firing + 10, 0, 7); ctx.fill(); }
    // petites bulles qui montent
    for (let k = 0; k < 3; k++) { const tt = (now / 1600 + k / 3 + i * 0.13) % 1; ctx.fillStyle = `rgba(220,245,255,${0.6 * (1 - tt)})`; ctx.beginPath(); ctx.arc(bx + Math.sin(tt * 9 + k) * 14, by + 30 - tt * 70, 3 + k, 0, 7); ctx.fill(); }
    hpBar(x, y - 225, 150, hp / mx, '#67b8ff', 8);
  } else {
    const k = A.deadAt ? Math.min(1, (now - A.deadAt) / 1300) : 1;
    ctx.save(); ctx.translate(x, y + 20); ctx.rotate(Math.sin(i) * 0.15 * k); ctx.translate(-x, -(y + 20));
    drawSprite('zebra_tower', x + (k < 1 ? (Math.random() - 0.5) * 8 * (1 - k) : 0), y + 20, 220, { alpha: 1 - 0.45 * k, filter: `grayscale(${Math.round(k * 4) / 4}) brightness(${1 - 0.55 * Math.round(k * 4) / 4})`, sy: 1 - 0.6 * k });
    ctx.restore();
    if (k < 1 && Math.random() < 0.5) burst(x + (Math.random() - 0.5) * 160, y - 40 * (1 - k), '#9a8b7a', 2, 80);
  }
}

function drawBoss(bx, by, b, now) {
  const A = an('boss');
  const alive = b.boss[0] > 0;
  const breathe = 1 + Math.sin(now / 650) * 0.03;
  const cast = A.cast && now - A.cast < 700 ? 1 - (now - A.cast) / 700 : 0;
  const col = ['166,255,60', '176,123,255', '90,184,255'][A.pat || 0];
  if (cast) { const g = ctx.createRadialGradient(bx, by, 50, bx, by, 380); g.addColorStop(0, `rgba(${col},${0.5 * cast})`); g.addColorStop(1, `rgba(${col},0)`); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(bx, by, 380, 0, 7); ctx.fill(); }
  A.ph = (A.ph || 0) + 0.06;
  const flash = A.hit && now - A.hit < 70;
  drawFish('boss_larva', bx, by + Math.sin(now / 400) * 10, 520 * breathe * (1 + cast * 0.06), Math.PI, A.ph, 16, flash ? 'brightness(1.6)' : undefined, alive ? 1 : 0.2, 14);
  if (b.boss[2]) {
    ctx.strokeStyle = `rgba(200,140,255,${0.5 + Math.sin(now / 200) * 0.2})`; ctx.lineWidth = 8; ctx.beginPath(); ctx.arc(bx, by, 300, 0, 7); ctx.stroke();
    ctx.fillStyle = 'rgba(180,120,255,.12)'; ctx.fill();
    for (let k = 0; k < 6; k++) { const a_ = now / 1500 + k * 1.047; ctx.fillStyle = 'rgba(230,200,255,.7)'; ctx.beginPath(); ctx.arc(bx + Math.cos(a_) * 300, by + Math.sin(a_) * 300, 6, 0, 7); ctx.fill(); }
  }
}

// défense automatique dessinée en volume : socle et cercle de sacs de sable au sol, arme debout
function drawDefense(d, a, now) {
  const { x, y, k } = d, A = an('df' + x + '_' + y);
  if (IMG['def_' + k]) { // ombre douce sous le pied, fondue sur les bords
    ctx.save(); ctx.translate(x, y + 3); ctx.scale(1, 0.62);
    const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 46);
    g.addColorStop(0, 'rgba(20,25,20,.42)'); g.addColorStop(0.6, 'rgba(20,25,20,.22)'); g.addColorStop(1, 'rgba(20,25,20,0)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, 46, 0, 7); ctx.fill(); ctx.restore();
  } else {
    ctx.fillStyle = '#8a8f94'; ctx.beginPath(); ctx.ellipse(x, y, 30, 22, 0, 0, 7); ctx.fill();
    ctx.strokeStyle = '#5a5f64'; ctx.lineWidth = 3; ctx.stroke();
  }
  const ca = Math.cos(a), sa = Math.sin(a), fire = A.fire && now - A.fire < 120 ? 1 - (now - A.fire) / 120 : 0;
  radioRing(S.lastSnap?.dfb?.[d.i], x, y, 62, 44, now);
  const spr = 'def_' + k;
  if (IMG[spr]) { // sprite généré (orienté vers la droite) : retourné selon la visée, recul au tir
    const W_ = { turret: 92, aa: 104, mortar: 92 }[k], rec = fire * (k === 'mortar' ? 0 : 5);
    // l'image est centrée sur son pied (socle), pas sur sa largeur (les canons dépassent d'un côté)
    const fo = IMG[spr] ? feetOff(spr) * W_ / IMG[spr].width * (ca < 0 ? -1 : 1) : 0;
    drawSprite(spr, x - fo - ca * rec, y + 4 + (k === 'mortar' ? fire * 4 : 0), W_, { flip: ca < 0 });
    upright(y, () => {
      if (!fire) return;
      const fx = x - fo + (k === 'turret' ? ca * 48 : k === 'aa' ? ca * 34 : ca * 26), fy = k === 'turret' ? y - 44 : k === 'aa' ? y - 102 : y - 88;
      ctx.fillStyle = `rgba(255,225,120,${fire})`; ctx.beginPath(); ctx.arc(fx, fy, 10 * fire + 4, 0, 7); ctx.fill();
    });
    return;
  }
  upright(y, () => {
    if (k === 'turret') {
      ctx.fillStyle = '#4b5359'; ctx.fillRect(x - 12, y - 40, 24, 38);
      ctx.fillStyle = '#2f3438'; ctx.fillRect(x - 16, y - 8, 32, 8);
      for (const o of [-6, 6]) { // canons jumelés
        ctx.strokeStyle = '#22272b'; ctx.lineWidth = 8; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(x - sa * o, y - 50 + ca * o * 0.5); ctx.lineTo(x + ca * 40 - sa * o, y - 50 + sa * 18 + ca * o * 0.5); ctx.stroke();
      }
      ctx.fillStyle = '#5d6b72'; ctx.beginPath(); ctx.ellipse(x, y - 50, 25, 18, 0, 0, 7); ctx.fill();
      ctx.strokeStyle = '#2f3438'; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = '#3fb8c4'; ctx.fillRect(x - 17, y - 54, 34, 5);
      if (fire) { ctx.fillStyle = `rgba(255,230,120,${fire})`; ctx.beginPath(); ctx.arc(x + ca * 44, y - 50 + sa * 20, 9 * fire + 3, 0, 7); ctx.fill(); }
      ctx.fillStyle = (now / 400 | 0) % 2 ? '#7dff8a' : '#2f7a3a'; ctx.beginPath(); ctx.arc(x, y - 64, 3, 0, 7); ctx.fill();
    } else if (k === 'aa') {
      ctx.fillStyle = '#5f6b45'; ctx.fillRect(x - 20, y - 34, 40, 32);
      ctx.fillStyle = '#48532f'; ctx.fillRect(x - 24, y - 8, 48, 8);
      const tx = ca * 26, rec = fire * 6;
      for (const o of [-9, -3, 3, 9]) { // quatre canons pointés vers le ciel
        ctx.strokeStyle = '#1e2218'; ctx.lineWidth = 7; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(x + o, y - 40); ctx.lineTo(x + o + tx - ca * rec, y - 96 + rec); ctx.stroke();
        ctx.strokeStyle = '#8a9470'; ctx.lineWidth = 2; ctx.stroke();
      }
      ctx.fillStyle = '#6f7d50'; ctx.beginPath(); ctx.ellipse(x, y - 40, 22, 12, 0, 0, 7); ctx.fill();
      ctx.strokeStyle = '#3a4228'; ctx.lineWidth = 2; ctx.stroke();
      const ra = now / 600; // radar qui tourne
      ctx.strokeStyle = '#ccd'; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(x - 26, y - 30); ctx.lineTo(x - 26, y - 52); ctx.stroke();
      ctx.fillStyle = '#dde3e8'; ctx.beginPath(); ctx.ellipse(x - 26, y - 56, 12 * Math.abs(Math.cos(ra)) + 2, 8, 0, 0, 7); ctx.fill();
      if (fire) { ctx.fillStyle = `rgba(255,220,120,${fire})`; ctx.beginPath(); ctx.arc(x + tx, y - 96, 10 * fire + 4, 0, 7); ctx.fill(); }
    } else { // mortier
      ctx.fillStyle = '#6b5a3a'; ctx.fillRect(x + 22, y - 18, 18, 14); ctx.fillRect(x + 26, y - 30, 14, 12); // caisses d'obus
      ctx.strokeStyle = '#3a301c'; ctx.lineWidth = 2; ctx.strokeRect(x + 22, y - 18, 18, 14); ctx.strokeRect(x + 26, y - 30, 14, 12);
      ctx.fillStyle = '#2f3438'; ctx.beginPath(); ctx.ellipse(x, y - 6, 22, 8, 0, 0, 7); ctx.fill();
      const rec = fire * 8, tx = ca * 14;
      ctx.strokeStyle = '#4d5a33'; ctx.lineWidth = 16; ctx.lineCap = 'butt';
      ctx.beginPath(); ctx.moveTo(x, y - 10); ctx.lineTo(x + tx, y - 56 + rec); ctx.stroke();
      ctx.strokeStyle = '#222'; ctx.lineWidth = 3; ctx.beginPath(); ctx.ellipse(x + tx, y - 56 + rec, 8, 4, 0, 0, 7); ctx.stroke();
      ctx.strokeStyle = '#3a4228'; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(x - 4, y - 30); ctx.lineTo(x - 18, y - 4); ctx.stroke();
      if (fire) { ctx.fillStyle = `rgba(255,200,120,${fire * 0.8})`; ctx.beginPath(); ctx.arc(x + tx, y - 62, 14 * fire + 4, 0, 7); ctx.fill(); }
    }
  });
}
function drawTurret(tu, x, y, now) {
  const A = an('tu' + tu[0]);
  const rec = A.fire && now - A.fire < 90 ? 1 - (now - A.fire) / 90 : 0;
  const a_ = tu[3];
  const rx = x - Math.cos(a_) * 5 * rec, ry = y - Math.sin(a_) * 3 * rec;
  shadow(x, y, 26);
  drawSprite('turret', rx, ry + 8, 62, { flip: Math.cos(a_) < 0 });
  if (rec) { ctx.fillStyle = `rgba(255,220,120,${rec})`; ctx.beginPath(); ctx.arc(x + Math.cos(a_) * 30, y - 26 + Math.sin(a_) * 18, 8 * rec + 3, 0, 7); ctx.fill(); }
  ctx.fillStyle = (now / 500 | 0) % 2 ? '#7dff8a' : '#2f7a3a'; ctx.beginPath(); ctx.arc(x, y - 52, 3, 0, 7); ctx.fill();
  hpBar(x, y - 62, 44, tu[4] / 100, playerColor(tu[5]), 4);
  ctx.fillStyle = playerColor(tu[5]); ctx.beginPath(); ctx.arc(x, y + 12, 4, 0, 7); ctx.fill();
}

function drawPlayer(p, r, x, y, aim, now, ghost = false) {
  const [id, , , hp, mhp, , st, lvl, fl, extra] = p;
  const col = playerColor(id);
  const A = an('p' + id);
  const base = `class_${r.cls}`;
  const bim = IMG[base];
  const H = (r.cls === 'tank' ? 112 : 100) * CS();
  const sc = bim ? H / bim.height : 1;
  // estimation du mouvement (phase de marche)
  if (!ghost) {
    const dt = Math.max(1, now - (A.lt || now - 16));
    const d = A.lx === undefined ? 0 : Math.hypot(x - A.lx, y - A.ly);
    A.v = (A.v || 0) * 0.8 + (d / dt * 1000) * 0.2;
    if (d > 0.3) { A.mdx = (A.mdx || 0) * 0.7 + (x - A.lx) / d * 0.3; A.mdy = (A.mdy || 0) * 0.7 + (y - A.ly) / d * 0.3; }
    A.phase = (A.phase || 0) + d;
    A.lx = x; A.ly = y; A.lt = now;
    if (fl & 8) { (A.trail ||= []).push({ x, y, t: now }); }
  }
  // direction du corps : sens du déplacement, sinon vers la visée
  let moving = A.v > 25, fdx = A.mdx || 0, fdy = A.mdy || 0;
  if (id === S.you && !ghost) {
    const kx = ((S.keys & 8) ? 1 : 0) - ((S.keys & 2) ? 1 : 0), ky = ((S.keys & 4) ? 1 : 0) - ((S.keys & 1) ? 1 : 0);
    moving = (kx || ky) && st === 0 && !S.chatOpen && !S.talentsOpen && !S.escOpen; fdx = kx; fdy = ky;
  }
  const face = moving && (fdx || fdy) ? Math.atan2(fdy, fdx) : aim;
  if (id === S.you && !ghost) S.myFace = face;
  const sector = ((Math.round(face / (Math.PI / 4)) % 8) + 8) % 8;
  let [suf, flip] = DIRMAP[sector];
  if (suf && !IMG[base + suf]) { suf = ''; flip = Math.cos(face) < 0; }
  const dirBase = base + suf;
  // traînée de dash
  if (A.trail) {
    A.trail = A.trail.filter((g) => now - g.t < 220);
    for (const g of A.trail) { const k = (now - g.t) / 220; drawSprite(dirBase, g.x, g.y, (IMG[dirBase] ? IMG[dirBase].width * sc : 60), { alpha: 0.35 * (1 - k), flip, filter: 'brightness(2) saturate(0)' }); }
  }
  // anneau de couleur au sol
  ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.globalAlpha *= 0.85;
  ctx.beginPath(); ctx.ellipse(x, y, H * 0.3, H * 0.11, 0, 0, 7); ctx.stroke(); ctx.globalAlpha = ghost ? 0.55 : 1;
  if (st === 1) {
    const dn = IMG[base + '_down'];
    if (dn) { const w = dn.width * sc; drawSprite(base + '_down', x, y + H * 0.12, w, { filter: 'saturate(.5)' }); }
    else drawSprite(base, x, y, H * 0.8, { center: true, rot: Math.PI / 2, filter: 'grayscale(.7)' });
    ctx.strokeStyle = '#7dff8a'; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(x, y - H * 0.2, H * 0.55, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, extra)); ctx.stroke();
    ctx.strokeStyle = 'rgba(125,255,138,.3)'; ctx.lineWidth = 3; ctx.beginPath(); ctx.ellipse(x, y, 95, 40, 0, 0, 7); ctx.stroke();
    // étoiles qui tournent
    for (let k = 0; k < 3; k++) { const a_ = now / 300 + k * 2.09; label('✦', x + Math.cos(a_) * 18, y - H * 0.45 + Math.sin(a_) * 6, '#ffe14d', 12); }
    label('À L\'AIDE !', x, y - H * 0.75 - Math.abs(Math.sin(now / 200)) * 8, '#ff8080', 16);
    label(r.name, x, y + 34, nameColor(id), 13);
    return;
  }
  // choix de la pose
  let frame = dirBase;
  const atk = A.atk && now - A.atk < 170, cast = A.cast && now - A.cast < 380;
  // les poses d'attaque/sort n'existent que de profil : utilisées à l'arrêt, tournées vers la visée
  if (!moving && suf === '' && cast && IMG[base + '_cast']) frame = base + '_cast';
  else if (!moving && suf === '' && atk && IMG[base + '_attack']) frame = base + '_attack';
  else if (moving) frame = [dirBase + '_walk1', dirBase, dirBase + '_walk2', dirBase][Math.floor(A.phase / 20) % 4];
  if (!IMG[frame]) frame = dirBase;
  if (!IMG[frame]) frame = base;
  const fim = IMG[frame];
  const w = fim ? fim.width * sc : H * 0.7;
  const bob = moving ? Math.abs(Math.sin(A.phase / 20 * Math.PI / 2)) * 3 : 0;
  if (moving && !ghost && now - (A.step || 0) > 260) {
    A.step = now; A.foot = !A.foot;
    footstep(id, x, y, face, A.foot, now);
  }
  const breathe = moving || atk || cast ? 1 : 1 + Math.sin(now / 420 + id) * 0.025;
  let ox = 0;
  if (atk && !moving) ox = -Math.cos(aim) * 3;
  // les poses d'attaque/sort sont plus larges : on aligne leurs pieds sur ceux de la pose de base
  if (frame !== dirBase && fim && IMG[dirBase]) ox += (feetOff(dirBase) - feetOff(frame)) * sc * (flip ? -1 : 1);
  const hurt = A.hurt && now - A.hurt < 140;
  const inv = fl & 32768, blink = inv && Math.sin(now / 70) > 0;
  drawSprite(frame, x + ox, y - bob, w, { flip, sy: breathe, alpha: inv ? (blink ? 0.45 : 0.9) : undefined,
    filter: hurt ? 'brightness(2.2) saturate(.4)' : blink ? 'brightness(1.5)' : undefined });
  // éclair de tir
  if (atk && r.cls !== 'tank' && r.cls !== 'cryo' && now - A.atk < 70) {
    const mxp = x + Math.cos(aim) * H * 0.5, myp = y - H * 0.5 + Math.sin(aim) * H * 0.3;
    ctx.fillStyle = 'rgba(255,230,120,.9)'; ctx.beginPath(); ctx.arc(mxp, myp, 7, 0, 7); ctx.fill();
  }
  // effets
  const cy = y - H * 0.45, R = H * 0.6;
  if (fl & 1) { ctx.strokeStyle = 'rgba(120,200,255,.8)'; ctx.fillStyle = 'rgba(120,200,255,.15)'; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(x, cy, R, 0, 7); ctx.fill(); ctx.stroke(); }
  if (fl & 2) { ctx.strokeStyle = 'rgba(255,220,120,.9)'; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(x, cy, R * 0.95, aim - 1, aim + 1); ctx.stroke(); }
  if (fl & 4) { ctx.fillStyle = 'rgba(255,180,70,.22)'; ctx.beginPath(); ctx.arc(x, cy, R * 0.9, 0, 7); ctx.fill(); }
  if (fl & 65536) { // protection des émetteurs : écailles bleues qui tournent
    ctx.strokeStyle = `rgba(90,160,255,${0.6 + Math.sin(now / 160) * 0.2})`; ctx.lineWidth = 3;
    for (let k = 0; k < 6; k++) { const a0 = now / 600 + k * Math.PI / 3; ctx.beginPath(); ctx.arc(x, cy, R * 0.98, a0, a0 + 0.6); ctx.stroke(); }
  }
  if (fl & 1048576) { ctx.fillStyle = `rgba(140,255,90,${0.18 + Math.sin(now / 110) * 0.08})`; ctx.strokeStyle = 'rgba(150,80,200,.8)'; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(x, cy, R, 0, 7); ctx.fill(); ctx.stroke(); } // traînée toxique : intouchable
  if (fl & 2048) { ctx.strokeStyle = `rgba(255,90,90,${0.5 + Math.sin(now / 150) * 0.2})`; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, cy, R * 1.05, 0, 7); ctx.stroke(); }
  if (fl & 4096) { ctx.fillStyle = `rgba(255,220,120,${0.15 + Math.sin(now / 120) * 0.08})`; ctx.beginPath(); ctx.arc(x, cy, R, 0, 7); ctx.fill(); }
  if (fl & 1024) { ctx.strokeStyle = '#8a9aa8'; ctx.lineWidth = 4; ctx.beginPath(); ctx.ellipse(x, y, H * 0.45, H * 0.16, 0, 0, 7); ctx.stroke(); }
  if (fl & 512) for (let k = 0; k < 3; k++) { const a_ = now / 250 + k * 2.09; label('✦', x + Math.cos(a_) * 16, y - H - 2 + Math.sin(a_) * 5, '#ffe14d', 12); }
  // produits du Pharmacologue : pastilles au-dessus de la tête
  { let px_ = x - 14; for (const [bit, col] of [[64, '#ff5d5d'], [128, '#5aa0ff'], [256, '#7dff8a'], [8192, '#888']]) if (fl & bit) { ctx.fillStyle = col; ctx.beginPath(); ctx.arc(px_, y - H - 26, 4.5, 0, 7); ctx.fill(); ctx.strokeStyle = '#000'; ctx.lineWidth = 1; ctx.stroke(); px_ += 10; } }
  // jauge de classe (pression du Bioréacteur)
  if (r.cls === 'bioreactor') {
    const v = (p[12] || 0) / 100, wv = 44, hot = r.cls === 'bioreactor' && v > 0.7;
    ctx.fillStyle = 'rgba(0,0,0,.6)'; ctx.fillRect(x - wv / 2 - 1, y + 8, wv + 2, 6);
    ctx.fillStyle = r.cls === 'pyro' ? '#ffb347' : v > 0.9 ? (((now / 120) | 0) % 2 ? '#ff3c3c' : '#fff') : hot ? '#ff7a2e' : '#7fd7ff';
    ctx.fillRect(x - wv / 2, y + 9, wv * v, 4);
  }
  if (ghost) return;
  hpBar(x, y - H - 9, 52, hp / mhp, '#7dff8a', 5);
}

// ---- jets du lance-flammes et de l'azote : particules (sprites flous pré-rendus, mélange additif pour le feu)
const PSPR = {};
function softBlob(key, inner, mid) {
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  gr.addColorStop(0, inner); gr.addColorStop(0.45, mid); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 64, 64); PSPR[key] = c;
}
softBlob('f0', 'rgba(255,255,225,1)', 'rgba(255,225,110,.85)');
softBlob('f1', 'rgba(255,205,90,1)', 'rgba(255,120,25,.7)');
softBlob('f2', 'rgba(255,110,35,.85)', 'rgba(170,35,10,.45)');
softBlob('smoke', 'rgba(70,64,60,.5)', 'rgba(50,46,44,.22)');
softBlob('m0', 'rgba(255,255,255,.95)', 'rgba(210,245,255,.6)');
softBlob('m1', 'rgba(215,245,255,.7)', 'rgba(140,210,255,.3)');
const STREAM = [];
function emitStream(kind, x, y, a, w, r) {
  const now = performance.now(), fire = kind === 'fire';
  const n = (LOWQ ? 4 : QUAL === 'moyenne' ? 7 : 11) * (fire ? 1 : 0.8);
  const ox = x + Math.cos(a) * 26, oy = y + Math.sin(a) * 16; // bout de la buse
  for (let i = 0; i < n; i++) {
    const da = (Math.random() * 2 - 1) * w * 0.75, life = (fire ? 360 : 420) * (0.7 + Math.random() * 0.5);
    const reach = r * (0.75 + Math.random() * 0.35);
    STREAM.push({ kind, x: ox, y: oy, dx: Math.cos(a + da) * reach, dy: Math.sin(a + da) * reach, t0: now - Math.random() * 70, life,
      s: 0.6 + Math.random() * 0.7, rot: Math.random() * 6.3, vr: (Math.random() - 0.5) * 12, shard: !fire && Math.random() < 0.35 });
  }
  if (fire && Math.random() < 0.6) STREAM.push({ kind: 'smoke', x: ox, y: oy, dx: Math.cos(a) * r * 0.9, dy: Math.sin(a) * r * 0.9 - 40, t0: now, life: 900, s: 1, rot: 0, vr: 0 });
  if (STREAM.length > 900) STREAM.splice(0, STREAM.length - 900);
}
function drawStreams(now) {
  if (!STREAM.length) return;
  let w = 0;
  const hw = VW / 2 / ZOOM + 80, hh = VH / 2 / ZOOM / TK + 80, cx = S.cam.x, cy = S.cam.y;
  const layers = [[], []]; // 0 : fumée / brume (normal), 1 : flammes (additif)
  for (const q of STREAM) {
    const k = (now - q.t0) / q.life;
    if (k >= 1) continue;
    STREAM[w++] = q;
    if (k < 0) continue;
    const e = k * (1.35 - 0.35 * k); // ralentit en fin de course
    const x = q.x + q.dx * e, y = q.y + q.dy * e - (q.kind === 'fire' ? 26 * k * k : q.kind === 'smoke' ? 30 * k : 0);
    if (Math.abs(x - cx) > hw || Math.abs(y - cy) > hh) continue;
    layers[q.kind === 'fire' ? 1 : 0].push([q, k, x, y]);
  }
  STREAM.length = w;
  for (const [q, k, x, y] of layers[0]) {
    if (q.kind === 'smoke') {
      const sz = 22 + 60 * k; ctx.globalAlpha = 0.55 * Math.sin(k * Math.PI);
      ctx.drawImage(PSPR.smoke, x - sz / 2, y - sz / 2, sz, sz);
    } else if (q.shard) { // éclat de glace qui tournoie
      const sz = 7 * q.s * (1 - 0.3 * k), r_ = q.rot + q.vr * k;
      ctx.globalAlpha = 1 - k * k;
      ctx.save(); ctx.translate(x, y); ctx.rotate(r_);
      ctx.fillStyle = 'rgba(225,250,255,.95)'; ctx.strokeStyle = '#5fc8ff'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(0, -sz * 1.6); ctx.lineTo(sz * 0.55, 0); ctx.lineTo(0, sz * 1.6); ctx.lineTo(-sz * 0.55, 0); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.restore();
      if (k > 0.55 && ((q.rot * 10) | 0) % 3 === 0) { // scintillement
        ctx.globalAlpha = (1 - k) * 1.6; ctx.fillStyle = '#fff';
        ctx.fillRect(x - 5, y - 0.75, 10, 1.5); ctx.fillRect(x - 0.75, y - 5, 1.5, 10);
      }
    } else { // brume d'azote
      const sz = (12 + 46 * k) * q.s;
      ctx.globalAlpha = 0.75 * (1 - k);
      ctx.drawImage(k < 0.35 ? PSPR.m0 : PSPR.m1, x - sz / 2, y - sz / 2, sz, sz);
    }
  }
  if (layers[1].length) {
    ctx.globalCompositeOperation = 'lighter';
    for (const [q, k, x, y] of layers[1]) {
      const sz = (10 + 46 * k) * q.s;
      ctx.globalAlpha = Math.pow(1 - k, 0.8) * 0.9;
      ctx.drawImage(k < 0.22 ? PSPR.f0 : k < 0.55 ? PSPR.f1 : PSPR.f2, x - sz / 2, y - sz / 2, sz, sz);
    }
    ctx.globalCompositeOperation = 'source-over';
  }
  ctx.globalAlpha = 1;
}
function drawFx(now, b) {
  const keep = [];
  for (const f of S.fx) {
    const age = Math.max(0, now - f.t0), k = age / (f.d || 600);
    if (k >= 1) continue;
    keep.push(f);
    if (f.k === 'chunk') { drawChunk(f, age, k); continue; }
    if (f.k === 'smoke') { const sz = f.s * (1 + k * 1.5); ctx.globalAlpha = 0.6 * Math.sin(k * Math.PI); ctx.drawImage(PSPR.smoke, f.x - sz / 2, f.y - 30 * k - sz / 2, sz, sz); continue; }
    if (f.k === 'part') {
      const tt = age / 1000;
      ctx.globalAlpha = 1 - k; ctx.fillStyle = f.c;
      ctx.fillRect(f.x + f.vx * tt - f.s / 2, f.y + f.vy * tt - f.s / 2, f.s, f.s);
    } else if (f.k === 'tracer') { // traçante anti-aérienne
      ctx.globalAlpha = 1 - k; ctx.strokeStyle = '#ffe08a'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(f.x0, f.y0); ctx.lineTo(f.x1, f.y1); ctx.stroke();
    } else if (f.k === 'ring') {
      ctx.globalAlpha = 1 - k; ctx.strokeStyle = f.c; ctx.lineWidth = 10 * (1 - k) + 2;
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r * (0.3 + 0.7 * Math.sqrt(k)), 0, 7); ctx.stroke();
      ctx.fillStyle = f.c; ctx.globalAlpha = 0.25 * (1 - k); ctx.fill();
    } else if (f.k === 'cone') {
      const p = b.pm.get(f.id);
      let x = f.x, y = f.y;
      if (p) { x = p[1]; y = p[2]; }
      if (f.id === S.you && S.pred) { x = S.pred.x; y = S.pred.y; }
      ctx.globalAlpha = f.kind === 'water' ? 0.55 * (1 - k * k) : (f.kind === 'cryo' || f.kind === 'fire' ? 0.12 : 0.45) * (1 - k); // flammes et azote : surtout des particules
      ctx.fillStyle = CONE_COL[f.kind] || '#f2ead2';
      if (f.kind === 'xray') ctx.globalAlpha = 0.7 * (1 - k);
      if (f.kind === 'water') { // jet d'eau de la Reine : gouttes cerclées qui filent dans le cône
        const ga_ = ctx.globalAlpha; ctx.globalAlpha = 0.95 * (1 - k * k); ctx.lineWidth = 2; ctx.strokeStyle = '#0d5aa8';
        for (let i = 0; i < 34; i++) { const an_ = f.a + (((i * 37) % 34) / 17 - 1) * f.w * 0.9, rr = f.r * ((k * 1.4 + i / 34) % 1);
          ctx.fillStyle = i % 2 ? '#e8f7ff' : '#8fd4ff'; ctx.beginPath(); ctx.arc(x + Math.cos(an_) * rr, y - 30 + Math.sin(an_) * rr, 6 + (i % 3) * 3, 0, 7); ctx.fill(); ctx.stroke(); }
        ctx.globalAlpha = ga_; ctx.fillStyle = '#1f7fd8';
      }
      ctx.beginPath(); ctx.moveTo(x, y - 30); ctx.arc(x, y - 30, f.r * (0.6 + 0.4 * k), f.a - f.w, f.a + f.w); ctx.closePath(); ctx.fill();
      if (f.kind !== 'cryo' && f.kind !== 'fire') { // arc de frappe qui balaie le cône
        const sw = f.a - f.w + 2 * f.w * Math.min(1, k * 1.6);
        ctx.globalAlpha = 0.9 * (1 - k); ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 7 * (1 - k) + 2;
        ctx.beginPath(); ctx.arc(x, y - 30, f.r * 0.85, Math.max(f.a - f.w, sw - 0.8), sw); ctx.stroke();
      }
    } else if (f.k === 'hitmark') {
      const s = 9 + 6 * (1 - k), g = 4;
      ctx.globalAlpha = 1 - k * k; ctx.lineCap = 'round';
      for (const [w, col] of [[6, 'rgba(0,0,0,.6)'], [3, f.c ? '#ffd34d' : '#ffffff']]) {
        ctx.strokeStyle = col; ctx.lineWidth = w; ctx.beginPath();
        for (const [sx, sy] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { ctx.moveTo(f.x + sx * g, f.y + sy * g); ctx.lineTo(f.x + sx * (g + s), f.y + sy * (g + s)); }
        ctx.stroke();
      }
    } else if (f.k === 'hitring') {
      ctx.globalAlpha = 1 - k; ctx.strokeStyle = f.c; ctx.lineWidth = 4 * (1 - k) + 1;
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r * (0.4 + 0.6 * k), 0, 7); ctx.stroke();
    } else if (f.k === 'cast') {
      ctx.globalAlpha = 1 - k; ctx.strokeStyle = f.c; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(f.x, f.y, 30 + 50 * k, 0, 7); ctx.stroke();
    } else if (f.k === 'lvl') {
      const p = b.pm.get(f.id); if (!p) continue;
      ctx.globalAlpha = 1 - k; label('NIVEAU ' + p[7] + ' !', p[1], p[2] - 120 - 40 * k, '#d9b8ff', 22);
      ctx.strokeStyle = '#b78bff'; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(p[1], p[2] - 40, 40 + 60 * k, 0, 7); ctx.stroke();
    } else if (f.k === 'buff') {
      // durée affichée via flags ; rien à dessiner ici
    } else if (f.k.startsWith('fx_')) {
      const kk = f.k.slice(3);
      const col = { taunt: '#ff5d5d', groupheal: '#7dff8a', epidemic: '#b070ff', revive: '#7dff8a', revived: '#7dff8a', repair: '#ffd34d', build: '#ffb347', wall: '#bff4ff', dash: '#fff', respawn: '#4dd2ff', eat: '#ffd34d' }[kk] || '#fff';
      const R = f.r || 80;
      ctx.globalAlpha = 1 - k; ctx.strokeStyle = col; ctx.lineWidth = 6 * (1 - k) + 1;
      ctx.beginPath(); ctx.arc(f.x, f.y, R * (0.2 + 0.8 * k), 0, 7); ctx.stroke();
      if (kk === 'taunt') label('PAR ICI LES LARVES !', f.x, f.y - 120, '#ff8080', 18);
      if (kk === 'eat') label('Miam !', f.x, f.y - 120 - 30 * k, '#ffd34d', 20);
    }
  }
  ctx.globalAlpha = 1;
  S.fx = keep.slice(QUAL === 'haute' ? -1500 : QUAL === 'moyenne' ? -700 : MINQ ? -140 : -250);
}
// ================================================================== rendu visuel : ombres, lumières, traces, ambiance
// ---- 8.1 ombres portées : un seul soleil en haut à gauche, ombres vers le bas à droite.
// Toutes les ombres sont peintes opaques dans une petite toile (basse résolution = bords doux), puis posées
// d'un coup avec une transparence unique : les ombres qui se chevauchent ne s'additionnent pas.
const SHD = { c: document.createElement('canvas'), boxes: [], prevBoxes: [], blobs: [], k: 0.33 };
SHD.g = SHD.c.getContext('2d');
if (window.__S) window.__SHD = SHD;
const SUN_X = 0.62, SUN_Y = 0.78; // direction de l'ombre au sol (repère du monde)
function shadowBlob(x, y, w, h) { SHD.blobs.push(x, y, w, h); } // w : largeur au sol, h : hauteur de l'objet
function hull(pts) { // enveloppe convexe (chaîne monotone)
  pts.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cr = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lo = [], up = [];
  for (const p of pts) { while (lo.length >= 2 && cr(lo[lo.length - 2], lo[lo.length - 1], p) <= 0) lo.pop(); lo.push(p); }
  for (let i = pts.length - 1; i >= 0; i--) { const p = pts[i]; while (up.length >= 2 && cr(up[up.length - 2], up[up.length - 1], p) <= 0) up.pop(); up.push(p); }
  return lo.slice(0, -1).concat(up.slice(0, -1));
}
function drawShadows(shx, shy) {
  const k = SHD.k, Wd = Math.ceil(VW * k), Hd = Math.ceil(VH * k), c = SHD.g;
  if (SHD.c.width !== Wd || SHD.c.height !== Hd) { SHD.c.width = Wd; SHD.c.height = Hd; }
  c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, Wd, Hd);
  const z = k * ZOOM;
  c.setTransform(z, 0, 0, z * TK, k * (VW / 2 + shx) - S.cam.x * z, k * (VH / 2 + shy) - S.cam.y * z * TK);
  c.fillStyle = '#000'; c.strokeStyle = '#000'; c.lineJoin = 'round';
  // boîtes (murs, murets, bâtiments, garde-corps) : relevées à l'image précédente
  c.beginPath();
  for (const [base, hgt] of SHD.prevBoxes) {
    const L = Math.min(90, hgt * 0.75), ox = SUN_X * L, oy = SUN_Y * L;
    const h = hull(base.map((p) => [p[0], p[1]]).concat(base.map((p) => [p[0] + ox, p[1] + oy])));
    h.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath();
  }
  c.fill();
  // occlusion au pied des murs : un liseré sombre tout autour de la base
  c.lineWidth = 9; c.globalAlpha = 0.6; c.beginPath();
  for (const [base] of SHD.prevBoxes) { base.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath(); }
  c.stroke(); c.globalAlpha = 1;
  // objets debout (arbres, personnages, larves, tours) : ellipse allongée dans la direction du soleil
  const B = SHD.blobs, ang = Math.atan2(SUN_Y, SUN_X);
  c.beginPath();
  for (let i = 0; i < B.length; i += 4) {
    const x = B[i], y = B[i + 1], w = B[i + 2], h = B[i + 3], L = h * 0.6;
    c.moveTo(x + w * 0.5, y); c.ellipse(x, y, w * 0.5, w * 0.24, 0, 0, 7); // contact au sol
    const cx = x + SUN_X * L * 0.5, cy = y + SUN_Y * L * 0.5, rx = L * 0.5 + w * 0.22, ry = w * 0.3;
    c.moveTo(cx + Math.cos(ang) * rx, cy + Math.sin(ang) * rx); c.ellipse(cx, cy, rx, ry, ang, 0, 7);
  }
  c.fill();
  SHD.blobs.length = 0;
  ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 0.38; ctx.imageSmoothingEnabled = true;
  ctx.drawImage(SHD.c, 0, 0, Wd * DPR / k, Hd * DPR / k);
  ctx.restore();
}
// ---- 8.1 calque de lumière additif (bouches de tir, flammes, explosions, émetteurs, lampes)
const LSPR = {};
function lightSpr(rgb) {
  let c = LSPR[rgb];
  if (!c) {
    c = document.createElement('canvas'); c.width = c.height = 64;
    const g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, `rgba(${rgb},1)`); gr.addColorStop(0.35, `rgba(${rgb},.45)`); gr.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = gr; g.fillRect(0, 0, 64, 64); LSPR[rgb] = c;
  }
  return c;
}
const LIGHTS = []; // lumières de l'image : x, y, rayon, couleur, intensité
function light(x, y, r, rgb, a) { LIGHTS.push([x, y, r, rgb, a]); }
function flashLight(x, y, r, rgb, a, d) { if (!LOWQ) S.tlights.push({ x, y, r, rgb, a, d, t0: performance.now() }); }
function drawLights(now) {
  if (LOWQ) { LIGHTS.length = 0; S.tlights.length = 0; return; }
  S.tlights = S.tlights.filter((l) => now - l.t0 < l.d);
  for (const l of S.tlights) { const k = (now - l.t0) / l.d; light(l.x, l.y, l.r * (1 + 0.2 * k), l.rgb, l.a * (1 - k) * (1 - k)); }
  if (!LIGHTS.length) return;
  const hw = VW / 2 / ZOOM, hh = VH / 2 / ZOOM / TK;
  ctx.globalCompositeOperation = 'lighter';
  for (const [x, y, r, rgb, a] of LIGHTS) {
    if (Math.abs(x - S.cam.x) > hw + r || Math.abs(y - S.cam.y) > hh + r) continue;
    ctx.globalAlpha = Math.min(1, a);
    ctx.drawImage(lightSpr(rgb), x - r, y - r, r * 2, r * 2);
  }
  ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
  LIGHTS.length = 0;
}
// ---- 8.2 traces persistantes : cratères, brûlures, flaques d'acide, givre, restes de larves (60 s)
const DECAL_LIFE = 60000, DECAL_FADE = 20000;
const DSPR = {};
function decalSpr(kind, v) {
  const key = kind + v;
  if (DSPR[key]) return DSPR[key];
  const N = 128, c = document.createElement('canvas'); c.width = c.height = N;
  const g = c.getContext('2d');
  let seed = v * 977 + kind.length * 131;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const blob = (x, y, r, col0, col1) => { const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, col0); gr.addColorStop(1, col1); g.fillStyle = gr; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); };
  const C = N / 2;
  if (kind === 'scorch' || kind === 'crater') {
    for (let i = 0; i < 9; i++) { const a = rnd() * 6.28, d = rnd() * 22; blob(C + Math.cos(a) * d, C + Math.sin(a) * d, 26 + rnd() * 20, 'rgba(20,16,12,.75)', 'rgba(20,16,12,0)'); }
    for (let i = 0; i < 26; i++) { const a = rnd() * 6.28, d = 30 + rnd() * 30; g.fillStyle = `rgba(25,20,15,${0.3 + rnd() * 0.4})`; g.beginPath(); g.arc(C + Math.cos(a) * d, C + Math.sin(a) * d, 1 + rnd() * 3, 0, 7); g.fill(); } // suie projetée
    if (kind === 'crater') {
      blob(C, C, 24, 'rgba(10,8,6,.9)', 'rgba(10,8,6,.35)');
      g.strokeStyle = 'rgba(150,125,90,.55)'; g.lineWidth = 4; g.beginPath(); g.arc(C, C, 25, 0, 7); g.stroke(); // bourrelet de terre
      for (let i = 0; i < 12; i++) { const a = rnd() * 6.28, d = 27 + rnd() * 10; g.fillStyle = 'rgba(120,95,65,.7)'; g.beginPath(); g.ellipse(C + Math.cos(a) * d, C + Math.sin(a) * d, 2 + rnd() * 3, 1.5 + rnd() * 2, a, 0, 7); g.fill(); }
    }
  } else if (kind === 'burn') {
    for (let i = 0; i < 8; i++) { const a = rnd() * 6.28, d = rnd() * 26; blob(C + Math.cos(a) * d, C + Math.sin(a) * d, 22 + rnd() * 18, 'rgba(30,18,10,.7)', 'rgba(40,25,10,0)'); }
    for (let i = 0; i < 18; i++) { const a = rnd() * 6.28, d = rnd() * 34; g.fillStyle = `rgba(${rnd() < 0.5 ? '90,60,35' : '15,10,8'},.55)`; g.fillRect(C + Math.cos(a) * d, C + Math.sin(a) * d, 2 + rnd() * 4, 1 + rnd() * 2); } // herbe calcinée
  } else if (kind === 'acid') {
    for (let i = 0; i < 6; i++) { const a = rnd() * 6.28, d = rnd() * 20; blob(C + Math.cos(a) * d, C + Math.sin(a) * d, 18 + rnd() * 16, 'rgba(150,240,40,.75)', 'rgba(110,200,20,0)'); }
    blob(C - 8, C - 8, 10, 'rgba(240,255,200,.55)', 'rgba(240,255,200,0)'); // reflet
    for (let i = 0; i < 7; i++) { const a = rnd() * 6.28, d = 34 + rnd() * 18; blob(C + Math.cos(a) * d, C + Math.sin(a) * d, 3 + rnd() * 4, 'rgba(150,240,40,.8)', 'rgba(150,240,40,0)'); } // gouttes
  } else if (kind === 'frost') {
    blob(C, C, 44, 'rgba(225,248,255,.7)', 'rgba(190,235,255,0)');
    g.strokeStyle = 'rgba(245,253,255,.75)'; g.lineWidth = 1.5;
    for (let i = 0; i < 14; i++) { const a = rnd() * 6.28, l = 20 + rnd() * 36; g.beginPath(); g.moveTo(C, C); g.lineTo(C + Math.cos(a) * l, C + Math.sin(a) * l); g.stroke(); g.beginPath(); g.moveTo(C + Math.cos(a) * l * 0.6, C + Math.sin(a) * l * 0.6); g.lineTo(C + Math.cos(a + 0.5) * l * 0.8, C + Math.sin(a + 0.5) * l * 0.8); g.stroke(); }
  } else { // splat : restes de larve
    for (let i = 0; i < 7; i++) { const a = rnd() * 6.28, d = rnd() * 22; blob(C + Math.cos(a) * d, C + Math.sin(a) * d, 14 + rnd() * 14, 'rgba(105,125,45,.8)', 'rgba(90,110,40,0)'); }
    for (let i = 0; i < 10; i++) { const a = rnd() * 6.28, d = 28 + rnd() * 28; blob(C + Math.cos(a) * d, C + Math.sin(a) * d, 2 + rnd() * 4, 'rgba(160,190,70,.85)', 'rgba(160,190,70,0)'); }
  }
  DSPR[key] = c;
  return c;
}
function addDecal(k, x, y, r) { if (MINQ) return; S.decals.push({ k, x, y, r, rot: Math.random() * 6.28, v: (Math.random() * 4) | 0, t0: performance.now() }); }
function drawDecals(now) {
  const hw = VW / 2 / ZOOM + 80, hh = VH / 2 / ZOOM / TK + 80;
  for (const d of S.decals) {
    const age = now - d.t0;
    if (d.k === 'print') {
      const pa = Math.max(0, 1 - age / 8000);
      if (pa <= 0) continue;
      ctx.globalAlpha = pa; ctx.fillStyle = d.c;
      ctx.beginPath(); ctx.ellipse(d.x, d.y, 5, 3, d.a, 0, 7); ctx.fill();
      continue;
    }
    if (Math.abs(d.x - S.cam.x) > hw + d.r || Math.abs(d.y - S.cam.y) > hh + d.r) continue;
    const a = Math.min(1, (DECAL_LIFE - age) / DECAL_FADE, age / 120);
    if (a <= 0) continue;
    ctx.globalAlpha = a * (d.k === 'acid' ? 0.8 : 0.85);
    const R = d.r * 1.35;
    ctx.save(); ctx.translate(d.x, d.y); ctx.rotate(d.rot || 0);
    ctx.drawImage(decalSpr(d.k, d.v || 0), -R, -R, R * 2, R * 2);
    ctx.restore();
  }
  ctx.globalAlpha = 1;
  if (S.decals.length > 40) S.decals = S.decals.filter((d) => now - d.t0 < (d.k === 'print' ? 8000 : DECAL_LIFE));
  const dmax = QUAL === 'haute' ? 450 : QUAL === 'moyenne' ? 260 : 120;
  if (S.decals.length > dmax) S.decals = S.decals.slice(-dmax);
}
// ---- 8.2 variation du sol : fissures et herbe sèche posées selon la graine (rendu dans les tuiles)
function drawGroundVariation(c, view) {
  const CELL = 170, m = S.map, W = S.world;
  for (let gx = Math.floor(view[0] / CELL); gx <= Math.floor(view[2] / CELL); gx++) {
    for (let gy = Math.floor(view[1] / CELL); gy <= Math.floor(view[3] / CELL); gy++) {
      const h = rhash(gx * 7.1 + (m.seed || 0) * 0.37, gy * 3.3), h2 = rhash(gx + 0.5, gy * 1.7 + 9);
      const x = (gx + 0.2 + h2 * 0.6) * CELL, y = (gy + 0.2 + rhash(gx * 2, gy) * 0.6) * CELL;
      if (x > m.shoreX - 520 || W.insideLab(x, y) || (W.pathDist && W.pathDist(x, y) < 120)) continue;
      const bk = biomeAt(x), dry = bk === 'lande' || bk === 'rocailles';
      if (h < (dry ? 0.22 : 0.07)) { // fissures ramifiées
        c.strokeStyle = 'rgba(55,40,25,.32)'; c.lineCap = 'round';
        const branch = (x0, y0, a, l, w, d) => {
          let px = x0, py = y0;
          c.lineWidth = w; c.beginPath(); c.moveTo(px, py);
          for (let i = 0; i < 5; i++) { a += (rhash(px, py) - 0.5) * 0.9; px += Math.cos(a) * l / 5; py += Math.sin(a) * l / 5; c.lineTo(px, py); if (d < 2 && rhash(py, px) < 0.3) { c.stroke(); branch(px, py, a + (rhash(px, d) < 0.5 ? 0.8 : -0.8), l * 0.5, w * 0.6, d + 1); c.lineWidth = w; c.beginPath(); c.moveTo(px, py); } }
          c.stroke();
        };
        const a0 = h2 * 6.28;
        branch(x, y, a0, 50 + h * 120, 2, 0); branch(x, y, a0 + Math.PI, 30 + h2 * 50, 1.6, 1);
      } else if (h > (dry ? 0.7 : 0.88)) { // touffe d'herbe sèche
        c.fillStyle = dry ? 'rgba(190,165,95,.28)' : 'rgba(170,165,80,.2)';
        c.beginPath(); c.ellipse(x, y, 34 + h2 * 20, 20 + h2 * 10, h * 3, 0, 7); c.fill();
        c.strokeStyle = dry ? 'rgba(170,140,70,.6)' : 'rgba(150,150,70,.5)'; c.lineWidth = 1.5;
        for (let i = 0; i < 12; i++) { const bx = x + (rhash(i, h) - 0.5) * 50, by = y + (rhash(h, i) - 0.5) * 24; c.beginPath(); c.moveTo(bx, by); c.lineTo(bx + (rhash(i, i + h) - 0.5) * 8, by - 6 - rhash(i * 3, h) * 6); c.stroke(); }
      }
    }
  }
}
// ---- 8.3 morts variées : on devine la cause d'après l'état de la larve et ce qui se passe autour
function deathKind(e, now) {
  const b = S.lastSnap;
  if (b) {
    let best = null, bd = 50;
    for (const l of b.l) { const d = Math.abs(l[2] - e.x) + Math.abs(l[3] - e.y); if (d < bd) { bd = d; best = l; } }
    if (best && best[6] & 1) return 'ice';
    for (const [fx_, fy_, fr] of b.fi || []) if (Math.hypot(fx_ - e.x, fy_ - e.y) < fr + 20) return 'fire';
    for (const [zx, zy, zr, zk] of b.rz || []) if (zk !== 'gel' && Math.hypot(zx - e.x, zy - e.y) < zr) return 'acid';
  }
  for (const q of S.recentBooms) if (now - q.t < 250 && Math.hypot(q.x - e.x, q.y - e.y) < q.r + 30) return q.kind;
  if (STREAM.length) for (let i = STREAM.length - 1; i >= Math.max(0, STREAM.length - 60); i--) { const q = STREAM[i]; if (q.kind === 'fire' && now - q.t0 < 300 && Math.hypot(q.x + q.dx - e.x, q.y + q.dy - e.y) < 90) return 'fire'; }
  return 'pop';
}
function larvaDeath(e, now) {
  const kind = deathKind(e, now), sz = (LSIZE[e.k] || 50) * LS();
  const near = nearCam(e.x, e.y, 1400);
  if (kind === 'ice') { // se fige puis se brise
    if (near) { burst(e.x, e.y, '#e6fbff', 14, 220); burst(e.x, e.y, '#8fdcff', 8, 160); for (let i = 0; i < 8; i++) chunk(e.x, e.y, '#d8f6ff', 4 + Math.random() * 4, now, 'shard'); }
    addDecal('frost', e.x, e.y, sz * 0.55);
    sfx.at('freeze', e.x, e.y, 0.35);
    return;
  }
  if (kind === 'blast') { // éclate en morceaux
    if (near) { burst(e.x, e.y, '#c9e86a', 16, 240); for (let i = 0; i < 9; i++) chunk(e.x, e.y, i % 2 ? '#8fae45' : '#c6d98a', 5 + Math.random() * 6, now); }
    addDecal('splat', e.x, e.y, sz * 0.75);
    sfx.at('squish', e.x, e.y, 0.5);
    return;
  }
  S.corpses.push({ k: e.k, x: e.x, y: e.y, a: e.a || 0, t0: now, dk: kind });
  if (kind === 'fire') { addDecal('burn', e.x, e.y, sz * 0.5); if (near) for (let i = 0; i < 4; i++) S.fx.push({ k: 'smoke', x: e.x + (Math.random() - 0.5) * 20, y: e.y - 10, t0: now + i * 120, d: 1300, s: 20 + Math.random() * 14 }); }
  else if (kind === 'acid') addDecal('acid', e.x, e.y, sz * 0.5);
  else { addDecal('splat', e.x, e.y, sz * 0.5); if (near) burst(e.x, e.y, '#c9e86a', 12, 160); }
  sfx.at('squish', e.x, e.y, 0.5);
}
const CORPSE_FILTER = { pop: 'grayscale(.6) brightness(1.2)', fire: 'grayscale(1) brightness(.28) sepia(.5)', acid: 'hue-rotate(40deg) saturate(1.8) brightness(1.1)' };
// morceau projeté en cloche (morts, douilles) : z = hauteur au-dessus du sol
function chunk(x, y, c, s, now, shape = 'blob') {
  if (LOWQ) return; // débris : seulement en haute et moyenne qualité
  const a = Math.random() * 6.283, v = 60 + Math.random() * 140;
  S.fx.push({ k: 'chunk', x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v * 0.7, vz: 160 + Math.random() * 180, c, s, shape, rot: Math.random() * 6, vr: (Math.random() - 0.5) * 16, t0: now, d: 1600 });
}
function drawChunk(f, age, k) {
  const tt = age / 1000, G = 700;
  const tl = (2 * f.vz) / G, tf = Math.min(tt, tl); // le morceau s'arrête à l'atterrissage
  const x = f.x + f.vx * tf, y = f.y + f.vy * tf, z = Math.max(0, f.vz * tf - G * tf * tf / 2);
  ctx.globalAlpha = k > 0.7 ? (1 - k) / 0.3 : 1;
  if (z > 1) { ctx.fillStyle = 'rgba(0,0,0,.25)'; ctx.fillRect(x - f.s / 2, y - 1, f.s, 2); }
  ctx.save(); ctx.translate(x, y - z / TK); ctx.rotate(f.rot + f.vr * tf);
  ctx.fillStyle = f.c;
  if (f.shape === 'shard') { ctx.beginPath(); ctx.moveTo(0, -f.s); ctx.lineTo(f.s * 0.4, 0); ctx.lineTo(0, f.s); ctx.lineTo(-f.s * 0.4, 0); ctx.closePath(); ctx.fill(); ctx.strokeStyle = '#5fc8ff'; ctx.lineWidth = 1; ctx.stroke(); }
  else if (f.shape === 'casing') { ctx.fillRect(-f.s, -f.s * 0.35, f.s * 2, f.s * 0.7); ctx.fillStyle = 'rgba(255,255,255,.5)'; ctx.fillRect(-f.s, -f.s * 0.35, f.s * 2, f.s * 0.25); }
  else { ctx.beginPath(); ctx.ellipse(0, 0, f.s, f.s * 0.7, 0, 0, 7); ctx.fill(); }
  ctx.restore();
}
// ---- 8.4 ambiance : vignette, perspective atmosphérique, étalonnage selon la menace, météo
const OVL = { c: null, w: 0, h: 0 };
function overlayCanvas() {
  const w = Math.ceil(VW / 4), h = Math.ceil(VH / 4);
  if (OVL.c && OVL.w === w && OVL.h === h) return OVL.c;
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d');
  const at = g.createLinearGradient(0, 0, 0, h * 0.4); // le haut de l'écran est « plus loin » : voile bleuté
  at.addColorStop(0, 'rgba(175,205,240,.09)'); at.addColorStop(1, 'rgba(175,205,240,0)');
  g.fillStyle = at; g.fillRect(0, 0, w, h);
  const vg = g.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.42, w / 2, h / 2, Math.hypot(w, h) * 0.55);
  vg.addColorStop(0, 'rgba(0,0,8,0)'); vg.addColorStop(1, 'rgba(0,0,8,.32)');
  g.fillStyle = vg; g.fillRect(0, 0, w, h);
  Object.assign(OVL, { c, w, h });
  return c;
}
function drawGrade(b, me, now) {
  if (LOWQ) return;
  ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0);
  // étalonnage : la teinte dérive vers l'orange puis le rouge à chaque palier de menace
  const th = b.th ? b.th[0] : 1, t = Math.min(1, Math.max(0, (th - 3) / 24));
  if (t > 0) {
    ctx.globalCompositeOperation = 'multiply';
    ctx.fillStyle = `rgb(255,${Math.round(255 - 45 * t)},${Math.round(255 - 85 * t)})`;
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.globalCompositeOperation = 'source-over';
  }
  // vignette (plus marquée quand on a peu de vie)
  const low = me && me[6] === 0 ? Math.max(0, 1 - me[3] / me[4] / 0.5) : 0;
  ctx.globalAlpha = 1; ctx.imageSmoothingEnabled = true;
  ctx.drawImage(overlayCanvas(), 0, 0, cv.width, cv.height);
  if (low > 0) { ctx.globalAlpha = low * 0.8; ctx.drawImage(overlayCanvas(), 0, 0, cv.width, cv.height); }
  ctx.restore();
}
const WX = { rain: 0, sand: 0, drops: [], grains: [], last: 0 };
function drawWeather(now, b) {
  if (LOWQ || !S.pred) return;
  const dt = Math.min(0.05, (now - (WX.last || now)) / 1000); WX.last = now;
  const bk = biomeAt(S.cam.x);
  // la météo arrive et repart en douceur quand on change de biome
  WX.rain += ((bk === 'marais' ? 1 : bk === 'foret' ? 0.35 : 0) - WX.rain) * Math.min(1, dt * 0.6);
  WX.sand += ((bk === 'dunes' ? 1 : bk === 'lande' ? 0.25 : 0) - WX.sand) * Math.min(1, dt * 0.6);
  ctx.save(); ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  if (WX.rain > 0.02) {
    const n = Math.round((QUAL === 'haute' ? 180 : 100) * WX.rain);
    while (WX.drops.length < n) WX.drops.push({ x: Math.random() * VW, y: Math.random() * VH, v: 700 + Math.random() * 400, l: 10 + Math.random() * 12 });
    WX.drops.length = n;
    ctx.strokeStyle = `rgba(200,220,240,${0.35 * WX.rain})`; ctx.lineWidth = 1.2; ctx.beginPath();
    for (const d of WX.drops) {
      d.y += d.v * dt; d.x -= d.v * 0.18 * dt;
      if (d.y > VH || d.x < 0) { d.y = -20; d.x = Math.random() * (VW + 100); }
      ctx.moveTo(d.x, d.y); ctx.lineTo(d.x + d.l * 0.18, d.y - d.l);
    }
    ctx.stroke();
    ctx.fillStyle = `rgba(40,60,80,${0.08 * WX.rain})`; ctx.fillRect(0, 0, VW, VH); // ciel couvert
    // ronds de pluie au sol et sur l'eau, autour de la caméra
    if (Math.random() < dt * 30 * WX.rain) {
      const x = S.cam.x + (Math.random() - 0.5) * VW / ZOOM, y = S.cam.y + (Math.random() - 0.5) * VH / ZOOM / TK;
      if (S.fog.visible(x, y)) S.fx.push({ k: 'ring', x, y, r: 10, c: 'rgba(220,235,250,.7)', t0: now, d: 500 });
    }
  } else WX.drops.length = 0;
  if (WX.sand > 0.02) {
    const n = Math.round((QUAL === 'haute' ? 90 : 50) * WX.sand);
    while (WX.grains.length < n) WX.grains.push({ x: Math.random() * VW, y: Math.random() * VH, v: 260 + Math.random() * 260, l: 6 + Math.random() * 20, ph: Math.random() * 6 });
    WX.grains.length = n;
    ctx.strokeStyle = `rgba(235,215,160,${0.4 * WX.sand})`; ctx.lineWidth = 1.5; ctx.beginPath();
    for (const g of WX.grains) {
      g.x += g.v * dt; g.y += Math.sin(now / 400 + g.ph) * 20 * dt;
      if (g.x > VW + 30) { g.x = -30; g.y = Math.random() * VH; }
      ctx.moveTo(g.x, g.y); ctx.lineTo(g.x - g.l, g.y);
    }
    ctx.stroke();
    ctx.fillStyle = `rgba(220,190,120,${0.06 * WX.sand})`; ctx.fillRect(0, 0, VW, VH); // air chargé de sable
  } else WX.grains.length = 0;
  ctx.restore();
}
function drawPings(now) {
  S.pings = S.pings.filter((p) => now - p.t0 < 4000);
  for (const p of S.pings) {
    const k = ((now - p.t0) % 1000) / 1000, col = playerColor(p.id);
    ctx.strokeStyle = col; ctx.lineWidth = 4; ctx.globalAlpha = 1 - k;
    ctx.beginPath(); ctx.arc(p.x, p.y, 20 + 60 * k, 0, 7); ctx.stroke(); ctx.globalAlpha = 1;
    ctx.fillStyle = col; ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(p.x - 14, p.y - 34); ctx.lineTo(p.x + 14, p.y - 34); ctx.fill();
    label(S.roster[p.id]?.name || '', p.x, p.y - 42, nameColor(p.id), 14);
  }
}
function drawTexts(now) {
  S.texts = S.texts.filter((t) => now - t.t0 < 900).slice(MINQ ? -15 : LOWQ ? -25 : -60);
  for (const t of S.texts) {
    const k = (now - t.t0) / 900;
    const pop = 1 + 0.7 * Math.max(0, 1 - (now - t.t0) / 140);
    ctx.globalAlpha = 1 - k * k;
    label(t.s, t.x, t.y - 46 * Math.sqrt(k), t.c, Math.round((t.big ? 22 : t.own ? 18 : 12) * pop));
  }
  ctx.globalAlpha = 1;
}
function drawOffscreen(b, now) {
  const halfW = VW / 2, halfH = VH / 2;
  for (const p of b.p) {
    if (p[0] === S.you || p[6] === 2) continue;
    const r = S.roster[p[0]]; if (!r) continue;
    const sx = (p[1] - S.cam.x) * ZOOM, sy = (p[2] - S.cam.y) * ZOOM * TK;
    if (Math.abs(sx) < halfW - 20 && Math.abs(sy) < halfH - 20) continue;
    const a = Math.atan2(sy, sx);
    const k = Math.min((halfW - 60) / Math.abs(Math.cos(a) || 1e-6), (halfH - 90) / Math.abs(Math.sin(a) || 1e-6));
    const x = halfW + Math.cos(a) * k, y = halfH + Math.sin(a) * k;
    const col = playerColor(p[0]);
    const down = p[6] === 1;
    ctx.save(); ctx.translate(x, y);
    ctx.fillStyle = down ? (((now / 300) | 0) % 2 ? '#ff3c3c' : '#600') : col;
    ctx.rotate(a); ctx.beginPath(); ctx.moveTo(22, 0); ctx.lineTo(4, -12); ctx.lineTo(4, 12); ctx.fill(); ctx.rotate(-a);
    ctx.fillStyle = 'rgba(0,0,0,.6)'; ctx.beginPath(); ctx.arc(-4, 0, 22, 0, 7); ctx.fill();
    if (IMG['class_' + r.cls]) { const im = IMG['class_' + r.cls]; const h = 34, w = h * im.width / im.height; ctx.drawImage(im, -4 - w / 2, -h / 2, w, h); }
    ctx.restore();
    const d = Math.round(Math.hypot(p[1] - S.cam.x, p[2] - S.cam.y) / 100);
    label(`${r.name}${down ? ' À TERRE' : ''} · ${d * 10} m`, x, y + 38, down ? '#ff8080' : nameColor(p[0]), 13);
  }
}
function drawMinimap(b, now) {
  const m = S.map;
  if (!mapCanvas) return;
  const P = mm.width, R = P / 2, k = P / MM_RANGE, c = mmCenter();
  const ox = c.x - MM_RANGE / 2, oy = c.y - MM_RANGE / 2;
  mctx.setTransform(1, 0, 0, 1, 0, 0);
  mctx.clearRect(0, 0, P, P);
  mctx.save();
  mctx.beginPath(); mctx.arc(R, R, R - 1, 0, 7); mctx.clip();
  mctx.fillStyle = '#0b1418'; mctx.fillRect(0, 0, P, P);
  mctx.drawImage(mapCanvas, -ox * k, -oy * k);
  const toM = (x, y) => [(x - ox) * k, (y - oy) * k];
  const inside = (mx, my) => (mx - R) ** 2 + (my - R) ** 2 < (R - 4 * DPR) ** 2;
  const dot = (x, y, r, col) => { const [mx, my] = toM(x, y); if (!inside(mx, my)) return; mctx.fillStyle = col; mctx.beginPath(); mctx.arc(mx, my, r * DPR, 0, 7); mctx.fill(); };
  // repère sur le bord du cercle pour ce qui est hors de portée
  const edge = (x, y, r, col) => {
    const [mx, my] = toM(x, y);
    if (inside(mx, my)) { mctx.fillStyle = col; mctx.beginPath(); mctx.arc(mx, my, r * DPR, 0, 7); mctx.fill(); return; }
    const a = Math.atan2(my - R, mx - R), ex = R + Math.cos(a) * (R - 8 * DPR), ey = R + Math.sin(a) * (R - 8 * DPR);
    mctx.fillStyle = col; mctx.strokeStyle = 'rgba(0,0,0,.6)'; mctx.lineWidth = 1 * DPR; mctx.beginPath();
    mctx.moveTo(ex + Math.cos(a) * 6 * DPR, ey + Math.sin(a) * 6 * DPR);
    mctx.lineTo(ex + Math.cos(a + 2.4) * 5 * DPR, ey + Math.sin(a + 2.4) * 5 * DPR); mctx.lineTo(ex + Math.cos(a - 2.4) * 5 * DPR, ey + Math.sin(a - 2.4) * 5 * DPR);
    mctx.closePath(); mctx.fill(); mctx.stroke();
  };
  b.gates.forEach((hp, i) => dot(m.gates[i].x, m.gates[i].y, 3.5, hp > 0 ? '#ffb347' : '#555'));
  for (const u of b.un || []) dot(u[2], u[3], 2.2, u[6] === S.you ? '#7dff8a' : '#b8f0c0');
  b.towers.forEach((hp, i) => dot(m.towers[i][0], m.towers[i][1], 4, hp > 0 ? '#67b8ff' : '#333'));
  dot(m.boss[0], m.boss[1], 7, b.boss[2] ? '#9b4dff' : '#ff4dd2');
  for (const l of b.l) if (S.fog.visible(l[2], l[3])) dot(l[2], l[3], 1.8, '#ff4040');
  for (const tu of b.tu) dot(tu[1], tu[2], 2, '#ffb347');
  edge(m.lab[0], m.lab[1], 4, '#7fffe9');
  for (const p of b.p) {
    if (p[6] === 2 || p[0] === S.you) continue;
    const blink = p[6] === 1 && ((now / 250) | 0) % 2;
    edge(p[1], p[2], 3.5, blink ? '#fff' : playerColor(p[0]));
  }
  for (const p of S.pings) {
    const [mx, my] = toM(p.x, p.y);
    if (inside(mx, my)) { mctx.strokeStyle = playerColor(p.id); mctx.lineWidth = 2 * DPR; mctx.beginPath(); mctx.arc(mx, my, (4 + ((now - p.t0) % 1000) / 100) * DPR, 0, 7); mctx.stroke(); }
    else edge(p.x, p.y, 4, playerColor(p.id));
  }
  // cône de vision (visée) + flèche d'orientation du corps
  const wm = screenToWorld(S.mouse.x, S.mouse.y), aim = S.pred ? Math.atan2(wm.y - S.pred.y, wm.x - S.pred.x) : 0;
  const g = mctx.createRadialGradient(R, R, 0, R, R, R * 0.6);
  g.addColorStop(0, 'rgba(255,255,220,.35)'); g.addColorStop(1, 'rgba(255,255,220,0)');
  mctx.fillStyle = g; mctx.beginPath(); mctx.moveTo(R, R); mctx.arc(R, R, R * 0.6, aim - 1.01, aim + 1.01); mctx.closePath(); mctx.fill();
  const f = S.myFace ?? aim;
  mctx.save(); mctx.translate(R, R); mctx.rotate(f);
  mctx.fillStyle = playerColor(S.you); mctx.strokeStyle = '#fff'; mctx.lineWidth = 1.5 * DPR;
  mctx.beginPath(); mctx.moveTo(9 * DPR, 0); mctx.lineTo(-6 * DPR, 6 * DPR); mctx.lineTo(-3 * DPR, 0); mctx.lineTo(-6 * DPR, -6 * DPR); mctx.closePath(); mctx.fill(); mctx.stroke();
  mctx.restore();
  mctx.restore();
  // anneau extérieur + points cardinaux
  mctx.strokeStyle = 'rgba(140,220,230,.6)'; mctx.lineWidth = 2 * DPR; mctx.beginPath(); mctx.arc(R, R, R - 1.5 * DPR, 0, 7); mctx.stroke();
  mctx.font = `700 ${10 * DPR}px Fredoka, sans-serif`; mctx.textAlign = 'center'; mctx.fillStyle = '#cfe';
  mctx.fillText('N', R, 12 * DPR); mctx.fillText('Mer ▸', P - 22 * DPR, R + 4 * DPR);
}

// ---- curseur très visible (couleurs changeantes) et chevron autour du joueur dans la direction visée
function drawAimUI(now) {
  const hidden = S.escOpen || S.talentsOpen || S.shopOpen || !$('end').classList.contains('hidden');
  cv.style.cursor = hidden ? 'default' : 'none';
  if (hidden) return;
  const hue = (now / 7) % 360, col = `hsl(${hue},100%,60%)`, col2 = `hsl(${(hue + 120) % 360},100%,62%)`;
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  // chevron double autour du joueur (pas en vue stratégique ni à terre)
  const meP = S.lastSnap?.pm.get(S.you);
  if (!S.rts && S.pred && meP && meP[6] === 0) {
    const px = (S.pred.x - S.cam.x) * ZOOM + VW / 2, py = (S.pred.y - S.cam.y) * ZOOM * TK + VH / 2 - 30 * ZOOM;
    const a = Math.atan2(S.mouse.y - py, S.mouse.x - px); // vers le curseur, à l'écran
    const R = Math.max(34, 62 * ZOOM), sz = Math.max(9, 14 * ZOOM);
    ctx.save(); ctx.translate(px, py); ctx.rotate(a);
    for (const [off, c, al] of [[R, col, 1], [R + sz * 0.95, col2, 0.75]]) {
      ctx.globalAlpha = al;
      ctx.beginPath(); ctx.moveTo(off - sz * 0.7, -sz); ctx.lineTo(off + sz * 0.3, 0); ctx.lineTo(off - sz * 0.7, sz);
      ctx.strokeStyle = 'rgba(0,0,0,.75)'; ctx.lineWidth = 8; ctx.stroke();
      ctx.strokeStyle = c; ctx.lineWidth = 4.5; ctx.stroke();
    }
    ctx.restore(); ctx.globalAlpha = 1;
  }
  // curseur : anneau + 4 traits + point central, contour sombre pour rester lisible partout
  const x = S.mouse.x, y = S.mouse.y, r = 15 + Math.sin(now / 160) * 1.5;
  for (const [w, c] of [[8, 'rgba(0,0,0,.8)'], [4, col]]) {
    ctx.strokeStyle = c; ctx.lineWidth = w;
    ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.stroke();
    ctx.beginPath();
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { ctx.moveTo(x + dx * (r - 6), y + dy * (r - 6)); ctx.lineTo(x + dx * (r + 9), y + dy * (r + 9)); }
    ctx.stroke();
  }
  ctx.fillStyle = 'rgba(0,0,0,.8)'; ctx.beginPath(); ctx.arc(x, y, 4.5, 0, 7); ctx.fill();
  ctx.fillStyle = col2; ctx.beginPath(); ctx.arc(x, y, 2.8, 0, 7); ctx.fill();
}

// portée de vue : amélioration d'équipe « Longue-vue » (boutique) et talent personnel « Œil de lynx »
function teamVision() { const up = S.lastSnap && S.lastSnap.up; return 1 + 0.15 * ((up && up.vision) || 0); }
function sightMul() { return 1 + 0.12 * ((S.me && S.me.tal && S.me.tal.sight) || 0); }

// ------------------------------------------------------------------ boucle
let lastRenderT = -1e9, perfAvg = 16, perfShow = false;

function frame(ts) {
  requestAnimationFrame(frame);
  // limite ~60-72 images/s sur les écrans rapides (le seuil de 12 ms garde toutes les images à 60 Hz)
  S.frames = (S.frames || 0) + 1;
  if (ts - lastRenderT < 12) return;
  const ft = ts - lastRenderT; lastRenderT = ts;
  const now = performance.now();
  perfAvg = perfAvg * 0.95 + Math.min(100, ft) * 0.05;
  if (perfShow) {
    const fps = Math.round(1000 / perfAvg), lagNet = NET.rtt > 120 || NET.snapMax > 250;
    $('perf').innerHTML = `<b>${fps} FPS</b> · rendu ${S.renderMs?.toFixed(1) || '?'} ms · qualité ${QUAL} (F4)<br>` +
      `ping <b>${Math.round(NET.rtt)} ms</b> · états toutes les ${Math.round(NET.snapDt)} ms (pire ${Math.round(NET.snapMax)} ms) · ${NET.kbps.toFixed(0)} Ko/s · larves ${S.lastSnap?.l.length || 0}<br>` +
      `<span style="color:${fps < 40 ? '#ff8080' : lagNet ? '#ffd34d' : '#7dff8a'}">${fps < 40 ? 'Machine trop lente pour la qualité actuelle' : lagNet ? 'Réseau instable (lag)' : 'Tout va bien'}</span>`;
  }
  autoQuality(ts);
  sendInput(now);
  if (S.map && S.phase !== 'lobby') {
    sfx.listener = S.cam;
    // en hauteur on voit plus loin : la caméra recule un peu
    const meH = S.lastSnap?.pm.get(S.you);
    const zt = meH && (meH[8] & 16) ? 0.78 : 1;
    S.zoomMul = (S.zoomMul || 1) + (zt - (S.zoomMul || 1)) * 0.06;
    // vue stratégique du Gérant (assis à son bureau)
    const seated = meH && (meH[8] & 16384);
    if (seated && !S.rts) { S.rts = { cam: { x: S.pred ? S.pred.x : 0, y: S.pred ? S.pred.y : 0 }, zoom: RTS_ZMIN, sel: new Set(), drag: null }; $('rts').classList.remove('hidden'); renderRts(); }
    if (!seated && S.rts) { S.rts = null; $('rts').classList.add('hidden'); }
    if (S.rts) rtsPan(now);
    S.viewMul = (S.viewMul || 1) + (teamVision() * sightMul() - (S.viewMul || 1)) * 0.05;
    ZOOM = S.rts ? BASEZOOM * DEFAULT_ZOOM * S.rts.zoom : BASEZOOM * (S.userZoom || 1) * S.zoomMul / S.viewMul;
    if (S.pred && S.lastSnap) {
      const x = S.pred.x, y = S.pred.y, m = S.map;
      const sea = Math.max(0, Math.min(1, (x - (m.shoreX - 1700)) / 1500));
      const lab = S.world.insideLab(x, y) ? 1 : 0;
      let near = 0;
      for (const l of S.lastSnap.l) if (Math.abs(l[2] - x) < 900 && Math.abs(l[3] - y) < 700) near++;
      const bossNear = Math.hypot(m.boss[0] - x, m.boss[1] - y) < 1500;
      S.combat = (S.combat || 0) * 0.98 + Math.min(1, bossNear ? 1 : near / 7) * 0.02;
      sfx.setMix({ ambient: 0.35 * sea, amb_land: 0, amb_lab: 0.35 * lab, music_explore: 0.22 * (1 - S.combat), music_combat: 0.26 * S.combat });
    }
    const r0 = performance.now(); render(now); S.renderMs = (S.renderMs || 0) * 0.9 + (performance.now() - r0) * 0.1;
    drawAimUI(now);
  } else {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#0d1b22'; ctx.fillRect(0, 0, cv.width, cv.height);
  }
}

(async () => {
  $('joinBtn').disabled = true;
  $('joinBtn').textContent = 'Chargement…';
  await loadAssets();
  fillMissingSprites(IMG);
  await sfx.load(manifest);
  $('joinBtn').disabled = false;
  $('joinBtn').textContent = 'Rejoindre l\'équipe';
  connect();
  requestAnimationFrame(frame);
  // test : ?auto=Nom&cls=tank&start=1
  const q = new URLSearchParams(location.search);
  if (q.get('auto')) {
    S.selCls = q.get('cls') || S.selCls;
    const tryJoin = () => { if (S.ws?.readyState === 1) { send({ t: 'join', name: q.get('auto'), cls: q.get('cls') || S.selCls }); if (q.get('start')) setTimeout(() => send({ t: 'start' }), 300); } else setTimeout(tryJoin, 100); };
    tryJoin();
    if (q.get('dbg')) S.autoDbg = JSON.parse(q.get('dbg'));
    if (QUALS.includes(q.get('qual'))) setQuality(q.get('qual')); // tests : mode graphique imposé
    if (q.get('tal')) setTimeout(() => toggleTalents(true), 1500);
    if (q.get('esc')) setTimeout(() => { toggleEsc(true); $('cheatPanel').classList.remove('hidden'); }, 1500);
    if (q.get('bench')) S.benchFn = () => { try {
      for (let i = 0; i < 10; i++) render(performance.now()); // chauffe : tuiles de sol créées avant la mesure
      S.prof = {}; const N = 60, t0 = performance.now();
      for (let i = 0; i < N; i++) render(performance.now());
      const tot = (performance.now() - t0) / N;
      const d = document.createElement('pre'); d.id = 'bench'; d.style.cssText = 'position:fixed;top:120px;left:240px;z-index:99;background:#000d;color:#7f7;font-size:16px;padding:10px';
      const NL = String.fromCharCode(10);
      d.textContent = `rendu moyen ${tot.toFixed(2)} ms` + NL + Object.entries(S.prof).map(([k, v]) => `${k.padEnd(10)} ${(v / N).toFixed(2)} ms`).join(NL) + NL + `larves ${S.lastSnap?.l.length}`;
      document.body.appendChild(d); S.prof = null;
      send({ t: 'chat', m: 'BENCH ' + d.textContent.split(NL).join(' | ') }); // relevé visible dans le journal du serveur (--debug)
    } catch (err) { const d = document.createElement('pre'); d.style.cssText = 'position:fixed;top:200px;left:300px;z-index:999;background:#000;color:#f66;font:14px monospace;padding:8px;white-space:pre-wrap;max-width:900px'; d.textContent = 'BENCH ERR ' + err.message + ' ' + (err.stack || '').slice(0, 600); document.body.appendChild(d); } };
    if (q.get('walk')) { S.keys = Number(q.get('walk')); S.mouse.l = true; S.mouse.x = innerWidth * 0.8; S.mouse.y = innerHeight / 2; }
  }
})();

