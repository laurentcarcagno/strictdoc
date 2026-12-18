# Plan des évolutions de l'application poste et du multi-projet

Rédigé le 2026-12-11 à partir de l'analyse du même jour. Statut : validé par l'utilisateur le 2026-12-11.

Ce fichier, `developer/design/plan_evolutions_poste.md`, est la source de vérité. Le prompt de lancement est écrit dans `developer/design/prompt_evolutions_poste.md` (contenu en annexe A). Le suivi des tâches est tenu dans `.claude/sprints.json`, lots E0 à E10, avec les mêmes identifiants.

## 1. Contexte

L'analyse de la branche `feature/desktop-app` a relevé des écarts entre la documentation et le code, des défauts et des fonctions manquantes :

- un projet déjà cloné ne s'ouvre pas hors ligne, car l'ouverture relit toujours le catalogue GitLab (`strictdoc/features/desktop/home_app.py:808`) ;
- le catalogue est relu à chaque affichage de l'accueil, en trois requêtes paginées ;
- un lecteur qui a commenté peut rester bloqué sans recevoir les mises à jour, et ses commentaires ne partent jamais (`project_sync.py:34-41`) ;
- le multi-projet web choisit le projet par un cookie commun à tous les onglets (`features/projects/dispatcher.py`), ce qui expose au risque d'une écriture dans le mauvais projet, et le plan multi-projet décrit encore un choix par nom d'hôte ;
- l'application ne clone pas les sous-modules et ne connaît ni la base de connaissances ni les dépendances entre projets ;
- `architecture/` et `HISTORY.md` ne décrivent pas l'application poste.

L'utilisateur a choisi :

- de couvrir les corrections, les fonctions du poste, le partage des commentaires des relecteurs et le multi-projet ;
- des versions par document ;
- un service des rôles fondé sur des groupes Keycloak, un groupe par projet ;
- un contrôle des rôles côté client ;
- de supprimer les fonctions amont jugées inutiles, y compris tout le lien exigence-code, puisque le fork ne se resynchronisera plus avec l'amont ;
- de brancher la base de connaissances par OIDC Keycloak et d'aligner la vue A4 sur le PDF.

Résultat visé : une application qui s'utilise hors ligne, des rôles fins et communs au web et au poste, des relecteurs qui commentent pour de vrai, des documents versionnés un par un, et des projets qui s'appuient sur des éditions publiées d'autres projets.

## 2. Décisions

| Id | Décision |
|---|---|
| E-01 | Branche `feature/desktop-evolutions`, partie de `feature/desktop-app` (`c7c9ec123`). Un commit unique par lot (Conventional Commits, types de `invoke lint-commit`, sans `!`), poussé sur `origin` et `fork` à la fin du lot, comme pour D1 à D7. |
| E-02 | Choix de l'utilisateur, contraire au SDG actuel (mis à jour par E-17) : le lien exigence-code (`@relation`, `backend/sdoc_source_code`, tree-sitter, `backend/gcov`, écrans de couverture du code et de fichier source) est supprimé du produit et du dépôt, avec ses marqueurs (1 793 `@relation(` sur `9b7b8ee21`, inventaire E2-1). Le SDG est mis à jour en conséquence par la tâche E2-6 (E-17). La ligne « Code carries `@relation` markers » de `CLAUDE.md` est retirée, ainsi que la règle correspondante des définitions d'agents. |
| E-03 | Sont aussi supprimés : `features/nestor`, `features/deep_trace`, `features/tree_map`, `features/doxygen`, `features/launcher` et `commands/launcher_command.py`, avec les valeurs de `ProjectFeature`, les options de configuration, les tests, les exigences, les sections de la documentation et les dépendances qui leur sont propres. Une configuration de projet qui en active une se charge quand même : la fonction est ignorée et un avertissement la nomme (choix de l'utilisateur du 2026-12-12, les projets du portail activaient `DEEP_TRACEABILITY_SCREEN` par défaut). |
| E-04 | Rôles, du plus bas au plus haut : lecteur, relecteur, auteur, publieur, administrateur. Le rôle de projet vient des groupes Keycloak `/strictdoc/<chemin du projet>/{readers,reviewers,authors,publishers,admins}`. Le chemin du projet est son chemin GitLab sous la racine `HERMES/DOCUMENTATION/PROJETS`. Les rôles par document restent dans les métadonnées : `REVIEWERS` (existe) et `OWNERS` (nouveau ; un auteur nommé dans `OWNERS` publie ce document). Un seul module, `features/roles/role_service.py`, sert le web et le poste. Il remplace `features/desktop/permissions.py` et D-04. |
| E-05 | GitLab ne sert plus qu'au transport. Tous les utilisateurs ont le niveau Developer sur les projets, et c'est l'application qui applique les rôles (contrôle client, risque accepté : un utilisateur qui passe par `git` en ligne de commande peut le contourner). Avant chaque commit, une garde vérifie que le diff d'un relecteur ne touche que des blocs de commentaires `<!-- sdoc-comment ... -->`. Un projet est visible dans le catalogue si l'utilisateur a un groupe Keycloak pour ce projet et que GitLab lui en donne l'accès. |
| E-06 | Connexion OIDC à Keycloak dans l'application : un client public PKCE `strictdoc-desktop`, un rappel en boucle locale et une connexion silencieuse (`prompt=none`) grâce à la session ouverte par la connexion GitLab. Le jeton va dans le trousseau, sous `keycloak/<hôte>`. Les groupes sont lus dans le jeton, avec le chemin complet (mapper `groups`). Ce jeton sert aussi à la base de connaissances (E-11). |
| E-07 | Côté web, les groupes de oauth2-proxy passent par le même `role_service`. La page des membres (`members_router.py`), l'écriture des membres dans `projects.json` (`store.py`) et la fusion des rôles par liste de membres sont retirées : les groupes se gèrent dans Keycloak. `directory.py` reste, pour afficher en lecture seule les membres de chaque groupe. |
| E-08 | Multi-projet web : chaque page porte le slug de son projet (balise `meta` et en-tête `X-Sdoc-Project`, ajouté par `nav.js` aux `fetch` et aux formulaires). Le dispatcher refuse par un 409 toute écriture dont le slug diffère du cookie, avec le message « Cette page appartient à un autre projet ; rechargez-la ». |
| E-09 | Catalogue mis en cache dans le profil (`~/.cache/StrictDoc/catalog.json` : projets, rôle, utilisateur, date) pendant 5 minutes. Le bouton « Actualiser » de l'accueil et chaque connexion le vident. Hors ligne, ou quand GitLab ne répond pas, un projet déjà cloné s'ouvre avec le dernier rôle connu et le dernier utilisateur connu (nom et e-mail, pas de secret). Les commits attendent dans la file existante, qui garde son contrôle « jamais sous un autre utilisateur ». |
| E-10 | Versions par document. L'étiquette est `<UID du document>/<édition>`, par exemple `HERMES-SRS/B1`, et `versioning.py` garde les règles A1, A, B1. Publier demande un UID de document ; sans UID, la publication est refusée avec un message. Les anciennes étiquettes de projet (A1, A...) restent lisibles en lecture seule, comme « versions du projet (anciennes) ». La comparaison de D7 compare les éditions d'un document. Le web (`document_versions`, `document_version.py`, `/git`) lit les deux formes. |
| E-11 | Base de connaissances dans l'application : l'adresse du MCP vient du `settings.json` écrit par le déploiement (`kb_url`), comme `gitlab_url`. Le jeton Keycloak de E-06 porte l'identité. `llm.kb` est rempli quand l'adresse et le jeton existent. Les garde-fous de `features/llm/policy.py` s'appliquent sans changement. |
| E-12 | Dépendances entre projets : un fichier `strictdoc_dependencies.json` à la racine du projet, écrit par l'application et suivi par Git. Chaque entrée donne un alias, un projet (chemin GitLab), un UID de document et une édition. Le document de l'édition est extrait dans le cache, en lecture seule, chargé comme document d'entrée (`KIND: input`, `features/hierarchy/levels.py`) avec des UID préfixés `ALIAS:` (`SYS:REQ-001`). La configuration Python du projet amont n'est jamais chargée. |
| E-13 | Nouvelle édition d'une dépendance : la synchronisation lit les étiquettes du projet amont. Un bandeau annonce la nouvelle édition et le nombre d'exigences parentes changées. « Passer à l'édition C » réécrit le fichier de dépendances (un commit) et marque les liens suspects avec `features/hierarchy/suspect.py`. Réservé au publieur et à l'administrateur. |
| E-14 | Vue en pages : ses mesures (corps du texte, marges) deviennent celles du gabarit PDF. Le nombre de pages de la vue et celui du PDF doivent être égaux sur les documents de référence. |
| E-15 | Exigences nouvelles : SDOC-SRS-1260 à SDOC-SRS-1416 (la plage prévue, 1260 à 1319, a été dépassée par les lots E5 à E10), dans `docs/strictdoc_21_l2_high_level_requirements.md`. Celles des fonctions supprimées (E-02, E-03) sont retirées. Sans `@relation`, chaque fiche nomme les tests qui vérifient ses exigences, et la revue de traçabilité de E10 s'appuie sur cette liste. |
| E-16 | Composants partagés approuvés avec ce plan (liste fermée, section 5). Tout autre fichier partagé exige l'accord de l'utilisateur. |
| E-17 | Le SDG change, à la demande de l'utilisateur (2026-12-11), dans la tâche E2-6 seulement : traçabilité sans `@relation` (sections « Requirements traceability » et exemple de Capability), références périmées (notes de version en `.md`, phrase sur le contenu mixte SDoc/RST), workflow du fork (branches `develop` et `feature/*`, un commit unique par lot poussé sur `origin` et `fork`, plus de synchronisation avec l'amont), puis conversion en `docs/strictdoc_11_developer_guide.md` avec `developer/tools/sdoc_to_markdown.py` (comme `3353928f8`). La règle « SDG en lecture seule » d'AGENTS.md et de CLAUDE.md est assouplie : un agent modifie le SDG seulement sur demande explicite de l'utilisateur. Jusqu'à E2-6, le SDG reste en lecture seule. |

## 3. Équipe agentique

### 3.1 Principe : des agents indépendants

Chaque agent démarre avec un contexte vierge. Il ne reçoit que le chemin de sa fiche et ce que la fiche lui dit de lire. L'agent maître :

- n'utilise jamais `SendMessage` pour relancer un agent, ni le type `fork` ;
- lance toujours un agent neuf avec `Agent(subagent_type=...)` ;
- ne passe pas son raisonnement aux autres agents.

Tout passe par des fichiers. Une tâche refusée repart chez un nouveau codeur, avec la fiche et le compte rendu de la revue, sans le rapport du codeur précédent.

| Rôle | Agent | Modèle, effort | Lit | Écrit |
|---|---|---|---|---|
| Maître | session principale | Opus 5.5, medium | plan, `Context.md`, `sprints.json`, rapports et revues, `git diff --stat` | `Context.md`, `sprints.json`, commits |
| Concepteur | `evo-designer` | Opus 5.5, high | plan (son lot), architecture, code (Grep, Read par extraits) | `.claude/evolutions/fiches/<id>.md` |
| Codeur | `evo-coder` | Sonnet 5.5, high (sécurité, rôles, données, Git) ; medium (suppressions, interface, doc) | sa fiche, les fichiers qu'elle cite | code, tests, `.claude/evolutions/rapports/<id>.md` |
| Relecteur | `evo-reviewer` | Opus 5.5, high | fiche, `git diff` de la tâche, SDG, AGENTS.md (pas le rapport du codeur) | `.claude/evolutions/revues/<id>.md` : ACCEPTÉ ou REFUSÉ, avec les écarts |
| Exécutant | `evo-runner` | Haiku 5.5, medium | commande donnée, liste des échecs connus | `.claude/evolutions/runs/<lot>-<n>.md` |
| Rédacteur | `evo-writer` | Sonnet 5.5, medium | fiche de documentation, code livré | docs, guide, architecture ; applique `developer/skills/humanizer/SKILL.md` |

Les définitions vont dans `.claude/agents/evo-*.md` (dossier ignoré par Git). Elles reprennent les règles permanentes de `desktop-coder.md` et `desktop-runner.md`, avec deux changements : pas de marqueur `@relation` (E-02), et le rapport est écrit dans un fichier en plus d'être rendu.

### 3.2 Cycle d'une tâche

1. Le maître lance `evo-designer` sur l'identifiant de la tâche. Le concepteur écrit la fiche (format 3.3), avec les fichiers modifiables, les tests et les commandes exactes.
2. Le maître relit la fiche : périmètre, composants partagés de la section 5, décisions. Il lance un `evo-coder` neuf.
3. Le codeur rend son rapport (format 3.4). Le maître lance un `evo-reviewer` neuf sur la fiche et le diff.
4. La revue dit ACCEPTÉ : le maître fait un commit de travail, met `sprints.json` à jour (statut `done` et résumé) et note la tâche dans `Context.md`.
5. La revue dit REFUSÉ : un nouveau codeur reçoit la fiche et la revue. Après deux refus, le maître arrête la tâche et pose la question à l'utilisateur.
6. Fin de lot : `evo-runner` lance `invoke check` et la suite end2end (`--headless`), comparée à la base de E0. Puis `/code-review high` sur le diff du lot, corrections par de nouveaux codeurs, commit unique et poussée.

Le maître n'écrit pas de code et ne lit aucun fichier source en entier.

### 3.3 Fiche de tâche

```markdown
## <id> <titre>
Objectif : <une phrase>
Décisions : <E-xx>        Exigences : <SDOC-SRS-...>
À lire d'abord : <architecture/INDEX.md + un document + 3 fichiers au plus>
Fichiers modifiables : <liste fermée>
À réutiliser : <fonctions existantes et chemins>
Travail : 1. ... 2. ...
Tests à écrire : <unitaires, unit_server, intégration, end2end ; chemins>
Tests qui vérifient les exigences : <exigence -> test>
Commandes de vérification : <exactes, sorties filtrées>
Critères d'acceptation : <liste vérifiable>
Hors périmètre : <...>
```

### 3.4 Rapport du codeur

Statut (FAIT, BLOQUÉ ou PARTIEL), résumé en 5 lignes, `git diff --stat`, tests (commande et compteurs), écarts avec la fiche, questions. 25 lignes au plus.

### 3.5 Points d'arrêt pour l'utilisateur

| Moment | Décision |
|---|---|
| Fin de E0 | base des tests et liste des échecs connus |
| E3-0 | configuration du Keycloak de test : client `strictdoc-desktop`, mapper `groups`, groupes d'un projet d'essai. Claude la fait lui-même si l'utilisateur l'y autorise, comme pour D2-0. |
| E2-1 | inventaire des suppressions, avant toute suppression de fichier |
| Fin de chaque lot | rien à valider : commit unique et poussée, puis compte rendu |
| E10-3 | essai manuel du `.deb` par l'utilisateur, avec une liste de contrôle |

## 4. Lots

Ordre : E0, E1, E2, E9, E3, E4, E5, E6, E7, E8, E10. Les suppressions (E2) passent tôt, pour que les lots suivants ne touchent plus au code retiré. La vue A4 (E9) est indépendante et courte.

### E0 Préparation

| Id | Travail | Acceptation |
|---|---|---|
| E0-1 | Branche `feature/desktop-evolutions` ; plan copié dans `developer/design/plan_evolutions_poste.md` ; `developer/tasks/20261211_desktop_evolutions/Context.md` ; lots E0 à E10 dans `sprints.json`. | fichiers présents |
| E0-2 | Définitions `.claude/agents/evo-*.md` (section 3.1). | un essai de chaque agent répond selon son format |
| E0-3 | Base des tests par `evo-runner` : `invoke test-unit`, `test-unit-server` (supprimer ensuite `/tmp/pytest-of-laurent`), `test-integration`, end2end complet avec `--headless`. | liste des échecs connus dans `Context.md` |

### E1 Corrections et documentation

| Id | Travail | Tests | Acceptation |
|---|---|---|---|
| E1-1 | Test serveur qui reproduit le mélange d'onglets (deux projets, cookie changé entre l'affichage et l'envoi), puis correction E-08. | `tests/unit_server/.../projects` : le test échoue avant la correction | une écriture d'une page de l'autre projet reçoit 409 ; les lectures ne changent pas |
| E1-2 | Cache du catalogue et ouverture hors ligne (E-09). À réutiliser : `create_catalog`, `_find_project` (`home_app.py`), `send_queue.py`, `token_store.py`. | unitaires (cache, expiration, hors ligne) ; end2end desktop avec un catalogue simulé en panne | un projet cloné s'ouvre sans réseau ; sa file d'envoi part au retour du réseau |
| E1-3 | Clone et mise à jour avec les sous-modules (`workspace.py:_clone`, `fetch_project`) ; refus clair si un sous-module est sur un autre hôte. | unitaires avec dépôts nus `file://` | un projet à sous-modules s'ouvre complet |
| E1-4 | Documentation : section 9 de `plan_multi_project.md` (cookie, E-08) ; limites dans le guide (hors ligne, sous-modules) ; correction de la justification de SDOC-SRS-1233. | | relu par `evo-reviewer` |

### E2 Suppressions (E-02, E-03)

| Id | Travail | Acceptation |
|---|---|---|
| E2-1 | Inventaire par un concepteur : fichiers, options, `ProjectFeature`, routes et `ROUTE_ROLES`, gabarits, assets, tests (unit, intégration, end2end), exigences, sections de la doc, dépendances de `pyproject.toml` (tree-sitter...), entrées PyInstaller (`developer/desktop/build_onedir.py`), `strictdoc_config.py` du dépôt. | inventaire validé par l'utilisateur (point d'arrêt) |
| E2-2 | Suppression des écrans : Nestor, deep trace, tree map, Doxygen, lanceur Tk. | `invoke check` vert, aucune référence restante (`grep`) |
| E2-3 | Suppression du lien code : `backend/sdoc_source_code`, `backend/gcov`, `features/source_coverage`, `features/source_file_view`, `core/file_traceability_index.py` et ses usages, options `include_source_paths` et suivantes. Une option retirée donne un message clair. | idem ; un projet qui l'active reçoit le message |
| E2-4 | Retrait des marqueurs `@relation` par un script relu (commentaire vidé proprement, docstring gardée). Mise à jour de `CLAUDE.md` et des définitions d'agents. | `grep -r "@relation("` vide hors documentation de l'écart ; lint vert |
| E2-5 | Exigences et documentation des fonctions retirées : retrait, et une ligne dans les notes de version. | `invoke docs` passe |
| E2-6 | SDG (E-17) : sections modifiées, conversion en Markdown, chemin mis à jour partout (`AGENTS.md`, `CLAUDE.md`, `tasks.py`, `architecture/00`, `12`, `INDEX.md`, définitions d'agents `.claude/agents/*.md`, prompt de ce plan), règle de lecture seule assouplie dans `AGENTS.md` et `CLAUDE.md`. Rédacteur `evo-writer`. | `invoke docs` passe ; `grep -r strictdoc_11_developer_guide.sdoc` ne trouve plus que l'historique (plans anciens) ; textes relus par le skill humanizer |

### E9 Vue A4 alignée sur le PDF (E-14)

| Id | Travail | Acceptation |
|---|---|---|
| E9-1 | Mesures de `features/page_view` prises sur le gabarit `features/html2pdf`. Test end2end qui compte les pages de la vue et celles du PDF (html2pdf4doc, Chrome for Testing installé) sur deux documents de référence. | mêmes comptes de pages |

### E3 Service des rôles (E-04 à E-07)

| Id | Travail | Tests | Acceptation |
|---|---|---|---|
| E3-0 | Essai sur le Keycloak de test : client public PKCE, rappel en boucle locale sur un port libre, `prompt=none`, groupes avec chemin complet. | rapport | règle du port établie, sinon ports fixes enregistrés |
| E3-1 | `features/roles/role_service.py` : protocole `RoleService`, implémentation par groupes, `ROLE_PUBLISHER`, métadonnée `OWNERS` ; `role_allows` et `ROUTE_ROLES` adaptés. | unitaires (table groupes vers rôles) | un seul endroit décide d'un rôle |
| E3-2 | Poste : connexion OIDC Keycloak (E-06), en reprenant `oauth_gitlab.py` (PKCE, `state`, rappel) et `token_store.py` ; rôles par `role_service` ; catalogue filtré (E-05) ; `permissions.py` délègue. | unitaires ; end2end avec un fournisseur OIDC simulé | aucun écran Keycloak de plus ; un lecteur voit les actions grisées |
| E3-3 | Garde de commit du relecteur (E-05). | unitaires : un diff hors commentaires est refusé | |
| E3-4 | Web : `role_service` derrière `PrincipalMiddleware` ; retrait des membres (E-07) ; page des membres en lecture seule depuis `directory.py`. | unit_server existants adaptés | un projet du registre donne les mêmes rôles qu'avant avec les nouveaux groupes |
| E3-5 | Exigences SDOC-SRS-1261 et suivantes (1260 est pris par E9-1) ; guide de déploiement (groupes, niveau Developer pour tous, client Keycloak). | | relu |

### E4 Commentaires partagés

| Id | Travail | Acceptation |
|---|---|---|
| E4-1 | Le relecteur commite et envoie ses commentaires (`can_send`, `send_queue.py`), seulement là où la garde E3-3 l'accepte. Un lecteur ne commente plus. | end2end : deux clones, le commentaire d'un relecteur arrive chez l'auteur |
| E4-2 | Fusion des commentaires : union par identifiant de commentaire dans `features/git_sync/merge3.py` et `blocks.py`, pour qu'un commentaire ne crée jamais de conflit avec la modification d'un nœud. Retrait du blocage du lecteur (`project_sync.py`). | unitaires de fusion ; end2end : commentaire et modification du même nœud, pas de fenêtre de fusion |
| E4-3 | Compteur de commentaires ouverts par document dans l'arbre du projet. | end2end |

### E5 Fonctions du poste

| Id | Travail | Acceptation |
|---|---|---|
| E5-1 | Accueil : oublier un projet (le dossier reste), changer de dossier (un clone existant de ce projet), fermer un projet ouvert. | end2end |
| E5-2 | Sélecteur de projet dans la barre latérale du poste (variante du sélecteur de `nav.js`, `_shared/nav.jinja.html` déjà approuvé par D-25). | end2end : passer d'un projet à l'autre sans l'accueil |
| E5-3 | Créer un projet (groupe Keycloak `/strictdoc/_platform/admins`) : dépôt GitLab sous la racine (`git_config/gitlab_service.py`), squelette de `strictdoc new`, premier envoi. L'écran donne la liste des groupes Keycloak à créer. | end2end avec un GitLab simulé |
| E5-4 | « Ce qui a changé depuis ma dernière mise à jour » : le commit d'avant chaque mise à jour est retenu dans le profil, et la comparaison D7 accepte la révision `previous`. Réutilise `project_comparison.py`. | end2end |

### E6 Versions par document (E-10)

| Id | Travail | Acceptation |
|---|---|---|
| E6-1 | `versioning.py` avec un préfixe de document ; `document_version.py` et `document_versions/service.py` pour les deux formes. | unitaires ; web inchangé pour les dépôts d'un document |
| E6-2 | Publication par document (`project_publish.py`, `publish_version.jinja.html`) : choix du document, publieur ou `OWNERS`, UID obligatoire. | end2end : publier `DOC/A1`, puis `DOC/A` |
| E6-2b | Web `/git` : « Version du document » publie `<UID>/<édition>`, la création d'une étiquette nue répond 410 ; anciennes étiquettes lisibles (ajout approuvé par l'utilisateur le 2026-12-15). | unitaires serveur ; end2end web si existant |
| E6-3 | Comparaison D7 par document et par édition ; anciennes étiquettes en lecture seule. | end2end `14_comparison` adapté |

### E7 Multi-projet (E-12, E-13)

| Id | Travail | Acceptation |
|---|---|---|
| E7-1 | Format `strictdoc_dependencies.json`, lecture et validation (`core/project_config.py`, nouveau module `features/dependencies/`). | unitaires |
| E7-2 | Récupération d'une édition : dépôt miroir dans le cache, extraction de l'étiquette avec `DesktopGitService.write_version_tree` (`git_access.py:562`). Web : la même chose avec `GitService` et `token_env`. | unitaires avec dépôts nus |
| E7-3 | Chargement en lecture seule, UID préfixés, relations `Parent` vers `ALIAS:UID` résolues dans `traceability_index_builder.py`. | intégration : la matrice montre le lien entre projets |
| E7-4 | Alerte de nouvelle édition et passage à l'édition suivante (E-13). | end2end : publier C en amont, le bandeau apparaît, le passage marque les liens suspects |
| E7-5 | Tableau de bord de l'accueil : non envoyés, fusion en attente, dernière édition, nouvelle édition d'une dépendance, commentaires ouverts. | end2end |
| E7-6 | Écran du poste et du web pour ajouter ou retirer une dépendance (projet amont, document par UID, édition suivie), réservé à l'administrateur du projet ; écrit `strictdoc_dependencies.json` par `with_dependency`/`without_dependency` (ajout approuvé par l'utilisateur le 2026-12-16). | end2end : ajouter puis retirer une dépendance |

### E8 Base de connaissances (E-11)

| Id | Travail | Acceptation |
|---|---|---|
| E8-1 | `kb_url` dans les réglages, `KbConfig` construite avec le jeton Keycloak (`ai_settings.py:432`, `features/kb/config.py`, `client.py`). | unitaires ; end2end avec un MCP simulé : une réponse cite sa source |

### E10 Clôture

| Id | Travail | Acceptation |
|---|---|---|
| E10-1 | Revue de traçabilité : chaque exigence nouvelle a ses tests (liste des fiches, E-15). | aucun trou |
| E10-2 | Documentation par `evo-writer` : guide, déploiement (Keycloak, groupes, niveau Developer, dépendances), `architecture/13-application-poste.md` et `INDEX.md`, puis `HISTORY.md` par le skill `history`. | relu |
| E10-3 | Campagne complète (`invoke check`, end2end, `.deb` par `invoke release-desktop`) et liste de l'essai manuel pour l'utilisateur. | résultats notés |

## 5. Composants partagés approuvés avec ce plan

| Fichier | Lot |
|---|---|
| `strictdoc/features/projects/dispatcher.py`, `portal.py`, `members_router.py`, `store.py`, `export/html/_static/nav.js`, `export/html/templates/_shared/nav.jinja.html`, `base.jinja.html` | E1, E3, E5 |
| `pyproject.toml`, `tasks.py`, `strictdoc/cli/main.py`, `strictdoc/core/project_config.py`, `core/traceability_index_builder.py`, `core/traceability_index.py`, `developer/desktop/build_onedir.py`, `CLAUDE.md` | E2, E7 |
| `docs/strictdoc_11_developer_guide.sdoc` (devient `.md`), `AGENTS.md`, `architecture/00-vue-ensemble.md`, `12-conventions-et-recettes.md`, `INDEX.md` | E2-6 (E-17) |
| `strictdoc/features/roles/*` (dont `middleware.py`, `principal.py`, `route_roles.py`, `roles.py`, `role_gating.js`) | E3 |
| `strictdoc/features/git_sync/merge3.py`, `blocks.py`, `strictdoc/features/comments/*` | E4 |
| `strictdoc/features/git_config/versioning.py`, `document_version.py`, `router.py`, `strictdoc/features/document_versions/*`, `diff_and_changelog` (gabarits déjà approuvés par D-41) | E6 |
| `strictdoc/features/hierarchy/*` | E7 |
| `strictdoc/features/page_view/*`, `features/html2pdf` (lecture des mesures) | E9 |
| `strictdoc/features/kb/*`, `features/llm/config.py` | E8 |
| Les 54 fichiers partagés et les 9 documents d'architecture du tableau 13 de l'inventaire E2-1 (`.claude/evolutions/fiches/E2-1.md`), approuvés par l'utilisateur le 2026-12-12 | E2 |
| `architecture/02-modele-sdoc-et-grammaire.md` et `tests/integration/self_testing/commands/passthrough/01_hello_world`, approuvés par l'utilisateur le 2026-12-12 (`.claude/evolutions/fiches/E2-6-decisions.md`) | E2-6 |
| `strictdoc/features/i18n/locales/fr/LC_MESSAGES/strictdoc.po` : chaque tâche y ajoute à la main ses propres entrées, sans `update_catalogs.py` (approuvé par l'utilisateur le 2026-12-12) | E3 à E10 |
| `strictdoc/server/app.py` (l. 169, 250-263) et `strictdoc/core/project_config.py` (`member_role` → `group_role`, l. 521-524), approuvés par l'utilisateur le 2026-12-13 | E3-4 |
| `strictdoc/features/roles/*` (seuils de rôle, garde, `role_gating.js`), approuvé par l'utilisateur le 2026-12-13 | E4 à E10 |
| `strictdoc/features/desktop/project_servers.py` (garde du projet passée à la synchronisation), approuvé par l'utilisateur le 2026-12-14 | E4 |
| `strictdoc/features/git_sync/sync_service.py` (identités des autres documents passées à la fusion), approuvé par l'utilisateur le 2026-12-14 | E4 |
| `strictdoc/export/html/generators/view_objects/document_screen_view_object.py` (UID du document passé à `latest_version_of_file`) et `strictdoc/features/html2pdf/changes.py` (barres de changement par édition de document), approuvés par l'utilisateur le 2026-12-15 | E6 |
| `strictdoc/features/project_index/` : `sidebar_tree.jinja.html` (menu de publication) et `sidebar_tree.js` (`mayMove` du publieur), et `document_context.jinja` (infobulle de l'en-tête quand le document a une édition), approuvés par l'utilisateur le 2026-12-15 | E6 |
| `strictdoc/features/git_config/git_service.py` (envoi d'une étiquette par son nom exact, étiquette vers un arbre, environnement Git pour la lecture d'une édition, retrait de `next_*_tag`), approuvé par l'utilisateur le 2026-12-15 | E6 |
| `strictdoc/core/transforms/update_requirement.py` (retirer une relation dont la cible amont manque), `strictdoc/export/html/renderers/markup_renderer.py` (`[LINK: ALIAS:UID]` vers une cible amont absente montré comme indisponible) et `strictdoc/server/project_context.py` (`write_document_to_file` refuse un document amont), approuvés par l'utilisateur le 2026-12-16 | E7 |
| `strictdoc/export/html/form_objects/requirement_form_object.py` (cible amont absente acceptée), `strictdoc/features/llm/assist/service.py` (`can_comment_node`), `strictdoc/export/html/templates/screens/document/document/action_list.jinja` (entrées d'écriture cachées sur un document amont) et `strictdoc/server/routers/main_router.py` (date d'un document amont jamais touchée, formulaire de grammaire refusé), approuvés par l'utilisateur le 2026-12-16 | E7 |
| `strictdoc/features/git_sync/router.py` et `strictdoc/server/app.py` (recherche des nouvelles éditions à l'ouverture et après une synchronisation web), `strictdoc/export/html/templates/base.jinja.html` (bandeau de nouvelle édition sur toutes les pages web), approuvés par l'utilisateur le 2026-12-16 | E7 |
| `sidebar_tree.jinja.html` (`features/project_index`, entrée « Dépendances » du menu), approuvé aussi pour E7 par l'utilisateur le 2026-12-17 | E7 |
| `strictdoc/features/git_config/git_service.py` (fin de `repository_root` sur un dossier absent ; lecture publique d'un fichier à une révision, partagée par le poste et le web), approuvé aussi pour E7 par l'utilisateur le 2026-12-17 | E7 |
| `strictdoc/export/html/templates/components/node/node_controls/index.jinja` (bouton « Réviseurs » caché sur un nœud amont), approuvé par l'utilisateur le 2026-12-17 | E7 |
| `strictdoc/backend/reqif/p01_sdoc/sdoc_to_reqif_converter.py` et `strictdoc/core/transforms/update_document_config.py` (défauts 2 et 4 de la revue E7), approuvés par le maître sur délégation de l'utilisateur le 2026-12-17 | E10 |
| `strictdoc/features/llm/assist/kb_support.py` (configuration lue une fois par commande, client refait quand la configuration change), approuvé par le maître sur délégation de l'utilisateur le 2026-12-17 | E8 |
| Fichiers du retrait du code mort laissé par E2 (liste fermée de la fiche E10-0) et la ligne `invoke lint` de `CLAUDE.md`, approuvés par le maître sur délégation de l'utilisateur le 2026-12-17 | E10 |

## 6. Vérification

- Chaque tâche : les tests de sa fiche, qui doivent échouer sans le changement, puis la revue `evo-reviewer`.
- Chaque lot : `invoke check`, end2end complet avec `--headless` comparé à la base de E0, `/code-review high`.
- Bout en bout (E10-3) : `.deb` installé, puis connexion, catalogue hors ligne, commentaire d'un relecteur reçu par un auteur, publication de `DOC/A1`, dépendance vers un autre projet avec une nouvelle édition détectée, réponse de la base de connaissances, vue A4 avec le même nombre de pages que le PDF.
- Le vrai profil (`~/.config`, `~/.cache`, `~/.local/share` StrictDoc) ne doit bouger pendant aucun test : contrôle par un relevé des fichiers et de leurs dates.

## 7. Risques

| Risque | Parade |
|---|---|
| Contrôle des rôles côté client contournable par `git` | risque accepté (E-05), écrit dans la section sécurité du guide |
| Keycloak refuse un port quelconque en boucle locale | E3-0 ; repli : ports fixes enregistrés |
| Suppression trop large (E2) | inventaire validé avant toute suppression ; `invoke check` à chaque étape |
| Collision d'UID entre projets | préfixe d'alias obligatoire (E-12) |
| Durée des suites end2end | `evo-runner` en tâche de fond, une fois par lot |

## Annexe A. Prompt de lancement (`developer/design/prompt_evolutions_poste.md`)

```text
Tu es l'agent maître du plan developer/design/plan_evolutions_poste.md.
Commence par la déclaration de conformité à AGENTS.md et au SDG.

Lis le plan (sections 2, 3 et le lot en cours), puis
developer/tasks/20261211_desktop_evolutions/Context.md et .claude/sprints.json.
Reprends au premier lot non terminé.

Règles :
- Tu n'écris pas de code et ne lis aucun fichier source en entier.
- Chaque agent est neuf : Agent(subagent_type="evo-designer" | "evo-coder" |
  "evo-reviewer" | "evo-runner" | "evo-writer"). Jamais de SendMessage pour
  relancer un agent, jamais de fork. Tu passes à un agent le chemin de sa
  fiche et rien de ton raisonnement.
- Cycle d'une tâche : section 3.2. Fiches, rapports, revues et runs dans
  .claude/evolutions/.
- Les fichiers partagés modifiables sont ceux de la section 5. Tout autre
  fichier partagé : arrête-toi et demande.
- Aucun marqueur @relation (E-02).
- Le SDG ne change que dans la tâche E2-6 (E-17), confiée à evo-writer.
  Après E2-6, son chemin est docs/strictdoc_11_developer_guide.md.
- Mets sprints.json à jour à chaque changement de statut (doing, done avec
  résumé) et tiens Context.md à jour.
- Fin de lot : evo-runner (invoke check, end2end --headless comparé à la base),
  /code-review high, corrections, commit unique au format Conventional
  Commits, poussée sur origin et fork, compte rendu à l'utilisateur.
- Arrête-toi aux points de la section 3.5. Ailleurs, n'attends pas de
  validation.
- Ce qui n'a pas pu être vérifié va dans Context.md et dans la mémoire
  « unverified-items ».
```
