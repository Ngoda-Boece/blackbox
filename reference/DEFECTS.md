# Jeu de référence — défauts injectés (CONFIDENTIEL : interdit au moteur)

Ce dossier est la **vérité terrain**. Le moteur BLACKBOX (`blackbox/`) ne peut ni l'importer
ni l'ouvrir : un hook d'audit Python (`blackbox/guard.py`) lève `IsolationViolation` à toute
tentative d'ouverture, de listage ou d'import de `reference/`, `sut/` ou `evaluation/`.
Seul l'évaluateur (`evaluation/`) le lit, **après** l'exécution du moteur.

Chaque défaut peut être corrigé individuellement dans l'application en lançant celle-ci avec
la variable d'environnement `SUT_FIXES` (`SUT_FIXES=D01,D04` ou `SUT_FIXES=all`). Cela permet
une attribution causale : un test de régression est attribué au défaut Dk s'il échoue sur la
version boguée et passe quand **seul** Dk est corrigé.

| ID  | Critère violé | Titre | Localisation | Déclencheur minimal |
|-----|---------------|-------|--------------|---------------------|
| D01 | AC-05 | Chevauchement « englobant » non détecté | `sut/services.py::find_conflict` | Réservation existante [J+11, J+12[ ; nouvelle demande [J+9, J+14[ acceptée. Les chevauchements partiels sont, eux, bien refusés. |
| D02 | AC-02 | Séjour de 0 nuit accepté | `sut/services.py::validate_stay` | arrivée = départ → réservation créée, total 0 €. (départ < arrivée est bien refusé.) |
| D03 | AC-04 | Capacité dépassée d'une personne | `sut/services.py::validate_stay` | voyageurs = capacité + 1 accepté (capacité + 2 refusé). |
| D04 | AC-06 | Taxe appliquée avant la remise | `sut/services.py::compute_quote` | Avec code promo : `base×1,10 − base×remise` au lieu de `base×(1−remise)×1,10`. Invisible sans promo. |
| D05 | AC-07 | Code promo réutilisable | `sut/services.py::compute_quote` | Deuxième réservation du même compte avec le même code : remise de nouveau accordée. |
| D06 | AC-08 | L'annulation ne libère pas les dates | `sut/services.py::find_conflict` | Les réservations annulées bloquent encore la chambre (refus 409 sur les mêmes dates). |
| D07 | AC-09 | Annulation de la réservation d'autrui (IDOR) | `sut/services.py::cancel_reservation` | `POST /reservations/<id>/cancel` (et l'API) par un autre utilisateur annule la réservation. La **consultation** est, elle, correctement protégée. |
| D08 | AC-10 | XSS stockée dans la note | `sut/templates/reservation.html` | La note est rendue avec `|safe` sur la page de détail uniquement (la liste l'échappe). |
| D09 | AC-03 | Date passée acceptée par le serveur | `sut/services.py::validate_stay` | Le formulaire a un attribut `min` (validation navigateur), mais le serveur n'applique aucun contrôle : arrivée = hier acceptée via soumission directe ou API. |
| D10 | AC-01 | Erreur 500 sur date inexistante | `sut/services.py::parse_date` | `2027-02-30` (format valide, date inexistante) → `ValueError` non gérée → 500 sur formulaire, API de réservation, devis et disponibilité. |

La version machine de ce tableau (signatures utilisées par l'évaluateur) est `reference/defects.json`.
Les tests `reference/tests/test_defects_present.py` prouvent que chaque défaut existe dans la
version boguée **et** disparaît quand on active son correctif.
