# Application V2 — évaluation sur photos de panneaux (L2.6)

Généré le 30/12/2026 avec `python -m scripts.evaluate_photos`. Reranker : `adapted`. Question posée avec chaque photo : « Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? »

**Taux de réussite : 8/9**

| Photo | Attendu | Famille détectée | Code lu | Clarification | Citations | Résultat | Durée |
|---|---|---|---|---|---|---|---|
| `cmp_warn_fixe_A05.jpg` | compresseur orange fixe A05 | compresseur | A05 | non | 1 | ✅ | 33 s |
| `cmp_warn_clignotant_A01.jpg` | compresseur orange clignotant A01 | compresseur | A01 | non | 2 | ✅ | 17 s |
| `cmp_fault_E02.jpg` | compresseur rouge fixe E02 | compresseur | E02 | non | 2 | ✅ | 17 s |
| `cmp_fault_clignotant_E09.jpg` | compresseur rouge clignotant E09 | compresseur | E09 | non | 2 | ✅ | 11 s |
| `cmp_marche_normale.jpg` | compresseur vert fixe  | compresseur | 7.9 | oui | 0 | ❌ | 16 s |
| `pmp_alarm_W03.jpg` | pompe orange fixe W03 | pompe | W03 | non | 2 | ✅ | 13 s |
| `pmp_trip_P01.jpg` | pompe rouge fixe P01 | pompe | P01 | non | 1 | ✅ | 15 s |
| `pmp_trip_clignotant_P07.jpg` | pompe rouge clignotant P07 | pompe | P07 | non | 2 | ✅ | 15 s |
| `ambigu_voyant_orange.jpg` | ambiguë → clarification | — | — | oui | 4 | ✅ | 21 s |

## cmp_warn_fixe_A05.jpg

![cmp_warn_fixe_A05.jpg](../data/photos/cmp_warn_fixe_A05.jpg)

**Analyse VLM :** Équipement : AERIS CV-37 · voyants allumés : aucun · afficheur : A05 · qualité : bonne · incertitudes : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.  
**Famille :** compresseur (déduite du code A05 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code A05 AERIS CV-37 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? AERIS CV-37  
**Sources (après reranking) :** S1 DEP-CMP.pdf p.3, S2 MAN-CMP.pdf p.2, S3 DEP-CMP.pdf p.4, S4 PM-CMP.pdf p.1, S5 DEP-CMP.pdf p.4  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> L'afficheur affiche le code A05, qui signifie que la maintenance préventive est due en raison d'une échéance de compteur d'heures (2 000 h ou 4 000 h). Aucun voyant n'est allumé, ce qui indique qu'il n'y a pas de défaut actif ou d'alerte en cours. Vous devez réaliser les opérations prévues dans le plan de maintenance préventive PM-CMP pour l'équipement AERIS CV-37, notamment celles correspondant à l'échéance atteinte, et remettre le compteur de maintenance à zéro via le menu Service > Compteurs, en utilisant le code technicien [S1].

**Incertitudes :** Photo : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.

## cmp_warn_clignotant_A01.jpg

![cmp_warn_clignotant_A01.jpg](../data/photos/cmp_warn_clignotant_A01.jpg)

**Analyse VLM :** Équipement : AERIS CV-37 · voyants allumés : aucun · afficheur : A01 · qualité : bonne · incertitudes : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.  
**Famille :** compresseur (déduite du code A01 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code A01 AERIS CV-37 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? AERIS CV-37  
**Sources (après reranking) :** S1 DEP-CMP.pdf p.2, S2 MAN-CMP.pdf p.2, S3 DEP-CMP.pdf p.4, S4 DEP-CMP.pdf p.4, S5 DEP-CMP.pdf p.3  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> Le panneau affiche le code A01, qui correspond à une température d'huile élevée (supérieure à 100 °C). Aucun voyant n'est allumé, ce qui indique que le compresseur est encore en fonctionnement, mais une intervention est nécessaire pour éviter un risque d'arrêt ou de dégradation. Le code A01 n'implique pas d'arrêt immédiat, mais une action préventive doit être planifiée rapidement [S2].
>
> Actions à suivre :
> 1. Laisser refroidir le compresseur au moins 30 minutes avant toute intervention [S4].
> 2. Contrôler le niveau d'huile et compléter avec de l'AERILUB S-46 si nécessaire [S4].
> 3. Nettoyer le refroidisseur (procédure PR-CMP-06) si encrassé [S4].
> 4. Contrôler la vanne thermostatique (ouverture à 71 °C) [S4].
> 5. Réarmer avec la touche RESET après élimination de la cause [S4].
>
> Niveau d'intervention : technicien de maintenance [S4].
>
> Consignes de sécurité :
> - Consigner le compresseur selon la procédure PR-CMP-01 avant toute intervention [S4].
> - Ne pas intervenir sans avoir vérifié que le compresseur est hors tension et consigné [S4].
>
> Note : Le code A01 n'est pas un défaut critique (comme E02 ou E03), mais il nécessite une action préventive pour éviter une défaillance ultérieure [S2].

**Incertitudes :** Photo : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.

## cmp_fault_E02.jpg

![cmp_fault_E02.jpg](../data/photos/cmp_fault_E02.jpg)

**Analyse VLM :** Équipement : AERIS CV-37 · voyants allumés : aucun · afficheur : E02 · qualité : bonne · incertitudes : Le modèle 'AERIS CV-37' n'indique pas le type d'équipement (compresseur, pompe, etc.).  
**Famille :** compresseur (déduite du code E02 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code E02 AERIS CV-37 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? AERIS CV-37  
**Sources (après reranking) :** S1 DEP-CMP.pdf p.4, S2 DEP-CMP.pdf p.5, S3 PM-CMP.pdf p.1, S4 DEP-CMP.pdf p.4, S5 GLO-GEN.pdf p.1  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> L'afficheur affiche le code E02, qui signifie « Température d'huile excessive » [S1]. Le voyant n'est pas allumé, ce qui est cohérent avec un défaut mémorisé (le voyant s'allume généralement lors d’un déclenchement ou d’un défaut en cours). Le compresseur est arrêté en raison de la température d’huile supérieure à 110 °C [S1].
>
> Actions à suivre :
> 1. Laisser refroidir le compresseur au moins 30 minutes avant toute intervention [S1].
> 2. Contrôler le niveau d'huile et compléter avec de l'AERILUB S-46 [S1].
> 3. Nettoyer le refroidisseur (procédure PR-CMP-06) [S1].
> 4. Contrôler la vanne thermostatique (ouverture à 71 °C) [S1].
> 5. Réarmer avec la touche RESET après élimination de la cause [S1].
>
> Consignes de sécurité :
> - Le compresseur doit être consigné avant toute intervention (procédure PR-CMP-01) [S3].
> - Le technicien doit être habilité pour intervenir sur les composants électriques ou mécaniques [S1, S2, S4].
>
> Confidence : élevée (données claires dans les sources).

**Incertitudes :** Photo : Le modèle 'AERIS CV-37' n'indique pas le type d'équipement (compresseur, pompe, etc.).

## cmp_fault_clignotant_E09.jpg

![cmp_fault_clignotant_E09.jpg](../data/photos/cmp_fault_clignotant_E09.jpg)

**Analyse VLM :** Équipement : AERIS CV-37 · voyants allumés : aucun · afficheur : E09 · qualité : bonne · incertitudes : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.  
**Famille :** compresseur (déduite du code E09 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code E09 AERIS CV-37 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? AERIS CV-37  
**Sources (après reranking) :** S1 DEP-CMP.pdf p.5, S2 MAN-CMP.pdf p.2, S3 DEP-CMP.pdf p.5, S4 PM-CMP.pdf p.1, S5 DEP-CMP.pdf p.4  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> Le panneau affiche le code E09, qui signifie que l'arrêt d'urgence est enclenché [S1]. Aucun voyant n'est allumé, ce qui est cohérent avec un arrêt d'urgence (le voyant FAULT clignotant correspond à E09 selon [S2]).

**Incertitudes :** Photo : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.

## cmp_marche_normale.jpg

![cmp_marche_normale.jpg](../data/photos/cmp_marche_normale.jpg)

**Analyse VLM :** Équipement : AERIS CV-37 · voyants allumés : aucun · afficheur : 7.9 · qualité : bonne · incertitudes : Le type d'équipement (compresseur, pompe, etc.) n'est pas identifiable à partir des éléments visibles sur le panneau.  
**Famille :** compresseur (probable : ressemblance visuelle CLIP (0.84) avec MAN-CMP.pdf p. 2)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code 7.9 AERIS CV-37 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? AERIS CV-37  
**Sources (après reranking) :** S1 DEP-CMP.pdf p.5, S2 DEP-CMP.pdf p.4, S3 DEP-CMP.pdf p.4, S4 PM-CMP.pdf p.1, S5 GLO-GEN.pdf p.1  
**Confiance :** moyenne · **clarification :** Pouvez-vous confirmer le type exact d'équipement (compresseur, pompe, etc.) et la signification de l'affichage 7.9 (température, pression, heure de fonctionnement, etc.) ?

**Réponse :**

> L'afficheur affiche 7.9, et aucun voyant n'est allumé. Cela indique qu'il n'y a pas d'alarme active ou de défaut mémorisé au moment de l'observation. Cependant, l'équipement n'est pas identifiable avec certitude (compresseur, pompe, etc.) à partir du panneau visible. La ressemblance visuelle avec le modèle MAN-CMP.pdf p. 2 suggère qu'il pourrait s'agir d'un compresseur, mais cette hypothèse nécessite confirmation. Aucune action immédiate n'est requise, sauf si un défaut est signalé par un autre moyen ou si l'affichage 7.9 est anormal dans le contexte opérationnel (ex. : température, pression, etc.).

**Incertitudes :** Photo : Le type d'équipement (compresseur, pompe, etc.) n'est pas identifiable à partir des éléments visibles sur le panneau.

## pmp_alarm_W03.jpg

![pmp_alarm_W03.jpg](../data/photos/pmp_alarm_W03.jpg)

**Analyse VLM :** Équipement : HYDRA PC-80 · voyants allumés : aucun · afficheur : W03 · qualité : bonne · incertitudes : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.  
**Famille :** pompe (déduite du code W03 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code W03 HYDRA PC-80 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? HYDRA PC-80  
**Sources (après reranking) :** S1 DEP-PMP.pdf p.2, S2 DEP-PMP.pdf p.3, S3 PM-PMP.pdf p.1, S4 DEP-PMP.pdf p.1, S5 PM-PMP.pdf p.1  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> Le code d’alarme affiché est W03, qui signifie « Température de palier élevée ». Le seuil de déclenchement est une température supérieure à 80 °C [S1].
>
> Actions à entreprendre :
> 1. Mesurer la température des paliers au thermomètre infrarouge [S1].
> 2. Contrôler la quantité de graisse (ne pas sur-graisser : 15 g par roulement) [S1].
> 3. Contrôler l’alignement de l’accouplement [S1].
>
> Consignes de sécurité :
> - Consigner l’équipement selon le procédé PR-PMP-01 si nécessaire [S2].
> - Vérifier que vous êtes habilité pour les interventions (technicien de maintenance pour W03) [S1].
>
> Note : Aucun voyant n’est allumé, ce qui est cohérent avec un code d’alarme W03 (le panneau ne s’allume pas nécessairement en cas d’alarme, selon les sources).

**Incertitudes :** Photo : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.

## pmp_trip_P01.jpg

![pmp_trip_P01.jpg](../data/photos/pmp_trip_P01.jpg)

**Analyse VLM :** Équipement : HYDRA PC-80 · voyants allumés : aucun · afficheur : P01 · qualité : bonne · incertitudes : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.  
**Famille :** pompe (déduite du code P01 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code P01 HYDRA PC-80 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? HYDRA PC-80  
**Sources (après reranking) :** S1 DEP-PMP.pdf p.3, S2 MAN-PMP.pdf p.2, S3 DEP-PMP.pdf p.2, S4 DEP-PMP.pdf p.1, S5 DEP-PMP.pdf p.4  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> L'afficheur affiche le code P01, qui signifie « Marche à sec » [S1]. Aucun voyant n'est allumé, ce qui est cohérent avec le fait que le code P01 est un défaut de fonctionnement (TRIP) et non un avertissement en cours (ALARM) [S2, S4]. Le code P01 déclenche un arrêt de la pompe et nécessite un acquittement après élimination de la cause [S2, S4].
>
> Actions à suivre :
> 1. Vérifier le niveau de la bâche d'aspiration et l'ouverture de la vanne d'aspiration [S1].
> 2. Ne jamais faire fonctionner la pompe à sec : cela entraîne la destruction de la garniture mécanique [S1].
> 3. Si la cause est éliminée, un acquittement est nécessaire pour réactiver la pompe [S2, S4].
>
> Consignes de sécurité :
> - Ne pas réarmer la pompe sans éliminer la cause du défaut.
> - Ne pas faire fonctionner la pompe à sec.
>
> L'équipement est identifié comme HYDRA PC-80 [S2, S4].

**Incertitudes :** Photo : Le type d'équipement n'est pas identifiable à partir des éléments visibles sur le panneau.

## pmp_trip_clignotant_P07.jpg

![pmp_trip_clignotant_P07.jpg](../data/photos/pmp_trip_clignotant_P07.jpg)

**Analyse VLM :** Équipement : HYDRA PC-80 · voyants allumés : aucun · afficheur : P07 · qualité : bonne · incertitudes : Le nom 'HYDRA' n'est pas une marque industrielle connue pour un compresseur ou une pompe. Il pourrait s'agir d'un nom de modèle ou d'une marque spécifique non standardisée.  
**Famille :** pompe (déduite du code P07 lu sur l'afficheur)  
**Requêtes :** Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? · Code P07 HYDRA PC-80 signification causes actions · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ? HYDRA PC-80  
**Sources (après reranking) :** S1 DEP-PMP.pdf p.4, S2 MAN-PMP.pdf p.2, S3 DEP-PMP.pdf p.2, S4 DEP-PMP.pdf p.4, S5 PM-PMP.pdf p.1  
**Confiance :** élevée · **clarification :** non

**Réponse :**

> L'afficheur affiche le code P07, qui correspond à un défaut critique du variateur (IGBT, surtension bus continu). Aucun voyant n'est allumé, ce qui est cohérent avec le fait que le défaut P07 entraîne un arrêt de la pompe (TRIP) et que le voyant TRIP est rouge et fixe selon la documentation [S2].
>
> Actions à suivre :
> 1. Ne pas réarmer l'équipement [S2].
> 2. Consigner l'alimentation et attendre 5 minutes pour la décharge des condensateurs [S1].
> 3. Faire intervenir un électricien habilité, car le défaut P07 est critique et nécessite une intervention technique spécifique [S2].
>
> Consignes de sécurité :
> - Consigner l'alimentation électrique avant toute intervention [S1].
> - Ne pas réarmer l'équipement sans éliminer la cause du défaut [S2].
> - Seuls les techniciens habilités peuvent intervenir sur les défauts critiques [S2].
>
> Confidence : haute (toutes les informations proviennent des sources [S1] et [S2]).

**Incertitudes :** Photo : Le nom 'HYDRA' n'est pas une marque industrielle connue pour un compresseur ou une pompe. Il pourrait s'agir d'un nom de modèle ou d'une marque spécifique non standardisée.

## ambigu_voyant_orange.jpg

![ambigu_voyant_orange.jpg](../data/photos/ambigu_voyant_orange.jpg)

**Analyse VLM :** Équipement : inconnu · voyants allumés : vert allumé fixe (POWER), orange allumé fixe (WARN) · afficheur : illisible/absent · qualité : bonne · incertitudes : La marque ou le modèle de l'équipement n'est pas visible sur l'image.; Le code de l'afficheur n'est pas visible sur l'image.  
**Famille :** non déterminée   
**Requêtes :** voyant orange WARN allumé fixe  signification · Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ?  
**Sources (après reranking) :** S1 MAN-CMP.pdf p.2, S2 DEP-CMP.pdf p.1, S3 MAN-CMP.pdf p.2, S4 DEP-CMP.pdf p.1, S5 MAN-PMP.pdf p.2  
**Confiance :** élevée · **clarification :** Pouvez-vous préciser l'équipement concerné (marque, modèle ou identifiant comme CMP-101) et le code affiché sur l'écran ?

**Réponse :**

> Les voyants observés sur la photo correspondent à un équipement AERIS CV-37, selon les sources [S1], [S2], [S3], [S4].
>
> - Le voyant **vert POWER allumé fixe** indique que le compresseur est sous tension et le contrôleur est opérationnel [S1][S2][S3][S4].
> - Le voyant **orange WARN allumé fixe** signifie qu'une maintenance préventive est due (compteur d'heures atteint) et que le compresseur continue de fonctionner. Le code d'alarme affiché est **A05** [S1][S2][S3][S4].
>
> ➡️ **Action à prendre** : 
> - Planifier une intervention de maintenance préventive.
> - Vérifier le compteur d'heures (si accessible) pour confirmer l'atteinte du seuil.
> - Ne pas négliger cette alerte, même si le compresseur fonctionne.
>
> ⚠️ **Consignes de sécurité** : 
> - Aucune consignation ou habilitation n'est requise pour lire les voyants, mais toute intervention de maintenance doit être réalisée par un technicien habilité [S1][S2][S3][S4].
>
> ❗ **Important** : L'afficheur n'est pas visible sur la photo, mais le code A05 est associé à l'état WARN allumé fixe. Si l'afficheur est absent ou illisible, il est recommandé de vérifier la présence du code A05 sur l'équipement ou de consulter le manuel de dépannage [S1][S2][S3][S4].
>
> ✅ **Conclusion** : L'équipement fonctionne, mais une maintenance préventive est due. Planifiez une intervention.

**Incertitudes :** Photo : La marque ou le modèle de l'équipement n'est pas visible sur l'image. ; Photo : Le code de l'afficheur n'est pas visible sur l'image.
