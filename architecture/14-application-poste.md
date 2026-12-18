# 14 - Application poste (`features/desktop`, lots E1 à E10)

L'application poste met StrictDoc dans une fenêtre, pour écrire des documents et
les partager avec une équipe sans passer par GitLab. Ce document décrit le code
livré. Le mode d'emploi est dans le guide utilisateur, sections « Desktop
application » et « Deploying the desktop application ». Les dépendances entre
projets sont dans [13](13-dependances-entre-projets.md), la base de
connaissances du poste dans
[09](09-assistant-llm-et-kb.md#base-dans-le-poste-lot-e8), les rôles et le
multi-projet du web dans [08](08-features-fork-isis.md). Les chemins sont
relatifs à `strictdoc/features/desktop/`, sauf ceux qui commencent par
`commands/` ou `features/` (relatifs à `strictdoc/`).

## Vue d'ensemble

```
strictdoc desktop [<projet>] [--no-window]     commands/desktop_command.py
  |-- bundled_tools.py    Git et Chrome du paquet, avant tout appel à Git
  |-- sans chemin : home_server.create_home_server -> home_app.create_home_app
  |     |-- TokenKeeper GitLab + TokenKeeper Keycloak   (token_store.py)
  |     |-- SendQueue                                   (send_queue.py)
  |     |-- ProjectServerManager : un LocalServer par projet ouvert
  |     |-- catalogue (catalog_cache.py, features/project_catalog)
  |     `-- AiRuntime (ai_settings.py : fournisseurs, base de connaissances)
  `-- avec un chemin : un seul LocalServer, sans accueil
window.py : la fenêtre pywebview (Qt sous Linux, WebView2 sous Windows),
  qui charge l'URL de l'accueil ; les liens du projet restent dans la fenêtre
```

- L'accueil est une petite application Starlette à part, servie sur
  `127.0.0.1` par un `LocalServer` et protégée par un jeton de session
  (`session_token.py`, cookie, contrôle de `Host` et d'`Origin`).
- Chaque projet ouvert a **son** serveur uvicorn (`local_server.py`), son
  port, son cookie. `create_project_application` construit l'application
  StrictDoc ordinaire (`create_app`, [05](05-serveur-web.md)) et y branche les
  fonctions du poste par des `give_*` : identité (`give_principal_provider`),
  accès Git (`give_git_access`), dépendances (`give_dependency_source`),
  auteur des commits, envoi (`give_sending`), synchronisation
  (`give_synchronization`), comparaison (`give_comparison`), sélecteur de
  projet (`give_project_switch`). Le serveur web n'a rien de tout cela.
- `ProjectServerManager` (`project_servers.py`) garde les serveurs ouverts :
  `kept_servers` (3 par défaut) ; le moins récemment utilisé s'arrête au-delà.
  Il lance la synchronisation à l'ouverture puis toutes les
  `sync_interval_minutes` (1 à 120, 5 par défaut). Les minuteurs s'arrêtent
  avec la session.

## Fichiers d'entrée par thème

| Thème | Fichiers |
|---|---|
| Commande, fenêtre | `commands/desktop_command.py`, `window.py`, `bundled_tools.py`, `paths.py` |
| Accueil | `home_app.py` (écrans, routes `/__desktop/...`), `home_server.py`, `home_dashboard.py` (résumé des projets), `templates/` |
| Connexion | `oauth_gitlab.py` (GitLab, PKCE), `oidc_keycloak.py` (Keycloak, PKCE), `token_store.py` (`TokenKeeper`), `secret_store.py` (trousseau) |
| Catalogue et rôles | `catalog_cache.py`, `features/project_catalog/` (`gitlab_catalog.py`, `fake_catalog.py`), `project_principals.py`, `permissions.py`, `features/roles/role_service.py` |
| Ouverture | `project_opener.py` (clone en tâche), `workspace.py` (dossier, clone, sous-modules), `project_servers.py`, `local_server.py` |
| Écritures | `project_gate.py` (porte, commit en fin de requête), `project_runtime.py` (baux d'éditeur, révision), `commit_author.py` |
| Envoi | `send_queue.py`, `project_status.py` (états, message « Changes not sent ») |
| Mise à jour | `project_sync.py`, `git_access.py`, `last_update.py` |
| Versions | `project_publish.py`, `project_comparison.py` |
| Fermeture | `project_closing.py`, `project_switch.py` |
| Création | `project_creation.py` |
| IA et base | `ai_settings.py`, `ai_policy.py`, `features/kb/` |

## Connexion : GitLab puis Keycloak

- `oauth_gitlab.py` : code d'autorisation avec PKCE (S256), client public, sur
  une adresse de rebouclage à port libre (`/__desktop/oauth/callback`).
  L'application GitLab est de confiance : aucune page d'autorisation.
- `oidc_keycloak.py` : même flux, client public `strictdoc-desktop`, portées
  `openid offline_access`, retour sur `/__desktop/oidc/callback`. La première
  demande part avec `prompt=none` : la session Keycloak que la connexion à
  GitLab vient d'ouvrir répond sans page ; sinon une seconde demande affiche la
  page de Keycloak (`SILENT_SIGN_IN_ERRORS`). `get_token_groups` lit les
  groupes du jeton d'accès **sans vérifier la signature** (limite documentée
  dans le guide).
- Règle « même utilisateur » (`is_same_user`) : le nom GitLab égale le nom
  Keycloak (`preferred_username`), ou l'adresse égale celle de Keycloak quand
  `email_verified`, sans tenir compte de la casse. Un refus révoque les jetons
  de la connexion refusée (`_revoke_tokens`).
- `TokenKeeper` garde jeton d'accès, jeton de renouvellement, fin de validité et
  identité minimale sous un nom du trousseau : `gitlab/<hôte>` et
  `keycloak/<hôte>`. Deux gardiens, un par fournisseur. Le renouvellement part
  avant la fin du jeton, par un minuteur (`RENEWAL_MARGIN_SECONDS`). Un gardien
  notifie ses écouteurs de session : la base de connaissances et les serveurs de
  projet s'y abonnent.
- Déconnexion : jetons révoqués chez GitLab et Keycloak, effacés du trousseau,
  cookies de la fenêtre vidés (`_clear_cookies_of_window`), serveurs de projet
  arrêtés.

## Catalogue et rôles

- `GitLabCatalog.list_projects` liste le groupe `gitlab_projects_root` avec ses
  sous-groupes, sans les projets archivés, au jeton de l'utilisateur
  (`min_access_level` 20 à 40). Le rôle qu'elle déduit du niveau GitLab n'est
  **pas** le rôle final.
- `catalog_cache.apply_group_roles` remplace ce rôle par celui des groupes
  Keycloak du jeton : `GroupRoleService` (`features/roles/role_service.py`)
  lit `/strictdoc/<chemin>/{readers,reviewers,authors,publishers,admins}` et
  `/strictdoc/_platform/admins`. Le plus haut rôle l'emporte, la casse du
  chemin ne compte pas, les autres groupes sont ignorés. Un projet sans rôle
  n'apparaît pas, sauf pour un administrateur de la plateforme.
- `CatalogCache` garde la liste 5 minutes (`catalog.json` du dossier de cache,
  avec l'utilisateur et la date). Le bouton « Refresh », une connexion et un
  lancement forcent une relecture ; la déconnexion supprime le fichier. Serveur
  injoignable ou renouvellement impossible : dernière liste connue, avec son
  rôle, et seuls les projets déjà sur le poste s'ouvrent.
- `ProjectIdentity` (`project_servers.py`) et `project_principals.py` donnent à
  chaque requête du serveur de projet un `Principal` : l'utilisateur connecté
  avec le rôle lu à l'ouverture. Le web lit les mêmes groupes dans
  `X-Forwarded-Groups` ([08](08-features-fork-isis.md)).
- Cinq rôles (`features/roles/roles.py`) : reader, reviewer, author,
  publisher, administrator. `PROJECT_ACTION_ROLES` donne le rôle minimal de
  chaque action de partage ; `permissions.py` ajoute le cas du rôle inconnu
  (le serveur décide).

## Ouverture d'un projet

`ProjectOpener` clone le dépôt dans le dossier choisi, en tâche (l'écran
interroge l'état de la tâche), retient le dossier dans les réglages
(`workspace.py` vérifie le dossier : vide, ou copie du même projet, même
serveur, même chemin) puis demande un serveur au gestionnaire. Les sous-modules
suivent à tous les niveaux ; un sous-module d'un autre serveur est refusé avant
tout téléchargement, une adresse SSH du même serveur passe en HTTPS avec le
jeton. Les commandes Git ne reçoivent que le jeton de la session
(`git_access.py` vide d'abord la liste des assistants d'identifiants).

## Écritures : la porte, le commit, l'envoi

- `ProjectGate` (`project_gate.py`, une par dossier : `get_project_gate`) : une
  sauvegarde avec son commit et un changement de fichiers par Git
  (`project_sync.py`) ne tournent jamais en même temps. Aucune commande réseau
  ne la tient. `ProjectGateMiddleware` commit à la fin d'une requête d'écriture
  réussie (suppression, déplacement, dossier, grammaire, titre) ; la
  sauvegarde d'un document commit par `GitCommitter.on_document_written`.
  Aucun commit pendant une fusion, un rebase ou un cherry-pick en attente.
- `ProjectRuntime` / `EditingLeases` (`project_runtime.py`) : une page qui a un
  éditeur ou un formulaire ouvert prend un bail court, renouvelé. Tant qu'un
  bail vit, la mise à jour du serveur attend. Le bail ne suffit pas (veille,
  page gelée) : tout changement de fichiers hors des sauvegardes de
  l'utilisateur monte la révision, et un formulaire ouvert sur une révision plus
  ancienne n'est pas enregistré. Le signal des éditeurs est
  `/__desktop/editing`.
- Commit : l'auteur est le compte GitLab (`commit_author.py`) ; il n'y a pas
  d'auteur par défaut. Pour un lecteur ou un relecteur, `features/roles/
  comment_guard.py` vérifie avant chaque commit que le changement ne touche
  que ses propres commentaires.
- `SendQueue` : l'état de la file est l'état de Git sur le disque (les commits
  de la branche que le serveur n'a pas). Au lancement, elle relit tous les
  dossiers des réglages, ouverts ou non, sans demander le catalogue. Envoi par
  `git push origin <commit>:refs/heads/<branche>`, sans force, sans rien
  récupérer ni fusionner. Conditions : quelqu'un est connecté, le rôle permet
  d'envoyer, tout commit absent du serveur est de l'utilisateur connecté,
  l'origine est celle de la session, aucune fusion en attente. Reprise avec une
  attente croissante jusqu'à une minute, et aussitôt à la sauvegarde.
  `classify_push_failure` distingue réseau, droits, branche protégée et «
  non-fast-forward » (c'est la mise à jour qui répond). `project_status.py` met
  les états en mots pour la boîte « Changes not sent » (`/__desktop/status`).

## Synchronisation

`project_sync.py` : une fonction pour les trois déclencheurs (ouverture,
minuteur, bouton « Update the project »). Le `fetch` se fait hors porte. Sous la
porte, dans l'ordre : avance rapide, ou fusion document par document
(`SyncService`, `merge3`, voir [08](08-features-fork-isis.md), section
« Synchronisation Git avec résolution des conflits »), puis sous-modules. La fusion garde les commentaires des deux côtés. Un
lecteur ou un relecteur ne voit jamais la fenêtre de fusion : le texte du
collègue est pris, les commentaires des deux côtés sont gardés, et un
commentaire qui serait perdu bloque la mise à jour (`update_blocked`). Un auteur
reçoit la fenêtre pour un vrai conflit. `last_update.py` garde l'état d'avant
chaque mise à jour qui change le projet, pour « Since you last looked »
(`project_comparison.py`). Après la mise à jour, `refresh_dependencies` cherche
les nouvelles éditions de dépendances ([13](13-dependances-entre-projets.md)).

## Versions par document

`project_publish.py` : une version est l'étiquette `<UID>/<édition>` d'un
seul document. Seul un auteur (documents dont `OWNERS` le nomme), un publieur
ou un administrateur publie. La publication exige : en ligne, aucune fusion en
attente, rien à envoyer ; les noms de version du serveur sont lus d'abord. Une
version qui n'atteint pas le serveur est retirée du poste. Les anciennes
étiquettes du projet (`A1`, `A`) sont lues, jamais continuées.
`project_comparison.py` compare deux éditions du même document, ou une
édition et l'état courant (arbre extrait par `write_version_tree`, voir
[08](08-features-fork-isis.md), « Versions d'un document »).

## Fermeture, oubli, changement de dossier

`project_closing.py` : « Close » arrête le serveur du projet et rien d'autre ;
le dossier reste dans les réglages et la file continue d'envoyer. « Forget »
arrête le serveur puis ne garde plus le dossier : la file ne le lit plus, rien
n'est supprimé, et les commits non envoyés repartent si l'on rouvre ce dossier.
« Change folder » ouvre le projet depuis un autre dossier, qui doit être une
copie du même projet. Les trois sont refusés tant qu'un éditeur est ouvert
(bail) ou que la porte reste prise (sauvegarde ou mise à jour qui ne finit pas).
`close_project` reprend la porte après l'arrêt pour qu'une sauvegarde déjà
partie finisse avec son commit avant l'oubli du dossier. Pour un projet déjà
arrêté dont le dossier est connu, il attend aussi la porte, jusqu'à 10 s (même
délai, même avertissement). Un commit du serveur (enregistrement, bouton
« Update ») qui finit après l'arrêt du projet, éviction comprise, n'annonce plus
le dossier à la file : la file donnée au serveur passe par `_OpenProjectQueue`,
qui contrôle sous la porte que le projet est ouvert. La relecture des réglages
l'envoie dans les 60 s.
`project_switch.py` : le sélecteur de la barre latérale demande à l'accueil
l'adresse du projet choisi, l'ouvre depuis son dossier s'il est fermé, et
laisse le serveur quitté tourner.

## Création d'un projet

`project_creation.py` : réservée à `/strictdoc/_platform/admins`, en ligne, avec
le même compte chez GitLab et Keycloak. L'application demande une autorisation
de portée `api` au moment de la confirmation (`CREATION_SCOPES`), la garde en
mémoire, ne la donne jamais à Git et la révoque à la fin. Elle écrit le
squelette de `strictdoc new`, commit sur `main`, crée le projet (et les
sous-groupes manquants), envoie. Un échec avant l'existence du projet remet le
dossier comme avant ; ensuite rien n'est retiré. `_settle_lost_answer` relit le
projet quand la réponse du serveur est perdue. L'application ne crée aucun
groupe Keycloak : l'écran liste les cinq groupes à créer.

## Base de connaissances et IA

`AiRuntime` (`ai_settings.py`) construit la configuration de l'assistant à
partir des réglages (fournisseurs, clés du trousseau, règles de `ai_policy.py`
lues dans `/etc/strictdoc/ai_policy.json`). `build_kb_config` y ajoute la base
quand `kb_url`, `kb_mission` et une session Keycloak du bon domaine existent ;
le jeton est demandé à chaque appel. L'écouteur de session du gardien Keycloak
réapplique la configuration aux projets ouverts sans redémarrage. Détails :
[09](09-assistant-llm-et-kb.md#base-dans-le-poste-lot-e8).

## Données sur le disque (Linux)

| Chemin | Contenu |
|---|---|
| `~/.config/StrictDoc/settings.json` | réglages, sans secret (adresses, `kept_servers`, `kb_url`, dossiers des projets) |
| `~/.cache/StrictDoc/catalog.json` | dernière liste du catalogue avec les rôles |
| `~/.cache/StrictDoc/` | pages et index par projet, `last_update.json`, `_cache/dependencies` |
| `~/.local/share/StrictDoc/webview` | profil de la fenêtre |
| `~/.local/share/StrictDoc/git` | configuration Git de l'application |
| `~/.local/share/StrictDoc/ai_audit` | journal des requêtes IA |
| trousseau, service `strictdoc-desktop` | `gitlab/<hôte>`, `keycloak/<hôte>`, `ai/<id>` |

## Paquet

`developer/desktop/` : `build_deb.py` (le `.deb`, construit dans un conteneur
Podman sur Ubuntu 22.04), `build_onedir.py`, `bundled_tools.json` (sommes
SHA-256 de Chrome et du pilote), `windows/`. La commande de lancement est
`strictdoc desktop` ; le lanceur du paquet est `strictdoc-desktop`.

## Limites connues

Ce que l'application ne fait pas, par choix ou faute de temps (le guide
utilisateur en donne la version pour l'utilisateur, section « Known limits of
the desktop application »).

| Limite | Où | Pourquoi |
|---|---|---|
| Un éditeur ouvert entre la revérification de `close_project` et l'arrêt du serveur n'est pas vu | `/__desktop/editing` est hors porte | fenêtre de quelques millisecondes ; la fermer demande un état « fermeture » dans `EditingLeases` et un refus côté JavaScript de l'éditeur |
| Un commentaire peut changer de nœud quand `git merge-file` fusionne seul | `features/git_sync/sync_service.py` : `merge3` n'est pas appelé | rien n'est perdu ; corriger demande de passer chaque fusion par `merge3` (évolution à proposer) |
| La garde du relecteur laisse passer un `\r` seul, un nom de fichier lu comme motif Git (chemins après `--` sans `:(literal)`), un dossier lien symbolique | `comment_guard.py`, `git_access.py` | risque accepté : l'utilisateur peut aussi passer par `git` |
| Pas de bouton pour annuler un changement que la garde a refusé | | fonction à proposer |
| Pas d'étiquette pour une ligne `merged` dans la vue des conflits | `features/git_sync/templates/features/git_sync/row.jinja.html` | amélioration de l'interface |
| Pas de résumé des projets sur le portail du web | `portal.py`, `dispatcher.py` | le tableau de bord n'existe que sur l'accueil du poste |
| La recherche des éditions au démarrage du web et après une synchronisation n'a pas de verrou commun | `edition_updates.py` | « le dernier gagne », sans perte : `edition_updates.json` est un cache |
| Le rôle hors serveur est celui de la dernière liste lue | `catalog_cache.py` | le groupe Keycloak change à la première lecture après le renouvellement du jeton |
| Les groupes sont lus sans vérifier la signature du jeton | `oidc_keycloak.get_token_groups` | un utilisateur qui change le trousseau change son rôle sur son poste seulement |

Deux points techniques restent sans défaut visible et sans lot :
`features/git_sync/sync_service.py` appelle `self.service._repo(...)` alors que
`GitService.open_repository` est public, et `merge3._find_duplicate_identity`
recopie `sync_service._duplicate_identity`.

## Non vérifié

Les tests automatiques utilisent des serveurs simulés. N'ont pas été essayés sur
le déploiement réel : le GitLab (application OAuth de confiance, poussée d'un
Developer sur une branche protégée, poussée d'une étiquette de version quand les
étiquettes sont protégées, création d'un projet avec la portée `api`, règle «
même utilisateur ») ; le Keycloak réel pour la base (`kb-platform` accepte-t-il
le jeton de `strictdoc-desktop` ?) ; Windows (installateur par utilisateur,
trousseau, `%PROGRAMDATA%`, fenêtre native) ; le contenu du `.deb` (plus aucun
paquet natif tree-sitter) ; l'égalité du nombre de pages entre la vue en pages
et le PDF sur les documents de référence. Le test end2end
`tests/end2end/desktop/14_comparison::test_002` a échoué une fois sur un
chargement lent et réussi seul ensuite.

## Tests

| Niveau | Où |
|---|---|
| Unitaires | `tests/unit/strictdoc/features/desktop/` (un fichier par module), `tests/unit/strictdoc/features/dependencies/` |
| Serveur | `tests/unit_server/` |
| End2end | `tests/end2end/desktop/` (un dossier par thème : `14_comparison`, `22_dependency_edition`, `23_home_dashboard`, `24_dependency_screen`, `25_knowledge_base`...), lancés avec `--headless` |
