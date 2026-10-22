# Spécification publique — « RésaLocale » (application de réservation)

Ce document est **public** : c'est la seule connaissance métier fournie au moteur BLACKBOX
(comme un testeur humain recevrait le cahier des charges). Il ne décrit **aucun défaut**.
Les paramètres chiffrés sont repris dans `targets/booking.toml` (section `[spec]`).

## Fonctionnalités

- Inscription (nom, email, mot de passe), connexion, déconnexion.
- Liste des chambres (nom, capacité, prix par nuit) et page de détail avec formulaire de réservation.
- Réservation : date d'arrivée, date de départ, nombre de voyageurs, code promo (facultatif), note libre.
- « Mes réservations » : liste, détail, annulation.
- API JSON documentée sur la page « Aide ».

## Critères d'acceptation

| ID    | Critère |
|-------|---------|
| AC-01 | **Robustesse** : aucune requête, même malformée, ne produit une erreur serveur (statut 5xx). Une entrée invalide est refusée avec un statut 4xx. |
| AC-02 | **Durée du séjour** : la date de départ est strictement postérieure à la date d'arrivée ; un séjour dure de 1 à 30 nuits. |
| AC-03 | **Dates passées** : la date d'arrivée est ≥ la date du jour. La règle est vérifiée par le serveur, pas seulement par le navigateur. |
| AC-04 | **Capacité** : 1 ≤ nombre de voyageurs ≤ capacité de la chambre. |
| AC-05 | **Pas de double réservation** : pour une même chambre, les intervalles `[arrivée, départ[` des réservations actives ne se chevauchent pas. Des séjours contigus (départ de l'un = arrivée de l'autre) sont autorisés. |
| AC-06 | **Prix** : `total = arrondi(nuits × prix_nuit × (1 − remise) × 1,10)` au centime (demi supérieur). La taxe de 10 % s'applique **après** la remise. |
| AC-07 | **Codes promo** : `BIENVENUE10` (−10 %) et `ETE15` (−15 %). Un même code est utilisable **une seule fois par compte**. |
| AC-08 | **Annulation** : une réservation annulée libère immédiatement ses dates. |
| AC-09 | **Confidentialité** : un utilisateur ne peut ni consulter ni annuler la réservation d'un autre (réponse 403 ou 404) ; la réservation visée reste inchangée. |
| AC-10 | **Affichage sûr** : tout texte saisi (note, nom) est affiché littéralement, jamais interprété comme du HTML. |
| AC-11 | **Authentification** : réserver ou annuler exige d'être connecté. |
| AC-12 | **Inscription** : un email ne peut être enregistré qu'une fois. |
| AC-13 | **Connexion** : un mauvais mot de passe est refusé. |
| AC-14 | **Réservation valide** : une demande respectant AC-02 à AC-07 sur une chambre libre est acceptée. |
