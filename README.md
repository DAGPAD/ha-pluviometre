# Pluviomètre pour Home Assistant

Choisis le capteur de ton pluviomètre, règle les mm par impulsion : l'intégration calcule la pluie par heure, jour, semaine, mois et année. Tout se fait à l'écran, sans YAML.

![Carte Pluviomètre avec des valeurs d'exemple](images/carte.png)

## Installation avec HACS

1. Dans HACS, ouvre le menu **⋮** en haut à droite, puis **Dépôts personnalisés**.
2. Colle `https://github.com/antoinedag35/ha-pluviometre`, choisis le type **Intégration**, puis ajoute-le.
3. Cherche **Pluviomètre** dans HACS et télécharge-le.
4. Redémarre Home Assistant.

## Réglage

Va dans **Paramètres → Appareils et services → Ajouter une intégration** et cherche **Pluviomètre**.

| Réglage | À quoi il sert |
|---|---|
| Capteur du pluviomètre | Un compteur d'impulsions, un contact qui bascule (une impulsion par ouverture), ou un capteur de pluie en mm |
| Reprendre l'historique de | Facultatif : ton ancien capteur de pluie, dont le passé est recopié |
| Pluie pour une impulsion | Quantité de pluie, en mm, qui fait basculer l'auget une fois. Demandé seulement si le capteur ne donne pas déjà des mm |
| Fin de la pluie après | Durée sans impulsion avant que « Il pleut » repasse à non |

Pour changer un réglage plus tard, ouvre l'intégration et clique sur la roue dentée. La nouvelle valeur s'applique à la pluie à venir, pas à la pluie déjà comptée.

### Calculer les mm par impulsion

1. Mesure la surface de l'entonnoir en cm² (longueur × largeur).
2. Verse lentement une quantité d'eau connue, en ml, et compte les impulsions.
3. Calcule : **mm par impulsion = 10 × ml ÷ (surface × impulsions)**.

Exemple : 10 ml versés dans un entonnoir de 55 cm² donnent 6 impulsions, soit 10 × 10 ÷ (55 × 6) = 0,303 mm.

### Corriger les fortes pluies

Quand l'auget bascule vite, un peu d'eau tombe à côté. Pour ajouter cette eau, il faut deux mesures. Le réglage est désactivé par défaut et ne marche qu'avec un capteur qui compte les impulsions.

1. Sur la page de l'appareil Pluviomètre, allume **Mode test** : l'eau versée ne comptera pas comme de la pluie.
2. Verse 100 ml très lentement, en 15 minutes environ. Note **Test : impulsions**.
3. Éteins puis rallume **Mode test** pour repartir de zéro.
4. Verse encore 100 ml, en 1 minute environ. Note **Test : impulsions** et **Test : durée**.
5. Éteins **Mode test**. Il s'éteint aussi tout seul après 30 minutes sans impulsion.
6. Ouvre les réglages de l'intégration, coche **Correction forte pluie**, valide et entre les trois nombres.

Plus les impulsions sont rapprochées, plus la correction est forte, sans jamais dépasser l'écart que tu as mesuré. La pluie déjà enregistrée ne change pas.

## Carte

Modifie ton tableau de bord, clique sur **Ajouter une carte** et cherche **Pluviomètre**. La carte trouve le pluviomètre toute seule. Si tu ne la vois pas, recharge la page avec Ctrl + F5.

## Capteurs créés

Pluie totale, dernière heure, aujourd'hui, hier, cette semaine, ce mois, cette année, dernière pluie, et « Il pleut ».

## Bon à savoir

- **Remise à zéro du compteur** (minuit, pile changée) : la pluie déjà comptée est gardée.
- **Redémarrage de Home Assistant** : les totaux sont gardés. Avec un compteur, la pluie comptée pendant l'arrêt est ajoutée. Avec un contact, les impulsions reçues pendant l'arrêt sont perdues.
- **Reprise de l'historique** : elle a lieu une seule fois, dans les 5 à 10 minutes après l'ajout. L'ancien capteur n'est pas modifié. « Pluie totale » compte à partir de l'installation, mais les graphiques et les totaux du mois et de l'année tiennent compte du passé.

Testé avec Home Assistant 2026.10 et 2026.12.

## Développement

```
pip install pytest-homeassistant-custom-component
pytest
```
