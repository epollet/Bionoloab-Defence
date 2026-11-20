# Bionolabs Defense — idées de gameplay

Objectif : un jeu **100 % coopératif**, **incrémental** (on sent sa progression, dans la partie et d'une partie à l'autre) et **exploratoire** (la carte cache des choses qui valent le détour).

Ce document part de ce qui existe déjà : 12 classes, Gérant en vue stratégique, mercenaires, crêtes gardées par des tours, biomes, rivières, menace, boutique, talents, Reine Larve. Chaque idée indique son pilier, ce qu'elle apporte et un ordre de grandeur d'effort (S = quelques heures, M = une journée, L = plusieurs jours).

---

## 1. Les trois piliers en une phrase

| Pilier | Ce que le joueur doit ressentir | Ce qui manque aujourd'hui |
|---|---|---|
| Coopératif | « Sans les autres, je n'y arrive pas, et c'est grâce à nous qu'on a réussi. » | Les classes coexistent plus qu'elles ne se combinent ; le tableau de fin compare les joueurs entre eux. |
| Incrémental | « Chaque minute, et chaque partie, je débloque quelque chose. » | Tout repart de zéro à chaque partie ; la montée en puissance s'arrête au niveau 30. |
| Exploratoire | « Je me demande ce qu'il y a derrière cette crête. » | La carte est surtout un couloir : hors du chemin, il n'y a rien à trouver. |

---

## 2. Coopératif

### 2.1 Réactions entre classes (M)
Étendre les réactions de l'Alchimiste à toute l'équipe : un effet posé par une classe est « déclenché » par une autre.

- **Gel + coup lourd** : une larve gelée par le Cryogéniste et frappée par l'Autoclave ou le Bioréacteur **éclate** (dégâts de zone).
- **Feu + fiole bleue** : le Pyrotechnicien enflamme, une flaque bleue transforme le feu en **nuage de vapeur** qui aveugle les larves.
- **Marqueur du Généticien + émetteur du Radiologue** : la larve marquée devient un relais, l'émetteur s'applique autour d'elle.
- **Fléchette d'adrénaline + tourelle de l'Ingénieur** : la tourelle tire deux fois plus vite pendant 5 s.

Chaque réaction affiche le nom des deux joueurs (« Réaction : Léa × Marc »), ce qui valorise le jeu à deux.

### 2.2 Actions à plusieurs mains (M)
Des interactions qui demandent **2 joueurs ou plus en même temps** :

- **Vannes** sur les rivières : deux joueurs tournent une vanne en même temps pour ouvrir un barrage, ce qui assèche un passage ou noie un nid de larves en aval.
- **Échantillon lourd** : un caisson trouvé en exploration se porte à deux. Il ralentit les porteurs ; les autres doivent les escorter jusqu'au labo.
- **Portes de bunker** : il faut tenir deux leviers éloignés en même temps.

### 2.3 Cordée et proximité (S)
Petit bonus passif quand les joueurs restent proches (+5 % de dégâts et de soins par allié à moins de 400 u., plafonné). Cela encourage à avancer en groupe sans l'imposer.

### 2.4 Tout est partagé (S)
- XP et crédits **partagés** : chaque kill rapporte à tous ceux qui sont dans la zone, pas seulement au tueur.
- Le tableau de fin remplace « meilleur tueur » par des **stats d'équipe** (larves repoussées, tours abattues, alliés relevés, échantillons ramenés) et des **titres** positifs pour chacun (« Le Bouclier », « L'Ange gardien », « L'Éclaireur »).

### 2.5 Rôle du Gérant plus central (M)
- Le Gérant voit les **besoins de l'équipe** sur sa carte (joueur bas en vie, porte attaquée) et peut envoyer d'un clic un **colis de soin** ou un **drone de munitions**.
- Les joueurs peuvent **demander de l'aide** (touche de ping « besoin de renfort ») qui s'affiche chez le Gérant.

### 2.6 Difficulté qui s'adapte au groupe (S)
La menace, la vie des tours et le nombre de larves dépendent déjà un peu du nombre de joueurs. Il faudrait aussi tenir compte des **joueurs à terre** : la pression baisse quand l'équipe est en difficulté, pour éviter l'effondrement en chaîne.

---

## 3. Incrémental

### 3.1 Recherche permanente du labo (L) — *la plus structurante*
Une **monnaie persistante** (« Données de recherche ») gagnée à chaque partie, victoire ou défaite, selon la progression : tours abattues, échantillons ramenés, découvertes.

Elle alimente un **arbre de recherche du labo**, sauvegardé côté serveur dans un fichier JSON :

- Départ avec une porte plus solide, une tourelle de base, 1 mercenaire offert.
- Déblocage de **nouvelles classes** : on commence avec 4 classes, les autres se débloquent par la recherche. Cela donne un objectif clair aux premières parties.
- Nouvelles améliorations de boutique, nouveaux types de soldats pour le Gérant.
- Des « recettes » du chef Olivier (soupes à effets : régénération, vitesse, résistance au froid…).

### 3.2 Générations (prestige) (M)
Une victoire débloque la **Génération suivante** (F1, F2, F3… comme les lignées de poissons) : larves plus fortes, **mutateurs** tirés au sort (« les larves régénèrent », « brouillard épais », « rivières en crue »), et plus de données de recherche gagnées. On peut toujours rejouer une génération inférieure.

### 3.3 Le labo grandit pendant la partie (M)
Des **modules** à construire au labo avec les crédits :

- **Incubateur** : produit des crédits passivement.
- **Station de soin** : soigne plus vite.
- **Radar** : révèle les larves sur la minicarte dans un rayon.
- **Atelier** : réduit le coût des améliorations.

Chaque module a 3 niveaux et se voit physiquement dans le labo.

### 3.4 Avant-postes sur le terrain conquis (M)
Quand les deux tours d'une crête tombent, la brèche devient un **avant-poste** à construire (coût en crédits) :

- point de réapparition ;
- petite zone de soin ;
- un garde.

La progression devient visible sur la carte et le front avance vraiment. Le système `front_idx` qui empêche déjà les larves d'apparaître dans la zone conquise s'y prête bien.

### 3.5 Au-delà du niveau 30 (S)
Après le niveau 30, chaque niveau donne un **point de maîtrise** : petits bonus infinis (+1 % de dégâts, de soins, de vitesse), pour que la barre d'XP garde un sens en fin de partie.

---

## 4. Exploratoire

### 4.1 Carte inconnue au départ (S)
La minicarte n'affiche que ce que l'équipe **a déjà vu**. Les biomes, les rivières et les points d'intérêt se révèlent au fur et à mesure. Le brouillard de guerre existe déjà ; il suffit de mémoriser les cellules visitées.

### 4.2 Points d'intérêt hors du chemin (M/L)
Placés à l'écart du chemin, souvent derrière une crête ou au bout d'une rivière :

- **Labos abandonnés** : petits bâtiments à fouiller (coffres, notes de chercheurs, plans de modules).
- **Nids de larves** : générateurs de larves destructibles. Les détruire réduit la pression sur un chemin, mais ils sont bien défendus.
- **Chercheurs perdus** : un PNJ à escorter jusqu'au labo, qui débloque ensuite un service (marchand, entraîneur, ingénieur).
- **Grottes** sous les crêtes : raccourcis secrets qui permettent de prendre une tour à revers.
- **Sanctuaires de biome** : un buff temporaire propre au biome (forêt = camouflage, dunes = vitesse, marais = régénération).

### 4.3 Biomes qui changent la façon de jouer (M)

| Biome | Mécanique |
|---|---|
| Prairie | neutre, le tutoriel |
| Forêt | les arbres cachent : les larves ne voient pas les joueurs immobiles sous le feuillage |
| Marais | eau peu profonde qui ralentit ; nénuphars sur lesquels on peut marcher |
| Rocailles | hauteurs naturelles (bonus de portée comme les plateaux) |
| Lande | vent qui dévie les projectiles lobés |
| Dunes | tempêtes de sable qui réduisent la vision |

### 4.4 Rivières utiles (M)
- **Radeaux** : on peut descendre une rivière en radeau à plusieurs (raccourci rapide, mais exposé).
- **Pêche d'échantillons** dans les étangs : objets rares pour la recherche.
- **Crue** (mutateur ou événement) : les ponts deviennent les seuls passages et changent la stratégie.

### 4.5 Événements dynamiques (M)
De temps en temps, un **événement** annoncé sur la carte :

- une pluie de météorites qui laisse des cristaux à récolter ;
- une larve dorée qui fuit (la poursuivre rapporte gros) ;
- une marée haute qui fait avancer la mer ;
- un convoi de ravitaillement à défendre.

Cela crée des raisons de quitter le chemin et de se séparer temporairement, puis de se regrouper.

### 4.6 Bestiaire et carnet de laboratoire (S/M)
Un **codex** qui se remplit en tuant ou en observant chaque type de larve et de mutant (thème zebrafish : stades dpf, mutations).

Compléter une entrée donne un petit bonus permanent contre ce type (+5 % de dégâts) et des données de recherche. Cela récompense la curiosité et met en valeur le thème scientifique de Bionomous.

---

## 5. Feuille de route proposée

Ordre conseillé : d'abord ce qui renforce les trois piliers pour un coût faible, puis le gros chantier de la méta-progression.

| Étape | Contenu | Effort | Pilier |
|---|---|---|---|
| 1 | XP et crédits partagés, stats d'équipe et titres en fin de partie (2.4) | S | Coop |
| 2 | Minicarte révélée au fur et à mesure (4.1) | S | Exploration |
| 3 | Réactions entre classes : 3 ou 4 combos pour commencer (2.1) | M | Coop |
| 4 | Avant-postes sur les crêtes conquises (3.4) | M | Incrémental |
| 5 | Points d'intérêt : labos abandonnés et nids de larves (4.2) | M/L | Exploration |
| 6 | Recherche permanente du labo + déblocage des classes (3.1) | L | Incrémental |
| 7 | Générations et mutateurs (3.2) | M | Incrémental |
| 8 | Événements dynamiques, mécaniques de biome, radeaux (4.3–4.5) | M chacun | Exploration |

---

## 6. Questions ouvertes

- **Durée cible d'une partie** : aujourd'hui une partie peut durer longtemps. Avec la méta-progression, des parties de 30 à 45 minutes seraient plus faciles à enchaîner. Quelle durée vise-t-on ?
- **Sauvegarde** : la progression permanente est-elle par joueur (pseudo) ou par équipe (le labo de Bionomous) ? La seconde option est plus coopérative et plus simple à gérer en LAN.
- **Défaite** : faut-il qu'une défaite rapporte quand même assez de données de recherche pour que personne ne reparte frustré ? (Recommandé : oui, environ 50 % d'une victoire.)
- **Classes verrouillées** : pour un événement d'anniversaire où certains ne joueront qu'une partie, garder toutes les classes disponibles et réserver le déblocage au mode « campagne » ?
