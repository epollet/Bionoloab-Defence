"""Banc d'essai automatique : mesure le serveur (et en option le rendu du navigateur) pour repérer une baisse
de performance avant un commit.

    python tools/bench.py              # serveur seul : ~1 min, sans réseau ni navigateur
    python tools/bench.py --render     # + rendu dans Edge/Chrome sans fenêtre (~2 min, port 8091)
    python tools/bench.py --save       # enregistre les résultats comme référence (tools/bench_ref.json)

Sans --save, les résultats sont comparés à la référence : toute mesure plus de 15 % moins bonne est signalée,
et le script se termine avec le code 1.

Scénario serveur (graine fixe) : 10 joueurs pilotés par l'IA (comme des mercenaires, toutes classes de départ),
menace 20, 60 s de jeu pour remplir la carte, puis 30 s mesurées. Le réseau est mesuré comme en vrai, pour chacun
des 10 joueurs : instantané filtré par sa vue, larves en différentiel (complet toutes les 2 s), état privé, puis
compression. « reseau_ms » est son coût moyen par pas (15 Hz), « tick_ms » le total pas + réseau. « instantane_complet_ko » donne la taille d'un instantané complet, pour comparaison. Rendu : une partie en menace 20 sur le port 8091 (serveur lancé en --debug), puis la page se
place au milieu des larves, brouillard coupé, et mesure 60 images. On relève le temps de pas (moyen, 95e centile, max), le nombre de larves, la taille d'un
instantané en JSON et ce qu'il pèse une fois compressé comme sur le réseau (permessage-deflate avec dictionnaire).
"""
import base64, json, os, random, shutil, socket, struct, subprocess, sys, tempfile, time, urllib.request, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "tools", "bench_ref.json")
TMP = tempfile.mkdtemp(prefix="bd_bench_")
os.environ["BD_PROGRESS"] = os.path.join(TMP, "progress.json")  # ne touche jamais data/progress.json
TOLERANCE = 1.15
OPTS = set(sys.argv[1:])  # gardé avant que l'import du serveur ne remplace sys.argv
LOWER_IS_BETTER = ("pas_moyen_ms", "pas_p95_ms", "reseau_ms", "tick_ms", "instantane_ko", "instantane_reseau_ko", "rendu_ms")


def bench_server():
    sys.argv = ["server.py"]
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import server as S
    S.broadcast = lambda *a, **k: None
    g = S.GAME
    random.seed(1)
    g.reset()
    g.add_player("B0", "gunner")
    g.start()
    for q in list(g.players.values()):
        del g.players[q.id]
    g.threat_lvl = 20
    for k in range(10):  # 10 joueurs pilotés par l'IA
        g.spawn_merc(k)
    ps = list(g.players.values())
    dt = 1 / 30
    print("Serveur : 60 s de mise en place…", flush=True)
    for _ in range(30 * 60):
        g.step(dt)
        g.events = []
    ts, sizes, wires, fulls, nets = [], [], [], [], []
    comps = {q.id: zlib.compressobj(3, zlib.DEFLATED, -15, 8) for q in ps}
    lstates = {q.id: {} for q in ps}  # comme pour chaque connexion : larves en différentiel, complet toutes les 2 s
    print("Serveur : 30 s mesurées…", flush=True)
    for i in range(30 * 30):
        t0 = time.perf_counter()
        g.step(dt)
        ts.append(time.perf_counter() - t0)
        if i % S.SNAP_EVERY == 0:
            t1 = time.perf_counter()
            for q in ps:  # le travail réseau du serveur pour chacun des 10 joueurs
                q_raw = S.encode_snapshot(g, q, lstates[q.id])
                comps[q.id].compress(q_raw) + comps[q.id].flush(zlib.Z_SYNC_FLUSH)
                pr = json.dumps(g.private(q), separators=(",", ":")).encode()
                comps[q.id].compress(pr) + comps[q.id].flush(zlib.Z_SYNC_FLUSH)
            nets.append(time.perf_counter() - t1)
            S.end_snapshot(g)
            snap = g.snapshot()
            fulls.append(len(json.dumps(snap, separators=(",", ":"))))
            raw = q_raw
            comp = zlib.compressobj(3, zlib.DEFLATED, -15, 8)
            z = comp.compress(raw) + comp.flush(zlib.Z_SYNC_FLUSH)
            sizes.append(len(raw))
            wires.append(len(z))
        g.events = []
    ts.sort()
    n = len(ts)
    return {
        "larves": len(g.larvae),
        "pas_moyen_ms": round(sum(ts) / n * 1000, 2),
        "pas_p95_ms": round(ts[int(n * 0.95)] * 1000, 2),
        "pas_max_ms": round(ts[-1] * 1000, 2),
        "reseau_ms": round(sum(nets) / n * 1000, 2),
        "tick_ms": round((sum(ts) + sum(nets)) / n * 1000, 2),
        "instantane_complet_ko": round(sum(fulls) / len(fulls) / 1024, 1),
        "instantane_ko": round(sum(sizes) / len(sizes) / 1024, 1),
        "instantane_reseau_ko": round(sum(wires) / len(wires) / 1024, 2),
    }


# ---------------------------------------------------------------- rendu (navigateur sans fenêtre, via CDP)
class CDP:
    def __init__(self, port):
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                break
            except Exception:
                time.sleep(0.2)
        url = next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"]
        hostport, path = url[5:].split("/", 1)
        h, p = hostport.split(":")
        self.s = socket.create_connection((h, int(p)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.rest, self.i = buf.split(b"\r\n\r\n", 1)[1], 0

    def _read(self, n):
        while len(self.rest) < n:
            self.rest += self.s.recv(1 << 20)
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def _recv(self):
        _, b2 = self._read(2)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self._read(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._read(8))[0]
        return json.loads(self._read(n))

    def call(self, method, **params):
        self.i += 1
        data = json.dumps({"id": self.i, "method": method, "params": params}).encode()
        mask, n = os.urandom(4), len(data)
        hdr = struct.pack("!BB", 0x81, 0x80 | n) if n < 126 else struct.pack("!BBH", 0x81, 0xFE, n) if n < 65536 else struct.pack("!BBQ", 0x81, 0xFF, n)
        self.s.sendall(hdr + mask + bytes(b ^ mask[k % 4] for k, b in enumerate(data)))
        while True:
            m = self._recv()
            if m.get("id") == self.i:
                return m.get("result", m)

    def eval(self, js):
        r = self.call("Runtime.evaluate", expression=js, returnByValue=True)
        return r.get("result", {}).get("value")


def find_browser():
    for c in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe", "/usr/bin/google-chrome", "/usr/bin/chromium",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]:
        if os.path.exists(c):
            return c
    return shutil.which("msedge") or shutil.which("google-chrome") or shutil.which("chromium")


def bench_render(port=8091, cdp_port=9341):
    exe = find_browser()
    if not exe:
        print("Rendu : aucun navigateur Edge/Chrome trouvé, mesure ignorée")
        return {}
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py"), str(port), "--debug"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ))
    prof = os.path.join(TMP, "browser")
    br = subprocess.Popen([exe, "--headless=new", f"--remote-debugging-port={cdp_port}", f"--user-data-dir={prof}",
                           "--no-first-run", "--window-size=1600,900", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(2)
        c = CDP(cdp_port)
        c.call("Emulation.setDeviceMetricsOverride", width=1600, height=900, deviceScaleFactor=1, mobile=False)
        base = f"http://localhost:{port}/?auto=Bench&cls=gunner&start=1&dbg=" + urllib.request.quote(json.dumps({"gate": 0, "threat": 20}))
        print("Rendu : 75 s de partie pour faire venir les larves…", flush=True)
        c.call("Page.navigate", url=base)
        time.sleep(75)
        # au milieu des larves, brouillard coupé : on mesure le rendu sous charge
        c.call("Page.navigate", url=base.split("&dbg=")[0] + "&bench=1&dbg=" + urllib.request.quote(json.dumps({"front": 1, "nofog": 1})))
        t0 = time.time()
        txt = None
        while time.time() - t0 < 60 and not txt:
            time.sleep(0.5)
            txt = c.eval("document.getElementById('bench')?.textContent")
        if not txt:
            print("Rendu : pas de mesure (la page n'a pas répondu)")
            return {}
        out = {}
        for line in txt.splitlines():
            if line.startswith("rendu moyen"):
                out["rendu_ms"] = float(line.split()[2])
            elif line.startswith("larves"):
                out["rendu_larves"] = int(line.split()[1])
        errs = c.eval("JSON.stringify(window.__errs || [])")
        if errs and errs != "[]":
            print("Rendu : erreurs JavaScript :", errs)
        return out
    finally:
        br.terminate()
        srv.terminate()


def main():
    res = bench_server()
    if "--render" in OPTS:
        res.update(bench_render())
    print()
    for k, v in res.items():
        print(f"  {k:22} {v}")
    if "--save" in OPTS:
        with open(REF, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1, ensure_ascii=False)
        print(f"\nRéférence enregistrée dans {os.path.relpath(REF, ROOT)}")
        return 0
    if not os.path.exists(REF):
        print("\nPas encore de référence : relancez avec --save pour en créer une.")
        return 0
    ref = json.load(open(REF, encoding="utf-8"))
    worse = [k for k in LOWER_IS_BETTER if k in res and k in ref and ref[k] > 0 and res[k] > ref[k] * TOLERANCE]
    print()
    for k in LOWER_IS_BETTER:
        if k in res and k in ref:
            print(f"  {k:22} {ref[k]} -> {res[k]} ({(res[k] / ref[k] - 1) * 100:+.0f} %)" if ref[k] else f"  {k:22} {ref[k]} -> {res[k]}")
    if worse:
        print("\n⚠ Baisse de performance (plus de 15 % moins bon) :", ", ".join(worse))
        return 1
    print("\nOK : pas de baisse de performance notable.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
