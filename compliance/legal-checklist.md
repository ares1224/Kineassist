# Points à faire vérifier avant mise en production

> Cette checklist **ne constitue pas un avis juridique**. Elle liste les questions que ce projet
> soulève et qui doivent être tranchées par un juriste spécialisé en données de santé et, le cas
> échéant, un spécialiste des dispositifs médicaux, avant tout déploiement avec des utilisateurs
> réels et des données réelles.

## RGPD

- [ ] Qualifier précisément le rôle de chaque partie (responsable de traitement / sous-traitant)
      selon l'hébergeur et les fournisseurs LLM/embeddings réellement utilisés.
- [ ] Documenter la base légale du traitement (probablement intérêt légitime ou exécution d'un
      contrat avec le professionnel — à confirmer).
- [ ] Réaliser une analyse d'impact relative à la protection des données (AIPD/DPIA) : même si les
      messages sont anonymisés avant stockage, le traitement porte sur des données professionnelles
      de santé au sens large (contexte clinique) et mérite une AIPD documentée.
- [ ] Vérifier si l'anonymisation mise en œuvre (heuristique, section « Limites ») satisfait le
      standard RGPD d'anonymisation irréversible, ou si elle doit être qualifiée juridiquement de
      pseudonymisation (ce qui changerait les obligations applicables).
- [ ] Désigner un DPO si les critères de désignation obligatoire sont remplis.
- [ ] Vérifier la conformité du transfert de données vers le fournisseur LLM choisi (localisation,
      clauses contractuelles types si hors UE).
- [ ] Formaliser les droits des utilisateurs (accès, rectification, effacement — déjà en partie
      implémentés techniquement, à documenter juridiquement) et le registre des traitements.

## Hébergement de données de santé (France : agrément/certification HDS)

- [ ] Déterminer si le contenu traité (même anonymisé, dans un contexte clinique professionnel)
      entre dans le champ de l'hébergement de données de santé à caractère personnel au sens du
      code de la santé publique, et si un hébergeur certifié HDS est requis.
- [ ] Le cas échéant, choisir un hébergeur certifié HDS pour PostgreSQL, le stockage de fichiers, et
      tout service tiers traitant les données (y compris le fournisseur LLM si applicable).
- [ ] Documenter la chaîne d'hébergement complète (base de données, stockage documentaire,
      journaux, sauvegardes).

## Qualification éventuelle en dispositif médical (DM / MDR européen)

- [ ] Évaluer si KinéAssist, de par sa finalité (aide au raisonnement clinique, repérage de
      drapeaux rouges), entre dans la définition d'un dispositif médical logiciel (SaMD) au sens du
      règlement (UE) 2017/745 (MDR), au regard des règles de qualification des logiciels d'aide à
      la décision clinique.
- [ ] Si qualifié DM : déterminer la classe de risque (probablement I ou IIa selon la portée exacte
      des fonctionnalités), et engager la procédure de marquage CE correspondante avant toute
      commercialisation.
- [ ] Si non qualifié DM (positionnement strict « aide au raisonnement », jamais de diagnostic ni
      de décision automatisée) : documenter précisément les garde-fous produits qui justifient ce
      positionnement (déjà en grande partie en place : formulations prudentes imposées, refus de
      diagnostic autonome, priorité systématique à la réorientation médicale) et s'assurer qu'aucune
      évolution produit ne franchisse cette ligne sans nouvelle qualification.

## Réglementation européenne sur l'IA (règlement IA / AI Act)

- [ ] Déterminer la classification du système au regard du règlement européen sur l'intelligence
      artificielle (probable système à haut risque si qualifié dispositif médical au titre du MDR,
      ou soumis à des obligations de transparence spécifiques sinon).
- [ ] Si haut risque : évaluer les obligations associées (gestion des risques, gouvernance des
      données, documentation technique, journalisation, supervision humaine — largement anticipée
      par la conception actuelle mais à formaliser), enregistrement le cas échéant.
- [ ] A minima, respecter les obligations de transparence (informer l'utilisateur qu'il interagit
      avec un système d'IA — déjà fait dans l'interface et le prompt système) et documenter les
      mesures de supervision humaine (déjà en place : validation documentaire humaine, approbation
      manuelle des comptes, décision clinique laissée au professionnel).

## Autres points

- [ ] Conditions d'utilisation professionnelles précisant les limites de responsabilité et
      l'obligation de vérification clinique par l'utilisateur.
- [ ] Assurance responsabilité civile professionnelle adaptée à un outil d'aide à la décision
      clinique.
- [ ] Procédure de signalement et de traitement des incidents de sécurité, y compris fuite de
      donnée potentiellement identifiante malgré l'anonymisation automatique.
