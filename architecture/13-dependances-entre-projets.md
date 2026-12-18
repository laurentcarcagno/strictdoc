# 13 - Dépendances entre projets (`features/dependencies`, lot E7)

Un projet peut suivre une édition figée d'un document d'un autre projet et
s'y rattacher par des relations `ALIAS:UID`. Ce document décrit le code livré
par le lot E7. Les exigences sont SDOC-SRS-1352 à 1398
(`docs/strictdoc_21_l2_high_level_requirements.md`, section « Dependencies
between projects »). Le mode d'emploi est dans le guide utilisateur,
section « Dependencies on other projects ». Les chemins sont relatifs à la
racine du dépôt.

## Carte des modules (`strictdoc/features/dependencies/`)

| Fichier | Rôle |
|---|---|
| `dependency_file.py` | format du fichier `strictdoc_dependencies.json`, lecture (`load_dependencies`), écriture (`save_dependencies`), règles des valeurs (`check_alias`, `check_project`, `check_document`, `check_edition`) |
| `locations.py` | adresse amont (`get_upstream_url`), noms du cache, `find_edition_folder` |
| `edition_fetch.py` | récupération d'une édition dans un miroir, extraction, nettoyage, isolation de Git, jeton du web |
| `desktop_fetch.py` | le même mécanisme pour le poste (seul module du paquet qui importe le poste) |
| `upstream_source.py` | d'où l'écran tire les projets amont (serveur, racine, catalogue) |
| `external_documents.py` | chargement du document amont dans l'arbre des documents, en lecture seule |
| `index_state.py` | ce que l'index sait des dépendances : documents amont, problèmes, relations non résolues |
| `update_state.py` | fichier `edition_updates.json` : nouvelles éditions proposées |
| `edition_updates.py` | recherche réseau des nouvelles éditions (`refresh_dependencies`) |
| `edition_banner.py` | le bandeau (comptage des parents changés) |
| `edition_switch.py` | le passage à l'édition proposée |
| `dependency_editor.py` | ajout, retrait, changement d'édition de l'écran |
| `dependency_router.py`, `edition_router.py` | routes de l'écran, du bandeau et du passage |

Gabarits : `features/hierarchy/templates/features/hierarchy/dependencies`,
`dependency_editions`, `dependency_confirm`, `dependency_remove`,
`edition_result`, `edition_banner` (`.jinja.html`). Le tableau de bord du
poste est dans `features/desktop/home_dashboard.py`.

## Le fichier des dépendances

`<racine du projet>/strictdoc_dependencies.json`, à côté de
`trace_baseline.json`. La racine est `project_config.get_project_root_path()`.
Le format JSON ne lit pas les `.json` comme documents : le fichier n'entre pas
dans l'arbre.

- Format 1 : `{"version": 1, "dependencies": [{"alias", "project",
  "document", "edition"}]}`, exactement ces clés, 64 Kio et 100 entrées au
  plus. Aucune adresse, aucun chemin local, aucun jeton.
- `load_dependencies(project_root, own_project=None)` relit le fichier à
  chaque appel et ne lève jamais pour son contenu : fichier absent = aucune
  dépendance et aucune erreur ; fichier invalide = aucune dépendance (tout ou
  rien) et la liste des erreurs (`DependencyLoad.exists`, `is_valid`,
  `errors`). Les erreurs portent un code et des paramètres : le texte est
  traduit à la lecture (`DependencyError.message`).
- Un lien ou un dossier à la place du fichier n'est pas lu ; un lien posé
  entre deux contrôles n'est pas suivi.
- `save_dependencies` écrit un fichier temporaire du même dossier puis
  `os.replace`. Le texte est stable : une ligne par dépendance, triée par
  alias (`DependencyFile.to_text`), donc un changement d'édition change une
  ligne dans Git.
- Les copies des règles du poste (`PATH_SEGMENT_PATTERN`, `RESERVED_PATH_NAMES`
  du module) ne doivent pas être importées du poste : un test vérifie qu'elles
  restent égales (`test_023`).

## Cache miroir

La racine du cache est `get_dependency_cache_root(output_dir)` =
`<output_dir>/_cache` (`locations.py`). Le dossier `dependencies/` contient :

| Entrée | Contenu |
|---|---|
| `mirrors/<hash>.git` | un dépôt par projet amont, sans remote, avec les seules étiquettes suivies |
| `editions/<hash>/` | un dossier par édition suivie : fichier `CURRENT` (nom complet du commit) et dossier `<commit>` (l'arbre extrait) |
| `hooks/` | dossier vide que Git lit comme dossier de hooks |
| `edition_updates.json` | nouvelles éditions proposées (`update_state.py`) |

Les noms sont des empreintes SHA-256 (24 premiers caractères) du chemin du
projet en minuscules, ou de projet, document et édition : aucune valeur du
fichier n'est un nom sur le disque.

- `output_dir` : poste, `get_project_output_dir(...)` (dossier de cache de
  l'utilisateur, un par projet) ; web, le dossier de sortie du projet
  (`output_root/<slug>` pour plusieurs projets, `registry.py`) ; export,
  `--output-dir`.
- `find_edition_folder(cache_root, dependency)` est la seule fonction que la
  lecture appelle. Elle n'écrit rien, n'ouvre aucune connexion, lit `CURRENT`
  (64 octets au plus, un nom de commit de 40 à 64 chiffres hexadécimaux) et
  rend le dossier du commit s'il existe et n'est pas un lien. Toute anomalie
  donne `None`, jamais une exception. Un arbre n'est donc lu que complet :
  l'extraction se fait dans un dossier `.partial` renommé à la fin.
- Effacer `dependencies/` est sans risque : la récupération suivante le refait.
  Jusqu'alors (ou toujours, hors ligne), l'index dit « pas encore récupérée ».
  Le reste de `_cache` est le cache pickle des documents.

## Récupération d'une édition

`edition_fetch.py`. Pour chaque dépendance, `fetch_edition` récupère l'étiquette
`<UID>/<édition>` du projet amont (profondeur 1, aucune autre étiquette, aucune
branche, aucun sous-module), puis extrait son arbre.

- **Adresse.** `get_upstream_url(serveur, racine, projet)` rend
  `<serveur>/<racine>/<projet>.git`. Le serveur et la racine viennent des
  réglages, jamais du fichier : poste, `DesktopSettings.gitlab_url` et
  `gitlab_projects_root` ; web, `GitConfig.gitlab_url` et `group_path` (le
  groupe où le web crée les dépôts, `git_config/setup.py`). Une adresse avec
  utilisateur, mot de passe, requête ou fragment est refusée, et le message
  ne la répète pas.
- **Deux services.** `MirrorBackend` (protocole) crée le service Git d'un miroir et
  donne l'environnement local et l'environnement réseau. `DesktopMirrorBackend`
  (`desktop_fetch.py`) emploie `DesktopGitService` et le jeton de la session.
  `WebMirrorBackend` emploie `WebMirrorGitService` et
  `build_web_network_environment` : le jeton est la variable que nomme
  `token_env`, lue par un assistant d'identifiants (`credential.<origine>.helper`)
  qui ne répond que pour l'origine de `gitlab_url`.
- **Jeton.** Il ne passe que par l'environnement du processus Git. Il n'est
  dans aucune ligne de commande, adresse, fichier du cache, journal ni
  message : la sortie d'erreur de Git est classée (`classify_git_failure`),
  jamais gardée.
- **Rien de l'amont ne s'exécute.** Le miroir est créé sans modèle ; son dossier
  de hooks est le dossier vide du cache ; aucun filtre, aucun sous-module,
  aucune configuration de la machine (`get_isolation_entries` :
  `core.hooksPath`, `core.symlinks=false`, `transfer.fsckObjects`...) ; les
  liens du dépôt amont sont donc écrits comme fichiers. Sur le web,
  `GIT_ALLOW_PROTOCOL` limite les protocoles et une connexion qui avance de
  moins d'un octet par seconde pendant 30 s échoue (`LOW_SPEED_SECONDS`).
- **Résultat** (`EditionStatus`) : `FETCHED`, `KEPT` (le réseau n'a rien donné,
  la dernière extraction sert), `UNAVAILABLE`, `DENIED`, `MISSING_TAG`,
  `TOO_LARGE`. Sans réseau, sans jeton ou avec un jeton refusé, la dernière
  extraction reste (`_fall_back`) ; un miroir qui a déjà l'étiquette peut en
  refaire l'extraction sans réseau.
- **403 et 404 effacent.** Seul un signe certain de refus (`_DENIED_MARKS` :
  403, 404, « not found », « not allowed to download », « does not appear to be
  a git repository ») donne `DENIED`, et `_handle_failure` supprime alors le
  miroir et l'édition du projet : ce qu'un utilisateur ne peut plus lire n'est
  pas gardé. Une erreur inconnue est un serveur injoignable ; un 401 est un
  jeton à refaire, pas un droit qui manque ; un verrou de Git dans le miroir
  est une panne locale (`GitFailure.LOCAL`).
- **Bornes.** Une édition de plus de 256 Mio ou de 20 000 fichiers n'est pas
  extraite (`MAXIMUM_EDITION_BYTES`, `MAXIMUM_EDITION_FILES`).
- **Concurrence.** `get_cache_lock(cache_root)` : un verrou par cache, pris
  pour l'écriture de l'extraction, de `CURRENT` et par le nettoyage.
- **Nettoyage.** `remove_unused_cache` garde ce que les dépendances nomment
  (miroirs, étiquettes, dossiers d'éditions, arbre de `CURRENT`) et les
  éditions proposées (`edition_updates.json`). Il relit le fichier sous le
  verrou, ne fait rien avec un fichier invalide, supprime tout le dossier
  `dependencies/` quand le fichier est absent, n'ouvre jamais de connexion.

## Quand le réseau est utilisé

L'index (E7-3) ne touche jamais le réseau. Les points d'entrée :

| Où | Appel | Quand |
|---|---|---|
| Poste | `project_sync._refresh_dependencies` → `refresh_desktop_dependencies` | fin de `synchronize_project` : ouverture, synchronisation périodique, bouton de mise à jour. Rien si la synchronisation échoue, si une fusion attend ou si la mise à jour est retenue. Le réseau est appelé sans la porte du projet ; la porte n'est prise que pour `runtime.apply_update([])` quand l'état a changé |
| Web | `server/app.py` `start_dependency_refresh` | au démarrage du serveur, dans un fil, sauf mode `desktop` ou sans fichier |
| Web | `git_sync/router.py` | après une synchronisation `/git` |
| Écran | `dependency_router.py` | recherche des éditions (`GET /dependencies/editions`) et récupération (`POST /actions/dependencies/fetch`, hors porte du poste : `UNGATED_ROUTES`) |

`refresh_dependencies` (`edition_updates.py`) lit le fichier ; invalide, il ne
fait rien et n'écrit rien ; sinon il cherche les nouvelles éditions
(`check_new_editions`), récupère les éditions suivies, nettoie le cache et
rend `has_changed` (le projet doit relire ses dépendances).

## Chargement du document amont

`external_documents.py`, appelé par `TraceabilityIndexBuilder` après la lecture
de l'arbre (`load_external_documents` si `loads_dependencies(project_config)`,
c'est-à-dire seulement pour les formats `html` et `html2pdf`, donc l'export
HTML, le web et le poste ; les autres commandes avertissent). Le résultat est
`TraceabilityIndex.dependency_state` (`DependencyState`).

Pour chaque dépendance :

1. `find_edition_folder` : cache seul, aucune commande Git, aucune connexion,
   aucune écriture dans le cache des dépendances. `None` : « pas encore
   récupérée ».
2. Recherche du document : parcours de l'arbre (`os.walk`, sans suivre de lien,
   sans dossier caché) des fichiers `.sdoc`, `.md`, `.markdown` qui nomment
   l'UID, puis lecture ; l'UID doit être celui du document (0 : manquant, 2 ou
   plus : ambigu). Une recherche déjà faite est mémorisée par dossier de commit
   (`MAXIMUM_REMEMBERED_SEARCHES`).
3. Lecture avec la configuration par défaut (`_create_upstream_config`) : ni
   `strictdoc.toml` ni `strictdoc_config.py` de l'amont. Un document qui
   inclut d'autres fichiers ou a une grammaire de son projet n'est pas chargé
   (`UNSUPPORTED`).
4. Adoption : UID, ancres et UID du document préfixés `ALIAS:` ; les relations
   et liens qui sortent du document sont retirés ; les MID sont dérivés de
   l'alias (`_derive_mid`, stables, jamais ceux du projet) ; le fichier est
   monté sous le dossier `_dependencies/<ALIAS>/` de la sortie.

Gardes (chacune a un test) :

- **Lecture seule.** `TraceabilityIndex.is_external_document` : les prédicats
  `can_edit_*` rendent faux ; `features/hierarchy/guard.py`
  (`create_input_guard`) refuse toute route qui nomme un nœud ou un document
  amont dans la requête ou le formulaire, y compris `for_mid` et les routes de
  commentaires, pour tout rôle ; `main_router.py` et
  `features/llm/assist/service.py` refusent aussi ; les gabarits cachent les
  contrôles d'édition. Le projet n'écrit jamais le fichier d'un document amont ;
  sa date n'est pas modifiée.
- **Entrée non fiable.** Aucun lien suivi, aucun fichier hors de l'arbre de
  l'édition, 20 000 fichiers et 16 Mio par document au plus ; un chemin de la
  machine n'est jamais montré dans un message (`_strip_paths`).
- **Collisions.** Un UID local qui commence par `ALIAS:` (`ALIAS_COLLISION`) ou
  un dossier local `_dependencies` (`FOLDER_COLLISION`) arrête le chargement
  avec un message.
- **Dégradation.** Un échec de chargement donne un `DependencyProblem`, jamais
  une exception : le projet s'ouvre, la relation reste écrite telle quelle.
  Une relation ou un lien vers `ALIAS:UID` sans réponse est classé par
  `classify_unavailable` (`UnresolvedReason`). Un lien `[LINK: X:...]` d'un
  alias non déclaré reste une erreur qui empêche l'ouverture ; un nœud qui
  garde une relation vers un alias absent ne s'enregistre plus tant que la
  relation reste.
- **Ordre.** Les documents amont sont contrôlés avant ceux du projet
  (`_check_external_documents`) : un document amont qui ne valide pas est mis
  de côté (`remove_external_document`).

## Détection des éditions, bandeau, passage

- **Détection** (`edition_updates.py`). `check_new_editions` lance
  `git ls-remote --tags --refs <adresse amont>` pour chaque dépendance
  (`list_remote_editions`) et ne garde que les références exactes
  `refs/tags/<UID>/<édition>`. La nouvelle édition est la plus haute édition
  **majeure** (sans numéro de brouillon) strictement au-dessus de l'édition
  suivie (`find_next_major`, `VersionTag.sort_key`) : suivre `B` et voir `C1` ne
  dit rien, voir `C` oui. Elle est récupérée d'avance puis notée dans
  `edition_updates.json` si son arbre est là. Hors ligne ou en cas de refus, la
  proposition d'avant reste si son arbre est dans le cache ; une seule
  connexion est tentée par lancement (`is_offline`).
- **Course connue.** Au démarrage du serveur web et après une synchronisation
  de la page `/git`, la recherche (`refresh_web_dependencies`) tourne sans
  verrou commun : deux recherches simultanées vont toutes deux au réseau, puis
  écrivent `edition_updates.json` l'une après l'autre sous `get_cache_lock`.
  Le dernier gagne, sans perte, puisque le fichier est un cache que la
  recherche suivante corrige. Limite acceptée, écrite dans le guide
  utilisateur (« Dependencies on other projects »).
- **État** (`update_state.py`). Le fichier est un cache, pas une source de
  vérité : absent, lien, trop gros, pas du JSON ou version inconnue = rien. Une
  entrée ne compte que si elle nomme exactement une dépendance du projet et une
  majeure au-dessus de l'édition suivie.
- **Bandeau** (`edition_banner.py`). `build_edition_banner` lit le fichier, les
  propositions et l'arbre de chaque édition proposée : aucune connexion. Le
  nombre de parents changés est celui des nœuds de l'édition chargée qui sont
  le parent d'un lien du projet et dont les champs revus
  (`suspect_fields`) diffèrent dans l'édition proposée
  (`read_edition_hashes`, `create_parent_filter`). Il porte aussi les erreurs du
  fichier invalide et les problèmes de chargement. Route
  `GET /dependencies/banner`, tous les rôles ; sur le web, `base.jinja.html`
  insère la réponse en tête de `main.layout_main` ; le poste a son propre
  script (`features/desktop/templates/dependency_banner.jinja.html`) ; l'écran
  des liens suspects l'inclut directement.
- **Passage** (`edition_switch.py`, `POST /actions/dependencies/next_edition`,
  publieur et administrateur). `switch_edition` : refuse un fichier invalide
  (aucune écriture), cherche la proposition (`_find_update`), prépare l'état
  revu de `trace_baseline.json` (`prepare_baseline` : les liens de la dépendance
  tels qu'avec l'édition d'avant ; premier passage sans fichier = tous les
  liens), écrit les deux fichiers, fait **un** commit (`GitCommitter`) et rend
  l'entrée changée. Tout ou rien : un échec d'écriture ou de commit remet les
  fichiers (`restore_files`, `unstage_files`). Refusé quand l'édition n'est plus
  proposée, quand son arbre manque, quand l'état revu est illisible et pendant
  une fusion en attente. Le poste envoie le commit par la file d'envoi
  (`after_commit`) ; le web le garde local jusqu'au push de `/git`. L'appelant
  reconstruit l'index.

## Écran des dépendances

`dependency_router.py` (sept routes, incluses par `edition_router.py`), rendu
par `render_app_screen` (`viewtype="dependencies"`) sur le web et sur le poste.

| Route | Rôle |
|---|---|
| `GET /dependencies` | liste, état de chaque ligne, formulaire d'ajout |
| `GET /dependencies/editions` | éditions d'un document amont (ouvre une connexion), pour ajouter ou changer |
| `POST /actions/dependencies/fetch` | récupère l'édition choisie, puis demande confirmation (hors porte du poste) |
| `GET /dependencies/remove` | ce que le retrait laisse : relations locales devenues indisponibles |
| `POST /actions/dependencies/add`, `/remove`, `/edition` | changements du fichier (`dependency_editor.py`), sans connexion |

- **Rôle.** Administrateur du projet seulement : `route_roles.py` classe les
  sept routes en `ROLE_ADMINISTRATOR` (une route absente de la table empêche le
  serveur de démarrer, `check_routes_classified`) et chaque route revérifie
  `role_allows(role, ROLE_ADMINISTRATOR)`. Entrée de menu « Dependencies » à la
  racine de l'arbre (`sidebar_tree.jinja.html`) : `role_gating.js` la grise pour
  un autre rôle.
- **Jamais d'adresse.** Le projet est un chemin sous la racine (`check_project`,
  `check_known_project`), l'adresse est construite par `UpstreamSource.get_url`.
  Le poste donne sa source par `create_desktop_source` (catalogue des projets
  lisibles, sans le projet lui-même ; l'adresse `origin` sert à reconnaître le
  projet) ; le web par `get_upstream_source` (`GitConfig`, chemin saisi,
  `known_projects=None`).
- **Alias.** `propose_alias` : la partie de l'UID avant le premier `-`, `_` ou
  `.`, en capitales. Refusé s'il est déjà pris ou s'il préfixe un UID local
  (`find_alias_collision`).
- **Tout ou rien** (`_write_change`). Valide tout le fichier, l'écrit,
  reconstruit l'index (qui charge ou décharge le document amont), met à jour
  l'état revu et fait un seul commit. Un échec à l'une des étapes remet les
  fichiers, reconstruit l'index et ne commite rien. Un fichier invalide ou une
  fusion en attente refuse tout changement ; une page périmée ou un autre
  administrateur passé entre-temps donne 409.
- **Retrait.** `find_local_references` liste les relations `Parent` et `Child`
  et les liens du texte vers l'alias. Un lien `[LINK: ALIAS:...]` interdit le
  retrait (le projet ne s'ouvrirait plus). Les relations restent écrites ; un
  nœud qui en garde une ne s'enregistre qu'après leur retrait ou le retour de
  la dépendance. Aucun document n'est modifié ; `clean_cache` nettoie ensuite.

## Tableau de bord de l'accueil du poste

`features/desktop/home_dashboard.py` (`DashboardReader`), route `GET /dashboard`
de `home_app.py`, gabarit `desktop/templates/home_dashboard.jinja.html`. La page
d'accueil s'affiche d'abord (section « Your projects on this computer »,
seulement si l'application garde un dossier) ; `home.js` met le résumé ensuite.

- Une ligne par projet dont l'application garde le dossier (ouvert ou fermé).
  Cases : changements non envoyés (état de la file d'envoi), choix en attente
  (repère de fusion dans le dossier de Git, un `stat`), dernière édition
  (étiquettes du clone), nouvelles éditions des dépendances, commentaires
  ouverts.
- Lecture sur le disque et en mémoire seulement : aucun serveur de projet ne
  démarre, aucune connexion, la configuration Python du projet n'est pas
  chargée. Les dépendances : fichier du clone, puis `edition_updates.json` du
  cache, filtré comme le bandeau (majeure, arbre présent).
- Une donnée absente ou illisible vaut « Unknown » pour ce projet seul ; un
  dossier disparu donne une ligne sans valeurs ; `read` ne lève jamais. Une
  lecture à la fois, bornée à `LOCK_TIMEOUT_SECONDS` (5 s).
- Caches : le compte des commentaires par fichier (date et taille), la dernière
  édition par état des étiquettes ; ils oublient les dossiers de la lecture
  d'avant.
- Chaque case non vide ouvre le projet (`POST /projects/open` avec `page`) ;
  `session_token.START_PAGES` est la liste fermée des pages (`comments`,
  `versions`) ; toute autre valeur ouvre l'accueil du projet. Le résumé n'est
  pas sur le portail web (décision du lot).

## Lecture à une révision partagée (`git_service.py`)

`GitService.write_files_at_commit(path, commit, cache_folder)` écrit les
fichiers du projet tels qu'ils étaient à un commit, dans
`<cache_folder>/<commit>`, et rend le dossier du projet dans cet arbre (un
projet dans un sous-dossier du dépôt reste dans le même sous-dossier). Le
commit est un nom complet (40 à 64 chiffres hexadécimaux) : une branche,
`HEAD` ou toute autre expression est refusée. Rien ne passe par le réseau. Les
fichiers viennent d'un index temporaire de Git (`GIT_INDEX_FILE`, `read-tree`
puis `checkout-index --prefix`) : l'index et les fichiers du projet ne sont pas
touchés, les attributs `export-ignore` et `export-subst` ne jouent pas, un lien
est écrit comme lien. L'extraction se fait dans `<commit>.partial`, renommé à
la fin ; un dossier existant est un arbre complet, utilisé tel quel. Deux
appels simultanés sur le même dossier sont l'affaire de l'appelant (le verrou
du cache).

Deux appelants : `DesktopGitService.write_version_tree`
(`desktop/git_access.py`, versions d'un document, comparaison et récupération du
poste) et `WebMirrorGitService.write_version_tree` (`edition_fetch.py`, miroir
du web, dont la racine est la racine du dépôt). Ils lisent le commit de
l'étiquette par `commit_of_tag` (`document_versions/service.py`, nom exact) puis
appellent cette fonction : la copie d'environ quarante lignes du web a été
retirée.

`GitService.repository_root` s'arrête à la racine du disque pour un dossier qui
n'existe pas (il bouclait sans fin) et lève `GitServiceError` : les appelants
qui testaient `os.path.isdir` d'abord (`read_origin_url`, `_is_merge_waiting`)
peuvent le garder pour un meilleur message.

## Pièges

- Le projet qui a déjà un `[LINK: SYS:...]` ne s'ouvre pas avant la déclaration
  de `SYS` : déclarer la dépendance avant la première construction.
- Une écriture du fichier est refusée dès que `load.exists and not
  load.is_valid` (sinon les entrées valides d'un fichier invalide
  disparaîtraient).
- Relire `find_edition_folder`, pas `EditionResult.folder`, pour savoir si une
  édition est là.
- `GIT_PYTHON_REFRESH=quiet` est posé avant l'import de GitPython dans
  `edition_fetch.py` : sans le programme `git`, seul l'usage de Git échoue, pas
  le serveur.
- Le paquet n'importe le poste que dans `desktop_fetch.py` ; des tests le
  vérifient (`test_218`, `test_403`).

## Tests

| Niveau | Où |
|---|---|
| Unitaires | `tests/unit/strictdoc/features/dependencies/` (un fichier par module) ; `tests/unit/strictdoc/features/desktop/test_home_dashboard.py`, `test_home_app.py` |
| Serveur | `tests/unit_server/strictdoc/server/59_dependencies/` (chargement amont en lecture seule, passage d'édition, écran) |
| Intégration | `tests/integration/features/dependencies/` (matrice, avertissements, formats qui ignorent les dépendances) |
| End2end | `tests/end2end/desktop/22_dependency_edition`, `23_home_dashboard`, `24_dependency_screen` ; `tests/end2end/screens/dependencies/add_and_remove` (lancer par `--test-path desktop/24_dependency_screen`, un chemin `tests/end2end/...` ne lance rien) |
