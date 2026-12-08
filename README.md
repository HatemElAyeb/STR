# AI Smart Airport — Projet STR

Gestion intelligente des correspondances : modèle ML entraîné, application Python concurrente et distribuée, moniteur de portes, sémaphore de bus, étude RM/DM/EDF et démonstration POSIX native.

## Démarrage

Python 3.10+ avec Tkinter pour l'interface. L'application, l'apprentissage et les tests utilisent uniquement la bibliothèque standard. Depuis ce dossier :

```powershell
python -m airport gui
```

Ou lancer la démonstration en console :

```powershell
python -m airport demo --delay 25 --queue 150 --policy EDF
python -m airport demo --delay 25 --queue 150 --policy RM --fixed
```

Les ports TCP locaux sont choisis automatiquement. Les trois processus s'arrêtent à la fin de chaque scénario. Le premier lancement entraîne le modèle si nécessaire. Le délai est exprimé en minutes ; la file est un nombre de personnes. Le modèle a été entraîné sur des retards de 0 à 45 minutes et des files de 0 à 180 personnes ; les prédictions au-delà sont des extrapolations.

## Reproduire les résultats

```powershell
python -m airport train
python -m airport experiments
python -m unittest discover -s tests -v
python scripts/build_deliverables.py
```

Seule la génération du PDF nécessite ReportLab : `python -m pip install reportlab`. Le script utilise aussi le dossier `vendor` lorsqu'il existe dans cet espace de travail. L'archive de livraison ne contient pas ces bibliothèques.

Les résultats bruts sont dans `artifacts/`. Les livrables lisibles sont dans `livrables/` : rapport PDF, version HTML et présentation autonome. Ouvrir la présentation dans un navigateur ; utiliser les flèches du clavier.

## POSIX natif sous Linux / WSL

```sh
cc -std=c11 -Wall -Wextra -Werror -pthread native/airport_posix.c -o airport_posix
./airport_posix
```

Ce complément vérifie nativement `pthread_create/join`, le moniteur mutex/condition, `sem_wait/post` et les activations périodiques à horloge monotone. Il s'exécute séparément de l'intégration Python/TCP. L'application Python est utilisable sous Windows sans compilateur C.

## Structure

| Fichier | Fonction |
|---|---|
| `airport/ml.py` | Générateur déterministe, séparation apprentissage/test, régression logistique et mesures |
| `airport/scheduler.py` | Simulation préemptive RM/DM/EDF, analyse des temps de réponse et demande EDF |
| `airport/resources.py` | Moniteur de portes, sémaphore compteur et expérience de concurrence |
| `airport/network.py` | Nœuds Flight/Passenger, Decision et AI sur TCP |
| `airport/periodic.py` | Observateurs périodiques avec jitter et échéances mesurés |
| `airport/ui.py` | Démonstration interactive Tkinter |
| `native/airport_posix.c` | Vérification POSIX en C |
| `tests/test_system.py` | Tests de propriétés temporelles, exclusion et intégration réelle |
| `scripts/build_deliverables.py` | Rapport, chronogrammes et présentation à partir des mesures |

## Interprétation

Les temps du simulateur sont des millisecondes logiques sur un processeur abstrait préemptif. Les durées TCP et d'inférence sont mesurées sur l'ordinateur. Les budgets C du simulateur sont des paramètres pédagogiques, pas des WCET certifiés du code Python. Le système d'exploitation ordinaire et le GIL ne fournissent pas de garantie de temps réel dur.

Les trois vols d'un snapshot forment un lot ; les portes restent réservées pendant son traitement puis sont libérées. Ce modèle ne simule pas toute la durée d'occupation d'une porte par un avion. L'IA choisit la priorité des travaux souples et le mode d'assistance ; elle ne change pas les priorités des tâches critiques. Le rejeu compare les deux ordres sur les mêmes travaux et les mêmes coûts.

Le rapport s'appuie sur les documents de cours fournis par l'utilisateur. Avant remise : lire les limites et préparer la démonstration décrite dans le rapport.

## Membres du groupe

- Yassine Youssfi
- Hatem El Ayeb
- Mohamed Rayen Mbarki
- Abderrahmen Zitouni
- Mohamed Hedi Zadem
- Yessin Allouch
