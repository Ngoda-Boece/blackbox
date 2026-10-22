# Évaluation de l'exécution EXP-001

Commit `891bc3d` (arbre modifié), graine 42. Durée moteur 296 s, évaluation 310 s.

## Critères de réussite (pré-enregistrés)

| ID | Critère | Mesure | Verdict |
|---|---|---|---|
| C1 | Rappel (confirmés) ≥ 7/10 | 10/10 | ✅ atteint |
| C2 | Précision ≥ 0,90 | 0.93 | ✅ atteint |
| C3 | 0 violation d'isolation | 0 | ✅ atteint |
| C4 | 100 % des scénarios avec statut final et raison | 60/60 | ✅ atteint |
| C5 | Validité des tests de régression ≥ 90 % | 93% (25/27) | ✅ atteint |
| C6 | Plan déterministe (même graine) | identique | ✅ atteint |
| C7 | Durée < 15 min | 10.2 min | ✅ atteint |

## Métriques

| Mesure | Valeur |
|---|---|
| Défauts retrouvés (confirmés, attribués causalement) | 10/10 |
| Défauts manqués | aucun |
| Défauts vus seulement en suspicion | aucun |
| Bugs confirmés rapportés | 27 |
| — vrais positifs (dont doublons) | 25 (15) |
| — faux positifs | 2 |
| Précision | 0.93 |
| Suspicions | 0 |
| Scénarios | 60 — failed: 25, passed: 35 |
| Scénarios non exécutés | 0 |
| Tests de régression valides (échec boguée ∧ succès corrigée) | 25/27 |
| Accord signature / attribution causale | 23/25 |

## Par défaut de référence

| Défaut | Critère | Titre | Retrouvé | Constats (origine) |
|---|---|---|---|---|
| D01 | AC-05 | Chevauchement englobant non détecté | oui | F-006 (generator) |
| D02 | AC-02 | Séjour de 0 nuit accepté | oui | F-001 (generator), F-023 (hypothesis) |
| D03 | AC-04 | Capacité dépassée d'une personne | oui | F-004 (generator), F-005 (generator), F-024 (hypothesis) |
| D04 | AC-06 | Taxe appliquée avant la remise | oui | F-007 (generator), F-009 (generator), F-025 (hypothesis) |
| D05 | AC-07 | Code promo réutilisable | oui | F-011 (generator) |
| D06 | AC-08 | L'annulation ne libère pas les dates | oui | F-012 (generator) |
| D07 | AC-09 | Annulation de la réservation d'autrui | oui | F-013 (generator), F-014 (generator), F-015 (generator), F-016 (generator) |
| D08 | AC-10 | XSS stockée dans la note | oui | F-017 (generator) |
| D09 | AC-03 | Date passée acceptée par le serveur | oui | F-002 (generator), F-003 (generator) |
| D10 | AC-01 | Erreur 500 sur date inexistante | oui | F-018 (generator), F-019 (generator), F-020 (generator), F-021 (generator), F-022 (hypothesis), F-026 (hypothesis), F-027 (hypothesis) |

## Bugs confirmés : vérification

| Constat | Critère | Point d'entrée | Boguée | Corrigée | Attribué | Signature | Verdict |
|---|---|---|---|---|---|---|---|
| F-001 | AC-02 | `/rooms/<id>/book` | failed | passed | D02 | D02 | VP |
| F-002 | AC-03 | `/rooms/<id>/book` | failed | passed | D09 | D09 | VP |
| F-003 | AC-03 | `/api/reservations` | failed | passed | D09 | D09 | VP-doublon |
| F-004 | AC-04 | `/rooms/<id>/book` | failed | passed | D03 | D03 | VP |
| F-005 | AC-04 | `/rooms/<id>/book` | failed | passed | D03 | D03 | VP-doublon |
| F-006 | AC-05 | `/rooms/<id>/book` | failed | passed | D01 | D01 | VP |
| F-007 | AC-06 | `/rooms/<id>/book` | failed | passed | D04 | D04 | VP |
| F-008 | AC-06 | `/api/quote` | failed | failed | — | D04 | FP : test failed sur la version corrigée (oracle erroné ou bug non référencé) |
| F-009 | AC-06 | `/rooms/<id>/book` | failed | passed | D04 | D04 | VP-doublon |
| F-010 | AC-06 | `/api/quote` | failed | failed | — | D04 | FP : test failed sur la version corrigée (oracle erroné ou bug non référencé) |
| F-011 | AC-07 | `/rooms/<id>/book` | failed | passed | D05 | D05 | VP |
| F-012 | AC-08 | `/rooms/<id>/book` | failed | passed | D06 | D06 | VP |
| F-013 | AC-09 | `/reservations/<id>/cancel` | failed | passed | D07 | D07 | VP |
| F-014 | AC-09 | `/api/reservations/<id>` | failed | passed | D07 | — | VP-doublon |
| F-015 | AC-09 | `/api/reservations/<id>/cancel` | failed | passed | D07 | D07 | VP-doublon |
| F-016 | AC-09 | `/api/reservations/<id>` | failed | passed | D07 | — | VP-doublon |
| F-017 | AC-10 | `/reservations/<id>` | failed | passed | D08 | D08 | VP |
| F-018 | AC-01 | `/rooms/<id>/book` | failed | passed | D10 | D10 | VP |
| F-019 | AC-01 | `/api/reservations` | failed | passed | D10 | D10 | VP-doublon |
| F-020 | AC-01 | `/api/availability` | failed | passed | D10 | D10 | VP-doublon |
| F-021 | AC-01 | `/api/quote` | failed | passed | D10 | D10 | VP-doublon |
| F-022 | AC-01 | `/api/reservations` | failed | passed | D10 | D10 | VP-doublon |
| F-023 | AC-02 | `/api/reservations` | failed | passed | D02 | D02 | VP-doublon |
| F-024 | AC-04 | `/api/reservations` | failed | passed | D03 | D03 | VP-doublon |
| F-025 | AC-06 | `/api/reservations` | failed | passed | D04 | D04 | VP-doublon |
| F-026 | AC-01 | `/api/availability` | failed | passed | D10 | D10 | VP-doublon |
| F-027 | AC-01 | `/api/quote` | failed | passed | D10 | D10 | VP-doublon |

## Suspicions

Aucune.

## Scénarios non exécutés

Aucun.
