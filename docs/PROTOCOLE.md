# Protocole d'évaluation de BLACKBOX (pré-enregistré)

Ce protocole a été écrit **avant** l'implémentation du moteur et versionné dans Git
(premier commit). Toute modification ultérieure doit apparaître dans l'historique.

## 1. Objets de l'expérience

| Composant | Dossier | Rôle | Peut lire |
|-----------|---------|------|-----------|
| Application testée (SUT) | `sut/` | Application Flask + SQLite avec 10 défauts injectés | elle-même |
| Spécification publique | `spec/SPEC.md`, `targets/booking.toml` | Critères d'acceptation AC-01…AC-14 | tous |
| Moteur | `blackbox/` | Explore, génère, exécute, juge, rapporte | spec + HTTP vers la SUT |
| Jeu de référence | `reference/` | Défauts cachés D01…D10 | évaluateur uniquement |
| Évaluateur | `evaluation/` | Confronte les sorties du moteur à la référence | tout |

**Isolation** : le moteur installe un hook d'audit (`sys.addaudithook`) qui interdit
`open`, `os.listdir`, `os.scandir` et `import` sur `sut/`, `reference/` et `evaluation/`,
ainsi que toute connexion socket vers une adresse non-loopback. Le navigateur Playwright
bloque toute requête hors `127.0.0.1`/`localhost`. Une violation interrompt l'exécution.

## 2. Définitions

- **Scénario** : suite d'étapes déterministes (DSL JSON) + vérifications liées à un critère AC.
- **Exécuté** : scénario arrivé au bout avec un verdict `passed` ou `failed`.
- **Non exécuté** : `error` (exception, sélecteur introuvable, timeout), `inconclusive`
  (précondition non remplie, ex. la réservation initiale a été refusée) ou `skipped` (budget).
- **Bug confirmé** : violation d'un oracle *strict* (critère AC explicite) reproduite à
  l'identique dans **toutes** les rejouées (2 rejouées par défaut, chacune dans un
  environnement neuf : nouveau processus serveur, nouvelle base SQLite, nouveaux contextes navigateur).
- **Suspicion** : violation non reproduite à chaque rejouée, ou issue d'un oracle *heuristique*
  (erreur console JS, lien cassé, réponse lente). Jamais comptée comme bug confirmé.

## 3. Attribution (vérité terrain) — réalisée par l'évaluateur seul

Pour chaque bug confirmé, le moteur génère un test pytest de régression. L'évaluateur l'exécute :

1. sur la version boguée (`SUT_FIXES` vide) → doit **échouer** ;
2. sur la version entièrement corrigée (`SUT_FIXES=all`) → doit **passer** ;
3. avec **un seul** correctif `SUT_FIXES=Dk` → le constat est attribué à Dk s'il passe.

- **Vrai positif (VP)** : constat confirmé attribué causalement à un défaut Dk.
- **Faux positif (FP)** : constat confirmé non attribuable (test qui passe sur la version
  boguée, ou qui échoue encore sur la version corrigée). Un FP peut être un bug réel non
  référencé : il est listé pour tri manuel, mais compté FP dans les métriques.
- **Doublon** : VP attribué à un défaut déjà trouvé par un autre constat.
- Contrôle secondaire : correspondance par signature (critère AC + endpoint) avec
  `reference/defects.json`, et accord signature/causalité.

## 4. Métriques

- Rappel = défauts distincts retrouvés (confirmés, attribués) / 10
- Précision = VP / constats confirmés
- Nombre de faux positifs, de doublons, de suspicions (et leur correspondance éventuelle)
- Scénarios générés / exécutés / non exécutés (avec raison)
- Validité des tests de régression = tests (échec boguée ∧ succès corrigée) / tests générés
- Déterminisme : empreinte SHA-256 du plan de scénarios identique entre deux générations de même graine
- Durée totale

## 5. Critères de réussite de la V1

| ID | Critère | Seuil |
|----|---------|-------|
| C1 | Rappel (confirmés) | ≥ 7/10 |
| C2 | Précision des bugs confirmés | ≥ 0,90 |
| C3 | Violations d'isolation | 0 |
| C4 | Scénarios avec statut final et raison | 100 % |
| C5 | Validité des tests de régression | ≥ 90 % |
| C6 | Déterminisme du plan (même graine) | empreintes identiques |
| C7 | Durée d'une expérience complète | < 15 min |

## 6. Déroulé d'une expérience

1. `git status` propre ; le hash du commit est enregistré dans les résultats.
2. Moteur : `python -m blackbox run --target targets/booking.toml --seed 42 --out runs/<id>`.
3. Évaluateur : `python -m evaluation.evaluate runs/<id>`.
4. Le rapport `runs/<id>/evaluation/report.md` est archivé dans `docs/experiments/`.

`python -m evaluation.experiment --seed 42` enchaîne les étapes 2 à 4 et le contrôle de déterminisme.

## 7. Biais connus (à lire avant d'interpréter les chiffres)

- **Fuite humaine** : la même personne (ici l'assistant IA) a écrit les défauts et le moteur.
  Le moteur ne lit jamais la référence, mais ses stratégies (valeurs limites, relations
  d'intervalles, IDOR, injection) ont été choisies en connaissant la nature des défauts.
  Le rappel mesuré est donc une **borne optimiste**. Une vraie mesure de généralisation exige
  des défauts écrits par un tiers ou par mutation automatique (voir « Suite » dans le README).
- Une seule application, un seul jeu de 10 défauts : pas de significativité statistique.
