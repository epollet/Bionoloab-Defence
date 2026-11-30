"""Bionolabs Defense — serveur de jeu multijoueur (LAN).

Lancer :  python server.py   [port, défaut 8080]
Puis chaque joueur ouvre http://<ip-du-pc>:8080 dans son navigateur.
Aucune dépendance : HTTP + WebSocket implémentés avec la bibliothèque standard.
Le serveur fait autorité : toute la simulation tourne ici, les clients affichent.
"""
import asyncio, base64, hashlib, heapq, json, math, mimetypes, os, random, secrets, socket, struct, sys, time, zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(ROOT, "public")
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
PORT = int(ARGS[0]) if ARGS else 8080
DEBUG = '--debug' in sys.argv
TICK = 1 / 30
SNAP_EVERY = 2  # snapshot à 15 Hz
PATH_BUDGET = 2  # recherches de chemin A* au plus par pas (lissage des pics de calcul)

# =====================================================================================
#  Données de jeu
# =====================================================================================
W, H = 18000, 3600
LAB = (860, H / 2)   # décalé vers l'est : l'aile du gérant est accolée au mur ouest
WALL_X = 2150    # muraille intérieure
MERGE_X = 3050   # jonction des 3 chemins
LAB_R = 210
# bâtiment du labo : rectangle (x0, y0, x1, y1), porte au sud
LAB_RECT = (LAB[0] - 460, LAB[1] - 300, LAB[0] + 460, LAB[1] + 260)
LAB_DOOR = (LAB[0] - 75, LAB[0] + 75)
CHEF = (LAB[0] - 205, LAB[1] - 165)          # le chef, devant et à droite de son comptoir (bien visible)
HEAL_POS = (LAB[0] - 300, LAB[1] - 110)      # devant le comptoir : on y mange pour se soigner
HEAL_R = 175
LAB_SPAWN = (LAB[0] + 60, LAB[1] + 150)
# mobilier intérieur : (sprite, x, y, largeur, segment de collision relatif)
INTERIOR = [
    ("int_counter", LAB[0] - 345, LAB[1] - 200, 165, (-78, -6, 78, -6)),
    ("int_freezer", LAB[0] - 425, LAB[1] - 40, 72, (0, -26, 0, 26)),
    ("int_table", LAB[0] - 330, LAB[1] + 110, 135, None),
    ("int_table", LAB[0] - 150, LAB[1] + 150, 135, None),
    ("int_bench", LAB[0] + 210, LAB[1] - 215, 200, (-95, 0, 95, 0)),
    ("int_bench", LAB[0] + 120, LAB[1] - 20, 180, (-85, 0, 85, 0)),
    ("int_aquarium", LAB[0] + 170, LAB[1] + 205, 100, (-45, 0, 45, 0)),
    ("int_aquarium", LAB[0] + 300, LAB[1] + 205, 100, (-45, 0, 45, 0)),
]


def lab_rect_dist(x, y):  # distance au labo ou au bureau du gérant
    x0, y0, x1, y1 = LAB_RECT
    dx = max(x0 - x, 0, x - x1)
    dy = max(y0 - y, 0, y - y1)
    return min(math.hypot(dx, dy), office_dist(x, y))


def lab_inside(x, y):
    x0, y0, x1, y1 = LAB_RECT
    if x0 < x < x1 and y0 < y < y1:
        return True
    ox0, oy0, ox1, oy1 = OFF_RECT
    return ox0 < x < ox1 and oy0 < y < oy1


# boutique du marchand : au nord du labo, porte au sud
SHOP_C = (LAB[0] + 380, LAB[1] - 1120)
SHOP_RECT = (SHOP_C[0] - 230, SHOP_C[1] - 155, SHOP_C[0] + 230, SHOP_C[1] + 155)
SHOP_DOOR = (SHOP_C[0] - 55, SHOP_C[0] + 55)
VENDOR = (SHOP_C[0] + 120, SHOP_C[1] - 45)      # devant et à droite du comptoir (bien visible)
VENDOR_R = 230
SHOP_INTERIOR = [
    ("int_counter", SHOP_C[0] + 20, SHOP_C[1] - 85, 150, (-70, -4, 70, -4)),
    ("deco_barrel", SHOP_C[0] + 190, SHOP_C[1] + 75, 46, None),
    ("deco_barrel", SHOP_C[0] - 190, SHOP_C[1] + 75, 46, None),
]
# arbre d'achat : « req » = [objet, niveau] à avoir acheté avant ; « pos » = [colonne, étage] (étage 0 en bas)
# branches : Fortifications (portes, glu, tourelles, anti-aérien, mortiers), Garnison (gardes, recrues, mercenaires), Reconnaissance
SHOP_ITEMS = [
    {"id": "gates", "name": "Portes renforcées", "desc": "+40% de vie pour toutes les portes, réparées à neuf", "cost": [120, 260, 450], "pos": [1, 0]},
    {"id": "recruits", "name": "Recrues", "desc": "Un 2e garde dans chaque tour de guet", "cost": [300], "req": ["vets", 1], "pos": [3, 1]},
    {"id": "vets", "name": "Gardes vétérans", "desc": "Gardes : +35% de dégâts et +20% de cadence par niveau", "cost": [150, 300, 500], "pos": [3, 0]},
    {"id": "dturret", "name": "Tourelles de muraille", "desc": "Tourelles automatiques : +30% de dégâts et +20% de cadence par niveau", "cost": [150, 300, 500], "req": ["gates", 2], "pos": [1, 1]},
    {"id": "dmore", "name": "Tourelles supplémentaires", "desc": "Une 2e tourelle automatique à chaque porte", "cost": [250], "req": ["dturret", 2], "pos": [2, 2]},
    {"id": "daa", "name": "Batteries anti-aériennes", "desc": "Niv. 1 : un canon anti-aérien derrière chaque porte intérieure (abat 85% des obus de mortier). Niv. suivants : précision 90/95/99% et +20% de cadence", "cost": [250, 200, 350, 500], "req": ["dturret", 1], "pos": [1, 2]},
    {"id": "dmortar", "name": "Mortiers de défense", "desc": "Niv. 1 : un mortier derrière chaque porte intérieure (bombarde les groupes de larves). Niv. suivants : +30% de dégâts, +15% de rayon et +15% de cadence", "cost": [300, 250, 400, 600], "req": ["daa", 2], "pos": [1, 3]},
    {"id": "goo", "name": "Glu sur le chemin", "desc": "2 flaques de glu au-delà du mur extérieur ralentissent fortement les larves", "cost": [100, 200, 350], "req": ["gates", 1], "pos": [0, 1]},
    {"id": "vision", "name": "Longue-vue", "desc": "+15% de portée de vue pour toute l'équipe par niveau", "cost": [120, 240, 400], "pos": [5, 0]},
    {"id": "mercs", "name": "Mercenaire", "desc": "Un allié IA rejoint l'équipe, avance sur le chemin et combat avec vous", "cost": [500, 700, 900, 1100, 1300, 1500], "req": ["vets", 2], "pos": [4, 1]},
]

def ai_swap(tid, alt, tree):
    """mercenaire : remplace un talent du premier sort d'une touche par celui du second, si le tirage l'a choisi
    (et si la classe a bien un second sort pour cette touche)"""
    out = tid
    if len(tid) >= 2 and tid[0] == "a" and tid[1] in "123" and alt.get(tid[1]):
        out = "b" + tid[1:]
    elif alt.get("R"):
        out = {"r0": "r1", "r0p": "r1p", "r0m": "r1m", "evoR": "r1m"}.get(tid, tid)
    return out if out in tree else tid


AI_UPGRADES = ["a1p", "a2p", "a3p", "r0p", "l0p", "r0m", "a1m", "a2m", "a3m", "evoR", "crit", "armor", "healp", "slowp", "turrets", "evoL"]  # mercenaires : rangs suivants, dans cet ordre
MERC_NAMES = ["Mercenaire Bruno", "Mercenaire Lina", "Mercenaire Igor", "Mercenaire Zoé", "Mercenaire Hugo", "Mercenaire Nora"]
MERC_CLASSES = ["tank", "gunner", "healer", "engineer", "cryo", "healer"]


def shop_inside(x, y):
    x0, y0, x1, y1 = SHOP_RECT
    return x0 < x < x1 and y0 < y < y1


def shop_segments():
    x0, y0, x1, y1 = SHOP_RECT
    dl, dr = SHOP_DOOR
    segs = [(x0, y0, x1, y0), (x0, y0, x0, y1), (x1, y0, x1, y1), (x0, y1, dl, y1), (dr, y1, x1, y1)]
    for (_, x, y, _, sg) in SHOP_INTERIOR:
        if sg and sg[3] != 1:
            segs.append((x + sg[0], y + sg[1], x + sg[2], y + sg[3]))
    return segs


# bureau du gérant : aile accolée au mur ouest du labo, ouverte sur le labo par une porte dans ce mur
OFF_X1 = LAB_RECT[0]
OFF_X0 = OFF_X1 - 320
LAB_X_NEAR = LAB_RECT[2] + 100  # au-delà, une larve ne peut pas être au contact du labo ni du bureau
OFF_Y0, OFF_Y1 = LAB[1] - 60, LAB[1] + 220
OFF_RECT = (OFF_X0, OFF_Y0, OFF_X1, OFF_Y1)
OFF_DOOR = (LAB[1] + 60, LAB[1] + 155)        # ouverture (en y) dans le mur ouest du labo
OFF_CX = (OFF_X0 + OFF_X1) / 2 - 20
OFFICE_DESK = (OFF_CX, OFF_Y0 + 100)
OFFICE_SEAT = (OFF_CX, OFF_Y0 + 155)
OFFICE_WALLS = [(OFF_X0, OFF_Y0, OFF_X1, OFF_Y0), (OFF_X0, OFF_Y0, OFF_X0, OFF_Y1), (OFF_X0, OFF_Y1, OFF_X1, OFF_Y1)]
OFFICE_SEGS = OFFICE_WALLS + [(OFF_CX - 70, OFF_Y0 + 112, OFF_CX + 70, OFF_Y0 + 112)]  # + le bureau (meuble)


def office_dist(x, y):
    return math.hypot(max(OFF_X0 - x, 0, x - OFF_X1), max(OFF_Y0 - y, 0, y - OFF_Y1))


# soldats du gérant
UNIT_TYPES = {
    "lab": {"name": "Laborantin", "hp": 75, "dmg": 6, "range": 330, "rate": 0.85, "spd": 195, "armor": 0.0, "cost": 15, "time": 4, "unlock": None, "icon": "icon_lab_unit"},
    "rifle": {"name": "Défenseur du labo", "hp": 110, "dmg": 11, "range": 430, "rate": 0.75, "spd": 190, "armor": 0.0, "cost": 25, "time": 6, "unlock": "armory1", "icon": "icon_rifle"},
    "heavy": {"name": "Garde blindé", "hp": 330, "dmg": 24, "range": 46, "rate": 1.0, "spd": 160, "armor": 0.3, "cost": 60, "time": 9, "unlock": "armory2", "icon": "icon_heavy"},
    "cryo": {"name": "Cryo-soldat", "hp": 140, "dmg": 7, "range": 190, "rate": 0.25, "spd": 180, "armor": 0.05, "cost": 45, "time": 8, "unlock": "a2", "icon": "icon_cryo_unit"},
    "medic": {"name": "Infirmier de terrain", "hp": 120, "dmg": 0, "range": 230, "rate": 0.25, "spd": 200, "armor": 0.0, "cost": 50, "time": 8, "unlock": "a3", "icon": "icon_medic_unit"},
}
UNIT_ORDER = ["lab", "rifle", "heavy", "cryo", "medic"]   # ordre des boutons de production (Maj+1..5)
UNIT_UPG = {"cryo": "a2p", "medic": "a3p"}
MANAGER_UNIT_STATS = ("vit", "pow", "spd", "aspd")  # talents de statistique du Gérant : ils renforcent tous ses soldats
# centre d'armement : construit par le gérant entre les deux murailles ; niveau 1 = défenseurs du labo, niveau 2 = gardes blindés
ARMORY_COST = [100, 240]
ARMORY_TIME = [20, 30]
ARMORY_R = 105  # rayon de collision du bâtiment

# balcons sur le mur est : (y haut, y bas) ; on y monte par un escalier depuis l'intérieur
BALCONIES = [(LAB[1] - 255, LAB[1] - 85), (LAB[1] + 40, LAB[1] + 210)]
BALC_W = 125
LAB_WALL_N = 8  # nombre de segments de murs du labo (le reste = mobilier)


def lab_segments():
    x0, y0, x1, y1 = LAB_RECT
    dl, dr = LAB_DOOR
    (a1, b1), (a2, b2) = BALCONIES
    segs = [(x0, y0, x1, y0), (x0, y0, x0, OFF_DOOR[0]), (x0, OFF_DOOR[1], x0, y1), (x1, y0, x1, a1), (x1, b1, x1, a2), (x1, b2, x1, y1), (x0, y1, dl, y1), (dr, y1, x1, y1)]
    for (_, x, y, _, sg) in INTERIOR:
        if sg:
            segs.append((x + sg[0], y + sg[1], x + sg[2], y + sg[3]))
    return segs + OFFICE_SEGS
SHORE_X = W - 1500
GATE_HALF = 95
WALL_HALF = 26
PILLAR_R = 34
CHAR_SCALE = 0.72  # personnages plus petits que le decor
LARVA_SCALE = 0.95  # larves un peu plus grosses que les personnages
PLAYER_R = 17
GUN_H = 32  # hauteur du canon au-dessus des pieds (pour le départ des tirs)
NEW_CLASSES = {"bioreactor", "pyro", "alchemist", "geneticist", "pharma", "radio", "manager"}
GUARD_RANGE = 600
# Pyrotechnicien : réservoir du lance-flammes (en % par tir de 0,12 s, ~4 s de feu continu) et sol embrasé
PYRO_FUEL_COST, PYRO_REFILL, PYRO_REFILL_DELAY, PYRO_RELIGHT = 3.0, 30.0, 0.6, 30
PYRO_GROUND_DUR = 3.0
# gardes des tours de guet : soldats de garnison, sous le commandement du gérant (abrités tant qu'ils sont à leur poste)
UNIT_TYPES["guard"] = {"name": "Garde", "hp": 180, "dmg": 11, "range": GUARD_RANGE, "rate": 0.8, "spd": 175, "armor": 0.1,
                       "cost": 0, "time": 0, "unlock": "-", "icon": "icon_rifle"}
UNIT_KINDS = ["rifle", "heavy", "cryo", "medic", "guard", "lab"]  # index envoyés au client (ordre stable)
GUARD_RESPAWN = 90
GUARD_POWER, GUARD_RATE = 2.0, 3.0  # gardes des tours (non contrôlables) : dégâts x2, cadence de tir x3
INITIAL_LARVAE = 80
SPAWN_GAP_START = 70  # points de route (~40 u. chacun) entre le mur extérieur et les larves au début
SPAWN_GRACE = 120      # durée (s) pendant laquelle les larves n'apparaissent que loin
SPAWN_AHEAD = 40       # points de route (~1600 u.) entre le joueur le plus avancé et les larves qui surgissent
SPAWN_SAFE = 1400      # distance minimale entre une larve qui surgit et un joueur
RIDGE_FRACS = (0.14, 0.32, 0.5, 0.68, 0.86)
N_RIDGES = 5
BIOMES = ["prairie", "foret", "marais", "rocailles", "lande", "dunes"]
BIOME_CLUSTER = {
    "prairie": ["deco_tree", "deco_bush", "deco_berrybush", "deco_flowers", "deco_tree"],
    "foret": ["deco_pine", "deco_pine", "deco_pine", "deco_tree", "deco_tree", "deco_fern", "deco_fern", "deco_mushrooms", "deco_stump", "deco_log", "deco_berrybush"],
    "marais": ["deco_reeds", "deco_reeds", "deco_reeds", "deco_puddle", "deco_puddle", "deco_log", "deco_mushrooms", "deco_tree"],
    "rocailles": ["deco_rock", "deco_rock", "deco_rock", "deco_pebbles", "deco_stump", "deco_tallgrass"],
    "lande": ["deco_tallgrass", "deco_tallgrass", "deco_bush", "deco_rock", "deco_pebbles"],
    "dunes": ["deco_driftwood", "deco_reeds", "deco_pebbles", "deco_coral"],
}
BIOME_FIELD = {
    "prairie": ["deco_flowers", "deco_flowers", "deco_clover", "deco_tallgrass"],
    "foret": ["deco_fern", "deco_fern", "deco_leaves", "deco_mushrooms"],
    "marais": ["deco_reeds", "deco_puddle", "deco_tallgrass", "deco_clover"],
    "rocailles": ["deco_pebbles", "deco_pebbles", "deco_tallgrass"],
    "lande": ["deco_tallgrass", "deco_tallgrass", "deco_leaves", "deco_pebbles"],
    "dunes": ["deco_pebbles", "deco_driftwood", "deco_reeds"],
}
BIOME_SINGLE = {
    "prairie": ["deco_bush", "deco_flowers", "deco_tallgrass", "deco_rock", "deco_tree", "deco_clover", "deco_log"],
    "foret": ["deco_pine", "deco_tree", "deco_fern", "deco_stump", "deco_mushrooms", "deco_log", "deco_leaves"],
    "marais": ["deco_reeds", "deco_puddle", "deco_puddle", "deco_log", "deco_tallgrass", "deco_mushrooms"],
    "rocailles": ["deco_rock", "deco_rock", "deco_pebbles", "deco_stump", "deco_tallgrass"],
    "lande": ["deco_tallgrass", "deco_pebbles", "deco_rock", "deco_leaves", "deco_bush"],
    "dunes": ["deco_driftwood", "deco_pebbles", "deco_reeds", "deco_coral"],
}
OUTER_X = 4350    # position du mur extérieur
WATCH_R = 86      # rayon des tours de guet (pourtour en sacs de sable)
SANDBAG_R = 17    # rayon de collision d'un sac de sable
LOW_COVER = ("deco_rock", "deco_crate", "deco_spring", "deco_log", "deco_stump", "deco_driftwood")  # obstacles bas : abritent des crachats
DEF_RANGE = {"turret": 560, "aa": 760, "mortar": 1350}  # défenses automatiques des murailles
GATE_NAMES = ["Nord", "Centre", "Sud", "extérieure"]
RIDGE_GAP = 150   # demi-largeur de la brèche
RIDGE_HALF = 30
# arrivée à la porte extérieure : la route longe une falaise (au nord) qui porte le mur extérieur et des tours de guet,
# face à une arête rocheuse (au sud) : un couloir où les larves passent sous le tir des gardes
CORR_L = 1500      # longueur du couloir rectiligne devant la porte extérieure
CLIFF_EDGE = 190   # distance entre l'axe de la route et le rebord de chaque falaise
CLIFF_TOWERS = 3   # tours de guet (avec garde) sur la falaise nord (2 sur la falaise sud)
OVERPASS_HW = 55   # demi-largeur de la passerelle qui relie les deux falaises au-dessus du chemin
# rayon de collision (avant échelle) des éléments de décor qui bloquent le passage
RIVER_HALF = 50   # demi-largeur d'un cours d'eau
BRIDGE_W = 70     # demi-largeur d'un pont (garde-corps compris)
OBSTACLE_R = {"deco_spring": 52, "deco_tree": 24, "deco_pine": 20, "deco_bush": 28, "deco_berrybush": 28, "deco_rock": 30, "deco_crate": 24,
              "deco_barrel": 16, "deco_aquarium": 28, "deco_log": 28, "deco_stump": 20, "deco_signpost": 10, "deco_bench": 28,
              "deco_lamp": 10, "deco_planter": 32, "deco_driftwood": 22}
DOWN_MAX = 60     # temps maximum à terre avant rapatriement automatique
DOWN_GIVEUP = 30  # à partir de quand on peut choisir de retourner au labo

CLASSES = {
    "gunner":   {"name": "Gunner",       "hp": 110, "spd": 240, "armor": 0.0},
    "tank":     {"name": "Rempart",      "hp": 240, "spd": 205, "armor": 0.25},
    "healer":   {"name": "Biomédic",     "hp": 100, "spd": 235, "armor": 0.0},
    "cryo":     {"name": "Cryogéniste",  "hp": 105, "spd": 225, "armor": 0.05},
    "engineer": {"name": "Ingénieur",    "hp": 120, "spd": 230, "armor": 0.05},
    "bioreactor": {"name": "Bioréacteur", "hp": 260, "spd": 200, "armor": 0.2},
    "pyro":       {"name": "Pyrotechnicien", "hp": 115, "spd": 235, "armor": 0.05},
    "alchemist":  {"name": "Alchimiste",  "hp": 105, "spd": 230, "armor": 0.0},
    "geneticist": {"name": "Généticien",  "hp": 110, "spd": 230, "armor": 0.0},
    "pharma":     {"name": "Pharmacologue", "hp": 100, "spd": 240, "armor": 0.0},
    "radio":      {"name": "Radiologue",  "hp": 110, "spd": 230, "armor": 0.05},
    "manager":    {"name": "Gérant de laboratoire", "hp": 110, "spd": 235, "armor": 0.0},
}

# cooldowns (s) : lmb, rmb, a1, a2, a3
COOLDOWNS = {
    "gunner":   [0.18, 6, 18, 6, 16],
    "tank":     [0.55, 10, 14, 9, 16],
    "healer":   [0.30, 12, 12, 20, 45],
    "cryo":     [0.12, 2.5, 14, 16, 24],
    "engineer": [0.22, 8, 12, 4, 25],
    "bioreactor": [0.65, 8, 6, 16, 30],
    "pyro": [0.12, 5, 14, 7, 22],
    "alchemist": [0.55, 6, 18, 16, 30],
    "geneticist": [0.5, 3, 18, 16, 30],
    "pharma": [0.45, 6, 10, 14, 35],
    "radio": [0.3, 1.0, 1.0, 1.0, 30],
    "manager": [0.45, 6, 1, 1, 1],
}

COMMON_TALENTS = [
    {"id": "vit", "icon": "icon_st_vit", "name": "Vitalité", "max": 5, "desc": "+12% PV max par rang"},
    {"id": "pow", "icon": "icon_st_pow", "name": "Puissance", "max": 5, "desc": "+8% dégâts et soins par rang"},
    {"id": "cdr", "icon": "icon_st_cdr", "name": "Célérité", "max": 3, "desc": "-8% temps de recharge par rang"},
    {"id": "spd", "icon": "icon_st_spd", "name": "Agilité", "max": 3, "desc": "+5% vitesse de déplacement par rang"},
    {"id": "aspd", "icon": "icon_st_aspd", "name": "Cadence", "max": 3, "desc": "+10% vitesse d'attaque (clic gauche) par rang"},
    {"id": "sight", "icon": "icon_st_sight", "name": "Œil de lynx", "max": 3, "desc": "+12% portée de vue par rang (la caméra recule d'autant)"},
]
CLASS_TALENTS = {
    "gunner": [("Rafale", "Cadence de tir x2.5 pendant 4 s"), ("Roulade", "Esquive rapide dans la direction de déplacement"),
               ("Tir en éventail", "Pendant 6 s, chaque tir du clic gauche part en 2 balles en cône"), ("crit", "Coups critiques", "+8% de chance de critique (x2) par rang")],
    "tank": [("Provocation", "Les larves proches vous attaquent pendant 4 s"), ("Charge", "Fonce et percute les larves"),
             ("Séisme", "Onde de choc qui étourdit"), ("armor", "Blindage", "+6% de réduction de dégâts par rang")],
    "healer": [("Bulle", "Bouclier absorbant sur l'allié visé"), ("Soin de groupe", "Impulsion circulaire autour de vous : soigne 35 % des PV des alliés touchés"),
               ("Ange gardien", "Relève à 50 % de ses PV l'allié à terre le plus proche du curseur"), ("healp", "Thérapie", "+15% de soins par rang")],
    "cryo": [("Gel", "Gèle toutes les larves dans la zone"), ("Mur de glace", "Mur qui bloque les larves"),
             ("Blizzard", "Tempête de glace qui ralentit et blesse"), ("slowp", "Hypothermie", "+20% durée des ralentissements par rang")],
    "engineer": [("Réparation", "Répare portes, tourelles et labo"), ("Mine", "Pose une mine de proximité"),
                 ("Surcharge", "Tourelles x3 cadence pendant 6 s"), ("turrets", "Logistique", "+1 tourelle max et +20% PV tourelles par rang")],
    "bioreactor": [("Purge", "Libère la pression en une onde de vapeur (plus la jauge est haute, plus c'est fort)"),
                   ("Ancrage", "Inamovible 5 s : attire les larves et réduit les dégâts reçus"),
                   ("Cœur de réacteur", "6 s de puissance maximale sans risque de surchauffe"),
                   ("ventil", "Ventilation", "-15% de montée de pression par rang")],
    "pyro": [("Baril de fluide", "Flaque inflammable qui détone au contact du feu ou d'un tir"), ("Propulsion", "Bond explosif qui traverse les larves"),
             ("Feu d'artifice", "5 roquettes qui retombent en feu sur les larves"), ("combust", "Combustible", "+20% de dégâts de feu par rang")],
    "alchemist": [("Catalyseur", "La prochaine réaction est doublée"), ("Distillation", "Recycle les flaques proches en soins pour l'équipe"),
                  ("Grand œuvre", "5 s : chaque fiole contient les trois couleurs"), ("potency", "Concentration", "+15% de dégâts des fioles et réactions par rang")],
    "geneticist": [("Mutation forcée", "Une larve alliée devient une brute"), ("Phéromone", "Attire toutes les larves dans une zone"),
                   ("Clonage", "Duplique votre meilleure larve alliée"), ("reprog", "Reprogrammation", "+1 larve convertie maximum par rang")],
    "pharma": [("Antidote", "Fléchette qui purge les effets négatifs et soigne 20%"), ("Nuage de dispersion", "Applique le produit choisi à tous les alliés de la zone"),
               ("Sérum expérimental", "Les trois produits sans effet secondaire pendant 8 s"), ("dosage", "Dosage précis", "+15% de durée des produits par rang")],
    "radio": [("Mode Protection", "Les émetteurs réduisent les dégâts subis par les alliés, les gardes et les soldats (−25%, −50% dans le triangle)"), ("Mode Brouillage", "Les émetteurs ralentissent les larves et brouillent les tours"),
              ("Surcharge", "6 s d'émetteurs surpuissants, puis 10 s de panne"), ("antenna", "Antennes", "+15% de rayon et d'effet des émetteurs par rang")],
    "manager": [("Intendance", "Soldats et centre d'armement 15 % moins chers et plus rapides à produire"), ("Cryo-soldat", "Production de cryo-soldats (cône de froid qui ralentit)"),
                ("Infirmier de terrain", "Production d'infirmiers qui soignent soldats et joueurs"), ("effectifs", "Effectifs", "+2 soldats maximum par rang")],
}
# évolutions de niveau 30 : (clic gauche), (clic droit) — le sort change de mécanique
EVOS = {
    "tank": (("Onde de choc", "la frappe porte bien plus loin et plus large, repousse fort et étourdit brièvement."),
             ("Tourbillon", "3 s de rotation qui blessent et repoussent les larves autour de vous et détruisent les projectiles ennemis.")),
    "gunner": (("Sulfateuse", "cadence de tir triplée, balles plus légères et plus dispersées."),
               ("Grenade à fragmentation", "la grenade libère 6 sous-munitions qui explosent autour.")),
    "healer": (("Sérum ricochet", "le sérum rebondit sur 2 autres alliés blessés (ou larves)."),
               ("Sanctuaire", "zone plus grande, plus longue et plus forte ; les alliés à terre y sont relevés plus vite.")),
    "cryo": (("Zéro absolu", "jet plus long ; une larve exposée en continu finit gelée sur place."),
             ("Bombe glaciaire", "explosion plus large, gel prolongé et blizzard de 4 s à l'impact.")),
    "engineer": (("Riveteuse", "clous plus lourds qui traversent 2 larves."),
                 ("Tourelle lourde", "tourelles deux fois plus solides qui tirent en double.")),
    "bioreactor": (("Geyser", "chaque frappe projette 3 geysers en ligne qui étourdissent."),
                   ("Cuve brûlante", "le bouclier dure plus longtemps et dégage une vapeur brûlante autour de vous.")),
    "pyro": (("Napalm", "cône plus large et plus long, chaque jet laisse du feu collant au sol."),
             ("Embrasement", "remplace le Molotov : 3 s d'explosions géantes autour de vous (recharge 12 s).")),
    "alchemist": (("Fioles jumelles", "lance deux fioles de couleurs différentes : réaction immédiate."),
                  ("Transmutation", "la couleur change seule après chaque fiole ; le clic droit lance une fiole aux trois couleurs (recharge 8 s).")),
    "geneticist": (("Seringue mutagène", "traverse 2 larves, les ralentit et les affaiblit (+20 % de dégâts subis)."),
                   ("Contagion", "le marqueur se propage aux larves proches (2 de plus, +1 tous les 2 rangs).")),
    "pharma": (("Fléchettes dispersantes", "le produit s'applique à tous les alliés autour de celui qui est touché."),
               ("Labo portatif", "changer de produit (touche F) libère aussi un nuage de ce produit autour de vous (toutes les 6 s).")),
    "radio": (("Onde pénétrante", "l'onde traverse tout et ralentit les larves touchées."),
              ("Relais", "jusqu'à 5 émetteurs, rayon et effet augmentés de 20 %.")),
    "manager": (("Fusil de commandement", "tirs plus forts qui traversent ; la cible subit +30 % de dégâts."),
                ("Ralliement héroïque", "le rappel soigne vos soldats de 35 % et réduit leurs dégâts subis de moitié pendant 5 s.")),
}
SECONDARY_NAMES = {"gunner": ("Pipette-blaster", "Grenade"), "tank": ("Coup de vapeur", "Bouclier"),
                   "healer": ("Sérum", "Zone de soin"), "cryo": ("Jet d'azote", "Grenade cryo"),
                   "engineer": ("Cloueuse", "Tourelle"),
                   "bioreactor": ("Bélier hydraulique", "Bouclier de cuve"), "pyro": ("Lance-flammes", "Cocktail Molotov"),
                   "alchemist": ("Lancer de fiole", "Détonateur"), "geneticist": ("Seringue toxique", "Marqueur de reprogrammation"),
                   "pharma": ("Fléchette", "Pulvérisateur"), "radio": ("Onde", "Poser un émetteur"),
                   "manager": ("Pistolet de service", "Rappel des troupes")}
BASE_DESC = {
    "gunner": ("Tir rapide à distance (14 dégâts par balle).",
               "Lancée vers le curseur, elle explose en zone (65 dégâts). Recharge 6 s."),
    "tank": ("Frappe de vapeur en cône devant soi (22 dégâts) qui repousse les larves.",
             "-65 % de dégâts reçus pendant 4 s. Recharge 10 s."),
    "healer": ("Projectile de sérum qui soigne l'allié touché (17 PV) ou blesse une larve.",
               "Zone de soin posée au curseur : soigne les alliés qui s'y trouvent pendant 5 s. Recharge 12 s."),
    "cryo": ("Cône d'azote qui blesse et ralentit fortement les larves.",
             "Explose en zone et gèle les larves 1,2 s. Recharge 2,5 s."),
    "engineer": ("Tir rapide de clous (10 dégâts).",
                 "Pose une tourelle automatique (2 max, +1 par rang de Logistique). Recharge 8 s."),
    "bioreactor": ("Frappe en cône qui repousse les larves et fait monter la pression.",
                   "-65 % de dégâts pendant 3 s ; les coups reçus remplissent la jauge deux fois plus vite."),
    "pyro": ("Cône de feu qui puise dans un réservoir (environ 4 s de feu continu, il se remplit dès qu'on relâche ; vidé, il faut attendre qu'il remonte à 30 %). Le sol touché s'embrase 3 s et brûle les larves qui y passent.",
             "Laisse une nappe de feu d'environ 6 s, même sur le chemin. Recharge 5 s."),
    "alchemist": ("Lance une fiole qui laisse une flaque : rouge = brûle, bleue = ralentit, verte = acide (dégâts subis augmentés). Deux couleurs qui se touchent réagissent.",
                  "Fait exploser vos flaques autour du curseur (rayon 260) : rouge = brûle, bleue = gèle 0,8 s, verte = affaiblit. Recharge 6 s. La couleur de la fiole se change avec la touche F (rouge → bleue → verte)."),
    "geneticist": ("Tir de seringue à distance (14 dégâts).",
                   "Marque la larve touchée pendant 8 s : elle subit +40 % de dégâts de toute l'équipe et, si elle meurt pendant ce temps (quel que soit le tueur), elle se relève dans votre camp et y reste jusqu'à sa mort. 3 larves converties au maximum (+1 par rang de Reprogrammation). Recharge 3 s."),
    "pharma": ("Sur un allié, injecte le produit choisi, touche F pour en changer (Adrénaline : vitesse et cadence puis fatigue ; Stéroïde : +40 % de dégâts ; Anesthésiant : −50 % de dégâts reçus mais plus lent). La fléchette se cale sur l'allié le plus proche de la visée. Deux produits = cocktail, trois = overdose (étourdi 0,5 s). Sur une larve : 13 dégâts.",
               "Cône court (240 px) qui applique le produit choisi à tous les alliés et soldats touchés, sans jamais provoquer d'overdose. Recharge 6 s."),
    "radio": ("Projectile qui traverse une larve (12 dégâts).",
              "Pose un émetteur (3 max). Ils amplifient les dégâts et la cadence des alliés, gardes, soldats et défenses à portée ; les talents débloquent les modes Protection (réduction de dégâts) et Brouillage. Trois émetteurs en triangle doublent l'effet à l'intérieur."),
    "manager": ("Tir simple (9 dégâts).",
                "Tous vos soldats viennent vers vous. Recharge 6 s."),
}
ICONS = {"gunner": ["icon_burst", "icon_dash", "icon_fanfire"], "tank": ["icon_taunt", "icon_dash", "icon_slam"],
         "healer": ["icon_bubble", "icon_heal", "icon_revive"], "cryo": ["icon_freeze", "icon_icewall", "icon_blizzard"],
         "engineer": ["icon_repair", "icon_mine", "icon_turret"],
         "bioreactor": ["icon_purge", "icon_anchor", "icon_reactor"], "pyro": ["icon_barrel", "icon_jet", "icon_fireworks"],
         "alchemist": ["icon_catalyst", "icon_distill", "icon_magnum"], "geneticist": ["icon_mutation", "icon_pheromone", "icon_clone"],
         "pharma": ["icon_antidote", "icon_cloud", "icon_serum"], "radio": ["icon_shieldwave", "icon_jam", "icon_surge"],
         "manager": ["icon_supply", "icon_cryo_unit", "icon_medic_unit"]}
ICON_RMB = {"gunner": "icon_grenade", "tank": "icon_shield", "healer": "icon_heal", "cryo": "icon_freeze", "engineer": "icon_turret",
            "bioreactor": "icon_shield", "pyro": "icon_molotov", "alchemist": "icon_detonator", "geneticist": "icon_mark", "pharma": "icon_spray", "radio": "icon_beacon", "manager": "icon_rally"}


# compétences alternatives : pour certaines classes, chaque emplacement 1 à 3 propose un second sort au choix (exclusif),
# qui se débloque à un rang donné d'une branche de statistiques liée au sort.
# (nom, description, icône, recharge, talent parent, rang requis du parent)
ALT_SKILLS = {
    "gunner": [("Balles incendiaires", "pendant 6 s, chaque balle enflamme le sol sous la larve touchée.", "icon_incendiary", 18, "aspd", 2),
               ("Repli tactique", "bond en arrière (à l'opposé de la visée) en lâchant une grenade là où vous étiez (40 dégâts).", "icon_retreat", 9, "spd", 2),
               ("Munitions explosives", "pendant 6 s, chaque balle du clic gauche explose à l'impact (rayon 60, la moitié des dégâts autour).", "icon_explosive", 18, "pow", 4)],
    "tank": [("Cri de ralliement", "bouclier absorbant pour vous et les alliés proches pendant 5 s.", "icon_rallycry", 16, "vit", 2),
             ("Grappin à vapeur", "attire vers vous les larves devant vous, les blesse et les ralentit.", "icon_hook", 9, "spd", 2),
             ("Fournaise", "4 s de vapeur tourbillonnante autour de vous : blesse, repousse et détruit les projectiles.", "icon_furnace", 18, "armor", 2)],
    "healer": [("Traînée toxique", "pendant 5 s, vous laissez derrière vous une traînée de poison ; vous êtes intouchable mais ne pouvez rien faire d'autre que vous déplacer.", "icon_toxictrail", 16, "vit", 3),
               ("Champ d'adrénaline", "zone autour de vous pendant 15 s : les alliés à l'intérieur (vous compris) font +15 % de dégâts et tirent 15 % plus vite.", "icon_adrenfield", 30, "cdr", 2),
               ("Épidémie", "pulsation large autour de vous : les larves touchées tombent malades 3 s (léger poison). Une larve malade qui meurt explose et rend malades celles qui l'entourent.", "icon_epidemic", 20, "precis", 3)],
    "cryo": [("Stalagmites", "une ligne de pics de glace jaillit vers le curseur : blesse et étourdit.", "icon_stalagmite", 12, "pow", 3),
             ("Glissade", "glisse sur la glace : esquive rapide qui ralentit les larves au départ et à l'arrivée.", "icon_slide", 7, "spd", 2),
             ("Comète de glace", "une énorme comète s'écrase au curseur après 1 s : dégâts massifs et gel.", "icon_comet", 24, "slowp", 2)],
    "engineer": [("Barricade", "mur de métal très résistant qui bloque les larves.", "icon_barricade", 14, "vit", 2),
                 ("Charge de démolition", "bombe lancée au curseur qui explose après un court délai (dégâts doublés contre les tours).", "icon_demolition", 10, "pow", 2),
                 ("Méga-tourelle", "tourelle lourde temporaire (12 s) qui tire très vite.", "icon_megaturret", 28, "turrets", 2)],
    "pyro": [("Mur de flammes", "trace au curseur une ligne de feu de 400 px en travers de la visée, pendant 6 s : les larves qui la franchissent brûlent.", "icon_firewall", 14, "aspd", 2),
             ("Surpression", "pendant 5 s, le réservoir ne se vide plus et le faisceau du lance-flammes est 30 % plus long et plus large.", "icon_overpressure", 18, "spd", 2),
             ("Tornade de feu", "une tornade de feu avance lentement vers le curseur pendant 6 s : elle brûle tout sur son passage, aspire les petites larves et embrase le sol.", "icon_firenado", 24, "pow", 4)],
    "pharma": [("Perfusion", "relie-vous 6 s à l'allié le plus proche du curseur : il regagne 4 % de ses PV par seconde et ses produits ne s'épuisent pas. Le lien casse au-delà de 650 px.", "icon_iv", 14, "vit", 2),
               ("Gaz hilarant", "nuage au curseur pendant 4 s : les larves dedans titubent (−65 % de vitesse) et se blessent entre elles.", "icon_laughgas", 16, "spd", 2),
               ("Surdose ciblée", "grosse fléchette : la larve touchée subit un poison violent pendant 3 s ; si elle meurt pendant ce temps, elle libère un nuage de votre produit pour les alliés autour.", "icon_overdose", 18, "pow", 4)],
    "alchemist": [("Fiole instable", "une grosse fiole qui explose 1 s après l'impact : dégâts en zone, les larves touchées sont ralenties et affaiblies (+25 % de dégâts subis) 4 s.", "icon_unstable", 12, "aspd", 2),
                  ("Bouclier d'or", "vous et les alliés proches (rayon 380) recevez un bouclier pendant 5 s.", "icon_goldshield", 16, "vit", 2),
                  ("Pluie acide", "un nuage d'acide de 260 px au curseur pendant 6 s : blesse et affaiblit (+25 % de dégâts subis) les larves dessous.", "icon_acidrain", 22, "pow", 4)],
    "geneticist": [("Symbiose", "vos larves alliées proches (rayon 600) récupèrent 50 % de leurs PV ; vous gagnez un bouclier pour chacune.", "icon_symbiosis", 16, "vit", 2),
                   ("Répulsif", "cône devant vous : repousse fortement les larves et les ralentit 2 s.", "icon_repellent", 10, "spd", 2),
                   ("Horde génétique", "3 larves alliées surgissent près de vous et combattent pendant 15 s.", "icon_horde", 30, "pow", 4)],
    "radio": [("Bouclier ionique", "vous et les alliés à portée de vos émetteurs recevez un bouclier pendant 5 s.", "icon_ionshield", 18, "vit", 2),
              ("Rayon X", "rayon de 900 px vers le curseur : traverse tout, blesse et affaiblit (+30 % de dégâts subis) 4 s.", "icon_xray", 9, "aspd", 2),
              ("Tempête électromagnétique", "pendant 4 s, chacun de vos émetteurs foudroie les deux larves les plus proches toutes les 0,5 s.", "icon_emstorm", 26, "pow", 4)],
    "bioreactor": [("Soupape", "vide la pression pour vous soigner : jusqu'à 40 % de vos PV à pression maximale.", "icon_valve", 10, "vit", 2),
                   ("Charge thermique", "bond vers le curseur qui blesse et repousse les larves traversées ; onde de vapeur à l'arrivée.", "icon_thermal", 9, "spd", 2),
                   ("Nuage brûlant", "6 s de vapeur brûlante autour de vous (rayon 240) : blesse et ralentit les larves ; la pression monte de 30.", "icon_steamzone", 20, "pow", 4)],
    "manager": [("Ravitaillement", "soigne tous vos soldats de 40 % et les joueurs proches (rayon 400) de 15 %.", "icon_resupply", 18, "vit", 2),
                ("Frappe d'artillerie", "6 obus s'abattent au curseur après 1 s.", "icon_artillery", 20, "aspd", 2),
                ("Renforts", "3 défenseurs temporaires sont parachutés près de vous pour 25 s.", "icon_reinforce", 35, "pow", 4)],
}
# clic droit au choix (classes de départ) : (nom, description, icône, recharge)
ALT_RMB = {
    "gunner": ("Fusil à pompe", "7 plombs en éventail à courte portée (11 dégâts chacun) ; chaque plomb traverse une larve et en touche une autre. Recharge 4 s.", "icon_shotgun", 4),
    "tank": ("Coup de bouclier", "frappe en cône (45 dégâts) qui repousse loin et étourdit 1,2 s ; dissipe les crachats. Recharge 7 s.", "icon_shieldbash", 7),
    "healer": ("Grenade de poison", "lancée au curseur : empoisonne les larves touchées (dégâts pendant 4 s) et les ralentit ; laisse un nuage toxique 3 s. Recharge 7 s.", "icon_poisonnade", 7),
    "cryo": ("Lance de glace", "traverse 4 larves (34 dégâts) et les ralentit fortement 1,5 s. Recharge 4 s.", "icon_icelance", 4),
    "engineer": ("Grenade à clous", "explose au curseur (30 dégâts) et projette 14 clous tout autour (12 dégâts). Recharge 7 s.", "icon_nailbomb", 7),
    "pharma": ("Fléchette sédative", "traverse 2 larves : elles sont ralenties de 70 % et empoisonnées pendant 3 s. Recharge 5 s.", "icon_sedative", 5),
    "alchemist": ("Élixir de soin", "fiole lancée au curseur : soigne de 25 % les alliés touchés et laisse une flaque dorée qui soigne 4 s. Recharge 8 s.", "icon_elixir", 8),
    "geneticist": ("Virus mutagène", "la larve touchée explose 3 s plus tard (ou à sa mort) et blesse les larves autour d'elle. Recharge 6 s.", "icon_virus", 6),
    "radio": ("Grenade à impulsion", "explose au curseur : étourdit 1 s et blesse les larves dans la zone. Recharge 7 s.", "icon_empgrenade", 7),
    "bioreactor": ("Jet de vapeur", "cône long et étroit (380 px) qui blesse, repousse et fait monter la pression. Recharge 4 s.", "icon_steamjet", 4),
    "manager": ("Ordre d'assaut", "tous vos soldats foncent vers le curseur, avec +40 % de dégâts et de vitesse pendant 6 s. Recharge 10 s.", "icon_assault", 10),
    "pyro": ("Fusée éclairante", "tirée au curseur : éclaire une large zone pendant 8 s (toute l'équipe y voit, même derrière les murs) ; les larves qui s'y trouvent subissent +25 % de dégâts de feu. Recharge 9 s.", "icon_flare", 9),
}
SECTIONS = [("tech", "Techniques"), ("pow", "Puissance"), ("end", "Endurance"), ("cad", "Cadence, recharge & vue")]


# améliorations des compétences (rangs I / II / III) : ce que fait concrètement chaque « + » (valeurs cumulées)
UPG_DESC = {
    "gunner": ["Durée de la rafale : 4 s → 5 / 6 / 7 s.", "Vitesse (donc distance) de la roulade : +10 / 20 / 30 %.",
               "Éventail : cône 24° → 17 / 10 / 6° (de plus en plus droit) ; au rang III, 4 balles au lieu de 2."],
    "tank": ["Durée de la provocation : 4 s → 5 / 6 / 7 s, rayon +12 / 22 / 32 %.", "Dégâts de la charge : +25 / 50 / 75 %.", "Dégâts du séisme : +25 / 50 / 75 %, rayon +10 / 20 / 30 %."],
    "healer": ["Bouclier de la bulle : 80 → 100 / 120 / 140 points (× puissance de soin).",
               "Soin de groupe : 35 % des PV → 44 / 53 / 61 % par impulsion, rayon 380 → 418 / 456 / 494 px.",
               "Ange gardien : relève à 50 % des PV → 60 / 70 / 80 %."],
    "cryo": ["Durée du gel : 2,5 s → 3,1 / 3,8 / 4,4 s, rayon +10 / 20 / 30 %.", "Mur de glace : solidité +25 / 50 / 75 %, durée 7 s → 8,8 / 10,5 / 12,3 s, longueur +15 / 30 / 45 %.", "Blizzard : dégâts +25 / 50 / 75 %, durée 6 s → 6,7 / 7,3 / 7,9 s."],
    "engineer": ["Réparation : 260 → 325 / 390 / 455 PV (× puissance).", "Dégâts de la mine : +25 / 50 / 75 %.", "Durée de la surcharge des tourelles : 6 s → 7,5 / 9 / 10,5 s."],
    "bioreactor": ["Dégâts de la purge : +25 / 50 / 75 %.", "Durée de l'ancrage : 5 s → 5,6 / 6,1 / 6,6 s.", "Durée du cœur de réacteur : 6 s → 6,7 / 7,3 / 7,9 s."],
    "pyro": ["Puissance de l'explosion du baril : +25 / 50 / 75 %.", "Dégâts de la propulsion : +25 / 50 / 75 %.", "Dégâts des roquettes : +25 / 50 / 75 %."],
    "alchemist": ["Réaction catalysée : ×2 → ×2,25 / ×2,5 / ×2,75.", "Soin par flaque recyclée : 8 % des PV → 10 / 12 / 14 %.", "Durée du grand œuvre : 5 s → 5,6 / 6,1 / 6,6 s."],
    "geneticist": ["PV de la brute mutée : +25 / 50 / 75 %.", "Durée de la phéromone : 3,5 s → 3,9 / 4,3 / 4,6 s.", "PV des clones : +15 / 30 / 45 % ; dès le rang II, 2 clones au lieu d'un."],
    "pharma": ["Soin de l'antidote : 20 % des PV → 25 / 30 / 35 %.", "Rayon du nuage : +15 / 30 / 45 %.", "Durée du sérum : 8 s → 8,9 / 9,8 / 10,6 s."],
    "radio": ["Réduction de dégâts des émetteurs : −25 % → −31 / −38 / −44 % (doublée dans le triangle, 60 % max).", "Ralentissement du brouillage : 40 % → 50 / 60 / 70 % (dans le triangle : 70 % → 85 % max).", "Durée de la surcharge : 6 s → 6,7 / 7,3 / 7,9 s."],
    "manager": ["Réduction de coût et de temps : 15 % → 19 / 23 / 26 %.", "Dégâts des cryo-soldats : +25 / 50 / 75 %.", "Soins des infirmiers : +25 / 50 / 75 %."],
}
ALT_UPG_DESC = {
    "gunner": ["Durée des balles incendiaires : 6 s → 6,7 / 7,3 / 7,9 s.", "Repli tactique : distance +10 / 20 / 30 %, dégâts de la grenade +25 / 50 / 75 %.",
               "Munitions explosives : rayon 60 → 69 / 78 / 87, dégâts autour +25 / 50 / 75 %."],
    "tank": ["Bouclier du cri : 70 → 88 / 105 / 123 points (+4 % par niveau).", "Dégâts du grappin : +25 / 50 / 75 %.", "Fournaise : dégâts +25 / 50 / 75 %, durée 4 s → 4,5 / 4,9 / 5,3 s."],
    "healer": ["Traînée toxique : dégâts +25 / 50 / 75 %, durée 5 s → 6 / 7 / 8 s.", "Champ d'adrénaline : bonus de dégâts et de cadence 15 % → 19 / 23 / 26 %.",
               "Explosion d'une larve malade : rayon 110 → 127 / 143 / 160 px, dégâts +25 / 50 / 75 %."],
    "cryo": ["Dégâts des stalagmites : +25 / 50 / 75 %.", "Vitesse (donc distance) de la glissade : +10 / 20 / 30 %.", "Dégâts de la comète : +25 / 50 / 75 %."],
    "engineer": ["Barricade : solidité +25 / 50 / 75 %, durée 14 s → 15,7 / 17,1 / 18,5 s.", "Dégâts de la charge de démolition : +25 / 50 / 75 %.", "Méga-tourelle : PV et dégâts +25 / 50 / 75 %."],
    "pyro": ["Mur de flammes : dégâts +25 / 50 / 75 %, durée 6 s → 7 / 8 / 9 s.", "Surpression : durée 5 s → 6 / 7 / 8 s.", "Dégâts de la tornade de feu : +25 / 50 / 75 %."],
    "pharma": ["Perfusion : soin +25 / 50 / 75 %, durée 6 s → 7 / 8 / 9 s.", "Gaz hilarant : dégâts entre larves +25 / 50 / 75 %, durée 4 s → 5 / 6 / 7 s.", "Poison de la surdose : +25 / 50 / 75 %."],
    "alchemist": ["Dégâts de la fiole instable : +25 / 50 / 75 %.", "Bouclier d'or : +25 / 50 / 75 %.", "Dégâts de la pluie acide : +25 / 50 / 75 %."],
    "geneticist": ["Symbiose : bouclier par larve +25 / 50 / 75 %.", "Répulsif : portée +15 / 30 / 45 %.", "Horde génétique : PV et dégâts des larves +25 / 50 / 75 %."],
    "radio": ["Bouclier ionique : +25 / 50 / 75 %.", "Dégâts du rayon X : +25 / 50 / 75 %.", "Dégâts de la tempête : +25 / 50 / 75 %."],
    "bioreactor": ["Soin de la soupape : +25 / 50 / 75 %.", "Charge thermique : dégâts +25 / 50 / 75 %, distance +10 / 20 / 30 %.", "Dégâts du nuage brûlant : +25 / 50 / 75 %."],
    "manager": ["Soin du ravitaillement : +25 / 50 / 75 %.", "Dégâts de l'artillerie : +25 / 50 / 75 %.", "Renforts : PV et dégâts +25 / 50 / 75 %."],
}


# haut du tronc (après le passif de classe) : trois étages propres au Gunner, trois étages communs aux autres classes
TRUNK_TOP = {
    "gunner": [("perfo", "Balles perforantes", 2, "Les balles du clic gauche traversent une larve de plus par rang.", "icon_burst"),
               ("ricochet", "Ricochet", 3, "Par rang : 12 % de chances qu'une balle qui touche rebondisse vers une autre larve proche (70 % des dégâts).", "icon_incendiary"),
               ("autoaim", "Autociblage", 3, "Le tir du clic gauche se cale sur la larve la plus proche de la visée, dans un cône de 6° par rang.", "icon_mark")],
}
TRUNK_TOP_DEFAULT = [("robust", "Robustesse", 3, "−4 % de dégâts subis par rang.", "icon_shield"),
                     ("regen", "Récupération", 3, "Après 4 s sans être touché, regagne 0,5 % de ses PV par seconde et par rang.", "icon_heal"),
                     ("precis", "Précision", 3, "+4 % de dégâts du clic gauche par rang.", "icon_st_pow")]


# Gunner : arbre fait à la main (id: rangs, x du centre en px, étage, rangs rangés de droite à gauche).
# Le placement est vérifié pour qu'aucun lien ne croise un autre ni ne traverse une case.
GUNNER_LAYOUT = {
    "l0": (0, 0, False), "l0p": (0, 1, True), "pow": (0, 2, False),
    "r1": (430, 2, False), "r1p": (650, 2, False), "r1m": (990, 2, False),
    "vit": (1480, 3, False), "sight": (1380, 4, True), "spd": (1640, 4, False),
    "r0": (-300, 3, True), "r0p": (-520, 3, True), "r0m": (-790, 3, True), "evoR": (-1130, 3, True),
    "aspd": (0, 3, True), "cdr": (250, 4, False),
    "a1": (-200, 4, True), "a1p": (-420, 4, True), "a1m": (-690, 4, True),
    "b1": (500, 4, False), "b1p": (720, 4, False), "b1m": (990, 4, False),
    "crit": (0, 5, False), "perfo": (-34, 6, False), "evoL": (330, 6, False),
    "a2": (-260, 6, True), "a2p": (-480, 6, True), "a2m": (-750, 6, True),
    "b2": (640, 6, False), "b2p": (860, 6, False), "b2m": (1130, 6, False),
    "ricochet": (0, 7, False), "autoaim": (0, 8, False),
    "a3": (-200, 9, True), "a3p": (-420, 9, True), "a3m": (-690, 9, True),
    "b3": (200, 9, False), "b3p": (420, 9, False), "b3m": (690, 9, False),
}
# prérequis du Gunner : talent -> (parent, rang du parent)
GUNNER_REQ = {
    "l0p": ("l0", 1), "pow": ("l0p", 2), "vit": ("l0p", 1), "r1": ("l0p", 1),
    "sight": ("vit", 1), "spd": ("vit", 3), "aspd": ("pow", 1), "r0": ("pow", 3),
    "cdr": ("aspd", 1), "crit": ("aspd", 3), "a1": ("aspd", 1), "b1": ("aspd", 1),
    "perfo": ("crit", 1), "evoL": ("crit", 2), "a2": ("crit", 2), "b2": ("crit", 2),
    "ricochet": ("perfo", 2), "autoaim": ("ricochet", 2), "a3": ("autoaim", 2), "b3": ("autoaim", 2),
}


# Rempart : côté défensif au centre (Vitalité, Blindage, Robustesse, Parade, Charge, Séisme), côté offensif en colonne à droite
# (Coup de vapeur +, Puissance, Cadence, Célérité, Coups critiques, Coups dévastateurs, Onde de choc).
TANK_LAYOUT = {
    "l0": (0, 0, False), "vit": (0, 1, False), "armor": (0, 2, False), "robust": (0, 3, False), "parry": (0, 4, True),
    "r0": (-400, 1, True), "r0p": (-620, 1, True), "r0m": (-890, 1, True), "evoR": (-1230, 1, True),
    "a1": (-240, 3, True), "a1p": (-460, 3, True), "a1m": (-730, 3, True),
    "b1": (400, 3, False), "b1p": (620, 3, False), "b1m": (890, 3, False),
    "a3": (-240, 5, True), "a3p": (-460, 5, True), "a3m": (-730, 5, True),
    "a2": (240, 4, False), "a2p": (460, 4, False), "a2m": (730, 4, False),
    "l0p": (1500, 1, False), "r1": (1200, 1, True), "r1p": (980, 1, True), "r1m": (640, 1, True),
    "sight": (1800, 1, False), "spd": (2080, 1, False),
    "pow": (1500, 2, False), "aspd": (1500, 3, False), "cdr": (1150, 3, True), "crit": (1500, 4, False),
    "critm": (1500, 5, False), "evoL": (1500, 6, False),
    "b3": (1500, 7, False), "b3p": (1500, 8, False), "b3m": (1500, 9, False),
    "b2": (2150, 5, False), "b2p": (2150, 6, False), "b2m": (2150, 7, False),
}
TANK_REQ = {
    "vit": ("l0", 1), "l0p": ("l0", 1), "armor": ("vit", 3), "robust": ("armor", 3), "parry": ("robust", 3),
    "r0": ("vit", 1), "r1": ("l0p", 1), "a1": ("armor", 1), "b1": ("armor", 1), "a3": ("parry", 4), "b3": ("evoL", 3),
    "pow": ("l0p", 2), "aspd": ("pow", 1), "cdr": ("aspd", 1), "crit": ("aspd", 3), "critm": ("crit", 3), "evoL": ("critm", 1),
    "a2": ("robust", 3), "b2": ("crit", 2), "sight": ("l0p", 3), "spd": ("sight", 3),
}
TANK_EXTRA = [
    {"id": "parry", "name": "Parade", "max": 4, "desc": "Par rang : 3 % de chances d'annuler entièrement un coup (morsure, crachat, obus).", "icon": "icon_shield"},
    {"id": "crit", "name": "Coups critiques", "max": 3, "desc": "Par rang : +8 % de chances qu'un coup fasse un critique (dégâts ×2).", "icon": "icon_st_pow"},
    {"id": "critm", "name": "Coups dévastateurs", "max": 3, "desc": "Multiplicateur des coups critiques : ×2 → ×2,25 / ×2,5 / ×2,75.", "icon": "icon_slam"},
]


# Biomédic : soins et protection au centre (Vitalité, Thérapie, Récupération, Robustesse, Célérité ; Zone de soin,
# Bulle, Soin de groupe, Ange gardien), offensif en colonne à droite (Puissance, Cadence, Précision ; Grenade de poison,
# Traînée toxique, Champ d'adrénaline, Sérum ricochet, Épidémie).
HEALER_LAYOUT = {
    "l0": (0, 0, False), "vit": (0, 1, False), "healp": (0, 2, False), "regen": (0, 3, False), "robust": (0, 4, False), "cdr": (0, 5, True),
    "r0": (-400, 1, True), "r0p": (-620, 1, True), "r0m": (-890, 1, True), "evoR": (-1230, 1, True),
    "a1": (-240, 3, True), "a1p": (-460, 3, True), "a1m": (-730, 3, True),
    "b1": (400, 3, False), "b1p": (620, 3, False), "b1m": (890, 3, False),
    "a2": (240, 4, False), "a2p": (460, 4, False), "a2m": (730, 4, False),
    "a3": (-240, 6, True), "a3p": (-460, 6, True), "a3m": (-730, 6, True),
    "l0p": (1500, 1, False), "r1": (1200, 1, True), "r1p": (980, 1, True), "r1m": (640, 1, True),
    "sight": (1800, 1, False), "spd": (2080, 1, False),
    "pow": (1500, 2, False), "aspd": (1500, 3, False), "precis": (1500, 4, False), "evoL": (1500, 5, False),
    "b2": (2150, 5, False), "b2p": (2150, 6, False), "b2m": (2150, 7, False),
    "b3": (1500, 6, False), "b3p": (1500, 7, False), "b3m": (1500, 8, False),
}
HEALER_REQ = {
    "vit": ("l0", 1), "l0p": ("l0", 1), "healp": ("vit", 3), "regen": ("healp", 2), "robust": ("regen", 3), "cdr": ("robust", 2),
    "r0": ("vit", 1), "r1": ("l0p", 1), "a1": ("healp", 1), "b1": ("healp", 1), "a2": ("regen", 3), "a3": ("cdr", 3),
    "pow": ("l0p", 2), "aspd": ("pow", 1), "precis": ("aspd", 3), "evoL": ("precis", 3), "b2": ("precis", 2), "b3": ("evoL", 4),
    "sight": ("l0p", 3), "spd": ("sight", 3),
}
HEALER_DESC = {
    "a2m": (2, "Par rang : une impulsion de plus (3 impulsions au rang II, à 0,8 s d'intervalle), +15 % d'efficacité et −8 % de recharge."),
    "a3m": (3, "Rang I : relève d'un coup tous les alliés à terre autour de vous (rayon 400) et soigne de 20 % ceux qui sont debout. "
               "Rangs II et III : la zone couvre 2 puis 3 fois plus de terrain. −8 % de recharge par rang."),
    "b1m": (3, "Par rang : +15 % de vitesse de déplacement pendant la traînée, +15 % de dégâts et −8 % de recharge."),
    "b3m": (3, "Par rang : rayon de la pulsation +15 % et −8 % de recharge."),
}


# Cryogéniste et Ingénieur : même cheminement que le Biomédic. Au centre, le contrôle (Cryogéniste : Grenade cryo,
# Gel ou Stalagmites, Mur de glace, Blizzard) ou la défense (Ingénieur : Tourelle, Réparation ou Barricade, Mine,
# Surcharge) avec Vitalité, le talent de classe (Hypothermie / Logistique), Récupération, Robustesse, Célérité ; à
# droite, les dégâts (Lance de glace, Glissade, Comète de glace ; Grenade à clous, Charge de démolition, Méga-tourelle)
# avec Puissance, Cadence, Précision et l'évolution du clic gauche.
SAME_AS_HEALER = ("cryo", "engineer", "pyro", "pharma", "alchemist", "geneticist", "radio", "bioreactor", "manager")
# Pyrotechnicien : textes propres des améliorations et maîtrises de ses sorts au choix
PYRO_DESC = {
    "r1p": (3, "Par rang : la fusée éclaire 2 s de plus (8 → 10 / 12 / 14 s) et −6 % de recharge."),
    "r1m": (3, "Rang I : tire deux fusées côte à côte. Par rang : rayon +15 % et −5 % de recharge."),
    "b1m": (3, "Par rang : mur 25 % plus long, il ralentit les larves qui le traversent (−30 / 40 / 50 %), +15 % de dégâts et −8 % de recharge."),
    "b2m": (3, "Pendant la surpression, le jet traverse : il porte 30 % plus loin par rang en ligne droite, blesse tout sur la ligne et l'embrase. −8 % de recharge par rang."),
    "b3m": (3, "Par rang : tornade 15 % plus grosse (elle aspire de plus loin), +15 % de dégâts et −8 % de recharge."),
}
# textes propres des améliorations et maîtrises (classes à l'arbre fait à la main)
TREE_DESC = {
    "pyro": PYRO_DESC,
    "pharma": {
        "r0p": (3, "Par rang : pulvérisateur 15 % plus long et −6 % de recharge."),
        "r1m": (5, "Par rang : la fléchette traverse une larve de plus, +12 % de puissance et −5 % de recharge."),
        "b1m": (3, "Par rang : +15 % de soin, le lien tient 150 px plus loin et −8 % de recharge."),
        "b2m": (3, "Par rang : nuage 15 % plus grand et −8 % de recharge."),
        "b3m": (3, "Par rang : nuage de la larve morte 20 % plus grand, +15 % de poison et −8 % de recharge."),
    },
    "alchemist": {
        "r0p": (3, "Par rang : rayon du détonateur +15 % et −6 % de recharge."),
        "r1m": (5, "Par rang : flaque dorée 1 s de plus, +12 % de soin et −5 % de recharge."),
        "b2m": (3, "Par rang : rayon +15 %, le bouclier dure 1 s de plus et −8 % de recharge."),
        "b3m": (3, "Par rang : nuage 15 % plus grand, 1 s de plus et −8 % de recharge."),
    },
    "geneticist": {
        "r1m": (5, "Par rang : explosion 12 % plus forte et plus large, −5 % de recharge."),
        "b3m": (3, "Par rang : une larve de plus dans la horde, et −8 % de recharge."),
    },
    "radio": {
        "r1m": (5, "Par rang : zone 10 % plus grande, +12 % de dégâts et −5 % de recharge."),
        "b3m": (3, "Par rang : la tempête dure 1 s de plus et touche une larve de plus par émetteur ; −8 % de recharge."),
    },
    "bioreactor": {
        "r1m": (5, "Par rang : jet 10 % plus long, +12 % de puissance et −5 % de recharge."),
        "b3m": (3, "Par rang : rayon +15 %, +15 % de dégâts et −8 % de recharge."),
    },
    "manager": {
        "r1m": (5, "Par rang : le bonus de l'assaut dure 1 s de plus, et −5 % de recharge."),
        "b2m": (3, "Par rang : 2 obus de plus et −8 % de recharge."),
        "b3m": (3, "Par rang : un défenseur de plus et −8 % de recharge."),
    },
}


def talent_tree(cls):
    t = talent_tree_gen(cls)
    if cls == "healer" or cls in SAME_AS_HEALER:  # arbre fait à la main : prérequis et placement propres
        pid = CLASS_TALENTS[cls][3][0]  # talent de classe, à la place de la Thérapie du Biomédic
        lay = {(pid if k == "healp" else k): v for k, v in HEALER_LAYOUT.items()}
        req = {(pid if k == "healp" else k): ((pid if v[0] == "healp" else v[0]), v[1]) for k, v in HEALER_REQ.items()}
        for td in t:
            if td["id"] in req:
                td["req"], td["reqr"] = req[td["id"]]
            if td["id"] in lay:
                x, row, mir = lay[td["id"]]
                td["pos"] = [x, row]
                if mir:
                    td["mir"] = True
            if cls == "healer" and td["id"] in HEALER_DESC:
                td["max"], td["desc"] = HEALER_DESC[td["id"]]
            if td["id"] in TREE_DESC.get(cls, {}):
                td["max"], td["desc"] = TREE_DESC[cls][td["id"]]
            if cls == "pyro" and td["id"] == "l0p":
                td["desc"] += " Le faisceau de feu est aussi 12 % plus long et plus large par rang."
        return t
    if cls == "tank":  # arbre du Rempart : prérequis et placement propres
        t = [td for td in t if td["id"] not in ("regen", "precis")] + [dict(x) for x in TANK_EXTRA]
        for td in t:
            if td["id"] in TANK_REQ:
                td["req"], td["reqr"] = TANK_REQ[td["id"]]
            if td["id"] in TANK_LAYOUT:
                x, row, mir = TANK_LAYOUT[td["id"]]
                td["pos"] = [x, row]
                if mir:
                    td["mir"] = True
            if td["id"] == "evoL":
                td["desc"] += " Chaque rang au-delà du premier : +15 % de portée (jusqu'à +60 % au rang V)."
        return t
    if cls == "gunner":  # prérequis et placement propres au Gunner
        for td in t:
            if td["id"] == "r1p":
                td["desc"] += " Les plombs traversent aussi une larve de plus par rang."
            if td["id"] in GUNNER_REQ:
                td["req"], td["reqr"] = GUNNER_REQ[td["id"]]
            if td["id"] in GUNNER_LAYOUT:
                x, row, mir = GUNNER_LAYOUT[td["id"]]
                td["pos"] = [x, row]
                if mir:
                    td["mir"] = True
    return t


def talent_tree_gen(cls):
    """Arbre de talents. Le tronc commun est au centre (colonne 0), de bas en haut. À quatre étages, il ouvre un choix
    entre deux sorts pour une touche (clic droit, [1], [2], [3]) ; le choix est définitif. Le sort choisi ouvre sa
    branche, qui s'étend horizontalement vers l'extérieur à l'étage juste au-dessus de l'embranchement : le sort, ses
    améliorations, sa maîtrise (et l'évolution du clic droit). Chaque choix a son propre étage : aucun lien ne croise.
    Aucun niveau minimum : seule la profondeur (le nombre de points à investir avant) compte. Avec un point par
    niveau : clic droit au niveau 3, [1] au niveau 6, [2] au niveau 10, [3] au niveau 15.
    "req" = parent (rang "reqr"), "excl" = choix exclusif, "lay" = [côté × rang dans la branche, étage]."""
    t = []
    alts = ALT_SKILLS.get(cls)
    ralt = ALT_RMB.get(cls)
    base_l, base_r = SECONDARY_NAMES[cls]
    pid, pname, pdesc = CLASS_TALENTS[cls][3]
    common = {c["id"]: dict(c) for c in COMMON_TALENTS}
    if cls == "manager":  # ses statistiques renforcent ses soldats, pas lui
        for k_, d_ in (("vit", "+12 % PV de tous vos soldats par rang"), ("pow", "+8 % dégâts et soins de tous vos soldats par rang"),
                       ("spd", "+5 % vitesse de déplacement de tous vos soldats par rang"), ("aspd", "+10 % cadence de tir de tous vos soldats par rang")):
            common[k_]["desc"] = d_

    def node(id_, name, mx, desc, icon, lay, req=None, reqr=1, **kw):
        d_ = {"id": id_, "name": name, "max": mx, "desc": desc, "icon": icon, "lay": lay}
        if req:
            d_["req"], d_["reqr"] = req, reqr
        d_.update(kw)
        t.append(d_)

    # tronc : (id, nom, rangs, description, icône, rang du talent précédent requis)
    trunk = [("l0p", f"{base_l} +", 3, f"Par rang : +10 % de puissance de {base_l} (clic gauche), donc de ses dégâts et de ses soins (+10 / 20 / 30 %).", f"class_{cls}", 1)]
    for cid, mx in (("pow", 5), ("vit", 5), ("aspd", 3), ("spd", 3), ("cdr", 3), ("sight", 3)):
        trunk.append((cid, common[cid]["name"], mx, common[cid]["desc"], common[cid]["icon"], 1))
    trunk.append((pid, pname, 3, pdesc, f"class_{cls}", 1))
    top = TRUNK_TOP.get(cls, TRUNK_TOP_DEFAULT)
    trunk += [(top[0][0], *top[0][1:], 1), (top[1][0], *top[1][1:], 2), (top[2][0], *top[2][1:], 2)]
    node("l0", base_l, 1, f"Clic gauche (acquis d'emblée) : {BASE_DESC[cls][0]}", f"class_{cls}", [0, 0], base=True)
    prev = "l0"
    for k, (tid, name, mx, desc, icon, rr) in enumerate(trunk):
        node(tid, name, mx, desc, icon, [0, k + 1], prev, rr)
        prev = tid
    (nl, dl), (nr, dr) = EVOS[cls]
    node("evoL", nl, 5, f"Évolution de {base_l} (clic gauche) : {dl} Rangs suivants : +15 % d'efficacité.", f"class_{cls}", [0, len(trunk) + 1], prev, 3, evo=True)
    row_of = {"l0": 0, **{tid: k + 1 for k, (tid, *_r) in enumerate(trunk)}}

    def branch(side, row, gate, items, other=None):
        """items : [(id, nom, rangs, description, icône)] ; le premier est le sort au choix, les suivants s'enchaînent
        (chacun demande le précédent à son rang maximum)"""
        for k, (iid, name, mx, desc, icon) in enumerate(items):
            if k == 0:
                kw = {"excl": other} if other else {}
                node(iid, name, mx, desc + (" Choix définitif : l'autre sort de cette touche se ferme." if other else ""), icon,
                     [side * 1, row], gate, 1, choice=True, **kw)
            else:
                node(iid, name, mx, desc, icon, [side * (k + 1), row], items[k - 1][0], items[k - 1][2], evo=iid in ("evoR", "r1m"))

    def mastery(sid, name, icon, mx=3, per="+15 % d'efficacité et −8 % de recharge"):
        return (sid + "m", f"Maîtrise : {name}", mx, f"Par rang : {per} de {name}.", icon)

    # embranchements : (touche, talent du tronc qui l'ouvre) ; la branche est à l'étage juste au-dessus
    top_id = top[2][0]
    for n, (slot, gate) in enumerate((("R", "l0p"), (1, "aspd"), (2, pid), (3, top_id))):
        row = row_of[gate] + 1
        sa = -1 if (ralt if slot == "R" else alts) else (-1 if n % 2 == 0 else 1)  # sans choix : on alterne les côtés
        if slot == "R":
            a_items = [("r0", base_r, 1, f"Clic droit : {BASE_DESC[cls][1]}", ICON_RMB[cls]),
                       ("r0p", f"{base_r} +", 3, f"Par rang : +15 % de puissance de {base_r} (dégâts et soins) et −6 % de recharge (+15 / 30 / 45 %, −6 / 12 / 18 %).", ICON_RMB[cls]),
                       mastery("r0", base_r, ICON_RMB[cls], 3, "+10 % de puissance et −5 % de recharge"),
                       ("evoR", nr, 5, f"Évolution de {base_r} (clic droit) : {dr} Rangs suivants : +15 % d'efficacité.", ICON_RMB[cls])]
            branch(sa, row, gate, a_items, "r1" if ralt else None)
            if ralt:
                rn, rd, ri, _rc = ralt
                branch(1, row, gate, [("r1", rn, 1, f"Clic droit : {rd}", ri),
                                      ("r1p", f"{rn} +", 3, f"Par rang : +15 % de puissance de {rn} et −6 % de recharge (+15 / 30 / 45 %, −6 / 12 / 18 %).", ri),
                                      mastery("r1", rn, ri, 5, "+12 % de puissance et −5 % de recharge")], "r0")
            continue
        i_ = slot - 1
        name, desc = CLASS_TALENTS[cls][i_]
        upg = UPG_DESC[cls][i_] if cls in UPG_DESC else f"+25 % d'efficacité de {name} par rang"
        branch(sa, row, gate, [(f"a{slot}", name, 1, f"Touche [{slot}] : {desc}", ICONS[cls][i_]),
                               (f"a{slot}p", f"{name} +", 3, upg, ICONS[cls][i_]),
                               mastery(f"a{slot}", name, ICONS[cls][i_])], f"b{slot}" if alts else None)
        if alts:
            bn, bd, bi, _bc, _par, _rk = alts[i_]
            bupg = ALT_UPG_DESC[cls][i_] if cls in ALT_UPG_DESC else f"+25 % d'efficacité de {bn} par rang"
            branch(1, row, gate, [(f"b{slot}", bn, 1, f"Touche [{slot}] : {bd}", bi),
                                  (f"b{slot}p", f"{bn} +", 3, bupg, bi),
                                  mastery(f"b{slot}", bn, bi)], f"a{slot}")
    return t


TREES = {}


def tree_of(cls):
    if cls not in TREES:
        TREES[cls] = {x["id"]: x for x in talent_tree(cls)}
    return TREES[cls]


def tal_ok(p, td):
    """le joueur peut-il prendre le rang suivant de ce talent ?"""
    if p.t(td["id"]) >= td["max"] or p.lvl < td.get("lvl", 1):
        return False
    req = td.get("req")
    if req and not any(p.t(r) >= td.get("reqr", 1) for r in (req if isinstance(req, list) else [req])):
        return False
    if td.get("need") and not any(p.t(r) > 0 for r in td["need"]):
        return False
    return not (td.get("excl") and p.t(td["excl"]) > 0)


LARVAE = {
    #            hp   spd  dmg  xp  r   range  rate  threat
    "larva_1dpf":       dict(hp=30, spd=60, dmg=5, xp=6, r=18, range=0, rate=1.0, tp=1),
    "larva_3dpf":       dict(hp=65, spd=85, dmg=8, xp=10, r=20, range=0, rate=0.9, tp=1.5),
    "larva_5dpf":       dict(hp=110, spd=115, dmg=12, xp=15, r=22, range=0, rate=0.8, tp=2),
    "mutant_spitter":   dict(hp=85, spd=80, dmg=5.5, xp=18, r=22, range=380, rate=0.8, tp=2.5),
    "mutant_brute":     dict(hp=520, spd=55, dmg=30, xp=45, r=38, range=0, rate=1.3, tp=5),
    "mutant_artillery": dict(hp=170, spd=60, dmg=13, xp=32, r=28, range=720, rate=1.75, tp=4),
}


def larva_weights(L):
    w = {"larva_1dpf": max(1, 12 - L)}
    if L >= 3: w["larva_3dpf"] = 4 + L * 0.5
    if L >= 5: w["larva_5dpf"] = 2 + L * 0.6
    if L >= 10: w["mutant_spitter"] = 1 + (L - 10) * 0.6   # cracheurs verts
    if L >= 15: w["mutant_brute"] = 0.6 + (L - 15) * 0.3   # blindés
    if L >= 20: w["mutant_artillery"] = 0.6 + (L - 20) * 0.35  # mortiers
    return w


MAX_LVL = 50
# Début de partie : les personnages sont faibles (60 % des dégâts et 75 % des PV au niveau 1) et rattrapent
# ce retard au niveau 6. Les 5 premiers niveaux se jouent à l'abri des murailles, avec les tours et les gardes.
EARLY_LVL = 6
# Puis chaque rôle progresse à sa façon à chaque niveau (jusqu'au niveau 30) :
# dégâts : +1 % de dégâts et +1 % de cadence ; défenseurs : +1,5 % de PV et +0,4 % de réduction de dégâts ;
# soutiens : 1 point de talent de plus aux niveaux 2, 3 et 4 (leurs compétences arrivent plus tôt).
ROLE = {"gunner": "dps", "pyro": "dps", "alchemist": "dps", "cryo": "dps", "geneticist": "dps",
        "tank": "tank", "bioreactor": "tank",
        "healer": "sup", "pharma": "sup", "engineer": "sup", "radio": "sup", "manager": "sup"}
SUPPORT_BONUS_LVLS = (2, 3, 4)


def early_mul(lvl, lo):
    """multiplicateur de début de partie : lo au niveau 1, 1 à partir du niveau EARLY_LVL"""
    return min(1.0, lo + (1 - lo) * (lvl - 1) / (EARLY_LVL - 1))
LVL_TIER = 30  # palier : ouvre les évolutions de sorts
UNLOCK_LVL = 20  # débloque le personnage suivant


def xp_for(lvl):
    # courbe moins pentue qu'avant (les niveaux restent réguliers en milieu de partie)
    if lvl >= LVL_TIER:  # au-delà du palier : progression encore plus douce
        return int(90 * LVL_TIER + 12 * LVL_TIER ** 2 + 250 * (lvl - LVL_TIER))
    return int(90 * lvl + 12 * lvl ** 2)


XP_MUL = 1.25  # expérience gagnée sur chaque ennemi


# ---------------------------------------------------------------- personnages débloqués (mémorisés par pseudo)
BASE_CLASSES = ["tank", "gunner", "healer"]
# arbre de déblocage : (personnages à monter au niveau 20, personnage débloqué). Un personnage peut en ouvrir deux,
# et certains en demandent deux.
UNLOCK_TREE = [
    (("tank",), "bioreactor"),
    (("gunner",), "engineer"), (("gunner",), "pyro"),
    (("healer",), "cryo"), (("healer",), "pharma"),
    (("engineer",), "radio"),
    (("pharma",), "geneticist"),
    (("pyro", "cryo"), "alchemist"),
    (("tank", "gunner", "healer"), "manager"),  # le Gérant : les trois personnages de départ au niveau 20
]
OLD_BASE = ["tank", "gunner", "cryo", "healer", "engineer"]  # avant l'arbre : ces personnages restent acquis
OLD_UNLOCK_BY = {"tank": "bioreactor", "gunner": "pyro", "pyro": "alchemist", "cryo": "geneticist", "healer": "pharma", "engineer": "radio"}
PROGRESS_FILE = os.environ.get("BD_PROGRESS") or os.path.join(ROOT, "data", "progress.json")  # BD_PROGRESS : fichier de test


def load_progress():
    try:
        with open(PROGRESS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


PROGRESS = load_progress()


def save_progress():
    os.makedirs(os.path.dirname(PROGRESS_FILE), exist_ok=True)
    tmp = PROGRESS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(PROGRESS, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PROGRESS_FILE)


def prog_key(name):
    return " ".join(str(name).split()).lower()[:16]


def progress_of(name):
    key = prog_key(name)
    rec = PROGRESS.get(key, {})
    l30 = [c for c in rec.get("l30", []) if c in CLASSES]
    if rec and "keep" not in rec:  # pseudo créé avant l'arbre : on garde ce qui était déjà débloqué
        old = list(OLD_BASE) + [OLD_UNLOCK_BY[c] for c in l30 if c in OLD_UNLOCK_BY] + (["manager"] if len(set(l30)) >= 2 else [])
        rec["keep"] = sorted(set(old))
        save_progress()
    if rec.get("all"):
        unl = list(CLASSES)
    else:
        unl = set(BASE_CLASSES) | set(rec.get("keep", []))
        done = set(l30)
        unl |= {child for parents, child in UNLOCK_TREE if all(q in done for q in parents)}
        unl = list(unl)
    # réglages de l'admin : personnages accordés ou retirés à la main (appliqués en dernier)
    unl = (set(unl) | set(rec.get("grant", []))) - set(rec.get("deny", []))
    return {"unlocked": sorted(c for c in unl if c in CLASSES), "l30": l30}


def known_players():
    """admin : tous les pseudos mémorisés, avec leurs personnages"""
    out = []
    for key, rec in PROGRESS.items():
        pr = progress_of(rec.get("name", key))
        out.append({"key": key, "name": rec.get("name", key), "unlocked": pr["unlocked"], "l30": pr["l30"], "seen": rec.get("seen", 0)})
    out.sort(key=lambda r: -r["seen"])
    return out


def prog_msg(name):
    return {"t": "prog", "name": name, **progress_of(name)}


TOWER_TOP = 360  # hauteur de la tour en coordonnées du sol (vue inclinée : le haut de l'image est loin « au nord » du pied)


def tower_dist(t, x, y):
    """distance au corps de la tour (segment vertical du pied jusqu'au sommet)"""
    return dist(x, y, t["x"], min(max(y, t["y"] - TOWER_TOP), t["y"] + 10))


THREAT_SPEED = 1.25  # vitesse de montée de la menace (×1,25 depuis la refonte des arbres)


# Élites (voir Game.spawn) : une Élite vaut 5 larves, une Élite 2 en vaut 15 (3 Élites)
ELITE_LVL, ELITE2_LVL = 3, 12  # menace à partir de laquelle apparaissent les Élites, puis les Élites 2


def larva_cap(n_players):
    """nombre de larves au-delà duquel plus rien n'apparaît (les Élites portent la masse : 270 à 10 joueurs)"""
    return 150 + 12 * n_players


def elite_cap(L):
    """nombre de corps maximum d'un groupe de larves (le surplus devient des Élites)"""
    return 99 if L < ELITE_LVL else 10 + L // 3
ELITE_MUL = {1: dict(hp=4.0, dmg=2.2, xp=5, r=1.2), 2: dict(hp=11.0, dmg=4.0, xp=15, r=1.4)}


def make_elite(l, e):
    m = ELITE_MUL[e]
    l.elite = e
    l.max_hp *= m["hp"]
    l.hp = l.max_hp
    l.dmg *= m["dmg"]
    l.xp *= m["xp"]
    l.tp *= m["xp"]  # menace et points de recherche à la mort : comme les larves qu'elle remplace
    l.r *= m["r"]


def threat_for(L):
    return 50 + 30 * L


# =====================================================================================
#  Géométrie / carte
# =====================================================================================
def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)


def catmull(points, step=40):
    out = []
    pts = [points[0]] + points + [points[-1]]
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        seg = dist(*p1, *p2)
        n = max(2, int(seg / step))
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((round(x), round(y)))
    out.append(tuple(map(round, points[-1])))
    return out


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0 if l2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / l2))
    return dist(px, py, ax + t * dx, ay + t * dy)


def gen_map(seed):
    rnd = random.Random(seed)
    cy = H / 2
    merge = (MERGE_X, cy + rnd.uniform(-200, 200))
    # tronc : de la jonction jusqu'au rivage
    # serpentin : plat au niveau du mur extérieur, puis alterne nord / sud jusqu'à la mer
    y_corr = merge[1] + rnd.uniform(-60, 60)
    # couloir devant la porte extérieure : le chemin serpente entre deux falaises (droit juste devant la porte)
    camp, csg = rnd.uniform(60, 100), rnd.choice((-1, 1))
    ctrl = [merge, (OUTER_X - 450, y_corr), (OUTER_X + 80, y_corr)]
    for k_, fx_ in enumerate((0.36, 0.68, 1.0)):
        ctrl.append((OUTER_X + CORR_L * fx_, y_corr + csg * camp * (1 if k_ % 2 == 0 else -1) * rnd.uniform(0.75, 1.0)))
    peaks = []
    x = OUTER_X + CORR_L
    north = rnd.random() < 0.5
    while x < SHORE_X - 1300:
        x += rnd.uniform(1350, 1850)
        y = rnd.uniform(480, 1050) if north else rnd.uniform(H - 1050, H - 480)
        ctrl.append((min(x, SHORE_X - 700), y))
        peaks.append(len(ctrl) - 1)
        north = not north
    ctrl.append((SHORE_X + 250, ctrl[-1][1]))
    trunk = catmull(ctrl)
    # branches : jonction -> porte -> labo
    offs = [-620, 0, 620]
    gpts, branches = [], []
    for o in offs:
        gx, gy = WALL_X + rnd.uniform(-40, 40), cy + o + rnd.uniform(-60, 60)
        gpts.append((gx, gy))
        # fin du chemin : contre le mur est du labo, entre les deux balcons (qui surplombent l'arrivée)
        gap = (BALCONIES[0][1] + BALCONIES[1][0]) / 2
        b = catmull([merge, (MERGE_X - 450, (merge[1] + gy) / 2 + o * 0.15), (gx, gy), (WALL_X - 600, cy + o * 0.45),
                     (LAB_RECT[2] + BALC_W + 110, gap + o * 0.08), (LAB_RECT[2] + 35, gap + o * 0.03)])
        branches.append(b)
    # muraille : d'un bord de la carte a l'autre, passe par les portes
    wctrl = [(WALL_X + rnd.uniform(-60, 60), -80)]
    prev = wctrl[0]
    for g in gpts:
        wctrl.append(((prev[0] + g[0]) / 2 + rnd.uniform(-90, 90), (prev[1] + g[1]) / 2))
        wctrl.append(g)
        prev = g
    end_ = (WALL_X + rnd.uniform(-60, 60), H + 80)
    wctrl.append(((prev[0] + end_[0]) / 2 + rnd.uniform(-90, 90), (prev[1] + end_[1]) / 2))
    wctrl.append(end_)
    wall = catmull(wctrl, 36)
    inside_gap = [any(dist(*w, *g) < GATE_HALF for g in gpts) for w in wall]
    wall_segs = []
    for i in range(len(wall) - 1):
        if not inside_gap[i] and not inside_gap[i + 1]:
            wall_segs.append((*wall[i], *wall[i + 1]))
    gates = []
    for g in gpts:
        idx = [i for i, w in enumerate(wall) if dist(*w, *g) < GATE_HALF]
        p1, p2 = wall[max(0, idx[0] - 1)], wall[min(len(wall) - 1, idx[-1] + 1)]
        if p1[1] > p2[1]:
            p1, p2 = p2, p1
        gates.append({"x": round((p1[0] + p2[0]) / 2), "y": round((p1[1] + p2[1]) / 2), "p1": p1, "p2": p2})
    # mur extérieur : barre la carte plus loin vers la mer, une grande porte sur le chemin
    oi = next(i for i, q in enumerate(trunk) if q[0] >= OUTER_X)
    og = trunk[oi]

    def trunk_y_at(x_):
        return min(trunk, key=lambda q: abs(q[0] - x_))[1]
    # couloir : falaise au nord et au sud (plateaux jusqu'aux bords de la carte, escalier côté labo), reliées par une
    # passerelle qui enjambe le chemin vers l'avant ; le mur extérieur court sur leurs rebords
    cph = rnd.uniform(0, 6.28)
    PX0, PX1 = OUTER_X + 60, OUTER_X + CORR_L - 150
    XB = round(PX1 - 260)  # passerelle
    HW = OVERPASS_HW

    def rim_n(x_):  # rebord de la falaise nord (légèrement irrégulier)
        return round(trunk_y_at(x_) - CLIFF_EDGE + 14 * math.sin(x_ * 0.011 + cph) + 7 * math.sin(x_ * 0.029 + cph * 2))

    def rim_s(x_):
        return round(trunk_y_at(x_) + CLIFF_EDGE + 14 * math.sin(x_ * 0.012 + cph * 3) + 7 * math.sin(x_ * 0.031 + cph))
    xs_ = sorted(set(list(range(round(PX0), round(PX1), 70)) + [round(PX1), XB - HW, XB + HW]))
    xs_ = [x_ for x_ in xs_ if not (XB - HW < x_ < XB + HW)]
    SY = 330  # les escaliers sont un peu à l'écart de la porte, pour ne pas encombrer son abord
    # falaise nord : coin sud-ouest, escalier (ouest), bord de carte, puis le rebord d'est en ouest
    yn0, ys0 = rim_n(PX0), rim_s(PX0)
    nrim = [(x_, rim_n(x_)) for x_ in reversed(xs_)]  # est -> ouest, se termine au coin sud-ouest
    npoly = [nrim[-1], (round(PX0), yn0 - SY), (round(PX0), yn0 - SY - 90), (round(PX0), yn0 - SY - 180),
             (round(PX0), -60), (round(PX1), -60)] + nrim[:-1]
    srim = [(x_, rim_s(x_)) for x_ in xs_]  # ouest -> est
    spoly = srim + [(round(PX1), H + 60), (round(PX0), H + 60), (round(PX0), ys0 + SY + 180), (round(PX0), ys0 + SY + 90), (round(PX0), ys0 + SY)]

    def open_edge(poly_):  # arête du rebord à l'endroit de la passerelle : bloque le sol, pas la passerelle
        n_ = len(poly_)
        return [k for k in range(n_) if {poly_[k][0], poly_[(k + 1) % n_][0]} == {XB - HW, XB + HW}]
    cliffs = [
        {"c": (round(PX0 + 300), yn0 - SY - 90), "r": round(PX1 - PX0 + 300), "poly": npoly, "ramp": 1, "cliff": True, "open": open_edge(npoly)},
        {"c": (round(PX0 + 300), ys0 + SY + 90), "r": round(PX1 - PX0 + 300), "poly": spoly, "ramp": len(spoly) - 3, "cliff": True, "open": open_edge(spoly)},
    ]
    stairs_pts = [(PX0 - 160, yn0 - SY - 90), (PX0 - 160, ys0 + SY + 90)]  # pieds des escaliers
    overpass = {"x": XB, "hw": HW, "poly": [(XB - HW, rim_n(XB - HW)), (XB + HW, rim_n(XB + HW)), (XB + HW, rim_s(XB + HW)), (XB - HW, rim_s(XB - HW))]}

    def cliff_dist(px, py):
        """distance au bord des falaises (négative sur l'une d'elles)"""
        best = 1e9
        for q_ in cliffs:
            pl = q_["poly"]
            n_ = len(pl)
            d_ = min(seg_dist(px, py, *pl[k], *pl[(k + 1) % n_]) for k in range(n_))
            if point_in_poly(px, py, pl):
                return -d_
            best = min(best, d_)
        return best
    # mur extérieur : nord (bord est de la falaise nord, son rebord, puis la porte) et sud (symétrique)
    north = [(round(PX1 - 40), y_) for y_ in range(-80, rim_n(PX1 - 40) - 40, 50)]
    north += [(x_, rim_n(x_) - 40) for x_ in reversed(xs_) if PX0 + 40 <= x_ <= PX1 - 40 and abs(x_ - XB) > HW + 30]
    a_ = (round(PX0 + 40), rim_n(PX0 + 40) - 40)
    north.append(a_)
    nseg = max(2, int(dist(*a_, *og) / 36))
    north += [(round(a_[0] + (og[0] - a_[0]) * k / nseg), round(a_[1] + (og[1] - a_[1]) * k / nseg)) for k in range(1, nseg)]
    b_ = (round(PX0 + 40), rim_s(PX0 + 40) + 40)
    nseg = max(2, int(dist(*b_, *og) / 36))
    south_w = [(round(og[0] + (b_[0] - og[0]) * k / nseg), round(og[1] + (b_[1] - og[1]) * k / nseg)) for k in range(1, nseg)] + [b_]
    south_w += [(x_, rim_s(x_) + 40) for x_ in xs_ if PX0 + 40 < x_ <= PX1 - 40 and abs(x_ - XB) > HW + 30]
    south_w += [(round(PX1 - 40), y_) for y_ in range(rim_s(PX1 - 40) + 90, H + 81, 50)]
    outer = north + [og] + south_w
    ogap = [dist(*w, *og) < GATE_HALF + 20 for w in outer]
    for i in range(len(outer) - 1):
        if not ogap[i] and not ogap[i + 1] and dist(*outer[i], *outer[i + 1]) < 120:  # trou du mur à la passerelle
            wall_segs.append((*outer[i], *outer[i + 1]))
    idx = [i for i, w in enumerate(outer) if ogap[i]]
    p1, p2 = outer[max(0, idx[0] - 1)], outer[min(len(outer) - 1, idx[-1] + 1)]
    if p1[1] > p2[1]:
        p1, p2 = p2, p1
    gates.append({"x": round((p1[0] + p2[0]) / 2), "y": round((p1[1] + p2[1]) / 2), "p1": p1, "p2": p2, "outer": True})
    wall = wall + outer
    # crêtes rocheuses qui barrent la carte : seul passage = la brèche du chemin, gardée par 2 tours
    towers, ridges, ridge_segs, ridge_pts = [], [], [], []
    # crêtes aux sommets des virages (là où le chemin est horizontal)
    cand = [ctrl[i] for i in peaks if ctrl[i][0] < SHORE_X - 1100]
    if len(cand) > N_RIDGES:
        cand = [cand[round(k * (len(cand) - 1) / (N_RIDGES - 1))] for k in range(N_RIDGES)]
    ridge_idx = []
    for k, c in enumerate(cand):
        idx = min(range(len(trunk)), key=lambda i: dist(*trunk[i], *c))
        ridge_idx.append(idx)
        px_, py_ = trunk[idx]
        ph = rnd.uniform(0, 6.28)
        pts = []
        y = -80
        while y <= H + 80:
            dy = abs(y - py_)
            taper = min(1.0, max(0.0, (dy - RIDGE_GAP) / 260))
            x = px_ + taper * (math.sin(y * 0.0045 + ph) * 110 + math.sin(y * 0.013 + ph * 2) * 35)
            pts.append((round(x), round(y)))
            y += 40
        near_t = [q for q in trunk if abs(q[0] - px_) < 600]
        gap = [min(dist(*q, *t) for t in near_t) < RIDGE_GAP + 20 for q in pts]
        for i in range(len(pts) - 1):
            if not gap[i] and not gap[i + 1]:
                ridge_segs.append((*pts[i], *pts[i + 1]))
        ridge_pts += [q for i, q in enumerate(pts) if not gap[i]]
        ridges.append({"x": px_, "y": py_, "pts": pts})
        gi = [i for i, gg in enumerate(gap) if gg]
        if gi:
            for q in (pts[max(0, gi[0] - 2)], pts[min(len(pts) - 1, gi[-1] + 2)]):
                towers.append((round(q[0] + 75), round(q[1])))

    def ridge_dist(px, py):
        return min((dist(px, py, *q) for q in ridge_pts if abs(q[0] - px) < 400), default=1e9)
    # chemin de la boutique jusqu'à la porte du labo
    sx0, sy0, sx1, sy1 = SHOP_RECT
    shop_path = catmull([(SHOP_C[0], sy1 + 30), (SHOP_C[0] + 170, sy1 + 300), (LAB_RECT[2] + 170, LAB[1] - 180),
                         (LAB_RECT[2] + 170, LAB_RECT[3] + 120), (LAB[0] + 120, LAB_RECT[3] + 150)])
    # centre d'armement : entre les deux murailles, à côté du tronc, relié par un petit chemin
    def trunk_y(x):
        return min(trunk, key=lambda q: abs(q[0] - x))[1]
    ax_ = (MERGE_X + OUTER_X) / 2 + 80
    ty_ = trunk_y(ax_)
    side = -1 if ty_ > H / 2 else 1
    armory = {"x": round(ax_), "y": round(ty_ + side * 400)}
    armory["door"] = (armory["x"], armory["y"] + 95)  # porte face à la caméra
    tq = min(trunk, key=lambda q: dist(*q, ax_, ty_))
    armory_path = catmull([(armory["x"], armory["y"] + 95), (armory["x"] + 40, (armory["y"] + 95 + tq[1]) / 2), (tq[0] + 120, tq[1])]) if side < 0 else \
        catmull([(armory["x"], armory["y"] + 95), (armory["x"] + 140, armory["y"] + 150), (armory["x"] + 170, (armory["y"] + tq[1]) / 2), (tq[0] + 140, tq[1])])
    armory["path"] = armory_path
    all_path = trunk + [p for b in branches for p in b] + shop_path + armory_path

    def path_dist(px, py):
        return min(dist(px, py, *all_path[i]) for i in range(0, len(all_path), 2))

    def near_path(px, py, m):
        for i in range(0, len(all_path), 2):
            if abs(all_path[i][0] - px) < m and abs(all_path[i][1] - py) < m and dist(px, py, *all_path[i]) < m:
                return True
        return False

    def wall_dist(px, py):
        return min(dist(px, py, *w) for w in wall)

    # cours d'eau : partent d'un bord (nord ou sud), serpentent et finissent dans un étang ; un pont là où le chemin passe
    rivers, river_segs, bridges, river_pts = [], [], [], []
    rx_c = sorted([OUTER_X] + [r["x"] for r in ridges] + [SHORE_X - 600])
    slots = [(a + b) / 2 for a, b in zip(rx_c, rx_c[1:]) if b - a > 1500 and PX1 + 700 < (a + b) / 2 < SHORE_X - 1400]
    rnd.shuffle(slots)
    done_slots = set()
    for x0r in [x for x in slots[:3] for _ in range(4)]:  # jusqu'à 4 essais de tracé par emplacement
        if x0r in done_slots:
            continue
        top = True  # la source (cascade tournée vers le bas de l'écran) est au nord
        L = rnd.uniform(0.7, 0.86) * H
        ph, amp = rnd.uniform(0, 6.28), rnd.uniform(140, 260)
        pw1, pw2 = rnd.uniform(0, 6.28), rnd.uniform(0, 6.28)
        pts, ws, t = [], [], rnd.uniform(190, 320)
        while t <= L:
            y = t if top else H - t
            pts.append((round(x0r + math.sin(t * 0.0021 + ph) * amp + math.sin(t * 0.0067 + ph * 1.7) * 45), round(y)))
            # largeur variable : des passages étroits et des élargissements
            ws.append(round(max(32, min(78, RIVER_HALF * (1 + 0.3 * math.sin(t * 0.0033 + pw1) + 0.14 * math.sin(t * 0.0095 + pw2))))))
            t += 40
        # le gouffre et la source ne doivent toucher ni le chemin ni une tour
        while len(pts) > 20 and (near_path(*pts[-1], 150 + 130) or any(dist(*pts[-1], *tw) < 330 for tw in towers)):
            pts.pop()
            ws.pop()
        if len(pts) < 20 or any(dist(*q, *tw) < 230 for q in pts for tw in towers) or near_path(*pts[0], 330):
            continue
        hole = (pts[-1][0], pts[-1][1], max(ws[-1], 46) + 34)  # gouffre où l'eau disparaît

        def water(px, py, pts=pts, ws=ws, hole=hole):
            """distance signée au bord de l'eau (< 0 = dans l'eau)"""
            best = 1e9
            for i in range(len(pts) - 1):
                (ax, ay), (bx, by) = pts[i], pts[i + 1]
                if min(ax, bx) - 120 < px < max(ax, bx) + 120 and min(ay, by) - 120 < py < max(ay, by) + 120:
                    best = min(best, seg_dist(px, py, ax, ay, bx, by) - max(ws[i], ws[i + 1]))
            return min(best, dist(px, py, hole[0], hole[1]) - hole[2] + 25)

        # ponts : on suit le chemin pas à pas ; chaque passage dans l'eau donne un pont, de l'entrée à la sortie
        def wet_runs_of(pts=pts, x0r=x0r, amp=amp, water=water):
            runs, cur, prev_wet = [], [], False
            for i in range(len(trunk) - 1):
                (ax, ay), (bx, by) = trunk[i], trunk[i + 1]
                if abs(ax - x0r) > amp + 500 and abs(bx - x0r) > amp + 500:
                    continue
                n_ = max(1, int(dist(ax, ay, bx, by) / 6))
                for k in range(n_):
                    f = k / n_
                    qx, qy = ax + (bx - ax) * f, ay + (by - ay) * f
                    w_ = water(qx, qy) < 14
                    if w_:
                        cur.append((qx, qy))
                    elif prev_wet:
                        runs.append(cur)
                        cur = []
                    prev_wet = w_
            if cur:
                runs.append(cur)
            return [r for r in runs if dist(*r[0], *r[-1]) >= 8]

        # la rivière est redressée et resserrée autour de chaque traversée : elle croise le chemin presque à angle droit
        for run in wet_runs_of():
            (ax, ay), (bx, by) = run[0], run[-1]
            cx_, cy_ = (ax + bx) / 2, (ay + by) / 2
            ti = min(range(len(trunk)), key=lambda i: dist(*trunk[i], cx_, cy_))
            ta, tb = trunk[max(0, ti - 2)], trunk[min(len(trunk) - 1, ti + 2)]
            tl = dist(*ta, *tb) or 1
            dx, dy = (tb[0] - ta[0]) / tl, (tb[1] - ta[1]) / tl
            nx, ny = -dy, dx
            j = min(range(len(pts)), key=lambda jj: dist(*pts[jj], cx_, cy_))
            p0, p1 = pts[max(0, j - 1)], pts[min(len(pts) - 1, j + 1)]
            rl = dist(*p0, *p1) or 1
            if abs(nx * (p1[0] - p0[0]) / rl + ny * (p1[1] - p0[1]) / rl) < 0.3:
                continue  # rivière presque parallèle au chemin : on n'y touche pas
            R = 320
            for jj in range(len(pts)):
                qx, qy = pts[jj]
                dd = dist(qx, qy, cx_, cy_)
                if dd >= R:
                    continue
                t_ = dd / R
                wgt = 1 - t_ * t_ * (3 - 2 * t_)
                pr_ = (qx - cx_) * nx + (qy - cy_) * ny
                tx_, ty_ = cx_ + nx * pr_, cy_ + ny * pr_
                pts[jj] = (round(qx + (tx_ - qx) * wgt), round(qy + (ty_ - qy) * wgt))
                ws[jj] = round(ws[jj] + (min(ws[jj], 46) - ws[jj]) * wgt)
        my_bridges = []
        for run in wet_runs_of():
            (ax, ay), (bx, by) = run[0], run[-1]
            dl = dist(ax, ay, bx, by)
            dx, dy = (bx - ax) / dl, (by - ay) / dl
            mx_, my_ = (ax + bx) / 2, (ay + by) / 2
            # étendue de l'eau sous tout le tablier (axe et deux bords) : si la rivière est en biais, les bords débordent plus loin
            tmin, tmax = -dl / 2, dl / 2
            for o in (-BRIDGE_W, 0, BRIDGE_W):
                ox_, oy_ = mx_ - dy * o, my_ + dx * o
                for sg in (-1, 1):  # vers l'avant puis l'arrière : seulement l'eau d'un seul tenant sous le pont
                    for k in range(0, 71):
                        t_ = sg * k * 6
                        if water(ox_ + dx * t_, oy_ + dy * t_) < 14:
                            tmin, tmax = min(tmin, t_), max(tmax, t_)
                        elif abs(t_) > dl / 2:
                            break
            sh = (tmin + tmax) / 2
            my_bridges.append({"x": round(mx_ + dx * sh), "y": round(my_ + dy * sh), "dx": round(dx, 3), "dy": round(dy, 3),
                               "l": round(min(560, tmax - tmin + 60)), "w": BRIDGE_W})
        if any(b["l"] > 300 for b in my_bridges):
            continue  # traversée trop en biais (rivière le long du chemin) : autre tracé
        bridges += my_bridges

        # eau infranchissable, sauf sous les ponts (les garde-corps prennent le relais)
        def under_bridge(q, hw, my_bridges=my_bridges):
            for b in my_bridges:
                hl = b["l"] / 2
                if seg_dist(q[0], q[1], b["x"] - b["dx"] * hl, b["y"] - b["dy"] * hl, b["x"] + b["dx"] * hl, b["y"] + b["dy"] * hl) < BRIDGE_W + hw - 4:
                    return True
            return False
        gap = [under_bridge(q, ws[i]) for i, q in enumerate(pts)]
        for i in range(len(pts) - 1):
            if not gap[i] and not gap[i + 1]:
                river_segs.append((*pts[i], *pts[i + 1], min(ws[i], ws[i + 1]) - 8))
        river_pts += [(q[0], q[1], ws[i]) for i, q in enumerate(pts)]
        rivers.append({"pts": pts, "w": ws, "hole": hole, "src": pts[0]})
        done_slots.add(x0r)

    def river_dist(px, py):
        d = min((dist(px, py, q[0], q[1]) - q[2] + RIVER_HALF for q in river_pts if abs(q[0] - px) < 500 and abs(q[1] - py) < 500), default=1e9)
        for rv in rivers:
            d = min(d, dist(px, py, *rv["hole"][:2]) - rv["hole"][2] + RIVER_HALF)
            d = min(d, dist(px, py, *rv["src"]) - 70)
        return d

    # tours de guet : petites plateformes contre les murs, côté joueurs ; un garde tire depuis chacune
    plateaus = []

    def watch(cx_, cy_):
        r = WATCH_R
        poly = [(round(cx_ + math.cos(k / 8 * 6.2832 + 0.39) * r), round(cy_ + math.sin(k / 8 * 6.2832 + 0.39) * r * 0.85)) for k in range(8)]
        ramp = min(range(8), key=lambda k: (poly[k][0] + poly[(k + 1) % 8][0] + poly[(k + 1) % 8][0] + poly[(k + 2) % 8][0]))
        return {"c": (round(cx_), round(cy_)), "r": r, "poly": poly, "ramp": ramp, "kind": "watch"}

    def place_watch(gx, gy, offsets, path_m=WATCH_R + 95):
        for dx, dy in offsets:
            cx_, cy_ = gx + dx, gy + dy
            if not (WATCH_R + 40 < cy_ < H - WATCH_R - 40):
                continue
            if near_path(cx_, cy_, path_m) or wall_dist(cx_, cy_) < WATCH_R + 45 or dist(cx_, cy_, *LAB) < 600 or office_dist(cx_, cy_) < 200 \
                    or dist(cx_, cy_, armory["x"], armory["y"]) < ARMORY_R + WATCH_R + 120 or def_dist(cx_, cy_) < WATCH_R + 70:
                continue
            if any(dist(cx_, cy_, *q["c"]) < WATCH_R * 2 + 40 for q in plateaus):
                continue
            if cliff_dist(cx_, cy_) < WATCH_R + 60 or min(dist(cx_, cy_, *q_) for q_ in stairs_pts) < 220:
                continue
            plateaus.append(watch(cx_, cy_))
            return

    # défenses automatiques : une tourelle de chaque côté de chaque porte ; muraille intérieure : anti-aérien et mortier en retrait
    defenses = []

    def def_dist(px, py):
        return min((dist(px, py, d_["x"], d_["y"]) for d_ in defenses), default=1e9)

    # muraille intérieure : une tour de guet (avec garde) entre chaque paire de portes, placée avant les défenses (qui la contournent)
    inner = sorted((g for g in gates if not g.get("outer")), key=lambda g: g["y"])
    for ga, gb in zip(inner, inner[1:]):
        my_ = (ga["y"] + gb["y"]) / 2
        wpt = min((w for w in wall if abs(w[0] - (ga["x"] + gb["x"]) / 2) < 600), key=lambda w: abs(w[1] - my_))
        place_watch(wpt[0], wpt[1], [(-150, 0), (-170, 70), (-170, -70), (-230, 0), (-200, 130), (-200, -130), (-300, 0), (-300, 120), (-300, -120)], path_m=WATCH_R + 60)


    def place_def(k, gx, gy, offsets, need=None):
        for dx, dy in offsets:
            x_, y_ = gx + dx, gy + dy
            if not (90 < y_ < H - 90) or near_path(x_, y_, 105) or wall_dist(x_, y_) < 60 or dist(x_, y_, *LAB) < 520 or office_dist(x_, y_) < 160:
                continue
            if any(dist(x_, y_, d_["x"], d_["y"]) < 140 for d_ in defenses) or any(dist(x_, y_, *q["c"]) < WATCH_R + 70 for q in plateaus):
                continue
            if cliff_dist(x_, y_) < 80 or min(dist(x_, y_, *q_) for q_ in stairs_pts) < 170:
                continue
            defenses.append({"k": k, "x": round(x_), "y": round(y_), "need": need})
            return

    for g in gates:
        n0 = len(defenses)
        for side in (-1, 1):
            # une tourelle par porte au départ (la première qui trouve sa place) ; la seconde s'achète à la boutique
            place_def("turret", g["x"], g["y"], [(-85, side * 165), (-95, side * 215), (-120, side * 140), (-110, side * 270), (-150, side * 330), (-200, side * 180), (-240, side * 120)], None if len(defenses) == n0 else "dmore")
        if not g.get("outer"):  # anti-aérien et mortier : débloqués à la boutique
            place_def("aa", g["x"], g["y"], [(-300, -190), (-330, -260), (-280, -330), (-420, -200), (-300, 190), (-420, 260), (-480, -100), (-520, -300), (-480, 100), (-600, 0)], "daa")
            place_def("mortar", g["x"], g["y"], [(-300, 190), (-330, 260), (-280, 330), (-420, 200), (-300, -190), (-420, -260), (-480, 100), (-520, 300), (-480, -100), (-600, 0), (-650, 200)], "dmortar")

    for g in gates:
        if g.get("outer"):
            for side in (-1, 1):
                place_watch(g["x"], g["y"], [(-150, side * 270), (-170, side * 380), (-220, side * 220), (-160, side * 520)])
        else:
            for side in (-1, 1):
                place_watch(g["x"], g["y"], [(-150, side * 250), (-170, side * 360), (-230, side * 200), (-330, side * 290), (-150, side * 200), (-300, side * 420), (-150, side * 470)])
    # extrémités nord et sud de la muraille intérieure
    for ty in (H * 0.13, H * 0.87):
        wpt = min((w for w in wall if w[0] < WALL_X + 600), key=lambda w: abs(w[1] - ty))
        place_watch(wpt[0], wpt[1], [(-150, 0), (-170, 120), (-170, -120), (-260, 0)])
    # tours de guet sur la falaise, derrière le mur, au-dessus du couloir
    for side_, n_t in ((-1, CLIFF_TOWERS), (1, CLIFF_TOWERS - 1)):
        for k in range(n_t):
            x_ = PX0 + 260 + (PX1 - PX0 - 480) * (k + (0.5 if side_ > 0 else 0)) / max(1, CLIFF_TOWERS - 1)
            if abs(x_ - XB) < 230:
                x_ = XB - 230 if x_ < XB else XB + 230
            if not PX0 + 200 < x_ < PX1 - 120:
                continue
            y_ = rim_n(x_) - 40 - WALL_HALF - WATCH_R - 40 if side_ < 0 else rim_s(x_) + 40 + WALL_HALF + WATCH_R + 40
            plateaus.append(watch(x_, y_))
    guards = [q["c"] for q in plateaus]
    # balcons du labo (même mécanique que les tours de guet, sans garde)
    for (ya, yb) in BALCONIES:
        x1_ = LAB_RECT[2]
        poly = [(x1_, yb), (x1_, (ya + yb) // 2), (x1_, ya), (x1_ + BALC_W, ya), (x1_ + BALC_W, yb)]
        plateaus.append({"c": (x1_ + BALC_W // 2, (ya + yb) // 2), "r": 100, "poly": poly, "ramp": 0, "kind": "watch", "balcony": True})
    # une rangée de murets de sacs de sable devant chaque porte, côté extérieur : partent des deux bords de la route,
    # perpendiculaires à elle, pour s'abriter derrière des crachats qui arrivent par la route
    sandbags = []

    def sb_ok(x, y):
        return (60 < y < H - 60 and wall_dist(x, y) > 70 and def_dist(x, y) > 80 and dist(x, y, *LAB) > 560
                and office_dist(x, y) > 120 and river_dist(x, y) > RIVER_HALF + 40
                and all(dist(x, y, *q["c"]) > q["r"] + 40 for q in plateaus) and path_dist(x, y) > 96
                and cliff_dist(x, y) > 40 and ridge_dist(x, y) > RIDGE_HALF + 30)
    for gi, g in enumerate(gates):
        line = trunk if g.get("outer") else branches[gi]
        k0 = min(range(len(line)), key=lambda i: dist(*line[i], g["x"], g["y"]))
        acc, nxt = 0.0, 240
        stp = 1 if line[max(0, k0 - 3)][0] < line[min(len(line) - 1, k0 + 3)][0] else -1  # sens vers l'est (l'extérieur)
        i = k0
        while 0 <= i + stp < len(line):
            (ax, ay), (bx, by) = line[i], line[i + stp]
            i += stp
            acc += dist(ax, ay, bx, by)
            if acc > 820:
                break
            if acc < nxt:
                continue
            nxt += 160
            sl = dist(ax, ay, bx, by) or 1
            tx, ty = (ax - bx) / sl, (ay - by) / sl  # direction vers la porte (le labo)
            nx, ny = -ty, tx
            row = []
            for side in (-1, 1):
                cx_, cy_ = ax + nx * side * 118, ay + ny * side * 118
                ex_, ey_ = cx_ + nx * side * 95, cy_ + ny * side * 95  # perpendiculaire à la route
                if sb_ok(cx_, cy_) and sb_ok(ex_, ey_) and sb_ok((cx_ + ex_) / 2, (cy_ + ey_) / 2):
                    row.append((round(cx_), round(cy_), round(ex_), round(ey_)))
            if row:  # une seule rangée par porte : la première position où au moins un muret tient
                sandbags += row
                break
    tries = 0
    while len(plateaus) < 26 and tries < 3000:
        tries += 1
        r = rnd.uniform(150, 240)
        px, py = rnd.uniform(1150, SHORE_X - 450), rnd.uniform(r + 80, H - r - 80)
        if dist(px, py, *LAB) < 650 + r or office_dist(px, py) < 160 + r or near_path(px, py, r + 140) or wall_dist(px, py) < r + 110 or ridge_dist(px, py) < r + 140 or river_dist(px, py) < r + 150:
            continue
        if any(dist(px, py, *t) < r + 170 for t in towers) or any(dist(px, py, q["c"][0], q["c"][1]) < r + q["r"] + 140 for q in plateaus):
            continue
        if cliff_dist(px, py) < r + 160:
            continue
        n = 12
        ph = rnd.uniform(0, 6.28)
        poly = []
        for k in range(n):
            a = k / n * 2 * math.pi
            rr = r * (1 + 0.13 * math.sin(a * 2 + ph) + 0.07 * math.sin(a * 3 + ph * 2) + rnd.uniform(-0.04, 0.04))
            poly.append((round(px + math.cos(a) * rr), round(py + math.sin(a) * rr * 0.8)))
        best, bd = 0, -1
        for k in range(n):
            mx, my = (poly[k][0] + poly[(k + 1) % n][0]) / 2, (poly[k][1] + poly[(k + 1) % n][1]) / 2
            d = path_dist(mx, my) + (60 if my > py else 0)  # rampes plutot vers le bas (visibles)
            if d > bd:
                best, bd = k, d
        plateaus.append({"c": (round(px), round(py)), "r": round(r), "poly": poly, "ramp": best})
    # decor : bosquets, prairies, plage, eau, mobilier de la cour
    deco = []

    def free(px, py, path_m=170, allow_top=False):
        if dist(px, py, *LAB) < 720 or office_dist(px, py) < 180 or dist(px, py, *SHOP_C) < 430 or dist(px, py, armory["x"], armory["y"]) < ARMORY_R + 150 or near_path(px, py, path_m) or wall_dist(px, py) < 110 or ridge_dist(px, py) < 100 or river_dist(px, py) < RIVER_HALF + 45:
            return False
        if any(dist(px, py, *t) < 170 for t in towers):
            return False
        if OUTER_X - 100 < px < PX1 + 150 and abs(py - y_corr) < CLIFF_EDGE + camp + 40:
            return False  # couloir dégagé entre la falaise et l'arête
        cd_ = cliff_dist(px, py)
        if -90 < cd_ < 120 or min(dist(px, py, *q_) for q_ in stairs_pts) < 200 or (cd_ < 0 and not allow_top):  # ni sur le rebord ni dans l'escalier
            return False
        for q in plateaus:
            d = dist(px, py, *q["c"])
            if d < q["r"] * 0.5:
                if not allow_top:
                    return False
            elif d < q["r"] * 1.35 + 60:
                return False
        return True

    def add(k, px, py, smin=0.8, smax=1.2):
        deco.append((k, round(px), round(py), round(rnd.uniform(smin, smax), 2)))

    land_x1 = SHORE_X - 520
    # biomes : une zone entre chaque crête (prairie -> forêt -> marais -> rocailles -> lande -> dunes)
    bx = [0] + [r["x"] for r in ridges] + [SHORE_X + 400]
    biomes = [{"x0": bx[i], "x1": bx[i + 1], "k": BIOMES[min(i, len(BIOMES) - 1)]} for i in range(len(bx) - 1)]

    def biome_at(px):
        for b in biomes:
            if px < b["x1"]:
                return b["k"]
        return biomes[-1]["k"]

    # bosquets (densité et contenu selon le biome)
    for _ in range(190):
        cx, cy_ = rnd.uniform(200, land_x1 - 100), rnd.uniform(100, H - 100)
        bk = biome_at(cx)
        kinds = BIOME_CLUSTER[bk]
        if not kinds or (bk not in ("foret",) and rnd.random() < 0.45):
            continue
        n = rnd.randint(8, 16) if bk == "foret" else rnd.randint(4, 9)
        for _k in range(n):
            a, r = rnd.uniform(0, 6.28), rnd.uniform(0, 280)
            px, py = cx + math.cos(a) * r, cy_ + math.sin(a) * r * 0.8
            if 0 < px < land_x1 and 0 < py < H and free(px, py, allow_top=True):
                add(rnd.choice(kinds), px, py)
    # tapis végétaux (fleurs, roseaux, herbes sèches...)
    for _ in range(80):
        cx, cy_ = rnd.uniform(200, land_x1 - 100), rnd.uniform(100, H - 100)
        kinds = BIOME_FIELD[biome_at(cx)]
        for _k in range(rnd.randint(4, 9)):
            px, py = cx + rnd.uniform(-200, 200), cy_ + rnd.uniform(-150, 150)
            if 0 < px < land_x1 and 0 < py < H and free(px, py, 120, allow_top=True):
                add(rnd.choice(kinds), px, py)
    # éléments isolés
    tries = 0
    while len(deco) < 2600 and tries < 28000:
        tries += 1
        px, py = rnd.uniform(0, land_x1), rnd.uniform(0, H)
        if free(px, py):
            add(rnd.choice(BIOME_SINGLE[biome_at(px)]), px, py)
    # plage
    for _ in range(150):
        px, py = rnd.uniform(SHORE_X - 480, SHORE_X - 40), rnd.uniform(40, H - 40)
        if not near_path(px, py, 150):
            add(rnd.choice(["deco_coral", "deco_coral", "deco_driftwood", "deco_pebbles", "deco_reeds", "deco_rock"]), px, py)
    # nénuphars dans l'eau peu profonde
    boss_y = trunk[-1][1]
    for _ in range(85):
        px, py = rnd.uniform(SHORE_X + 120, W - 1100), rnd.uniform(60, H - 60)
        if abs(py - boss_y) > 350 or px < W - 1800:
            add("deco_lilypad", px, py)
    # berges : roseaux le long des cours d'eau, nénuphars dans les étangs
    for rv in rivers:
        ps, wl = rv["pts"], rv["w"]
        for i in range(1, len(ps) - 1):
            (ax, ay), (bx, by) = ps[i - 1], ps[i + 1]
            l_ = dist(ax, ay, bx, by) or 1
            nx, ny = -(by - ay) / l_, (bx - ax) / l_
            for side in (-1, 1):
                r_ = rnd.random()
                kind, off, smin, smax = (("deco_reeds", 20, 0.6, 0.9) if r_ < 0.22 else ("deco_pebbles", 14, 0.6, 1.0) if r_ < 0.34
                                         else ("deco_rock", 26, 0.4, 0.6) if r_ < 0.38 else ("deco_fern", 26, 0.6, 0.8) if r_ < 0.43 else (None, 0, 0, 0))
                if not kind:
                    continue
                px, py = ps[i][0] + nx * side * (wl[i] + off), ps[i][1] + ny * side * (wl[i] + off)
                if not near_path(px, py, BRIDGE_W + 80) and 0 < py < H:
                    add(kind, px, py, smin, smax)
        # source : amas de rochers d'où jaillit l'eau ; gouffre : quelques fougères et roseaux autour
        sx_, sy_ = rv["src"]
        deco.append(("deco_spring", round(sx_), round(sy_ + 22), round(rnd.uniform(0.95, 1.1), 2)))
        cx_, cy2, pr = rv["hole"]
        for _ in range(4):
            a_ = rnd.uniform(0, 6.28)
            px, py = cx_ + math.cos(a_) * (pr + 28), cy2 + math.sin(a_) * (pr + 28) * 0.85
            if not near_path(px, py, 140):
                add(rnd.choice(("deco_fern", "deco_reeds")), px, py, 0.6, 0.85)
    # cour du labo : bancs, lampadaires, jardinières
    x0, y0, x1, y1 = LAB_RECT
    court = [("deco_lamp", x1 + 60, y1 + 70), ("deco_lamp", x0 - 60, y1 + 70), ("deco_lamp", x0 - 60, y0 - 30), ("deco_lamp", x1 + 60, y0 - 30),
             ("deco_bench", (x0 + x1) / 2 - 190, y1 + 150), ("deco_bench", (x0 + x1) / 2 + 190, y1 + 150),
             ("deco_planter", x0 - 120, y0 + 40), ("deco_planter", x0 + 80, y0 - 70), ("deco_planter", x1 - 80, y0 - 70),
             ("deco_planter", (x0 + x1) / 2 - 130, y1 + 230), ("deco_planter", (x0 + x1) / 2 + 130, y1 + 230)]
    for k, px, py in court:
        if not near_path(px, py, 70):
            deco.append((k, round(px), round(py), 1.0))
    # gros rochers posés le long des crêtes (décor, sans collision : la crête bloque déjà)
    ridge_rocks = []
    for q in ridge_pts:
        if rnd.random() < 0.55 and 0 < q[1] < H:
            ridge_rocks.append(("deco_rock", round(q[0] + rnd.uniform(-25, 25)), round(q[1] + rnd.uniform(-15, 15)), round(rnd.uniform(1.2, 1.8), 2)))
    # blocs isolés qui cassent les lignes droites dans les champs
    for _ in range(200):
        px, py = rnd.uniform(MERGE_X + 100, SHORE_X - 600), rnd.uniform(80, H - 80)
        if free(px, py, 200):
            deco.append(("deco_rock", round(px), round(py), round(rnd.uniform(1.3, 1.9), 2)))
    obstacles = []
    for (k, px, py, sc) in deco:
        r = OBSTACLE_R.get(k)
        if r:
            obstacles.append((px, py, round(r * sc)))
    for (tx, ty) in towers:
        obstacles.append((tx, ty, 58))
    obstacles.append((armory["x"], armory["y"] - 10, ARMORY_R))
    sandbags = [sb for sb in sandbags if all(dist(x_, y_, *q["c"]) > q["r"] + 40 for q in plateaus for (x_, y_) in ((sb[0], sb[1]), (sb[2], sb[3])))]
    plateaus += cliffs  # les falaises sont ajoutées en dernier : les tests ci-dessus utilisent leur contour (cliff_dist)
    for (ax, ay, bx, by) in sandbags:
        n_ = max(1, round(dist(ax, ay, bx, by) / 26))
        for k in range(n_ + 1):
            obstacles.append((round(ax + (bx - ax) * k / n_), round(ay + (by - ay) * k / n_), SANDBAG_R))
    for rv in rivers:
        cx_, cy2, pr = rv["hole"]
        obstacles.append((cx_, cy2, pr - 18))
    deco += ridge_rocks
    # variations du sol (taches d'herbe, terre, fleurs)
    blotches = [(round(rnd.uniform(0, SHORE_X)), round(rnd.uniform(0, H)), round(rnd.uniform(60, 220)), rnd.randrange(3)) for _ in range(720)]
    return {"w": W, "h": H, "trunk": trunk, "branches": branches, "gates": gates, "towers": towers, "deco": deco,
            "guards": guards, "wall": wall, "wallSegs": wall_segs, "ridgeSegs": ridge_segs, "ridgeIdx": ridge_idx, "rivers": rivers, "riverSegs": river_segs, "bridges": bridges, "riverHalf": RIVER_HALF, "biomes": biomes, "obstacles": obstacles, "plateaus": plateaus, "blotches": blotches, "charScale": CHAR_SCALE, "larvaScale": LARVA_SCALE,
            "lab": LAB, "labR": LAB_R, "chef": CHEF, "healPos": HEAL_POS, "healR": HEAL_R, "labRect": LAB_RECT, "labDoor": LAB_DOOR, "labSegs": lab_segments(),
            "interior": [(k, x, y, w) for (k, x, y, w, _) in INTERIOR],
            "shopPath": shop_path, "armory": armory, "sandbags": sandbags, "defenses": defenses, "office": {"segs": OFFICE_WALLS, "seat": OFFICE_SEAT, "rect": OFF_RECT, "door": OFF_DOOR,
                                              "desk": OFFICE_DESK}, "balconies": BALCONIES, "labWallSegs": lab_segments()[:LAB_WALL_N], "shopRect": SHOP_RECT, "shopDoor": SHOP_DOOR, "shopSegs": shop_segments(), "vendor": VENDOR, "vendorR": VENDOR_R,
            "shopInterior": [(k, x, y, w) for (k, x, y, w, _) in SHOP_INTERIOR], "shoreX": SHORE_X, "overpass": overpass, "boss": (W - 650, trunk[-1][1]), "seed": seed}


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi:
            inside = not inside
        j = i
    return inside


def bridge_rails(b):
    """garde-corps d'un pont : deux segments fins de part et d'autre du tablier"""
    nx, ny, hl = -b["dy"], b["dx"], b["l"] / 2
    out = []
    for s in (-1, 1):
        cx, cy = b["x"] + nx * b["w"] * s, b["y"] + ny * b["w"] * s
        out.append((round(cx - b["dx"] * hl), round(cy - b["dy"] * hl), round(cx + b["dx"] * hl), round(cy + b["dy"] * hl), 8))
    return out


class Colliders:
    """Segments epais (murailles, falaises) + cercles (piliers), indexes sur une grille."""
    CELL = 160

    def __init__(self, m):
        self.segs = []
        for sg in m["wallSegs"]:
            self.segs.append((*sg, WALL_HALF))
        layer = {}  # indice de segment -> 1 : bloque seulement le sol, 2 : seulement ce qui est en hauteur
        for q in m["plateaus"]:
            poly, n = q["poly"], len(q["poly"])
            for k in range(n):
                if k not in (q["ramp"], (q["ramp"] + 1) % n):
                    if k in q.get("open", ()):
                        layer[len(self.segs)] = 1
                    self.segs.append((*poly[k], *poly[(k + 1) % n], 6))
        ov = m.get("overpass")
        self.overpass = ov["poly"] if ov else None
        if ov:  # garde-corps de la passerelle
            a, b, c, d = ov["poly"]
            for sg in ((*a, *d), (*b, *c)):
                layer[len(self.segs)] = 2
                self.segs.append((*sg, 6))
        for sg in lab_segments():
            self.segs.append((*sg, 12))
        for sg in shop_segments():
            self.segs.append((*sg, 12))
        for sg in m["ridgeSegs"]:
            self.segs.append((*sg, RIDGE_HALF))
        for sg in m.get("riverSegs", ()):
            self.segs.append(tuple(sg))
        for b in m.get("bridges", ()):
            self.segs += bridge_rails(b)
        self.circles = []
        for g in m["gates"]:
            self.circles.append((*g["p1"], PILLAR_R))
            self.circles.append((*g["p2"], PILLAR_R))
        self.circles += [tuple(o) for o in m["obstacles"]]
        self.cgrid = {}
        for c in self.circles:
            for cx in range(int((c[0] - c[2] - 40) // 160), int((c[0] + c[2] + 40) // 160) + 1):
                for cy_ in range(int((c[1] - c[2] - 40) // 160), int((c[1] + c[2] + 40) // 160) + 1):
                    self.cgrid.setdefault((cx, cy_), []).append(c)
        self.grid = {}
        C = self.CELL
        for i, (ax, ay, bx, by, h) in enumerate(self.segs):
            for cx in range(int((min(ax, bx) - 60) // C), int((max(ax, bx) + 60) // C) + 1):
                for cy_ in range(int((min(ay, by) - 60) // C), int((max(ay, by) + 60) // C) + 1):
                    self.grid.setdefault((cx, cy_), []).append(i)
        self.plateaus = m["plateaus"]

        self.bbs = [(min(ax, bx) - h, min(ay, by) - h, max(ax, bx) + h, max(ay, by) + h) for (ax, ay, bx, by, h) in self.segs]
        self.layer = [layer.get(i, 0) for i in range(len(self.segs))]

    def add_circle(self, c):
        """obstacle circulaire ajouté en cours de partie (défense achetée à la boutique)"""
        self.circles.append(c)
        for cx in range(int((c[0] - c[2] - 40) // 160), int((c[0] + c[2] + 40) // 160) + 1):
            for cy_ in range(int((c[1] - c[2] - 40) // 160), int((c[1] + c[2] + 40) // 160) + 1):
                self.cgrid.setdefault((cx, cy_), []).append(c)

    def on_overpass(self, x, y):
        return bool(self.overpass) and point_in_poly(x, y, self.overpass)

    def high_after(self, x, y, was_high):
        """en hauteur : sur un plateau, ou sur la passerelle si on y est arrivé par le haut (sinon on passe dessous)"""
        return self.high(x, y) or (was_high and self.on_overpass(x, y))

    def high_level(self, x, y):
        """nombre de hauteurs cumulées : 1 sur une falaise ou une tour, 2 sur une tour posée sur une falaise"""
        return sum(1 for q in self.plateaus if abs(x - q["c"][0]) < q["r"] * 1.3 and abs(y - q["c"][1]) < q["r"] * 1.3
                   and point_in_poly(x, y, q["poly"]))

    def high(self, x, y):
        for q in self.plateaus:
            if abs(x - q["c"][0]) < q["r"] * 1.3 and abs(y - q["c"][1]) < q["r"] * 1.3 and point_in_poly(x, y, q["poly"]):
                return True
        return False

    def push(self, x, y, r, extra=(), high=False):
        """repousse un cercle hors des segments épais et des cercles ; rejet rapide par boîte englobante.
        high : l'entité est en hauteur (falaise, passerelle) ; certains segments ne concernent qu'un des deux niveaux."""
        segs, bbs, lay = self.segs, self.bbs, self.layer
        skip = 1 if high else 2
        for it in range(2):
            x0_, y0_ = x, y
            for i in self.grid.get((int(x // self.CELL), int(y // self.CELL)), ()):
                bx0, by0, bx1, by1 = bbs[i]
                if x < bx0 - r or x > bx1 + r or y < by0 - r or y > by1 + r or lay[i] == skip:
                    continue
                ax, ay, bx, by, h = segs[i]
                x, y = push_seg(x, y, r + h, ax, ay, bx, by)
            for (ax, ay, bx, by, h) in extra:
                m = r + h
                if (x < ax - m and x < bx - m) or (x > ax + m and x > bx + m) or (y < ay - m and y < by - m) or (y > ay + m and y > by + m):
                    continue
                x, y = push_seg(x, y, m, ax, ay, bx, by)
            for (cx, cy_, cr) in self.cgrid.get((int(x // 160), int(y // 160)), ()):
                m = cr + r
                if abs(x - cx) >= m or abs(y - cy_) >= m:
                    continue
                d = math.hypot(x - cx, y - cy_)
                if 0 < d < m:
                    x, y = cx + (x - cx) / d * m, cy_ + (y - cy_) / d * m
            if it == 0 and x == x0_ and y == y0_:
                break  # rien n'a bougé : inutile de refaire une passe
        return x, y


class NavGrid:
    """grille de navigation (cases de 30 px) calculée à partir des collisions : sert aux mercenaires pour contourner les obstacles"""
    C = 30

    def __init__(self, col):
        C = self.C
        self.nx, self.ny = W // C + 1, H // C + 1
        r = PLAYER_R - 3
        blk = bytearray(self.nx * self.ny)
        for j in range(self.ny):
            y = j * C + C / 2
            for i in range(self.nx):
                x = i * C + C / 2
                qx, qy = col.push(x, y, r)
                if abs(qx - x) + abs(qy - y) > 0.5:
                    blk[j * self.nx + i] = 1
        self.blk = blk

    def free(self, i, j):
        return 0 <= i < self.nx and 0 <= j < self.ny and not self.blk[j * self.nx + i]

    def block_circle(self, x, y, r):
        """obstacle rond ajouté en cours de partie (défense achetée) : ses cases deviennent infranchissables"""
        C, R = self.C, r + PLAYER_R - 3
        for j in range(int((y - R) // C), int((y + R) // C) + 1):
            for i in range(int((x - R) // C), int((x + R) // C) + 1):
                if 0 <= i < self.nx and 0 <= j < self.ny and math.hypot(i * C + C / 2 - x, j * C + C / 2 - y) < R:
                    self.blk[j * self.nx + i] = 1

    def flow(self, x, y, rad=20):
        """champ de distances (en pas de case) vers le point (x, y), dans une fenêtre de rad cases autour.
        Renvoie (i0, j0, côté, tableau) ; -1 = case inaccessible ou hors fenêtre."""
        C, nx, ny, blk = self.C, self.nx, self.ny, self.blk
        g = self.nearest_free(int(x // C), int(y // C), 3)
        if not g:
            return None
        S_ = 2 * rad + 1
        i0, j0 = g[0] - rad, g[1] - rad
        free = bytearray(S_ * S_)  # cases libres de la fenêtre
        for b in range(S_):
            j = j0 + b
            if 0 <= j < ny:
                for a in range(S_):
                    i = i0 + a
                    if 0 <= i < nx and not blk[j * nx + i]:
                        free[b * S_ + a] = 1
        dist_ = [-1] * (S_ * S_)
        start = rad * S_ + rad
        dist_[start] = 0
        q = [start]
        k = 0
        steps = (1, -1, S_, -S_, S_ + 1, S_ - 1, -S_ + 1, -S_ - 1)
        while k < len(q):
            c = q[k]
            k += 1
            a, b = c % S_, c // S_
            d = dist_[c] + 1
            for st in steps:
                n_ = c + st
                if n_ < 0 or n_ >= S_ * S_ or dist_[n_] != -1 or not free[n_]:
                    continue
                na = n_ % S_
                if abs(na - a) > 1:  # débordement de ligne
                    continue
                if st not in (1, -1, S_, -S_) and not (free[c + (na - a)] and free[c + (st - (na - a))]):
                    continue  # pas de coin coupé
                dist_[n_] = d
                q.append(n_)
        return (i0, j0, S_, dist_)

    def descend(self, field, x, y):
        """prochaine case (centre) qui rapproche de la cible d'un champ de flux, ou None hors du champ"""
        if not field:
            return None
        i0, j0, S_, dist_ = field
        C = self.C
        a, b = int(x // C) - i0, int(y // C) - j0
        if not (0 <= a < S_ and 0 <= b < S_):
            return None
        cur = dist_[b * S_ + a]
        best, bd = None, cur if cur >= 0 else 1e9
        for da, db in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            na, nb = a + da, b + db
            if 0 <= na < S_ and 0 <= nb < S_:
                d = dist_[nb * S_ + na]
                if 0 <= d < bd:
                    best, bd = (na, nb), d
        if best is None:
            return None
        return (best[0] + i0) * C + C / 2, (best[1] + j0) * C + C / 2

    def free_at(self, x, y):
        return self.free(int(x // self.C), int(y // self.C))

    def los(self, x0, y0, x1, y1):
        d = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(d / 14))
        C, nx, blk = self.C, self.nx, self.blk
        for k in range(1, n + 1):
            x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
            i, j = int(x // C), int(y // C)
            if not (0 <= i < nx and 0 <= j < self.ny) or blk[j * nx + i]:
                return False
        return True

    def nearest_free(self, i, j, rad=5):
        if self.free(i, j):
            return i, j
        for rr in range(1, rad + 1):
            for di in range(-rr, rr + 1):
                for dj in (-rr, rr):
                    if self.free(i + di, j + dj):
                        return i + di, j + dj
                    if self.free(i + dj, j + di):
                        return i + dj, j + di
        return None

    def path(self, x0, y0, x1, y1, max_exp=9000):
        """A* sur la grille ; si le but est inaccessible, chemin vers la case la plus proche atteinte"""
        C, nx = self.C, self.nx
        s = self.nearest_free(int(x0 // C), int(y0 // C), 2)
        g = self.nearest_free(int(x1 // C), int(y1 // C))
        if not s or not g:
            return []
        si, gi = s[1] * nx + s[0], g[1] * nx + g[0]
        gx_, gy_ = g
        blk, ny = self.blk, self.ny
        hyp, push, pop = math.hypot, heapq.heappush, heapq.heappop
        HW = 1.6  # A* pondéré : explore bien moins de cases, chemin à peine plus long (lissé ensuite par la ligne de vue)
        openq = [(HW * hyp(s[0] - gx_, s[1] - gy_), 0.0, si)]
        came, cost = {si: -1}, {si: 0.0}
        best, bh, exp = si, openq[0][0], 0
        D = 1.414
        while openq and exp < max_exp:
            _, c, k = pop(openq)
            if k == gi:
                best = k
                break
            if c > cost[k]:
                continue
            exp += 1
            i, j = k % nx, k // nx
            hk = hyp(i - gx_, j - gy_)
            if hk < bh:
                best, bh = k, hk
            # voisins libres (grille en octets, sans appel de fonction) ; diagonale seulement si les deux côtés sont libres
            fE = i + 1 < nx and not blk[k + 1]
            fW = i > 0 and not blk[k - 1]
            fS = j + 1 < ny and not blk[k + nx]
            fN = j > 0 and not blk[k - nx]
            for ok_, nk, ni, nj, w in ((fE, k + 1, i + 1, j, 1.0), (fW, k - 1, i - 1, j, 1.0), (fS, k + nx, i, j + 1, 1.0), (fN, k - nx, i, j - 1, 1.0),
                                       (fE and fS, k + nx + 1, i + 1, j + 1, D), (fE and fN, k - nx + 1, i + 1, j - 1, D),
                                       (fW and fS, k + nx - 1, i - 1, j + 1, D), (fW and fN, k - nx - 1, i - 1, j - 1, D)):
                if not ok_ or blk[nk]:
                    continue
                ncost = c + w
                if ncost < cost.get(nk, 1e18):
                    cost[nk], came[nk] = ncost, k
                    push(openq, (ncost + HW * hyp(ni - gx_, nj - gy_), ncost, nk))
        out = []
        k = best
        while k != -1:
            out.append(((k % nx) * C + C / 2, (k // nx) * C + C / 2))
            k = came[k]
        out.reverse()
        return out[1:] if len(out) > 1 else out


def seg_cross(ax, ay, bx, by, cx, cy, dx, dy):
    """les segments AB et CD se croisent-ils ?"""
    def o(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)
    d1, d2 = o(cx, cy, dx, dy, ax, ay), o(cx, cy, dx, dy, bx, by)
    d3, d4 = o(ax, ay, bx, by, cx, cy), o(ax, ay, bx, by, dx, dy)
    return (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0)


BUILDINGS = [(LAB_RECT, lab_segments()[:LAB_WALL_N]), (OFF_RECT, OFFICE_WALLS), (SHOP_RECT, shop_segments()[:5])]


def push_seg(x, y, m, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0 if l2 == 0 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / l2))
    qx, qy = ax + t * dx, ay + t * dy
    d = math.hypot(x - qx, y - qy)
    if d >= m:
        return x, y
    if d < 1e-6:
        ln = math.sqrt(l2) or 1
        return qx - dy / ln * m, qy + dx / ln * m
    return qx + (x - qx) / d * m, qy + (y - qy) / d * m


# =====================================================================================
#  Entités
# =====================================================================================
class Ent:
    _id = 0

    def __init__(self):
        Ent._id += 1
        self.id = Ent._id


class Player(Ent):
    def __init__(self, name, cls):
        super().__init__()
        self.name, self.cls = name[:16] or "Anonyme", cls
        self.lvl, self.xp, self.points = 1, 0, 0
        self.talents = {"l0": 1}  # clic gauche acquis d'emblée
        self.pick = {}  # emplacement -> "a" (sort d'origine) ou "b" (alternative) quand on possède les deux
        self.smul = 1.0  # bonus d'efficacité du sort en cours (améliorations du clic gauche / droit)
        self.x, self.y = LAB_SPAWN[0] + random.uniform(-60, 60), LAB_SPAWN[1] + random.uniform(-30, 30)
        self.aim = 0.0
        self.mx, self.my = self.x + 100, self.y
        self.keys = 0
        self.lmb = self.rmb = False
        self.cd = [0.0] * 5
        self.state = "alive"  # alive | down | dead
        self.admin = False  # premier joueur connecté depuis le PC du serveur
        self.ch = {"xp": False, "money": False, "god": False, "hide": False, "fog": False, "fly": False, "spd": 1}  # cheats (admin)
        self.token = secrets.token_hex(12)  # reconnexion après un rafraîchissement de la page
        self.disc_t = None  # instant de la déconnexion (None = connecté)
        self.down_until = 0
        self.respawn_at = 0
        self.revive = 0.0
        self.inv_until = 0  # invincible (relevé depuis peu)
        self.shield_hp = 0
        self.shield_until = 0
        self.dr_until = 0  # bouclier du tank
        self.burst_until = 0
        self.dash = None  # (vx, vy, until, dmg)
        self.hit_set = set()
        self.at_chef = False
        self.kills = 0
        self.dmg_done = 0
        self.heal_done = 0
        self.downs = 0
        self.hp = self.max_hp()
        self.last_hit = 0
        self.high = False
        self.inside = True
        self.down_t0 = 0
        # nouvelles classes
        self.pressure = 0.0      # Bioréacteur
        self.vat_until = 0       # bouclier de cuve
        self.angel_until = 0     # Ange gardien (Biomédic) : ne peut pas tomber à terre
        self.incend_until = 0    # Balles incendiaires (Gunner)
        self.fan_until = 0       # Tir en éventail (Gunner)
        self.toxic_until = 0     # Traînée toxique (Biomédic) : intouchable, ne peut que se déplacer
        self.toxic_drop = (0, 0)  # dernier dépôt de poison de la traînée
        self.toxic_k = 0         # dégâts par seconde du poison de la traînée
        self.boom_until = 0      # Munitions explosives (Gunner)
        self.whirl_until = 0     # évolutions : tourbillon (Rempart), embrasement (Pyro), cuve brûlante (Bioréacteur)
        self.blaze_until = 0
        self.scald_until = 0
        self.evo_k = 1.0
        self.mist_cd = 0
        self.anchor_until = 0
        self.core_until = 0
        self.last_fire_t = 0
        self.flame_n = 0
        self.fuel = 100.0        # Pyrotechnicien : réservoir du lance-flammes
        self.fuel_lock = False   # réservoir vidé : on attend qu'il remonte avant de rallumer
        self.overp_until = 0     # Surpression : réservoir infini, faisceau plus grand
        self.iv_target, self.iv_until, self.iv_k = None, 0, 1.0  # Perfusion (Pharmacologue)
        self.storm_until, self.storm_k = 0, 0  # Tempête électromagnétique (Radiologue)
        self.thermal_at = 0      # Charge thermique (Bioréacteur) : onde à l'arrivée
        self.flask = 0           # Alchimiste : 0 rouge, 1 bleu, 2 vert
        self.catalyst = False
        self.magnum_until = 0
        self.product = 0         # Pharmacologue : 0 adrénaline, 1 stéroïde, 2 anesthésiant
        self.mode = 0            # Radiologue : 0 amplification, 1 protection (réduction de dégâts), 2 brouillage
        self.emitters = []
        self.surge_until = 0
        self.surge_down = 0
        # effets reçus (produits du Pharmacologue, émetteurs, étourdissement)
        self.fx_adren = 0
        self.fx_adren_done = True
        self.fx_ster = 0
        self.fx_anest = 0
        self.fx_fatigue = 0
        self.fx_serum = 0
        self.amp_until = 0
        self.amp_mul = 1.0
        self.rdr_until = 0  # réduction de dégâts des émetteurs du Radiologue
        self.rdr_k = 0.0
        self.stun_until = 0
        self.seated = False      # Gérant assis à son bureau (vue stratégique)
        self.queue = []          # file de production
        self.prod_t = 0
        self.rally = None
        self.cpos_t = -1  # dernière position envoyée par le client (déplacement géré côté client)
        self.last_in = 0
        self.tp_seq = 0   # incrémenté quand le serveur impose une position (respawn, fin de dash, tp)
        self.ping_cd = 0

    def t(self, k):
        return self.talents.get(k, 0)

    def st(self, k):
        """rang d'un talent de statistique pour le personnage lui-même (chez le Gérant, ces bonus vont à ses soldats)"""
        return 0 if self.cls == "manager" and k in MANAGER_UNIT_STATS else self.t(k)

    def max_hp(self):
        L = min(self.lvl, LVL_TIER)
        role_hp = 1 + 0.015 * (L - 1) if ROLE.get(self.cls) == "tank" else 1
        return int(CLASSES[self.cls]["hp"] * (1 + 0.08 * (L - 1) + 0.03 * max(0, self.lvl - LVL_TIER)) * (1 + 0.12 * self.st("vit"))
                   * early_mul(self.lvl, 0.75) * role_hp)

    def power(self):
        L = min(self.lvl, LVL_TIER)
        m = (1 + 0.06 * (L - 1) + 0.02 * max(0, self.lvl - LVL_TIER)) * (1 + 0.08 * self.st("pow")) * self.smul
        m *= early_mul(self.lvl, 0.6) * ((1 + 0.01 * (L - 1)) if ROLE.get(self.cls) == "dps" else 1)
        now = GAME.time
        ster = self.fx_ster > now or self.fx_serum > now
        if ster:
            m *= 1.4
        if sum(1 for v in (self.fx_adren, self.fx_ster, self.fx_anest) if v > now) >= 2 or self.fx_serum > now:
            m *= 1.1  # cocktail
        if self.amp_until > now:
            m *= self.amp_mul
        m *= 1 + GAME.field_bonus(self)  # Champ d'adrénaline (Biomédic)
        if self.cls == "bioreactor" and (self.pressure > 70 or self.core_until > now):
            m *= 1.3
        return m

    def heal_power(self):
        return self.power() * (1 + 0.15 * self.t("healp"))

    def speed(self):
        s = CLASSES[self.cls]["spd"] * (1 + 0.05 * self.st("spd"))
        now = GAME.time
        if self.fx_adren > now or self.fx_serum > now:
            s *= 1.35
        elif self.fx_fatigue > now:
            s *= 0.8
        if self.fx_anest > now and self.fx_serum <= now:
            s *= 0.75
        if self.toxic_until > now:  # Traînée toxique : la maîtrise donne de la vitesse
            s *= 1 + 0.15 * self.t("b1m")
        if self.x > SHORE_X:
            s *= 0.75
        return s * self.ch["spd"]

    def targetable(self):  # visible pour les ennemis
        return self.ok() and not self.ch["hide"]

    def cdm(self):
        return 1 - 0.08 * self.t("cdr")

    def evo(self, side):  # évolution du clic gauche ("L") ou droit ("R") : 0 si absente, sinon multiplicateur (+15 % par rang)
        r = self.t("evo" + side)
        return 1 + 0.15 * (r - 1) if r else 0

    def apm(self, i):  # multiplicateur d'efficacité d'une capacité (sort choisi) : améliorations « + » et maîtrise
        k = 'b' if self.alt_on(i) else 'a'
        return 1 + 0.25 * self.t(f"{k}{i}p") + 0.15 * self.t(f"{k}{i}m")

    def alt_on(self, i):
        """l'emplacement i (1..3) utilise-t-il le second sort ? (choix exclusif dans l'arbre)"""
        return self.t(f"b{i}") > 0

    def has_slot(self, i):
        return self.t(f"a{i}") > 0 or self.t(f"b{i}") > 0

    def slot_cd(self, i):
        """recharge de base d'un emplacement (0 = clic gauche, 1 = clic droit, 2..4 = capacités)"""
        if i >= 2:
            k = 'b' if self.alt_on(i - 1) else 'a'
            base = ALT_SKILLS[self.cls][i - 2][3] if k == 'b' else COOLDOWNS[self.cls][i]
            return base * (1 - 0.08 * self.t(f"{k}{i - 1}m"))  # maîtrise
        if i == 1:
            if self.t("r1"):  # second sort de clic droit
                return ALT_RMB[self.cls][3] * (1 - 0.06 * self.t("r1p")) * (1 - 0.05 * self.t("r1m"))
            return COOLDOWNS[self.cls][1] * (1 - 0.06 * self.t("r0p")) * (1 - 0.05 * self.t("r0m"))
        return COOLDOWNS[self.cls][i]

    def armor(self):
        a = CLASSES[self.cls]["armor"] + 0.06 * self.t("armor")
        if ROLE.get(self.cls) == "tank":
            a += 0.004 * (min(self.lvl, LVL_TIER) - 1)
        return min(0.7, a)

    def ok(self):
        return self.state == "alive"

    def frozen(self):
        """étourdi (overdose, surchauffe) ou assis au bureau : ne peut ni bouger ni attaquer"""
        return self.stun_until > GAME.time or self.seated

    def rooted(self):
        return self.anchor_until > GAME.time or self.stun_until > GAME.time or self.seated

    def special(self):
        c = self.cls
        if c == "bioreactor":
            return round(self.pressure)
        if c == "pyro":
            return round(self.fuel) + (1000 if self.fuel_lock else 0)
        if c == "alchemist":
            return self.flask
        if c == "pharma":
            return self.product
        if c == "radio":
            return self.mode
        return 0


class Larva(Ent):
    def __init__(self, kind, L, x, y, route):
        super().__init__()
        s = LARVAE[kind]
        self.kind = kind
        self.max_hp = self.hp = s["hp"] * 2.4 * (1 + 0.14 * (L - 1))
        self.dmg = s["dmg"] * (1 + 0.09 * (L - 1))
        self.spd = s["spd"] * 1.15 * random.uniform(0.9, 1.1) * (1 + 0.015 * (L - 1))
        self.r, self.range, self.rate, self.xp = s["r"] * LARVA_SCALE, s["range"], s["rate"], s["xp"] * (1 + 0.12 * (L - 1))
        self.tp = s["tp"]
        self.x, self.y = x, y
        self.route = route
        self.wp = 0
        self.a = math.pi
        self.atk_cd = random.uniform(0, 1)
        self.slow_until = 0
        self.slow_f = 1
        self.poison_until, self.poison_dps, self.poison_owner = 0, 0, None
        self.elite = 0  # 1 = Élite, 2 = Élite 2
        self.poison_acc, self.poison_tick = 0, 0  # dégâts de poison cumulés depuis le dernier chiffre affiché
        self.sick_until, self.sick_by = 0, None  # Épidémie
        self.flare_until = 0  # sous une fusée éclairante : +25 % de dégâts de feu
        self.odose_until, self.odose_by = 0, None  # Surdose ciblée (Pharmacologue)
        self.virus_by = None  # Virus mutagène (Généticien)
        self.frozen_until = 0
        self.taunt = None
        self.taunt_until = 0
        self.target = None
        self.last_attacker = None
        self.ally_until = 0     # convertie par le Généticien
        self.ally_owner = None
        self.reprog_until = 0   # piquée par la seringue du Généticien : convertie si elle meurt avant
        self.reprog_owner = None
        self.vuln_until = 0     # marquée / acide : dégâts reçus augmentés
        self.vuln_mul = 1.0


class Proj(Ent):
    def __init__(self, x, y, a, spd, life, dmg, team, kind, owner=None, r=8, pierce=0, heal=0, slow=0):
        super().__init__()
        self.x, self.y = x, y
        self.vx, self.vy = math.cos(a) * spd, math.sin(a) * spd
        self.life = life
        self.dmg, self.team, self.kind, self.owner, self.r = dmg, team, kind, owner, r
        self.pierce, self.heal, self.slow = pierce, heal, slow
        self.hit = set()
        self.buff = None     # fléchettes du Pharmacologue (0/1/2, "antidote", "serum")
        self.conv = False    # seringue du Généticien
        self.mark = False    # marqueur génétique
        self.evo = None      # effet d'évolution ("weak", "cmd", "spread", "disperse")
        self.spread = 0
        self.chain = 0       # ricochets restants (Sérum ricochet)


# =====================================================================================
#  Partie
# =====================================================================================
class LGrid:
    """grille spatiale des larves, construite une fois par pas après leur déplacement et partagée par tous
    les systèmes (projectiles, défenses, tourelles, mercenaires, soldats, mines, couverture)"""
    CELL = 100

    def __init__(self, larvae=()):
        self.cells = {}
        C = self.CELL
        for l in larvae:
            self.cells.setdefault((int(l.x // C), int(l.y // C)), []).append(l)

    def near(self, x, y, r):
        """larves des cases qui touchent le carré de demi-côté r autour de (x, y) (à filtrer par distance)"""
        C, cells = self.CELL, self.cells
        for ix in range(int((x - r) // C), int((x + r) // C) + 1):
            for iy in range(int((y - r) // C), int((y + r) // C) + 1):
                c = cells.get((ix, iy))
                if c:
                    yield from c


class Game:
    def __init__(self):
        self.players = {}  # id -> Player
        self.reset()

    def reset(self):
        self.lg = LGrid()
        self.phase = "lobby"  # lobby | play | win | lose
        self.map = gen_map(random.randint(0, 10 ** 9))
        m = self.map
        globals()["_BASE_CELLS"] = None  # cache de vision stratégique lié à la carte
        self.routes = [list(reversed(m["trunk"])) + b[1:] for b in m["branches"]]
        self.gate_idx = []  # index du waypoint de porte dans chaque route
        for k, r in enumerate(self.routes):
            g = m["gates"][k]
            self.gate_idx.append(min(range(len(r)), key=lambda i: dist(*r[i], g["x"], g["y"])))
        self.col = Colliders(m)
        self.nav = NavGrid(self.col)
        self.lanes = [self.route_lanes(r) for r in self.routes]
        self.flows = {}
        self.build_covers(m)
        self.defenses = [{"k": d["k"], "x": d["x"], "y": d["y"], "need": d.get("need"), "cd": random.uniform(0, 1), "on": False} for d in m.get("defenses", ())]
        self.lab_hp = self.lab_max = 4000
        self.credits = 100
        self.credits_saved = None  # cheat argent infini : solde réel mis de côté
        self.fires, self.barrels, self.charges, self.puddles, self.rzones, self.lures = [], [], [], [], [], []
        self.pulses, self.poisoned, self.epi_queue = [], set(), []
        self.odose_queue, self.virus, self.virus_q = [], [], []  # Surdose ciblée ; virus en incubation (id, échéance, auteur, dégâts)  # Soin de groupe en plusieurs impulsions ; larves empoisonnées
        self.units = {}
        self.armory = {"lvl": 0, "t": 0, "dur": 1}  # niveau du centre d'armement, construction en cours (t = temps restant)
        self.n_allied = 0
        self.tgt_players = None
        self.path_grid = {}
        for pl in [m["trunk"], *m["branches"], m.get("shopPath", [])]:
            for (x_, y_) in pl:
                self.path_grid.setdefault((int(x_ // 100), int(y_ // 100)), []).append((x_, y_))
        self.up = {it["id"]: 0 for it in SHOP_ITEMS}
        self.sync_defenses()
        self.goo = []
        tr = m["trunk"]
        oi = next(i for i, q in enumerate(tr) if q[0] >= OUTER_X + 250)
        r1 = max(oi + 8, (m["ridgeIdx"][0] if m["ridgeIdx"] else oi + 40) - 6)
        self.goo_spots = [tr[oi + round((r1 - oi) * k / 5)] for k in range(6)]
        x0_, y0_, x1_, y1_ = LAB_RECT
        # mercenaires : sortent par la porte sud puis contournent les balcons par l'est avant de rejoindre le chemin
        self.ally_paths = [[HEAL_POS, (LAB[0], y1_ - 70), (LAB[0], y1_ + 110), (x1_ + BALC_W + 90, y1_ + 120)]
                           + [q for q in reversed(b) if q[0] > x1_ + BALC_W + 60] + tr[1:] for b in m["branches"]]
        self.ally_caps = [max(i for i, q in enumerate(ap) if q[0] < OUTER_X + 900) for ap in self.ally_paths]
        self.gates = [{"x": g["x"], "y": g["y"], "p1": g["p1"], "p2": g["p2"], "hp": 2400 if g.get("outer") else 1500, "max": 2400 if g.get("outer") else 1500,
                       "open": 0.0, "want": False} for g in m["gates"]]
        og = self.gates[3]
        self.outer_idx = min(range(len(self.routes[0])), key=lambda i: dist(*self.routes[0][i], og["x"], og["y"]))
        self.guard_respawn = []
        for (x, y) in m["guards"]:
            self.add_guard(x, y)
        self.towers = [{"x": t[0], "y": t[1], "hp": 1300 * (1 + 0.28 * i), "max": 1300 * (1 + 0.28 * i), "cd": 0, "i": i} for i, t in enumerate(m["towers"])]
        bx, by = m["boss"]
        self.boss = {"x": bx, "y": by, "hp": 45000, "max": 45000, "cd": 4, "pattern": 0, "awake": False}
        self.larvae = {}
        self.projs = {}
        self.lobs = []  # {x,y,t,dmg,r,team,owner,kind}
        self.turrets = {}
        self.mines = {}
        self.zones = {}
        self.walls = {}
        self.events = []
        self.threat_lvl = 1
        self.threat_pts = 0.0
        self.spawn_cd = 3
        self.time = 0
        self.t0 = 0
        self.lab_alert = 0
        self.gate_alert = [0, 0, 0, 0]
        self.stats = {}
        self.players = {k: v for k, v in self.players.items() if not getattr(v, "ai", False)}
        for p in list(self.players.values()):
            self.reset_player(p)

    def reset_player(self, p):
        np_ = Player(p.name, p.cls)
        np_.id = p.id
        np_.admin, np_.ch, np_.token, np_.disc_t = p.admin, p.ch, p.token, p.disc_t
        self.players[p.id] = np_
        return np_

    # ------------------------------------------------------------------ utilitaires
    def ev(self, **e):
        self.events.append(e)

    def announce(self, msg, color="#fff", snd=None):
        self.ev(e="ann", m=msg, c=color, s=snd)

    def start(self):
        if self.phase != "lobby":
            return
        self.phase = "play"
        self.t0 = self.time
        self.front_idx = self.outer_idx
        n = max(1, len(self.players))
        self.boss["max"] = self.boss["hp"] = 45000 * (0.6 + 0.4 * n)
        for t in self.towers:
            t["max"] = t["hp"] = t["max"] * (0.7 + 0.3 * n)
        self.announce("Les larves remontent depuis la mer : environ 30 secondes pour vous préparer !", "#ffd34d", "threat_up")
        # vague initiale déjà en route le long du chemin
        r0 = self.routes[0]
        trunk_len = len(self.map["trunk"])
        for _ in range(INITIAL_LARVAE):
            i = random.randint(0, self.path_spawn_max())
            self.spawn_on_path(random.choice(["larva_1dpf", "larva_1dpf", "larva_3dpf"]), i)

    def add_player(self, name, cls):
        if cls not in CLASSES:
            cls = "gunner"
        p = Player(name, cls)
        if self.phase == "play" and self.players:
            avg = sum(q.lvl for q in self.players.values()) / len(self.players)
            pass  # on commence toujours niveau 1
        self.players[p.id] = p
        return p

    def level_up(self, p, silent=False):
        p.lvl += 1
        p.points += 1
        if ROLE.get(p.cls) == "sup" and p.lvl in SUPPORT_BONUS_LVLS:
            p.points += 1  # soutien : compétences plus tôt
        if p.lvl == UNLOCK_LVL:
            self.reach_tier(p)
        p.hp = min(p.max_hp(), p.hp + p.max_hp() * 0.25)
        if not silent:
            self.ev(e="lvl", id=p.id, x=p.x, y=p.y)

    def give_xp(self, x, y, amount, owner=None):
        amount *= XP_MUL
        got = False
        for p in self.players.values():
            if p.state == "dead":
                continue
            near = dist(p.x, p.y, x, y) < 1100
            if not near and p.cls == "manager":
                # le gérant capte l'expérience par ses soldats (et la garnison) comme s'il était sur place,
                # et toujours pour un ennemi tué par l'un de ses soldats, où qu'il soit
                near = owner == p.id or any(
                    (u["owner"] == p.id or u.get("garrison")) and abs(u["x"] - x) < 1100 and abs(u["y"] - y) < 1100
                    and dist(u["x"], u["y"], x, y) < 1100 for u in self.units.values())
            if near:
                self.add_xp(p, amount)
                got = True
        if not got and owner and owner in self.players:
            self.add_xp(self.players[owner], amount)

    def reach_tier(self, p):
        """niveau 20 : le personnage débloque le suivant (mémorisé pour ce pseudo)"""
        if getattr(p, "ai", False):
            return  # mercenaires : rien n'est mémorisé
        key = prog_key(p.name)
        before = set(progress_of(p.name)["unlocked"])
        rec = PROGRESS.setdefault(key, {"name": p.name, "l30": [], "keep": []})
        if p.cls not in rec["l30"]:
            rec["l30"].append(p.cls)
            save_progress()
        after = set(progress_of(p.name)["unlocked"])
        for c in sorted(after - before):
            self.announce(f"🔓 {p.name} débloque le personnage {CLASSES[c]['name']} !", "#7dff8a")
        # personnage qui en demande deux : on signale l'étape franchie (sans dévoiler lequel)
        if any(p.cls in ps and len(ps) > 1 and c not in after for ps, c in UNLOCK_TREE):
            self.announce(f"🔓 {p.name} franchit une étape de l'arbre : un second personnage au niveau 20 ouvrira la suite", "#b8f5c0")
        w = next((w for w, i in CLIENTS.items() if i == p.id), None)
        if w:
            send(w, prog_msg(p.name))

    def add_xp(self, p, amount):
        if p.lvl >= MAX_LVL:
            return
        p.xp += amount
        while p.xp >= xp_for(p.lvl) and p.lvl < MAX_LVL:
            p.xp -= xp_for(p.lvl)
            self.level_up(p)

    def add_threat(self, pts):
        self.threat_pts += pts / 1.5 * THREAT_SPEED
        while self.threat_pts >= threat_for(self.threat_lvl):
            self.threat_pts -= threat_for(self.threat_lvl)
            self.threat_lvl += 1
            msg = f"Menace niveau {self.threat_lvl}"
            L = self.threat_lvl
            if L == 3: msg += " — larves 3dpf"
            if L == 5: msg += " — larves 5dpf"
            if L == 6: msg += " — MUTATION : cracheuses !"
            if L == 8: msg += " — MUTATION : brutes cuirassées !"
            if L == 10: msg += " — MUTATION : artilleuses !"
            self.announce(msg, "#ff5d5d", "threat_up")

    # ------------------------------------------------------------------ dégâts
    def hurt_player(self, p, dmg, src=None):
        if not p.ok() or p.ch["god"]:
            return
        now = self.time
        if p.inv_until > now:
            return
        p.last_hit = now  # Récupération : la régénération reprend 4 s après le dernier coup
        if p.t("parry") and random.random() < 0.03 * p.t("parry"):  # Parade (Rempart) : coup annulé
            self.ev(e="dmg", x=round(p.x), y=round(p.y - 60), v=0, c=3)
            return
        dmg *= (1 - p.armor()) * (1 - 0.04 * p.t("robust"))  # Robustesse
        if p.fx_anest > now:
            dmg *= 0.5
        elif p.fx_ster > now and p.fx_serum <= now:
            dmg *= 1.15
        if p.anchor_until > now:
            dmg *= 0.6
        if p.cls == "bioreactor" and p.core_until <= now:
            p.pressure = min(100, p.pressure + dmg * 0.5 * (2 if p.vat_until > now else 1) * (1 - 0.15 * p.t("ventil")))
        if p.dr_until > now:
            dmg *= 0.35
        if p.rdr_until > now:
            dmg *= 1 - p.rdr_k
        if p.shield_until > now and p.shield_hp > 0:
            a = min(p.shield_hp, dmg)
            p.shield_hp -= a
            dmg -= a
        if dmg <= 0:
            return
        p.hp -= dmg
        p.last_hit = now
        self.ev(e="hurt", id=p.id, v=round(dmg))
        if p.hp <= 0 and p.angel_until > now:  # Ange gardien
            p.hp = 1
        if p.hp <= 0:
            p.hp = 0
            p.state = "down"
            p.seated = False
            p.down_until = now + DOWN_MAX
            p.down_t0 = now
            p.revive = 0
            p.downs += 1
            self.announce(f"{p.name} est à terre ! Allez le relever !", "#ff8080", "hurt")

    def units_near(self, x, y, r):
        return [u for u in self.units.values() if abs(u["x"] - x) < r and abs(u["y"] - y) < r and dist(u["x"], u["y"], x, y) < r]

    def heal_unit(self, u, amt, src=None):
        """soin d'un soldat (soldats du Gérant, gardes) : mêmes sources de soin que pour les joueurs"""
        if u["id"] not in self.units:
            return 0
        h = min(amt, u["max"] - u["hp"])
        if h > 0:
            u["hp"] += h
            self.ev(e="heal", x=round(u["x"]), y=round(u["y"]), v=round(h))
            if src and src in self.players:
                self.players[src].heal_done += h
        return h

    def shield_unit(self, u, hp, dur):
        now = self.time
        u["shield_hp"] = max(u.get("shield_hp", 0) if u.get("shield_until", 0) > now else 0, hp)
        u["shield_until"] = now + dur

    def apply_product_unit(self, u, prod, src):
        """produits du Pharmacologue sur un soldat : adrénaline (vitesse), stéroïdes (dégâts), anesthésiant (encaisse),
        sérum (les trois sans contrecoup), antidote (soin)"""
        now = self.time
        o = self.players.get(src)
        d = 1 + 0.15 * (o.t("dosage") if o else 0)
        if prod == "antidote":
            self.heal_unit(u, u["max"] * 0.2 * (o.apm(1) if o else 1), src)
        elif prod == "serum":
            u["adren_until"] = u["ster_until"] = u["anest_until"] = now + 8 * (o.apm(3) ** 0.5 if o else 1)
        elif prod == 0:
            u["adren_until"] = now + 6 * d
        elif prod == 1:
            u["ster_until"] = now + 6 * d
        elif prod == 2:
            u["anest_until"] = now + 4 * d

    def heal_player(self, p, amt, src=None):
        if not p.ok():
            return 0
        m = p.max_hp()
        h = min(amt, m - p.hp)
        if h > 0:
            p.hp += h
            self.ev(e="heal", x=round(p.x), y=round(p.y), v=round(h))
            if src and src in self.players:
                self.players[src].heal_done += h
        return h

    def hurt_larva(self, l, dmg, owner=None, crit=False):
        if l.id not in self.larvae:
            return
        if l.vuln_until > self.time:
            dmg *= l.vuln_mul
        if owner in self.players:
            o = self.players[owner]
            if o.cls in ("gunner", "tank") and random.random() < 0.08 * o.t("crit"):
                dmg *= 2 + 0.25 * o.t("critm")  # Coups dévastateurs (Rempart)
                crit = True
            o.dmg_done += min(dmg, l.hp)
        l.hp -= dmg
        l.last_attacker = owner
        self.ev(e="dmg", i=l.id, o=owner, x=round(l.x), y=round(l.y - l.r), v=round(dmg), c=1 if crit else 0)
        if l.hp <= 0 and not l.ally_until and l.reprog_until > self.time and self.try_convert(l):
            return
        if l.hp <= 0:
            del self.larvae[l.id]
            self.ev(e="die", x=round(l.x), y=round(l.y), k=l.kind, a=round(l.a, 1))
            if l.sick_until > self.time:  # Épidémie : explose (traité au pas suivant, sans récursion)
                self.epi_queue.append((l.x, l.y, l.sick_by))
            if l.odose_until > self.time:  # Surdose ciblée : nuage du produit pour les alliés
                self.odose_queue.append((l.x, l.y, l.odose_by))
            if l.virus_by is not None:  # Virus mutagène : explose tout de suite
                self.virus_pop(l.id, l.x, l.y)
            if l.ally_until:  # une larve alliée qui meurt ne rapporte rien
                return
            self.add_threat(l.tp)
            self.credits += max(1, round(l.tp * 2))
            self.give_xp(l.x, l.y, l.xp, owner)
            if owner in self.players:
                self.players[owner].kills += 1

    def conv_cap(self, g):
        return 3 + g.t("reprog")

    def conv_count(self, g):
        return sum(1 for o in self.larvae.values() if o.ally_owner == g.id and o.ally_until > self.time)

    def try_convert(self, l):
        """larve piquée par la seringue qui vient de mourir : elle se relève dans le camp du Généticien (s'il a de la place)"""
        g = self.players.get(l.reprog_owner)
        if not g or g.cls != "geneticist" or self.conv_count(g) >= self.conv_cap(g):
            return False
        rp = g.t("reprog")
        l.hp = l.max_hp * 0.6
        l.ally_until, l.ally_owner = ALLY_FOREVER, g.id
        l.reprog_until, l.taunt, l.taunt_until = 0, None, 0
        l.vuln_until = 0
        self.ev(e="fx", k="convert", x=round(l.x), y=round(l.y))
        # la larve est vaincue : expérience, recherche et menace comme pour une mort
        self.add_threat(l.tp)
        self.credits += max(1, round(l.tp * 2))
        self.give_xp(l.x, l.y, l.xp, g.id)
        g.kills += 1
        return True

    def hurt_tower(self, t, dmg, owner=None):
        if t["hp"] <= 0:
            return
        t["hp"] -= dmg
        if owner in self.players:
            self.players[owner].dmg_done += dmg
        self.ev(e="dmg", ti=t["i"], o=owner, x=round(t["x"]), y=round(t["y"] - 80), v=round(dmg), c=0)
        if t["hp"] <= 0:
            t["hp"] = 0
            self.ev(e="boom", x=t["x"], y=t["y"], r=220, k="tower")
            left = sum(1 for q in self.towers if q["hp"] > 0)
            self.announce(f"Tour zebrafish détruite ! ({left} restante{'s' if left > 1 else ''}) — la menace explose !", "#7fd7ff", "tower_destroyed")
            self.give_xp(t["x"], t["y"], 200 * (1 + t["i"] * 0.3), owner)
            self.credits += 80
            self.add_threat(threat_for(self.threat_lvl) * 0.65 + 25)
            if left == 0:
                self.announce("Le bouclier de la Reine Larve est tombé ! À l'assaut de la mer !", "#ffd34d", "boss_roar")

    def hurt_boss(self, dmg, owner=None):
        b = self.boss
        if any(t["hp"] > 0 for t in self.towers):
            self.ev(e="dmg", x=round(b["x"]), y=round(b["y"] - 200), v=0, c=2)
            return
        b["hp"] -= dmg
        if owner in self.players:
            self.players[owner].dmg_done += dmg
        self.ev(e="dmg", bi=1, o=owner, x=round(b["x"] + random.uniform(-120, 120)), y=round(b["y"] - 160), v=round(dmg), c=0)
        if b["hp"] <= 0 and self.phase == "play":
            b["hp"] = 0
            self.phase = "win"
            self.ev(e="boom", x=b["x"], y=b["y"], r=500, k="boss")
            self.announce("VICTOIRE ! La Reine Larve est vaincue !", "#7dff8a", "victory")

    def hurt_struct(self, kind, idx, dmg):
        now = self.time
        if kind == "gate":
            g = self.gates[idx]
            if g["hp"] <= 0:
                return
            g["hp"] -= dmg
            self.ev(e="gh", i=idx)
            if now - self.gate_alert[idx] > 12:
                self.gate_alert[idx] = now
                self.announce(f"La porte {GATE_NAMES[idx]} est attaquée !", "#ffb347", "gate_hit")
            if g["hp"] <= 0:
                g["hp"] = 0
                self.ev(e="boom", x=g["x"], y=g["y"], r=160, k="gate")
                self.announce(f"La porte {GATE_NAMES[idx]} est tombée !", "#ff5d5d", "explosion")
        elif kind == "lab":
            self.lab_hp -= dmg
            if now - self.lab_alert > 10:
                self.lab_alert = now
                self.announce("Le Bionolab est attaqué !", "#ff5d5d", "threat_up")
            if self.lab_hp <= 0 and self.phase == "play":
                self.lab_hp = 0
                self.phase = "lose"
                self.ev(e="boom", x=LAB[0], y=LAB[1], r=400, k="lab")
                self.announce("DÉFAITE… Le Bionolab est envahi par les larves.", "#ff5d5d", "defeat")
        elif kind == "turret":
            t = self.turrets.get(idx)
            if t:
                t["hp"] -= dmg
                if t["hp"] <= 0:
                    del self.turrets[idx]
                    self.ev(e="boom", x=t["x"], y=t["y"], r=90, k="small")
        elif kind == "wall":
            w = self.walls.get(idx)
            if w:
                w["hp"] -= dmg
                if w["hp"] <= 0:
                    del self.walls[idx]
                    self.ev(e="shatter", x=(w["x1"] + w["x2"]) / 2, y=(w["y1"] + w["y2"]) / 2)

    def aoe(self, x, y, r, dmg, owner=None, stun=0, team="p", slow=0):
        if team == "p":
            for l in list(self.larvae.values()):
                if l.ally_until:
                    continue
                if dist(l.x, l.y, x, y) < r + l.r:
                    if stun:
                        l.frozen_until = max(l.frozen_until, self.time + stun)
                    if slow:
                        self.slow(l, slow, 2)
                    if dmg:
                        self.hurt_larva(l, dmg, owner)
            for t in self.towers:
                if t["hp"] > 0 and tower_dist(t, x, y) < r + 50 and dmg:
                    self.hurt_tower(t, dmg, owner)
            b = self.boss
            if dist(b["x"], b["y"], x, y) < r + 230 and dmg:
                self.hurt_boss(dmg, owner)
        else:
            for p in self.players.values():
                if p.ok() and dist(p.x, p.y, x, y) < r + 20:
                    self.hurt_player(p, dmg)
            for tid, t in list(self.turrets.items()):
                if dist(t["x"], t["y"], x, y) < r + 25:
                    self.hurt_struct("turret", tid, dmg)
            for u in list(self.units.values()):
                if dist(u["x"], u["y"], x, y) < r + u["r"]:
                    self.hurt_unit(u, dmg)
            if dmg:  # la zone touche aussi les portes et le labo
                for i, g in enumerate(self.gates):
                    if g["hp"] > 0 and abs(g["x"] - x) < r + 200 and abs(g["y"] - y) < r + 200 and seg_dist(x, y, *g["p1"], *g["p2"]) < r + 16:
                        self.hurt_struct("gate", i, dmg)
                if lab_rect_dist(x, y) < r:
                    self.hurt_struct("lab", 0, dmg)

    def slow(self, l, f, dur, owner=None):
        o = self.players.get(owner)
        if o:
            dur *= 1 + 0.2 * o.t("slowp")
        l.slow_until = max(l.slow_until, self.time + dur)
        l.slow_f = min(l.slow_f if l.slow_until > self.time else 1, f)

    def fire(self, x, y, a, spd, life, dmg, team, kind, owner=None, hi=None, **kw):
        if team == "p":
            if hi is None and owner in self.players:
                hi = self.players[owner].high
            if hi:
                life *= 1.3
                dmg *= 1.15
        pr = Proj(x, y, a, spd, life, dmg, team, kind, owner, **kw)
        self.projs[pr.id] = pr
        self.ev(e="p", id=pr.id, x=round(x), y=round(y), vx=round(pr.vx), vy=round(pr.vy), l=round(life, 2), k=kind,
                o=owner if (team == "p" and owner in self.players and kind != "nail_t") else None)
        return pr

    def lob(self, x0, y0, x1, y1, dur, dmg, r, team, kind, owner=None, stun=0):
        b = {"x": x1, "y": y1, "t": self.time + dur, "dmg": dmg, "r": r, "team": team, "kind": kind, "owner": owner, "stun": stun,
             "x0": x0, "y0": y0, "dur": dur, "id": Ent().id}
        self.lobs.append(b)
        self.ev(e="lob", id=b["id"], x0=round(x0), y0=round(y0), x1=round(x1), y1=round(y1), d=dur, k=kind, r=r)
        return b

    # ------------------------------------------------------------------ actions joueurs
    def use(self, p, slot, mx, my):
        """slot 0 = clic gauche, 1 = clic droit, 2..4 = capacités 1..3"""
        if slot == 1 and not (p.t("r0") or p.t("r1")):
            return  # clic droit pas encore choisi dans l'arbre
        if slot == 0:
            p.smul = 1 + 0.1 * p.t("l0p") + 0.04 * p.t("precis")  # Précision
        elif slot == 1:
            p.smul = 1 + 0.15 * p.t("r1p") + 0.12 * p.t("r1m") if p.t("r1") else 1 + 0.15 * p.t("r0p") + 0.1 * p.t("r0m")
        else:
            p.smul = 1
        try:
            self._use(p, slot, mx, my)
        finally:
            p.smul = 1.0

    def _use(self, p, slot, mx, my):
        if not p.ok() or self.phase != "play":
            return
        now = self.time
        if p.cd[slot] > now:
            return
        if slot >= 2 and not p.has_slot(slot - 1):
            return
        cls = p.cls
        aspd = (1 + 0.1 * p.st("aspd")) * ((1 + 0.01 * (min(p.lvl, LVL_TIER) - 1)) if ROLE.get(cls) == "dps" else 1)  # Cadence, et rôle « dégâts »
        base_cd = p.slot_cd(slot) * (p.cdm() if slot > 0 else 1 / aspd)
        a = math.atan2(my - p.y, mx - p.x)
        # les projectiles partent du canon (à hauteur du fusil) et visent le curseur depuis ce point
        ga = math.atan2(my - (p.y - GUN_H), mx - p.x)
        gx0, gy0 = p.x + math.cos(ga) * 26, p.y - GUN_H + math.sin(ga) * 16
        pw = p.power()
        dmx, dmy = mx - p.x, my - p.y
        dd = math.hypot(dmx, dmy)
        ok = True

        def clamp_target(maxd):
            if dd <= maxd:
                return mx, my
            return p.x + dmx / dd * maxd, p.y + dmy / dd * maxd

        if p.frozen() or p.toxic_until > now:  # Traînée toxique : on ne peut que se déplacer
            return
        if p.fx_adren > now or p.fx_serum > now:
            base_cd *= 0.74
        if slot == 0:
            base_cd /= 1 + self.field_bonus(p)  # Champ d'adrénaline : cadence
        if slot == 1 and p.t("evoR"):
            if cls == "pyro":
                base_cd = 12 * p.cdm()
            elif cls == "alchemist":
                base_cd = 8 * p.cdm() / p.evo("R")
        if slot == 1 and p.t("r1"):
            ok = self.use_alt_rmb(p, mx, my, a, pw, clamp_target, now, (gx0, gy0, ga))
        elif slot >= 2 and p.alt_on(slot - 1):
            ok = self.use_alt(p, slot - 1, mx, my, a, pw, clamp_target, now, (gx0, gy0, ga))
        elif cls in NEW_CLASSES:
            ok = self.use_new(p, slot, mx, my, a, pw, clamp_target, now, (gx0, gy0, ga))
        elif cls == "gunner":
            if slot == 0:
                if p.burst_until > now:
                    base_cd /= 2.5
                if p.evo("L"):  # Sulfateuse
                    base_cd /= 3
                    pr = self.fire(gx0, gy0, ga + random.uniform(-0.13, 0.13), 1000, 0.62, 6.5 * pw * p.evo("L"), "p", "bullet", p.id)
                else:
                    ga2 = self.auto_aim(p, gx0, gy0, ga)
                    if p.fan_until > now:  # Tir en éventail : 2 balles en cône (4 au rang III), de plus en plus droit
                        n_ = 4 if p.t("a3p") >= 3 else 2
                        cone = math.radians((24, 17, 10, 6)[min(3, p.t("a3p"))])
                        angs = [ga2 + cone * (j / (n_ - 1) - 0.5) for j in range(n_)]
                    else:
                        angs = [ga2 + random.uniform(-0.04, 0.04)]
                    for an_ in angs:
                        pr = self.fire(gx0, gy0, an_, 950, 0.72, 14 * pw, "p", "bullet", p.id, pierce=p.t("perfo"))
                        if p.t("ricochet"):
                            pr.ricochet = 0.12 * p.t("ricochet")
                        if p.boom_until > now:  # Munitions explosives
                            k_ = p.apm(3)
                            pr.blast = (60 * (1 + 0.15 * p.t("b3p")), 0.5 * k_)
                if p.t("ricochet"):
                    pr.ricochet = 0.12 * p.t("ricochet")
                if p.incend_until > now:  # Balles incendiaires
                    pr.evo, pr.spread = "incend", 7 * pw * p.apm(1)
            elif slot == 1:
                tx, ty = clamp_target(520)
                if p.evo("R"):  # Grenade à fragmentation
                    self.lob(p.x, p.y, tx, ty, 0.6, 50 * pw * p.evo("R"), 125, "p", "cluster", p.id)
                else:
                    self.lob(p.x, p.y, tx, ty, 0.6, 65 * pw, 125, "p", "grenade", p.id)
            elif slot == 2:
                p.burst_until = now + 4 * p.apm(1)
                self.ev(e="buff", id=p.id, k="burst", d=4 * p.apm(1))
            elif slot == 3:
                mvx = (1 if p.keys & 8 else 0) - (1 if p.keys & 2 else 0)
                mvy = (1 if p.keys & 4 else 0) - (1 if p.keys & 1 else 0)
                da = math.atan2(mvy, mvx) if (mvx or mvy) else a
                sp = 1100 * (1 + 0.1 * p.t("a2p"))
                p.dash = (math.cos(da) * sp, math.sin(da) * sp, now + 0.25, 0)
                p.shield_until = max(p.shield_until, now + 0.3)
                p.shield_hp = max(p.shield_hp, 9999)
                self.ev(e="fx", k="dash", x=round(p.x), y=round(p.y))
            elif slot == 4:  # Tir en éventail
                p.fan_until = now + 6 * (1 + 0.1 * p.t("a3m"))
                self.ev(e="buff", id=p.id, k="burst", d=6)
        elif cls == "tank":
            if slot == 0:
                ek = p.evo("L")  # Onde de choc : plus loin, plus large, repousse et étourdit
                dmg = 22 * pw * (1.3 * ek if ek else 1)
                rng, wd, kb = (240 * (1 + 0.15 * (p.t("evoL") - 1)), 1.2, 90) if ek else (140, 0.95, 40)  # +15 % de portée par rang
                for l in list(self.larvae.values()):
                    d = dist(l.x, l.y, p.x, p.y)
                    if d < rng + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < wd and not l.ally_until:
                        self.hurt_larva(l, dmg, p.id)
                        if l.id in self.larvae and l.kind != "mutant_brute":
                            l.x += math.cos(a) * kb
                            l.y += math.sin(a) * kb
                        if ek and l.id in self.larvae:
                            l.frozen_until = max(l.frozen_until, now + 0.4)
                for t in self.towers:
                    if t["hp"] > 0 and dist(t["x"], t["y"], p.x, p.y) < 200:
                        self.hurt_tower(t, dmg, p.id)
                if dist(self.boss["x"], self.boss["y"], p.x, p.y) < 380:
                    self.hurt_boss(dmg, p.id)
                for pr in list(self.projs.values()):  # les crachats pris dans la frappe sont dissipés
                    if pr.team == "e" and pr.kind == "acid" and dist(pr.x, pr.y, p.x, p.y) < rng + 30 \
                            and abs(angdiff(math.atan2(pr.y - p.y, pr.x - p.x), a)) < wd + 0.25:
                        del self.projs[pr.id]
                        self.ev(e="px", id=pr.id, x=round(pr.x), y=round(pr.y))
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=rng, w=wd, k="steam")
            elif slot == 1:
                p.dr_until = now + 4
                self.ev(e="buff", id=p.id, k="shield", d=4)
                if p.evo("R"):  # Tourbillon
                    p.whirl_until, p.evo_k = now + 3, pw * p.evo("R")
                    self.ev(e="buff", id=p.id, k="whirl", d=3)
            elif slot == 2:
                dur = 4 * p.apm(1)
                for l in self.larvae.values():
                    if dist(l.x, l.y, p.x, p.y) < 420 * p.apm(1) ** 0.5:
                        l.taunt, l.taunt_until = p.id, now + dur
                p.dr_until = max(p.dr_until, now + 2)
                self.ev(e="fx", k="taunt", x=round(p.x), y=round(p.y), r=420)
            elif slot == 3:
                p.dash = (math.cos(a) * 1000, math.sin(a) * 1000, now + 0.35, 45 * pw * p.apm(2))
                p.hit_set = set()
                self.ev(e="fx", k="dash", x=round(p.x), y=round(p.y))
            elif slot == 4:
                r = 230 * (1 + 0.1 * p.t("a3p"))
                self.aoe(p.x, p.y, r, 80 * pw * p.apm(3), p.id, stun=1.5)
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=r, k="slam")
        elif cls == "healer":
            if slot == 0:
                ek = p.evo("L")
                pr = self.fire(gx0, gy0, ga, 800, 0.8, 4 * pw * (ek or 1), "p", "serum", p.id, heal=17 * p.heal_power() * (ek or 1), r=12)
                if ek:  # Sérum ricochet
                    pr.chain = 2
            elif slot == 1:
                tx, ty = clamp_target(600)
                z = Ent()
                ek = p.evo("R")
                if ek:  # Sanctuaire
                    self.zones[z.id] = {"id": z.id, "k": "heal", "x": tx, "y": ty, "r": 240, "until": now + 8, "pw": 19.5 * p.heal_power() * ek, "owner": p.id, "sanct": True}
                else:
                    self.zones[z.id] = {"id": z.id, "k": "heal", "x": tx, "y": ty, "r": 160, "until": now + 5, "pw": 13 * p.heal_power(), "owner": p.id}
            elif slot == 3:  # Soin de groupe : impulsions circulaires autour de soi (1 de plus par rang de maîtrise)
                r = 380 * (1 + 0.1 * p.t("a2p"))
                for n in range(1 + min(2, p.t("a2m"))):
                    self.pulses.append({"t": now + 0.8 * n, "owner": p.id, "r": r, "f": 0.35 * p.apm(2)})
            elif slot == 2:
                best = min((q for q in self.players.values() if q.ok() and dist(q.x, q.y, p.x, p.y) < 650),
                           key=lambda q: dist(q.x, q.y, mx, my), default=None)
                bu = min(self.units_near(p.x, p.y, 650), key=lambda u: dist(u["x"], u["y"], mx, my), default=None)
                if bu and (not best or dist(bu["x"], bu["y"], mx, my) < dist(best.x, best.y, mx, my)):
                    self.shield_unit(bu, 80 * p.apm(1) * p.heal_power(), 6)  # le soldat le plus proche du curseur
                    self.ev(e="fx", k="wall", x=round(bu["x"]), y=round(bu["y"]), r=40)
                elif best:
                    best.shield_hp = 80 * p.apm(1) * p.heal_power()
                    best.shield_until = now + 6
                    self.ev(e="buff", id=best.id, k="bubble", d=6)
                else:
                    ok = False
            elif slot == 4:  # Ange gardien : un allié ; avec la maîtrise, une zone (×1 / ×2 / ×3 de surface)
                hpf, m_ = 0.5 + 0.1 * p.t("a3p"), p.t("a3m")
                if m_:
                    R = 400 * m_ ** 0.5
                    for q in self.players.values():
                        if q.state == "down" and dist(q.x, q.y, p.x, p.y) < R:
                            self.revive_player(q, hpf)
                        elif q.ok() and dist(q.x, q.y, p.x, p.y) < R:
                            self.heal_player(q, q.max_hp() * 0.2, p.id)
                    for u in self.units_near(p.x, p.y, R):
                        self.heal_unit(u, u["max"] * 0.2, p.id)
                    self.ev(e="fx", k="revive", x=round(p.x), y=round(p.y), r=round(R))
                else:
                    q = min((q for q in self.players.values() if q.state == "down" and dist(q.x, q.y, p.x, p.y) < 700),
                            key=lambda q: dist(q.x, q.y, mx, my), default=None)
                    if q:
                        self.revive_player(q, hpf)
                        self.ev(e="fx", k="revive", x=round(q.x), y=round(q.y), r=110)
                    else:
                        ok = False
        elif cls == "cryo":
            if slot == 0:
                ek = p.evo("L")  # Zéro absolu
                rng, wd = (300, 0.5) if ek else (230, 0.42)
                for l in list(self.larvae.values()):
                    if dist(l.x, l.y, p.x, p.y) < rng + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < wd and not l.ally_until:
                        self.slow(l, 0.35 if ek else 0.55, 1.0, p.id)
                        if ek:
                            l.chill = getattr(l, "chill", 0) + 0.1 * ek
                            if l.chill >= 1:
                                l.chill = 0
                                l.frozen_until = max(l.frozen_until, now + (0.75 if l.kind == "mutant_brute" else 1.5))
                        self.hurt_larva(l, 7 * pw * (1.3 * ek if ek else 1), p.id)
                for t in self.towers:
                    if t["hp"] > 0 and dist(t["x"], t["y"], p.x, p.y) < rng + 60:
                        self.hurt_tower(t, 7 * pw, p.id)
                if dist(self.boss["x"], self.boss["y"], p.x, p.y) < rng + 230:
                    self.hurt_boss(7 * pw, p.id)
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=rng, w=wd, k="cryo")
            elif slot == 1:
                tx, ty = clamp_target(520)
                ek = p.evo("R")
                if ek:  # Bombe glaciaire
                    b = self.lob(p.x, p.y, tx, ty, 0.5, 52 * pw * ek, 210, "p", "cryonade", p.id, stun=2.4)
                    b["blizz"] = 12 * pw * ek
                else:
                    self.lob(p.x, p.y, tx, ty, 0.5, 40 * pw, 140, "p", "cryonade", p.id, stun=1.2)
            elif slot == 2:
                tx, ty = clamp_target(550)
                r = 190 * (1 + 0.1 * p.t("a1p"))
                dur = 2.5 * p.apm(1) * (1 + 0.2 * p.t("slowp"))
                for l in self.larvae.values():
                    if dist(l.x, l.y, tx, ty) < r + l.r:
                        l.frozen_until = max(l.frozen_until, now + (dur * 0.5 if l.kind == "mutant_brute" else dur))
                self.ev(e="boom", x=round(tx), y=round(ty), r=r, k="freeze")
            elif slot == 3:
                tx, ty = clamp_target(450)
                pa = a + math.pi / 2
                half = 170 * (1 + 0.15 * p.t("a2p"))
                w = Ent()
                self.walls[w.id] = {"id": w.id, "x1": tx + math.cos(pa) * half, "y1": ty + math.sin(pa) * half,
                                    "x2": tx - math.cos(pa) * half, "y2": ty - math.sin(pa) * half,
                                    "hp": 450 * p.apm(2) * pw, "max": 450 * p.apm(2) * pw, "until": now + 7 * p.apm(2)}
                self.ev(e="fx", k="wall", x=round(tx), y=round(ty))
            elif slot == 4:
                tx, ty = clamp_target(600)
                z = Ent()
                self.zones[z.id] = {"id": z.id, "k": "blizzard", "x": tx, "y": ty, "r": 270, "until": now + 6 * p.apm(3) ** 0.5,
                                    "pw": 22 * pw * p.apm(3), "owner": p.id}
        elif cls == "engineer":
            if slot == 0:
                if p.evo("L"):  # Riveteuse
                    self.fire(gx0, gy0, ga + random.uniform(-0.04, 0.04), 1000, 0.7, 16 * pw * p.evo("L"), "p", "nail", p.id, pierce=2)
                else:
                    self.fire(gx0, gy0, ga + random.uniform(-0.05, 0.05), 900, 0.7, 10 * pw, "p", "nail", p.id)
            elif slot == 1:
                tx, ty = clamp_target(220)
                mine = [t for t in self.turrets.values() if t["owner"] == p.id]
                maxn = 2 + p.t("turrets")
                if len(mine) >= maxn:
                    oldest = min(mine, key=lambda t: t["born"])
                    del self.turrets[oldest["id"]]
                    self.ev(e="boom", x=oldest["x"], y=oldest["y"], r=60, k="small")
                e = Ent()
                hp = 170 * (1 + 0.2 * p.t("turrets")) * pw * (2 * p.evo("R") if p.evo("R") else 1)
                self.turrets[e.id] = {"id": e.id, "x": tx, "y": ty, "hp": hp, "max": hp, "owner": p.id, "cd": 0.5, "a": a, "born": now, "pw": pw, "hi": self.col.high(tx, ty),
                                      "heavy": p.evo("R")}
                self.ev(e="fx", k="build", x=round(tx), y=round(ty))
            elif slot == 2:
                amt = 260 * p.apm(1) * pw
                for g in self.gates:
                    if dist(g["x"], g["y"], p.x, p.y) < 360 and g["hp"] < g["max"]:
                        g["hp"] = min(g["max"], g["hp"] + amt)  # répare même une porte détruite
                        self.ev(e="heal", x=round(g["x"]), y=round(g["y"]), v=round(amt))
                if dist(*LAB, p.x, p.y) < 360 + LAB_R:
                    self.lab_hp = min(self.lab_max, self.lab_hp + amt * 0.6)
                    self.ev(e="heal", x=round(LAB[0]), y=round(LAB[1]), v=round(amt * 0.6))
                for t in self.turrets.values():
                    if dist(t["x"], t["y"], p.x, p.y) < 360:
                        t["hp"] = min(t["max"], t["hp"] + amt)
                for w in self.walls.values():
                    w["until"] += 2
                self.ev(e="fx", k="repair", x=round(p.x), y=round(p.y), r=360)
            elif slot == 3:
                mine = [m for m in self.mines.values() if m["owner"] == p.id]
                if len(mine) >= 6:
                    del self.mines[min(mine, key=lambda m: m["arm"])["id"]]
                e = Ent()
                self.mines[e.id] = {"id": e.id, "x": p.x, "y": p.y, "owner": p.id, "arm": now + 0.6, "dmg": 130 * pw * p.apm(2)}
            elif slot == 4:
                for t in self.turrets.values():
                    if t["owner"] == p.id:
                        t["over"] = now + 6 * p.apm(3)
                self.ev(e="buff", id=p.id, k="overload", d=6)
        if ok:
            p.cd[slot] = now + base_cd
            if slot > 0:
                self.ev(e="cast", id=p.id, s=slot)
            elif cls in ("gunner", "engineer", "healer", "tank", "geneticist", "pharma", "radio", "bioreactor"):
                self.ev(e="shot", id=p.id)

    def auto_aim(self, p, x, y, a):
        """Autociblage du Gunner : l'angle se cale sur la larve la plus proche de la visée, dans un cône de 6° par rang"""
        k = p.t("autoaim")
        if not k:
            return a
        cone = math.radians(6 * k)
        best, bd = None, cone
        for l in self.lg.near(x, y, 700):
            if l.ally_until or l.id not in self.larvae or dist(l.x, l.y, x, y) > 700:
                continue
            d = abs(angdiff(math.atan2(l.y - y, l.x - x), a))
            if d < bd:
                best, bd = l, d
        return math.atan2(best.y - y, best.x - x) if best else a

    # ------------------------------------------------------------------ second sort de clic droit (classes de départ)
    def use_alt_rmb(self, p, mx, my, a, pw, clamp_target, now, gun):
        cls = p.cls
        ox, oy, ga = gun
        if cls == "gunner":  # Fusil à pompe
            for k in range(7):
                self.fire(ox, oy, ga + (k - 3) * 0.09 + random.uniform(-0.02, 0.02), 950, 0.36, 11 * pw, "p", "bullet", p.id,
                          pierce=1 + p.t("r1p"))  # chaque plomb traverse une larve, +1 par rang d'amélioration
        elif cls == "tank":  # Coup de bouclier
            rng, wd = 170, 0.7
            for l in list(self.larvae.values()):
                d = dist(l.x, l.y, p.x, p.y)
                if d < rng + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < wd and not l.ally_until:
                    self.hurt_larva(l, 45 * pw, p.id)
                    if l.id in self.larvae:
                        if l.kind != "mutant_brute":
                            l.x += math.cos(a) * 110
                            l.y += math.sin(a) * 110
                        l.frozen_until = max(l.frozen_until, now + (0.6 if l.kind == "mutant_brute" else 1.2))
            for pr in list(self.projs.values()):  # crachats dissipés
                if pr.team == "e" and pr.kind == "acid" and dist(pr.x, pr.y, p.x, p.y) < rng + 40 and abs(angdiff(math.atan2(pr.y - p.y, pr.x - p.x), a)) < wd + 0.3:
                    del self.projs[pr.id]
                    self.ev(e="px", id=pr.id, x=round(pr.x), y=round(pr.y))
            for t in self.towers:
                if t["hp"] > 0 and dist(t["x"], t["y"], p.x, p.y) < rng + 70:
                    self.hurt_tower(t, 45 * pw, p.id)
            self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=rng, w=wd, k="steam")
        elif cls == "healer":  # Grenade de poison
            tx, ty = clamp_target(520)
            b = self.lob(p.x, p.y, tx, ty, 0.6, 12 * pw, 130, "p", "grenade", p.id)
            b["poison"] = 9 * pw
        elif cls == "cryo":  # Lance de glace
            self.fire(ox, oy, ga, 1150, 0.75, 34 * pw, "p", "ice", p.id, r=14, pierce=4, slow=0.2)
        elif cls == "engineer":  # Grenade à clous
            tx, ty = clamp_target(480)
            b = self.lob(p.x, p.y, tx, ty, 0.6, 30 * pw, 100, "p", "grenade", p.id)
            b["nails"] = 12 * pw
        elif cls == "pharma":  # Fléchette sédative
            pr = self.fire(ox, oy, ga, 1000, 0.8, 10 * pw, "p", "dart", p.id, r=10, pierce=2 + p.t("r1m"))
            pr.evo, pr.spread = "sedate", 6 * pw
        elif cls == "alchemist":  # Élixir de soin
            tx, ty = clamp_target(520)
            for q in self.players.values():
                if q.ok() and dist(q.x, q.y, tx, ty) < 150:
                    self.heal_player(q, q.max_hp() * 0.25, p.id)
            for u in self.units_near(tx, ty, 150):
                self.heal_unit(u, u["max"] * 0.25, p.id)
            z = Ent()
            self.zones[z.id] = {"id": z.id, "k": "heal", "x": tx, "y": ty, "r": 140, "until": now + 4 + p.t("r1m"), "pw": 12 * p.heal_power(), "owner": p.id}
            self.ev(e="boom", x=round(tx), y=round(ty), r=140, k="flaskall")
        elif cls == "geneticist":  # Virus mutagène
            pr = self.fire(ox, oy, ga, 820, 0.85, 8 * pw, "p", "syringe", p.id, r=10)
            pr.evo, pr.spread = "virus", 45 * pw * (1 + 0.12 * p.t("r1m"))
        elif cls == "radio":  # Grenade à impulsion
            tx, ty = clamp_target(520)
            self.lob(p.x, p.y, tx, ty, 0.5, 25 * pw, 160 * (1 + 0.1 * p.t("r1m")), "p", "grenade", p.id, stun=1.0)
        elif cls == "bioreactor":  # Jet de vapeur
            rng, wd = 380 * (1 + 0.1 * p.t("r1m")), 0.22
            for l in list(self.lg.near(p.x, p.y, rng + 40)):
                if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, p.x, p.y) < rng + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < wd:
                    self.hurt_larva(l, 25 * pw, p.id)
                    if l.id in self.larvae and l.kind != "mutant_brute":
                        l.x += math.cos(a) * 80
                        l.y += math.sin(a) * 80
            p.pressure = min(100, p.pressure + 8 * (1 - 0.15 * p.t("ventil")))
            self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=round(rng), w=wd, k="steam")
        elif cls == "manager":  # Ordre d'assaut
            tx, ty = clamp_target(1600)
            d_ = 6 + p.t("r1m")
            for u in self.units.values():
                if u["owner"] == p.id and not u.get("garrison"):
                    u["order"], u["hold"] = ("amove", tx, ty), False
                    u["path"] = self.full_route(u["x"], u["y"], tx, ty)
                    u["ster_until"] = u["adren_until"] = now + d_
            self.ev(e="ping", id=p.id, x=round(tx), y=round(ty), k="go")
            self.ev(e="fx", k="rally", x=round(p.x), y=round(p.y), r=200)
        elif cls == "pyro":  # Fusée éclairante (deux avec la maîtrise)
            tx, ty = clamp_target(720)
            m_ = p.t("r1m")
            R = 260 * (1 + 0.15 * m_)
            pts = [(tx, ty)]
            if m_:
                pa = a + math.pi / 2
                pts = [(tx + math.cos(pa) * R * 0.8, ty + math.sin(pa) * R * 0.8), (tx - math.cos(pa) * R * 0.8, ty - math.sin(pa) * R * 0.8)]
            for (fx_, fy_) in pts:
                z = Ent()
                self.zones[z.id] = {"id": z.id, "k": "flare", "x": fx_, "y": fy_, "r": R, "until": now + 8 + 2 * p.t("r1p"), "pw": 0, "owner": p.id}
                self.ev(e="boom", x=round(fx_), y=round(fy_), r=round(R * 0.4), k="flare")
        else:
            return False
        return True

    # ------------------------------------------------------------------ compétences alternatives (emplacements 1 à 3)
    def use_alt(self, p, i, mx, my, a, pw, clamp_target, now, gun):
        cls, k = p.cls, p.apm(i)
        ox, oy, ga = gun
        if cls == "gunner":
            if i == 1:  # Balles incendiaires
                p.incend_until = now + 6 * k ** 0.5
                self.ev(e="buff", id=p.id, k="burst", d=6)
            elif i == 2:  # Repli tactique : bond en arrière, une grenade reste là où l'on était
                back = a + math.pi
                sp = 1150 * (1 + 0.1 * p.t("b2p"))
                self.lob(p.x, p.y, p.x, p.y + 1, 0.45, 40 * pw * (1 + 0.25 * p.t("b2p")), 110, "p", "grenade", p.id)
                p.dash = (math.cos(back) * sp, math.sin(back) * sp, now + 0.26, 0)
                p.shield_until = max(p.shield_until, now + 0.3)
                p.shield_hp = max(p.shield_hp, 9999)
                self.ev(e="fx", k="dash", x=round(p.x), y=round(p.y))
            else:  # Munitions explosives
                p.boom_until = now + 6 * (1 + 0.1 * p.t("b3m"))
                self.ev(e="buff", id=p.id, k="burst", d=6)
        elif cls == "tank":
            if i == 1:  # Cri de ralliement
                for q in self.players.values():
                    if q.ok() and dist(q.x, q.y, p.x, p.y) < 420:
                        q.shield_hp = max(q.shield_hp if q.shield_until > now else 0, 70 * k * (1 + 0.04 * (p.lvl - 1)))
                        q.shield_until = now + 5
                        self.ev(e="buff", id=q.id, k="bubble", d=5)
                for u in self.units_near(p.x, p.y, 420):
                    self.shield_unit(u, 70 * k * (1 + 0.04 * (p.lvl - 1)), 5)
                self.ev(e="fx", k="taunt", x=round(p.x), y=round(p.y), r=420)
            elif i == 2:  # Grappin à vapeur
                for l in list(self.larvae.values()):
                    d = dist(l.x, l.y, p.x, p.y)
                    if not l.ally_until and 60 < d < 480 and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < 0.4:
                        self.hurt_larva(l, 30 * pw * k, p.id)
                        if l.id in self.larvae:
                            self.slow(l, 0.5, 2.0, p.id)
                            if l.kind != "mutant_brute":
                                f = (d - 70) / d
                                l.x, l.y = l.x - (l.x - p.x) * f, l.y - (l.y - p.y) * f
                                l.x, l.y = self.col.push(l.x, l.y, l.r)
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=480, w=0.4, k="steam")
            else:  # Fournaise (même mécanique que le Tourbillon)
                p.whirl_until, p.evo_k = now + 4 * k ** 0.5, pw * k * 1.2
                self.ev(e="buff", id=p.id, k="whirl", d=4)
        elif cls == "healer":
            if i == 1:  # Traînée toxique : intouchable, ne fait que se déplacer, laisse du poison derrière soi
                d_ = 5 + p.t("b1p")
                p.toxic_until = now + d_
                p.inv_until = max(p.inv_until, now + d_)
                p.toxic_k = 14 * pw * (1 + 0.25 * p.t("b1p") + 0.15 * p.t("b1m"))
                p.toxic_drop = (p.x + 999, p.y)
                self.ev(e="buff", id=p.id, k="toxic", d=d_)
            elif i == 2:  # Champ d'adrénaline : zone qui suit le Biomédic
                z = Ent()
                self.zones[z.id] = {"id": z.id, "k": "adren", "x": p.x, "y": p.y, "r": 320, "until": now + 15, "pw": 0.15 * k,
                                    "owner": p.id, "follow": p.id}
                self.ev(e="fx", k="groupheal", x=round(p.x), y=round(p.y), r=320)
            elif i == 3:  # Épidémie : pulsation qui rend les larves malades 3 s
                R = 420 * (1 + 0.15 * p.t("b3m"))
                for l in self.lg.near(p.x, p.y, R + 40):
                    if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, p.x, p.y) < R + l.r:
                        self.infect(l, p, now)
                self.ev(e="fx", k="epidemic", x=round(p.x), y=round(p.y), r=round(R))
            else:  # Ange gardien
                for q in self.players.values():
                    if dist(q.x, q.y, p.x, p.y) < 450 * k ** 0.5:
                        if q.state == "down":
                            self.revive_player(q, 0.25)
                        if q.ok():
                            q.angel_until = now + 8
                            self.ev(e="buff", id=q.id, k="bubble", d=8)
                self.ev(e="fx", k="revive", x=round(p.x), y=round(p.y), r=450)
        elif cls == "cryo":
            if i == 1:  # Stalagmites
                tx, ty = clamp_target(560)
                for n in range(1, 6):
                    f = n / 5
                    sx, sy = p.x + (tx - p.x) * f, p.y + (ty - p.y) * f
                    self.aoe(sx, sy, 75, 30 * pw * k, p.id, stun=0.9)
                    self.ev(e="boom", x=round(sx), y=round(sy), r=75, k="freeze")
            elif i == 2:  # Glissade
                mvx = (1 if p.keys & 8 else 0) - (1 if p.keys & 2 else 0)
                mvy = (1 if p.keys & 4 else 0) - (1 if p.keys & 1 else 0)
                da = math.atan2(mvy, mvx) if (mvx or mvy) else a
                for (sx, sy) in ((p.x, p.y), (p.x + math.cos(da) * 290, p.y + math.sin(da) * 290)):
                    self.aoe(sx, sy, 150, 0, p.id, slow=0.4)
                    self.ev(e="boom", x=round(sx), y=round(sy), r=150, k="freeze")
                p.dash = (math.cos(da) * 1150 * (1 + 0.1 * p.t("b2p")), math.sin(da) * 1150 * (1 + 0.1 * p.t("b2p")), now + 0.25, 0)
                p.shield_until = max(p.shield_until, now + 0.3)
                p.shield_hp = max(p.shield_hp, 9999)
            else:  # Comète de glace
                tx, ty = clamp_target(650)
                self.lob(p.x, p.y, tx, ty, 1.0, 150 * pw * k, 240, "p", "cryonade", p.id, stun=2.0)
        elif cls == "engineer":
            if i == 1:  # Barricade
                tx, ty = clamp_target(400)
                pa = a + math.pi / 2
                half = 150
                w = Ent()
                hp = 1100 * k * pw
                self.walls[w.id] = {"id": w.id, "x1": tx + math.cos(pa) * half, "y1": ty + math.sin(pa) * half,
                                    "x2": tx - math.cos(pa) * half, "y2": ty - math.sin(pa) * half,
                                    "hp": hp, "max": hp, "until": now + 14 * k ** 0.5, "k": 1}
                self.ev(e="fx", k="build", x=round(tx), y=round(ty))
            elif i == 2:  # Charge de démolition
                tx, ty = clamp_target(480)
                b = self.lob(p.x, p.y, tx, ty, 1.1, 150 * pw * k, 130, "p", "grenade", p.id)
                b["demo"] = True
            else:  # Méga-tourelle
                tx, ty = clamp_target(260)
                e = Ent()
                hp = 400 * pw * k
                self.turrets[e.id] = {"id": e.id, "x": tx, "y": ty, "hp": hp, "max": hp, "owner": p.id, "cd": 0.3, "a": a, "born": now, "pw": pw * k,
                                      "hi": self.col.high(tx, ty), "heavy": 1.0, "over": now + 12, "until": now + 12}
                self.ev(e="fx", k="build", x=round(tx), y=round(ty))
        elif cls == "pyro":
            cb = 1 + 0.2 * p.t("combust")
            if i == 1:  # Mur de flammes : ligne de feu en travers de la visée
                tx, ty = clamp_target(460)
                m_ = p.t("b1m")
                half = 200 * (1 + 0.25 * m_)
                pa = a + math.pi / 2
                n_ = max(2, int(half * 2 / 55))
                until = now + 6 + p.t("b1p")
                dps = 26 * pw * cb * (1 + 0.25 * p.t("b1p") + 0.15 * m_)
                for j in range(n_ + 1):
                    o_ = -half + 2 * half * j / n_
                    x_, y_ = tx + math.cos(pa) * o_, ty + math.sin(pa) * o_
                    if x_ < SHORE_X:
                        self.fires.append({"x": x_, "y": y_, "r": 48, "until": until, "dps": dps, "owner": p.id, "gen": 3, "next": until, "gf": True,
                                           "slow": (0.8 - 0.1 * m_) if m_ else 0})
                self.ev(e="boom", x=round(tx), y=round(ty), r=round(half * 0.6), k="jet")
            elif i == 2:  # Surpression
                p.overp_until = now + 5 + p.t("b2p")
                p.fuel, p.fuel_lock = 100.0, False
                self.ev(e="buff", id=p.id, k="blaze", d=5 + p.t("b2p"))
            else:  # Tornade de feu
                tx, ty = clamp_target(900)
                z = Ent()
                R = 110 * (1 + 0.15 * p.t("b3m"))
                self.zones[z.id] = {"id": z.id, "k": "firenado", "x": p.x + math.cos(a) * 90, "y": p.y + math.sin(a) * 90, "r": R, "until": now + 6,
                                    "pw": 45 * pw * cb * k, "owner": p.id, "tx": tx, "ty": ty, "next": now, "drop": now}
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=90, k="jet")
        elif cls == "pharma":
            if i == 1:  # Perfusion : lien avec l'allié le plus proche du curseur
                tgt = min((q for q in self.players.values() if q is not p and q.ok() and dist(q.x, q.y, mx, my) < 500 and dist(q.x, q.y, p.x, p.y) < 650),
                          key=lambda q: dist(q.x, q.y, mx, my), default=None)
                if not tgt:
                    return False
                p.iv_target, p.iv_until = tgt.id, now + 6 + p.t("b1p")
                p.iv_k = (1 + 0.25 * p.t("b1p") + 0.15 * p.t("b1m"))
                z = Ent()
                self.zones[z.id] = {"id": z.id, "k": "iv", "x": tgt.x, "y": tgt.y, "r": 40, "until": p.iv_until, "pw": 0, "owner": p.id, "follow": tgt.id}
                self.ev(e="buff", id=tgt.id, k="iv", d=6)
            elif i == 2:  # Gaz hilarant
                tx, ty = clamp_target(560)
                z = Ent()
                self.zones[z.id] = {"id": z.id, "k": "laugh", "x": tx, "y": ty, "r": 200 * (1 + 0.15 * p.t("b2m")), "until": now + 4 + p.t("b2p"),
                                    "pw": 1 + 0.25 * p.t("b2p"), "owner": p.id, "next": now}
                self.ev(e="boom", x=round(tx), y=round(ty), r=120, k="pcloud0")
            else:  # Surdose ciblée
                pr = self.fire(ox, oy, ga, 950, 0.9, 20 * pw, "p", "dart", p.id, r=14)
                pr.evo, pr.spread = "odose", 55 * pw * k
        elif cls == "alchemist":
            pot = 1 + 0.15 * p.t("potency")
            if i == 1:  # Fiole instable
                tx, ty = clamp_target(520)
                b = self.lob(p.x, p.y, tx, ty, 1.5, 90 * pw * pot * k, 190, "p", "grenade", p.id)
                b["vulnslow"] = True
            elif i == 2:  # Bouclier d'or
                R = 380 * (1 + 0.15 * p.t("b2m"))
                d_ = 5 + p.t("b2m")
                sh = 70 * k * (1 + 0.04 * (p.lvl - 1))
                for q in self.players.values():
                    if q.ok() and dist(q.x, q.y, p.x, p.y) < R:
                        q.shield_hp = max(q.shield_hp if q.shield_until > now else 0, sh)
                        q.shield_until = now + d_
                        self.ev(e="buff", id=q.id, k="bubble", d=d_)
                for u in self.units_near(p.x, p.y, R):
                    self.shield_unit(u, sh, d_)
                self.ev(e="fx", k="taunt", x=round(p.x), y=round(p.y), r=round(R))
            else:  # Pluie acide
                tx, ty = clamp_target(620)
                m_ = p.t("b3m")
                self.rzones.append({"x": tx, "y": ty, "r": 260 * (1 + 0.15 * m_), "k": "acid", "until": now + 6 + m_, "owner": p.id,
                                    "pw": pw * pot * (1 + 0.25 * p.t("b3p")) * 1.3})
                self.ev(e="boom", x=round(tx), y=round(ty), r=200, k="acidcloud")
        elif cls == "geneticist":
            if i == 1:  # Symbiose
                mine = [l for l in self.larvae.values() if l.ally_owner == p.id and l.ally_until > now and dist(l.x, l.y, p.x, p.y) < 600]
                if not mine:
                    return False
                for l in mine:
                    l.hp = min(l.max_hp, l.hp + l.max_hp * 0.5)
                    self.ev(e="fx", k="heal", x=round(l.x), y=round(l.y))
                sh = 25 * len(mine) * k * (1 + 0.04 * (p.lvl - 1))
                p.shield_hp = max(p.shield_hp if p.shield_until > now else 0, sh)
                p.shield_until = now + 6
                self.ev(e="buff", id=p.id, k="bubble", d=6)
                self.ev(e="fx", k="groupheal", x=round(p.x), y=round(p.y), r=600)
            elif i == 2:  # Répulsif
                rng = 330 * (1 + 0.15 * p.t("b2p"))
                for l in list(self.lg.near(p.x, p.y, rng + 40)):
                    d_ = dist(l.x, l.y, p.x, p.y)
                    if l.id in self.larvae and not l.ally_until and d_ < rng + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < 0.7:
                        self.slow(l, 0.6, 2.0, p.id)
                        if l.kind != "mutant_brute":
                            push = 190 * (1 - 0.4 * d_ / rng)
                            l.x, l.y = self.col.push(l.x + math.cos(a) * push, l.y + math.sin(a) * push, l.r)
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=round(rng), w=0.7, k="spray2")
            else:  # Horde génétique
                n_ = 3 + p.t("b3m")
                kinds = [kk for kk in ("larva_5dpf", "larva_3dpf", "mutant_spitter") if larva_weights(self.threat_lvl).get(kk)] or ["larva_1dpf"]
                for j in range(n_):
                    an = a + (j - (n_ - 1) / 2) * 0.6
                    c = self.spawn_larva(kinds[j % len(kinds)], 0, p.x + math.cos(an) * 90, p.y + math.sin(an) * 90)
                    c.max_hp = c.hp = c.max_hp * 1.5 * k
                    c.dmg *= k
                    c.ally_until, c.ally_owner = now + 15, p.id
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=120, k="clone")
        elif cls == "radio":
            if i == 1:  # Bouclier ionique : vous et les alliés à portée de vos émetteurs
                R = 300 * (1 + 0.15 * p.t("antenna"))
                sh = 60 * k * (1 + 0.04 * (p.lvl - 1))
                pts = [(p.x, p.y)] + list(p.emitters)
                for q in self.players.values():
                    if q.ok() and (q is p or any(dist(q.x, q.y, ex, ey) < R for ex, ey in pts)):
                        q.shield_hp = max(q.shield_hp if q.shield_until > now else 0, sh)
                        q.shield_until = now + 5
                        self.ev(e="buff", id=q.id, k="bubble", d=5)
                for (ex, ey) in pts:
                    for u in self.units_near(ex, ey, R):
                        self.shield_unit(u, sh, 5)
                    self.ev(e="fx", k="taunt", x=round(ex), y=round(ey), r=round(R))
            elif i == 2:  # Rayon X
                L_ = 900
                ca, sa = math.cos(ga), math.sin(ga)
                for l in list(self.lg.near(ox + ca * L_ / 2, oy + sa * L_ / 2, L_ / 2 + 60)):
                    if l.ally_until or l.id not in self.larvae:
                        continue
                    dx, dy = l.x - ox, l.y - oy
                    u_ = dx * ca + dy * sa
                    if 0 < u_ < L_ + l.r and abs(-dx * sa + dy * ca) < 26 + l.r:
                        l.vuln_until, l.vuln_mul = now + 4, max(l.vuln_mul if l.vuln_until > now else 1, 1.3)
                        self.hurt_larva(l, 60 * pw * k, p.id)
                if any(dist(ox + ca * t_, oy + sa * t_, self.boss["x"], self.boss["y"]) < 200 for t_ in range(0, L_, 100)):
                    self.hurt_boss(60 * pw * k, p.id)
                self.ev(e="cone", id=p.id, x=round(ox), y=round(oy), a=round(ga, 2), r=L_, w=0.04, k="xray")
            else:  # Tempête électromagnétique
                if not p.emitters:
                    return False
                p.storm_until, p.storm_k = now + 4 + p.t("b3m"), 30 * pw * k
                self.ev(e="buff", id=p.id, k="surge", d=4)
        elif cls == "bioreactor":
            if i == 1:  # Soupape : la pression soigne
                if p.pressure < 5:
                    return False
                self.heal_player(p, p.max_hp() * 0.4 * p.pressure / 100 * k, p.id)
                p.pressure = 0
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=140, k="vapor")
            elif i == 2:  # Charge thermique
                tx, ty = clamp_target(520)
                da = math.atan2(ty - p.y, tx - p.x)
                sp = 1300 * (1 + 0.1 * p.t("b2p"))
                p.dash = (math.cos(da) * sp, math.sin(da) * sp, now + 0.3, 40 * pw * k)
                p.hit_set = set()
                p.thermal_at = now + 0.3
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=90, k="vapor")
            else:  # Nuage brûlant : suit le Bioréacteur
                z = Ent()
                m_ = p.t("b3m")
                self.zones[z.id] = {"id": z.id, "k": "steamzone", "x": p.x, "y": p.y, "r": 240 * (1 + 0.15 * m_), "until": now + 6,
                                    "pw": 22 * pw * k, "owner": p.id, "follow": p.id, "next": now}
                p.pressure = min(100, p.pressure + 30)
        elif cls == "manager":
            if i == 1:  # Ravitaillement
                for u in self.units.values():
                    if u["owner"] == p.id:
                        self.heal_unit(u, u["max"] * 0.4 * k, p.id)
                for q in self.players.values():
                    if q.ok() and dist(q.x, q.y, p.x, p.y) < 400:
                        self.heal_player(q, q.max_hp() * 0.15 * k, p.id)
                self.ev(e="fx", k="groupheal", x=round(p.x), y=round(p.y), r=400)
            elif i == 2:  # Frappe d'artillerie
                tx, ty = clamp_target(1400)
                for j in range(6 + 2 * p.t("b2m")):
                    self.lob(p.x, p.y, tx + random.uniform(-170, 170), ty + random.uniform(-130, 130), 1.0 + j * 0.12, 45 * pw * k, 110, "p", "grenade", p.id)
            else:  # Renforts
                for j in range(3 + p.t("b3m")):
                    self.spawn_unit(p, "rifle")
                    u = max(self.units.values(), key=lambda u_: u_["id"])
                    u["x"], u["y"] = p.x + random.uniform(-90, 90), p.y + random.uniform(-90, 90)
                    u["hp"] = u["max"] = u["max"] * k
                    u["dmg"] *= k
                    u["temp_until"] = now + 25
                    u["order"] = ("amove", p.x, p.y)
                self.ev(e="fx", k="rally", x=round(p.x), y=round(p.y), r=200)
        return True

    # ------------------------------------------------------------------ nouvelles classes
    def use_new(self, p, slot, mx, my, a, pw, clamp_target, now, gun):
        cls = p.cls
        ox, oy, ga = gun
        if cls == "bioreactor":
            if slot == 0:
                dmg = 26 * pw
                for l in list(self.larvae.values()):
                    if not l.ally_until and dist(l.x, l.y, p.x, p.y) < 150 + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < 0.8:
                        self.hurt_larva(l, dmg, p.id)
                        if l.id in self.larvae and l.kind != "mutant_brute":
                            l.x += math.cos(a) * 55
                            l.y += math.sin(a) * 55
                for t in self.towers:
                    if t["hp"] > 0 and dist(t["x"], t["y"], p.x, p.y) < 210:
                        self.hurt_tower(t, dmg, p.id)
                if dist(self.boss["x"], self.boss["y"], p.x, p.y) < 390:
                    self.hurt_boss(dmg, p.id)
                if p.core_until <= now:
                    p.pressure = min(100, p.pressure + 6 * (1 - 0.15 * p.t("ventil")))
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=150, w=0.8, k="steam")
                if p.evo("L"):  # Geyser : 3 jets en ligne
                    for k_, dd_ in enumerate((130, 230, 330)):
                        gx_, gy_ = p.x + math.cos(a) * dd_, p.y + math.sin(a) * dd_
                        self.aoe(gx_, gy_, 85, 18 * pw * p.evo("L"), p.id, stun=0.3)
                        self.ev(e="boom", x=round(gx_), y=round(gy_), r=85, k="geyser")
            elif slot == 1:
                dur = 4 if p.evo("R") else 3
                p.dr_until = now + dur
                p.vat_until = now + dur
                self.ev(e="buff", id=p.id, k="shield", d=dur)
                if p.evo("R"):  # Cuve brûlante
                    p.scald_until, p.evo_k = now + dur, pw * p.evo("R")
            elif slot == 2:
                P = p.pressure
                r = 120 + P * 1.7
                self.aoe(p.x, p.y, r, pw * (20 + P * 1.25) * p.apm(1), p.id, stun=0.5 if P > 60 else 0)
                for l in self.larvae.values():
                    d = dist(l.x, l.y, p.x, p.y)
                    if not l.ally_until and 0 < d < r and l.kind != "mutant_brute":
                        l.x += (l.x - p.x) / d * 90
                        l.y += (l.y - p.y) / d * 90
                p.pressure = 0
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=round(r), k="purge")
            elif slot == 3:
                dur = 5 * p.apm(2) ** 0.5
                p.anchor_until = now + dur
                for l in self.larvae.values():
                    if not l.ally_until and dist(l.x, l.y, p.x, p.y) < 460:
                        l.taunt, l.taunt_until = p.id, now + dur
                self.ev(e="fx", k="taunt", x=round(p.x), y=round(p.y), r=460)
            elif slot == 4:
                p.core_until = now + 6 * p.apm(3) ** 0.5
                self.ev(e="buff", id=p.id, k="core", d=6)
            return True
        if cls == "pyro":
            cb = 1 + 0.2 * p.t("combust")
            if slot == 0:
                over = p.overp_until > now  # Surpression : réservoir infini
                if not over:
                    if p.fuel_lock or p.fuel < PYRO_FUEL_COST:  # réservoir vide
                        p.fuel_lock = True
                        return False
                    p.fuel -= PYRO_FUEL_COST
                p.last_fire_t = now
                ek = p.evo("L")  # Napalm
                rng, wd = (290, 0.6) if ek else (205, 0.45)
                up = (1 + 0.12 * p.t("l0p")) * (1.3 if over else 1)  # Lance-flammes + : faisceau plus long et plus large
                rng, wd = rng * up, wd * up
                fd = 9 * pw * cb * (1.2 * ek if ek else 1)
                for l in list(self.lg.near(p.x, p.y, rng + 60)):
                    if not l.ally_until and l.id in self.larvae and dist(l.x, l.y, p.x, p.y) < rng + l.r and abs(angdiff(math.atan2(l.y - p.y, l.x - p.x), a)) < wd:
                        self.hurt_larva(l, fd * (1.25 if l.flare_until > now else 1), p.id)
                if over and p.t("b2m"):  # maîtrise de la surpression : le jet traverse en ligne droite
                    L_ = rng * (1 + 0.3 * p.t("b2m"))
                    ca, sa = math.cos(a), math.sin(a)
                    for l in list(self.lg.near(p.x + ca * L_ / 2, p.y + sa * L_ / 2, L_ / 2 + 60)):
                        if l.ally_until or l.id not in self.larvae:
                            continue
                        dx, dy = l.x - p.x, l.y - p.y
                        u = dx * ca + dy * sa
                        if rng < u < L_ + l.r and abs(-dx * sa + dy * ca) < 28 + l.r:
                            self.hurt_larva(l, fd * (1.25 if l.flare_until > now else 1), p.id)
                    if p.flame_n % 2 == 1:
                        dd_ = random.uniform(rng, L_)
                        self.ground_fire(p.x + ca * dd_, p.y + sa * dd_, 12 * pw * cb, p.id)
                    self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=round(L_), w=0.08, k="fire")
                for t in self.towers:
                    if t["hp"] > 0 and dist(t["x"], t["y"], p.x, p.y) < rng + 60:
                        self.hurt_tower(t, 9 * pw * cb, p.id)
                if dist(self.boss["x"], self.boss["y"], p.x, p.y) < rng + 230:
                    self.hurt_boss(9 * pw * cb, p.id)
                p.flame_n += 1
                if ek:
                    dd_ = random.uniform(140, 270) * up
                    self.add_fire(p.x + math.cos(a) * dd_, p.y + math.sin(a) * dd_, 20 * pw * cb * ek, p.id, force=True, dur=4)
                elif p.flame_n % 3 == 0:
                    self.add_fire(p.x + math.cos(a) * 160, p.y + math.sin(a) * 160, 18 * pw * cb, p.id)
                if p.flame_n % 2 == 0:  # la zone touchée s'embrase quelques secondes (même sur le chemin)
                    dd_ = random.uniform(0.35, 0.95) * rng
                    aa_ = a + random.uniform(-0.6, 0.6) * wd
                    self.ground_fire(p.x + math.cos(aa_) * dd_, p.y + math.sin(aa_) * dd_, 12 * pw * cb, p.id)
                for bl in list(self.barrels):
                    if dist(bl["x"], bl["y"], p.x + math.cos(a) * 120, p.y + math.sin(a) * 120) < bl["r"] + 80:
                        self.detonate_barrel(bl)
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=rng, w=wd, k="fire")
                return True
            if slot == 1 and p.evo("R"):  # Embrasement : 3 s d'explosions autour de soi
                p.blaze_until, p.evo_k = now + 3, pw * cb * p.evo("R")
                self.ev(e="buff", id=p.id, k="blaze", d=3)
                return True
            if slot == 1:  # cocktail Molotov : la bouteille éclate et laisse une nappe de feu (même sur le chemin)
                tx, ty = clamp_target(480)
                self.lob(p.x, p.y, tx, ty, 0.55, 30 * pw * cb, 110, "p", "molotov", p.id)
                return True
            if slot == 2:
                tx, ty = clamp_target(420)
                self.barrels.append({"x": tx, "y": ty, "r": 110, "owner": p.id, "until": now + 30, "pw": pw * cb * p.apm(1)})
                self.ev(e="fx", k="barrel", x=round(tx), y=round(ty))
                return True
            if slot == 3:
                mvx = (1 if p.keys & 8 else 0) - (1 if p.keys & 2 else 0)
                mvy = (1 if p.keys & 4 else 0) - (1 if p.keys & 1 else 0)
                da = math.atan2(mvy, mvx) if (mvx or mvy) else a
                self.aoe(p.x, p.y, 95, 30 * pw * cb, p.id)
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=95, k="jet")
                p.dash = (math.cos(da) * 1250, math.sin(da) * 1250, now + 0.28, 40 * pw * cb * p.apm(2))
                p.hit_set = set()
                p.hp = max(1, p.hp - 6)
                return True
            if slot == 4:
                tg = sorted((l for l in self.larvae.values() if not l.ally_until and dist(l.x, l.y, p.x, p.y) < 780), key=lambda l: dist(l.x, l.y, p.x, p.y))[:5]
                if not tg:
                    tg = []
                for i in range(5):
                    if tg:
                        l = tg[i % len(tg)]
                        tx, ty = l.x + random.uniform(-30, 30), l.y + random.uniform(-30, 30)
                    else:
                        tx, ty = clamp_target(500)
                        tx += random.uniform(-120, 120)
                        ty += random.uniform(-120, 120)
                    self.lob(p.x, p.y, tx, ty, 0.55 + i * 0.15, 55 * pw * cb * p.apm(3), 95, "p", "firework", p.id)
                return True
        if cls == "alchemist":
            pot = 1 + 0.15 * p.t("potency")
            if slot == 0:
                tx, ty = clamp_target(520)
                ek = p.evo("L")
                if p.magnum_until > now:
                    self.lob(p.x, p.y, tx, ty, 0.45, 18 * pw * pot, 90, "p", "flaskall", p.id)
                elif ek:  # Fioles jumelles : deux couleurs côte à côte, réaction immédiate
                    pa_ = a + math.pi / 2
                    self.lob(p.x, p.y, tx, ty, 0.45, 18 * pw * pot * ek, 90, "p", f"flask{p.flask}", p.id)
                    self.lob(p.x, p.y, tx + math.cos(pa_) * 70, ty + math.sin(pa_) * 70, 0.5, 18 * pw * pot * ek, 90, "p", f"flask{(p.flask + 1) % 3}", p.id)
                else:
                    self.lob(p.x, p.y, tx, ty, 0.45, 18 * pw * pot, 90, "p", f"flask{p.flask}", p.id)
                if p.t("evoR"):  # Transmutation : la couleur change toute seule
                    p.flask = (p.flask + 1) % 3
                return True
            if slot == 1:
                if p.evo("R"):  # Transmutation : fiole aux trois couleurs
                    tx, ty = clamp_target(520)
                    self.lob(p.x, p.y, tx, ty, 0.5, 18 * pw * pot * p.evo("R"), 90, "p", "flaskall", p.id)
                    return True
                # Détonateur : vos flaques autour du curseur explosent selon leur couleur
                tx, ty = clamp_target(600)
                R = 260 * (1 + 0.15 * p.t("r0p"))
                mine = [u for u in self.puddles if u["owner"] == p.id and dist(u["x"], u["y"], tx, ty) < R]
                if not mine:
                    return False
                for u in mine:
                    self.puddles.remove(u)
                    c = u["color"]
                    self.aoe(u["x"], u["y"], 120, 30 * pw * pot, p.id, stun=0.8 if c == 1 else 0)
                    if c == 0:
                        self.add_fire(u["x"], u["y"], 16 * pw * pot, p.id, force=True, dur=3)
                    elif c == 2:
                        for l in self.lg.near(u["x"], u["y"], 160):
                            if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, u["x"], u["y"]) < 120 + l.r:
                                l.vuln_until, l.vuln_mul = now + 4, max(l.vuln_mul if l.vuln_until > now else 1, 1.25)
                    self.ev(e="boom", x=round(u["x"]), y=round(u["y"]), r=120, k=f"flask{c}")
                return True
            if slot == 2:
                p.catalyst = True
                self.ev(e="buff", id=p.id, k="catalyst", d=30)
                return True
            if slot == 3:
                mine = [u for u in self.puddles if u["owner"] == p.id and dist(u["x"], u["y"], p.x, p.y) < 520][:5]
                if not mine:
                    return False
                for u in mine:
                    self.puddles.remove(u)
                for q in self.players.values():
                    if q.ok() and dist(q.x, q.y, p.x, p.y) < 460:
                        self.heal_player(q, q.max_hp() * 0.08 * len(mine) * p.apm(2), p.id)
                for u in self.units_near(p.x, p.y, 460):
                    self.heal_unit(u, u["max"] * 0.08 * len(mine) * p.apm(2), p.id)
                self.ev(e="fx", k="groupheal", x=round(p.x), y=round(p.y), r=460)
                return True
            if slot == 4:
                p.magnum_until = now + 5 * p.apm(3) ** 0.5
                self.ev(e="buff", id=p.id, k="magnum", d=5)
                return True
        if cls == "geneticist":
            if slot == 0:
                if p.evo("L"):  # Seringue mutagène
                    pr = self.fire(ox, oy, ga, 820, 0.85, 14 * pw * p.evo("L"), "p", "syringe", p.id, r=10, pierce=2)
                    pr.evo = "weak"
                else:
                    self.fire(ox, oy, ga, 760, 0.85, 14 * pw, "p", "syringe", p.id, r=10)
                return True
            if slot == 1:
                pr = self.fire(ox, oy, ga, 900, 0.85, 6 * pw, "p", "marker", p.id, r=10)
                pr.mark = True
                pr.conv = True
                if p.t("evoR"):  # Contagion
                    pr.evo, pr.spread = "spread", 2 + (p.t("evoR") - 1) // 2
                return True
            if slot == 2:
                tgt = min((l for l in self.larvae.values() if l.ally_owner == p.id and l.ally_until > now and dist(l.x, l.y, mx, my) < 600),
                          key=lambda l: dist(l.x, l.y, mx, my), default=None)
                if not tgt:
                    return False
                tgt.kind = "mutant_brute"
                tgt.max_hp = tgt.hp = max(tgt.max_hp * 3, 900) * p.apm(1)
                tgt.dmg *= 2.5
                tgt.r = LARVAE["mutant_brute"]["r"] * LARVA_SCALE
                tgt.range = 0
                tgt.ally_until = max(tgt.ally_until, now + 10)
                self.ev(e="boom", x=round(tgt.x), y=round(tgt.y), r=90, k="mutation")
                return True
            if slot == 3:
                tx, ty = clamp_target(600)
                self.lures.append({"x": tx, "y": ty, "r": 260, "until": now + 3.5 * p.apm(2) ** 0.5})
                self.ev(e="fx", k="pheromone", x=round(tx), y=round(ty), r=260)
                return True
            if slot == 4:
                best = max((l for l in self.larvae.values() if l.ally_owner == p.id and l.ally_until > now), key=lambda l: l.max_hp, default=None)
                if not best:
                    return False
                for _ in range(1 + (1 if p.t("a3p") >= 2 else 0)):
                    c = self.spawn_larva(best.kind, best.rk, best.x + random.uniform(-60, 60), best.y + random.uniform(-60, 60))
                    c.max_hp = c.hp = best.max_hp * (1 + 0.15 * p.t("a3p"))
                    c.dmg, c.r, c.range = best.dmg, best.r, best.range
                    c.ally_until, c.ally_owner = ALLY_FOREVER, p.id
                self.ev(e="boom", x=round(best.x), y=round(best.y), r=80, k="clone")
                return True
        if cls == "pharma":
            if slot in (0, 2, 4):  # aide à la visée : la fléchette se cale sur l'allié le plus proche de la visée
                best, bd = None, 0.2
                for q in self.players.values():
                    if q is not p and q.ok():
                        d_ = dist(q.x, q.y, p.x, p.y)
                        if 40 < d_ < 900:
                            da_ = abs(angdiff(math.atan2(q.y - oy, q.x - ox), ga))
                            if da_ < bd:
                                best, bd = q, da_
                if best:
                    ga = math.atan2(best.y - oy, best.x - ox)
            if slot == 0:
                pr = self.fire(ox, oy, ga, 1050, 0.8, 13 * pw, "p", "dart", p.id, r=10)
                pr.buff = p.product
                if p.evo("L"):  # Fléchettes dispersantes
                    pr.evo, pr.spread = "disperse", 170 * p.evo("L") ** 0.5
                return True
            if slot == 1:  # Pulvérisateur : cône qui applique le produit aux alliés touchés (sans overdose)
                rng = 240 * (1 + 0.15 * p.t("r0p"))
                for q in self.players.values():
                    if q is not p and q.ok() and dist(q.x, q.y, p.x, p.y) < rng and abs(angdiff(math.atan2(q.y - p.y, q.x - p.x), a)) < 0.6:
                        self.apply_product(q, p.product, p.id, safe=True)
                for u in self.units_near(p.x, p.y, rng):
                    if abs(angdiff(math.atan2(u["y"] - p.y, u["x"] - p.x), a)) < 0.6:
                        self.apply_product_unit(u, p.product, p.id)
                self.ev(e="cone", id=p.id, x=round(p.x), y=round(p.y), a=round(a, 2), r=round(rng), w=0.6, k=f"spray{p.product}")
                return True
            if slot == 2:
                pr = self.fire(ox, oy, ga, 1050, 0.9, 0, "p", "antidote", p.id, r=12)
                pr.buff = "antidote"
                return True
            if slot == 3:
                tx, ty = clamp_target(500)
                self.lob(p.x, p.y, tx, ty, 0.5, 0, 190 * (1 + 0.15 * p.t("a2p")), "p", f"pcloud{p.product}", p.id)
                return True
            if slot == 4:
                pr = self.fire(ox, oy, ga, 1050, 0.9, 0, "p", "serumx", p.id, r=12)
                pr.buff = "serum"
                return True
        if cls == "manager":
            if slot == 0:
                if p.evo("L"):  # Fusil de commandement
                    pr = self.fire(ox, oy, ga + random.uniform(-0.02, 0.02), 1050, 0.65, 14 * pw * p.evo("L"), "p", "bullet", p.id, pierce=1)
                    pr.evo = "cmd"
                else:
                    self.fire(ox, oy, ga + random.uniform(-0.03, 0.03), 950, 0.6, 9 * pw, "p", "bullet", p.id)
                return True
            if slot == 1:
                ek = p.evo("R")
                for u in self.units.values():
                    if u["owner"] == p.id:
                        rx, ry = p.x + random.uniform(-80, 80), p.y + random.uniform(-80, 80)
                        u["order"], u["hold"] = ("move", rx, ry), False  # rappel : on revient d'abord, on combat ensuite
                        u["path"] = self.full_route(u["x"], u["y"], rx, ry)
                        if ek:  # Ralliement héroïque
                            u["hp"] = min(u["max"], u["hp"] + u["max"] * 0.35 * ek)
                            u["guard_until"] = now + 5
                self.ev(e="fx", k="rally", x=round(p.x), y=round(p.y), r=200)
                return True
            return False
        if cls == "radio":
            if slot == 0:
                if p.evo("L"):  # Onde pénétrante
                    self.fire(ox, oy, ga + random.uniform(-0.02, 0.02), 1150, 0.75, 15 * pw * p.evo("L"), "p", "wave", p.id, r=14, pierce=99, slow=0.7)
                else:
                    self.fire(ox, oy, ga + random.uniform(-0.03, 0.03), 1100, 0.7, 12 * pw, "p", "wave", p.id, r=12, pierce=1)
                return True
            if slot == 1:
                tx, ty = clamp_target(600)
                if len(p.emitters) >= (5 if p.t("evoR") else 3):
                    p.emitters.pop(0)
                p.emitters.append((tx, ty))
                self.ev(e="fx", k="beacon", x=round(tx), y=round(ty))
                return True
            if slot in (2, 3):
                want = 1 if slot == 2 else 2
                p.mode = 0 if p.mode == want else want
                self.ev(e="buff", id=p.id, k=f"mode{p.mode}", d=1)
                return True
            if slot == 4:
                if not p.emitters:
                    return False
                p.surge_until = now + 6 * p.apm(3) ** 0.5
                p.surge_down = p.surge_until + 10
                self.ev(e="buff", id=p.id, k="surge", d=6)
                return True
        return False

    def special(self, p):
        """touche F : capacité spéciale de classe (détonation des charges du Pyrotechnicien, produit du Pharmacologue,
        couleur de fiole de l'Alchimiste)"""
        if not p.ok() or p.frozen():
            return
        now = self.time
        if p.cls == "pharma":
            p.product = (p.product + 1) % 3
            if p.evo("R") and now >= p.mist_cd:  # Labo portatif : nuage du nouveau produit autour de soi
                p.mist_cd = now + 6 / p.evo("R")
                self.lob(p.x, p.y, p.x, p.y, 0.15, 0, 220, "p", f"pcloud{p.product}", p.id)
            return
        if p.cls == "alchemist":
            if not p.t("evoR"):  # avec la Transmutation, la couleur change toute seule
                p.flask = (p.flask + 1) % 3
            return
        if p.cls == "pyro":
            mine = [c for c in self.charges if c["owner"] == p.id]
            for c in mine:
                self.charges.remove(c)
                self.aoe(c["x"], c["y"], 130, 85 * c["pw"], p.id)
                self.add_fire(c["x"], c["y"], 14 * c["pw"], p.id)
                self.ev(e="boom", x=round(c["x"]), y=round(c["y"]), r=130, k="sticky")
                for bl in list(self.barrels):
                    if dist(bl["x"], bl["y"], c["x"], c["y"]) < bl["r"] + 130:
                        self.detonate_barrel(bl)

    def add_fire(self, x, y, dps, owner, gen=0, force=False, dur=4.5):
        if x > SHORE_X or len(self.fires) > (90 if force else 60) or (not force and self.path_near(x, y)):
            return
        for (gx_, gy_, gr_) in self.goo:
            if dist(x, y, gx_, gy_) < gr_:
                return
        if not force and any(dist(x, y, f["x"], f["y"]) < 45 for f in self.fires):
            return
        self.fires.append({"x": x, "y": y, "r": 70, "until": self.time + dur, "dps": dps, "owner": owner, "gen": gen, "next": self.time + 1})

    def ground_fire(self, x, y, dps, owner):
        """sol embrasé par le lance-flammes : 3 s, ne se propage pas, ne brûle pas les alliés ; une flamme proche est ravivée"""
        if x > SHORE_X:
            return
        until = self.time + PYRO_GROUND_DUR
        for f in self.fires:
            if f.get("gf") and f["owner"] == owner and abs(f["x"] - x) < 50 and abs(f["y"] - y) < 50:
                f["until"], f["dps"] = until, max(f["dps"], dps)
                return
        if len(self.fires) > 110:
            return
        self.fires.append({"x": x, "y": y, "r": 60, "until": until, "dps": dps, "owner": owner, "gen": 3, "next": until, "gf": True})

    def path_near(self, x, y):
        k = (int(x // 100), int(y // 100))
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for (px_, py_) in self.path_grid.get((k[0] + i, k[1] + j), ()):
                    if abs(px_ - x) < 95 and abs(py_ - y) < 95:
                        return True
        return False

    def detonate_barrel(self, bl):
        if bl not in self.barrels:
            return
        self.barrels.remove(bl)
        self.aoe(bl["x"], bl["y"], 210, 150 * bl["pw"], bl["owner"])
        for k in range(5):
            ang = k * 1.2566
            self.add_fire(bl["x"] + math.cos(ang) * 90, bl["y"] + math.sin(ang) * 90, 16 * bl["pw"], bl["owner"])
        self.ev(e="boom", x=round(bl["x"]), y=round(bl["y"]), r=210, k="barrel")
        for other in list(self.barrels):
            if dist(other["x"], other["y"], bl["x"], bl["y"]) < 230:
                self.detonate_barrel(other)

    def apply_product(self, q, prod, src, safe=False):
        """safe : pulvérisateur, nuages et dispersion ne provoquent jamais d'overdose"""
        now = self.time
        o = self.players.get(src)
        d = 1 + 0.15 * (o.t("dosage") if o else 0)
        if prod == "antidote":
            q.fx_fatigue = 0
            q.stun_until = 0
            q.fx_anest = 0 if q.fx_serum <= now else q.fx_anest
            self.heal_player(q, q.max_hp() * 0.2 * (o.apm(1) if o else 1), src)
            self.ev(e="buff", id=q.id, k="antidote", d=1)
            return
        if prod == "serum":
            q.fx_serum = now + 8 * (o.apm(3) ** 0.5 if o else 1)
            self.ev(e="buff", id=q.id, k="serum", d=8)
            return
        if prod == 0:
            q.fx_adren = now + 6 * d
            q.fx_adren_done = False
        elif prod == 1:
            q.fx_ster = now + 6 * d
        else:
            q.fx_anest = now + 4 * d
        self.ev(e="buff", id=q.id, k=f"prod{prod}", d=6)
        active = sum(1 for v in (q.fx_adren, q.fx_ster, q.fx_anest) if v > now)
        if active >= 3 and q.fx_serum <= now and not safe:
            q.fx_adren = q.fx_ster = q.fx_anest = 0
            q.fx_adren_done = True
            q.stun_until = now + 0.5
            self.ev(e="fx", k="overdose", x=round(q.x), y=round(q.y))
            self.announce(f"{q.name} fait une overdose !", "#ff9a4d")

    def make_puddle(self, x, y, color, owner, pw):
        """flaque de l'Alchimiste ; deux couleurs différentes qui se touchent réagissent"""
        o = self.players.get(owner)
        other = next((u for u in self.puddles if u["color"] != color and dist(u["x"], u["y"], x, y) < 120), None)
        if not other:
            self.puddles.append({"x": x, "y": y, "r": 100, "color": color, "owner": owner, "until": self.time + 8, "pw": pw})
            return
        self.puddles.remove(other)
        cx, cy = (x + other["x"]) / 2, (y + other["y"]) / 2
        pair = {color, other["color"]}
        mult = (1 + o.apm(1)) if (o and o.catalyst) else 1.0  # Catalyseur : x2, puis x2,25 / x2,5 / x2,75 avec ses améliorations
        if o:
            o.catalyst = False
        third = ({0, 1, 2} - pair).pop()
        chain = next((u for u in self.puddles if u["color"] == third and dist(u["x"], u["y"], cx, cy) < 170), None)
        if chain:
            self.puddles.remove(chain)
            self.aoe(cx, cy, 270 * (1.2 if mult > 1 else 1), 200 * pw * mult, owner, stun=1.0)
            self.ev(e="boom", x=round(cx), y=round(cy), r=270, k="chain")
            self.announce("Réaction en chaîne !", "#d9a8ff")
        elif pair == {0, 1}:  # rouge + bleu : vapeur explosive
            self.aoe(cx, cy, 170 * (1.2 if mult > 1 else 1), 90 * pw * mult, owner)
            for l in self.larvae.values():
                d = dist(l.x, l.y, cx, cy)
                if not l.ally_until and 0 < d < 190 and l.kind != "mutant_brute":
                    l.x += (l.x - cx) / d * 70
                    l.y += (l.y - cy) / d * 70
            self.ev(e="boom", x=round(cx), y=round(cy), r=170, k="vapor")
        elif pair == {1, 2}:  # bleu + vert : gel collant
            self.aoe(cx, cy, 160, 0, owner, stun=1.5 * mult)
            self.rzones.append({"x": cx, "y": cy, "r": 160, "k": "gel", "until": self.time + 6, "owner": owner, "pw": pw * mult})
            self.ev(e="boom", x=round(cx), y=round(cy), r=160, k="gel")
        else:  # rouge + vert : nuage acide
            self.rzones.append({"x": cx, "y": cy, "r": 175, "k": "acid", "until": self.time + 6, "owner": owner, "pw": pw * mult})
            self.ev(e="boom", x=round(cx), y=round(cy), r=175, k="acidcloud")

    def update_classes(self, dt, now):
        """effets continus des nouvelles classes"""
        tick = int(now * 4) != int((now - dt) * 4)  # 4 fois par seconde
        for p in self.players.values():
            if p.cls == "radio" and p.storm_until > now and tick and int(now * 2) != int((now - dt) * 2):  # Tempête électromagnétique
                for (ex, ey) in p.emitters:
                    near = sorted((l for l in self.lg.near(ex, ey, 360) if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, ex, ey) < 350),
                                  key=lambda l: dist(l.x, l.y, ex, ey))[:2 + p.t("b3m")]
                    for l in near:
                        self.hurt_larva(l, p.storm_k, p.id)
                        self.ev(e="boom", x=round(l.x), y=round(l.y), r=40, k="chain")
            if p.cls == "bioreactor" and p.thermal_at and now >= p.thermal_at:  # Charge thermique : onde à l'arrivée
                p.thermal_at = 0
                pw_ = p.power() * p.apm(2)
                self.aoe(p.x, p.y, 150, 30 * pw_, p.id)
                for l in self.lg.near(p.x, p.y, 190):
                    d_ = dist(l.x, l.y, p.x, p.y)
                    if l.id in self.larvae and not l.ally_until and 0 < d_ < 150 + l.r and l.kind != "mutant_brute":
                        l.x, l.y = self.col.push(l.x + (l.x - p.x) / d_ * 80, l.y + (l.y - p.y) / d_ * 80, l.r)
                self.ev(e="boom", x=round(p.x), y=round(p.y), r=150, k="purge")
            if p.cls == "pyro":  # le réservoir se remplit quand on ne tire plus
                if now - p.last_fire_t > PYRO_REFILL_DELAY and p.fuel < 100:
                    p.fuel = min(100.0, p.fuel + PYRO_REFILL * dt)
                if p.fuel_lock and p.fuel >= PYRO_RELIGHT:
                    p.fuel_lock = False
            if p.cls == "bioreactor" and p.ok():
                if p.core_until <= now and now - p.last_hit > 2:
                    p.pressure = max(0, p.pressure - 6 * dt)
                if p.pressure >= 100 and p.core_until <= now:
                    # surchauffe : immobilisé et brûlure autour (alliés compris)
                    p.pressure = 0
                    p.stun_until = now + 2
                    self.aoe(p.x, p.y, 170, 60 * p.power(), p.id)
                    for q in self.players.values():
                        if q is not p and q.ok() and dist(q.x, q.y, p.x, p.y) < 170:
                            self.hurt_player(q, 20)
                    self.ev(e="boom", x=round(p.x), y=round(p.y), r=170, k="overheat")
                    self.announce(f"{p.name} surchauffe !", "#ff9a4d")
            if not p.fx_adren_done and p.fx_adren <= now:
                p.fx_adren_done = True
                if p.fx_serum <= now:
                    p.fx_fatigue = now + 2
            if p.cls == "radio" and tick and p.emitters:
                self.radio_tick(p, now)
            if tick and p.ok() and (p.whirl_until > now or p.blaze_until > now or p.scald_until > now):
                self.evo_tick(p, now)
        # charges collantes qui suivent leur larve
        for c in self.charges:
            if c["lid"] in self.larvae:
                l = self.larvae[c["lid"]]
                c["x"], c["y"] = l.x, l.y
        if not tick:
            return
        # feu : brûlure, propagation, extinction
        newf = []
        for f in self.fires:
            if f["until"] < now:
                continue
            for l in list(self.lg.near(f["x"], f["y"], f["r"] + 40)):
                if not l.ally_until and l.id in self.larvae and dist(l.x, l.y, f["x"], f["y"]) < f["r"] + l.r:
                    if f.get("slow"):
                        self.slow(l, f["slow"], 0.6, f["owner"])
                    self.hurt_larva(l, f["dps"] * 0.25 * (1.25 if l.flare_until > now else 1), f["owner"])
            for q in () if f.get("gf") else self.players.values():
                if q.ok() and dist(q.x, q.y, f["x"], f["y"]) < f["r"] * 0.8:
                    self.hurt_player(q, 1.0)  # le feu ne fait pas de différence (dégâts réduits)
            for bl in list(self.barrels):
                if dist(bl["x"], bl["y"], f["x"], f["y"]) < bl["r"] + f["r"]:
                    self.detonate_barrel(bl)
            if now > f["next"] and f["gen"] < 3:
                f["next"] = now + 1
                if random.random() < 0.3:
                    ang = random.uniform(0, 6.28)
                    newf.append((f["x"] + math.cos(ang) * 95, f["y"] + math.sin(ang) * 95, f["dps"] * 0.85, f["owner"], f["gen"] + 1))
        self.fires = [f for f in self.fires if f["until"] >= now]
        for args in newf:
            self.add_fire(*args)
        self.barrels = [b for b in self.barrels if b["until"] > now]
        # flaques et zones de réaction de l'Alchimiste
        for u in self.puddles:
            for l in list(self.larvae.values()):
                if l.ally_until or dist(l.x, l.y, u["x"], u["y"]) > u["r"] + l.r:
                    continue
                if u["color"] == 0:
                    self.hurt_larva(l, 10 * u["pw"] * 0.25, u["owner"])
                elif u["color"] == 1:
                    self.slow(l, 0.7, 0.5, u["owner"])
                else:
                    l.vuln_until, l.vuln_mul = now + 0.6, max(l.vuln_mul if l.vuln_until > now else 1, 1.25)
                    self.hurt_larva(l, 6 * u["pw"] * 0.25, u["owner"])
        self.puddles = [u for u in self.puddles if u["until"] > now]
        for z in self.rzones:
            for l in list(self.larvae.values()):
                if l.ally_until or dist(l.x, l.y, z["x"], z["y"]) > z["r"] + l.r:
                    continue
                if z["k"] == "gel":
                    self.slow(l, 0.4, 0.5, z["owner"])
                else:
                    if not (l.vuln_until > now and l.vuln_mul >= 1.25):  # ne remplace pas une marque plus forte
                        l.vuln_until, l.vuln_mul = now + 0.6, 1.25
                    self.hurt_larva(l, 22 * z["pw"] * 0.25, z["owner"])
        self.rzones = [z for z in self.rzones if z["until"] > now]
        self.lures = [u for u in self.lures if u["until"] > now]

    def evo_tick(self, p, now):
        k = p.evo_k
        if p.whirl_until > now:  # Tourbillon : blesse, repousse, détruit les projectiles ennemis
            self.aoe(p.x, p.y, 170, 14 * k, p.id)
            for l in self.larvae.values():
                d = dist(l.x, l.y, p.x, p.y)
                if not l.ally_until and 0 < d < 190 and l.kind != "mutant_brute":
                    l.x += (l.x - p.x) / d * 24
                    l.y += (l.y - p.y) / d * 24
            for pr in list(self.projs.values()):
                if pr.team == "e" and dist(pr.x, pr.y, p.x, p.y) < 200:
                    del self.projs[pr.id]
            self.ev(e="boom", x=round(p.x), y=round(p.y), r=170, k="whirl")
        if p.blaze_until > now:  # Embrasement
            self.aoe(p.x, p.y, 260, 16 * k, p.id)
            for _ in range(2):
                an, rr = random.uniform(0, 6.28), random.uniform(90, 250)
                self.add_fire(p.x + math.cos(an) * rr, p.y + math.sin(an) * rr * 0.85, 10 * k, p.id, force=True, dur=3)
            self.ev(e="boom", x=round(p.x), y=round(p.y), r=260, k="blaze")
        if p.scald_until > now:  # Cuve brûlante
            self.aoe(p.x, p.y, 150, 10 * k, p.id)
            self.ev(e="boom", x=round(p.x), y=round(p.y), r=150, k="scald")

    def radio_tick(self, p, now):
        if not p.emitters or now < p.surge_down and now > p.surge_until:
            return  # en panne après la surcharge
        surge = p.surge_until > now
        relay = 1.2 * p.evo("R") if p.t("evoR") else 1  # Relais
        R = 220 * (1 + 0.15 * p.t("antenna")) * (1.4 if surge else 1) * relay
        mul = (1 + 0.15 * p.t("antenna")) * (2 if surge else 1) * relay
        tri = p.emitters if len(p.emitters) == 3 else None

        def in_tri(x, y):
            if not tri:
                return False
            (ax, ay), (bx, by), (cx, cy) = tri
            d1 = (x - bx) * (ay - by) - (ax - bx) * (y - by)
            d2 = (x - cx) * (by - cy) - (bx - cx) * (y - cy)
            d3 = (x - ax) * (cy - ay) - (cx - ax) * (y - ay)
            return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))

        def covered(x, y):
            return any(dist(x, y, ex, ey) < R for (ex, ey) in p.emitters) or in_tri(x, y)

        if p.mode in (0, 1):
            key = "amp" if p.mode == 0 else "rdr"
            for o in list(self.units.values()) + self.defenses:
                if covered(o["x"], o["y"]):
                    t2 = 2 if in_tri(o["x"], o["y"]) else 1
                    o[key] = 1 + 0.25 * mul * t2 if p.mode == 0 else min(0.6, 0.25 * mul * p.apm(1) * t2)
                    o[key + "_until"] = now + 0.4
        if p.mode == 0:
            for q in self.players.values():
                if q.ok() and covered(q.x, q.y):
                    q.amp_until = now + 0.4
                    q.amp_mul = 1 + 0.25 * mul * (2 if in_tri(q.x, q.y) else 1)
        elif p.mode == 1:
            for q in self.players.values():
                if q.ok() and covered(q.x, q.y):
                    k = min(0.6, 0.25 * mul * p.apm(1) * (2 if in_tri(q.x, q.y) else 1))
                    if q.rdr_until <= now or k >= q.rdr_k:
                        q.rdr_k = k
                    q.rdr_until = now + 0.4
        else:
            for l in self.larvae.values():
                if not l.ally_until and covered(l.x, l.y):
                    jk = p.apm(2)  # Brouillage + : ralentissement plus fort
                    self.slow(l, max(0.15, 1 - 0.7 * jk) if in_tri(l.x, l.y) else max(0.25, 1 - 0.4 * jk), 0.5, p.id)
            for t in self.towers:
                if t["hp"] > 0 and covered(t["x"], t["y"]):
                    t["jam"] = now + 0.5

    def update_allied_larva(self, l, dt, now, grid):
        """IA d'une larve convertie : attaque les larves ennemies proches, sinon suit son maître"""
        if now > l.ally_until:
            del self.larvae[l.id]
            self.ev(e="die", x=round(l.x), y=round(l.y), k=l.kind, a=round(l.a, 1))
            return
        if l.frozen_until > now:
            return
        best, bd = None, 460
        cx, cy = int(l.x // 100), int(l.y // 100)
        for ix in range(cx - 5, cx + 6):
            for iy in range(cy - 5, cy + 6):
                for o in grid.get((ix, iy), ()):
                    if o.ally_until or o.id not in self.larvae:
                        continue
                    d = dist(o.x, o.y, l.x, l.y)
                    if d < bd:
                        best, bd = o, d
        gx = gy = None
        if best:
            l.a = math.atan2(best.y - l.y, best.x - l.x)
            reach = (l.range or 0) + best.r + l.r + 6
            if bd > reach:
                gx, gy = best.x, best.y
            elif l.atk_cd <= 0:
                l.atk_cd = l.rate
                if l.kind == "mutant_spitter":
                    self.fire(l.x, l.y, l.a, 520, (bd + 60) / 520, l.dmg, "p", "acid", l.ally_owner, r=12, hi=False)
                elif l.kind == "mutant_artillery":
                    self.lob(l.x, l.y, best.x, best.y, 1.2, l.dmg * 1.4, 95, "p", "mortar", l.ally_owner)
                else:
                    self.ev(e="bite", i=l.id, x=round(best.x), y=round(best.y))
                    self.hurt_larva(best, l.dmg, l.ally_owner)
        else:
            o = self.players.get(l.ally_owner)
            if o and dist(o.x, o.y, l.x, l.y) > 180:
                gx, gy = o.x, o.y
        if gx is not None:
            dx, dy = gx - l.x, gy - l.y
            dl = math.hypot(dx, dy) or 1
            l.x += dx / dl * l.spd * dt
            l.y += dy / dl * l.spd * dt
            l.a = math.atan2(dy, dx)
            l.x, l.y = self.col.push(l.x, l.y, l.r)

    # ------------------------------------------------------------------ gérant : soldats
    def unit_cap(self, p):
        return 6 + 2 * p.t("effectifs")

    def supply(self, p):  # Intendance : réduction de coût et de temps
        return 1 - (0.15 * p.apm(1) if p.t("a1") else 0)

    def unit_locked(self, utype):
        u = UNIT_TYPES[utype]["unlock"]
        return u in ("armory1", "armory2") and self.armory["lvl"] < int(u[-1])

    def rts_build(self, p):
        """construit (puis améliore) le centre d'armement"""
        a = self.armory
        if p.cls != "manager" or not p.seated or a["t"] > 0 or a["lvl"] >= len(ARMORY_COST):
            return
        cost = round(ARMORY_COST[a["lvl"]] * self.supply(p))
        if self.credits < cost:
            return
        self.credits -= cost
        a["dur"] = a["t"] = ARMORY_TIME[a["lvl"]] * self.supply(p)
        self.announce(f"{p.name} lance la {'construction' if a['lvl'] == 0 else 'modernisation'} du centre d'armement", "#7dff8a", "build")

    def unit_stats(self, p, utype):
        d = UNIT_TYPES[utype]
        upg = 1 + 0.25 * p.t(UNIT_UPG[utype]) if utype in UNIT_UPG else 1
        if utype in ("rifle", "heavy") and self.armory["lvl"] >= 2:
            upg *= 1.15  # centre d'armement modernisé : meilleur équipement
        lv = 1 + 0.06 * (p.lvl - 1)
        # Vitalité et Puissance du Gérant : tous ses soldats, quel que soit leur type
        return d["hp"] * lv * upg * (1 + 0.12 * p.t("vit")), d["dmg"] * p.power() * upg * (1 + 0.08 * p.t("pow"))

    def refresh_units(self, p):
        """talent de statistique acheté : met à jour les soldats déjà sur le terrain (PV au même pourcentage)"""
        for u in self.units.values():
            if u["owner"] == p.id:
                hp, dmg = self.unit_stats(p, u["type"])
                u["hp"] = hp * u["hp"] / max(1, u["max"])
                u["max"], u["dmg"] = hp, dmg

    def rts_prod(self, p, utype):
        d = UNIT_TYPES.get(utype)
        if not d or p.cls != "manager" or not p.seated or len(p.queue) >= 5:
            return
        if d["unlock"] and (self.unit_locked(utype) if d["unlock"].startswith("armory") else p.t(d["unlock"]) == 0):
            return
        cost = round(d["cost"] * self.supply(p))
        if self.credits < cost:
            return
        self.credits -= cost
        p.queue.append(utype)
        if len(p.queue) == 1:
            p.prod_t = d["time"] * self.supply(p)

    def rts_order(self, p, ids, x, y, mode):
        if p.cls != "manager":
            return
        n = 0
        sel = [self.units[i] for i in ids if i in self.units and self.units[i]["owner"] == p.id]  # les gardes des tours ne prennent pas d'ordres
        for k, u in enumerate(sel):
            # formation : légère dispersion autour du point
            ang, rad = k * 2.4, 22 * math.sqrt(k)
            tx, ty = x + math.cos(ang) * rad, y + math.sin(ang) * rad
            u["order"] = None if mode == "hold" else (mode, tx, ty)
            u["hold"] = mode == "hold"
            u["path"] = self.full_route(u["x"], u["y"], tx, ty) if mode != "hold" else []
            n += 1
        if n and mode != "hold":
            self.ev(e="order", id=p.id, x=round(x), y=round(y), k=mode)

    def unit_route(self, x, y, tx, ty):
        """passe par une porte si l'ordre traverse la muraille ou le mur extérieur"""
        pts = []
        inner_x = sum(g["x"] for g in self.gates[:3]) / 3
        og = self.gates[3]
        lo, hi = min(x, tx), max(x, tx)
        if lo < inner_x < hi:
            g = min(self.gates[:3], key=lambda g: abs(g["y"] - y) + abs(g["y"] - ty))
            pts.append((g["x"] - 60 if x < inner_x else g["x"] + 60, g["y"]))
            pts.append((g["x"] + 60 if x < inner_x else g["x"] - 60, g["y"]))
        if lo < og["x"] < hi:
            first = (og["x"] - 60, og["y"]) if x < og["x"] else (og["x"] + 60, og["y"])
            second = (og["x"] + 60, og["y"]) if x < og["x"] else (og["x"] - 60, og["y"])
            if x < og["x"]:
                pts += [first, second]
            else:
                pts = [first, second] + pts
        return pts

    def plateau_of(self, x, y):
        for q in self.map["plateaus"]:
            if q.get("kind") == "watch" and point_in_poly(x, y, q["poly"]):
                return q
        return None

    def ramp_pts(self, q):
        """(haut de l'escalier, bas de l'escalier) d'une tour de guet / d'un balcon"""
        poly, n = q["poly"], len(q["poly"])
        a, b = poly[q["ramp"]], poly[(q["ramp"] + 1) % n]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        cx, cy = sum(v[0] for v in poly) / n, sum(v[1] for v in poly) / n
        dx, dy = mx - cx, my - cy
        dl = math.hypot(dx, dy) or 1
        return (mx - dx / dl * 25, my - dy / dl * 25), (mx + dx / dl * 95, my + dy / dl * 95)

    def full_route(self, x, y, tx, ty):
        """itinéraire : descendre d'une tour par l'escalier, sortir du labo par la porte, passer les portes des murailles"""
        x0, y0, x1, y1 = LAB_RECT
        door_in, door_out = ((LAB_DOOR[0] + LAB_DOOR[1]) / 2, y1 - 60), ((LAB_DOOR[0] + LAB_DOOR[1]) / 2, y1 + 90)
        pre, post = [], []
        q = self.plateau_of(x, y)
        if q and q is not self.plateau_of(tx, ty):
            top, bot = self.ramp_pts(q)
            pre += [top, bot]
            x, y = bot
        qt = self.plateau_of(tx, ty)
        if qt and qt is not q:
            top, bot = self.ramp_pts(qt)
            post = [bot, top] + post
            tx, ty = bot
        if lab_inside(x, y) and not lab_inside(tx, ty):
            pre += [door_in, door_out]
            x, y = door_out
        elif lab_inside(tx, ty) and not lab_inside(x, y):
            post = [door_out, door_in] + post
            tx, ty = door_out
        return pre + self.unit_route(x, y, tx, ty) + post

    def add_guard(self, x, y):
        e = Ent()
        mx = UNIT_TYPES["guard"]["hp"] * (1 + 0.1 * (self.threat_lvl - 1) if hasattr(self, "threat_lvl") else 1)
        self.units[e.id] = {"id": e.id, "type": "guard", "x": x, "y": y, "hp": mx, "max": mx, "dmg": 11, "cd": random.uniform(0, 1), "a": 0.0,
                            "owner": None, "garrison": True, "post": (x, y), "order": None, "hold": True, "path": [], "r": 16}

    def at_post(self, u):
        return bool(u.get("garrison")) and abs(u["x"] - u["post"][0]) < 45 and abs(u["y"] - u["post"][1]) < 45

    def spawn_unit(self, p, utype):
        hp, dmg = self.unit_stats(p, utype)
        e = Ent()
        x0, y0, x1, y1 = LAB_RECT
        sx, sy = LAB[0] + random.uniform(-60, 60), y1 + 110
        if utype in ("rifle", "heavy") and self.armory["lvl"] > 0:  # ils sortent du centre d'armement
            sx, sy = self.map["armory"]["door"]
            sx += random.uniform(-30, 30)
        u = {"id": e.id, "type": utype, "x": sx, "y": sy, "hp": hp, "max": hp, "dmg": dmg, "cd": 0, "a": 0.0, "owner": p.id,
             "order": None, "hold": False, "path": [], "r": 16}
        tgt = p.rally or (sx + 60, sy + 140)
        u["order"] = ("amove", tgt[0], tgt[1])
        self.units[e.id] = u
        self.ev(e="fx", k="build", x=round(sx), y=round(sy))

    def hurt_unit(self, u, dmg):
        if u["id"] not in self.units:
            return
        if u.get("guard_until", 0) > self.time:
            dmg *= 0.5
        if u.get("rdr_until", 0) > self.time:
            dmg *= 1 - u["rdr"]
        if u.get("anest_until", 0) > self.time:
            dmg *= 0.5
        dmg *= 1 - UNIT_TYPES[u["type"]]["armor"]
        if u.get("shield_until", 0) > self.time and u.get("shield_hp", 0) > 0:  # bulle, cri de ralliement
            a_ = min(dmg, u["shield_hp"])
            u["shield_hp"] -= a_
            dmg -= a_
        u["hp"] -= dmg
        if u["hp"] <= 0:
            del self.units[u["id"]]
            if u.get("garrison"):
                self.guard_respawn.append((self.time + GUARD_RESPAWN, u["post"]))
            self.ev(e="boom", x=round(u["x"]), y=round(u["y"]), r=50, k="small")

    def update_units(self, dt, now):
        # renforts temporaires du Gérant : repartent à l'échéance
        for u in [u for u in self.units.values() if u.get("temp_until") and u["temp_until"] < now]:
            del self.units[u["id"]]
            self.ev(e="fx", k="build", x=round(u["x"]), y=round(u["y"]))
        # production
        for p in self.players.values():
            if p.cls != "manager" or not p.queue:
                continue
            mine = sum(1 for u in self.units.values() if u["owner"] == p.id)
            if mine >= self.unit_cap(p):
                continue
            p.prod_t -= dt
            if p.prod_t <= 0:
                self.spawn_unit(p, p.queue.pop(0))
                if p.queue:
                    p.prod_t = UNIT_TYPES[p.queue[0]]["time"] * self.supply(p)
        a = self.armory
        if a["t"] > 0:
            a["t"] -= dt
            if a["t"] <= 0:
                a["t"] = 0
                a["lvl"] += 1
                ax, ay = self.map["armory"]["x"], self.map["armory"]["y"]
                self.ev(e="fx", k="build", x=round(ax), y=round(ay))
                self.announce("Centre d'armement opérationnel : les défenseurs du labo peuvent être recrutés" if a["lvl"] == 1
                              else "Centre d'armement modernisé : les gardes blindés peuvent être recrutés", "#7dff8a", "build")
        for r in [r for r in self.guard_respawn if r[0] <= self.time]:
            self.guard_respawn.remove(r)
            self.add_guard(*r[1])
        if not self.units:
            return
        for u in list(self.units.values()):
            d = UNIT_TYPES[u["type"]]
            u["cd"] -= dt
            owner = self.players.get(u["owner"])
            garrison = u.get("garrison")
            if not owner and not garrison:
                del self.units[u["id"]]
                continue
            if garrison:  # gardes des tours : autonomes, deux fois plus puissants (et trois fois plus rapides au tir, plus bas)
                vet = self.up["vets"]
                u["dmg"] = GUARD_POWER * 11 * (1 + 0.1 * (self.threat_lvl - 1)) * (1 + 0.35 * vet)
            # ordre de déplacement : le soldat va d'abord au point demandé ; en route, il tire sur ce qui est
            # déjà à portée, sans poursuivre ni s'arrêter. Arrivé, il reprend le combat normalement.
            moving = u["order"] and u["order"][0] == "move"
            tgt, bd = None, d["range"] + (200 if not u["hold"] and not moving else 0)
            if u["type"] != "medic":
                for l in self.lg.near(u["x"], u["y"], bd):
                    if l.ally_until:
                        continue
                    dd = dist(l.x, l.y, u["x"], u["y"])
                    if dd < bd and l.id in self.larvae:
                        tgt, bd = l, dd
                if tgt is None:
                    for t in self.towers:
                        if t["hp"] > 0 and abs(t["x"] - u["x"]) < bd + 60 and abs(t["y"] - u["y"]) < bd + 60:
                            dd = dist(t["x"], t["y"], u["x"], u["y"])
                            if dd < bd + 60:
                                tgt, bd = TowerTgt(t), dd
            goal = None
            if u["type"] == "medic":
                if u["cd"] <= 0:
                    u["cd"] = d["rate"]
                    heal = 14 * d["rate"] * owner.power() * (1 + 0.25 * owner.t("a3p")) * (1 + 0.08 * owner.t("pow"))
                    for o in self.units.values():
                        if o is not u and o["hp"] < o["max"] and dist(o["x"], o["y"], u["x"], u["y"]) < d["range"]:
                            o["hp"] = min(o["max"], o["hp"] + heal)
                    for q in self.players.values():
                        if q.ok() and dist(q.x, q.y, u["x"], u["y"]) < d["range"]:
                            self.heal_player(q, heal, u["owner"])
            elif tgt:
                u["a"] = math.atan2(tgt.y - u["y"], tgt.x - u["x"])
                reach = d["range"] + tgt.r
                udmg = u["dmg"] * (1.4 if u.get("ster_until", 0) > now else 1)  # stéroïdes du Pharmacologue
                if bd > reach and not u["hold"] and not moving:
                    goal = (tgt.x, tgt.y)
                elif bd <= reach and u["cd"] <= 0:
                    u["cd"] = d["rate"] / (GUARD_RATE * (1 + 0.2 * self.up["vets"])) if garrison else d["rate"] / (1 + 0.1 * owner.t("aspd"))
                    if u.get("amp_until", 0) > now:
                        u["cd"] /= u["amp"]
                    if u["type"] in ("rifle", "guard", "lab"):
                        gh = 40 if self.at_post(u) else 26
                        self.fire(u["x"] + math.cos(u["a"]) * 18, u["y"] - gh + math.sin(u["a"]) * 10,
                                  math.atan2(tgt.y - (u["y"] - gh), tgt.x - u["x"]), 950, d["range"] / 950 * 1.15, udmg, "p", "bullet", u["owner"], hi=False)
                        self.ev(e="ushot", i=u["id"])
                    elif u["type"] == "cryo":
                        for l in list(self.larvae.values()):
                            if not l.ally_until and dist(l.x, l.y, u["x"], u["y"]) < d["range"] + l.r and abs(angdiff(math.atan2(l.y - u["y"], l.x - u["x"]), u["a"])) < 0.45:
                                self.slow(l, 0.5, 1.0)
                                self.hurt_larva(l, udmg * (1 + 0.25 * (owner.t("a2p") if owner else 0)), u["owner"])
                        for t in self.towers:
                            if t["hp"] > 0 and dist(t["x"], t["y"], u["x"], u["y"]) < d["range"] + 60 and abs(angdiff(math.atan2(t["y"] - u["y"], t["x"] - u["x"]), u["a"])) < 0.6:
                                self.hurt_tower(t, udmg, u["owner"])
                        self.ev(e="cone", id=-u["id"], x=round(u["x"]), y=round(u["y"]), a=round(u["a"], 2), r=d["range"], w=0.45, k="cryo")
                    else:
                        if isinstance(tgt, TowerTgt):
                            self.hurt_tower(tgt.t, udmg, u["owner"])
                        else:
                            self.hurt_larva(tgt, udmg, u["owner"])
                        self.ev(e="bite", x=round(tgt.x), y=round(tgt.y))
            if goal is None and u["order"] and not u["hold"]:
                if u["path"]:
                    goal = u["path"][0]
                    if dist(u["x"], u["y"], *goal) < 40:
                        u["path"].pop(0)
                else:
                    goal = (u["order"][1], u["order"][2])
                    if dist(u["x"], u["y"], *goal) < 30:
                        u["order"] = None
                        goal = None
                        if self.at_post(u):
                            u["hold"] = True  # revenu à son poste : il y reste
                if tgt and not moving and bd <= d["range"] + tgt.r:
                    goal = None  # en mode attaque, on s'arrête pour tirer
            ox_, oy_ = u["x"], u["y"]
            if goal:
                goal = self.nav_toward(u, "nav", u["x"], u["y"], goal, now)  # rivière, falaise, bâtiment, défense : on contourne
                dx, dy = goal[0] - u["x"], goal[1] - u["y"]
                dl = math.hypot(dx, dy) or 1
                dx, dy = dx / dl, dy / dl
                if u.get("dodge", 0) > 0:  # contournement d'un obstacle : on longe par le côté
                    u["dodge"] -= dt
                    sd = u.get("dside", 1)
                    dx, dy = dx * 0.35 - dy * sd, dy * 0.35 + dx * sd
                vs = d["spd"] * (1 + 0.05 * owner.t("spd")) if owner else d["spd"]
                if u.get("adren_until", 0) > now:
                    vs *= 1.35
                u["x"] += dx * vs * dt
                u["y"] += dy * vs * dt
                if not tgt:
                    u["a"] = math.atan2(dy, dx)
            # séparation entre soldats
            for o in self.units.values():
                if o is u:
                    continue
                ddx, ddy = u["x"] - o["x"], u["y"] - o["y"]
                dd = math.hypot(ddx, ddy)
                if 0 < dd < 30:
                    u["x"] += ddx / dd * (30 - dd) * 0.3
                    u["y"] += ddy / dd * (30 - dd) * 0.3
            u["x"], u["y"] = self.col.push(max(20, min(W - 20, u["x"])), max(20, min(H - 20, u["y"])), u["r"], high=u.get("high", False))
            u["high"] = self.col.high_after(u["x"], u["y"], u.get("high", False))  # en hauteur (tour, falaise, passerelle) : voit plus loin
            u["hl"] = (2 if self.col.high_level(u["x"], u["y"]) >= 2 else 1) if u["high"] else 0  # tour sur une falaise : encore plus loin
            if goal and math.hypot(u["x"] - ox_, u["y"] - oy_) < d["spd"] * dt * 0.25:
                u["stuck"] = u.get("stuck", 0) + dt
                if u["stuck"] > 0.5:
                    u["stuck"], u["dodge"], u["dside"] = 0, 0.8, -u.get("dside", 1)
            else:
                u["stuck"] = 0

    def revive_player(self, q, frac):
        q.state = "alive"
        q.hp = q.max_hp() * frac
        q.revive = 0
        q.inv_until = self.time + 5  # 5 s d'invincibilité (le personnage clignote)
        self.ev(e="fx", k="revived", x=round(q.x), y=round(q.y))
        self.announce(f"{q.name} est de retour !", "#7dff8a", "revive")

    # ------------------------------------------------------------------ simulation
    def apply_cheats(self):
        money = any(q.ch["money"] for q in self.players.values())
        if money:
            if self.credits_saved is None:
                self.credits_saved = self.credits
            self.credits = 99999
        elif self.credits_saved is not None:
            self.credits, self.credits_saved = self.credits_saved, None

    def step(self, dt):
        self.time += dt
        if self.phase != "play":
            return
        now = self.time
        self.path_budget = PATH_BUDGET
        if self.credits_saved is not None:
            self.apply_cheats()
        self.add_threat(dt * 0.12)
        self.update_players(dt, now)
        self.spawn(dt, now)
        self.update_larvae(dt, now)
        self.update_projs(dt, now)
        self.update_lobs(now)
        self.update_towers(dt, now)
        self.update_boss(dt, now)
        self.update_turrets(dt, now)
        self.update_defenses(dt, now)
        self.update_misc(dt, now)
        self.update_gates(dt, now)
        self.update_allies(dt, now)
        self.update_classes(dt, now)
        self.update_units(dt, now)

    def return_to_lab(self, p):
        p.state = "alive"
        p.hp = p.max_hp() * 0.6
        p.revive = 0
        p.dash = None
        p.x, p.y = LAB_SPAWN[0] + random.uniform(-60, 60), LAB_SPAWN[1] + random.uniform(-30, 30)
        p.tp_seq += 1
        if getattr(p, "ai", False):  # un mercenaire repart de l'intérieur du labo par la porte
            p.ai_wp, p.ai_retreat = 0, False
        self.ev(e="fx", k="respawn", x=round(p.x), y=round(p.y))

    def update_players(self, dt, now):
        for p in self.players.values():
            if p.state == "down":
                helpers = [q for q in self.players.values() if q.ok() and dist(q.x, q.y, p.x, p.y) < 95]
                if helpers:
                    p.revive += dt * len(helpers) ** 0.5
                    if p.revive >= 2.5:
                        self.revive_player(p, 0.35)
                else:
                    p.revive = max(0, p.revive - dt)
                if p.state == "down" and now > p.down_until:
                    self.return_to_lab(p)
                    self.announce(f"{p.name} a été rapatrié au Bionolab", "#ff8080")
                continue
            if p.state == "dead":
                if now >= p.respawn_at:
                    p.state = "alive"
                    p.hp = p.max_hp()
                    p.x, p.y = LAB_SPAWN[0] + random.uniform(-60, 60), LAB_SPAWN[1] + random.uniform(-30, 30)
                    p.tp_seq += 1
                    self.ev(e="fx", k="respawn", x=round(p.x), y=round(p.y))
                continue
            # déplacement
            if p.rooted() and not p.dash:
                p.keys = 0
            if p.dash and now < p.dash[2]:
                p.x += p.dash[0] * dt
                p.y += p.dash[1] * dt
                if p.dash[3]:
                    for l in list(self.larvae.values()):
                        if l.id not in p.hit_set and dist(l.x, l.y, p.x, p.y) < l.r + 40:
                            p.hit_set.add(l.id)
                            l.frozen_until = max(l.frozen_until, now + 0.8)
                            self.hurt_larva(l, p.dash[3], p.id)
            elif p.cpos_t > now - 0.5:
                if p.dash:
                    p.dash = None
                    p.tp_seq += 1
            else:
                if p.dash:
                    p.dash = None
                    p.tp_seq += 1
                mvx = (1 if p.keys & 8 else 0) - (1 if p.keys & 2 else 0)
                mvy = (1 if p.keys & 4 else 0) - (1 if p.keys & 1 else 0)
                if mvx or mvy:
                    ln = math.hypot(mvx, mvy)
                    sp = p.speed()
                    p.x += mvx / ln * sp * dt
                    p.y += mvy / ln * sp * dt
            p.x = max(20, min(W - 20, p.x))
            p.y = max(20, min(H - 20, p.y))
            if not p.ch["fly"]:  # cheat vol : traverse tout
                p.x, p.y = self.col.push(p.x, p.y, PLAYER_R, high=p.high)
            p.high = self.col.high_after(p.x, p.y, p.high)
            if p.t("regen") and p.ok() and self.time - getattr(p, "last_hit", -99) > 4 and p.hp < p.max_hp():  # Récupération
                p.hp = min(p.max_hp(), p.hp + p.max_hp() * 0.005 * p.t("regen") * dt)  # sur la passerelle : en hauteur seulement si on y est monté par une falaise
            # labo = obstacle
            p.inside = lab_inside(p.x, p.y)
            p.aim = math.atan2(p.my - p.y, p.mx - p.x)
            # tirs maintenus
            if p.lmb and not p.frozen():
                self.use(p, 0, p.mx, p.my)
            if p.rmb:
                self.use(p, 1, p.mx, p.my)
            # chef Olivier
            near_chef = p.inside and dist(p.x, p.y, *HEAL_POS) < HEAL_R
            if near_chef:
                if not p.at_chef and p.hp < p.max_hp():
                    self.ev(e="fx", k="eat", x=round(p.x), y=round(p.y), id=p.id)
                self.heal_player(p, p.max_hp() * 0.12 * dt) if p.hp < p.max_hp() else None
            p.at_chef = near_chef
            if p.shield_until < now:
                p.shield_hp = 0

    def spawn(self, dt, now):
        L = self.threat_lvl
        self.spawn_cd -= dt
        lcap = larva_cap(len(self.players))
        if self.spawn_cd > 0 or len(self.larvae) > lcap:
            return
        self.spawn_cd = 1.9 / (1 + 0.16 * (L - 1)) * random.uniform(0.7, 1.3) / (0.7 + 0.3 * max(1, len(self.players)))
        group = round(1.5 * (2 * (3 + L // 3) + (1 if random.random() < 0.4 else 0)))
        w = larva_weights(L)
        kinds, weights = list(w), list(w.values())
        route_k = random.randrange(3)
        self.update_front()
        on_path = random.random() < 0.5
        wp0 = random.randint(0, self.path_spawn_max())
        rq = self.routes[route_k][wp0]
        if on_path and not self.spawn_safe(rq[0], rq[1]):
            on_path = False  # trop près d'un joueur : le groupe sort de la mer à la place
        # Élites : plutôt que d'ajouter toujours plus de larves (ce qui charge le serveur), le groupe garde un nombre de
        # corps limité (elite_cap) ; au-delà, 5 larves du type le plus nombreux deviennent une Élite, et (menace 12+)
        # 3 Élites d'un même type deviennent une Élite 2. La masse totale du groupe ne change pas.
        n = {}  # type -> [normales, élites, élites 2]
        for _ in range(group):
            k = random.choices(kinds, weights)[0]
            n.setdefault(k, [0, 0, 0])[0] += 1
        cap = elite_cap(L)
        if len(self.larvae) > lcap * 0.6:  # la carte se remplit : groupes plus compacts (plus d'Élites, même masse)
            cap = max(4, cap // 2)
        while sum(map(sum, n.values())) > cap:
            k = max(n, key=lambda k_: n[k_][0])
            if n[k][0] >= 5:
                n[k][0] -= 5; n[k][1] += 1
                continue
            break
        for c in n.values():  # menace 12+ : 3 Élites d'un même type → une Élite 2
            while L >= ELITE2_LVL and c[1] >= 3:
                c[1] -= 3; c[2] += 1
        todo = [(k, e) for k, c in n.items() for e in (0, 1, 2) for _ in range(c[e])]
        for k, e in todo:
            if on_path:
                l = self.spawn_on_path(k, wp0 + random.randint(-3, 3), route_k)
            else:
                l = self.spawn_larva(k, route_k)
            if e:
                make_elite(l, e)

    def update_front(self):
        """mémorise la progression de l'équipe vers la mer (index du tronc le plus bas jamais atteint)"""
        trunk_n = len(self.map["trunk"])
        r = self.routes[0]
        front = getattr(self, "front_idx", self.outer_idx)
        for p in self.players.values():
            if p.state == "dead" or p.disc_t is not None or p.x > SHORE_X:
                continue
            best, bd = None, 260.0
            for i in range(0, min(trunk_n, self.outer_idx + 1), 2):
                q = r[i]
                if abs(q[0] - p.x) < bd and abs(q[1] - p.y) < 900:
                    d = dist(q[0], q[1], p.x, p.y)
                    if d < bd:
                        best, bd = i, d
            if best is None:  # hors du chemin : on se repère à l'abscisse
                xs = [i for i in range(0, min(trunk_n, self.outer_idx + 1), 2) if r[i][0] <= p.x + 1]
                best = min(xs) if xs and p.x > OUTER_X else None
            if best is not None and best < front:
                front = best
        self.front_idx = front

    def path_spawn_max(self):
        """index de route le plus proche du mur extérieur où une larve peut surgir :
        loin au début (≈ 1 min de marche), puis seulement devant la zone déjà atteinte par l'équipe"""
        gap = SPAWN_GAP_START if self.time - self.t0 < SPAWN_GRACE else 15
        lim = self.outer_idx - gap
        lim = min(lim, getattr(self, "front_idx", self.outer_idx) - SPAWN_AHEAD)
        return max(1, lim)

    def spawn_safe(self, x, y):
        return all(p.state == "dead" or dist(p.x, p.y, x, y) > SPAWN_SAFE + 220 for p in self.players.values())  # + dispersion du groupe

    def spawn_on_path(self, kind, wp, route_k=None):
        """fait surgir une larve directement sur le chemin (index de waypoint wp, côté mer du mur extérieur)"""
        if route_k is None:
            route_k = random.randrange(3)
        r = self.routes[route_k]
        wp = max(0, min(wp, self.path_spawn_max()))
        x, y = r[wp][0] + random.uniform(-60, 60), r[wp][1] + random.uniform(-60, 60)
        l = self.spawn_larva(kind, route_k, x, y)
        l.wp = wp
        self.ev(e="emerge", x=round(x), y=round(y))
        return l

    def route_lanes(self, r):
        """pour chaque point de la route : normale et demi-largeur libre (70 px, 180 px près de la mer) de part et d'autre.
        Chaque larve suit sa propre voie dans cette largeur : la colonne s'étale au lieu de s'empiler sur une ligne."""
        out = []
        n = len(r)
        for i in range(n):
            a, b = r[max(0, i - 1)], r[min(n - 1, i + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            dl = math.hypot(dx, dy) or 1
            nx_, ny_ = -dy / dl, dx / dl
            w = 0
            cap = 180 if r[i][0] > SHORE_X - 400 else 70  # près de la mer (sortie de la Reine) : route bien plus large
            for o in (20, 35, 50, 70, 100, 140, 180):
                if o > cap:
                    break
                if all(self.nav.free_at(r[i][0] + nx_ * o * sd, r[i][1] + ny_ * o * sd) for sd in (1, -1)):
                    w = o
                else:
                    break
            out.append((nx_, ny_, w))
        return out

    def spawn_larva(self, kind, route_k=None, x=None, y=None):
        if route_k is None:
            route_k = random.randrange(3)
        r = self.routes[route_k]
        if x is None:
            x, y = r[0][0] + random.uniform(0, 300), r[0][1] + random.uniform(-200, 200)
        l = Larva(kind, self.threat_lvl, x, y, r)
        l.rk = route_k
        l.lane = random.uniform(-1, 1)
        self.larvae[l.id] = l
        return l

    def flow_step(self, key, tx, ty, x, y, now):
        """prochain point vers une cible (joueur, soldat, tourelle) en contournant les obstacles. Un champ de flux par
        cible (rayon de 20 cases), recalculé quand elle s'est déplacée de plus de 2 cases ou toutes les secondes, sert à toutes
        les larves qui la poursuivent."""
        C = NavGrid.C
        cell = (int(tx // C), int(ty // C))
        f = self.flows.get(key)
        stale = not f or abs(f[0][0] - cell[0]) + abs(f[0][1] - cell[1]) > 2 or now - f[1] > 1.0
        # au plus un champ calculé par pas (un calcul coûte quelques ms) : les autres attendent avec l'ancien champ
        if stale and getattr(self, "flow_tick", -1) != self.lframe:
            self.flow_tick = self.lframe
            f = self.flows[key] = (cell, now, self.nav.flow(tx, ty, 20))
            if len(self.flows) > 60:  # cibles disparues
                for k_ in [k_ for k_, v in self.flows.items() if now - v[1] > 3]:
                    del self.flows[k_]
        return self.nav.descend(f[2], x, y) if f else None

    def find_target(self, l, now):
        melee = not l.range
        if l.taunt and l.taunt_until > now:
            p = self.players.get(l.taunt)
            if p and p.targetable() and not (melee and p.high):
                return ("p", p)
        aggro = max(300, l.range + 120)
        best, bd = None, aggro
        for p in (self.tgt_players if self.tgt_players is not None else [q for q in self.players.values() if q.targetable()]):
            if not (melee and p.high) and abs(p.x - l.x) < bd and abs(p.y - l.y) < bd:
                d = dist(p.x, p.y, l.x, l.y)
                if d < bd:
                    best, bd = ("p", p), d
        for t in self.turrets.values():
            if melee and t.get("hi"):
                continue
            d = dist(t["x"], t["y"], l.x, l.y)
            if d < bd:
                best, bd = ("t", t), d
        for u in self.units.values():
            if abs(u["x"] - l.x) < bd and abs(u["y"] - l.y) < bd:
                if melee and u.get("garrison") and self.at_post(u):  # garde perché sur sa tour : hors d'atteinte au corps à corps
                    continue
                d = dist(u["x"], u["y"], l.x, l.y)
                if d < bd:
                    best, bd = ("u", u), d
        if self.n_allied:
            for o in self.larvae.values():
                if o.ally_until and abs(o.x - l.x) < bd and abs(o.y - l.y) < bd:
                    d = dist(o.x, o.y, l.x, l.y)
                    if d < bd:
                        best, bd = ("a", o), d
        return best

    def gate_between(self, l, tgt):
        """porte encore debout entre la larve et sa cible (si la larve est près de cette porte) : elle doit être attaquée d'abord"""
        kind, o = tgt
        tx, ty = (o.x, o.y) if kind in ("p", "a") else (o["x"], o["y"])
        for i in (3, l.rk):
            g = self.gates[i]
            if g["hp"] <= 0:
                continue
            gxx, gyy = g["x"], g["y"]
            if abs(l.x - gxx) > 300 + l.range or abs(l.y - gyy) > 300 + l.range or dist(l.x, l.y, gxx, gyy) > 300 + l.range:
                continue
            (ax, ay), (bx, by) = g["p1"], g["p2"]
            s1 = (bx - ax) * (l.y - ay) - (by - ay) * (l.x - ax)
            s2 = (bx - ax) * (ty - ay) - (by - ay) * (tx - ax)
            if s1 * s2 < 0:
                return i
        return None

    def target_ok(self, tgt, l):
        if not tgt:
            return False
        kind, o = tgt
        if kind == "p":
            return o.targetable() and not (not l.range and o.high)
        if kind == "t":
            return o["id"] in self.turrets
        if kind == "u":
            return o["id"] in self.units and not (not l.range and self.at_post(o))
        return o.id in self.larvae and bool(o.ally_until)

    def update_larvae(self, dt, now):
        self.lframe = getattr(self, "lframe", 0) + 1
        self.n_allied = sum(1 for o in self.larvae.values() if o.ally_until)
        self.tgt_players = [q for q in self.players.values() if q.targetable()]  # cibles possibles, calculées une fois par image
        doors = [(*g["p1"], *g["p2"], 16) for g in self.gates if g["hp"] > 0]
        # grille partagée : construite ici une seule fois par pas, puis réutilisée par les projectiles, les défenses,
        # les tourelles, les mercenaires, les soldats, les mines et la couverture (décalage d'un pas : quelques px)
        self.lg = LGrid(self.larvae.values())
        grid = self.lg.cells
        # larves lointaines (aucun joueur, soldat ni tourelle à proximité) : mises à jour une image sur deux, avec un pas
        # double. Personne ne les voit de près, et c'est la moitié du coût de la foule qui remonte depuis la mer.
        HC = 600
        hot = set()
        for (x_, y_, r_) in ([(q.x, q.y, 1200) for q in self.players.values() if q.state != "dead"]
                             + [(u["x"], u["y"], 700) for u in self.units.values()]
                             + [(t["x"], t["y"], 700) for t in self.turrets.values()]):  # portée des gardes : 600 px
            for ix in range(int((x_ - r_) // HC), int((x_ + r_) // HC) + 1):
                for iy in range(int((y_ - r_) // HC), int((y_ + r_) // HC) + 1):
                    hot.add((ix, iy))
        odd = self.lframe % 3
        self.n_far = 0
        for l in list(self.larvae.values()):
            if l.id not in self.larvae:
                continue
            ldt = dt
            if not l.ally_until and (int(l.x // HC), int(l.y // HC)) not in hot:
                self.n_far += 1
                if (l.id + odd) % 3:  # lointaine : un pas sur trois, avec un pas triple
                    continue
                ldt = dt * 3
            l.atk_cd -= ldt
            if l.ally_until:
                self.update_allied_larva(l, dt, now, grid)
                continue
            if l.frozen_until > now:
                continue
            sp = l.spd * (l.slow_f if l.slow_until > now else 1)
            for (gx_, gy_, gr_) in self.goo:
                if abs(l.x - gx_) < gr_ and abs(l.y - gy_) < gr_ and dist(l.x, l.y, gx_, gy_) < gr_:
                    sp *= 0.4
                    break
            if l.slow_until <= now:
                l.slow_f = 1
            # recherche de cible une image sur trois (décalée selon la larve) ; entre-temps on garde la précédente si elle est encore valable
            c_ = getattr(l, "tgt_c", False)
            if (self.lframe + l.id) % 3 == 0 or c_ is False or (c_ is not None and not self.target_ok(c_, l)):
                l.tgt_c = self.find_target(l, now)
            tgt = l.tgt_c
            gx, gy = None, None
            attack = None  # (kind, obj, x, y, r)
            lure = next((u for u in self.lures if dist(u["x"], u["y"], l.x, l.y) < 750), None) if self.lures else None
            if lure and not (tgt and dist(l.x, l.y, *((tgt[1].x, tgt[1].y) if tgt[0] in ("p", "a") else (tgt[1]["x"], tgt[1]["y"]))) < 60):
                tgt = None
                if dist(l.x, l.y, lure["x"], lure["y"]) > 40:
                    gx, gy = lure["x"] + random.uniform(-40, 40), lure["y"] + random.uniform(-40, 40)
            gate_first = self.gate_between(l, tgt) if (tgt and gx is None) else None
            if gx is not None:
                pass
            elif gate_first is not None:  # la cible est derrière une porte encore debout : on s'en prend à la porte
                g_ = self.gates[gate_first]
                attack = ("gate", gate_first, g_["x"], g_["y"], 70)
            elif tgt:
                kind, o = tgt
                ox, oy = (o.x, o.y) if kind in ("p", "a") else (o["x"], o["y"])
                attack = (kind, o, ox, oy, 22)
            else:
                # suivre la route
                r = l.route
                gi = self.gate_idx[l.rk]
                g = self.gates[l.rk]
                og = self.gates[3]
                if og["hp"] > 0 and self.outer_idx - 2 <= l.wp <= self.outer_idx + 2 and dist(l.x, l.y, og["x"], og["y"]) < 160 + l.range:
                    attack = ("gate", 3, og["x"], og["y"], 70)
                elif l.wp >= gi - 1 and g["hp"] > 0 and dist(l.x, l.y, g["x"], g["y"]) < 160 + l.range:
                    attack = ("gate", l.rk, g["x"], g["y"], 70)
                elif (l.x < LAB_X_NEAR + l.range and lab_rect_dist(l.x, l.y) < 30 + l.r + l.range) or (l.wp >= len(r) - 2 and dist(l.x, l.y, *r[-1]) < 80):
                    lx0, ly0, lx1, ly1 = LAB_RECT  # vise le point du mur le plus proche
                    attack = ("lab", 0, min(max(l.x, lx0 + 4), lx1 - 4), min(max(l.y, ly0 + 4), ly1 - 4), 1000)
                else:
                    # point suivant dès qu'on en est proche ou qu'on l'a dépassé (poussée par la foule, on ne revient pas en arrière)
                    # (le test se fait sur le point de SA voie, décalé du centre de la route : sinon une larve arrivée sur son
                    # point décalé, à plus de 45 px du centre, ne passait jamais au suivant et restait plantée)
                    lane_ = getattr(l, "lane", 0)
                    while l.wp < len(r) - 1:
                        nx_, ny_, w_ = self.lanes[l.rk][l.wp]
                        p0, p1 = r[l.wp], r[l.wp + 1]
                        q0 = (p0[0] + nx_ * lane_ * w_, p0[1] + ny_ * lane_ * w_)
                        if dist(l.x, l.y, *q0) < 45 or (l.x - q0[0]) * (p1[0] - p0[0]) + (l.y - q0[1]) * (p1[1] - p0[1]) > 0:
                            l.wp += 1
                        else:
                            break
                    nx_, ny_, w_ = self.lanes[l.rk][l.wp]
                    gx, gy = r[l.wp][0] + nx_ * lane_ * w_, r[l.wp][1] + ny_ * lane_ * w_
            if attack:
                kind, o, ox, oy, orad = attack
                d = dist(l.x, l.y, ox, oy)
                reach = (l.range if l.range else 0) + orad + l.r + 6
                l.a = math.atan2(oy - l.y, ox - l.x)
                if d > reach:
                    gx, gy = ox, oy
                    if kind in ("p", "u", "t") and d > 60:
                        if (self.lframe + l.id) % 3 == 0:  # ligne de vue vérifiée une image sur trois
                            l.blk = not self.nav.los(l.x, l.y, ox, oy)
                        if getattr(l, "blk", False):
                            nxt = self.flow_step((kind, id(o)), ox, oy, l.x, l.y, now)
                            if nxt:
                                gx, gy = nxt
                elif l.atk_cd <= 0:
                    l.atk_cd = l.rate
                    if l.kind == "mutant_spitter":
                        self.fire(l.x, l.y, l.a, 520, (d + 60) / 520, l.dmg, "e", "acid", r=12)
                    elif l.kind == "mutant_artillery":
                        self.lob(l.x, l.y, ox + random.uniform(-40, 40), oy + random.uniform(-40, 40), 1.4, l.dmg * 1.4, 95, "e", "mortar")
                    else:
                        self.ev(e="bite", i=l.id, x=round(ox), y=round(oy))
                        if kind == "p":
                            self.hurt_player(o, l.dmg)
                        elif kind == "t":
                            self.hurt_struct("turret", o["id"], l.dmg)
                        elif kind == "a":
                            self.hurt_larva(o, l.dmg)
                        elif kind == "u":
                            self.hurt_unit(o, l.dmg)
                        elif kind == "gate":
                            self.hurt_struct("gate", o, l.dmg)
                        elif kind == "lab":
                            self.hurt_struct("lab", 0, l.dmg)
            if gx is not None:
                dx, dy = gx - l.x, gy - l.y
                dl = math.hypot(dx, dy) or 1
                nx, ny = l.x + dx / dl * sp * ldt, l.y + dy / dl * sp * ldt
                # murs de glace
                blocked = None
                for w in self.walls.values():
                    if seg_dist(nx, ny, w["x1"], w["y1"], w["x2"], w["y2"]) < l.r + 14:
                        blocked = w
                        break
                if blocked:
                    if l.atk_cd <= 0:
                        l.atk_cd = l.rate
                        self.hurt_struct("wall", blocked["id"], l.dmg)
                else:
                    l.x, l.y = nx, ny
                    l.a = math.atan2(dy, dx)
            # séparation (distances au carré : la racine n'est calculée que pour les larves qui se chevauchent),
            # un pas sur deux pour chaque larve (alternées), avec une poussée double
            px0, py0 = l.x, l.y
            lx, ly, lr = l.x, l.y, l.r
            cx, cy = int(lx // 100), int(ly // 100)
            sep = 0.5 if ldt > dt else 0.0 if (l.id + self.lframe) % 2 else 0.5
            for ix in ((cx - 1, cx, cx + 1) if sep else ()):
                for iy in (cy - 1, cy, cy + 1):
                    cell = grid.get((ix, iy))
                    if not cell:
                        continue
                    for o in cell:
                        dx, dy = lx - o.x, ly - o.y
                        m = lr + o.r
                        if dx >= m or dx <= -m or dy >= m or dy <= -m:
                            continue
                        d2 = dx * dx + dy * dy
                        if 0 < d2 < m * m and o is not l:
                            d = math.sqrt(d2)
                            k = (m - d) * sep / d
                            lx += dx * k
                            ly += dy * k
            l.x = max(0, min(W, lx))
            l.y = max(0, min(H, ly))
            # collisions : inutile si la larve n'a pas bougé depuis sa dernière position validée
            if gx is not None or l.x != px0 or l.y != py0 or getattr(l, "col_ok", None) != (l.x, l.y):
                l.x, l.y = self.col.push(l.x, l.y, l.r, doors)
                l.col_ok = (l.x, l.y)

    def update_projs(self, dt, now):
        grid = self.lg.cells  # cases de 100 px
        for pr in list(self.projs.values()):
            ox_, oy_ = pr.x, pr.y
            pr.x += pr.vx * dt
            pr.y += pr.vy * dt
            pr.life -= dt
            dead = pr.life <= 0
            if not dead:
                for (rx0, ry0, rx1, ry1), segs in BUILDINGS:
                    if rx0 - 30 < pr.x < rx1 + 30 and ry0 - 30 < pr.y < ry1 + 30:
                        if any(seg_cross(ox_, oy_, pr.x, pr.y, *sg) for sg in segs):
                            dead = True
                            if pr.team == "e" and segs is not BUILDINGS[2][1]:  # crachat ennemi sur le labo / le bureau
                                self.hurt_struct("lab", 0, pr.dmg)
                            break
            if pr.team == "p" and not dead:
                # fléchettes du Pharmacologue : touchent les alliés
                if pr.buff is not None:
                    for u in self.units_near(pr.x, pr.y, 30 + pr.r + 16):
                        self.apply_product_unit(u, pr.buff, pr.owner)
                        if pr.evo == "disperse":
                            for u2 in self.units_near(u["x"], u["y"], pr.spread):
                                if u2 is not u:
                                    self.apply_product_unit(u2, pr.buff, pr.owner)
                        dead = True
                        break
                    for q in ([] if dead else self.players.values()):
                        if q.id != pr.owner and q.ok() and dist(q.x, q.y, pr.x, pr.y) < 30 + pr.r:
                            self.apply_product(q, pr.buff, pr.owner)
                            if pr.evo == "disperse":  # le produit gagne les alliés autour
                                for o_ in self.players.values():
                                    if o_ is not q and o_.ok() and dist(o_.x, o_.y, q.x, q.y) < pr.spread:
                                        self.apply_product(o_, pr.buff, pr.owner, safe=True)
                                self.ev(e="boom", x=round(q.x), y=round(q.y), r=round(pr.spread), k=f"pcloud{pr.buff}" if isinstance(pr.buff, int) else "small")
                            dead = True
                            break
                # barils de fluide : un tir les fait détoner
                if not dead and self.barrels:
                    for bl in list(self.barrels):
                        if dist(bl["x"], bl["y"], pr.x, pr.y) < bl["r"] * 0.6:
                            self.detonate_barrel(bl)
                            dead = True
                            break
                # soins alliés
                if not dead and pr.heal:
                    for u in self.units_near(pr.x, pr.y, 30 + pr.r + 16):
                        if u["hp"] < u["max"] and f"u{u['id']}" not in pr.hit:
                            pr.hit.add(f"u{u['id']}")
                            self.heal_unit(u, pr.heal, pr.owner)
                            if not getattr(pr, "chain", 0):
                                dead = True
                            break
                    for q in ([] if dead else self.players.values()):
                        if q.id != pr.owner and q.ok() and q.hp < q.max_hp() and dist(q.x, q.y, pr.x, pr.y) < 30 + pr.r and f"a{q.id}" not in pr.hit:
                            self.heal_player(q, pr.heal, pr.owner)
                            if getattr(pr, "chain", 0):  # Sérum ricochet
                                pr.hit.add(f"a{q.id}")
                                self.chain_proj(pr, q.x, q.y, (o_ for o_ in self.players.values()
                                                               if o_.id != pr.owner and o_.ok() and o_.hp < o_.max_hp() and f"a{o_.id}" not in pr.hit))
                            dead = True
                            break
                if not dead:
                    cx, cy = int(pr.x // 100), int(pr.y // 100)
                    for ix in (cx - 1, cx, cx + 1):
                        for iy in (cy - 1, cy, cy + 1):
                            for l in grid.get((ix, iy), ()):
                                if dead or l.id in pr.hit or l.id not in self.larvae or l.ally_until:
                                    continue
                                if dist(l.x, l.y, pr.x, pr.y) < l.r + pr.r:
                                    pr.hit.add(l.id)
                                    if pr.slow:
                                        self.slow(l, pr.slow, 1.5, pr.owner)
                                    if pr.mark:
                                        l.vuln_until, l.vuln_mul = self.time + 8, 1.4
                                        self.ev(e="fx", k="mark", x=round(l.x), y=round(l.y))
                                    if pr.conv:  # seringue : marque de reprogrammation (6 s)
                                        l.reprog_until, l.reprog_owner = self.time + 8, pr.owner
                                    if pr.evo:
                                        self.proj_evo_hit(pr, l)
                                    self.hurt_larva(l, pr.dmg, pr.owner)
                                    if getattr(pr, "blast", None):  # Munitions explosives : explosion à l'impact
                                        rb_, kb_ = pr.blast
                                        self.aoe(l.x, l.y, rb_, pr.dmg * kb_, pr.owner)
                                        self.ev(e="boom", x=round(l.x), y=round(l.y), r=round(rb_), k="bomblet")
                                    if getattr(pr, "ricochet", 0) and random.random() < pr.ricochet:  # Ricochet du Gunner
                                        nxt = min((o_ for o_ in self.lg.near(l.x, l.y, 280) if o_.id in self.larvae and not o_.ally_until
                                                   and o_.id not in pr.hit and dist(o_.x, o_.y, l.x, l.y) < 280), key=lambda o_: dist(o_.x, o_.y, l.x, l.y), default=None)
                                        if nxt:
                                            rb = self.fire(l.x, l.y, math.atan2(nxt.y - l.y, nxt.x - l.x), 950, 0.4, pr.dmg * 0.7, "p", "bullet", pr.owner)
                                            rb.hit.add(l.id)
                                    if getattr(pr, "chain", 0) and pr.kind == "serum":
                                        self.chain_proj(pr, l.x, l.y, (o_ for o_ in self.larvae.values() if not o_.ally_until and o_.id not in pr.hit))
                                    if len(pr.hit) > pr.pierce:
                                        dead = True
                if not dead:
                    for t in self.towers:
                        if t["hp"] > 0 and tower_dist(t, pr.x, pr.y) < 55 + pr.r and id(t) not in pr.hit:
                            pr.hit.add(id(t))
                            self.hurt_tower(t, pr.dmg, pr.owner)
                            dead = pr.pierce < 50
                            break
                if not dead:
                    b = self.boss
                    if dist(b["x"], b["y"], pr.x, pr.y) < 230 and "boss" not in pr.hit:
                        pr.hit.add("boss")
                        self.hurt_boss(pr.dmg, pr.owner)
                        dead = pr.pierce < 50
            elif pr.team == "e" and not dead:
                if pr.kind == "acid":
                    dead = self.cover_stop(pr, ox_, oy_)
                if not dead and lab_inside(pr.x, pr.y):  # entré par l'ouverture d'un balcon
                    self.hurt_struct("lab", 0, pr.dmg)
                    dead = True
                for i, g in enumerate([] if dead else self.gates):  # les portes arrêtent les crachats (et les encaissent)
                    if g["hp"] > 0 and abs(g["x"] - pr.x) < 160 and abs(g["y"] - pr.y) < 160 and (
                            seg_cross(ox_, oy_, pr.x, pr.y, *g["p1"], *g["p2"]) or seg_dist(pr.x, pr.y, *g["p1"], *g["p2"]) < pr.r + 14):
                        self.hurt_struct("gate", i, pr.dmg)
                        dead = True
                        break
                for q in ([] if dead else self.players.values()):
                    if q.ok() and dist(q.x, q.y, pr.x, pr.y) < PLAYER_R + 2 + pr.r:
                        if not self.watch_dodge(pr, q.x, q.y):
                            self.hurt_player(q, pr.dmg)
                        dead = True
                        break
                if not dead:
                    for u in list(self.units.values()):
                        if abs(u["x"] - pr.x) < 40 and abs(u["y"] - pr.y) < 40 and dist(u["x"], u["y"], pr.x, pr.y) < u["r"] + pr.r:
                            if not self.watch_dodge(pr, u["x"], u["y"]):
                                self.hurt_unit(u, pr.dmg)
                            dead = True
                            break
                if not dead:
                    for tid, t in list(self.turrets.items()):
                        if dist(t["x"], t["y"], pr.x, pr.y) < 26 + pr.r:
                            self.hurt_struct("turret", tid, pr.dmg)
                            dead = True
                            break
                if not dead:
                    for w in list(self.walls.values()):
                        if seg_dist(pr.x, pr.y, w["x1"], w["y1"], w["x2"], w["y2"]) < pr.r + 12:
                            self.hurt_struct("wall", w["id"], pr.dmg)
                            dead = True
                            break
            if dead:
                del self.projs[pr.id]
                self.ev(e="px", id=pr.id, x=round(pr.x), y=round(pr.y))

    def cover_stop(self, pr, ox_, oy_):
        """un crachat qui frôle un obstacle bas (rocher, sacs de sable...) est arrêté 3 fois sur 4 si quelqu'un s'abrite juste derrière"""
        if "cover" in pr.hit:
            return False
        for c in self.cover_grid.get((int(pr.x // 200), int(pr.y // 200)), ()):
            cx, cy, cr, ci = c
            if ci in pr.hit or abs(cx - pr.x) > cr + 40 or abs(cy - pr.y) > cr + 40:
                continue
            if seg_dist(cx, cy, ox_, oy_, pr.x, pr.y) >= cr + pr.r:
                continue
            pr.hit.add(ci)
            sp = math.hypot(pr.vx, pr.vy) or 1
            ux, uy = pr.vx / sp, pr.vy / sp

            def behind(x, y):
                f = (x - cx) * ux + (y - cy) * uy
                return -10 < f < cr + 120 and abs((x - cx) * uy - (y - cy) * ux) < cr + 40
            if any(q.ok() and behind(q.x, q.y) for q in self.players.values()) or any(behind(u["x"], u["y"]) for u in self.units.values()):
                pr.hit.add("cover")  # un seul tirage par crachat, même s'il frôle plusieurs sacs
                if random.random() < 0.75:
                    self.ev(e="fx", k="cover", x=round(pr.x), y=round(pr.y))
                    return True
                return False
        return False

    def on_watch(self, x, y):
        """sur la plate-forme d'une tour de guet (abritée par son garde-corps) ?"""
        for q in self.map["plateaus"]:
            if q.get("kind") == "watch" and not q.get("balcony") and abs(x - q["c"][0]) < q["r"] * 1.3 and abs(y - q["c"][1]) < q["r"] * 1.3 and point_in_poly(x, y, q["poly"]):
                return True
        return False

    def watch_dodge(self, pr, x, y):
        """un crachat qui atteint quelqu'un sur une tour de guet est arrêté par le garde-corps 3 fois sur 4 (un seul tirage par crachat)"""
        if pr.kind != "acid" or "cover" in pr.hit or not self.on_watch(x, y):
            return False
        pr.hit.add("cover")
        if random.random() < 0.75:
            self.ev(e="fx", k="cover", x=round(pr.x), y=round(pr.y))
            return True
        return False

    def in_cover(self, p):
        """le joueur est-il abrité derrière un obstacle bas, face à la menace la plus proche (par défaut : l'est, d'où viennent les larves) ?"""
        if not p.ok() or not getattr(self, "cover_grid", None):
            return False
        if self.on_watch(p.x, p.y):
            return True
        best, bd = None, 750
        for l in self.lg.near(p.x, p.y, 750):
            if l.ally_until or abs(l.x - p.x) > bd or abs(l.y - p.y) > bd:
                continue
            d = dist(l.x, l.y, p.x, p.y) * (0.6 if l.kind == "mutant_spitter" else 1)  # les cracheurs comptent en priorité
            if d < bd:
                best, bd = l, d
        if best:
            dl = dist(best.x, best.y, p.x, p.y) or 1
            ux, uy = (p.x - best.x) / dl, (p.y - best.y) / dl  # sens de vol d'un tir vers le joueur
        else:
            ux, uy = -1.0, 0.0
        gx, gy = int(p.x // 200), int(p.y // 200)
        for c in self.cover_grid.get((gx, gy), ()):
            cx, cy, cr, _ = c
            f = (p.x - cx) * ux + (p.y - cy) * uy
            if -10 < f < cr + 90 and abs((p.x - cx) * uy - (p.y - cy) * ux) < cr + 22:
                return True
        return False

    def build_covers(self, m):
        """obstacles bas qui abritent des crachats : rochers, caisses, sacs de sable, pourtour des tours de guet"""
        cv = [(x, y, round(OBSTACLE_R[k] * sc)) for (k, x, y, sc) in m["deco"] if k in LOW_COVER]
        for (ax, ay, bx, by) in m.get("sandbags", ()):
            n_ = max(1, round(dist(ax, ay, bx, by) / 26))
            cv += [(ax + (bx - ax) * k / n_, ay + (by - ay) * k / n_, SANDBAG_R + 4) for k in range(n_ + 1)]
        for q in m["plateaus"]:
            if q.get("kind") != "watch" or q.get("balcony"):
                continue
            poly, n = q["poly"], len(q["poly"])
            for k in range(n):
                if k in (q["ramp"], (q["ramp"] + 1) % n):
                    continue
                (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]
                cv += [(ax + (bx - ax) * f, ay + (by - ay) * f, 16) for f in (0.25, 0.75)]
        self.cover_grid = {}
        for i, (x, y, r) in enumerate(cv):
            for gx in range(int((x - r - 60) // 200), int((x + r + 60) // 200) + 1):
                for gy in range(int((y - r - 60) // 200), int((y + r + 60) // 200) + 1):
                    self.cover_grid.setdefault((gx, gy), []).append((x, y, r, ("c", i)))

    # ------------------------------------------------------------------ défenses automatiques des murailles
    def sync_defenses(self):
        """active les défenses achetées (la première tourelle de chaque porte est là d'emblée) et leur collision"""
        for d in self.defenses:
            if not d["on"] and (not d["need"] or self.up.get(d["need"], 0) > 0):
                d["on"] = True
                self.col.add_circle((d["x"], d["y"], 36))
                self.nav.block_circle(d["x"], d["y"], 36)  # les mercenaires et les soldats la contournent

    def update_defenses(self, dt, now):
        L = self.threat_lvl
        for d in self.defenses:
            if not d["on"]:
                continue
            d["cd"] -= dt * (d["amp"] if d.get("amp_until", 0) > now else 1)  # amplification du Radiologue
            if d["cd"] > 0:
                continue
            k, rng = d["k"], DEF_RANGE[d["k"]]
            if k == "aa":  # abat les obus de mortier ennemis en vol
                best, bt = None, 1e9
                for b in self.lobs:
                    if b["team"] != "e" or b.get("aa"):
                        continue
                    u = 1 - (b["t"] - now) / b["dur"]
                    if not 0.15 < u < 0.92:
                        continue
                    gx_, gy_ = b["x0"] + (b["x"] - b["x0"]) * u, b["y0"] + (b["y"] - b["y0"]) * u
                    if dist(gx_, gy_, d["x"], d["y"]) < rng and b["t"] - now < bt:
                        best, bt = b, b["t"] - now
                if best:
                    ua = self.up["daa"] - 1  # niveau 1 : installation, puis améliorations
                    d["cd"] = 1.1 / (1 + 0.2 * ua)
                    best["aa"] = True
                    d["a"] = math.atan2(best["y"] - d["y"], best["x"] - d["x"])
                    hit = random.random() < (0.85, 0.9, 0.95, 0.99)[ua]
                    if hit:
                        self.lobs.remove(best)
                    self.ev(e="flak", x=d["x"], y=d["y"], id=best["id"], h=1 if hit else 0)
                else:
                    d["cd"] = 0.2
                continue
            if k == "turret":
                best, bd = None, rng
                for l in self.lg.near(d["x"], d["y"], rng):
                    if l.ally_until or abs(l.x - d["x"]) > bd or abs(l.y - d["y"]) > bd:
                        continue
                    dd = dist(l.x, l.y, d["x"], d["y"])
                    if dd < bd:
                        best, bd = l, dd
                if not best:
                    d["cd"] = 0.25
                    continue
                ut = self.up["dturret"]
                d["cd"] = 0.5 / (1 + 0.2 * ut)
                a = d["a"] = math.atan2(best.y - (d["y"] - 50), best.x - d["x"])
                self.fire(d["x"] + math.cos(a) * 30, d["y"] - 50 + math.sin(a) * 20, a, 1000, rng / 1000 * 1.15, 9 * (1 + 0.12 * (L - 1)) * (1 + 0.3 * ut), "p", "bullet", None, hi=False)
                self.ev(e="dfire", x=d["x"], y=d["y"])
                continue
            # mortier : vise le groupe de larves le plus dense à portée (pas trop près de la muraille)
            cands = [l for l in self.lg.near(d["x"], d["y"], rng) if not l.ally_until and l.id in self.larvae and 260 < dist(l.x, l.y, d["x"], d["y"]) < rng]
            if not cands:
                d["cd"] = 0.5
                continue
            pick = random.sample(cands, min(24, len(cands)))
            best = max(pick, key=lambda l: sum(1 for o in cands if abs(o.x - l.x) < 140 and abs(o.y - l.y) < 140))
            um = self.up["dmortar"] - 1  # niveau 1 : installation, puis améliorations
            d["cd"] = 4.0 / (1 + 0.15 * um)
            d["a"] = math.atan2(best.y - d["y"], best.x - d["x"])
            self.lob(d["x"], d["y"] - 60, best.x + random.uniform(-30, 30), best.y + random.uniform(-30, 30), 1.6, 42 * (1 + 0.1 * (L - 1)) * (1 + 0.3 * um), 115 * (1 + 0.15 * um), "p", "shell")

    def chain_proj(self, pr, x, y, cands):
        """ricochet : un nouveau projectile part du point touché vers la cible suivante la plus proche"""
        nxt = min((c for c in cands if dist(c.x, c.y, x, y) < 420), key=lambda c: dist(c.x, c.y, x, y), default=None)
        if not nxt:
            return
        ang = math.atan2(nxt.y - y, nxt.x - x)
        np_ = self.fire(x + math.cos(ang) * 30, y - 20 + math.sin(ang) * 30, ang, 850, 0.6, pr.dmg * 0.8, "p", pr.kind, pr.owner, heal=pr.heal * 0.8, r=pr.r)
        np_.chain, np_.hit = pr.chain - 1, set(pr.hit)

    def proj_evo_hit(self, pr, l):
        now = self.time
        if pr.evo == "weak":  # Seringue mutagène
            self.slow(l, 0.7, 2.0, pr.owner)
            if not (l.vuln_until > now and l.vuln_mul >= 1.2):
                l.vuln_until, l.vuln_mul = now + 3, 1.2
        elif pr.evo == "incend":  # Balles incendiaires
            self.add_fire(l.x, l.y, pr.spread, pr.owner, force=True, dur=2.0)
        elif pr.evo == "sedate":  # Fléchette sédative
            self.slow(l, 0.3, 3.0, pr.owner)
            self.poison(l, pr.spread, 3, pr.owner)
        elif pr.evo == "odose":  # Surdose ciblée
            self.poison(l, pr.spread, 3, pr.owner)
            l.odose_until, l.odose_by = now + 3.2, pr.owner
        elif pr.evo == "virus":  # Virus mutagène : explose 3 s plus tard (ou à sa mort)
            self.virus.append((l.id, now + 3, pr.owner, pr.spread))
            l.virus_by = pr.owner
            self.ev(e="fx", k="mark", x=round(l.x), y=round(l.y))
        elif pr.evo == "cmd":  # Fusil de commandement
            if not (l.vuln_until > now and l.vuln_mul >= 1.3):
                l.vuln_until, l.vuln_mul = now + 4, 1.3
        elif pr.evo == "spread":  # Contagion : la marque gagne les larves voisines
            near = sorted((o for o in self.larvae.values() if o is not l and not o.ally_until and dist(o.x, o.y, l.x, l.y) < 230),
                          key=lambda o: dist(o.x, o.y, l.x, l.y))[:pr.spread]
            for o in near:
                o.vuln_until, o.vuln_mul = now + 8, 1.4
                o.reprog_until, o.reprog_owner = now + 8, pr.owner
                self.ev(e="fx", k="mark", x=round(o.x), y=round(o.y))

    def update_lobs(self, now):
        rest = []
        for b in self.lobs:
            if now >= b["t"]:
                k = b["kind"]
                if k.startswith("pcloud"):  # nuage du Pharmacologue : applique le produit aux alliés
                    for q in self.players.values():
                        if q.ok() and dist(q.x, q.y, b["x"], b["y"]) < b["r"]:
                            self.apply_product(q, int(k[-1]), b["owner"], safe=True)
                    for u in self.units_near(b["x"], b["y"], b["r"]):
                        self.apply_product_unit(u, int(k[-1]), b["owner"])
                    self.ev(e="boom", x=round(b["x"]), y=round(b["y"]), r=b["r"], k=k)
                    continue
                self.aoe(b["x"], b["y"], b["r"], b["dmg"], b["owner"], stun=b["stun"], team=b["team"])
                self.ev(e="boom", x=round(b["x"]), y=round(b["y"]), r=b["r"], k=k)
                if b.get("vulnslow"):  # Fiole instable : ralentit et affaiblit
                    for l in self.lg.near(b["x"], b["y"], b["r"] + 40):
                        if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, b["x"], b["y"]) < b["r"] + l.r:
                            self.slow(l, 0.55, 4, b["owner"])
                            l.vuln_until, l.vuln_mul = now + 4, max(l.vuln_mul if l.vuln_until > now else 1, 1.25)
                if b.get("poison"):  # Grenade de poison : poison et ralentissement, nuage toxique 3 s
                    for l in self.lg.near(b["x"], b["y"], b["r"] + 40):
                        if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, b["x"], b["y"]) < b["r"] + l.r:
                            self.poison(l, b["poison"], 4, b["owner"])
                            self.slow(l, 0.55, 3, b["owner"])
                    z = Ent()
                    self.zones[z.id] = {"id": z.id, "k": "poison", "x": b["x"], "y": b["y"], "r": b["r"], "until": now + 3,
                                        "pw": b["poison"], "owner": b["owner"], "slow": True}
                if b.get("nails"):  # Grenade à clous : clous projetés tout autour
                    for c_ in range(14):
                        an = c_ * math.pi / 7 + random.uniform(-0.1, 0.1)
                        self.fire(b["x"], b["y"], an, 800, 0.45, b["nails"], "p", "nail", b["owner"], pierce=1)
                if k.startswith("flask"):
                    o = self.players.get(b["owner"])
                    pw_ = (o.power() * (1 + 0.15 * o.t("potency"))) if o else 1
                    if k == "flaskall":
                        for c in (0, 1, 2):
                            self.make_puddle(b["x"] + 30 * math.cos(c * 2.1), b["y"] + 30 * math.sin(c * 2.1), c, b["owner"], pw_)
                    else:
                        self.make_puddle(b["x"], b["y"], int(k[-1]), b["owner"], pw_)
                elif k == "cluster":  # Grenade à fragmentation : 6 sous-munitions
                    for i in range(6):
                        an = i * math.pi / 3 + random.uniform(-0.3, 0.3)
                        rr = random.uniform(90, 170)
                        self.lob(b["x"], b["y"], b["x"] + math.cos(an) * rr, b["y"] + math.sin(an) * rr * 0.85, 0.35 + random.uniform(0, 0.2), b["dmg"] * 0.45, 80, "p", "bomblet", b["owner"])
                elif b.get("demo"):  # Charge de démolition : dégâts doublés contre les tours
                    for t_ in self.towers:
                        if t_["hp"] > 0 and dist(t_["x"], t_["y"], b["x"], b["y"]) < b["r"] + 60:
                            self.hurt_tower(t_, b["dmg"], b["owner"])
                elif k == "cryonade" and b.get("blizz"):  # Bombe glaciaire : blizzard à l'impact
                    z = Ent()
                    self.zones[z.id] = {"id": z.id, "k": "blizzard", "x": b["x"], "y": b["y"], "r": 200, "until": now + 4, "pw": b["blizz"], "owner": b["owner"]}
                elif k == "firework":
                    o = self.players.get(b["owner"])
                    self.add_fire(b["x"], b["y"], 14 * (o.power() if o else 1), b["owner"])
                elif k == "molotov":
                    o = self.players.get(b["owner"])
                    dps = 16 * (o.power() * (1 + 0.2 * o.t("combust")) if o else 1)
                    self.add_fire(b["x"], b["y"], dps, b["owner"], force=True, dur=6)
                    for i in range(6):
                        an = i * math.pi / 3 + random.uniform(-0.3, 0.3)
                        self.add_fire(b["x"] + math.cos(an) * 75, b["y"] + math.sin(an) * 55, dps, b["owner"], force=True, dur=5 + random.uniform(0, 1.5))
                if b["team"] == "p":
                    for bl in list(self.barrels):
                        if dist(bl["x"], bl["y"], b["x"], b["y"]) < bl["r"] + b["r"]:
                            self.detonate_barrel(bl)
            else:
                rest.append(b)
        self.lobs = rest

    def update_towers(self, dt, now):
        L = self.threat_lvl
        for t in self.towers:
            if t["hp"] <= 0:
                continue
            t["cd"] -= dt
            if t["cd"] > 0:
                continue
            best, bd = None, 600
            for p in self.players.values():
                if p.targetable():
                    d = dist(p.x, p.y, t["x"], t["y"])
                    if d < bd:
                        best, bd = p, d
            for tu in self.turrets.values():
                d = dist(tu["x"], tu["y"], t["x"], t["y"])
                if d < bd:
                    best, bd = tu, d
            for un in self.units.values():
                if abs(un["x"] - t["x"]) < bd and abs(un["y"] - t["y"]) < bd:
                    d = dist(un["x"], un["y"], t["x"], t["y"])
                    if d < bd:
                        best, bd = un, d
            if best:
                bx, by = (best.x, best.y) if isinstance(best, Player) else (best["x"], best["y"])
                a = math.atan2(by - t["y"] + 60, bx - t["x"])
                t["cd"] = 1.15
                self.ev(e="tw", i=t["i"])
                dmg = 16 * (1 + 0.1 * (L - 1)) * (1 + 0.2 * t["i"])
                if t.get("jam", 0) > now:
                    a += random.uniform(-0.5, 0.5)
                for da in ((-0.12, 0, 0.12) if t["i"] >= 5 else (0,)):
                    self.fire(t["x"], t["y"] - 60, a + da, 600, 1.15, dmg, "e", "tower", r=14)
                if t["i"] >= 3 and random.random() < 0.35:
                    self.lob(t["x"], t["y"] - 60, bx, by, 1.3, dmg * 1.5, 90, "e", "mortar")
            else:
                t["cd"] = 0.3

    def update_boss(self, dt, now):
        b = self.boss
        near = [p for p in self.players.values() if p.targetable() and dist(p.x, p.y, b["x"], b["y"]) < 1200]
        if not near:
            return
        if not b["awake"]:
            b["awake"] = True
            self.announce("La Reine Larve s'éveille…", "#c78bff", "boss_roar")
        enraged = b["hp"] < b["max"] * 0.4
        L = self.threat_lvl
        # défense rapprochée : jet d'eau en cône vers le joueur le plus proche, qui repousse loin (indépendant des attaques)
        close = [p for p in near if dist(p.x, p.y, b["x"], b["y"]) < 620]
        if close and now >= b.get("water_at", 0):
            b["water_at"] = now + (2.6 if enraged else 3.8)
            tgt = min(close, key=lambda p: dist(p.x, p.y, b["x"], b["y"]))
            ox, oy = b["x"] - 120, b["y"]
            a0 = math.atan2(tgt.y - oy, tgt.x - ox)
            for p in near:
                d_ = dist(p.x, p.y, ox, oy)
                if d_ < 760 and abs(angdiff(math.atan2(p.y - oy, p.x - ox), a0)) < 0.5:
                    pa = math.atan2(p.y - oy, p.x - ox)
                    sp = 1500 * (1 - 0.4 * d_ / 760)
                    p.dash = (math.cos(pa) * sp, math.sin(pa) * sp, now + 0.38, 0)  # repoussé, sans pouvoir résister
                    self.hurt_player(p, 10 * (1 + 0.08 * L))
            self.ev(e="cone", id=-1, x=round(ox), y=round(oy + 30), a=round(a0, 2), r=760, w=0.5, k="water")
            self.ev(e="snd", s="spit", x=b["x"], y=b["y"])
        b["cd"] -= dt
        if b["cd"] > 0:
            return
        b["cd"] = (2.2 if enraged else 3.0)
        pat = b["pattern"] % 4
        b["pattern"] += 1
        if pat == 3 and not close:  # couronne de projectiles : seulement quand on l'approche
            pat = 0
        self.ev(e="ba", k=min(pat, 2))
        if pat == 3:  # couronne : projectiles dans toutes les directions (deux vagues décalées si enragée)
            n = 18
            for w_ in range(2 if enraged else 1):
                for i in range(n):
                    self.fire(b["x"] - 60, b["y"], (i + 0.5 * w_) * 2 * math.pi / n, 480 - 90 * w_, 2.4, 18 * (1 + 0.08 * L), "e", "acid", r=15)
            self.ev(e="snd", s="spit", x=b["x"], y=b["y"])
        elif pat == 0:
            tgt = random.choice(near)
            a0 = math.atan2(tgt.y - b["y"], tgt.x - b["x"])
            n = 9 if enraged else 7
            for i in range(n):
                self.fire(b["x"] - 120, b["y"], a0 + (i - n // 2) * 0.13, 560, 2.2, 22 * (1 + 0.08 * L), "e", "acid", r=16)
            self.ev(e="snd", s="spit", x=b["x"], y=b["y"])
        elif pat == 1:
            for p in near:
                for _ in range(2 if enraged else 1):
                    self.lob(b["x"], b["y"], p.x + random.uniform(-90, 90), p.y + random.uniform(-90, 90), 1.5, 40 * (1 + 0.08 * L), 120, "e", "mortar")
        else:
            for _ in range(4 if not enraged else 7):
                k = random.choice(list(larva_weights(L)))
                self.spawn_larva(k, None, b["x"] - 250 + random.uniform(-80, 80), b["y"] + random.uniform(-250, 250))
            self.ev(e="snd", s="boss_roar", x=b["x"], y=b["y"])

    def buy(self, p, item_id):
        it = next((x for x in SHOP_ITEMS if x["id"] == item_id), None)
        if not it or self.phase != "play":
            return
        if not (shop_inside(p.x, p.y) and dist(p.x, p.y, *VENDOR) < VENDOR_R + 60):
            return
        lvl = self.up[item_id]
        if lvl >= len(it["cost"]) or self.credits < it["cost"][lvl]:
            return
        if it.get("req") and self.up[it["req"][0]] < it["req"][1]:  # arbre d'achat : branche pas encore ouverte
            return
        self.credits -= it["cost"][lvl]
        self.up[item_id] = lvl + 1
        if item_id in ("dmore", "daa", "dmortar"):
            self.sync_defenses()
        if item_id == "gates":
            for g in self.gates:
                g["max"] = round(g["max"] * 1.4)
                g["hp"] = g["max"]
        elif item_id == "recruits":
            for (x, y) in list(self.map["guards"]):
                self.add_guard(x + 30, y + 16)
        elif item_id == "goo":
            for (x, y) in self.goo_spots[lvl * 2: lvl * 2 + 2]:
                self.goo.append((x, y, 125))
        elif item_id == "mercs":
            self.spawn_merc(lvl)
        self.announce(f"{p.name} achète : {it['name']}" + (f" (niv. {lvl + 1})" if len(it["cost"]) > 1 and item_id != "mercs" else ""), "#7dff8a", "build")

    def spawn_merc(self, k):
        humans = [q for q in self.players.values() if not getattr(q, "ai", False)]
        q = Player(MERC_NAMES[k % len(MERC_NAMES)], MERC_CLASSES[k % len(MERC_CLASSES)])
        q.ai = True
        q.ai_route = k % 3
        q.ai_wp = 0
        q.ai_retreat = False
        q.ai_think = 0
        q.ai_off = ((k % 6) - 2.5) * 36  # écart latéral sur le chemin : ils ne s'empilent plus
        q.ai_chk = (0, 0, 0)  # (x, y, instant) : détection de blocage
        q.ai_dodge = None
        avg = sum(h.lvl for h in humans) / max(1, len(humans))
        # les mercenaires commencent niveau 1 et gagnent de l'expérience comme les joueurs
        self.players[q.id] = q
        broadcast(self.roster())

    def update_allies(self, dt, now):
        order = ["l0p", "r0", "pow", "vit", "aspd", "a1", "spd", "cdr", "sight", "crit", "armor", "healp", "slowp", "turrets",
                 "ventil", "combust", "potency", "reprog", "dosage", "antenna", "effectifs", "a2", "perfo", "robust", "ricochet", "regen", "autoaim", "precis", "parry", "critm", "a3",
                 "r0p", "a1p", "a2p", "a3p", "r0m", "a1m", "a2m", "a3m", "evoR", "evoL", "vit", "pow"]
        for p in self.players.values():
            if not getattr(p, "ai", False):
                continue
            if p.points > 0:
                tree = tree_of(p.cls)
                # d'abord le premier rang de chaque talent (pour monter dans l'arbre), ensuite les rangs suivants
                if not hasattr(p, "ai_pick"):  # choix de sorts tiré au hasard, une fois pour toutes (touches 1 à 3 et clic droit)
                    p.ai_pick = {k: random.random() < 0.5 for k in ("1", "2", "3", "R")}
                mine = [ai_swap(tid, p.ai_pick, tree) for tid in order]
                pick = next((tid for tid in mine if tid in tree and p.t(tid) == 0 and tal_ok(p, tree[tid])), None)                     or next((tid for tid in [ai_swap(t_, p.ai_pick, tree) for t_ in AI_UPGRADES] + mine if tid in tree and tal_ok(p, tree[tid])), None)
                if pick:
                    p.talents[pick] = p.t(pick) + 1
                    p.points -= 1
            if not p.ok():
                p.keys, p.lmb = 0, False
                continue
            p.ai_think -= dt
            if p.ai_think > 0:
                continue
            p.ai_think = 0.15
            path = self.ally_paths[p.ai_route]
            # front : on avance jusqu'à ~700 px de la prochaine tour ennemie encore debout (jusqu'au rivage s'il n'y en a plus)
            live = [t["x"] for t in self.towers if t["hp"] > 0]
            front = min(live) - 500 if live else SHORE_X - 500
            cap = max(self.ally_caps[p.ai_route], max((i for i, q in enumerate(path) if q[0] < front), default=0))

            def wpt(i):  # point de passage décalé sur le côté (hors du labo), propre à chaque mercenaire
                if i < 4:
                    return path[i]
                a_, b_ = path[i - 1], path[min(len(path) - 1, i + 1)]
                dx_, dy_ = b_[0] - a_[0], b_[1] - a_[1]
                dl_ = math.hypot(dx_, dy_) or 1
                o_ = getattr(p, "ai_off", 0)
                q_ = (path[i][0] - dy_ / dl_ * o_, path[i][1] + dx_ / dl_ * o_)
                # sur un pont ou contre un obstacle, le décalage tomberait dans l'eau : on reste au milieu du chemin
                return q_ if self.nav.free_at(*q_) and self.nav.los(path[i][0], path[i][1], *q_) else path[i]
            frac = p.hp / p.max_hp()
            if frac < 0.35:
                p.ai_retreat = True
            elif frac > 0.95:
                p.ai_retreat = False
            tgt, bd = None, 520
            for l in self.lg.near(p.x, p.y, 520):
                if l.ally_until or l.id not in self.larvae:
                    continue
                if abs(l.x - p.x) < bd and abs(l.y - p.y) < bd:
                    d = dist(l.x, l.y, p.x, p.y)
                    if d < bd:
                        tgt, bd = l, d
            # soutien : relever les alliés à terre ; le Biomédic soigne en priorité les blessés
            mate = None
            downs = [q for q in self.players.values() if q is not p and q.state == "down" and dist(q.x, q.y, p.x, p.y) < (900 if p.cls == "healer" else 550)]
            if downs and (not p.ai_retreat or p.cls == "healer"):
                mate = min(downs, key=lambda q: dist(q.x, q.y, p.x, p.y))
            heal_t = None
            if p.cls == "healer":
                hurt = [q for q in self.players.values() if q is not p and q.ok() and q.hp < q.max_hp() * 0.9 and dist(q.x, q.y, p.x, p.y) < 750]
                if hurt:
                    heal_t = min(hurt, key=lambda q: q.hp / q.max_hp())
            twr = None
            if not tgt and not p.ai_retreat and not mate:
                tws = [t for t in self.towers if t["hp"] > 0 and dist(t["x"], t["y"], p.x, p.y) < 1000]
                if tws:
                    twr = min(tws, key=lambda t: dist(t["x"], t["y"], p.x, p.y))
            goal = None
            if p.ai_retreat:
                if dist(p.x, p.y, *wpt(p.ai_wp)) < 60 and p.ai_wp > 0:
                    p.ai_wp -= 1
                goal = wpt(p.ai_wp)
            elif tgt and bd < (150 if p.cls != "tank" else 60):
                if p.ai_wp > 0 and dist(p.x, p.y, *wpt(p.ai_wp - 1)) < 80:
                    p.ai_wp -= 1
                goal = wpt(max(0, p.ai_wp - 1))  # recule un peu
            elif not tgt or p.cls == "tank":
                p.ai_wp = min(p.ai_wp, len(path) - 1)
                if dist(p.x, p.y, *wpt(p.ai_wp)) < 60 and p.ai_wp < cap:
                    p.ai_wp += 1
                elif p.ai_wp > cap:  # une tour a été reconstruite / route plus courte : on recule
                    p.ai_wp -= 1
                goal = wpt(p.ai_wp) if not (tgt and p.cls == "tank") else (tgt.x, tgt.y)
            if mate:
                md = dist(mate.x, mate.y, p.x, p.y)
                if p.cls == "healer" and md < 420:
                    self.use(p, 4, mate.x, mate.y)  # ange gardien (si le talent est pris)
                goal = (mate.x, mate.y) if md > 45 else None  # rester à côté le relève
            elif heal_t and dist(heal_t.x, heal_t.y, p.x, p.y) > 430:
                goal = (heal_t.x, heal_t.y)
            elif twr:
                # se placer à portée de tir de la tour (au contact pour l'Autoclave), du côté d'où l'on vient
                td = dist(twr["x"], twr["y"], p.x, p.y) or 1
                stand = 150 if p.cls == "tank" else 430
                ux, uy = (p.x - twr["x"]) / td, (p.y - twr["y"]) / td
                goal = (twr["x"] + ux * stand, twr["y"] + uy * stand) if td > stand + 40 else None
            # blocage : s'il n'a presque pas bougé en 1,5 s alors qu'il a un but, il fait un pas de côté
            cx_, cy_, ct_ = getattr(p, "ai_chk", (p.x, p.y, now))
            if now - ct_ > 1.5:
                if goal and dist(goal[0], goal[1], p.x, p.y) > 70 and dist(cx_, cy_, p.x, p.y) < 25:
                    ang = math.atan2(goal[1] - p.y, goal[0] - p.x) + random.choice((-1.3, 1.3))
                    p.ai_dodge = (p.x + math.cos(ang) * 120, p.y + math.sin(ang) * 120, now + 0.8)
                p.ai_chk = (p.x, p.y, now)
            dg = getattr(p, "ai_dodge", None)
            if dg and now < dg[2]:
                goal = (dg[0], dg[1])
            if goal:
                goal = self.nav_goal(p, goal, now)
            keys = 0
            if goal:
                dx, dy = goal[0] - p.x, goal[1] - p.y
                if abs(dx) > 18: keys |= 8 if dx > 0 else 2
                if abs(dy) > 18: keys |= 4 if dy > 0 else 1
            p.keys = keys
            if heal_t:
                hf = heal_t.hp / heal_t.max_hp()
                p.mx, p.my, p.lmb = heal_t.x, heal_t.y - GUN_H * 0.5, True  # sérum sur l'allié
                if dist(heal_t.x, heal_t.y, p.x, p.y) < 600:
                    if hf < 0.45 and not p.alt_on(1):
                        self.use(p, 2, heal_t.x, heal_t.y)  # bulle
                    if hf < 0.7:
                        self.use(p, 1, heal_t.x, heal_t.y)  # zone de soin
                    if not p.alt_on(2) and sum(1 for q in self.players.values() if q.ok() and q.hp < q.max_hp() * 0.7 and dist(q.x, q.y, p.x, p.y) < 380) >= 2:
                        self.use(p, 3, p.x, p.y)  # soin de groupe
            elif tgt and not p.ai_retreat:
                p.mx, p.my, p.lmb = tgt.x, tgt.y, True
                if random.random() < 0.04:
                    self.use(p, random.choice([1, 2, 3, 4]), tgt.x, tgt.y)
            elif twr:
                p.mx, p.my = twr["x"], twr["y"] - 30
                p.lmb = dist(twr["x"], twr["y"], p.x, p.y) < (220 if p.cls == "tank" else 640)
                if p.lmb and random.random() < 0.04:
                    self.use(p, random.choice([1, 2, 3, 4]), twr["x"], twr["y"])
            else:
                p.lmb = False
                if goal:
                    p.mx, p.my = goal

    def nav_goal(self, p, goal, now):
        return self.nav_toward(p.__dict__, "ai_nav", p.x, p.y, goal, now)

    def nav_toward(self, store, key, x, y, goal, now):
        """but intermédiaire : tout droit si la voie est libre, sinon le prochain point d'un chemin A* (gardé 2 s).
        store : dictionnaire où garder le chemin (attributs d'un joueur, ou le soldat lui-même)"""
        nv = self.nav
        if nv.los(x, y, goal[0], goal[1]):
            store[key] = None
            return goal
        st = store.get(key)
        if not st or dist(st[0][0], st[0][1], goal[0], goal[1]) > 90 or now - st[2] > 2.0 or not st[1]:
            if getattr(self, "path_budget", 1) <= 0:  # trop de recherches ce pas-ci : on garde l'ancien chemin (ou tout droit)
                if not st or not st[1]:
                    return goal
            else:
                self.path_budget -= 1
                st = store[key] = [goal, nv.path(x, y, goal[0], goal[1], 4000), now]
        pts = st[1]
        if not pts:
            return goal
        while len(pts) > 1 and dist(x, y, *pts[0]) < 24:
            pts.pop(0)
        for i in range(min(len(pts), 12) - 1, 0, -1):
            if nv.los(x, y, *pts[i]):
                return pts[i]
        return pts[0]

    def update_turrets(self, dt, now):
        for t in list(self.turrets.values()):
            if t.get("until") and now > t["until"]:  # Méga-tourelle temporaire
                del self.turrets[t["id"]]
                self.ev(e="boom", x=round(t["x"]), y=round(t["y"]), r=60, k="small")
                continue
            t["cd"] -= dt
            if t["cd"] > 0:
                continue
            best, bd = None, 470
            for l in self.lg.near(t["x"], t["y"], 470):
                if l.ally_until or l.id not in self.larvae:
                    continue
                d = dist(l.x, l.y, t["x"], t["y"])
                if d < bd:
                    best, bd = (l.x, l.y), d
            if not best:
                for tw in self.towers:
                    if tw["hp"] > 0:
                        d = dist(tw["x"], tw["y"], t["x"], t["y"])
                        if d < bd:
                            best, bd = (tw["x"], tw["y"]), d
            if best:
                a = math.atan2(best[1] - t["y"], best[0] - t["x"])
                t["a"] = a
                t["cd"] = 0.38 / (3 if t.get("over", 0) > now else 1)
                if t.get("heavy"):  # Tourelle lourde : tir double
                    for da in (-0.07, 0.07):
                        self.fire(t["x"] + math.cos(a) * 20, t["y"] - 14 + math.sin(a) * 20, a + da, 900, 0.6, 9 * t["pw"] * t["heavy"], "p", "nail", t["owner"], hi=t.get("hi"))
                else:
                    self.fire(t["x"] + math.cos(a) * 20, t["y"] - 14 + math.sin(a) * 20, a, 900, 0.6, 9 * t["pw"], "p", "nail", t["owner"], hi=t.get("hi"))
                self.ev(e="tf", i=t["id"])
            else:
                t["cd"] = 0.25

    def update_gates(self, dt, now):
        for i, g in enumerate(self.gates):
            want = g["hp"] > 0 and (any(q.state != "dead" and dist(q.x, q.y, g["x"], g["y"]) < 190 for q in self.players.values())
                                    or any(abs(u["x"] - g["x"]) < 190 and abs(u["y"] - g["y"]) < 190 and dist(u["x"], u["y"], g["x"], g["y"]) < 190
                                           for u in self.units.values()))  # les soldats du gérant aussi
            if want and not g["want"]:
                self.ev(e="snd", s="gate_open", x=g["x"], y=g["y"])
            g["want"] = want
            g["open"] = max(0.0, min(1.0, g["open"] + (dt * 2.5 if want else -dt * 2)))

    def field_bonus(self, q):
        """Champ d'adrénaline : bonus de dégâts et de cadence d'un joueur qui se tient dans le champ d'un Biomédic"""
        b = 0
        for z in self.zones.values():
            if z["k"] == "adren" and abs(q.x - z["x"]) < z["r"] and dist(q.x, q.y, z["x"], z["y"]) < z["r"]:
                b = max(b, z["pw"])
        return b

    def infect(self, l, o, now):
        """Épidémie : la larve tombe malade 3 s (léger poison) ; si elle meurt malade, elle explose"""
        l.sick_until, l.sick_by = now + 3, o.id
        self.poison(l, 5 * o.power(), 3, o.id)

    def poison(self, l, dps, dur, owner):
        """empoisonne une larve : dégâts continus (le plus fort poison en cours l'emporte)"""
        now = self.time
        if l.poison_until <= now or dps >= l.poison_dps:
            l.poison_dps, l.poison_owner = dps, owner
        l.poison_until = max(l.poison_until, now + dur)
        self.poisoned.add(l.id)

    def virus_pop(self, lid, x, y):
        """Virus mutagène : explosion (à l'échéance ou à la mort de la larve)"""
        for v in [v for v in self.virus if v[0] == lid]:
            self.virus.remove(v)
            o = self.players.get(v[2])
            R = 140 * (1 + 0.12 * (o.t("r1m") if o else 0))
            self.virus_q.append((x, y, R, v[3], v[2]))

    def update_misc(self, dt, now):
        # Virus mutagène : incubations terminées, puis explosions en attente
        if self.virus:
            for v in [v for v in self.virus if v[1] <= now]:
                l = self.larvae.get(v[0])
                if l:
                    l.virus_by = None
                    self.virus_pop(v[0], l.x, l.y)
                else:
                    self.virus.remove(v)
        if self.virus_q:
            q_, self.virus_q = self.virus_q, []
            for (x_, y_, R, d_, oid) in q_:
                self.aoe(x_, y_, R, d_, oid)
                self.ev(e="boom", x=round(x_), y=round(y_), r=round(R), k="acidcloud")
        # Surdose ciblée : nuage du produit chargé autour de la larve morte
        if self.odose_queue:
            q_, self.odose_queue = self.odose_queue, []
            for (x_, y_, oid) in q_:
                o = self.players.get(oid)
                if o:
                    self.lob(x_, y_, x_, y_, 0.1, 0, 200 * (1 + 0.2 * o.t("b3m")), "p", f"pcloud{o.product}", oid)
        # Épidémie : explosions des larves mortes malades (la contagion peut s'enchaîner)
        q_, self.epi_queue = self.epi_queue, []
        for (x_, y_, oid) in q_:
            o = self.players.get(oid)
            if not o:
                continue
            r_ = 110 * (1 + 0.15 * o.t("b3p"))
            self.ev(e="fx", k="epidemic", x=round(x_), y=round(y_), r=round(r_))
            near = [l for l in self.lg.near(x_, y_, r_ + 40) if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, x_, y_) < r_ + l.r]
            for l in near:
                self.infect(l, o, now)
            self.aoe(x_, y_, r_, 25 * o.power() * (1 + 0.25 * o.t("b3p")), oid)
        # Soin de groupe : impulsions en attente
        if self.pulses:
            rest = []
            for u_ in self.pulses:
                o = self.players.get(u_["owner"])
                if u_["t"] > now:
                    rest.append(u_)
                elif o and o.ok():
                    hk = u_["f"] * o.heal_power() / o.power()
                    for q in self.players.values():
                        if q.ok() and dist(q.x, q.y, o.x, o.y) < u_["r"]:
                            self.heal_player(q, q.max_hp() * hk, o.id)
                    for un in self.units_near(o.x, o.y, u_["r"]):
                        self.heal_unit(un, un["max"] * hk, o.id)
                    self.ev(e="fx", k="groupheal", x=round(o.x), y=round(o.y), r=round(u_["r"]))
            self.pulses = rest
        # Traînée toxique : un dépôt de poison tous les 40 px
        for q in self.players.values():
            if q.toxic_until > now:
                if dist(q.x, q.y, *q.toxic_drop) > 40:
                    q.toxic_drop = (q.x, q.y)
                    z = Ent()
                    self.zones[z.id] = {"id": z.id, "k": "poison", "x": q.x, "y": q.y, "r": 55, "until": now + 3, "pw": q.toxic_k, "owner": q.id}
        # larves empoisonnées
        for lid in list(self.poisoned):
            l = self.larvae.get(lid)
            if not l or l.poison_until <= now:
                self.poisoned.discard(lid)
                continue
            l.hp -= l.poison_dps * dt
            l.poison_acc += l.poison_dps * dt
            if now >= l.poison_tick or l.hp <= 0:  # chiffres de dégâts du poison : un « tick » toutes les 0,5 s
                if l.poison_acc >= 0.5:
                    self.ev(e="dmg", i=l.id, o=l.poison_owner, x=round(l.x), y=round(l.y - l.r), v=round(l.poison_acc), c=4)
                l.poison_acc, l.poison_tick = 0, now + 0.5
            if l.hp <= 0:
                self.hurt_larva(l, 0.01, l.poison_owner)
        for z in list(self.zones.values()):
            if z["until"] < now:
                del self.zones[z["id"]]
                continue
            if z["k"] in ("adren", "iv", "steamzone"):  # zones qui suivent un joueur
                o = self.players.get(z["follow"])
                if not o or not o.ok():
                    del self.zones[z["id"]]
                    continue
                z["x"], z["y"] = o.x, o.y
                if z["k"] == "iv":  # Perfusion : le lien casse si l'on s'éloigne
                    src = self.players.get(z["owner"])
                    if not src or not src.ok() or dist(src.x, src.y, o.x, o.y) > 650 + 150 * src.t("b1m"):
                        del self.zones[z["id"]]
                        if src:
                            src.iv_until = 0
                        continue
                    h = o.max_hp() * 0.04 * src.iv_k * dt
                    self.heal_player(o, h, src.id)
                    for att in ("fx_adren", "fx_ster", "fx_anest"):  # les produits ne s'épuisent pas
                        if getattr(o, att) > now:
                            setattr(o, att, getattr(o, att) + dt)
                elif z["k"] == "steamzone" and now >= z["next"]:  # Nuage brûlant
                    z["next"] = now + 0.25
                    for l in list(self.lg.near(z["x"], z["y"], z["r"] + 40)):
                        if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, z["x"], z["y"]) < z["r"] + l.r:
                            self.slow(l, 0.6, 0.5, z["owner"])
                            self.hurt_larva(l, z["pw"] * 0.25, z["owner"])
            elif z["k"] == "laugh" and now >= z["next"]:  # Gaz hilarant : les larves titubent et se blessent entre elles
                z["next"] = now + 0.5
                inside = [l for l in self.lg.near(z["x"], z["y"], z["r"] + 40) if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, z["x"], z["y"]) < z["r"] + l.r]
                for l in inside:
                    self.slow(l, 0.35, 0.7, z["owner"])
                    other = [o_ for o_ in inside if o_ is not l and dist(o_.x, o_.y, l.x, l.y) < 140]
                    if other:
                        tgt = random.choice(other)
                        if tgt.id in self.larvae:
                            self.hurt_larva(tgt, max(4, l.dmg) * 0.6 * z["pw"], z["owner"])
            elif z["k"] == "flare":  # fusée éclairante : marque les larves (+25 % de dégâts de feu)
                for l in self.lg.near(z["x"], z["y"], z["r"] + 40):
                    if dist(l.x, l.y, z["x"], z["y"]) < z["r"] + l.r:
                        l.flare_until = now + 0.3
            elif z["k"] == "firenado":  # tornade de feu : avance vers sa cible, aspire et brûle
                dx, dy = z["tx"] - z["x"], z["ty"] - z["y"]
                d = math.hypot(dx, dy)
                if d > 5:
                    st = min(d, 120 * dt)
                    z["x"], z["y"] = z["x"] + dx / d * st, z["y"] + dy / d * st
                R, pull = z["r"], z["r"] * 2.2
                hit = now >= z["next"]
                if hit:
                    z["next"] = now + 0.25
                for l in list(self.lg.near(z["x"], z["y"], pull + 40)):
                    if l.ally_until or l.id not in self.larvae:
                        continue
                    d = dist(l.x, l.y, z["x"], z["y"])
                    if 20 < d < pull and l.kind not in ("mutant_brute", "mutant_artillery") and not getattr(l, "elite", 0):
                        f_ = min(1, 160 * dt / d)
                        l.x, l.y = l.x - (l.x - z["x"]) * f_, l.y - (l.y - z["y"]) * f_
                    if hit and d < R + l.r:
                        self.hurt_larva(l, z["pw"] * 0.25 * (1.25 if l.flare_until > now else 1), z["owner"])
                if hit and dist(self.boss["x"], self.boss["y"], z["x"], z["y"]) < R + 200:
                    self.hurt_boss(z["pw"] * 0.25, z["owner"])
                if now >= z["drop"]:
                    z["drop"] = now + 0.4
                    self.ground_fire(z["x"], z["y"], z["pw"] * 0.25, z["owner"])
            elif z["k"] == "poison":
                for l in self.lg.near(z["x"], z["y"], z["r"] + 40):
                    if l.id in self.larvae and not l.ally_until and dist(l.x, l.y, z["x"], z["y"]) < z["r"] + l.r:
                        self.poison(l, z["pw"], 1.5, z["owner"])
                        if z.get("slow"):
                            self.slow(l, 0.55, 0.5, z["owner"])
            elif z["k"] == "heal":
                if z.get("sanct"):
                    for q in self.players.values():
                        if q.state == "down" and dist(q.x, q.y, z["x"], z["y"]) < z["r"]:
                            q.revive += dt
                for u in self.units_near(z["x"], z["y"], z["r"]):
                    u["hp"] = min(u["max"], u["hp"] + z["pw"] * dt)
                for q in self.players.values():
                    if q.ok() and dist(q.x, q.y, z["x"], z["y"]) < z["r"]:
                        h = min(z["pw"] * dt, q.max_hp() - q.hp)
                        if h > 0:
                            q.hp += h
                            if z["owner"] in self.players:
                                self.players[z["owner"]].heal_done += h
            elif z["k"] == "blizzard":
                for l in list(self.larvae.values()):
                    if dist(l.x, l.y, z["x"], z["y"]) < z["r"]:
                        self.slow(l, 0.45, 0.5, z["owner"])
                        l.hp -= z["pw"] * dt
                        if l.hp <= 0:
                            self.hurt_larva(l, 0.01, z["owner"])
        for w in list(self.walls.values()):
            if w["until"] < now:
                del self.walls[w["id"]]
                self.ev(e="shatter", x=(w["x1"] + w["x2"]) / 2, y=(w["y1"] + w["y2"]) / 2)
        for m in list(self.mines.values()):
            if m["arm"] > now:
                continue
            for l in self.lg.near(m["x"], m["y"], 100):
                if l.id in self.larvae and dist(l.x, l.y, m["x"], m["y"]) < 55 + l.r:
                    del self.mines[m["id"]]
                    self.aoe(m["x"], m["y"], 150, m["dmg"], m["owner"])
                    self.ev(e="boom", x=round(m["x"]), y=round(m["y"]), r=150, k="grenade")
                    break

    # ------------------------------------------------------------------ réseau
    def roster(self):
        return {"t": "roster", "players": [
            {"id": p.id, "name": p.name, "cls": p.cls, "off": p.disc_t is not None, "ai": bool(getattr(p, "ai", False))} for p in self.players.values()], "phase": self.phase}

    @staticmethod
    def rbuf(o, now):
        """bits des émetteurs du Radiologue sur une unité ou une défense : 1 amplification, 2 protection"""
        return (1 if o.get("amp_until", 0) > now else 0) | (2 if o.get("rdr_until", 0) > now else 0)

    def ubuf(self, u, now):
        """bits d'état d'un soldat : 1 amplification, 2 protection (Radiologue), 4 bouclier, 8 stéroïdes, 16 adrénaline, 32 anesthésiant"""
        b = self.rbuf(u, now)
        if u.get("shield_until", 0) > now and u.get("shield_hp", 0) > 0: b |= 4
        if u.get("ster_until", 0) > now: b |= 8
        if u.get("adren_until", 0) > now: b |= 16
        if u.get("anest_until", 0) > now: b |= 32
        return b

    def snapshot(self):
        now = self.time
        ps = []
        for p in self.players.values():
            f = 0
            if p.shield_until > now and p.shield_hp > 0: f |= 1
            if p.dr_until > now: f |= 2
            if p.burst_until > now: f |= 4
            if p.dash: f |= 8
            if p.high: f |= 16
            if p.high and self.col.high_level(p.x, p.y) >= 2: f |= 524288  # tour sur une falaise : hauteurs cumulées
            if p.inside: f |= 32
            if p.fx_adren > now or p.fx_serum > now: f |= 64
            if p.fx_ster > now or p.fx_serum > now: f |= 128
            if p.fx_anest > now and p.fx_serum <= now: f |= 256
            if p.stun_until > now: f |= 512
            if p.anchor_until > now: f |= 1024
            if p.amp_until > now: f |= 2048
            if p.rdr_until > now: f |= 65536
            if p.core_until > now or p.magnum_until > now or p.surge_until > now: f |= 4096
            if p.fx_fatigue > now: f |= 8192
            if p.seated: f |= 16384
            if p.inv_until > now: f |= 32768
            if self.in_cover(p): f |= 131072
            if p.angel_until > now: f |= 262144
            if p.toxic_until > now: f |= 1048576  # Traînée toxique
            ps.append([p.id, round(p.x), round(p.y), round(p.hp), p.max_hp(), round(p.aim, 2),
                       {"alive": 0, "down": 1, "dead": 2}[p.state], p.lvl, f,
                       round(p.revive / 2.5, 2) if p.state == "down" else round(max(0, p.respawn_at - now) if p.state == "dead" else max(0, p.down_until - now)),
                       round(p.speed()), round(now - p.down_t0) if p.state == "down" else 0, p.special()])
        ls = []
        for l in self.larvae.values():
            f = 0
            if l.frozen_until > now: f |= 1
            if l.slow_until > now: f |= 2
            if l.taunt_until > now: f |= 4
            if l.ally_until: f |= 8
            if l.vuln_until > now: f |= 16
            if l.reprog_until > now: f |= 32
            if l.poison_until > now: f |= 64
            if l.sick_until > now: f |= 128
            if l.elite: f |= 256 if l.elite == 1 else 512
            ls.append([l.id, KIND_IDX[l.kind], round(l.x), round(l.y), round(l.a, 1), round(100 * l.hp / l.max_hp), f])
        return {
            "t": "s", "time": round(now - self.t0, 1), "phase": self.phase,
            "th": [self.threat_lvl, round(self.threat_pts), threat_for(self.threat_lvl)],
            "lab": round(self.lab_hp), "labMax": self.lab_max,
            "gates": [round(g["hp"]) for g in self.gates],
            "gopen": [round(g["open"], 2) for g in self.gates],
            "gmax": [g["max"] for g in self.gates],
            "fi": [[round(f["x"]), round(f["y"]), f["r"]] for f in self.fires],
            "un": [[u["id"], UNIT_KINDS.index(u["type"]), round(u["x"]), round(u["y"]), round(u["a"], 1), round(100 * u["hp"] / u["max"]), u["owner"], 1 if self.at_post(u) else 0, self.ubuf(u, now), u.get("hl", 0)]
                   for u in self.units.values()],
            "bar": [[round(b["x"]), round(b["y"]), b["r"]] for b in self.barrels],
            "chg": [[round(c["x"]), round(c["y"]), c["owner"]] for c in self.charges],
            "pu": [[round(u["x"]), round(u["y"]), u["r"], u["color"]] for u in self.puddles],
            "rz": [[round(z["x"]), round(z["y"]), z["r"], z["k"]] for z in self.rzones],
            "lu": [[round(u["x"]), round(u["y"]), u["r"]] for u in self.lures],
            "em": [[round(x_), round(y_), q.mode, q.id, 0 if (q.surge_down > now > q.surge_until) else (2 if q.surge_until > now else 1)]
                   for q in self.players.values() for (x_, y_) in q.emitters],
            "cr": self.credits, "up": self.up,
            "goo": [[round(x), round(y), r] for (x, y, r) in self.goo],
            "towers": [round(t["hp"]) for t in self.towers],
            "towersMax": [round(t["max"]) for t in self.towers],
            "boss": [round(self.boss["hp"]), round(self.boss["max"]), 1 if any(t["hp"] > 0 for t in self.towers) else 0],
            "p": ps, "l": ls,
            "tu": [[t["id"], round(t["x"]), round(t["y"]), round(t["a"], 1), round(100 * t["hp"] / t["max"]), t["owner"]] for t in self.turrets.values()],
            "mi": [[m["id"], round(m["x"]), round(m["y"])] for m in self.mines.values()],
            "z": [[z["id"], z["k"], round(z["x"]), round(z["y"]), z["r"]] for z in self.zones.values()],
            "w": [[w["id"], round(w["x1"]), round(w["y1"]), round(w["x2"]), round(w["y2"]), round(100 * w["hp"] / w["max"]), w.get("k", 0)] for w in self.walls.values()],
            "arm": [self.armory["lvl"], round(1 - self.armory["t"] / self.armory["dur"], 2) if self.armory["t"] > 0 else -1],
            "df": [round(d.get("a", 0), 1) for d in self.defenses],
            "dfb": [self.rbuf(d, now) for d in self.defenses],
            "dfa": [1 if d["on"] else 0 for d in self.defenses],
            "ev": self.events,
        }

    def private(self, p):
        now = self.time
        extra = {}
        if p.cls == "geneticist":
            extra = {"conv": [self.conv_count(p), self.conv_cap(p)]}
        if p.cls == "manager":
            extra = {"q": p.queue, "qt": round(p.prod_t, 1), "cap": self.unit_cap(p), "nu": sum(1 for u in self.units.values() if u["owner"] == p.id)}
        if p.admin:
            extra["ch"] = p.ch
        return {"t": "me", **extra, "tp": p.tp_seq, "x": round(p.x, 1), "y": round(p.y, 1), "xp": round(p.xp), "xpn": xp_for(p.lvl), "pts": p.points, "tal": p.talents, "pick": p.pick,
                "cd": [round(max(0, c - now), 2) for c in p.cd],
                "cdm": [round(p.slot_cd(i) * (p.cdm() if i else 1), 2) for i in range(5)]}

    def results(self):
        return [{"name": p.name, "cls": p.cls, "lvl": p.lvl, "kills": p.kills, "dmg": round(p.dmg_done), "heal": round(p.heal_done), "downs": p.downs}
                for p in self.players.values()]


ALLY_FOREVER = 1e12  # une larve convertie reste alliée jusqu'à sa mort


class TowerTgt:
    """tour ennemie vue comme une cible par les soldats du gérant"""
    __slots__ = ("x", "y", "r", "t")

    def __init__(self, t):
        self.x, self.y, self.r, self.t = t["x"], t["y"], 60, t


def angdiff(a, b):
    d = (a - b + math.pi) % (2 * math.pi) - math.pi
    return d


KIND_LIST = list(LARVAE)
KIND_IDX = {k: i for i, k in enumerate(KIND_LIST)}

# =====================================================================================
#  Serveur HTTP + WebSocket minimal
# =====================================================================================
GAME = Game()
CLIENTS = {}  # writer -> player_id or None


# Compression WebSocket (permessage-deflate, RFC 7692). Le compresseur de chaque connexion garde son dictionnaire
# d'un message à l'autre : un instantané qui ressemble au précédent ne coûte presque rien (effet « delta »).
DEFLATE = {}  # writer -> zlib.compressobj
NETSTAT = {"raw": 0, "wire": 0}  # octets avant / après compression (banc d'essai)


def ws_frame(data: bytes, opcode=1, rsv1=False):
    n = len(data)
    b1 = 0x80 | opcode | (0x40 if rsv1 else 0)
    if n < 126:
        hdr = struct.pack("!BB", b1, n)
    elif n < 65536:
        hdr = struct.pack("!BBH", b1, 126, n)
    else:
        hdr = struct.pack("!BBQ", b1, 127, n)
    return hdr + data


def ws_text(writer, raw: bytes):
    """trame texte pour ce client : compressée si la connexion a négocié permessage-deflate"""
    NETSTAT["raw"] += len(raw)
    c = DEFLATE.get(writer)
    if c is None:
        NETSTAT["wire"] += len(raw)
        return ws_frame(raw)
    z = c.compress(raw) + c.flush(zlib.Z_SYNC_FLUSH)
    if z.endswith(b"\x00\x00\xff\xff"):
        z = z[:-4]
    NETSTAT["wire"] += len(z)
    return ws_frame(z, rsv1=True)


async def ws_read(reader):
    b1, b2 = await reader.readexactly(2)
    op, rsv1 = b1 & 0x0F, b1 & 0x40
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack("!H", await reader.readexactly(2))[0]
    elif n == 127:
        n = struct.unpack("!Q", await reader.readexactly(8))[0]
    mask = await reader.readexactly(4) if b2 & 0x80 else None
    data = await reader.readexactly(n)
    if mask:
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    if rsv1:  # message compressé par le navigateur (sans dictionnaire partagé : client_no_context_takeover)
        data = zlib.decompressobj(-15).decompress(data + b"\x00\x00\xff\xff")
    return op, data


def send(writer, obj):
    try:
        if writer.transport.get_write_buffer_size() > 2_000_000:
            return
        writer.write(ws_text(writer, json.dumps(obj, separators=(",", ":")).encode()))
    except Exception:
        pass


def send_raw(writer, raw):
    try:
        if writer.transport.get_write_buffer_size() > 2_000_000:
            return
        writer.write(ws_text(writer, raw))
    except Exception:
        pass


def broadcast(obj):
    raw = json.dumps(obj, separators=(",", ":")).encode()
    for w in list(CLIENTS):
        try:
            if w.transport.get_write_buffer_size() < 2_000_000:
                w.write(ws_text(w, raw))
        except Exception:
            pass


NEAR_SELF, NEAR_MATE, EV_RANGE = 2600, 1500, 3000
GLOBAL_EVENTS = {"ann", "lvl", "ping", "buff", "hurt", "gf", "ba", "gh", "snd", "lob", "cast", "shot", "emerge"}


VIS_CELL = 500
UNIT_SIGHT = 1000     # rayon de données envoyé autour de chaque soldat (vision partagée)
BASE_SIGHT = 1000     # vue stratégique : autour des installations
_BASE_CELLS = None


def cells_of(pts, cells=None):
    """cellules de grille couvertes par des carrés (x, y, r)"""
    cells = set() if cells is None else cells
    C = VIS_CELL
    for (x, y, r) in pts:
        for cx in range(int((x - r) // C), int((x + r) // C) + 1):
            for cy in range(int((y - r) // C), int((y + r) // C) + 1):
                cells.add((cx, cy))
    return cells


def base_cells():
    """installations visibles en vue stratégique (mêmes points que côté client)"""
    global _BASE_CELLS
    if _BASE_CELLS is None:
        m = GAME.map
        pts = [(LAB[0], LAB[1], BASE_SIGHT), ((OFF_X0 + OFF_X1) / 2, (OFF_Y0 + OFF_Y1) / 2, BASE_SIGHT),
               ((SHOP_RECT[0] + SHOP_RECT[2]) / 2, (SHOP_RECT[1] + SHOP_RECT[3]) / 2, BASE_SIGHT)]
        pts += [(g["x"], g["y"], BASE_SIGHT) for g in m["gates"]]
        pts += [(q["c"][0], q["c"][1], BASE_SIGHT) for q in m["plateaus"] if q.get("kind") == "watch"]
        for (ax, ay, bx, by) in m["wallSegs"]:
            pts += [(ax, ay, BASE_SIGHT), (bx, by, BASE_SIGHT)]
        _BASE_CELLS = cells_of(pts)
    return _BASE_CELLS


def shared_cells():
    """zone vue par toute l'équipe : coéquipiers + soldats (calculée une fois par snapshot)"""
    pts = [(q.x, q.y, NEAR_MATE) for q in GAME.players.values() if q.state != "dead"]
    pts += [(u["x"], u["y"], UNIT_SIGHT * 1.4 ** u.get("hl", 0)) for u in GAME.units.values()]  # en hauteur : plus loin (cumulé)
    pts += [(z["x"], z["y"], z["r"] * 1.8) for z in GAME.zones.values() if z["k"] == "flare"]  # fusées éclairantes du Pyrotechnicien
    return cells_of(pts)


def split_shared(snap, shared):
    """une fois par instantané : larves et événements vus par toute l'équipe (communs à tous les joueurs), et le reste
    avec sa cellule (que chaque joueur ne voit que s'il est assez près lui-même)"""
    C = VIS_CELL
    ls_in, ls_out, ev_in, ev_out = [], [], [], []
    for l in snap["l"]:
        c = (int(l[2] // C), int(l[3] // C))
        if (l[6] & 8) or c in shared:
            ls_in.append(l)
        else:
            ls_out.append((l, c))
    for e in snap["ev"]:
        if e.get("e") in GLOBAL_EVENTS or "x" not in e:
            ev_in.append(e)
            continue
        c = (int(e["x"] // C), int(e["y"] // C))
        if c in shared:
            ev_in.append(e)
        else:
            ev_out.append((e, c))
    return ls_in, ls_out, ev_in, ev_out


def filtered_snapshot_fast(snap, me, split):
    """comme filtered_snapshot, à partir de la répartition commune (split_shared) : seul le surplus est testé"""
    if me.ch["fog"]:
        return snap
    ls_in, ls_out, ev_in, ev_out = split
    own = cells_of([(me.x, me.y, NEAR_SELF)])
    own_ev = cells_of([(me.x, me.y, EV_RANGE)])
    base = base_cells() if me.seated else ()
    out = dict(snap)
    out["l"] = ls_in + [l for (l, c) in ls_out if c in own or c in base] if ls_out else ls_in
    out["ev"] = ev_in + [e for (e, c) in ev_out if c in own_ev or c in base] if ev_out else ev_in
    return out


def filtered_snapshot(snap, me, shared):
    """ne garde que les larves et événements dans la zone vue par l'équipe (grille de cellules : O(1) par larve)"""
    if me.ch["fog"]:  # cheat : pas de brouillard de guerre
        return snap
    C = VIS_CELL
    own = cells_of([(me.x, me.y, NEAR_SELF)])
    own_ev = cells_of([(me.x, me.y, EV_RANGE)])
    base = base_cells() if me.seated else ()

    def vis(c):
        return c in shared or c in own or c in base

    out = dict(snap)
    out["l"] = [l for l in snap["l"] if (l[6] & 8) or vis((int(l[2] // C), int(l[3] // C)))]
    out["ev"] = [e for e in snap["ev"] if e.get("e") in GLOBAL_EVENTS or "x" not in e
                 or (int(e["x"] // C), int(e["y"] // C)) in own_ev or vis((int(e["x"] // C), int(e["y"] // C)))]
    return out


# ---------------------------------------------------------------- instantanés différentiels (larves)
# Pour chaque connexion, on garde les larves qu'elle connaît. Entre deux instantanés complets (toutes les 2 s),
# on n'envoie que les larves nouvelles ou modifiées ("ld" : autre angle, PV ou état), les simples déplacements de
# plus de 2 px ("lv" : identifiant, dx, dy à la suite) et les identifiants de celles qui ont disparu de sa vue ("lr").
# Le client reconstitue la liste complète.
LSTATE = {}  # writer -> {"n": instantanés depuis le dernier complet, "m": {id: [id, type, x, y, angle, pv, état]}}
LARVA_KEYFRAME = 30  # un instantané complet toutes les 30 (2 s à 15 Hz)


SNAPC = {}  # instantané du pas en cours, partagé par toutes les connexions


def encode_snapshot(g, p, st):
    """octets JSON de l'instantané pour un joueur : filtré par sa vue, larves en différentiel"""
    if "snap" not in SNAPC:
        snap = g.snapshot()
        SNAPC["snap"], SNAPC["shared"] = snap, shared_cells()
        SNAPC["split"] = split_shared(snap, SNAPC["shared"])
        # tout sauf les larves et les événements est identique pour tous : encodé une seule fois par instantané
        SNAPC["common"] = json.dumps({k: v for k, v in snap.items() if k not in ("l", "ev")}, separators=(",", ":")).encode()[:-1]
    out = larva_delta(st, filtered_snapshot_fast(SNAPC["snap"], p, SNAPC["split"]))
    per = json.dumps({k: out[k] for k in ("l", "ld", "lv", "lr", "ev") if k in out}, separators=(",", ":")).encode()
    return SNAPC["common"] + b"," + per[1:]


def end_snapshot(g):
    SNAPC.clear()
    g.events = []


def larva_delta(st, snap):
    ls = snap["l"]
    cur = {a[0]: a for a in ls}
    n = st.get("n", LARVA_KEYFRAME)
    if n >= LARVA_KEYFRAME or "m" not in st:
        st["n"], st["m"] = 1, cur
        return snap  # complet : "l" tel quel
    old = st["m"]
    ld, lm, keep = [], [], {}
    for i, a in cur.items():
        o = old.get(i)
        if o is None or abs(a[4] - o[4]) > 0.15 or a[5] != o[5] or a[6] != o[6] or a[1] != o[1]:
            ld.append(a)  # nouvelle, ou autre angle / PV / état : ligne complète
            keep[i] = a
        elif abs(a[2] - o[2]) > 2 or abs(a[3] - o[3]) > 2:
            lm += (i, a[2] - o[2], a[3] - o[3])  # simple déplacement : identifiant et décalage
            keep[i] = [i, o[1], a[2], a[3], o[4], o[5], o[6]]  # ce que le client aura après application
        else:
            keep[i] = o  # le client garde l'ancienne valeur
    out = dict(snap)
    del out["l"]
    out["ld"] = ld
    out["lv"] = lm
    out["lr"] = [i for i in old if i not in cur]
    st["n"], st["m"] = n + 1, keep
    return out


LOCAL_IPS = None


def is_local(writer):
    global LOCAL_IPS
    if LOCAL_IPS is None:
        LOCAL_IPS = set(local_ips())
    try:
        ip = writer.get_extra_info("peername")[0]
    except Exception:
        return False
    ip = ip.replace("::ffff:", "")
    return ip.startswith("127.") or ip == "::1" or ip in LOCAL_IPS


def init_msg(pid):
    p = GAME.players.get(pid)
    return {"t": "init", "you": pid, "admin": bool(p and p.admin), "token": p.token if p else None, "map": GAME.map, "kinds": KIND_LIST, "phase": GAME.phase,
            "classes": {k: {**v, "talents": talent_tree(k), "abil": SECONDARY_NAMES[k], "icons": ICONS[k], "rmbIcon": ICON_RMB[k], "base": BASE_DESC[k],
                            "anames": [CLASS_TALENTS[k][i][0] for i in range(3)], "rmbAlt": list(ALT_RMB[k][:3]) if k in ALT_RMB else None} for k, v in CLASSES.items()},
            "shop": SHOP_ITEMS, "units": [{"id": k, **{kk: v for kk, v in UNIT_TYPES[k].items()}} for k in UNIT_ORDER]}


def handle_msg(writer, msg):
    pid = CLIENTS.get(writer)
    t = msg.get("t")
    if t == "join":
        if pid and pid in GAME.players:
            del GAME.players[pid]
        cls_ = msg.get("cls", "gunner")
        if cls_ not in progress_of(str(msg.get("name", "")))["unlocked"]:
            send(writer, {"t": "locked", "cls": cls_})
            cls_ = "gunner"  # personnage pas encore débloqué pour ce pseudo
        if cls_ == "manager" and any(q.cls == "manager" for q in GAME.players.values() if q.id != pid):
            cls_ = "gunner"  # un seul gérant de laboratoire à la fois
        p = GAME.add_player(str(msg.get("name", ""))[:16], cls_)
        CLIENTS[writer] = p.id
        rec = PROGRESS.setdefault(prog_key(p.name), {"name": p.name, "l30": [], "keep": []})
        rec["seen"] = int(time.time())
        save_progress()
        # admin : le premier joueur qui joue depuis le PC du serveur
        online = set(CLIENTS.values())
        p.admin = is_local(writer) and not any(q.admin and q.id in online for q in GAME.players.values() if q is not p)
        LSTATE.pop(writer, None)
        send(writer, init_msg(p.id))
        broadcast(GAME.roster())
        GAME.announce(f"{p.name} ({CLASSES[p.cls]['name']}) rejoint l'équipe", "#9fe0ff")
        return
    if t == "prog":  # menu : personnages débloqués pour le pseudo saisi
        send(writer, prog_msg(str(msg.get("name", ""))[:16]))
        return
    if t in ("adm_list", "adm_cls", "adm_reset"):  # admin (PC du serveur) : joueurs connus et leurs personnages
        if not is_local(writer):
            return
        key = str(msg.get("key", ""))
        rec = PROGRESS.get(key)
        if t == "adm_cls" and rec and msg.get("cls") in CLASSES:
            c = msg["cls"]
            grant, deny = set(rec.get("grant", [])), set(rec.get("deny", []))
            if c in progress_of(rec.get("name", key))["unlocked"]:
                grant.discard(c); deny.add(c)
            else:
                deny.discard(c); grant.add(c)
            rec["grant"], rec["deny"] = sorted(grant), sorted(deny)
            save_progress()
        elif t == "adm_reset" and rec:  # oublie ce pseudo (progression supprimée, pas d'interdiction)
            del PROGRESS[key]
            save_progress()
        send(writer, {"t": "adm_players", "players": known_players()})
        if t != "adm_list":  # le menu de ce joueur, s'il est ouvert, se met à jour
            for w in list(CLIENTS):
                send(w, {"t": "prog_changed"})
        return
    if t == "resume":  # retour d'un joueur après un rafraîchissement / une coupure : il reprend son personnage
        tok = str(msg.get("token", ""))
        q = next((q for q in GAME.players.values() if q.token == tok and not getattr(q, "ai", False)), None)
        if not tok or not q or q.disc_t is None and q.id in CLIENTS.values():
            send(writer, {"t": "resume_fail"})
            return
        for w, i in list(CLIENTS.items()):  # ancienne connexion encore ouverte (autre onglet) : elle perd le personnage
            if i == q.id and w is not writer:
                CLIENTS[w] = None
                send(w, {"t": "hello", "phase": GAME.phase, "players": GAME.roster()["players"], "admin": is_local(w)})
        if pid and pid != q.id and pid in GAME.players:
            del GAME.players[pid]
        q.disc_t = None
        q.tp_seq += 1
        CLIENTS[writer] = q.id
        LSTATE.pop(writer, None)
        send(writer, init_msg(q.id))
        broadcast(GAME.roster())
        GAME.announce(f"{q.name} est de retour", "#9fe0ff")
        return
    if t == "pp":  # mesure du ping
        send(writer, {"t": "pp", "c": msg.get("c")})
        return
    p = GAME.players.get(pid)
    if t == "start":
        GAME.start()
        broadcast(GAME.roster())
    elif t == "restart":
        if GAME.phase in ("win", "lose"):
            GAME.reset()
            for w, i in CLIENTS.items():
                if i in GAME.players:
                    LSTATE.pop(w, None)
                    send(w, init_msg(i))
            broadcast(GAME.roster())
    elif not p:
        return
    elif t == "in":
        if "px" in msg and p.ok() and p.rooted() and dist(float(msg["px"]), float(msg["py"]), p.x, p.y) > 4:
            p.tp_seq += 1  # immobilisé : le client est recalé
        elif "px" in msg and p.ok() and not p.dash and GAME.phase == "play":
            now = GAME.time
            px, py = float(msg["px"]), float(msg["py"])
            dtc = max(0.03, min(0.5, now - p.last_in))
            p.last_in = now
            d = dist(px, py, p.x, p.y)
            maxd = p.speed() * dtc * 1.6 + 40
            if d > 450:
                p.tp_seq += 1  # désynchronisation : le client se recale
            else:
                if d > maxd:
                    px, py = p.x + (px - p.x) / d * maxd, p.y + (py - p.y) / d * maxd
                px, py = max(20, min(W - 20, px)), max(20, min(H - 20, py))
                if not p.ch["fly"]:
                    px, py = GAME.col.push(px, py, PLAYER_R)
                p.x, p.y = px, py
                p.cpos_t = now
        p.keys = int(msg.get("k", 0))
        p.mx, p.my = float(msg.get("mx", p.x)), float(msg.get("my", p.y))
        p.lmb, p.rmb = bool(msg.get("l")), bool(msg.get("r"))
    elif t == "ab":
        GAME.use(p, int(msg.get("s", 2)), float(msg.get("mx", p.x)), float(msg.get("my", p.y)))
    elif t == "tal":
        tid = msg.get("id")
        tree = tree_of(p.cls)
        if tid in tree and p.points > 0:
            tdef = tree[tid]
            if tal_ok(p, tdef):
                hp_ratio = p.hp / p.max_hp()
                p.talents[tid] = p.t(tid) + 1
                p.points -= 1
                if tid in ("a1", "a2", "a3", "b1", "b2", "b3"):
                    p.pick[int(tid[1])] = tid[0]
                if tid == "vit" and p.ok():
                    p.hp = hp_ratio * p.max_hp()
                if p.cls == "manager" and tid in ("vit", "pow"):
                    GAME.refresh_units(p)
    elif t == "pick":  # équipe le sort d'origine ou l'alternative d'un emplacement (si on possède les deux)
        i, v = int(msg.get("slot", 0)), msg.get("v")
        if i in (1, 2, 3) and v in ("a", "b") and p.t(f"{v}{i}"):
            p.pick[i] = v
    elif t == "ping":
        if GAME.time > p.ping_cd:
            p.ping_cd = GAME.time + 0.8
            GAME.ev(e="ping", id=p.id, x=round(float(msg.get("x", 0))), y=round(float(msg.get("y", 0))), k=msg.get("k", "go"))
    elif t == "leave":
        if pid in GAME.players:
            name = GAME.players[pid].name
            del GAME.players[pid]
            GAME.turrets = {k: v for k, v in GAME.turrets.items() if v["owner"] != pid}
            GAME.announce(f"{name} change de personnage", "#aaa")
        CLIENTS[writer] = None
        broadcast(GAME.roster())
        send(writer, {"t": "hello", "phase": GAME.phase, "players": GAME.roster()["players"], "admin": is_local(writer)})
    elif t == "sit":
        if p.cls == "manager" and p.ok():
            if p.seated:
                p.seated = False
            elif dist(p.x, p.y, *OFFICE_SEAT) < 95:
                p.seated = True
                p.x, p.y = OFFICE_SEAT
                p.tp_seq += 1
    elif t == "rts_order":
        GAME.rts_order(p, [int(i) for i in msg.get("ids", [])][:40], float(msg.get("x", 0)), float(msg.get("y", 0)), msg.get("mode", "amove") if msg.get("mode") in ("amove", "move", "hold") else "amove")
    elif t == "rts_prod":
        GAME.rts_prod(p, str(msg.get("u", "")))
    elif t == "rts_build":
        GAME.rts_build(p)
    elif t == "rts_rally":
        if p.cls == "manager":
            p.rally = (float(msg.get("x", 0)), float(msg.get("y", 0)))
    elif t == "special":
        GAME.special(p)
    elif t == "buy":
        GAME.buy(p, str(msg.get("id", "")))
    elif t == "giveup":
        if p.state == "down" and GAME.time - p.down_t0 >= DOWN_GIVEUP:
            GAME.return_to_lab(p)
            GAME.announce(f"{p.name} retourne au Bionolab", "#9fe0ff")
    elif t == "cheat" and p.admin:
        k, v = str(msg.get("k", "")), msg.get("v")
        if k == "threat":
            GAME.threat_lvl = max(1, min(30, int(v or 1)))
            GAME.threat_pts = 0
            GAME.announce(f"Menace réglée au niveau {GAME.threat_lvl} (admin)", "#ffb347")
        elif k == "spd":
            p.ch["spd"] = max(1, min(5, int(v or 1)))
            p.tp_seq += 1
        elif k == "unlock":  # admin : tous les personnages pour son pseudo
            PROGRESS.setdefault(prog_key(p.name), {"name": p.name, "l30": [], "keep": []})["all"] = True
            save_progress()
            send(writer, prog_msg(p.name))
            GAME.announce(f"Tous les personnages sont débloqués pour {p.name} (admin)", "#ffb347")
        elif k in p.ch:
            p.ch[k] = bool(v)
            if k == "xp" and v:
                while p.lvl < MAX_LVL:
                    GAME.level_up(p, silent=True)
                p.xp = 0
                p.hp = p.max_hp()
        GAME.apply_cheats()
    elif t == "dbg" and DEBUG:
        p.tp_seq += 1
        if "tp" in msg:
            p.x, p.y = float(msg["tp"][0]), float(msg["tp"][1])
        if "nofog" in msg:  # debug : brouillard coupé (banc d'essai du rendu)
            p.ch["fog"] = True
        if "god" in msg:  # debug : invincible et ignoré des larves (captures au milieu des vagues)
            p.ch["god"] = p.ch["hide"] = True
        if "front" in msg and GAME.larvae:  # debug : au milieu des larves (banc d'essai du rendu)
            ls_ = [l for l in GAME.larvae.values() if not l.ally_until]
            l_ = sorted(ls_, key=lambda l: l.x)[len(ls_) // 2]
            p.x, p.y = l_.x - 500, l_.y
        if "plateau" in msg:
            q = GAME.map["plateaus"][int(msg["plateau"]) % len(GAME.map["plateaus"])]
            p.x, p.y = q["c"]
        if "tower" in msg:
            t = GAME.towers[int(msg["tower"])]
            p.x, p.y = t["x"] - 380, t["y"] + 120
        if "gate" in msg:
            g = GAME.gates[int(msg["gate"])]
            p.x, p.y = g["x"] + 120, g["y"] + 40
        if "river" in msg and GAME.map.get("rivers"):  # debug : près de la source ("src") ou du gouffre ("hole") d'une rivière
            rv = GAME.map["rivers"][int(msg["river"]) % len(GAME.map["rivers"])]
            ex = rv["hole"] if msg.get("end") == "hole" else rv["src"]
            p.x, p.y = ex[0] - 140, ex[1] + 60
        if "bridge" in msg and GAME.map.get("bridges"):
            bd = GAME.map["bridges"][int(msg["bridge"]) % len(GAME.map["bridges"])]
            p.x, p.y = bd["x"] - bd["dx"] * (bd["l"] / 2 + 60), bd["y"] - bd["dy"] * (bd["l"] / 2 + 60)
        if "lvl" in msg:
            for _ in range(int(msg["lvl"])):
                GAME.level_up(p, silent=True)
        if "tals" in msg:  # debug : talents imposés (tests des sorts sans passer par l'arbre)
            for k_, v_ in dict(msg["tals"]).items():
                if k_ in tree_of(p.cls):
                    p.talents[k_] = int(v_)
        if "threat" in msg:
            GAME.threat_lvl = int(msg["threat"])
        if "armory" in msg:  # debug : devant le centre d'armement (et niveau imposé si "armory" >= 0)
            a = GAME.map["armory"]
            p.x, p.y = a["x"] + 60, a["y"] + 190
            if int(msg["armory"]) >= 0:
                GAME.armory.update(lvl=int(msg["armory"]), t=0)
        if "sit" in msg and p.cls == "manager":
            p.x, p.y = OFFICE_SEAT
            p.seated = True
        if "towers" in msg:
            for tw in GAME.towers:
                tw["hp"] = 0
        if "def" in msg:  # debug : à côté d'une défense automatique
            d_ = GAME.defenses[int(msg["def"]) % len(GAME.defenses)]
            p.x, p.y = d_["x"] + 40, d_["y"] + 170
        if "elob" in msg:  # debug : obus ennemis tirés de loin vers le joueur (test de l'anti-aérien)
            for k in range(int(msg["elob"])):
                GAME.lob(p.x + 900, p.y + random.uniform(-200, 200), p.x + random.uniform(-150, 150), p.y + random.uniform(-150, 150), 2.2, 5, 95, "e", "mortar")
        if "sbag" in msg and GAME.map.get("sandbags"):  # debug : près d'un muret de sacs de sable
            sb = GAME.map["sandbags"][int(msg["sbag"]) % len(GAME.map["sandbags"])]
            p.x, p.y = (sb[0] + sb[2]) / 2 - 45, (sb[1] + sb[3]) / 2  # juste derrière (à l'ouest)
        if "emit" in msg and p.cls == "radio":  # debug : triangle d'émetteurs autour du joueur, mode imposé
            p.mode = int(msg["emit"])
            p.emitters = [(p.x + math.cos(a) * 170, p.y + math.sin(a) * 170) for a in (0.3, 2.4, 4.4)]
        if "revive" in msg:  # debug : relevé (5 s d'invincibilité)
            GAME.revive_player(p, 0.5)
    elif t == "chat":
        txt = str(msg.get("m", ""))[:400].strip()
        if txt:
            if DEBUG:
                print("chat", p.name, ":", txt, flush=True)
            broadcast({"t": "chat", "name": p.name, "cls": p.cls, "m": txt})


async def serve_http(reader, writer, method, path, headers):
    path = path.split("?")[0]
    if path == "/":
        path = "/index.html"
    fp = os.path.normpath(os.path.join(PUBLIC, path.lstrip("/")))
    if not fp.startswith(PUBLIC) or not os.path.isfile(fp):
        writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 9\r\nConnection: close\r\n\r\nnot found")
        await writer.drain()
        writer.close()
        return
    data = open(fp, "rb").read()
    ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
    if fp.endswith(".js"):
        ctype = "text/javascript"
    cache = "no-cache" if fp.endswith((".js", ".html", ".css", ".json")) else "max-age=3600"
    writer.write(f"HTTP/1.1 200 OK\r\nContent-Type: {ctype}\r\nContent-Length: {len(data)}\r\nCache-Control: {cache}\r\nConnection: close\r\n\r\n".encode() + data)
    await writer.drain()
    writer.close()


async def on_conn(reader, writer):
    try:
        req = await reader.readuntil(b"\r\n\r\n")
    except Exception:
        writer.close()
        return
    lines = req.decode(errors="ignore").split("\r\n")
    try:
        method, path, _ = lines[0].split(" ", 2)
    except ValueError:
        writer.close()
        return
    headers = {}
    for ln in lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    if headers.get("upgrade", "").lower() != "websocket":
        await serve_http(reader, writer, method, path, headers)
        return
    key = headers.get("sec-websocket-key", "")
    acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    ext = ""
    if "permessage-deflate" in headers.get("sec-websocket-extensions", "") and "--no-deflate" not in sys.argv:
        ext = "Sec-WebSocket-Extensions: permessage-deflate; client_no_context_takeover\r\n"
        DEFLATE[writer] = zlib.compressobj(3, zlib.DEFLATED, -15, 8)
    writer.write(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {acc}\r\n{ext}\r\n".encode())
    sock = writer.get_extra_info("socket")
    if sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    CLIENTS[writer] = None
    send(writer, {"t": "hello", "phase": GAME.phase, "players": GAME.roster()["players"], "admin": is_local(writer)})
    try:
        while True:
            op, data = await ws_read(reader)
            if op == 8:
                break
            if op == 9:
                writer.write(ws_frame(data, 10))
                continue
            if op == 1:
                try:
                    handle_msg(writer, json.loads(data))
                except Exception as e:
                    print("msg error:", e)
    except (asyncio.IncompleteReadError, ConnectionError, OSError):
        pass
    finally:
        pid = CLIENTS.pop(writer, None)
        DEFLATE.pop(writer, None)
        LSTATE.pop(writer, None)
        if pid in GAME.players and pid not in CLIENTS.values():
            # le personnage reste en jeu : le joueur peut le reprendre en rechargeant la page (voir "resume")
            q = GAME.players[pid]
            q.disc_t = time.time()
            q.keys, q.lmb, q.rmb = 0, False, False
            GAME.announce(f"{q.name} s'est déconnecté (il peut revenir)", "#aaa")
            broadcast(GAME.roster())
        try:
            writer.close()
        except Exception:
            pass


async def game_loop():
    tick = 0
    nxt = time.perf_counter()
    last_phase = GAME.phase
    while True:
        nxt += TICK
        try:
            GAME.step(TICK)
        except Exception as e:
            import traceback
            traceback.print_exc()
        tick += 1
        if tick % 30 == 0:
            drop_ghosts()
        if GAME.phase != last_phase:
            last_phase = GAME.phase
            broadcast(GAME.roster())
            if GAME.phase in ("win", "lose"):
                broadcast({"t": "end", "win": GAME.phase == "win", "time": round(GAME.time - GAME.t0), "threat": GAME.threat_lvl, "results": GAME.results()})
        if tick % SNAP_EVERY == 0 and CLIENTS:
            for w, pid in list(CLIENTS.items()):
                if pid in GAME.players:  # les fenêtres encore dans le menu ne reçoivent pas l'état du jeu
                    send_raw(w, encode_snapshot(GAME, GAME.players[pid], LSTATE.setdefault(w, {})))
                    send(w, GAME.private(GAME.players[pid]))
            end_snapshot(GAME)
        delay = nxt - time.perf_counter()
        if delay < -0.5:
            nxt = time.perf_counter()
        await asyncio.sleep(max(0, delay))


GHOST_LOBBY, GHOST_PLAY, EMPTY_RESET = 20, 1800, 120


def drop_ghosts():
    """retire les personnages déconnectés depuis trop longtemps ; réinitialise la partie si plus personne n'est connecté"""
    now = time.time()
    online = set(CLIENTS.values())
    changed = False
    for q in list(GAME.players.values()):
        if q.disc_t is None or getattr(q, "ai", False):
            continue
        if now - q.disc_t > (GHOST_LOBBY if GAME.phase == "lobby" else GHOST_PLAY):
            del GAME.players[q.id]
            GAME.turrets = {k: v for k, v in GAME.turrets.items() if v["owner"] != q.id}
            GAME.announce(f"{q.name} a quitté la partie", "#aaa")
            changed = True
    humans = [q for q in GAME.players.values() if not getattr(q, "ai", False)]
    if GAME.phase != "lobby" and not any(q.id in online for q in humans):
        last = max([q.disc_t or now for q in humans], default=0)
        if not humans or now - last > EMPTY_RESET:  # plus aucun joueur connecté depuis 2 min : on repart de zéro
            for q in humans:
                del GAME.players[q.id]
            GAME.reset()
            changed = True
    if changed:
        broadcast(GAME.roster())


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:
        pass
    return sorted(i for i in ips if not i.startswith("127."))


async def main():
    srv = await asyncio.start_server(on_conn, "0.0.0.0", PORT)
    print("=" * 60)
    print(" BIONOLABS DEFENSE — serveur lancé")
    print(f"  Sur ce PC      : http://localhost:{PORT}")
    for ip in local_ips():
        print(f"  Sur le réseau  : http://{ip}:{PORT}")
    print("=" * 60, flush=True)
    asyncio.create_task(game_loop())
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
