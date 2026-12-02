# Rapport de qualité — Online Retail

## 1. Source
Jeu de données Online Retail — UCI Machine Learning Repository.

## 2. Traitements réalisés

| Traitement | Règle appliquée |
|---|---|
| Doublons | Suppression des doublons exacts |
| Annulations | Séparation des factures dont le numéro commence par C |
| Quantités | Conservation des quantités strictement positives |
| Prix | Conservation des prix unitaires strictement positifs |
| Codes produit | Exclusion des codes ne correspondant pas à la règle de sélection retenue |
| Clients manquants | Remplacement par 0 pour représenter un client inconnu |
| Descriptions | Normalisation en majuscules et suppression des espaces superflus |
| Montant | Quantité × prix unitaire |

## 3. Contrôles


## 4. Limites
Les règles de nettoyage sont adaptées au jeu Online Retail et doivent être réévaluées pour d'autres sources.