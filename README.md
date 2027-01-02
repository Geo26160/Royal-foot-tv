# Royal Foot TV

**Suivez votre club préféré dans Home Assistant.**  
Prochain match, résultats, classement, buteurs, compositions, statistiques et probabilités de victoire — avec des cartes prêtes à l’emploi pour vos tableaux de bord.

<p align="center">
  <img src="docs/images/hero.jpg" alt="Royal Foot TV – Stade de nuit" width="800">
</p>

**Version 2.0.8**

---

## Aperçu des cartes

Exemples avec la **Ligue 1** et **Lyon** comme équipe favorite.

### Classement & prochain match

| Classement | Prochain match |
|:----------:|:--------------:|
| <img src="docs/images/classement.jpg" width="320"> | <img src="docs/images/prochain-match.jpg" width="320"> |
| Points, victoires, nuls, défaites et différence de buts.<br>Votre équipe est mise en évidence. | Heure, chaîne TV, stade, compte à rebours et probabilité de victoire. |

### Journée & résultats

| Journée | Match terminé |
|:-------:|:-------------:|
| <img src="docs/images/journee.jpg" width="320"> | <img src="docs/images/dernier-match.jpg" width="320"> |
| Tous les matchs d’une journée.<br>Les flèches permettent de parcourir la saison. | Score final et buteurs avec la minute de chaque but. |

### Meilleurs buteurs & passeurs

| Buteurs | Passeurs |
|:-------:|:--------:|
| <img src="docs/images/buteurs.jpg" width="320"> | <img src="docs/images/passeurs.jpg" width="320"> |
| Les 10 meilleurs buteurs de la compétition. | Les 10 meilleurs passeurs décisifs. |

### Détail d’un match

| Forme | Compositions | Remplaçants |
|:-----:|:------------:|:-----------:|
| <img src="docs/images/forme.jpg" width="240"> | <img src="docs/images/compositions.jpg" width="240"> | <img src="docs/images/banc.jpg" width="240"> |
| Les 5 derniers matchs de chaque équipe (V, N, D). | Le onze de départ sur le terrain, avec buts, cartons et remplacements. | Le banc de chaque équipe et les joueurs entrés en jeu. |

| Statistiques clés | Attaque | Défense |
|:-----------------:|:-------:|:-------:|
| <img src="docs/images/stats-cles.jpg" width="240"> | <img src="docs/images/stats-attaque.jpg" width="240"> | <img src="docs/images/stats-defense.jpg" width="240"> |
| Tirs, possession, passes, fautes, cartons et corners. | Tirs contrés et centres. | Arrêts, tacles, interceptions et dégagements. |

D’autres cartes sont disponibles : **Forme**, **Statistiques du match** et **Mes équipes** (toutes vos équipes favorites réunies).

---

## Installation

### En un clic

[![Ouvrir Royal Foot TV dans Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Geo26160&repository=Royal-foot-tv&category=integration)

Touchez le bouton, acceptez l'ajout du dépôt, installez **Royal Foot TV**, puis redémarrez Home Assistant.

### Home Assistant 2026.11 et plus (Marketplace)

1. Ouvrez **Paramètres → Marketplace**, puis **Add from link**.
2. Collez `https://github.com/Geo26160/Royal-foot-tv` et validez. Une connexion à votre compte GitHub est demandée.
3. Ouvrez **Royal Foot TV**, installez-la, puis redémarrez Home Assistant.

### Avant 2026.11 (HACS)

1. Ouvrez **HACS**, puis le menu **⋮** → **Dépôts personnalisés**.
2. Collez `https://github.com/Geo26160/Royal-foot-tv` et choisissez la catégorie **Intégration**.
3. Recherchez **Royal Foot TV**, téléchargez-la, puis redémarrez Home Assistant.

### À la main

Copiez le dossier `custom_components/royal_foot_tv` dans le dossier `config/custom_components` de Home Assistant, puis redémarrez.

---

## Première configuration

1. Allez dans **Paramètres → Appareils et services → Ajouter une intégration**.
2. Cherchez **Royal Foot TV**, puis choisissez **Ajouter une compétition**.
3. Sélectionnez la compétition, ajoutez vos clés si vous en avez (voir ci-dessous) et laissez les chaînes TV activées ou désactivez-les.
4. Choisissez votre équipe favorite, ou **Ignorer** pour suivre seulement la compétition.

Recommencez pour chaque compétition à suivre.

---

## Ajouter les cartes

Sur votre tableau de bord : **Modifier → Ajouter une carte**, cherchez **Royal Foot TV**, puis choisissez la carte et le capteur de votre compétition.  
Si les cartes n’apparaissent pas, rechargez la page ou videz le cache de l’application.

---

## Compétitions et clés gratuites

| Compétition | Sans clé | Clé nécessaire |
|---|:---:|---|
| Ligue 1, Premier League, LaLiga, Bundesliga, Serie A, Liga Portugal, 2. Bundesliga, 3. Liga | oui | aucune |
| Champions League | non | football-data.org ou Highlightly |
| Ligue 2, Coupe de France, Europa League, Conference League, Jupiler Pro League | non | Highlightly |

- [football-data.org](https://www.football-data.org) : scores différés et buteurs de la saison.
- [Highlightly](https://highlightly.net) (100 requêtes par jour) : direct, compositions, statistiques et buteurs des matchs.

Chacun utilise sa propre clé. Sans clé, les résultats peuvent avoir plusieurs semaines de retard. La couverture varie selon la compétition, et les classements des buteurs peuvent se remplir sur plusieurs jours.

---

## Personnaliser

Dans **Paramètres → Appareils et services → Royal Foot TV → Configurer**, vous pouvez :

- recevoir un rappel avant le match et des notifications (coup d’envoi, buts, fin du match) ;
- faire réagir vos lampes aux couleurs de votre équipe ;
- corriger un horaire ou un stade erroné.

### Écussons des clubs

Aucun logo n’est fourni : les cartes affichent les initiales. Pour ajouter vos propres images, dont vous devez avoir le droit d’usage :

1. Nommez chaque fichier comme le club (`lyon.png`, `saint-etienne.svg`), et regroupez-les dans un zip s’il y en a plusieurs.
2. Ajoutez l’intégration Royal Foot TV en choisissant **Gestion générale**.
3. Ouvrez **Configurer → Gérer les écussons** et choisissez le fichier.

---

## Sources et crédits

**Royal Foot TV** a été créé par [Geo26160](https://github.com/Geo26160).

Il s’appuie sur les excellentes bases de [ligue_foot](https://github.com/skyrotter/ligue_foot) (skyrotter) et de [hass-footao](https://github.com/developpeurbox/hass-footao) (DomoBox), et les étend largement : multi-compétitions, cartes riches, compositions, statistiques détaillées, notifications, réactions lumineuses, gestion des écussons, etc.

**Sources de données :**
- [openfootball](https://github.com/openfootball/football.json) (CC0)
- Football data provided by the Football-Data.org API
- [OpenLigaDB](https://www.openligadb.de), sous licence [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) : calendrier, scores et buteurs de la 2. Bundesliga et de la 3. Liga, buteurs en complément pour l’Europa League et la Conference League
- TheSportsDB, [Wikidata](https://www.wikidata.org/) (CC0)
- Wikipédia (texte sous licence [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.fr))
- Portraits des joueurs : Wikimedia Commons, avec leurs auteurs et licences
- Chaînes TV : [footao.tv](https://www.footao.tv), utilisé avec son autorisation. Activé par défaut, et désactivable à l’ajout d’une compétition.

Le classement est calculé à partir des résultats : les retraits de points et départages officiels ne sont pas pris en compte.

Développé avec l’aide de Claude (Anthropic).

---

## Licence

MIT, voir [LICENSE](LICENSE).  
La licence ne couvre que le code.
