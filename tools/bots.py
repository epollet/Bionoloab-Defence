"""Bots de test : se connectent au serveur, suivent le chemin vers la mer et combattent.

Usage : python tools/bots.py [nb=2] [host=localhost:8080] [--start] [--dbg '{"tp":[9000,1200]}']
"""
import base64, json, math, os, random, socket, struct, sys, threading, time

args = [a for a in sys.argv[1:] if not a.startswith("--")]
N = int(args[0]) if args else 2
HOST = args[1] if len(args) > 1 else "localhost:8080"
START = "--start" in sys.argv
DBG = json.loads(sys.argv[sys.argv.index("--dbg") + 1]) if "--dbg" in sys.argv else None
CLASSES = ["tank", "healer", "engineer", "gunner", "cryo"]


class WS:
    def __init__(self, host):
        h, p = host.split(":")
        self.s = socket.create_connection((h, int(p)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET /ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(1024)
        self.rest = buf.split(b"\r\n\r\n", 1)[1]
        self.lock = threading.Lock()

    def _read(self, n):
        while len(self.rest) < n:
            d = self.s.recv(65536)
            if not d:
                raise ConnectionError
            self.rest += d
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def recv(self):
        b1, b2 = self._read(2)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self._read(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._read(8))[0]
        return b1 & 0x0F, self._read(n)

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        hdr = struct.pack("!BB", 0x81, 0x80 | n) if n < 126 else struct.pack("!BBH", 0x81, 0x80 | 126, n)
        with self.lock:
            self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))


def bot(i):
    ws = WS(HOST)
    cls = CLASSES[i % len(CLASSES)]
    ws.send({"t": "join", "name": f"Bot-{cls}", "cls": cls})
    state = {"snap": None, "you": None, "map": None, "me": None}

    def reader():
        while True:
            op, d = ws.recv()
            if op != 1:
                continue
            m = json.loads(d)
            if m["t"] == "init":
                state["you"], state["map"] = m["you"], m["map"]
                if START and i == 0:
                    ws.send({"t": "start"})
                if DBG:
                    ws.send({"t": "dbg", **DBG})
            elif m["t"] == "s":
                state["snap"] = m
            elif m["t"] == "me":
                state["me"] = m
    threading.Thread(target=reader, daemon=True).start()
    wp = 0
    last_tal = 0
    while True:
        time.sleep(0.1)
        s, mp = state["snap"], state["map"]
        if not s or not mp:
            continue
        me = next((p for p in s["p"] if p[0] == state["you"]), None)
        if not me:
            continue
        x, y = me[1], me[2]
        # talents
        m = state["me"]
        if m and m["pts"] > 0 and time.time() - last_tal > 1:
            last_tal = time.time()
            for tid in ("a1", "a2", "a3", "vit", "pow", "a1p", "a2p", "cdr"):
                ws.send({"t": "tal", "id": tid})
        # cible : larve la plus proche
        tgt, bd = None, 600
        for l in s["l"]:
            d = math.hypot(l[2] - x, l[3] - y)
            if d < bd:
                tgt, bd = l, d
        trunk = mp["trunk"]
        while wp < len(trunk) - 1 and math.hypot(trunk[wp][0] - x, trunk[wp][1] - y) < 150:
            wp += 1
        gx, gy = trunk[wp]
        keys = 0
        if me[3] < me[4] * 0.35 and cls != "tank":
            gx, gy = x - 400, y  # repli
        if not tgt or bd > 350 or cls == "tank":
            dx, dy = gx - x, gy - y
            if tgt and cls == "tank":
                dx, dy = tgt[2] - x, tgt[3] - y
            if abs(dx) > 30: keys |= 8 if dx > 0 else 2
            if abs(dy) > 30: keys |= 4 if dy > 0 else 1
        mx, my = (tgt[2], tgt[3]) if tgt else (x + 200, y)
        ws.send({"t": "in", "k": keys, "mx": mx, "my": my, "l": 1 if tgt else 0, "r": 1 if tgt and random.random() < 0.3 else 0})
        if tgt and random.random() < 0.05:
            ws.send({"t": "ab", "s": random.choice([2, 3, 4]), "mx": mx, "my": my})


for i in range(N):
    threading.Thread(target=bot, args=(i,), daemon=True).start()
    time.sleep(0.3)
print(f"{N} bots connectés à {HOST}", flush=True)
while True:
    time.sleep(1)
