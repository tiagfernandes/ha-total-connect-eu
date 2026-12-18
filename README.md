# Total Connect 2.0E (Resideo Europe) pour Home Assistant

Intégration **non officielle** pour les centrales Resideo / Honeywell pilotées par le portail
`tc20e.total-connect.eu` (ex. Sucre Box / Total Connect Box). Elle reproduit les appels du portail web.

## Fonctions
- Alarme : désarmé / armé total / armé partiel (le portail ne demande pas de code pour désarmer)
- Température des détecteurs (relue toutes les 15 min)
- Dernier événement du journal
- Déconnexion propre du portail lors de l'arrêt de Home Assistant
- En cas de refus d'authentification, jusqu'à 3 essais espacés de 5 min, sans retarder le démarrage de Home Assistant

## Matériel testé
L'intégration a été testée avec une alarme **Le Sucre** fournie par **Nexhome** et connectée au portail Total Connect EU. Les essais ont confirmé la lecture de l'état de l'alarme, son armement depuis Home Assistant et la récupération de la température du détecteur infrarouge. Cette mention décrit uniquement le matériel utilisé pour les essais et n'implique pas de partenariat ou de prise en charge officielle par Nexhome.

Voir la [page de confidentialité HSG-Domonial](https://tc20e.total-connect.eu/applicationservice/domoweb/resource/HSG-Domonial/privacy).

## Installation via le Marketplace
Cliquez sur le bouton pour ouvrir directement le dépôt GitHub dans le Marketplace de Home Assistant, puis ajoutez et installez l'intégration :

[![Ouvrir le dépôt dans le Marketplace Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=tiagfernandes&repository=ha-total-connect-eu&category=integration)

Redémarrez Home Assistant après l'installation.

Après le redémarrage, cliquez sur ce bouton pour ajouter l'intégration « Total Connect 2.0E » :

[![Ajouter l'intégration à Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start?domain=total_connect_eu)

## Avertissements
API non documentée : un changement du portail peut casser l'intégration. Utilisation à vos risques ;
vérifiez les conditions d'utilisation du service. Ne publiez jamais vos identifiants.

## Licence
Ce projet est distribué sous licence MIT. Voir le fichier [LICENSE](./LICENSE).

## Développement
Ouvrir le dossier dans VS Code > « Reopen in Container », puis exécuter `scripts/develop`
et ouvrir http://localhost:8123.
