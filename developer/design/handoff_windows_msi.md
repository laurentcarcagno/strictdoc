# Reprise : application poste sous Windows (MSI)

Ce document sert à reprendre, dans une session Claude Code ouverte sous
Windows, la mise au point du paquet MSI de l'application poste de travail.
Les sessions précédentes tournaient sous Linux : elles n'ont jamais pu lancer
la construction ni l'application sous Windows. Le prompt de reprise est dans
`developer/design/prompt_windows_msi.md`.

## Où en est le travail

- Branche : `feature/desktop-evolutions`. Elle est poussée sur `origin` et
  `fork`.
- La construction tourne sous Windows : PyInstaller produit le dossier de
  l'application, puis WiX produit le MSI.
- L'installation passe sans droits d'administrateur.
- Le lancement échoue encore. L'erreur actuelle n'a pas été relevée : c'est
  la première chose à faire (voir « Première action »).

Commits de cette mise au point, du plus ancien au plus récent :

| Commit | Objet |
|---|---|
| `21ad601e5` | `build_windows_msi.ps1` et `strictdoc-desktop.wxs` (WiX 5) |
| `4506c1510` | le script vérifie le SDK .NET avant la construction |
| `158aba8a7` | installation dans `%LOCALAPPDATA%\Programs\StrictDoc`, sans admin |
| `56c326da1` | `Parallelizer.create()` : plus de « fork » dans un binaire figé sous Windows |

## Erreurs déjà corrigées

1. « dotnet not found ». WiX 5 s'installe comme outil .NET. Il faut le SDK
   .NET 6 ou plus récent : `winget install Microsoft.DotNet.SDK.8`, puis une
   nouvelle fenêtre PowerShell.
2. L'installation du MSI demandait les droits d'administrateur. Le paquet est
   `Scope="perUser"`, mais il visait `ProgramFiles6432Folder`. Windows
   Installer ne redirige ce dossier vers `%LOCALAPPDATA%\Programs` que pour un
   paquet à double usage (ALLUSERS=2, MSIINSTALLPERUSER=1). Le `.wxs` nomme
   maintenant `LocalAppDataFolder\Programs\StrictDoc` en clair.
3. Au lancement : `ValueError: cannot find context for 'fork'`, levée par
   `strictdoc\helpers\parallelizer.py`. Un binaire figé imposait la méthode
   de démarrage « fork », qui n'existe pas sous Windows. Correctif :
   `Parallelizer.create()` rend un `NullParallelizer` quand le binaire est
   figé et que « fork » manque. Les tâches tournent alors dans le processus
   principal. Un test unitaire couvre ce cas
   (`test_frozen_binary_without_fork_runs_tasks_in_process`).
   `parallelizer.py` est du code partagé hérité de StrictDoc. L'utilisateur
   doit encore valider ce changement (règle d'AGENTS.md sur les composants
   partagés).

Il n'est pas vérifié que le MSI installé après le correctif 3 venait d'une
construction complète, sans `-SkipApplicationBuild`. Le correctif porte sur
du code Python : seule une construction complète l'embarque. C'est la
première hypothèse à écarter.

## Première action : relever l'erreur

`strictdoc-desktop.exe` n'a pas de console. Son point d'entrée
(`developer\desktop\strictdoc_desktop_entry.py`) envoie la sortie standard
et la sortie d'erreur vers le périphérique nul : une erreur au lancement ne
laisse aucune trace. Pour la voir, lancer le programme en ligne de commande,
qui garde sa console, depuis le dossier d'installation :

```powershell
cd $env:LOCALAPPDATA\Programs\StrictDoc
.\strictdoc.exe --version
.\strictdoc.exe --debug desktop
.\strictdoc.exe --debug desktop --no-window
```

`--debug` se place avant la commande. `--no-window` démarre le serveur sans
fenêtre et affiche son URL : il sépare un problème de serveur d'un problème
de fenêtre (WebView2, pythonnet).

Vérifier aussi que le binaire installé contient le correctif 3 :

```powershell
git log --oneline -1
Get-Item $env:LOCALAPPDATA\Programs\StrictDoc\strictdoc.exe |
    Select-Object LastWriteTime
```

## Comment la construction est faite

1. `build_windows_msi.ps1` (racine du dépôt) appelle
   `developer\desktop\windows\build_installer.ps1 -SkipInstaller`.
2. `build_installer.ps1` crée un environnement virtuel avec `py -3.12`, puis
   lance `developer\desktop\build_onedir.py --platform win64` (PyInstaller,
   un dossier). Il télécharge aussi les outils embarqués : Chrome sans
   interface, chromedriver, html2pdf4doc et MinGit. Leurs sommes SHA-256
   sont dans `developer\desktop\bundled_tools.json`.
3. Le dossier de l'application est `build\windows\application`, avec deux
   programmes :
   - `strictdoc.exe` : la ligne de commande, avec console, point d'entrée
     `strictdoc\cli\main.py` ;
   - `strictdoc-desktop.exe` : sans console, point d'entrée
     `developer\desktop\strictdoc_desktop_entry.py`, qui lance
     `strictdoc desktop`.
4. WiX 5 s'installe comme outil .NET local dans `build\windows\wix`. Il
   compile `developer\desktop\windows\strictdoc-desktop.wxs` en
   `build\windows\dist\strictdoc-desktop-<version>.msi`.

Commandes :

```powershell
# Construction complète (obligatoire après un changement du code Python).
powershell -ExecutionPolicy Bypass -File .\build_windows_msi.ps1
# Seulement le MSI, avec le dossier de l'application déjà construit.
powershell -ExecutionPolicy Bypass -File .\build_windows_msi.ps1 -SkipApplicationBuild
# Installation avec journal, puis désinstallation.
msiexec /i build\windows\dist\strictdoc-desktop-0.30.2.msi /l*v install.log
msiexec /x build\windows\dist\strictdoc-desktop-0.30.2.msi
```

Le numéro de version ne change pas d'une construction à l'autre. Si Windows
refuse de réinstaller, désinstaller d'abord.

Pour aller plus vite, lancer `build\windows\application\strictdoc.exe`
directement, sans passer par le MSI. Le MSI ne compte que pour les essais
d'installation.

## Pistes à vérifier si l'erreur est nouvelle

Ce sont des hypothèses, aucune n'a été observée :

- `multiprocessing.freeze_support()` est appelé dans `strictdoc\cli\main.py`
  après la lecture des arguments. Pour un exécutable PyInstaller, la
  documentation demande de l'appeler en tout premier. Ce n'est pas gênant
  tant qu'aucun processus enfant n'est lancé, ce qui est le cas depuis le
  correctif 3.
- Fenêtre : sous Windows, pywebview utilise le moteur `edgechromium`
  (`strictdoc\features\desktop\window.py`). Il a besoin de pythonnet
  (module `clr`) et du runtime WebView2. Les DLL de pythonnet doivent être
  dans le dossier PyInstaller.
- Modules chargés à l'exécution par `importlib`, que PyInstaller ne voit pas
  (liste `_HIDDEN_IMPORTS` de `developer\desktop\build_onedir.py`). Une
  `ModuleNotFoundError` se corrige là.
- Données manquantes (gabarits Jinja, ressources) : vérifier les
  `--add-data` de `build_onedir.py`.
- Outils embarqués (Git, html2pdf4doc) :
  `strictdoc\features\desktop\bundled_tools.py` cherche le dossier `tools`
  à côté de l'exécutable.
- Dossiers de l'utilisateur : `platformdirs`
  (`strictdoc\features\desktop\paths.py`). Sous Windows, la configuration va
  dans `%LOCALAPPDATA%\StrictDoc`.

## Règles à respecter

- Commencer par la déclaration de conformité à `AGENTS.md` et au SDG
  (`docs\strictdoc_11_developer_guide.md`, en lecture seule).
- Tests sur un poste Windows : dans Docker, jamais sur l'hôte (la protection
  du poste prend les processus de test pour une attaque) :
  `powershell -File developer/docker_tests/run_tests.ps1 invoke test-unit`.
  Les essais de l'application construite (`strictdoc.exe`, MSI) se font sur
  l'hôte : ce sont eux qu'on met au point.
- Pas de test jetable : un correctif de code s'accompagne d'un test
  unitaire, d'intégration ou de bout en bout.
- `invoke lint` avant chaque commit. Sous Windows, le lancer dans Docker si
  l'hôte le bloque.
- Commits : types `chore`, `ci`, `docs`, `feat`, `fix`, `perf`,
  `refactor`, `release`, `test`, sans « ! ». Un commit par correctif,
  poussé sur `origin` et sur `fork`.
- Avant de changer un composant partagé (hors `strictdoc\features\desktop`
  et `developer\desktop`), demander l'accord de l'utilisateur.
- Aucun secret (mot de passe, jeton, code) dans une sortie, un journal ou un
  fichier.
- Ne jamais ajouter au dépôt `.claude\sprints.json`, `HISTORY.md`,
  `developer\design\plan_application_poste.md` ni
  `retrait-rst-decisions*.md`.
- Ne modifier, dans `developer\tasks\20261211_desktop_evolutions\`, que
  `Context.md`. Y noter chaque erreur relevée et son correctif. Git ignore
  ce fichier : il n'existe pas dans un nouveau clone. Le créer s'il manque,
  avec un renvoi vers ce handoff.
- Appliquer `developer\skills\humanizer\SKILL.md` à la prose des commits et
  des documents.

## Ce qui reste à faire une fois l'application lancée

Dérouler le scénario d'essai de `developer\desktop\windows\README.md`
(section « Test scenario ») et remplir le tableau « What to report ». Le
README dit encore que les scripts n'ont jamais tourné sous Windows : le
mettre à jour avec ce qui a été vérifié.
