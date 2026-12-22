# BLACKBOX — découverte automatique de bugs sur une application locale

BLACKBOX explore une application web avec Playwright. À partir des parcours qu'il découvre, il
génère des scénarios de test, les exécute chacun dans un environnement neuf et juge les
résultats selon des critères d'acceptation explicites. Il rejoue ensuite chaque échec pour
distinguer un **bug confirmé** d'une simple **suspicion**, puis produit pour chaque bug
confirmé un test de régression pytest qui le reproduit.

L'outil est livré avec **RésaLocale**, une application de réservation de démonstration qui
contient **10 défauts injectés**. Un **évaluateur** séparé mesure ce que le moteur retrouve.

> Protocole et critères de réussite : [`docs/PROTOCOLE.md`](docs/PROTOCOLE.md), écrits et
> commités **avant** le code (premier commit Git).
> Résultats de la première expérience : [`docs/experiments/`](docs/experiments/).

## Séparation stricte des composants

```
spec/SPEC.md            spécification publique : critères d'acceptation AC-01…AC-14
targets/booking.toml    comment lancer la cible + paramètres chiffrés de la spec
sut/                    application testée (Flask + SQLite), défauts commutables par SUT_FIXES
blackbox/               moteur : ne connaît que spec + targets + ce qu'il observe en HTTP
reference/              vérité terrain (défauts D01…D10) — lue par l'évaluateur seulement
evaluation/             évaluateur : confronte les sorties du moteur à la référence
tests/                  tests du moteur (isolation, oracles, DSL)
reference/tests/        preuve que chaque défaut existe et que son correctif le supprime
runs/                   sorties des exécutions (ignoré par Git)
docs/experiments/       rapports d'expériences archivés
```

**Le moteur ne peut pas lire les réponses cachées.** `blackbox/guard.py` installe un hook
d'audit Python (`sys.addaudithook`), qu'on ne peut pas retirer, qui lève `IsolationViolation`
dans chacun de ces cas :
- ouverture, listage ou import de `sut/`, `reference/` ou `evaluation/` ;
- lancement d'un sous-processus visant `reference/` ou `evaluation/` ;
- connexion socket vers une adresse non-loopback, donc **aucun service externe**.

Le navigateur Playwright bloque de son côté toute requête hors `127.0.0.1`/`localhost`.
Le moteur lance l'application comme une boîte noire (`python -m sut`, d'après `targets/booking.toml`)
et ne lit jamais son code. `tests/test_isolation.py` vérifie toutes ces interdictions.

## Installation (Windows / PowerShell)

```powershell
cd C:\Users\HP\projects\blackbox
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt   # versions exactes, Python 3.11
.\.venv\Scripts\python.exe -m playwright install chromium
```

Sous Linux ou macOS, remplacez `.\.venv\Scripts\python.exe` par `.venv/bin/python`.
Dans la suite, `python` désigne l'interpréteur du venv (`.\.venv\Scripts\Activate.ps1`).

## Lancer l'application de démonstration

```powershell
python -m sut --port 5000 --db resalocale.db          # version boguée (10 défauts)
$env:SUT_FIXES="all"; python -m sut --port 5001 --db fixed.db; Remove-Item Env:SUT_FIXES   # version corrigée
$env:SUT_FIXES="D04,D07"; python -m sut --port 5002 --db partial.db                        # correctifs choisis
```

Ouvrez ensuite <http://127.0.0.1:5000>. La page « Aide » documente les règles et l'API JSON.

## Lancer les tests

```powershell
python -m pytest                       # tout : moteur + isolation + vérité terrain (≈ 10 s)
python -m pytest tests                 # moteur et isolation seulement
python -m pytest reference/tests       # chaque défaut présent en version boguée, absent une fois corrigé
```

## Lancer le moteur, l'évaluateur, une expérience

```powershell
# Moteur seul : exploration → scénarios → exécution isolée → confirmation → régression → rapport
python -m blackbox run --target targets/booking.toml --seed 42 --out runs/essai

# Options : --replays 2 (rejouées de confirmation)  --fuzz-examples 60 (Hypothesis, 0 = désactivé)
#           --max-scenarios N (budget ; le reste est marqué « skipped »)  --plan-only  --headed

# Évaluateur (seul lecteur de reference/)
python -m evaluation.evaluate runs/essai

# Expérience complète selon le protocole : moteur + contrôle de déterminisme + évaluation + archivage
python -m evaluation.experiment --id EXP-002 --seed 42
```

### Rejouer les tests de régression générés

```powershell
python -m pytest -c runs/essai/regression/pytest.ini runs/essai/regression        # échouent : défauts présents
$env:SUT_FIXES="all"; python -m pytest -c runs/essai/regression/pytest.ini runs/essai/regression; Remove-Item Env:SUT_FIXES   # passent
```

Chaque test contient en docstring le constat, l'attendu, l'observé et les étapes de reproduction.
Il relance un serveur neuf et rejoue le scénario. Pour en faire un test permanent du projet,
copiez-le avec `model.json` et `conftest.py` dans un dossier de tests suivi par Git.

## Ce que fait le moteur

1. **Exploration** (`explorer.py`) : parcours en largeur des liens, relevé des formulaires
   (champs, types, `min`/`max`), inscription automatique, réservation nominale (pour découvrir
   la page de détail et l'annulation), écoute du trafic `fetch`/XHR, lecture de la documentation
   d'API affichée, découverte d'une collection JSON de ressources (capacité, prix). Le résultat
   est enregistré dans `model.json`.
2. **Génération** (`generator.py`) : 54 scénarios pour cette cible, chacun activé seulement si
   l'exploration a trouvé le parcours qu'il exige. Stratégies : parcours nominaux, valeurs limites
   (durée, capacité, dates passées avec contournement de la validation navigateur), relations
   d'intervalles d'Allen, prix et remises, réutilisation de code, annulation puis nouvelle
   réservation, accès croisés entre comptes (IDOR), injection de balisage, authentification,
   comptes, entrées malformées. Les dates sont relatives (`$today+N`) et le plan est déterministe
   pour une graine donnée (empreinte SHA-256).
3. **Exécution isolée** (`executor.py`) : chaque exécution démarre un **nouveau processus
   serveur** sur un port libre, avec une **nouvelle base SQLite** temporaire et un nouveau
   contexte navigateur par acteur.
4. **Oracles** (`oracles.py`) : chaque vérification renvoie à un critère AC de la spec. Toute
   réponse 5xx viole AC-01. Une vérification sur une étape jamais atteinte est déclarée
   *inconclusive*, pas *failed*.
5. **Confirmation** : chaque échec est rejoué 2 fois en environnement neuf. Le bug n'est
   **confirmé** que si la même vérification échoue à chaque fois. Sinon il reste une **suspicion**.
   Les signaux heuristiques (erreurs JavaScript, liens cassés, étapes de plus de 3 s) ne
   produisent jamais que des suspicions.
6. **Hypothesis** (`fuzz.py`) : recherche par propriétés sur l'API (une propriété par critère).
   Chaque contre-exemple réduit devient un scénario et passe par la même confirmation.
7. **Régression** (`regression.py`) : un test pytest par bug confirmé.
8. **Rapport et journal** : `engine_report.md`, `findings.json`, `results.json`, journal
   horodaté `journal.jsonl`, base `blackbox.db` (tables `journal`, `scenarios`, `executions`,
   `findings`) et journaux serveur par exécution dans `server_logs/`.

## Ce que fait l'évaluateur

Pour chaque bug confirmé, il **exécute** le test de régression (il n'affirme rien sans l'avoir lancé) :
1. sur la version boguée, où le test doit échouer ;
2. sur la version corrigée (`SUT_FIXES=all`), où il doit passer ;
3. avec **un seul** correctif `SUT_FIXES=Dk` : si le test passe, le constat est attribué
   causalement à Dk.

Un constat est un vrai positif s'il est attribué à un défaut. Il est compté comme doublon si ce
défaut avait déjà été retrouvé, et comme faux positif sinon (avec la raison). L'évaluateur
calcule le rappel, la précision, les scénarios non exécutés, la validité des tests de régression,
le déterminisme et la durée, puis rend un verdict sur les critères C1 à C7.

## Résultats mesurés

Même graine (42), même machine. Les rapports complets sont dans `docs/experiments/`.

| Mesure | EXP-001 (commit `891bc3d`) | EXP-002 (commit `c6f5d58`) |
|---|---|---|
| Défauts retrouvés (confirmés, attribués causalement) | 10/10 | 10/10 |
| Bugs confirmés rapportés | 27 | 27 |
| Vrais positifs, dont doublons | 25 (15) | 27 (17) |
| **Faux positifs** | **2** | **0** |
| Précision | 0,93 | 1,00 |
| Suspicions | 0 | 0 |
| Scénarios (générateur + Hypothesis) | 60 (54 + 6) | 60 (54 + 6) |
| Scénarios non exécutés | 0 | 0 |
| Tests de régression valides | 25/27 | 27/27 |
| Plan déterministe | identique | identique |
| Durée totale | 10,2 min | 9,9 min |
| Critères C1 à C7 | 7/7 atteints | 7/7 atteints |

**Ce qu'EXP-001 a révélé.** Les 2 faux positifs (F-008, F-010) étaient un bug *du moteur* :
l'oracle de prix exigeait la création d'une ressource, alors qu'un devis `GET /api/quote` n'en
crée jamais. Les deux constats étaient donc « confirmés » pour une mauvaise raison. L'évaluateur
les a rejetés parce que leur test de régression échouait aussi sur la version corrigée. Le
correctif (commit `c6f5d58`, avec un test unitaire) a été validé par une nouvelle expérience
complète, EXP-002, et non par simple affirmation. EXP-001 est conservée telle quelle dans l'historique.

Les doublons sont attendus : par exemple, D10 (erreur 500) se manifeste sur 4 points d'entrée.
Dans 2 cas sur 27, la signature (critère + endpoint) ne correspond pas à l'attribution causale.
L'annulation par un tiers est en effet constatée via `GET /api/reservations/<id>`, qui révèle
le statut « cancelled ». L'attribution causale les rattache correctement à D07.

Ce que Hypothesis a apporté seul : en 60 exemples par propriété, il a retrouvé D02, D03, D04
et D10. Il n'a pas trouvé D09 (date passée), que seuls les scénarios générés détectent.

## Dépannage

| Symptôme | Que faire |
|---|---|
| `Executable doesn't exist` | `python -m playwright install chromium` |
| `contient déjà une exécution` | Choisir un autre `--out` : deux exécutions ne se mélangent jamais |
| `est déjà archivée` | Choisir un autre `--id` : les expériences de `docs/experiments/` ne sont jamais remplacées |
| Code de sortie 2, « aucun scénario n'a pu être exécuté » | Lire `runs/<id>/journal.jsonl` et `server_logs/` : la cible ou le navigateur ne démarre pas |
| Moins de bugs que prévu avec le moteur seul | Vérifier que `SUT_FIXES` n'est pas resté défini dans le terminal |
| Constats tous en suspicion | `--replays 0` ne confirme rien ; garder au moins 1 rejeu |

## Limites et biais (à lire avant d'interpréter les chiffres)

- **Fuite humaine, le biais principal.** Le même auteur (un assistant IA) a écrit les défauts
  et le moteur. Le moteur ne lit jamais `reference/`, ce que la garde garantit techniquement,
  mais ses stratégies ont été conçues en connaissant la *nature* des défauts : valeur limite
  « capacité + 1 », relation d'intervalle « englobante », annulation par un tiers, etc.
  Un rappel de 10/10 est donc une **borne optimiste**. Il montre que la chaîne fonctionne de
  bout en bout, pas que le moteur généralise.
- Les stratégies du générateur restent liées au domaine de la réservation : deux champs date,
  une quantité, un code. Sur une autre application, seules l'exploration, l'exécution, la
  confirmation, Hypothesis et l'évaluation se transposeraient telles quelles.
- L'API de RésaLocale est à état, ce qui empêche parfois Hypothesis de réduire un
  contre-exemple jusqu'au minimum (réduction « Flaky »). Le moteur conserve alors le plus petit
  échec effectivement observé.
- Une application, 10 défauts, une graine : aucune significativité statistique.

## Suite proposée (V2)

1. **Défauts écrits par un tiers** ou **mutations automatiques** du code de `sut/` (mutmut ou
   équivalent), inconnus de l'auteur du moteur. C'est la seule vraie mesure de généralisation.
2. Plusieurs graines et plusieurs applications cibles, avec des intervalles de confiance.
3. Génération de scénarios à partir de la spec par un LLM (sous la même garde d'isolation),
   comparée aux stratégies écrites à la main.
4. Machine à états Hypothesis (`RuleBasedStateMachine`) pour les séquences
   réserver / annuler / réserver.
5. Minimisation automatique des étapes de reproduction (delta debugging).
