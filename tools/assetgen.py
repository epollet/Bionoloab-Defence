"""Pipeline d'assets Bionolabs Defense.

Images : Gemini (fond magenta -> détourage auto, recadrage, redimension).
Sons   : ElevenLabs sound-generation.

Usage :
    python tools/assetgen.py            # génère tout ce qui manque
    python tools/assetgen.py --force larva_1dpf sfx_shoot   # regénère certains assets
    python tools/assetgen.py --only-sfx | --only-img
Aucune dépendance hors Pillow.
"""
import base64, io, json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_IMG = os.path.join(ROOT, "public", "assets", "img")
OUT_SFX = os.path.join(ROOT, "public", "assets", "sfx")
RAW = os.path.join(ROOT, "tools", "raw")


def load_env():
    env = {}
    p = os.path.join(ROOT, ".env")
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    return env


ENV = load_env()
GEMINI_MODEL = "gemini-3.1-flash-image"

STYLE = ("2D video game asset, polished cartoon style with bold dark outlines, vibrant saturated colors, soft cel shading, "
         "single subject centered and fully visible, isolated on a perfectly flat pure magenta (#FF00FF) background, "
         "no cast shadow on the background, no text, no border, no frame. Subject must not contain any pink or magenta color.")
CHAR = "seen from a top-down 3/4 RPG camera (like a classic action RPG), full body, standing, facing right, chibi proportions. "
FISH = ("Top-down shooter enemy sprite. DORSAL VIEW: seen strictly from directly above, camera looking straight down at the back of the fish "
        "(like a fish photographed from above in a petri dish), NOT a side profile view, NOT 3/4 view. Seen from above the fish is a narrow "
        "symmetric spindle shape: the two eyes bulge out symmetrically on the left and right sides of the head, the two pectoral fins stick out "
        "symmetrically on both sides, the dorsal fin is only a thin line along the spine, belly not visible. Mirror-symmetric about its long horizontal axis. "
        "Body lying horizontally with the HEAD POINTING TO THE RIGHT edge of the image and the tail fin on the left. Opaque body. ")
TILE = ("seamless tileable square ground texture seen from directly above, flat even lighting, no objects in focus, "
        "no perspective, no shadows, no text, stylized hand-painted 2D game texture, fills the entire image edge to edge. ")

# name: (prompt, kind, size)   kind: sprite | tile | bg
IMAGES = {
    # --- joueurs
    "class_gunner": (CHAR + "a lab scientist soldier in a white lab coat with safety goggles holding a big futuristic pipette blaster rifle, orange and teal colors", "sprite", 160),
    "class_tank": (CHAR + "a bulky heavily armored lab technician wearing a steel autoclave-shaped armor suit with a riveted round shield, steam vents, grey and yellow colors", "sprite", 160),
    "class_healer": (CHAR + "a friendly field medic biologist in a green lab coat with a backpack full of glowing green serum vials and a healing spray gun, green and white colors", "sprite", 160),
    "class_cryo": (CHAR + "a cryogenics scientist in a thick light blue insulated suit with a liquid nitrogen tank on the back and a frost sprayer nozzle, icy blue colors", "sprite", 160),
    "class_engineer": (CHAR + "a lab engineer in brown overalls with a hard hat, a big wrench and a tool belt, carrying a small robot turret kit, brown and orange colors", "sprite", 160),
    "class_bioreactor": (CHAR + "a heavy armored lab technician in a bulky bio-reactor suit with a single bright green liquid pressure tank on the back (the green color stays inside the glass, no outer glow, no aura, no halo around it), pressure gauges on the chest and one big hydraulic piston ram arm, empty hands with no gun, riveted steel and green colors", "sprite", 160),
    "class_pyro": (CHAR + "a pyrotechnician scientist in a fire-resistant orange suit with goggles, holding a flamethrower nozzle connected to fuel tanks on the back, sticky bombs on the belt, red, orange and dark grey colors", "sprite", 160),
    "class_alchemist": (CHAR + "an alchemist chemist in a purple lab coat with a belt full of colorful potion flasks (red, blue, green), holding a flask ready to throw, purple and gold colors", "sprite", 160),
    "class_geneticist": (CHAR + "a geneticist scientist in a teal lab coat with a high-tech visor, holding a big reprogramming syringe gun glowing with a DNA helix, teal, cyan and gold colors", "sprite", 160),
    "class_pharma": (CHAR + "a pharmacologist in a white lab coat holding a dart rifle, with a bandolier of colorful syringe darts (red, blue, green) across the chest, blue and white colors", "sprite", 160),
    "class_radio": (CHAR + "a radiologist field technician with a backpack antenna array, a handheld signal emitter device and small tripod beacons hanging from the belt, yellow and dark grey colors", "sprite", 160),
    "class_manager": (CHAR + "a confident lab manager wearing a smart navy suit under an open white lab coat, a headset with microphone, holding a tablet, a small service pistol in a holster, navy, white and gold colors", "sprite", 160),
    "chef_olivier": (CHAR + "a jolly chef with a big mustache, tall white chef hat and apron, holding a steaming bowl of soup, standing behind a small outdoor cooking stand with a pot", "sprite", 200),
    # --- larves
    "larva_1dpf": (FISH + "a tiny newborn zebrafish larva 1 day post fertilization: huge round yellow yolk sac, translucent grey-white body, big dark eyes, cute", "sprite", 96),
    "larva_3dpf": (FISH + "a zebrafish larva 3 days post fertilization: small yolk sac, grey body with dark pigment stripes, big eyes, slightly angry expression", "sprite", 110),
    "larva_5dpf": (FISH + "an aggressive zebrafish larva 5 days post fertilization, slender with dark blue horizontal stripes, sharp fins, angry eyes", "sprite", 120),
    "mutant_spitter": (FISH + "a mutant zebrafish larva with a bulging green glowing acid gland on its head and a tube-like mouth that spits acid, sickly green stripes", "sprite", 120),
    "mutant_artillery": (FISH + "a mutant zebrafish larva with a big round bony mortar tube growing vertically out of the middle of its back (seen from above as a round dark barrel opening), purple and dark blue stripes, armored", "sprite", 140),
    "mutant_brute": (FISH + "a huge muscular mutant zebrafish larva covered with bony armor plates and spikes, red glowing eyes, dark blue and grey stripes", "sprite", 170),
    "boss_larva": (FISH + "a gigantic monstrous queen zebrafish larva boss seen from above, enormous round glowing yolk sac full of eggs bulging out on both sides of the body, crown of spikes on top of the head, bioluminescent blue stripes along the back, menacing. The background must be bright pure magenta #FF00FF", "sprite", 520),
    # --- structures
    "zebra_tower": ("seen from top-down 3/4 view, a defensive tower made of coral and rocks with an adult zebrafish (blue and white horizontal stripes) inside a water bubble on top acting as a turret, menacing", "sprite", 240),
    "gate": ("seen from top-down 3/4 view, a sturdy reinforced laboratory blast door gate in a short concrete wall segment, yellow and black hazard stripes, steel", "sprite", 200),
    "turret": ("seen from top-down 3/4 view, a small automated lab robot sentry turret on tripod legs with a rotating pipette cannon, orange and steel", "sprite", 100),
    # --- décor
    "deco_rock": ("seen from top-down 3/4 view, a cluster of mossy grey rocks", "sprite", 120),
    "deco_bush": ("seen from directly above, a round lush green bush with a few small yellow flowers", "sprite", 110),
    "deco_tree": ("seen from top-down 3/4 view (slightly from above, mostly side profile), a leafy green deciduous tree with a short sturdy brown trunk and a big round fluffy canopy, whole tree visible from roots to top", "sprite", 200),
    "deco_reeds": ("seen from top-down 3/4 view, a clump of tall green reeds and cattails", "sprite", 110),
    "deco_crate": ("seen from top-down 3/4 view, a wooden supply crate with a biohazard sticker", "sprite", 80),
    "deco_aquarium": ("seen from top-down 3/4 view, a broken fish aquarium tank with water spilled on the ground", "sprite", 110),
    # --- tuiles
    "tile_grass": (TILE + "short lush green grass meadow", "tile", 256),
    "tile_sand": (TILE + "light beach sand with tiny pebbles", "tile", 256),
    "tile_path": (TILE + "packed brown dirt path with small stones", "tile", 256),
    "tile_water": (TILE + "uniform shallow turquoise sea water surface with fine even caustic ripple lines, same color everywhere, no sand patches, no light or dark blotches", "tile", 256),
    "tile_floor": (TILE + "clean light grey laboratory floor concrete slabs", "tile", 256),
    # --- icônes (fond magenta aussi)
    "icon_burst": ("game ability icon, square, a burst of three glowing orange bullets", "sprite", 96),
    "icon_grenade": ("game ability icon, square, a round lab flask grenade with lit fuse", "sprite", 96),
    "icon_dash": ("game ability icon, square, a running boot with speed lines", "sprite", 96),
    "icon_taunt": ("game ability icon, square, an angry shouting helmet with sound waves", "sprite", 96),
    "icon_shield": ("game ability icon, square, a riveted steel round shield glowing", "sprite", 96),
    "icon_slam": ("game ability icon, square, a fist smashing the ground creating a shockwave", "sprite", 96),
    "icon_heal": ("game ability icon, square, a glowing green cross with sparkles", "sprite", 96),
    "icon_bubble": ("game ability icon, square, a transparent blue protective bubble", "sprite", 96),
    "icon_revive": ("game ability icon, square, a heart with a lightning bolt defibrillator", "sprite", 96),
    "icon_freeze": ("game ability icon, square, a snowflake crystal glowing icy blue", "sprite", 96),
    "icon_icewall": ("game ability icon, square, a wall of ice spikes", "sprite", 96),
    "icon_blizzard": ("game ability icon, square, a swirling icy storm vortex", "sprite", 96),
    "icon_turret": ("game ability icon, square, a small robot turret", "sprite", 96),
    "icon_repair": ("game ability icon, square, a wrench and a gear with green sparkles", "sprite", 96),
    "icon_mine": ("game ability icon, square, a round proximity mine with a red light", "sprite", 96),
    "icon_purge": ("game ability icon, square, a burst of white steam explosion", "sprite", 96),
    "icon_anchor": ("game ability icon, square, a heavy iron anchor glowing", "sprite", 96),
    "icon_reactor": ("game ability icon, square, a glowing green reactor core", "sprite", 96),
    "icon_flame": ("game ability icon, square, a jet of flamethrower fire", "sprite", 96),
    "icon_sticky": ("game ability icon, square, a round sticky bomb with a blinking red light", "sprite", 96),
    "icon_molotov": ("game ability icon, square, a glass bottle molotov cocktail with a burning rag in its neck, orange flames", "sprite", 96),
    "icon_barrel": ("game ability icon, square, a red explosive fuel barrel with a flame hazard pictogram, no text, no letters, no words on the barrel", "sprite", 96),
    "icon_jet": ("game ability icon, square, a boot rocket jumping with an explosion under it", "sprite", 96),
    "icon_fireworks": ("game ability icon, square, fireworks rockets bursting", "sprite", 96),
    "icon_flask": ("game ability icon, square, three colored potion flasks red blue and green", "sprite", 96),
    "icon_catalyst": ("game ability icon, square, a glowing catalyst crystal", "sprite", 96),
    "icon_distill": ("game ability icon, square, a glass distillation apparatus with green drops", "sprite", 96),
    "icon_magnum": ("game ability icon, square, a golden glowing alchemy circle", "sprite", 96),
    "icon_syringe": ("game ability icon, square, a syringe with a glowing DNA helix inside", "sprite", 96),
    "icon_mark": ("game ability icon, square, a targeting crosshair with a DNA marker", "sprite", 96),
    "icon_mutation": ("game ability icon, square, a mutating muscular fish", "sprite", 96),
    "icon_pheromone": ("game ability icon, square, attracting scent waves", "sprite", 96),
    "icon_clone": ("game ability icon, square, two identical cells dividing", "sprite", 96),
    "icon_dart": ("game ability icon, square, a syringe dart", "sprite", 96),
    "icon_antidote": ("game ability icon, square, a green antidote vial with a white cross", "sprite", 96),
    "icon_cloud": ("game ability icon, square, a gas grenade releasing a colored gas cloud", "sprite", 96),
    "icon_serum": ("game ability icon, square, a vial of golden experimental serum", "sprite", 96),
    "icon_beacon": ("game ability icon, square, a tripod radio beacon emitting waves", "sprite", 96),
    "icon_amplify": ("game ability icon, square, red sound amplification waves", "sprite", 96),
    "icon_shieldwave": ("game ability icon, square, a blue shield made of waves", "sprite", 96),
    "icon_jam": ("game ability icon, square, static noise jamming waves", "sprite", 96),
    "icon_surge": ("game ability icon, square, a bold chunky radio antenna mast crackling with thick bright yellow lightning bolts, strong contrast, simple readable shape", "sprite", 96),
    # --- menu
    "menu_bg": ("wide cinematic 2D game key art illustration, cartoon style: a small fortified biotech laboratory on the left, a long winding dirt path, "
                "coral towers with adult zebrafish, and from the sea on the right a swarm of angry zebrafish larvae led by a gigantic queen larva, "
                "a team of five scientist heroes defending, sunny day, vibrant colors, no text", "bg", 1600),
}

# --- murailles / portes
IMAGES["tile_wallstone"] = (TILE + "grey reinforced concrete blocks masonry seen from above, slightly weathered, a little moss in the joints", "tile", 256)
IMAGES["gate_pillar"] = ("seen from top-down 3/4 view, a tall square fortified gate pillar made of reinforced concrete and steel plates, "
                         "yellow and black hazard stripes band, a round warning lamp on top", "sprite", 130)
IMAGES["tile_cliff"] = (TILE + "vertical rocky cliff face texture, layered brown-grey sedimentary rock strata with small cracks and a few hanging grass tufts", "tile", 256)

# --- décor supplémentaire
IMAGES["deco_flowers"] = ("seen from directly above, a small patch of colorful wildflowers (yellow, white, blue) in grass", "sprite", 90)
IMAGES["deco_log"] = ("seen from top-down 3/4 view, a fallen mossy tree log", "sprite", 140)
IMAGES["deco_mushrooms"] = ("seen from top-down 3/4 view, a cluster of red and white spotted mushrooms", "sprite", 70)
IMAGES["deco_stump"] = ("seen from top-down 3/4 view, an old tree stump with roots", "sprite", 90)
IMAGES["deco_barrel"] = ("seen from top-down 3/4 view, a rusty green toxic waste barrel with a biohazard symbol, slightly leaking glowing green liquid", "sprite", 70)
IMAGES["deco_signpost"] = ("seen from top-down 3/4 view, a wooden signpost with two blank arrow boards", "sprite", 100)
IMAGES["deco_puddle"] = ("seen from directly above, a small shallow muddy water puddle with reflections", "sprite", 120)

# --- végétation et décor supplémentaires
_V = "seen from top-down 3/4 view, "
IMAGES["deco_fern"] = (_V + "a lush green fern plant with arching fronds", "sprite", 90)
IMAGES["deco_tallgrass"] = (_V + "a clump of tall wild grass blades with a few seed heads, light and dark green", "sprite", 80)
IMAGES["deco_pine"] = (_V + "a tall dark green pine tree (conifer) with a short brown trunk, tiered pointy branches, mostly side profile, whole tree visible from roots to top", "sprite", 190)
IMAGES["deco_berrybush"] = (_V + "a round green bush with clusters of small red and blue berries", "sprite", 100)
IMAGES["deco_pebbles"] = ("seen from directly above, a small scatter of grey and beige pebbles and small stones on the ground", "sprite", 70)
IMAGES["deco_lilypad"] = ("seen from directly above, a group of three green water lily pads with one white water lily flower", "sprite", 90)
IMAGES["deco_coral"] = (_V + "a small cluster of orange and white coral pieces and seashells lying on sand", "sprite", 90)
IMAGES["deco_driftwood"] = (_V + "a bleached grey piece of driftwood lying on the sand", "sprite", 120)
IMAGES["deco_leaves"] = ("seen from directly above, a small flat patch of fallen orange and yellow autumn leaves on the ground", "sprite", 90)
IMAGES["deco_clover"] = ("seen from directly above, a small flat patch of clover with tiny white flowers", "sprite", 80)
IMAGES["deco_bench"] = (_V + "an outdoor wooden park bench with metal legs", "sprite", 110)
IMAGES["deco_lamp"] = (_V + "a modern outdoor street lamp post with a round white light", "sprite", 110)
IMAGES["deco_planter"] = (_V + "a rectangular concrete planter box with green shrubs and yellow flowers", "sprite", 110)
IMAGES["deco_butterfly"] = ("seen from directly above, a single small orange and black butterfly with open wings", "sprite", 40)
IMAGES["deco_spring"] = (_V + "a mossy grey rock outcrop with a small spring of clear blue water gushing out from a crack at its base and splashing down, no ground around", "sprite", 200)
IMAGES["deco_sinkhole"] = ("seen from directly above, a small dark round sinkhole in the ground, rim of mossy grey rocks and a few ferns around a deep black opening, no water", "sprite", 200)

# --- anniversaire Bionomous (7 ans)
IMAGES["bday_balloons"] = (_V + "a cluster of exactly 6 shiny party balloons, one each: red, yellow, blue, green, deep indigo violet (a dark blue-purple, not grey), orange with curly strings tied to a small weight", "sprite", 150)
IMAGES["bday_cake"] = (_V + "a big festive birthday cake with exactly SEVEN lit candles: six candles evenly spaced in a ring near the edge plus one single candle in the center (7 candles in total, no more), standing on a small round table", "sprite", 130)
IMAGES["bday_gift"] = (_V + "a wrapped gift box with a bow, green wrapping paper with a red ribbon", "sprite", 70)
IMAGES["bday_gift2"] = (_V + "a wrapped gift box, blue wrapping paper with a yellow ribbon and bow", "sprite", 70)
IMAGES["bday_bg"] = ("wide cartoon 2D game key art illustration: a team of five scientist heroes in lab coats celebrating a birthday party in front of a modern biotech laboratory, "
                     "colorful balloons, confetti, a big birthday cake with 7 lit candles, a few cute zebrafish larvae wearing party hats, sunny and joyful, vibrant colors. "
                     "Absolutely no text, no letters, no words, no numbers, no signs, no banners with writing", "bg", 1600)

# --- intérieur du labo
INT = "seen from a top-down 3/4 RPG camera, interior furniture, "
IMAGES["int_counter"] = (INT + "a long restaurant kitchen counter with a stainless steel top, a stove with a big steaming soup pot and a few bowls, wooden front", "sprite", 240)
IMAGES["int_bench"] = (INT + "a long white laboratory bench with two microscopes, pipettes, test tube racks and a laptop", "sprite", 220)
IMAGES["int_aquarium"] = (INT + "a tall metal rack holding three rows of small zebrafish aquarium tanks with tiny striped fish and blue lights, seen slightly from the front", "sprite", 140)
IMAGES["int_table"] = (INT + "a round wooden canteen table with four stools and two bowls of soup", "sprite", 160)
IMAGES["int_desk"] = ("seen from a top-down 3/4 view, an executive office desk with a big computer monitor showing a glowing tactical map, a leather office chair, a small lamp and papers", "sprite", 190)
IMAGES["int_freezer"] = (INT + "a tall white minus 80 degrees laboratory freezer with a digital display and frost", "sprite", 110)

# --- unités de soldats
IMAGES["unit_rifle"] = (CHAR + "a lab security trooper in a light grey uniform with a white helmet and a compact rifle, teal shoulder pads", "sprite", 120)
IMAGES["unit_heavy"] = (CHAR + "a heavily armored lab guard with a big riot shield and a stun baton, dark grey and yellow", "sprite", 120)
IMAGES["unit_cryo"] = (CHAR + "a soldier in a light blue insulated suit with a short cryo-sprayer and a small nitrogen tank", "sprite", 120)
IMAGES["unit_medic"] = (CHAR + "a field medic soldier in a green uniform with a white helmet bearing a medical cross, a medkit and a heal spray", "sprite", 120)
IMAGES["unit_lab"] = (CHAR + "an ordinary scrawny lab researcher in a white lab coat, safety goggles and blue nitrile gloves, nervously holding a tiny pistol, no armor, no helmet", "sprite", 120)
# centre d'armement du gérant : chantier, bâtiment, bâtiment modernisé
IMAGES["bld_armory0"] = (_V + "an empty construction site: a square grey concrete foundation slab, a few stacked steel beams, orange traffic cones and a low wooden barrier fence around it, no building yet, no ground around", "sprite", 300)
IMAGES["bld_armory1"] = (_V + "a small military armory building: a squat grey concrete bunker with a teal steel roll-up door facing the viewer, sandbags and a few olive weapon crates beside it, flat roof, no ground around", "sprite", 320)
IMAGES["bld_armory2"] = (_V + "a large fortified military armory: reinforced grey concrete building with steel plating, yellow and black hazard stripes, a teal blast door facing the viewer, a radar dish and a flag on the roof, riot shields racked outside, sandbags, no ground around", "sprite", 340)
# défenses automatiques des murailles (orientées vers la droite, retournées en jeu) et sacs de sable
IMAGES["def_turret"] = (_V + "an automatic defense gun turret on a short grey steel pedestal: a compact armored grey and teal turret head with twin machine-gun barrels pointing to the right, ammo belt, small green status light, no sandbags, no ground around", "sprite", 150)
IMAGES["def_aa"] = (_V + "an anti-aircraft flak gun emplacement: an olive green rotating mount with four long parallel cannon barrels pointing up and to the right toward the sky, a small radar dish on a mast at the back, no sandbags, no ground around", "sprite", 170)
IMAGES["def_mortar"] = (_V + "a heavy military defense mortar: a thick olive green mortar tube on a round steel baseplate with a bipod, angled up and to the right, two wooden crates of shells beside it, no sandbags, no ground around", "sprite", 150)
IMAGES["deco_sandwall"] = (_V + "a short straight low wall section of stacked tan burlap sandbags, two staggered rows, four bags long, seen from the front, no ground around", "sprite", 252)
IMAGES["deco_sandwall_side"] = (_V + "a short straight low wall of stacked tan burlap sandbags running straight away from the viewer (from the front toward the back, appearing vertical on screen), two rows high, about four bags long, we see the round ends of the bags and the side of the wall, no ground around", "sprite", 200)

# --- icônes des unités / du manager
IMAGES["icon_rifle"] = ("game ability icon, square, a compact rifle with a crosshair", "sprite", 96)
IMAGES["icon_heavy"] = ("game ability icon, square, a riot shield", "sprite", 96)
IMAGES["icon_cryo_unit"] = ("game ability icon, square, a snowflake on a soldier helmet", "sprite", 96)
IMAGES["icon_medic_unit"] = ("game ability icon, square, a medical cross on a helmet", "sprite", 96)
IMAGES["icon_st_pow"] = ("game ability icon, square, a glowing red fist with power sparks", "sprite", 96)
IMAGES["icon_st_vit"] = ("game ability icon, square, a big red heart with a green plus", "sprite", 96)
IMAGES["icon_st_spd"] = ("game ability icon, square, a winged running boot", "sprite", 96)
IMAGES["icon_st_cdr"] = ("game ability icon, square, a blue hourglass with circular arrows", "sprite", 96)
IMAGES["icon_st_aspd"] = ("game ability icon, square, three golden bullets with speed lines", "sprite", 96)
IMAGES["icon_st_sight"] = ("game ability icon, square, a sharp golden lynx eye", "sprite", 96)
IMAGES["icon_lab_unit"] = ("game ability icon, square, a tiny pistol next to a test tube", "sprite", 96)
IMAGES["icon_supply"] = ("game ability icon, square, a stack of supply crates with a clipboard", "sprite", 96)
IMAGES["icon_armory"] = ("game ability icon, square, a small fortified bunker with a rifle and a shield", "sprite", 96)
IMAGES["icon_incendiary"] = ("game ability icon, square, a bullet wrapped in flames", "sprite", 96)
IMAGES["icon_stim"] = ("game ability icon, square, a syringe with a lightning bolt", "sprite", 96)
IMAGES["icon_mortar"] = ("game ability icon, square, a mortar tube firing a shell in an arc", "sprite", 96)
IMAGES["icon_rallycry"] = ("game ability icon, square, a shouting helmet with sound waves and a blue shield", "sprite", 96)
IMAGES["icon_hook"] = ("game ability icon, square, a steam-powered grappling hook on a chain", "sprite", 96)
IMAGES["icon_furnace"] = ("game ability icon, square, a swirling vortex of hot white steam", "sprite", 96)
IMAGES["icon_transfusion"] = ("game ability icon, square, a blood bag with a tube and a heart", "sprite", 96)
IMAGES["icon_whip"] = ("game ability icon, square, a green energy drink can with speed lines", "sprite", 96)
IMAGES["icon_angel"] = ("game ability icon, square, a white angel wing over a medical cross", "sprite", 96)
IMAGES["icon_stalagmite"] = ("game ability icon, square, a row of sharp blue ice spikes bursting from the ground", "sprite", 96)
IMAGES["icon_slide"] = ("game ability icon, square, a boot sliding on blue ice with frost trails", "sprite", 96)
IMAGES["icon_comet"] = ("game ability icon, square, a giant blue ice comet falling from the sky", "sprite", 96)
# seconds sorts de clic droit (arbre de talents à choix)
IMAGES["icon_shotgun"] = ("game ability icon, square, a chunky sci-fi lab shotgun firing a spread of pellets", "sprite", 96)
IMAGES["icon_shieldbash"] = ("game ability icon, square, a heavy steel tower shield slamming forward with a shockwave", "sprite", 96)
IMAGES["icon_serumvolley"] = ("game ability icon, square, five glowing green serum darts flying in a fan", "sprite", 96)
IMAGES["icon_icelance"] = ("game ability icon, square, a long sharp spear of blue ice piercing forward", "sprite", 96)
IMAGES["icon_nailbomb"] = ("game ability icon, square, a grenade bursting into a ring of flying steel nails", "sprite", 96)
IMAGES["icon_fanfire"] = ("game ability icon, square, a sci-fi lab rifle firing four bullets spreading in a fan", "sprite", 96)
IMAGES["icon_explosive"] = ("game ability icon, square, a glowing orange explosive bullet with a small blast", "sprite", 96)
IMAGES["icon_retreat"] = ("game ability icon, square, a soldier leaping backwards leaving a grenade behind, motion lines", "sprite", 96)
IMAGES["icon_poisonnade"] = ("game ability icon, square, a glass grenade bursting into a toxic green and purple gas cloud", "sprite", 96)
IMAGES["icon_toxictrail"] = ("game ability icon, square, a running medic leaving a bubbling toxic green trail behind, motion lines", "sprite", 96)
IMAGES["icon_adrenfield"] = ("game ability icon, square, a glowing orange circular aura with a heart and lightning bolt in the center", "sprite", 96)
IMAGES["icon_flare"] = ("game ability icon, square, a red signal flare burning with a bright white-orange glow and sparks", "sprite", 96)
IMAGES["icon_firewall"] = ("game ability icon, square, a horizontal wall of tall orange flames rising from the ground", "sprite", 96)
IMAGES["icon_overpressure"] = ("game ability icon, square, a fuel tank with a pressure gauge needle in the red zone and a jet of blue-orange fire", "sprite", 96)
IMAGES["icon_firenado"] = ("game ability icon, square, a swirling tornado made of orange and red fire", "sprite", 96)
IMAGES["icon_spray"] = ("game ability icon, square, a handheld pressure sprayer bottle spraying a fine colorful mist", "sprite", 96)
IMAGES["icon_detonator"] = ("game ability icon, square, a glass flask wired to a small red detonator button, sparks", "sprite", 96)
IMAGES["icon_sedative"] = ("game ability icon, square, a syringe dart with a sleepy blue liquid and small Z letters", "sprite", 96)
IMAGES["icon_iv"] = ("game ability icon, square, a medical IV drip bag with a tube and a glowing green drop", "sprite", 96)
IMAGES["icon_laughgas"] = ("game ability icon, square, a pink cloud of laughing gas with swirls and a grinning bubble", "sprite", 96)
IMAGES["icon_overdose"] = ("game ability icon, square, a large syringe with a purple skull-marked toxic liquid", "sprite", 96)
IMAGES["icon_elixir"] = ("game ability icon, square, a round golden potion flask glowing with healing light and a heart", "sprite", 96)
IMAGES["icon_unstable"] = ("game ability icon, square, a cracked bubbling flask glowing red, about to explode", "sprite", 96)
IMAGES["icon_goldshield"] = ("game ability icon, square, a glowing golden alchemical shield with a transmutation circle", "sprite", 96)
IMAGES["icon_acidrain"] = ("game ability icon, square, a dark green cloud raining glowing acid drops", "sprite", 96)
IMAGES["icon_virus"] = ("game ability icon, square, a spiky glowing green virus particle with DNA strands", "sprite", 96)
IMAGES["icon_symbiosis"] = ("game ability icon, square, two intertwined glowing green DNA helices forming a heart", "sprite", 96)
IMAGES["icon_repellent"] = ("game ability icon, square, a spray canister emitting a strong outward cone of orange gas", "sprite", 96)
IMAGES["icon_horde"] = ("game ability icon, square, three small cute green fish larvae charging together", "sprite", 96)
IMAGES["icon_empgrenade"] = ("game ability icon, square, a round metallic grenade with blue electric sparks", "sprite", 96)
IMAGES["icon_ionshield"] = ("game ability icon, square, a blue electric hexagonal shield with lightning", "sprite", 96)
IMAGES["icon_xray"] = ("game ability icon, square, a bright cyan x-ray beam crossing a skeleton silhouette", "sprite", 96)
IMAGES["icon_emstorm"] = ("game ability icon, square, a small radio antenna mast with purple lightning bolts around it, isolated object, no background scenery, no sky", "sprite", 96)
IMAGES["icon_steamjet"] = ("game ability icon, square, a brass nozzle blasting a long jet of white steam", "sprite", 96)
IMAGES["icon_valve"] = ("game ability icon, square, a red brass pressure valve wheel releasing steam", "sprite", 96)
IMAGES["icon_thermal"] = ("game ability icon, square, a figure dashing forward leaving a trail of hot steam", "sprite", 96)
IMAGES["icon_steamzone"] = ("game ability icon, square, a swirling cloud of scalding white and orange steam", "sprite", 96)
IMAGES["icon_assault"] = ("game ability icon, square, a commander's raised arm pointing forward with a red arrow", "sprite", 96)
IMAGES["icon_resupply"] = ("game ability icon, square, a wooden supply crate with a red cross and ammo", "sprite", 96)
IMAGES["icon_artillery"] = ("game ability icon, square, falling artillery shells with explosions below", "sprite", 96)
IMAGES["icon_reinforce"] = ("game ability icon, square, three soldier helmets descending under parachutes", "sprite", 96)
IMAGES["icon_epidemic"] = ("game ability icon, square, a purple toxic shockwave ring spreading outward with sick green virus particles", "sprite", 96)
IMAGES["icon_barricade"] = ("game ability icon, square, a riveted steel barricade wall", "sprite", 96)
IMAGES["icon_demolition"] = ("game ability icon, square, a bundle of dynamite with a blinking detonator", "sprite", 96)
IMAGES["icon_megaturret"] = ("game ability icon, square, a huge twin-barrel automatic turret", "sprite", 96)
IMAGES["icon_rally"] = ("game ability icon, square, a waving flag with arrows converging", "sprite", 96)
IMAGES["icon_desk"] = ("game ability icon, square, a desk with a monitor showing a map", "sprite", 96)

# --- poses d'animation des personnages (générées à partir du sprite de base comme référence)
ANIM_BASE = ("Use the character in the reference image. Redraw EXACTLY the same character: same face, same outfit, same colors, same equipment, "
             "same proportions, same cartoon art style with bold dark outlines, same top-down 3/4 RPG camera, facing right, full body visible. "
             "Isolated on a perfectly flat pure magenta (#FF00FF) background, no shadow, no text. New pose: ")
ATTACK = {
    "gunner": "firing the pipette blaster rifle to the right, bright orange muzzle flash at the barrel tip, slight recoil",
    "tank": "throwing a powerful forward punch to the right with the armored fist, burst of white steam from the vents",
    "healer": "aiming the spray gun to the right and spraying a glowing green healing mist",
    "cryo": "aiming the frost nozzle to the right and spraying a short cone of icy white liquid nitrogen vapor, the spray cone is short and ends well inside the image, not touching the image edge",
    "engineer": "firing a nail gun to the right with small sparks, determined face",
    "bioreactor": "throwing a powerful hydraulic ram punch to the right with the mechanical arm, a burst of white steam from the pistons",
    "pyro": "aiming the flamethrower nozzle to the right and shooting a short jet of orange fire, the flame ends well inside the image, not touching the image edge",
    "alchemist": "throwing a green potion flask forward to the right, arm extended, the flask in the air with a short bright green and yellow motion trail, no purple glow",
    "geneticist": "firing the syringe gun to the right, a glowing cyan syringe projectile leaving the barrel",
    "pharma": "aiming and firing the dart rifle to the right, a small syringe dart flying out of the barrel",
    "radio": "aiming the handheld emitter to the right and firing a yellow pulse wave of concentric arcs, the waves end well inside the image",
    "manager": "firing a small service pistol to the right",
}
CAST = {
    "gunner": "throwing a round lab flask grenade overhand, arm raised high",
    "tank": "raising the big round shield in front and shouting a war cry, feet planted",
    "healer": "raising both arms with a glowing green magical healing aura around the hands",
    "cryo": "raising the frost nozzle up at shoulder height, a small ring of swirling ice crystals and snowflakes circling around the body at waist level, "
            "nothing extending above the head",
    "engineer": "kneeling and hammering the ground with the big wrench, building something, sparks",
    "bioreactor": "slamming the hydraulic arm into the ground, releasing a ring of white steam shockwave around the feet",
    "pyro": "throwing a round sticky bomb with a blinking red light overhand, arm raised high",
    "alchemist": "mixing two potion flasks together in front of the chest, golden sparkles rising from them",
    "geneticist": "raising one hand holding a small glowing cyan DNA double helix hologram above the palm",
    "pharma": "throwing a round grenade overhand that releases a small colored gas cloud, arm raised high",
    "radio": "kneeling and planting a small tripod beacon on the ground, yellow radio waves rising from its antenna",
    "manager": "pointing forward giving an order, holding the tablet up",
}
FRAMES = {}
for _c in ("gunner", "tank", "healer", "cryo", "engineer", "bioreactor", "pyro", "alchemist", "geneticist", "pharma", "radio", "manager"):
    FRAMES[f"class_{_c}_walk1"] = (f"class_{_c}", "walking to the right, wide mid-stride: the NEAR leg (the leg closest to the viewer, fully visible) is extended far FORWARD to the right "
                                                  "with the heel touching the ground, the FAR leg (partly hidden behind the body) is extended far BACKWARD to the left on its toes", "h")
    FRAMES[f"class_{_c}_walk2"] = (f"class_{_c}", "walking to the right, wide mid-stride, the OPPOSITE leg position of a normal stride: the NEAR leg (the leg closest to the viewer, fully visible) "
                                                  "is extended far BACKWARD to the left, pushing off on its toes, while the FAR leg (partly hidden behind the near leg) is extended far FORWARD "
                                                  "to the right with its heel touching the ground. The near leg must be the BACK leg", "h")
    FRAMES[f"class_{_c}_attack"] = (f"class_{_c}", ATTACK[_c], "h")
    FRAMES[f"class_{_c}_cast"] = (f"class_{_c}", CAST[_c], "h")
    FRAMES[f"class_{_c}_down"] = (f"class_{_c}", "knocked out, lying flat on the ground on their back, eyes closed with dizzy stars above the head, equipment dropped next to them", "w")


# --- orientations (8 directions : droite, face-droite, face, dos-droite, dos + miroirs pour la gauche)
ANIM_DIR = ("Use the character in the reference image. Redraw EXACTLY the same character: same face, same outfit, same colors, same equipment, "
            "same proportions, same chibi cartoon art style with bold dark outlines, same top-down 3/4 RPG camera (camera above, looking down at about 45 degrees), "
            "full body visible, same size. Only ONE single character in the image. Isolated on a perfectly flat pure magenta (#FF00FF) background, no shadow, no text. ")
DIRS = {
    "front": "The character now faces TOWARD THE VIEWER: front view, walking down the screen toward the camera, face and chest fully visible, symmetric stance. "
             "Keep EXACTLY the colors of the reference (same helmet/hat color, same coat color) and keep every piece of equipment, including the handheld weapon or tool, held in front of the body.",
    "back": "The character now faces DIRECTLY AWAY FROM THE VIEWER: strict rear view, perfectly symmetric, walking straight up the screen away from the camera, shoulders level, "
            "body NOT turned to the left nor to the right. We see the back of the head (hair or helmet back), the back and the backpack centered on the back; the face, glasses and goggles are NOT visible at all. "
            "The handheld weapon or tool is held in front of the body, mostly hidden.",
    "frontright": "The character is now turned diagonally toward the BOTTOM-RIGHT corner of the screen: three-quarter FRONT view, body rotated 45 degrees between front view and right profile, "
                  "MORE turned toward the viewer than the reference: the chest and belly face mostly toward the camera, both eyes clearly visible, the face looks down-right toward the camera, "
                  "both feet visible side by side pointing down-right.",
    "backright": "The character is now turned diagonally toward the TOP-RIGHT corner of the screen: three-quarter BACK view, we mostly see the back and the right side, face hidden, body rotated 45 degrees between back view and right profile.",
}
for _c in ("gunner", "tank", "healer", "cryo", "engineer", "bioreactor", "pyro", "alchemist", "geneticist", "pharma", "radio", "manager"):
    for _d, _txt in DIRS.items():
        FRAMES[f"class_{_c}_{_d}"] = (f"class_{_c}", _txt + " Standing idle.", "h", "dir")
        FRAMES[f"class_{_c}_{_d}_walk1"] = (f"class_{_c}_{_d}", "Keep EXACTLY the same facing direction and viewing angle as the reference. Pose: walking, mid-stride, the character's LEFT leg forward and RIGHT leg back, arms swinging. Same equipment as the reference, do not add, remove or duplicate any object.", "h", "dir")
        FRAMES[f"class_{_c}_{_d}_walk2"] = (f"class_{_c}_{_d}", "Keep EXACTLY the same facing direction and viewing angle as the reference. Pose: walking, mid-stride, the character's RIGHT leg forward and LEFT leg back, arms swinging the other way. Same equipment as the reference, do not add, remove or duplicate any object.", "h", "dir")
    # le sprite de base est déjà de 3/4 droite : partir de la vue de face pour obtenir une vraie diagonale bas-droite
    FRAMES[f"class_{_c}_frontright"] = (f"class_{_c}_front", "The reference shows the character in FRONT view, facing the camera. Rotate the character 45 degrees so it now faces "
                                        "diagonally toward the BOTTOM-RIGHT corner of the screen: three-quarter front view, halfway between this front view and a right profile. "
                                        "The face is still clearly visible (both eyes) but looks down-right, the chest is turned partly to the right, the shoulder on the right side of the image is further back "
                                        "than the other one, the feet point down-right. Keep the same equipment held the same way. Standing idle.", "h", "dir")
FRAMES["chef_olivier_stir"] = ("chef_olivier", "stirring the soup pot with a big wooden ladle, happy, steam rising", "h")


def gen_frame(name):
    base, pose, norm = FRAMES[name][:3]
    prefix = ANIM_DIR if len(FRAMES[name]) > 3 else ANIM_BASE
    raw_path = os.path.join(RAW, name + ".bin")
    if os.path.exists(raw_path) and name not in FORCE:
        raw = open(raw_path, "rb").read()
    else:
        ref = Image.open(os.path.join(OUT_IMG, base + ".png")).convert("RGBA")
        bg = Image.new("RGBA", (ref.width + 80, ref.height + 80), (255, 0, 255, 255))
        bg.alpha_composite(ref, (40, 40))
        buf = io.BytesIO()
        bg.convert("RGB").save(buf, "PNG")
        raw = gemini_image(prefix + pose, "1:1", buf.getvalue())
        open(raw_path, "wb").write(raw)
    out = process_sprite(raw, 400)
    if name in FLIP_H:
        out = out.transpose(Image.FLIP_LEFT_RIGHT)
    ref =Image.open(os.path.join(OUT_IMG, base + ".png"))
    w, h = out.size
    if norm == "h":
        s = ref.height / h
    else:
        s = ref.height * 1.05 / w
    out = out.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    out.save(os.path.join(OUT_IMG, name + ".png"), optimize=True)
    print(f"[frame] {name} -> {out.size}", flush=True)


SFX = {
    "shoot": ("short futuristic laser pipette blaster shot, pew, punchy", 0.5),
    "shoot_heavy": ("heavy metallic thump shot, cannon, short", 0.6),
    "heal": ("magical soft healing chime with sparkles", 1.0),
    "cryo": ("pressurized liquid nitrogen spray hiss, icy crackle", 1.0),
    "freeze": ("ice freezing crystallizing crack, magical", 1.0),
    "explosion": ("small cartoon explosion with glass flask shatter", 1.2),
    "squish": ("small wet squishy splat, cartoon slime pop", 0.5),
    "hurt": ("short male grunt of pain, cartoon", 0.5),
    "tower_destroyed": ("big crumbling rock tower collapse with water splash", 2.0),
    "gate_hit": ("heavy metal door being banged, clang", 0.6),
    "level_up": ("triumphant short video game level up jingle", 1.5),
    "boss_roar": ("giant underwater sea monster roar, bubbly, deep", 2.5),
    "threat_up": ("ominous alarm siren short, laboratory warning", 2.0),
    "build": ("mechanical ratchet wrench building, clank clank", 1.0),
    "eat": ("happy eating soup slurp, yummy", 1.0),
    "spit": ("wet acid spit projectile, slimy", 0.5),
    "mortar": ("mortar launch thump with whistle", 1.0),
    "dash": ("quick whoosh swoosh", 0.5),
    "taunt": ("loud warrior war cry shout, short", 1.0),
    "revive": ("defibrillator charge and zap, then a heartbeat", 1.5),
    "victory": ("victory fanfare orchestral short", 4.0),
    "defeat": ("sad defeat trombone, game over", 3.0),
    "gate_open": ("heavy hydraulic sliding blast door opening, short hiss and metal rumble", 1.2),
    "step_grass": ("a single soft footstep on grass, close, short", 0.5),
    "step_dirt": ("a single footstep on a dirt and gravel path, crunchy, short", 0.5),
    "step_sand": ("a single footstep on soft dry beach sand, short", 0.5),
    "step_water": ("a single footstep splashing in shallow water, short", 0.5),
    "step_floor": ("a single shoe footstep on a hard laboratory floor, short", 0.5),
    "hitmarker": ("short crisp video game hit marker tick, satisfying", 0.5),
    "emerge": ("wet bubbling creature emerging from mud, slimy plop", 0.8),
    "amb_land": ("calm meadow daytime ambience, a few songbirds chirping occasionally, soft rustle of leaves, quiet, no wind, no insects, no hiss, seamless loop", 20.0),
    "amb_lab": ("laboratory interior room tone, soft machine hum, bubbling aquarium pumps, faint clinking of a kitchen, seamless loop", 20.0),
    "ambient": ("calm seaside ambience, gentle waves, seagulls far away, loopable", 15.0),
}


def gemini_image(prompt, aspect="1:1", ref=None):
    key = ENV["GEMINI_API_KEY"]
    parts = [{"text": prompt}]
    if ref:
        parts.insert(0, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(ref).decode()}})
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={key}"
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=180))
            for p in r["candidates"][0]["content"]["parts"]:
                if "inlineData" in p:
                    return base64.b64decode(p["inlineData"]["data"])
            raise RuntimeError("no image in response")
        except Exception as e:
            rate = isinstance(e, urllib.error.HTTPError) and e.code == 429
            msg = e.read()[:120] if isinstance(e, urllib.error.HTTPError) else e
            print(f"  retry {attempt+1}: {msg}", flush=True)
            # quota de dépense dépassé : attendre nettement plus longtemps
            time.sleep((30 if rate else 4) * (attempt + 1))
    raise RuntimeError("gemini failed")


def key_magenta(img):
    """Détourage du fond magenta (tolérant au JPEG) + suppression du débordement de couleur."""
    img = img.convert("RGB")
    px = img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()
    out = []
    for r, g, b in px:
        m = min(r, b) - g  # "magenta-ness"
        if m > 110 and r > 150 and b > 150:
            out.append((0, 0, 0, 0))
        elif m > 40 and r > 110 and b > 110:
            a = int(255 * (110 - m) / 70)
            # despill : ramène r et b vers g
            out.append((min(r, g + 40), g, min(b, g + 40), max(0, min(255, a))))
        else:
            out.append((r, g, b, 255))
    o = Image.new("RGBA", img.size)
    o.putdata(out)
    # érosion légère de l'alpha pour enlever le liseré
    a = o.getchannel("A").filter(ImageFilter.MinFilter(3))
    o.putalpha(a)
    return o


def process_sprite(raw, size):
    img = Image.open(io.BytesIO(raw))
    w, h = img.size
    scale = min(1.0, (size * 2.2) / max(w, h))
    img = img.convert("RGB").resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    o = key_magenta(img)
    bbox = o.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    if bbox:
        o = o.crop(bbox)
    w, h = o.size
    s = size / max(w, h)
    return o.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)


def make_seamless(img):
    """Rend une texture raccordable : mélange image / image décalée de moitié avec un masque radial."""
    w, h = img.size
    rolled = Image.new(img.mode, (w, h))
    hw, hh = w // 2, h // 2
    rolled.paste(img.crop((hw, hh, w, h)), (0, 0))
    rolled.paste(img.crop((0, hh, hw, h)), (w - hw, 0))
    rolled.paste(img.crop((hw, 0, w, hh)), (0, h - hh))
    rolled.paste(img.crop((0, 0, hw, hh)), (w - hw, h - hh))
    mask = Image.new("L", (w, h))
    mp = []
    for y in range(h):
        dy = abs(y - h / 2) / (h / 2)
        for x in range(w):
            dx = abs(x - w / 2) / (w / 2)
            d = max(dx, dy)
            v = 1.0 if d < 0.55 else max(0.0, 1 - (d - 0.55) / 0.4)
            mp.append(int(255 * v))
    mask.putdata(mp)
    return Image.composite(img, rolled, mask)


def gen_image(name):
    prompt, kind, size = IMAGES[name]
    os.makedirs(RAW, exist_ok=True)
    raw_path = os.path.join(RAW, name + ".bin")
    if os.path.exists(raw_path) and name not in FORCE:
        raw = open(raw_path, "rb").read()
    else:
        full = (prompt + ". " + STYLE) if kind == "sprite" else prompt
        aspect = "16:9" if kind == "bg" else "1:1"
        raw = gemini_image(full, aspect)
        open(raw_path, "wb").write(raw)
    if kind == "sprite":
        out = process_sprite(raw, size)
        if name in FLIP_H:
            out = out.transpose(Image.FLIP_LEFT_RIGHT)
    elif kind == "tile":
        out = Image.open(io.BytesIO(raw)).convert("RGB").resize((size, size), Image.LANCZOS)
        out = make_seamless(out)
    else:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        w, h = img.size
        out = img.resize((size, int(h * size / w)), Image.LANCZOS)
    path = os.path.join(OUT_IMG, name + (".png" if kind != "bg" else ".jpg"))
    if kind == "bg":
        out.save(path, quality=88)
    else:
        out.save(path, optimize=True)
    print(f"[img] {name} -> {out.size}", flush=True)


def gen_sfx(name):
    text, dur = SFX[name]
    key = ENV.get("ELEVENLAB_API_KEY") or ENV.get("ELEVENLABS_API_KEY")
    body = {"text": text, "duration_seconds": dur, "prompt_influence": 0.5}
    if name == "ambient" or name.startswith("amb_"):
        body["loop"] = True
    req = urllib.request.Request("https://api.elevenlabs.io/v1/sound-generation", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "xi-api-key": key})
    try:
        data = urllib.request.urlopen(req, timeout=180).read()
    except urllib.error.HTTPError as e:
        body = e.read()[:200]
        print(f"[sfx] {name} ÉCHEC {e.code}: {body}", flush=True)
        return b"authentication" not in body and b"invalid_api_key" not in body
    open(os.path.join(OUT_SFX, name + ".mp3"), "wb").write(data)
    print(f"[sfx] {name} ok", flush=True)
    return True


MUSIC = {
    "music_explore": ("Calm, adventurous and playful exploration music for a colorful cartoon laboratory defense game: marimba, pizzicato strings, "
                      "light percussion, warm pads, instrumental, seamless loop", 90000),
    "music_combat": ("Tense, energetic combat music for a cartoon action defense game: driving drums, staccato strings, brass stabs, "
                     "urgent but fun, instrumental, seamless loop", 90000),
}


def gen_music(name):
    prompt, ms = MUSIC[name]
    key = ENV.get("ELEVENLAB_API_KEY") or ENV.get("ELEVENLABS_API_KEY")
    req = urllib.request.Request("https://api.elevenlabs.io/v1/music", data=json.dumps({"prompt": prompt, "music_length_ms": ms}).encode(),
                                 headers={"Content-Type": "application/json", "xi-api-key": key})
    try:
        data = urllib.request.urlopen(req, timeout=600).read()
    except urllib.error.HTTPError as e:
        print(f"[music] {name} API musique indisponible ({e.code}: {e.read()[:160]}) -> boucle d'effets sonores", flush=True)
        req = urllib.request.Request("https://api.elevenlabs.io/v1/sound-generation",
                                     data=json.dumps({"text": prompt, "duration_seconds": 22, "loop": True, "prompt_influence": 0.4}).encode(),
                                     headers={"Content-Type": "application/json", "xi-api-key": key})
        data = urllib.request.urlopen(req, timeout=300).read()
    open(os.path.join(OUT_SFX, name + ".mp3"), "wb").write(data)
    print(f"[music] {name} ok ({len(data) // 1024} Ko)", flush=True)


# répliques du chef Olivier (synthèse vocale ElevenLabs, multilingue)
CHEF_VOICE = "2EiwWnXFnvU5JabPnv8n"
VOICE = {
    "chef_hello": "Ah, bienvenue au Bionolab ! Venez donc au comptoir, j'ai une bonne soupe bien chaude !",
    "chef_hurt": "Oh là là, vous êtes tout amoché ! Venez vite au comptoir, je vous sers un bol !",
    "chef_eat": "Bon appétit ! Rien de tel qu'une soupe du chef Olivier pour repartir au combat !",
    "chef_full": "Allez, retournez défendre le labo, je garde la marmite au chaud !",
    "chef_danger": "Les larves attaquent les portes ! Mangez vite et filez les repousser !",
    "chef_idle": "Hmm, encore un peu de sel... Parfait ! Qui veut goûter ?",
}


def gen_voice(name):
    key = ENV.get("ELEVENLAB_API_KEY") or ENV.get("ELEVENLABS_API_KEY")
    body = {"text": VOICE[name], "model_id": "eleven_multilingual_v2", "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.6}}
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{CHEF_VOICE}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "xi-api-key": key})
    data = urllib.request.urlopen(req, timeout=120).read()
    open(os.path.join(OUT_SFX, name + ".mp3"), "wb").write(data)
    print(f"[voix] {name} ok", flush=True)


FORCE = set()
# sprites générés tête à gauche : retournés horizontalement après traitement
FLIP_H = {"larva_3dpf"}

if __name__ == "__main__":
    args = sys.argv[1:]
    only_sfx = "--only-sfx" in args
    only_img = "--only-img" in args
    if "--force" in args:
        FORCE = set(a for a in args[args.index("--force") + 1:] if not a.startswith("--"))
    os.makedirs(OUT_IMG, exist_ok=True)
    os.makedirs(OUT_SFX, exist_ok=True)
    if not only_sfx:
        todo = [n for n in IMAGES if n in FORCE or not any(os.path.exists(os.path.join(OUT_IMG, n + e)) for e in (".png", ".jpg"))]
        print(f"{len(todo)} images à générer", flush=True)
        with ThreadPoolExecutor(6) as ex:
            for f in [ex.submit(gen_image, n) for n in todo]:
                try:
                    f.result()
                except Exception as e:
                    print("[img] erreur", e, flush=True)
        done_forced = set()
        for _pass in range(3):
            todo = [n for n in FRAMES if (n in FORCE and n not in done_forced) or not os.path.exists(os.path.join(OUT_IMG, n + ".png"))]
            todo = [n for n in todo if os.path.exists(os.path.join(OUT_IMG, FRAMES[n][0] + ".png")) and FRAMES[n][0] not in [t for t in todo]]
            if not todo:
                break
            print(f"passe {_pass + 1} : {len(todo)} poses à générer", flush=True)
            with ThreadPoolExecutor(6) as ex:
                for f in [ex.submit(gen_frame, n) for n in todo]:
                    try:
                        f.result()
                    except Exception as e:
                        print("[frame] erreur", e, flush=True)
            done_forced |= set(todo)
    if not only_img:
        todo = [n for n in SFX if n in FORCE or not os.path.exists(os.path.join(OUT_SFX, n + ".mp3"))]
        print(f"{len(todo)} sons à générer", flush=True)
        for n in todo:
            if not gen_sfx(n):
                print("[sfx] arrêt : clé ElevenLabs invalide ? (doit commencer par sk_)", flush=True)
                break
    if not only_img:
        for n in (VOICE if "--voices" in args else {}):  # voix du chef désactivées par défaut (bulles écrites)
            if n in FORCE or not os.path.exists(os.path.join(OUT_SFX, n + ".mp3")):
                try:
                    gen_voice(n)
                except Exception as e:
                    print("[voix] erreur", n, e, flush=True)
        for n in MUSIC:
            if n in FORCE or not os.path.exists(os.path.join(OUT_SFX, n + ".mp3")):
                try:
                    gen_music(n)
                except Exception as e:
                    print("[music] erreur", n, e, flush=True)
    # manifeste lu par le client
    manifest = {
        "img": sorted(os.path.splitext(f)[0] for f in os.listdir(OUT_IMG)),
        "imgExt": {os.path.splitext(f)[0]: os.path.splitext(f)[1] for f in os.listdir(OUT_IMG)},
        "sfx": sorted(os.path.splitext(f)[0] for f in os.listdir(OUT_SFX)),
        "ver": int(time.time()),  # empêche le navigateur de garder d'anciennes versions en cache
    }
    json.dump(manifest, open(os.path.join(ROOT, "public", "assets", "manifest.json"), "w"), indent=1)
    print("manifeste écrit", flush=True)
