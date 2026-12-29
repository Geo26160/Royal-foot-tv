# Royal Foot TV 2.0 (0.1.0, phase de test)

Intégration Home Assistant : calendrier, résultats, classement et forme.

## Mise à jour depuis une ancienne version
Supprime d'abord le dossier `custom_components/royal_foot_tv_2`, copie le nouveau, puis redémarre Home Assistant.

## Sources
- [openfootball](https://github.com/openfootball/football.json) (domaine public, CC0), sans clé. Peut avoir plusieurs semaines de retard.
- [football-data.org](https://www.football-data.org) en option, avec **ta propre clé** gratuite (scores différés).
  Football data provided by the Football-Data.org API.

| Compétition | openfootball | football-data.org |
|---|---|---|
| Ligue 1, Premier League, LaLiga, Bundesliga, Serie A, Liga Portugal | oui | oui |
| Champions League | non | oui |
| Ligue 2, Coupe de France, Europa League, Conference League, Jupiler Pro | non | non |

Le classement est calculé à partir des résultats (3 points, différence de buts, buts marqués) :
les retraits de points et départages officiels ne sont pas pris en compte.

Les chaînes TV (footao.tv) sont désactivées par défaut : vérifie les conditions du site avant de les activer.

## Highlightly
Avec ta clé gratuite (100 requêtes/jour) : Ligue 2, Coupe de France, Europa League, Conference League et
Jupiler Pro (selon couverture), direct de l'équipe suivie et du match sélectionné, buteurs du match,
compositions, statistiques et tendance. Action `royal_foot_tv_2.diagnostic` pour vérifier la couverture.
Buteurs et passeurs de la saison : football-data.org (passeurs limités aux joueurs qui ont marqué).
Buteurs d'Europa League et de Conference League : OpenLigaDB (https://www.openligadb.de), licence ODbL.

## Écussons des clubs
**Aucun logo de club n'est fourni ni téléchargé.** Par défaut, les cartes affichent les initiales.

Pour afficher de vrais écussons chez toi :
1. Télécharge des images (png, svg, webp, jpg) depuis la source de ton choix, et vérifie ses conditions d'utilisation.
2. Nomme chaque fichier comme le club (`lyon.png`, `saint-etienne.svg`). Plusieurs images : regroupe-les dans un zip (sur iPhone : app Fichiers, sélectionner, « Compresser »).
3. Dans Home Assistant : Paramètres → Appareils et services → Royal Foot TV 2 → Gestion générale → Configurer → Gérer les écussons.
4. Choisis le fichier. Pour une image seule, indique le nom du club.

Les images restent dans `/config/www/royal_foot_tv_2/logos/`. Dans l'éditeur de chaque carte, « Écussons » bascule entre images et initiales.

## Portraits des joueurs
Images libres de Wikimedia Commons, chargées à l'exécution avec leurs crédits.

## Horaire ou stade faux
Gestion générale → Configurer → Corriger un horaire ou un stade.

Coupe de France : horaires complétés par footao (si activé, matchs télévisés) puis TheSportsDB ; stade par TheSportsDB.

## Sources des dates, heures et lieux

- Wikipédia (texte sous licence [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.fr)) : [Coupe de France](https://fr.wikipedia.org/wiki/Coupe_de_France_de_football_2026-2027).
- [Wikidata](https://www.wikidata.org/) (CC0) : stade habituel des clubs.

## Origine et crédits
Royal Foot TV est issu de [ligue_foot](https://github.com/skyrotter/ligue_foot) (skyrotter) et de
[hass-footao](https://github.com/developpeurbox/hass-footao) (DomoBox).
Créé par [Geo26160](https://github.com/Geo26160), développé avec l'aide de Claude (Anthropic).

## Licence
MIT, voir [LICENSE](LICENSE). La licence ne couvre que le code.
