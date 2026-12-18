# Prompt de reprise : application poste sous Windows (MSI)

Ce prompt reprend, sous Windows, la mise au point du paquet MSI de
l'application poste. Le contexte est dans
`developer/design/handoff_windows_msi.md`.

## Utilisation

1. Sur le poste Windows, dans le clone du dépôt : `git fetch origin`, puis
   `git switch feature/desktop-evolutions` et `git pull`.
2. Ouvrir une session Claude Code à la racine du clone.
3. Coller le prompt ci-dessous. Il sert aussi à chaque reprise.

## Prompt

```text
Commence par la déclaration de conformité à AGENTS.md et au SDG.

Tu reprends la mise au point de l'application poste StrictDoc sous Windows :
la construction PyInstaller, le paquet MSI (WiX 5) et le lancement de
l'application installée. Lis d'abord
developer/design/handoff_windows_msi.md en entier, puis
developer/desktop/windows/README.md. Crée
developer/tasks/20261211_desktop_evolutions/Context.md s'il manque (Git
l'ignore) et tiens-y le journal de cette mise au point.

Vérifie que la branche est feature/desktop-evolutions et qu'elle est à jour
avec origin (git status, git log --oneline -5).

L'application installée ne démarre pas, et l'erreur n'a pas encore été
relevée. Commence par la section « Première action » du handoff : vérifie
que le binaire installé contient le commit 56c326da1, puis lance
strictdoc.exe --debug desktop depuis une console et montre-moi l'erreur
complète avant de corriger quoi que ce soit.

Ensuite, pour chaque erreur :
- trouve la cause dans le code et explique-la en deux ou trois phrases ;
- corrige au plus près : de préférence dans developer/desktop ou
  strictdoc/features/desktop. Demande mon accord avant de toucher un
  composant partagé ;
- ajoute un test quand le correctif touche du code Python, et lance les
  tests dans Docker (developer/docker_tests/run_tests.ps1), jamais sur
  l'hôte ;
- reconstruis (complète si le code Python a changé, sinon
  -SkipApplicationBuild), puis relance l'application ;
- note l'erreur et le correctif dans Context.md ;
- fais un commit par correctif (invoke lint d'abord) et pousse-le sur
  origin et fork.

Quand la fenêtre s'ouvre sur l'écran d'accueil, déroule le scénario d'essai
du README Windows avec moi, remplis le tableau « What to report », puis mets
le README à jour avec ce qui a été vérifié.

Respecte les règles de la section « Règles à respecter » du handoff. Aucun
secret dans une sortie, un journal ou un fichier.
```
