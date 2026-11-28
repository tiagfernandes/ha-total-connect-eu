# Instructions pour Copilot

## Commandes

- `scripts/setup` installe les dépendances du conteneur de développement. Le devcontainer l'exécute automatiquement après sa création.
- `scripts/develop` démarre Home Assistant avec la configuration locale sur `http://localhost:8123` (compte à créer au premier lancement).
- `python scripts/diagnose_portal.py` teste depuis le terminal la séquence HTTP du portail jusqu'à la lecture non destructive du statut. Au premier lancement, le mot de passe est demandé sans affichage et les identifiants sont enregistrés dans `config/portal_credentials.json` avec les permissions `0600`; les lancements suivants réutilisent ce fichier. `config/*` est ignoré par Git. Le script ne journalise pas les identifiants, valeurs de cookies ni le corps complet des réponses.
- `ruff check custom_components/total_connect_eu` lance Ruff sur l'intégration. Ruff est déclaré dans `requirements.txt`.
- La CI GitHub exécute `hassfest` et la validation HACS sur les pushes et pull requests. Il n'y a pas de suite de tests automatisés ni de commande pour lancer un test isolé dans ce dépôt.

## Architecture

- `custom_components/total_connect_eu/` est l'intégration Home Assistant. `config_flow.py` valide les identifiants du portail et stocke aussi le code de désarmement local à Home Assistant.
- `__init__.py` crée une session aiohttp dédiée (cookie `JSESSIONID`), le client `TC20EClient` et le coordinateur partagé, puis charge les plateformes alarme et capteurs.
- `api.py` encapsule les appels non officiels à `tc20e.total-connect.eu`, la connexion HTTP Basic, les commandes, les températures et le journal. `const.py` centralise les chemins, codes d'état et intervalles.
- `coordinator.py` lit l'état de l'alarme chaque minute, le journal à chaque cycle et les températures toutes les 15 minutes. Une erreur de température ou de journal ne rend pas l'état de l'alarme indisponible; une erreur d'authentification déclenche la réauthentification Home Assistant.
- `alarm_control_panel.py` expose désarmé/armé total/armé partiel (codes portail 100/101/102). Le code de désarmement est vérifié côté Home Assistant; le portail ne l'exige pas.
- `sensor.py` expose le dernier événement et un capteur par détecteur connu au démarrage. Les détecteurs ajoutés ensuite nécessitent actuellement un rechargement de l'intégration. Les appareils détecteurs sont rattachés à l'appareil de la centrale.

## Conventions propres au dépôt

- Garder les échanges réseau asynchrones via le `TC20EClient` partagé et l'état périodique via `TC20ECoordinator`; les entités doivent consommer ses données plutôt que faire leurs propres requêtes.
- Le protocole du portail est non documenté. Préserver les détails observés et centralisés (codes `errorCode`, corps des commandes, reconnexion et cookie); le journal doit être trié par `logTime`, pas par `logId`.
- Pour ajouter ou modifier du texte d'interface, maintenir `strings.json` et les traductions correspondantes dans `translations/en.json` et `translations/fr.json`.
- Le dossier `config/` contient les données runtime locales de Home Assistant et peut contenir des identifiants. Ne pas y copier de secrets dans le dépôt, ni inclure cookies ou captures non masquées dans les changements.
- L'intégration et son API cloud sont non officielles; évitez de présenter les observations du portail comme un contrat stable.
