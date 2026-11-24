# Exemples de questions / réponses (agent LangChain)

Généré le 24/11/2026 avec `python -m scripts.run_examples`.  
LLM : `qwen3-vl:8b` · embeddings texte : `BAAI/bge-small-en-v1.5` · CLIP : `ViT-B-32/laion2b_s34b_b79k`.  
Document indexé : *Attention Is All You Need* (11 pages).

> Réponses brutes du système, non retouchées. Les références sont à vérifier dans le PDF (colonne « Sources »).

## Texte — Pourquoi les auteurs remplacent-ils les réseaux récurrents par l'attention ?

**Outils appelés :** `list_indexed_documents()`, `search_documents(why replace recurrent networks with attention)`  
**Passages récupérés :** p.1 (text), p.2 (text), p.10 (text)  
**Durée :** 80 s

**Réponse :**

> Les auteurs remplacent les réseaux récurrents par l'attention pour plusieurs raisons techniques, principalement liées à la parallélisation et à la modélisation des dépendances :
>
> 1. **Limitation de la parallélisation** :  
>    Les réseaux récurrents (comme les RNN ou LSTM) sont intrinsèquement séquentiels, car ils génèrent un état caché `hₜ` en fonction de l'état précédent `hₜ₋₁` et de l'entrée courante. Cette nature séquentielle empêche une parallélisation efficace, surtout pour les séquences longues, où les contraintes mémoire limitent le batch (attention is all you need.pdf, p. 2).
>
> 2. **Modélisation des dépendances globales** :  
>    L'attention permet de capturer des dépendances entre positions d'entrée/sortie sans contrainte de distance, contrairement aux réseaux récurrents qui ont une portée limitée (attention is all you need.pdf, p. 2). Cela améliore la qualité des modèles pour des tâches comme la traduction automatique.
>
> 3. **Performances et efficacité** :  
>    L'architecture Transformer, basée uniquement sur l'attention, atteint une meilleure qualité (ex. 41,0 BLEU sur la traduction anglaise-française) avec un temps de formation réduit (3,5 jours sur 8 GPU contre des modèles plus coûteux) (attention is all you need.pdf, p. 1).
>
> Cette substitution permet donc de surmonter les limites des réseaux récurrents tout en améliorant la parallélisation et la précision des modèles.

## Tableau — Quel score BLEU obtient le Transformer (big) en anglais-français, et quel est son coût d'entraînement ?

**Outils appelés :** `search_documents(Transformer (big) BLEU score English-French)`, `search_documents(Transformer (big) training cost)`  
**Passages récupérés :** p.8 (text)  
**Durée :** 87 s

**Réponse :**

> Le Transformer (big) obtient un score BLEU de **41.0** pour la traduction anglais-français (EN-FR), comme indiqué dans la Table 2 du document (attention is all you need.pdf, p. 8).  
> Son coût d'entraînement est de **3,5 jours sur 8 GPU P100**, selon les données techniques fournies dans le même document (attention is all you need.pdf, p. 8).  
>
> Ces résultats sont explicitement mentionnés dans le contexte de la comparaison avec les modèles précédents, où le Transformer (big) est décrit comme étant plus efficace en termes de performance et de coût computationnel.

## Figure — Que montre la figure 1 ? Décris l'architecture représentée.

**Outils appelés :** `search_images(figure 1 architecture)`  
**Passages récupérés :** p.3 (image)  
**Durée :** 40 s

**Réponse :**

> La figure 1 représente l'architecture du modèle **Transformer**, détaillant ses composants clés :  
> - **Encodeur (à gauche)** :  
>   - Traitement des entrées via l'**Input Embedding** combiné à l'**Positional Encoding**.  
>   - Blocs répétés *N* fois comprenant :  
>     - **Multi-Head Attention** (attention multi-têtes),  
>     - **Add & Norm** (normalisation additive),  
>     - **Feed Forward** (réseau neuronal profond).  
>
> - **Décodeur (à droite)** :  
>   - Traitement des sorties décalées via l'**Output Embedding** et l'**Positional Encoding**.  
>   - Blocs répétés *N* fois comprenant :  
>     - **Masked Multi-Head Attention** (évite les fuites d'information),  
>     - **Add & Norm**,  
>     - **Feed Forward**.  
>
> - **Sortie finale** :  
>   - Passage par **Linear** et **Softmax** pour générer les **Output Probabilities** (probabilités de sortie).  
>
> Cette architecture illustre les mécanismes fondamentaux du Transformer : attention multi-têtes, encodage positionnel et normalisation additive.  
> *(attention is all you need.pdf, p. 3)*

## Multi-outils — Explique le multi-head attention et indique combien de têtes utilise le modèle de base.

**Outils appelés :** `search_documents(multi-head attention explanation)`, `search_documents(number of attention heads in base model)`  
**Passages récupérés :** p.5 (text)  
**Durée :** 69 s

**Réponse :**

> Le **multi-head attention** est une technique utilisée dans les modèles de transformation (Transformer) pour capturer des relations contextuelles différentes entre les éléments d'une séquence. Il fonctionne en parallèle via plusieurs "têtes" (heads), chacune appliquant une attention indépendante sur des sous-espaces dimensionnels distincts de l'entrée. 
>
> La formule mathématique est :  
> **MultiHead(Q, K, V) = Concat(head₁, ..., headₕ)Wₒ**  
> où chaque **headᵢ = Attention(QWₚᵢ, KWₖᵢ, VWᵥᵢ)**.  
> Les matrices de projection **Wₚᵢ**, **Wₖᵢ**, **Wᵥᵢ** et **Wₒ** sont paramétrées pour réduire la dimension de chaque tête (dk = dv = dmodel/h).  
>
> Le modèle de base (décrit dans *Attention is All You Need*) utilise **8 têtes** (h = 8), avec une dimension par tête de **64** (dmodel/h = 64). Cette configuration permet de réduire le coût computationnel tout en conservant une capacité d'attention globale équivalente à une attention mono-tête avec une dimension totale.  
>
> (attention is all you need.pdf, p. 5)

## Hors corpus — Comment remplacer le roulement d'un moteur asynchrone triphasé ?

**Outils appelés :** `search_documents(how to replace the bearing of a three-phase asynchronous motor)`, `list_indexed_documents()`  
**Passages récupérés :** p.1 (text), p.8 (text), p.9 (text)  
**Durée :** 67 s

**Réponse :**

> Les documents indexés ne contiennent aucune information pertinente concernant la remplacement des roulements de moteurs asynchrone triphasés. Les résultats de la recherche (fichier *attention is all you need.pdf*) concernent exclusivement des sujets liés aux réseaux de neurones et aux architectures Transformer (p. 1, 8, 9), sans aucune référence technique sur les moteurs électriques ou leur maintenance.
>
> Aucun document technique relatif aux procédures de maintenance mécanique (ex. manuels d'entretien, schémas de démontage) n'est disponible dans la base documentaire actuelle. La liste des documents indexés (fichier *attention is all you need.pdf*) ne contient que des contenus théoriques en intelligence artificielle, sans lien avec les équipements industriels.
>
> **Réponse :**  
> Aucune procédure de remplacement de roulement pour moteur asynchrone triphasé n'est documentée dans les sources disponibles. Vérifiez si des manuels techniques spécifiques à l'équipement concerné sont indexés (ex. *Manuel de maintenance électrique* ou *Guide de dépannage moteurs*). En l'absence de documents pertinents, cette opération nécessite une consultation de références techniques spécialisées ou une intervention d'un technicien qualifié.
