# Bionolabs Defense

Tower defense coopératif en vue de dessus, jouable dans le navigateur sur le réseau local.

## Lancer une partie

1. Sur le PC hôte : double-cliquer `lancer.bat` (ou `python server.py`). Aucune dépendance à installer.
2. Le serveur affiche les adresses, par ex. `http://192.168.1.214:8080`.
3. Chaque joueur ouvre cette adresse, entre son pseudo, choisit sa classe, puis « Lancer la partie ».
   On peut rejoindre une partie en cours (niveau de rattrapage automatique).

Au premier lancement, Windows demande d'autoriser Python dans le pare-feu : cocher **réseaux privés**, sinon les autres PC ne pourront pas se connecter.

## Commandes

| Touche | Action |
|---|---|
| ZQSD / WASD / flèches | Se déplacer |
| Clic gauche (maintenu) | Attaque principale |
| Clic droit | Capacité secondaire |
| 1 2 3 | Capacités débloquées dans les talents |
| Tab, ou clic sur le cercle de niveau / le bouton « Talents » | Arbre de talents (le bouton clignote quand des points sont disponibles) |
| E (près du marchand) | Ouvrir la boutique |
| F | Capacité spéciale (Pyrotechnicien : faire sauter les charges) |
| R (à terre, après 30 s) | Retourner au labo |
| F3 | Diagnostic : FPS, temps de rendu, ping, régularité du réseau, débit |
| F4 | Qualité graphique (haute / moyenne / basse). Elle baisse automatiquement si les FPS restent faibles |
| M | Couper / remettre la musique |
| G, clic molette ou clic sur la minimap | Signaler un endroit à l'équipe |
| Entrée | Chat |

## Règles

- Les larves sortent de la mer et remontent le chemin jusqu'aux 3 portes, puis au Bionolab. Si le labo tombe, c'est perdu.
- Tuer des larves fait monter la **menace**, et le temps aussi. Avec elle viennent des larves plus nombreuses et plus fortes : 1dpf, puis 3dpf et 5dpf. Ensuite arrivent les mutations : cracheuses au niveau 6, brutes au niveau 8, artilleuses au niveau 10.
- **5 crêtes rocheuses** barrent la carte de haut en bas. Le seul passage est la brèche du chemin, gardée par **2 tours zebrafish** : 10 tours au total. Chaque tour détruite fait monter la menace. Tant qu'il en reste une, la **Reine Larve** dans la mer est invulnérable. La tuer donne la victoire.
- L'XP est partagée par tous les joueurs à proximité. Chaque niveau donne 1 point de talent (niveau 30 max).
- À terre, on a **60 s** pour être relevé par un allié. Dès 30 s, on peut retourner au labo (touche **R**). À 60 s, le retour est automatique.
- Les arbres, rochers, buissons, caisses, tours et autres obstacles bloquent le passage. Les fougères, les herbes et les fleurs ne bloquent pas.
- La vie ne remonte pas toute seule. Il y a trois moyens de la récupérer : le Biomédic, le **chef Olivier** au labo (rester près de lui), ou être relevé par un allié quand on est à terre (rester à côté de lui 2,5 s).

## Le monde

- **Le Bionolab** est une pièce vue de l'intérieur, avec une porte au sud. On y apparaît au début et on y réapparaît après un K.O. Le **chef Olivier** est derrière son comptoir cuisine : on se soigne en restant près de lui.
- **Brouillard de guerre** : on voit dans un cône devant soi (vers la souris) et dans un petit cercle autour de soi. La muraille, les murs du labo, les portes fermées et les falaises (vues d'en bas) bloquent la vue. La vision est partagée entre coéquipiers.
- **Deux murs défensifs** :
  - le **mur extérieur**, avec une grande porte sur le chemin, est la première ligne de défense ;
  - la **muraille intérieure**, avec 3 portes, protège le labo.
- **Tours de guet** : 2 contre le mur extérieur, 6 contre la muraille intérieure. On y monte par une échelle, on profite du bonus de hauteur et on est hors d'atteinte des larves au corps à corps. Un **garde** y tire automatiquement sur les larves.
- **La muraille** traverse la carte de part en part. On ne peut pas la contourner : il faut passer par l'une des 3 portes. Les portes s'ouvrent quand un joueur approche (lampe verte) et restent infranchissables pour les larves tant qu'elles ne sont pas détruites. L'Ingénieur peut les réparer, même détruites.
- **Les plateaux** sont des falaises auxquelles on accède par une rampe. En hauteur, on gagne +30 % de portée et +15 % de dégâts, et les larves de corps à corps ne peuvent pas vous atteindre. En revanche, les cracheuses et les artilleuses le peuvent.
- **Balcons du Bionolab** : deux balcons sur le mur est, accessibles par un escalier intérieur, pour tirer en hauteur sur les larves qui approchent.
- **En hauteur** (tour de guet, falaise, balcon), la caméra recule pour voir plus loin.
- **Changer de personnage** (bouton en bas à droite) : retour au menu, nouvelle classe, et on recommence au niveau 1. Les joueurs qui rejoignent en cours de partie commencent aussi au niveau 1.
- **Molette de la souris** : zoom.

## Boutique

Au nord du labo, le **marchand Gérard** vend des améliorations. Approche-toi de lui dans la boutique et appuie sur **E**.

Les **points de recherche** 🧪 sont **communs** à toute l'équipe. Chaque larve tuée en rapporte (plus pour les grosses), une tour détruite en rapporte 80, et la partie démarre avec 100 points. Chaque achat est annoncé à tous.

| Amélioration | Effet | Prix |
|---|---|---|
| Portes renforcées (3 niv.) | +40 % de vie pour toutes les portes, réparées à neuf | 120 / 260 / 450 |
| Recrues | Un 2e garde dans chaque tour de guet | 300 |
| Gardes vétérans (3 niv.) | +35 % de dégâts et +20 % de cadence par niveau | 150 / 300 / 500 |
| Glu sur le chemin (3 niv.) | 2 flaques par niveau, au-delà du mur extérieur, qui ralentissent fortement les larves | 100 / 200 / 350 |
| Longue-vue (3 niv.) | +15 % de portée de vue pour toute l'équipe par niveau | 120 / 240 / 400 |
| Mercenaire (jusqu'à 4) | Un allié contrôlé par le serveur qui avance sur le chemin, combat et revient se soigner au comptoir | 250 / 350 / 450 / 550 |

## Classes

Elles sont classées par type dans l'écran de sélection.

**🛡️ Tanks**
- **Autoclave** : coups de vapeur, bouclier, provocation, charge, séisme.
- **Bioréacteur** : une jauge de pression monte quand il encaisse ou frappe. Au-delà de 70 %, il frappe plus fort ; à 100 %, il surchauffe. La **Purge** libère toute la pression en une onde dont la puissance dépend de la jauge. Il dispose aussi d'un ancrage et d'un cœur de réacteur.

**⚔️ Dégâts**
- **Gunner** : pipette-blaster, grenade, rafale, roulade, tir perçant.
- **Pyrotechnicien** : lance-flammes à carburant ; le feu se propage dans l'herbe. Ses charges collantes explosent avec **F**. Il a aussi des barils de fluide, une propulsion et des feux d'artifice.
- **Alchimiste** : fioles rouges, bleues ou vertes (clic droit pour changer). Deux couleurs qui se touchent réagissent : rouge + bleu = vapeur explosive, bleu + vert = gel collant, rouge + vert = nuage acide, les trois = réaction en chaîne.

**❄️ Contrôle**
- **Cryogéniste** : jet d'azote, grenade cryogénique, gel, mur de glace, blizzard.
- **Généticien** : sa seringue convertit les larves sous 30 % de vie, qui combattent alors pour l'équipe. Il dispose aussi d'un marqueur, d'une mutation en brute, de phéromones et du clonage.

**✚ Soutien & défense**
- **Biomédic** : sérum, zone de soin, soin de groupe, bulle, défibrillateur.
- **Pharmacologue** : il tire des fléchettes de produits sur ses alliés : adrénaline, stéroïde ou anesthésiant. Deux produits donnent un cocktail, trois une overdose. Il a aussi un antidote, un nuage de dispersion et un sérum expérimental.
- **Radiologue** : jusqu'à 3 émetteurs qui amplifient les dégâts, protègent avec un bouclier ou brouillent les larves et les tours. Trois émetteurs en triangle doublent l'effet à l'intérieur. Surcharge en ultime.
- **Ingénieur** : tourelles, réparation, mines, surcharge.

**👔 Commandement** (un seul joueur par partie)
- **Gérant de laboratoire** : il a son bureau dans le labo. **E** près du fauteuil pour s'asseoir ou se lever ; assis, il passe en **vue RTS**.
  - Clic gauche ou cadre de sélection pour choisir des soldats. **Espace** les sélectionne tous.
  - Clic droit : attaque-déplacement. **Maj** + clic droit : déplacement simple. Clic droit sans sélection : point de ralliement.
  - **S** : tenir la position. **H** : recentrer sur la base. Touches de déplacement ou bords de l'écran : caméra.
  - **1-4** produisent des soldats contre des points de recherche 🧪 : Laborantin armé, Garde blindé, Cryo-soldat, Infirmier de terrain. Les trois derniers se débloquent dans les talents.
  - Effectif limité à 6 soldats, +2 par rang du talent « Effectifs ». D'autres talents renforcent chaque type.
  - Les soldats sont contrôlés uniquement par lui : il ne peut pas donner d'ordres aux joueurs.

## 7ᵉ anniversaire de Bionomous 🎂

- Un écran d'accueil animé : confettis, ballons, bougies.
- Une bannière dans l'écran de sélection.
- Une fête devant le Bionolab : guirlande, panneau, ballons, gâteau et cadeaux.

## Assets

`python tools/assetgen.py` génère ce qui manque : les images avec Gemini (fond magenta détouré automatiquement) et les sons avec ElevenLabs. Les clés sont lues dans `.env`.
Options : `--only-img`, `--only-sfx`, `--force nom1 nom2`.
Tant qu'il n'y a pas de fichier son, le jeu utilise des sons synthétisés.

## Tests et debug

- `python server.py 8080 --debug` active les commandes de test, via l'URL :
  `http://localhost:8080/?auto=Moi&cls=gunner&start=1&dbg={"tp":[9000,1200],"lvl":10,"threat":8}`
- Autres clés de `dbg` : `"plateau":2` (téléporte sur un plateau), `"gate":0` (près d'une porte), `"tower":3` (près d'une tour), `"towers":1` (détruit toutes les tours).
- `python tools/bots.py 3 localhost:8080 --start` connecte 3 bots qui avancent vers la mer et combattent.
