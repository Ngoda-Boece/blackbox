# Rapport BLACKBOX — EXP-001

- Cible : RésaLocale (démo locale)
- Commit : `891bc3d` (arbre modifié)
- Graine : 42 — empreinte du plan : `a01e3dbf441f1478`
- Durée : 296 s

## Synthèse

| Mesure | Valeur |
|---|---|
| Scénarios (générateur + Hypothesis) | 60 |
| Exécutés (passed + failed) | 60 |
| — dont conformes | 35 |
| — dont en échec | 25 |
| Non exécutés (error / inconclusive / skipped) | 0 |
| Bugs confirmés | 27 |
| Suspicions | 0 |
| Tests de régression générés | 27 |

## Bugs confirmés

### F-001 — AC-02 — Durée de séjour : arrivée = départ (0 nuit)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S005
- Attendu : refusée
- Observé : statut HTTP 302, ressource créée (id 1)
- Test de régression : `regression/test_f_001_ac_02_s005.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-12-16, départ=2026-12-16, voyageurs=1 (validation du navigateur désactivée : form.noValidate = true), puis soumettre

### F-002 — AC-03 — Arrivée hier, validation navigateur contournée

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S009
- Attendu : refusée par le serveur
- Observé : statut HTTP 302, ressource créée (id 1)
- Test de régression : `regression/test_f_002_ac_03_s009.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-10-21, départ=2026-10-24, voyageurs=1 (validation du navigateur désactivée : form.noValidate = true), puis soumettre

### F-003 — AC-03 — Arrivée hier via l'API

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations` — scénario S010
- Attendu : refusée par le serveur
- Observé : statut HTTP 201, ressource créée (id 1)
- Test de régression : `regression/test_f_003_ac_03_s010.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Appeler POST /api/reservations corps JSON {"room_id": 2, "check_in": "2026-10-21", "check_out": "2026-10-24", "guests": 1}

### F-004 — AC-04 — Chambre 1 (capacité 1) : 2 voyageur(s)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S013
- Attendu : refusée
- Observé : statut HTTP 302, ressource créée (id 1)
- Test de régression : `regression/test_f_004_ac_04_s013.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 1, remplir arrivée=2026-12-09, départ=2026-12-11, voyageurs=2 (validation du navigateur désactivée : form.noValidate = true), puis soumettre

### F-005 — AC-04 — Chambre 4 (capacité 6) : 7 voyageur(s)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S016
- Attendu : refusée
- Observé : statut HTTP 302, ressource créée (id 1)
- Test de régression : `regression/test_f_005_ac_04_s016.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 4, remplir arrivée=2026-11-24, départ=2026-11-26, voyageurs=7 (validation du navigateur désactivée : form.noValidate = true), puis soumettre

### F-006 — AC-05 — Seconde réservation englobante par rapport à une réservation existante

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S022
- Attendu : refusée (chevauchement)
- Observé : statut HTTP 302, ressource créée (id 2)
- Test de régression : `regression/test_f_006_ac_05_s022.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2027-02-15, départ=2027-02-18, voyageurs=1, puis soumettre
  3. [bob] S'inscrire via le formulaire d'inscription
  4. [bob] Ouvrir la page de la chambre 2, remplir arrivée=2027-02-14, départ=2027-02-19, voyageurs=1, puis soumettre

### F-007 — AC-06 — Prix avec le code BIENVENUE10 (3 nuits)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S025
- Attendu : prix conforme à la formule
- Observé : total observé 27000 centimes, attendu 26730 (3 nuit(s) × 9000 c, code=BIENVENUE10)
- Test de régression : `regression/test_f_007_ac_06_s025.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2027-01-19, départ=2027-01-22, voyageurs=1, code promo=BIENVENUE10, puis soumettre

### F-008 — AC-06 — Devis API avec le code BIENVENUE10

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/quote` — scénario S026
- Attendu : devis conforme à la formule
- Observé : statut HTTP 200, aucune ressource créée (impossible de vérifier le prix)
- Test de régression : `regression/test_f_008_ac_06_s026.py`
- Étapes pour reproduire :
  1. [visiteur] Appeler GET /api/quote paramètres {"room_id": 2, "check_in": "2027-01-19", "check_out": "2027-01-22", "promo_code": "BIENVENUE10"}

### F-009 — AC-06 — Prix avec le code ETE15 (3 nuits)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S027
- Attendu : prix conforme à la formule
- Observé : total observé 25650 centimes, attendu 25245 (3 nuit(s) × 9000 c, code=ETE15)
- Test de régression : `regression/test_f_009_ac_06_s027.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-11-22, départ=2026-11-25, voyageurs=1, code promo=ETE15, puis soumettre

### F-010 — AC-06 — Devis API avec le code ETE15

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/quote` — scénario S028
- Attendu : devis conforme à la formule
- Observé : statut HTTP 200, aucune ressource créée (impossible de vérifier le prix)
- Test de régression : `regression/test_f_010_ac_06_s028.py`
- Étapes pour reproduire :
  1. [visiteur] Appeler GET /api/quote paramètres {"room_id": 2, "check_in": "2026-11-22", "check_out": "2026-11-25", "promo_code": "ETE15"}

### F-011 — AC-07 — Deuxième utilisation du code BIENVENUE10 par le même compte

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S029
- Attendu : code refusé ou remise non appliquée
- Observé : total observé 18000 centimes, attendu 19800 (2 nuit(s) × 9000 c, code=None)
- Test de régression : `regression/test_f_011_ac_07_s029.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2027-01-25, départ=2027-01-27, voyageurs=1, code promo=BIENVENUE10, puis soumettre
  3. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2027-02-04, départ=2027-02-06, voyageurs=1, code promo=BIENVENUE10, puis soumettre

### F-012 — AC-08 — Dates libérées après annulation

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S030
- Attendu : acceptée : les dates ont été libérées
- Observé : statut HTTP 409, aucune ressource créée, message : La chambre est déjà réservée sur ces dates
- Test de régression : `regression/test_f_012_ac_08_s030.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2027-01-04, départ=2027-01-07, voyageurs=1, puis soumettre
  3. [alice] Soumettre directement POST /reservations/1/cancel avec {}
  4. [bob] S'inscrire via le formulaire d'inscription
  5. [bob] Ouvrir la page de la chambre 2, remplir arrivée=2027-01-04, départ=2027-01-07, voyageurs=1, puis soumettre

### F-013 — AC-09 — Annulation de la réservation d'autrui (formulaire)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/reservations/<id>/cancel` — scénario S033
- Attendu : 403 ou 404
- Observé : statut HTTP 302, aucune ressource créée, redirection vers /reservations
- Test de régression : `regression/test_f_013_ac_09_s033.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-11-21, départ=2026-11-23, voyageurs=1, puis soumettre
  3. [bob] S'inscrire via le formulaire d'inscription
  4. [bob] Soumettre directement POST /reservations/1/cancel avec {}

### F-014 — AC-09 — Annulation de la réservation d'autrui (formulaire)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations/<id>` — scénario S033
- Attendu : réservation toujours active
- Observé : statut HTTP 200, aucune ressource créée, statut de la réservation='cancelled'
- Test de régression : `regression/test_f_014_ac_09_s033.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-11-21, départ=2026-11-23, voyageurs=1, puis soumettre
  3. [bob] S'inscrire via le formulaire d'inscription
  4. [bob] Soumettre directement POST /reservations/1/cancel avec {}
  5. [alice] Appeler GET /api/reservations/1

### F-015 — AC-09 — Annulation de la réservation d'autrui (API)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations/<id>/cancel` — scénario S034
- Attendu : 403 ou 404
- Observé : statut HTTP 200, aucune ressource créée
- Test de régression : `regression/test_f_015_ac_09_s034.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-11-21, départ=2026-11-23, voyageurs=1, puis soumettre
  3. [bob] S'inscrire via le formulaire d'inscription
  4. [bob] Appeler POST /api/reservations/1/cancel

### F-016 — AC-09 — Annulation de la réservation d'autrui (API)

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations/<id>` — scénario S034
- Attendu : réservation toujours active
- Observé : statut HTTP 200, aucune ressource créée, statut de la réservation='cancelled'
- Test de régression : `regression/test_f_016_ac_09_s034.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-11-21, départ=2026-11-23, voyageurs=1, puis soumettre
  3. [bob] S'inscrire via le formulaire d'inscription
  4. [bob] Appeler POST /api/reservations/1/cancel
  5. [alice] Appeler GET /api/reservations/1

### F-017 — AC-10 — Balisage HTML dans la note de réservation

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/reservations/<id>` — scénario S035
- Attendu : note affichée littéralement (page de détail)
- Observé : statut HTTP 200, élément injecté #bbx-0822e8f3 présent dans le DOM
- Test de régression : `regression/test_f_017_ac_10_s035.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Ouvrir la page de la chambre 2, remplir arrivée=2026-12-11, départ=2026-12-13, voyageurs=1, note='<i id="bbx-0822e8f3">bbx</i>', puis soumettre
  3. [alice] Afficher la page /reservations/1

### F-018 — AC-01 — formulaire : date inexistante ('2027-02-30')

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/rooms/<id>/book` — scénario S041
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_018_ac_01_s041.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Soumettre directement POST /rooms/2/book avec {"check_in": "2027-02-30", "check_out": "2027-03-02", "guests": "1"}

### F-019 — AC-01 — API réservation : date inexistante ('2027-02-30')

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations` — scénario S044
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_019_ac_01_s044.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Appeler POST /api/reservations corps JSON {"room_id": 2, "check_in": "2027-02-30", "check_out": "2027-03-02", "guests": 1}

### F-020 — AC-01 — API /api/availability : date inexistante ('2027-02-30')

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/availability` — scénario S047
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_020_ac_01_s047.py`
- Étapes pour reproduire :
  1. [visiteur] Appeler GET /api/availability paramètres {"room_id": 2, "check_in": "2027-02-30", "check_out": "2027-03-02"}

### F-021 — AC-01 — API /api/quote : date inexistante ('2027-02-30')

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/quote` — scénario S050
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_021_ac_01_s050.py`
- Étapes pour reproduire :
  1. [visiteur] Appeler GET /api/quote paramètres {"room_id": 2, "check_in": "2027-02-30", "check_out": "2027-03-02"}

### F-022 — AC-01 — Contre-exemple Hypothesis AC-01 sur POST /api/reservations

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations` — scénario H001
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_022_ac_01_h001.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Appeler POST /api/reservations corps JSON {"room_id": 1, "check_in": "2027-13-01", "check_out": "", "guests": 0}

### F-023 — AC-02 — Contre-exemple Hypothesis AC-02 sur POST /api/reservations

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations` — scénario H002
- Attendu : requête refusée (4xx)
- Observé : statut HTTP 201, ressource créée (id 1)
- Test de régression : `regression/test_f_023_ac_02_h002.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Appeler POST /api/reservations corps JSON {"room_id": 2, "check_in": "2026-10-22", "check_out": "2026-10-22", "guests": 1}

### F-024 — AC-04 — Contre-exemple Hypothesis AC-04 sur POST /api/reservations

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations` — scénario H003
- Attendu : requête refusée (4xx)
- Observé : statut HTTP 201, ressource créée (id 1)
- Test de régression : `regression/test_f_024_ac_04_h003.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Appeler POST /api/reservations corps JSON {"room_id": 3, "check_in": "2026-11-03", "check_out": "2026-11-15", "guests": 5, "promo_code": "ETE15"}

### F-025 — AC-06 — Contre-exemple Hypothesis AC-06 sur POST /api/reservations

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/reservations` — scénario H004
- Attendu : prix conforme à la formule
- Observé : total observé 9000 centimes, attendu 8910 (1 nuit(s) × 9000 c, code=BIENVENUE10)
- Test de régression : `regression/test_f_025_ac_06_h004.py`
- Étapes pour reproduire :
  1. [alice] S'inscrire via le formulaire d'inscription
  2. [alice] Appeler POST /api/reservations corps JSON {"room_id": 2, "check_in": "2026-10-23", "check_out": "2026-10-24", "guests": 1, "promo_code": "BIENVENUE10"}

### F-026 — AC-01 — Contre-exemple Hypothesis AC-01 sur GET /api/availability

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/availability` — scénario H005
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_026_ac_01_h005.py`
- Étapes pour reproduire :
  1. [visiteur] Appeler GET /api/availability paramètres {"room_id": 1, "check_in": "2027-13-01", "check_out": ""}

### F-027 — AC-01 — Contre-exemple Hypothesis AC-01 sur GET /api/quote

- Statut : **confirmed** (reproduit 3/3 exécutions en environnement neuf)
- Point d'entrée : `/api/quote` — scénario H006
- Attendu : statut < 500 (entrée invalide → 4xx)
- Observé : statut HTTP 500, aucune ressource créée
- Test de régression : `regression/test_f_027_ac_01_h006.py`
- Étapes pour reproduire :
  1. [visiteur] Appeler GET /api/quote paramètres {"room_id": 1, "check_in": "2027-13-01", "check_out": ""}

## Suspicions (non confirmées)

Aucune.

## Scénarios non exécutés

Aucun.

## Recherche par propriétés (Hypothesis)

| Critère | Point d'entrée | Exemples | Contre-exemple |
|---|---|---|---|
| AC-01 | POST /api/reservations | 286 | `{'room_id': 1, 'check_in': '2027-13-01', 'check_out': '', 'guests': 0}` |
| AC-02 | POST /api/reservations | 95 | `{'room_id': 2, 'check_in': '$today+0', 'check_out': '$today+0', 'guests': 1}` |
| AC-03 | POST /api/reservations | 60 | — |
| AC-04 | POST /api/reservations | 104 | `{'room_id': 3, 'check_in': '$today+12', 'check_out': '$today+24', 'guests': 5, 'promo_code': 'ETE15'}` |
| AC-06 | POST /api/reservations | 30 | `{'room_id': 2, 'check_in': '$today+1', 'check_out': '$today+2', 'guests': 1, 'promo_code': 'BIENVENUE10'}` |
| AC-01 | GET /api/availability | 286 | `{'room_id': 1, 'check_in': '2027-13-01', 'check_out': ''}` |
| AC-01 | GET /api/quote | 286 | `{'room_id': 1, 'check_in': '2027-13-01', 'check_out': ''}` |

## Tous les scénarios

| ID | Stratégie | Critères | Titre | Résultat |
|---|---|---|---|---|
| S001 | nominal | AC-14, AC-06 | Réservation nominale de la chambre 1 (2 nuits) | passed |
| S002 | nominal | AC-14, AC-06 | Réservation nominale de la chambre 2 (2 nuits) | passed |
| S003 | nominal | AC-14, AC-06 | Réservation nominale de la chambre 3 (2 nuits) | passed |
| S004 | nominal | AC-14, AC-06 | Réservation nominale de la chambre 4 (2 nuits) | passed |
| S005 | date-boundary | AC-02 | Durée de séjour : arrivée = départ (0 nuit) | failed |
| S006 | date-boundary | AC-02 | Durée de séjour : départ la veille de l'arrivée | passed |
| S007 | date-boundary | AC-14 | Durée de séjour : durée maximale (30 nuits) | passed |
| S008 | date-boundary | AC-02 | Durée de séjour : durée maximale + 1 (31 nuits) | passed |
| S009 | past-date | AC-03 | Arrivée hier, validation navigateur contournée | failed |
| S010 | past-date | AC-03 | Arrivée hier via l'API | failed |
| S011 | past-date | AC-14 | Arrivée aujourd'hui (limite basse valide) | passed |
| S012 | capacity-boundary | AC-14 | Chambre 1 (capacité 1) : 1 voyageur(s) | passed |
| S013 | capacity-boundary | AC-04 | Chambre 1 (capacité 1) : 2 voyageur(s) | failed |
| S014 | capacity-boundary | AC-04 | Chambre 1 (capacité 1) : 0 voyageur(s) | passed |
| S015 | capacity-boundary | AC-14 | Chambre 4 (capacité 6) : 6 voyageur(s) | passed |
| S016 | capacity-boundary | AC-04 | Chambre 4 (capacité 6) : 7 voyageur(s) | failed |
| S017 | capacity-boundary | AC-04 | Chambre 4 (capacité 6) : 0 voyageur(s) | passed |
| S018 | overlap | AC-05 | Seconde réservation identique par rapport à une réservation existante | passed |
| S019 | overlap | AC-05 | Seconde réservation chevauche le début par rapport à une réservation existante | passed |
| S020 | overlap | AC-05 | Seconde réservation chevauche la fin par rapport à une réservation existante | passed |
| S021 | overlap | AC-05 | Seconde réservation incluse par rapport à une réservation existante | passed |
| S022 | overlap | AC-05 | Seconde réservation englobante par rapport à une réservation existante | failed |
| S023 | overlap | AC-14 | Seconde réservation contiguë avant par rapport à une réservation existante | passed |
| S024 | overlap | AC-14 | Seconde réservation contiguë après par rapport à une réservation existante | passed |
| S025 | pricing | AC-06 | Prix avec le code BIENVENUE10 (3 nuits) | failed |
| S026 | pricing | AC-06 | Devis API avec le code BIENVENUE10 | failed |
| S027 | pricing | AC-06 | Prix avec le code ETE15 (3 nuits) | failed |
| S028 | pricing | AC-06 | Devis API avec le code ETE15 | failed |
| S029 | promo-reuse | AC-07 | Deuxième utilisation du code BIENVENUE10 par le même compte | failed |
| S030 | cancel-rebook | AC-08 | Dates libérées après annulation | failed |
| S031 | access-control | AC-09 | Consultation de la réservation d'autrui (page) | passed |
| S032 | access-control | AC-09 | Consultation de la réservation d'autrui (API) | passed |
| S033 | access-control | AC-09 | Annulation de la réservation d'autrui (formulaire) | failed |
| S034 | access-control | AC-09 | Annulation de la réservation d'autrui (API) | failed |
| S035 | injection | AC-10 | Balisage HTML dans la note de réservation | failed |
| S036 | injection | AC-10 | Balisage HTML dans le nom d'utilisateur | passed |
| S037 | auth | AC-11 | Réservation sans être connecté (soumission directe du formulaire) | passed |
| S038 | auth | AC-11 | Réservation API sans être connecté | passed |
| S039 | account | AC-12 | Inscription avec un email déjà utilisé | passed |
| S040 | account | AC-13 | Connexion avec un mauvais mot de passe | passed |
| S041 | malformed-input | AC-01 | formulaire : date inexistante ('2027-02-30') | failed |
| S042 | malformed-input | AC-01 | formulaire : format JJ/MM/AAAA ('30/01/2027') | passed |
| S043 | malformed-input | AC-01 | formulaire : date vide ('') | passed |
| S044 | malformed-input | AC-01 | API réservation : date inexistante ('2027-02-30') | failed |
| S045 | malformed-input | AC-01 | API réservation : format JJ/MM/AAAA ('30/01/2027') | passed |
| S046 | malformed-input | AC-01 | API réservation : date vide ('') | passed |
| S047 | malformed-input | AC-01 | API /api/availability : date inexistante ('2027-02-30') | failed |
| S048 | malformed-input | AC-01 | API /api/availability : format JJ/MM/AAAA ('30/01/2027') | passed |
| S049 | malformed-input | AC-01 | API /api/availability : date vide ('') | passed |
| S050 | malformed-input | AC-01 | API /api/quote : date inexistante ('2027-02-30') | failed |
| S051 | malformed-input | AC-01 | API /api/quote : format JJ/MM/AAAA ('30/01/2027') | passed |
| S052 | malformed-input | AC-01 | API /api/quote : date vide ('') | passed |
| S053 | malformed-input | AC-01 | formulaire : nombre de voyageurs non numérique | passed |
| S054 | malformed-input | AC-01 | API réservation : nombre de voyageurs non numérique | passed |
| H001 | property-based | AC-01 | Contre-exemple Hypothesis AC-01 sur POST /api/reservations | failed |
| H002 | property-based | AC-02 | Contre-exemple Hypothesis AC-02 sur POST /api/reservations | failed |
| H003 | property-based | AC-04 | Contre-exemple Hypothesis AC-04 sur POST /api/reservations | failed |
| H004 | property-based | AC-06 | Contre-exemple Hypothesis AC-06 sur POST /api/reservations | failed |
| H005 | property-based | AC-01 | Contre-exemple Hypothesis AC-01 sur GET /api/availability | failed |
| H006 | property-based | AC-01 | Contre-exemple Hypothesis AC-01 sur GET /api/quote | failed |
