# Bionolabs Defense

Tower defense coopératif en vue de dessus, jouable dans le navigateur sur le réseau local.

## Lancer une partie

1. Sur le PC hôte : double-cliquer `lancer.bat` (ou `python server.py`). Aucune dépendance à installer.
2. Le serveur affiche les adresses, par ex. `http://192.168.1.214:8080`.
3. Chaque joueur ouvre cette adresse, entre son pseudo, choisit sa classe (la liste de droite montre qui est déjà dans l'équipe et avec quelle classe), puis « Lancer la partie ».
   On peut rejoindre une partie en cours (niveau de rattrapage automatique).
   Si on recharge la page ou qu'on perd la connexion, on retrouve automatiquement son personnage, là où il était, tant que la partie est en cours. Le personnage reste en jeu pendant l'absence. S'il n'y a plus aucun joueur connecté pendant 2 minutes, la partie repart de zéro.

Au premier lancement, Windows demande d'autoriser Python dans le pare-feu : cocher **réseaux privés**, sinon les autres PC ne pourront pas se connecter.

## Commandes

| Touche | Action |
|---|---|
| ZQSD / WASD / flèches | Se déplacer |
| Clic gauche (maintenu) | Attaque principale |
| Clic droit | Capacité secondaire |
| Échap | Menu : qualité graphique, tremblements d'écran (activés ou non), changer de personnage (et cheats pour l'admin) |
| (survol) icônes à droite de la barre de sorts | **Buffs** actifs : à couvert, position surélevée, invincibilité, boucliers, émetteurs du Radiologue, produits du Pharmacologue, rafale, surpuissance… (malus en rouge : fatigue, étourdissement). Le survol donne le détail. |
| 1 2 3 | Capacités débloquées dans les talents |
| Tab, ou clic sur le cercle de niveau / le bouton « Talents » | Arbre de talents (le bouton clignote quand des points sont disponibles) |
| E (près du marchand) | Ouvrir la boutique |
| R (à terre, après 30 s) | Retourner au labo |
| F3 | Diagnostic : FPS, temps de rendu, ping, régularité du réseau, débit |
| F4 | Qualité graphique (haute / moyenne / basse), aussi réglable dans le menu Échap. Elle baisse automatiquement si les FPS restent faibles. En basse, les ombres portées, les lumières, la brume, la météo et l'étalonnage sont coupés |
| M | Couper / remettre la musique |
| G, clic molette ou clic sur la minimap | Signaler un endroit à l'équipe |
| Entrée | Chat |

## Règles

- Les larves sortent de la mer et remontent le chemin jusqu'aux 3 portes, puis au Bionolab, qu'elles attaquent par le mur est, entre les deux balcons. Si le labo tombe, c'est perdu.
- Une larve près d'une porte encore debout s'attaque d'abord à la porte plutôt qu'aux joueurs, gardes ou tourelles qui sont derrière. Les crachats et les zones des tirs ennemis endommagent aussi les portes et le labo.
- Tuer des larves fait monter la **menace**, et le temps aussi. Avec elle viennent des larves plus nombreuses et plus fortes : 1dpf, puis 3dpf et 5dpf. Ensuite arrivent les mutations : cracheurs verts au niveau 10, blindés (brutes) au niveau 15, mortiers (artilleurs) au niveau 20.
- **5 crêtes rocheuses** barrent la carte de haut en bas. Le seul passage est la brèche du chemin, gardée par **2 tours zebrafish** : 10 tours au total. Chaque tour détruite fait monter la menace. Tant qu'il en reste une, la **Reine Larve** dans la mer est invulnérable. La tuer donne la victoire.
- **Apparition des larves** : elles sortent de la mer près de la Reine Larve, ou surgissent sur le chemin uniquement dans la zone que l'équipe n'a jamais atteinte (environ 1600 u. devant le joueur le plus avancé, jamais à moins de 1400 u. d'un joueur). Seule la vague du début est déjà en route sur le chemin.
- **Cours d'eau** : jusqu'à 3 rivières jaillissent d'une source dans les rochers, au nord, et se perdent dans un gouffre plus au sud. Leur largeur varie, l'eau s'écoule vers le gouffre et les berges sont bordées de sable, de galets, de roseaux et de fougères. On ne peut pas les traverser à pied, sauf par le **pont en bois** posé sur toute la largeur d'eau là où le chemin les croise.
- **Noms** : joueurs en jaune, mercenaires en gris, soldats du labo (gardes et soldats du Gérant) en bleu, bleu clair quand un Gérant est connecté.
- **Vagues** : les groupes de larves arrivent deux fois moins souvent mais sont 1,5 fois plus nombreux ; la menace monte 1,5 fois moins vite.
- **Tours ennemies** : on peut les viser sur toute leur hauteur, pas seulement au pied.
- **Sorts lancés** (grenades, Molotov, fioles) : un cercle au sol montre le point d'impact ; au-delà de la portée maximale, il devient orange et reste à la limite.
- L'XP est partagée par tous les joueurs à proximité. Chaque niveau donne 1 point de talent, jusqu'au niveau 50. Le niveau 20 fait avancer l'arbre de déblocage des personnages, le niveau 30 ouvre les **évolutions de sorts** (voir Classes). La courbe d'expérience est volontairement régulière : les niveaux continuent d'arriver en milieu de partie. L'arbre de talents (Tab) s'ouvre en grand ; on le déplace en glissant et on zoome à la molette (ou avec les boutons + / − / ⟲). Le clic gauche y est le premier talent, acquis d'emblée, avec ses améliorations (+10 % par rang) ; le clic droit se débloque au niveau 3, avec les siennes (+15 % d'efficacité, −6 % de recharge par rang). Il n'y a pas d'autre condition de niveau (hors évolutions du niveau 30) : c'est l'ordre des points investis qui compte. L'arbre propose ensuite les techniques, la puissance, l'endurance et une section **Cadence, recharge & vue** commune à toutes les classes (+10 % de vitesse d'attaque, +12 % de portée de vue par rang). **Chaque rang d'un talent est une case** ; un talent enfant part d'un rang précis de son parent (par exemple le passif de classe à partir de Puissance II), ce qui permet un embranchement à chaque niveau. Une suite encore cachée est signalée par un petit pointillé sous la case d'où elle partira. Des **flèches** relient chaque prérequis au talent qu'il débloque (pointillées tant que le prérequis n'est pas rempli, jaunes ensuite), y compris un second parent possible ou un prérequis supplémentaire. Un talent qui demande **deux prérequis** (par exemple une alternative qui exige aussi la compétence précédente, ou l'évolution du clic droit) apparaît dès que son parent est visible, mais reste masqué (« ??? ») jusqu'à ce que les deux soient remplis ; l'info-bulle indique ce qu'il faut. Les améliorations « + » donnent leurs valeurs exactes par rang (durées, dégâts, rayons, soins) au lieu d'un pourcentage d'« efficacité ». Les **sorts actifs** (clics et touches 1 à 3) ont un contour épais bleu (violet pour les alternatives) qui les distingue des passifs. La description d'une case s'affiche dans une info-bulle au premier plan.
- **Début de partie** : au niveau 1, les personnages n'ont que 60 % de leurs dégâts et 75 % de leurs PV. Ce retard se rattrape niveau après niveau jusqu'au niveau 6 : les 5 premiers niveaux se jouent à l'abri des murailles, avec les tours et les gardes. Ensuite, chaque rôle progresse à sa façon à chaque niveau, jusqu'au niveau 30 :
  - **dégâts** (Gunner, Pyrotechnicien, Alchimiste, Cryogéniste, Généticien) : +1 % de dégâts et +1 % de cadence ;
  - **défenseurs** (Rempart, Bioréacteur) : +1,5 % de PV et +0,4 % de réduction des dégâts ;
  - **soutiens** (Biomédic, Pharmacologue, Ingénieur, Radiologue, Gérant) : un point de talent de plus aux niveaux 2, 3 et 4, pour avoir leurs compétences plus tôt.
- Un joueur relevé est **invincible pendant 5 s** (il clignote légèrement).
- À terre, on a **60 s** pour être relevé par un allié. Dès 30 s, on peut retourner au labo (touche **R**). À 60 s, le retour est automatique.
- Les arbres, rochers, buissons, caisses, tours et autres obstacles bloquent le passage. Les fougères, les herbes et les fleurs ne bloquent pas.
- La vie ne remonte pas toute seule. Il y a trois moyens de la récupérer : le Biomédic, le **chef Olivier** au labo (rester près de lui), ou être relevé par un allié quand on est à terre (rester à côté de lui 2,5 s).

## Le monde

- **Caméra inclinée** : le sol est vu de biais (écrasé à 75 % en hauteur) ; personnages, décors et murs restent droits.
- **Toits** : de l'extérieur, le labo, le bureau du Gérant et la boutique montrent leur toit et cachent leur intérieur ; le toit s'efface quand on entre. À l'intérieur d'un bâtiment, on voit toute la pièce, sans tenir compte du cône de vision.
- **Décor atténué** : sol, végétation, eau, crêtes et mobilier sont légèrement désaturés et assombris pour faire ressortir les joueurs, unités, larves, tours et effets (réglage `DECO_FILTER` dans `main.js`).
- **Le Bionolab** est une pièce vue de l'intérieur, avec une porte au sud. On y apparaît au début et on y réapparaît après un K.O. Le **chef Olivier** est derrière son comptoir cuisine : on se soigne en restant près de lui.
- **Brouillard de guerre** : on voit dans un cône devant soi (vers la souris) et dans un petit cercle autour de soi. La muraille, les murs du labo, les portes fermées et les falaises (vues d'en bas) bloquent la vue. La vision est partagée entre coéquipiers.
- **Deux murs défensifs** :
  - le **mur extérieur**, avec une grande porte sur le chemin, est la première ligne de défense. Sur ses 1 500 derniers pixels, le chemin serpente au fond d'un **couloir** entre deux **falaises** (nord et sud). Le mur extérieur court sur leurs deux rebords, et des tours de guet avec leurs gardes les surplombent (3 au nord, 2 au sud). Les larves avancent en contrebas, sous le tir des gardes. Chaque falaise a un escalier de pierre côté labo, à l'écart de la porte. Vers l'avant du couloir, une **passerelle** de pierre relie les deux falaises au-dessus du chemin. Les larves passent dessous. Un joueur monté par une falaise traverse dessus, en hauteur et hors d'atteinte du corps à corps ; depuis le fond du couloir, on ne peut pas y grimper ;
  - la **muraille intérieure**, avec 3 portes, protège le labo.
- **Tours de guet** : 2 contre le mur extérieur, 5 sur les falaises du couloir, 6 à 8 contre la muraille intérieure, dont une entre chaque paire de portes. On y monte par une échelle, on profite du bonus de hauteur et on est hors d'atteinte des larves au corps à corps. Un **garde** y tire automatiquement sur les larves. Elles sont bordées d'un garde-corps en bois : sur la plate-forme, on est **à couvert** (3 crachats sur 4 sont arrêtés, pour les joueurs comme pour le garde).
- **Sacs de sable** : une rangée de murets devant chaque porte, côté extérieur, à environ 250 px : un muret part de chaque bord de la route, perpendiculaire à elle : on s'abrite derrière, face aux larves, et la route reste dégagée. Ils bloquent le passage comme les rochers. Images : `deco_sandwall` (de face) et `deco_sandwall_side` (de côté).
- **Se mettre à l'abri** : un crachat de cracheur qui frôle un obstacle bas (rocher, caisse, souche, sacs de sable, pourtour des tours de guet) est arrêté **3 fois sur 4** si quelqu'un (joueur ou soldat) se tient juste derrière. Les obus de mortier passent par-dessus. Quand vous êtes à couvert face à la larve la plus proche (les cracheurs comptent en priorité ; sans larve, face à l'est), le buff **À couvert** s'affiche.
- Le **coup de vapeur du Rempart** (clic gauche) dissipe les crachats pris dans son cône.
- **Défenses automatiques des murailles** : une **tourelle** de chaque côté de chaque porte (tire sur les larves à portée). Derrière la muraille intérieure, chaque porte a aussi un **canon anti-aérien** qui abat les obus de mortier ennemis en vol (environ 85 % de réussite, un tir par seconde) et un **mortier de défense** qui bombarde le groupe de larves le plus dense, jusqu'à loin devant la muraille. Au départ, il n'y a qu'**une tourelle par porte** ; la boutique vend une 2e tourelle à chaque porte, et **débloque** les anti-aériens et les mortiers (niveau 1 = installation, niveaux suivants = améliorations). Elles sont indestructibles et leurs dégâts augmentent avec la menace. Elles s'améliorent à la boutique. Elles ont leurs sprites (`def_turret`, `def_aa`, `def_mortar`, prompts dans `tools/assetgen.py`), retournés selon la direction de tir, avec recul et éclair au départ du coup.
- **La muraille** traverse la carte de part en part. On ne peut pas la contourner : il faut passer par l'une des 3 portes. Les portes s'ouvrent quand un joueur approche (lampe verte) et restent infranchissables pour les larves tant qu'elles ne sont pas détruites. L'Ingénieur peut les réparer, même détruites.
- **Les plateaux** sont des falaises auxquelles on accède par une rampe. En hauteur, on gagne +30 % de portée et +15 % de dégâts, et les larves de corps à corps ne peuvent pas vous atteindre. En revanche, les cracheuses et les artilleuses le peuvent.
- **Balcons du Bionolab** : deux balcons sur le mur est, accessibles par un escalier intérieur, pour tirer en hauteur sur les larves qui approchent.
- **En hauteur** (tour de guet, falaise, balcon), la caméra recule pour voir plus loin.
- **Changer de personnage** (menu **Échap**) : retour au menu, nouvelle classe, et on recommence au niveau 1. Les joueurs qui rejoignent en cours de partie commencent aussi au niveau 1.
- **Molette de la souris** : zoom.

## Boutique

Au nord du labo, le **marchand Gérard** vend des améliorations. Approche-toi de lui dans la boutique et appuie sur **E**.

Les **points de recherche** 🧪 sont **communs** à toute l'équipe. Chaque larve tuée en rapporte (plus pour les grosses), une tour détruite en rapporte 80, et la partie démarre avec 100 points. Chaque achat est annoncé à tous.

| Amélioration | Effet | Prix |
|---|---|---|
| Portes renforcées (3 niv.) | +40 % de vie pour toutes les portes, réparées à neuf | 120 / 260 / 450 |
| Recrues | Un 2e garde dans chaque tour de guet | 300 |
| Gardes vétérans (3 niv.) | +35 % de dégâts et +20 % de cadence par niveau | 150 / 300 / 500 |
| Tourelles de muraille (3 niv.) | +30 % de dégâts et +20 % de cadence par niveau | 150 / 300 / 500 |
| Tourelles supplémentaires | Une 2e tourelle automatique à chaque porte | 250 |
| Batteries anti-aériennes (4 niv.) | Niv. 1 : installe un anti-aérien derrière chaque porte intérieure (85 % de réussite). Puis précision 90 / 95 / 99 % et +20 % de cadence par niveau | 250 / 200 / 350 / 500 |
| Mortiers de défense (4 niv.) | Niv. 1 : installe un mortier derrière chaque porte intérieure. Puis +30 % de dégâts, +15 % de rayon et +15 % de cadence par niveau | 300 / 250 / 400 / 600 |
| Glu sur le chemin (3 niv.) | 2 flaques par niveau, au-delà du mur extérieur, qui ralentissent fortement les larves | 100 / 200 / 350 |
| Longue-vue (3 niv.) | +15 % de portée de vue pour toute l'équipe par niveau (la caméra recule d'autant) | 120 / 240 / 400 |
| Mercenaire (jusqu'à 6) | Un allié contrôlé par le serveur qui avance sur le chemin jusqu'à la prochaine tour ennemie encore debout, combat et revient se soigner au comptoir. Sans larve à portée, ils attaquent la tour ennemie la plus proche. Ils contournent les obstacles (rivières, balcons, murs du labo) grâce à une grille de navigation. Ils relèvent les joueurs à terre ; le Biomédic soigne les blessés (sérum, zone de soin, bulle, soin de groupe) | 500 / 700 / 900 / 1100 / 1300 / 1500 |

## Classes

Elles sont classées par type dans l'écran de sélection.

**Déblocage** : au départ, seuls le **Rempart**, le **Gunner** et le **Biomédic** sont jouables. Les autres s'ouvrent dans un **arbre de déblocage**, affiché sur l'écran de sélection à la manière de l'arbre des talents : atteindre le niveau 20 avec un personnage ouvre la case suivante. Un personnage peut en ouvrir deux, et certains en demandent plusieurs :
- Rempart → Bioréacteur ;
- Gunner → Ingénieur et Pyrotechnicien ;
- Biomédic → Cryogéniste et Pharmacologue ;
- Ingénieur → Radiologue ;
- Pharmacologue → Généticien ;
- Pyrotechnicien + Cryogéniste → Alchimiste ;
- Rempart + Gunner + Biomédic → Gérant (les trois personnages de départ au niveau 20).

On ne voit pas à l'avance quel personnage se cache derrière : une case suivante n'apparaît (masquée, « ??? ») que si l'un des personnages qui y mènent est débloqué. Elle indique ce qu'il faut (« Niveau 20 : Pyrotechnicien + ??? (1/2) »), et les flèches deviennent vertes une fois le niveau 20 atteint. Un personnage pas encore débloqué ne montre pas ce qu'il ouvre à lui seul. Seule exception : une case qui demande plusieurs personnages affiche une flèche venant de chacun, même de ceux qu'on ne connaît pas encore. On voit la flèche, pas la classe. Le Gérant est à gauche, au milieu de ses trois prérequis. Les déblocages sont mémorisés par pseudo sur le serveur (`data/progress.json`, non versionné). Les pseudos créés avant l'arbre gardent les personnages qu'ils avaient déjà.

**Évolutions (niveaux 30 à 50)** : au niveau 30, l'arbre de talents propose deux évolutions qui changent la mécanique d'un sort de base ; on peut prendre les deux. L'évolution du clic gauche se prend au bout de la branche **Puissance**, celle du clic droit au bout de la branche **Endurance** ; les points suivants la renforcent (5 rangs). Exemples : la Sulfateuse du Gunner, le Tourbillon du Rempart (blesse, repousse, détruit les projectiles), le Napalm et l'Embrasement du Pyrotechnicien. Les niveaux au-delà de 30 coûtent moins d'expérience et augmentent moins la puissance brute.

**Compétences alternatives** : les cinq classes de base ont, pour chaque emplacement 1, 2 et 3, un second sort qui se débloque à un rang d'une branche de statistiques liée au sort. On peut apprendre les deux : le dernier appris remplace l'autre sur la touche, et un clic sur la case de l'autre dans l'arbre le rééquipe. Chacun a sa propre amélioration (« + », 3 rangs), qui ne compte que pour le sort équipé.

| Classe | [1] | [2] | [3] |
|---|---|---|---|
| Gunner | Balles incendiaires (Cadence II) | Stimulant (Agilité II) | Barrage de mortier (Puissance IV) |
| Rempart | Cri de ralliement (Vitalité II) | Grappin à vapeur (Agilité II) | Fournaise (Blindage II) |
| Biomédic | Transfusion (Vitalité III) | Coup de fouet (Célérité II) | Ange gardien (Thérapie II) |
| Cryogéniste | Stalagmites (Puissance III) | Glissade (Agilité II) | Comète de glace (Hypothermie II) |
| Ingénieur | Barricade (Vitalité II) | Charge de démolition (Puissance II) | Méga-tourelle (Logistique II) |

**🛡️ Défenseur**
- **Rempart** : coups de vapeur, bouclier, provocation, charge, séisme.
- **Bioréacteur** : une jauge de pression monte quand il encaisse ou frappe. Au-delà de 70 %, il frappe plus fort ; à 100 %, il surchauffe. La **Purge** libère toute la pression en une onde dont la puissance dépend de la jauge. Il dispose aussi d'un ancrage et d'un cœur de réacteur.

**🎯 Dégâts à distance**
- **Gunner** : pipette-blaster, grenade, rafale, roulade, tir perçant.
- **Pyrotechnicien** : lance-flammes à volonté (pas de réservoir) ; le feu se propage dans l'herbe. Son clic droit lance un **cocktail Molotov** qui laisse une nappe de feu, même sur le chemin. Il a aussi des barils de fluide, une propulsion et des feux d'artifice.
- **Alchimiste** : fioles rouges, bleues ou vertes (clic droit pour changer). Deux couleurs qui se touchent réagissent : rouge + bleu = vapeur explosive, bleu + vert = gel collant, rouge + vert = nuage acide, les trois = réaction en chaîne.

**❄️ Contrôle**
- **Cryogéniste** : jet d'azote, grenade cryogénique, gel, mur de glace, blizzard.
- **Généticien** : il tire à la seringue (clic gauche). Son clic droit marque une larve pendant 8 s : elle subit +40 % de dégâts et, si elle meurt pendant ce temps (peu importe qui la tue), elle se relève dans son camp et y reste jusqu'à sa mort. 3 larves converties au maximum, +1 par rang de Reprogrammation. Il dispose aussi d'une mutation en brute, de phéromones et du clonage.

**✚ Soin**
- **Biomédic** : sérum, zone de soin, soin de groupe, bulle, défibrillateur.
- **Pharmacologue** : il tire des fléchettes de produits sur ses alliés : adrénaline, stéroïde ou anesthésiant. Deux produits donnent un cocktail, trois une overdose. Il a aussi un antidote, un nuage de dispersion et un sérum expérimental.

**🔧 Améliorations**
- **Ingénieur** : tourelles, réparation, mines, surcharge.
- **Radiologue** : jusqu'à 3 émetteurs. Amplification : plus de dégâts pour les joueurs, plus de cadence pour les gardes, les soldats et les défenses automatiques. Protection : réduit les dégâts subis par les joueurs, gardes et soldats (−25 %, jusqu'à −60 % avec le triangle ou la surcharge). Brouillage : ralentit les larves et brouille les tours. Trois émetteurs en triangle doublent l'effet à l'intérieur. Surcharge en ultime.

**👔 Commandement** (un seul joueur par partie)
- **Gérant de laboratoire** : son bureau est une aile accolée au mur ouest du labo, on y entre depuis l'intérieur. **E** près du fauteuil pour s'asseoir ou se lever ; assis, il passe en **vue RTS**, dézoomée au maximum, avec la vision autour des soldats et de toutes les installations : labo, boutique, murailles, portes, tours de guet.
  - Clic gauche ou cadre de sélection pour choisir des soldats. **Espace** les sélectionne tous.
  - Clic droit : **déplacement prioritaire**. Les soldats vont d'abord au point demandé ; en route, ils tirent sur ce qui est déjà à portée, sans poursuivre ni s'arrêter. Une fois arrivés, ils combattent normalement. **Maj** + clic droit : attaque-déplacement (ils poursuivent les larves rencontrées et s'arrêtent pour tirer). Clic droit sans sélection : point de ralliement.
  - Les talents de statistique du Gérant (**Vitalité, Puissance, Agilité, Cadence**) renforcent **tous ses soldats**, quel que soit leur type, au lieu du Gérant lui-même : +12 % de PV, +8 % de dégâts et de soins, +5 % de vitesse, +10 % de cadence par rang. Les soldats déjà sur le terrain sont mis à jour à l'achat.
  - **Soins et bonus des autres joueurs sur les soldats** : les soldats du Gérant et les gardes en profitent comme les joueurs. Sont concernés :
    - les soins de zone : soin de groupe, défibrillateur, zones de soin, flaques consommées de l'Alchimiste ;
    - les tirs de soin du Biomédic qui les traversent ;
    - la Transfusion et la Bulle du Biomédic, qui visent le soldat le plus proche du curseur ;
    - le Cri de ralliement du Rempart (bouclier) ;
    - les produits du Pharmacologue (fléchettes et nuages) : adrénaline +35 % de vitesse, stéroïdes +40 % de dégâts, anesthésiant −50 % de dégâts subis, sérum (les trois), antidote (soin).
  - **Affichage** : une bulle bleue autour du soldat signale un bouclier, et de petites pastilles au-dessus de lui signalent les produits.
  - **Infirmiers** : ils soignent désormais les joueurs autant que les soldats (avant : 60 %).
  - **Vision en hauteur** : un soldat ou un garde en hauteur (tour de guet, falaise) voit plus loin (620 px au lieu de 420) et par-dessus les murs. Comme la vision est partagée, le Gérant et l'équipe en profitent, y compris en vue stratégique.
  - **T** : tenir la position. **H** : recentrer sur la base. Touches de déplacement ou bords de l'écran : caméra.
  - **Groupes** : **Ctrl + chiffre** mémorise la sélection dans un groupe, le **chiffre** seul le resélectionne, deux appuis rapides centrent la caméra dessus.
  - **Maj + 1-5** produisent des soldats contre des points de recherche 🧪 : Laborantin (simple chercheur au petit pistolet, toujours disponible), Défenseur du labo, Garde blindé, Cryo-soldat, Infirmier de terrain.
  - **Centre d'armement** : bouton de la vue RTS. Il se construit à un emplacement fixe entre les deux murailles, relié au chemin (100 🧪, 20 s). Construit, il débloque les **Défenseurs du labo** ; modernisé (240 🧪, 30 s), il change d'aspect, débloque les **Gardes blindés** et renforce ces deux soldats de 15 %. Ils sortent alors directement du centre.
  - Le Cryo-soldat et l'Infirmier se débloquent dans les talents ; le premier talent, **Intendance**, rend soldats et centre 15 % moins chers et plus rapides à produire.
  - Effectif limité à 6 soldats, +2 par rang du talent « Effectifs ». D'autres talents renforcent chaque type.
  - Les **gardes des tours de guet** ne sont pas sous son commandement : ils restent à leur poste et tirent seuls. En échange, ils sont plus forts (dégâts x2, cadence de tir x3). À leur poste, ils sont hors d'atteinte des larves de corps à corps, mais les tirs et les zones peuvent les blesser. Un garde tué réapparaît à son poste après 90 s.
  - **Expérience** : il gagne l'expérience des ennemis tués près de n'importe lequel de ses soldats ou gardes, comme s'il était sur place, ainsi que celle de tous les ennemis tués par ses soldats, où qu'ils soient.
  - Les soldats sont contrôlés uniquement par lui : il ne peut pas donner d'ordres aux joueurs.

## Assets

`python tools/assetgen.py` génère ce qui manque : les images avec Gemini (fond magenta détouré automatiquement) et les sons avec ElevenLabs. Les clés sont lues dans `.env`.
Options : `--only-img`, `--only-sfx`, `--force nom1 nom2`.
Tant qu'il n'y a pas de fichier son, le jeu utilise des sons synthétisés.

## Admin et cheats

Le premier joueur qui rejoint depuis le PC du serveur (`localhost` ou une adresse de cette machine) est **admin**. Son menu Échap a un bouton **Cheats** :
expérience infinie (niveau 50 et tous les points de talent ; le passage du niveau 20 débloque le personnage suivant comme en jeu), tout débloquer (tous les personnages pour son pseudo), argent infini, invincibilité, inciblable (les ennemis l'ignorent), sans brouillard de guerre, vol (traverse murs et obstacles), niveau de menace (−5 / −1 / +1 / +5) et vitesse de déplacement x1 à x5.
Si l'admin quitte la partie, le prochain joueur local à rejoindre le devient.

**Joueurs connus** : sur l'écran de sélection des personnages, un navigateur ouvert depuis le PC du serveur affiche le bouton **🛠️ Joueurs connus (admin)**. Il liste tous les pseudos mémorisés (chaque pseudo qui rejoint une partie est enregistré), du plus récent au plus ancien, avec leurs personnages. On coche ou décoche chaque personnage pour l'accorder ou le retirer : le choix de l'admin passe avant l'arbre de déblocage. Un petit « 20 » marque les personnages montés au niveau 20. **Réinitialiser** supprime la progression du pseudo (personnages débloqués, niveaux 20). Le pseudo n'est pas interdit : il repart simplement de zéro.

## Tests et debug

- `python server.py 8080 --debug` active les commandes de test, via l'URL :
  `http://localhost:8080/?auto=Moi&cls=gunner&start=1&dbg={"tp":[9000,1200],"lvl":10,"threat":8}`
- `&dbg={"def":n}` place près de la défense automatique n, `{"elob":n}` fait tomber n obus ennemis autour de soi (test de l'anti-aérien), `{"revive":1}` relève (invincibilité de 5 s), `{"sbag":n}` place près du muret de sacs de sable n, `{"emit":m}` (Radiologue) pose 3 émetteurs en triangle autour de soi en mode m (0 amplification, 1 protection, 2 brouillage).
- `&esc=1` ouvre le menu Échap (et les cheats) au démarrage, `&tal=1` l'arbre de talents.
- `dbg={"river":0,"end":"src"}` (ou `"hole"`) téléporte près de la source ou du gouffre d'une rivière (serveur lancé avec `--debug`).
- `dbg={"armory":1}` place devant le centre d'armement et impose son niveau (0 à 2 ; -1 sans le changer).
- `BD_PROGRESS=chemin.json python server.py 8090` utilise un autre fichier de progression (tests sans toucher aux vrais déblocages).
- Autres clés de `dbg` : `"plateau":2` (téléporte sur un plateau), `"gate":0` (près d'une porte), `"tower":3` (près d'une tour), `"towers":1` (détruit toutes les tours).
- `python tools/bots.py 3 localhost:8080 --start` connecte 3 bots qui avancent vers la mer et combattent.
- `dbg={"front":1,"nofog":1}` place au milieu des larves, brouillard coupé (utilisé par le banc d'essai).

## Banc d'essai et performances

- `python tools/bench.py` mesure le serveur en une minute environ, sans réseau ni navigateur. Le scénario a une graine fixe : 4 joueurs, 6 mercenaires, menace 20, 60 s pour remplir la carte, puis 30 s mesurées. Il relève le temps de pas (moyen, 95e centile, max), le nombre de larves, la taille d'un instantané en JSON et ce qu'il pèse compressé.
- `--render` ajoute le rendu : le script lance un serveur sur le port 8091 et Edge ou Chrome sans fenêtre, puis mesure 60 images au milieu des larves.
- `--save` enregistre les résultats comme référence (`tools/bench_ref.json`). Sans `--save`, les résultats sont comparés à la référence ; une mesure plus de 15 % moins bonne est signalée et le script sort avec le code 1. À lancer avant chaque commit.
- **Grille spatiale partagée** (serveur) : les larves sont rangées une seule fois par pas dans une grille de cases de 100 px. Projectiles, défenses, tourelles, mercenaires, soldats, mines et couverture y cherchent leurs cibles au lieu de parcourir toutes les larves.
- **Larves lointaines** : une larve sans joueur à moins de 1 500 px, ni soldat ou tourelle à moins de 700 px, n'est mise à jour qu'une image sur deux, avec un pas double. Elle avance à la même vitesse ; le serveur passe de 6,2 à 4,2 ms par pas avec 400 larves.
- **Instantanés différentiels** : pour chaque connexion, le serveur garde les larves qu'elle connaît. Entre deux instantanés complets (toutes les 2 s, et à chaque nouvelle partie), il n'envoie que :
  - les larves nouvelles ou modifiées (`ld`) ;
  - les simples déplacements de plus de 2 px, sous forme d'identifiant et de décalage (`lv`) ;
  - les identifiants des larves disparues de la vue (`lr`).
  Le client reconstitue la liste complète. Avec 400 larves, un instantané passe de 13 à 7 Ko en JSON, et à 1,8 Ko sur le réseau une fois compressé.
- **Compression réseau** : le serveur négocie `permessage-deflate` avec le navigateur. Le compresseur de chaque connexion garde son dictionnaire d'un message à l'autre, donc un instantané proche du précédent ne coûte presque rien : environ 3,7 Ko au lieu de 13 Ko avec 400 larves. `--no-deflate` désactive la compression.
- **Recherche de chemin** : une grille de navigation (cases de 30 px) sert à tout le monde.
  - **Soldats, gardes et mercenaires** : ils vont tout droit si la voie est libre, sinon ils suivent un chemin A* (rivières, falaises, bâtiments, défenses).
  - **Défenses achetées** : elles sont ajoutées à la grille dès leur installation.
  - **Larves qui poursuivent une cible cachée derrière un obstacle** : elles suivent un champ de flux, calculé une fois par cible et partagé par toutes les larves qui la poursuivent.
  - **Route des larves** : chaque larve a sa propre voie dans la largeur libre de la route (70 px de part et d'autre, 180 px près de la mer, où sortent les larves de la Reine). Elle passe au point suivant dès qu'elle l'a dépassé, ce qui évite les embouteillages autour d'un même point.
- **Garde-corps des tours de guet** : ils sont peints une fois dans deux petites toiles par tour (moitié arrière, moitié avant), au lieu de dizaines de petites boîtes redessinées à chaque image.
