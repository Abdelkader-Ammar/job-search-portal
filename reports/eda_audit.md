# Phase 2 EDA & Data Understanding Audit

- Dataset: `data/labeled/jobs_labeled.csv` (**2230** rows: **2150** `dev`, **80** `holdout`).

## 1. Duplicate & Leakage Audit (Exact + Near-Duplicate)

- **Exact `title + description` duplicate groups:** 0 (within `dev`: 0, `dev` vs `holdout`: 0, across sources: 0, label conflicts: 0).
- **Near-duplicate pairs (TF-IDF cosine >= 0.90):** 0 total (`dev` vs `dev`: 0, `dev` vs `holdout`: 0, label conflicts: 0).
- Audit table: [near_duplicate_pairs.csv](eda/near_duplicate_pairs.csv)

## 2. Source × Category Cross-Tab & Boilerplate (`dev` only)

### Row-normalized percentages (`source` → `category` %)

| source    |   Autre |   Commercial & Marketing |   Data & IA |   Développement & IT |   Finance & Comptabilité |   Ingénierie & Industrie |   RH & Administration |   Santé |   Service Client |
|:----------|--------:|-------------------------:|------------:|---------------------:|-------------------------:|-------------------------:|----------------------:|--------:|-----------------:|
| farojob   |    17.8 |                     27.1 |         1.3 |                 12.5 |                      5.3 |                     18.5 |                   7.6 |     7.3 |              2.6 |
| keejob    |     7.9 |                     23.9 |         1.5 |                  3.1 |                     13.9 |                     33.9 |                   8   |     3   |              4.8 |
| tanitjobs |     8.6 |                     28.5 |         1.3 |                  4.8 |                      8.5 |                     33.7 |                   9.2 |     1.8 |              3.4 |

### Top 10 most repeated sentences/clauses across `dev`

|   count |   pct_dev | sentence                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
|--------:|----------:|:------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
|      20 |       0.9 | Cette opportunité est faite pour vous !                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
|      11 |       0.5 | Le groupe Outsourcia accompagne au quotidien ses collaborateurs en se basant sur des valeurs motrices telles que la solidarité, l’engagement et l’intégrité… Si vous aussi, vous partagez ces valeurs, n’attendez-plus et venez relever de nouveaux défis avec Outsourcia Tunisie !                                                                                                                                                                                                       |
|      11 |       0.5 | Atteindre les objectifs commerciaux fixés.                                                                                                                                                                                                                                                                                                                                                                                                                                                |
|      11 |       0.5 | Comment postuler : Cette opportunité vous intéresse et votre profil correspond ?                                                                                                                                                                                                                                                                                                                                                                                                          |
|      10 |       0.5 | À ce jour, Outsourcia, emploie 3600 collaborateurs sur 12 sites de production en France, au Maroc, à Madagascar et en Tunisie et accompagne des clients de renom tels que : Aquarelle, Renault, Total, Orange, Histoire d'Or, Manutan, Marionnaud, Mister Auto, Seloger.com, Veepee, etc.                                                                                                                                                                                                 |
|       9 |       0.4 | Informations complémentaires Adresse Rue 2 Mars, Ksar Hellal , Monastir, Tunisie                                                                                                                                                                                                                                                                                                                                                                                                          |
|       8 |       0.4 | Le groupe Outsourcia est un opérateur spécialisé dans les métiers de l'outsourcing: gestion de la relation client à distance, multiservice, multilingue et multicanal (centres d'appels, gestion des e-mails, solutions de chats, télémarketing et relation client sur les réseaux sociaux), externalisation de métiers de Back Office (BPO), prestations digitales (développement d'applications spécifiques, web ou mobiles, communication digitale et Community Management) et études. |
|       8 |       0.4 | Atteindre les objectifs commerciaux fixés par la direction.                                                                                                                                                                                                                                                                                                                                                                                                                               |
|       8 |       0.4 | Pour postuler : Envoyez votre CV par e-mail à : Pour toute information, contactez-nous sur WhatsApp au : .                                                                                                                                                                                                                                                                                                                                                                                |
|       7 |       0.3 | Capacité à travailler en équipe.                                                                                                                                                                                                                                                                                                                                                                                                                                                          |

- Full tables: [source_category_counts.csv](eda/source_category_counts.csv), [source_category_pct.csv](eda/source_category_pct.csv), [top_repeated_lines.csv](eda/top_repeated_lines.csv)

## 3. Language Detection by Category (`dev` only)

- **Overall (`title` + `description` agreement):** `fr`: 75.3%, `en`: 2.7%, `ar`: 0.0%, `mixed`: 21.5%, `other`: 0.4%

### Per-category language breakdown (%)

| category               |   fr |   en |   ar |   mixed |   other |
|:-----------------------|-----:|-----:|-----:|--------:|--------:|
| Autre                  | 66.8 |  4.8 |    0 |    28.4 |     0   |
| Commercial & Marketing | 69.3 |  2.1 |    0 |    28.3 |     0.3 |
| Data & IA              | 60   | 16.7 |    0 |    23.3 |     0   |
| Développement & IT     | 63.5 |  2.6 |    0 |    33   |     0.9 |
| Finance & Comptabilité | 75   |  1.4 |    0 |    23.6 |     0   |
| Ingénierie & Industrie | 84.9 |  2.1 |    0 |    13.1 |     0   |
| RH & Administration    | 76.2 |  2.7 |    0 |    21.1 |     0   |
| Santé                  | 81   |  1.6 |    0 |    17.5 |     0   |
| Service Client         | 77.8 |  7.4 |    0 |     8.6 |     6.2 |

- Full table: [language_by_category.csv](eda/language_by_category.csv)

## 4. Clean Signal, Verbatim Leakage & Length Extremes (`dev` only)

### Top 15 TF-IDF terms (`title` after NLTK French stopword removal)

| category               | top_15_terms                                                                                                                                                                                             |
|:-----------------------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Autre                  | chauffeur, cuisinier, magasinier, livreur, agent, professeur, responsable, chef, hôtel, restaurant, sécurité, designer, stock, enseignant, nettoyage                                                     |
| Commercial & Marketing | commercial, responsable, marketing, vente, technico, technico commercial, conseiller, ère, manager, b2b, agent, conseiller ère, chargé, responsable commercial, digital                                  |
| Data & IA              | data, ia, ingénieur, ingénieur ia, consultant, données, senior, engineer, data analyst, analyst, learning, ingénieur spécialisé, spécialisé vision, vision, spécialisé                                   |
| Développement & IT     | développeur, informatique, support, technicien, web, it, développeur web, wordpress, ingénieur, qa, senior, stack, full stack, full, infrastructure                                                      |
| Finance & Comptabilité | comptable, financier, auditeur, chargé, comptabilité, recouvrement, contrôleur, junior, gestion, responsable, financier ère, gestionnaire, administratif, chargé recouvrement, comptable junior          |
| Ingénierie & Industrie | technicien, maintenance, ingénieur, production, responsable, technicien maintenance, qualité, génie, mécanique, chef, civil, génie civil, industrielle, technicien supérieur, supérieur                  |
| RH & Administration    | assistante, administrative, assistant, responsable, direction, ressources humaines, humaines, rh, ressources, recrutement, administratif, chargé, assistante administrative, accueil, paie               |
| Santé                  | technicien, pharmacien, assistante, médicale, infirmier, laboratoire, pharmacie, pédiatrie, anesthésie, instrumentiste, réanimation, technicien pédiatrie, imagerie, imagerie médicale, kinésithérapeute |
| Service Client         | service, client, clientèle, appels, conseiller, clients, chargé, support, réceptionniste, réception, agent, après vente, conseillers, service client, customer                                           |

### Top 15 TF-IDF terms (`description` after NLTK French stopword removal)

| category               | top_15_terms                                                                                                                                                           |
|:-----------------------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Autre                  | assurer, sécurité, équipe, marchandises, cuisine, missions, hygiène, expérience, recrute, and, missions principales, principales, veiller, gestion, transport          |
| Commercial & Marketing | clients, vente, commercial, marketing, produits, assurer, développer, commerciale, développement, suivi, commerciales, ventes, équipe, client, objectifs               |
| Data & IA              | ia, data, and, données, agents, projets, solutions, science, intelligence artificielle, artificielle, intelligence, modèles, vision, data science, développement       |
| Développement & IT     | informatique, web, développement, applications, équipe, solutions, systèmes, support, technique, données, tests, utilisateurs, expérience, réseaux, maintenance        |
| Finance & Comptabilité | comptables, comptable, comptabilité, suivi, gestion, financiers, assurer, fiscales, déclarations, comptes, bancaires, trésorerie, financière, audit, fournisseurs      |
| Ingénierie & Industrie | production, maintenance, qualité, assurer, équipements, sécurité, techniques, suivi, machines, travaux, missions, principales, équipe, fabrication, technicien         |
| RH & Administration    | gestion, suivi, assurer, rh, dossiers, administrative, recrutement, documents, assurer suivi, gérer, personnel, paie, direction, administratif, gestion administrative |
| Santé                  | patients, clinique, soins, médicale, pharmacie, hygiène, patient, opératoire, centre, technicien, protocoles, adresse, clinique centre, laboratoire, ksar hellal       |
| Service Client         | clients, client, and, service, outsourcia, in, demandes, appels, suivi, qualité, prime, di, the, satisfaction, assurer                                                 |

- **Verbatim site/category leakage hits:** {'tanitjobs': 2, 'keejob': 3, 'accueil': 202, "offres d'emploi": 4, 'finance & comptabilité': 1, 'service client': 63}

### 10 shortest titles

| id                | source    | category               |   title_len | title   |
|:------------------|:----------|:-----------------------|------------:|:--------|
| keejob-249781     | keejob    | RH & Administration    |           4 | HRBP    |
| keejob-250724     | keejob    | Autre                  |           7 | Gardien |
| keejob-250692     | keejob    | Ingénierie & Industrie |           7 | SOUDEUR |
| keejob-249832     | keejob    | Commercial & Marketing |           7 | Vendeur |
| keejob-249995     | keejob    | Commercial & Marketing |           7 | Vendeur |
| tanitjobs-2073575 | tanitjobs | Autre                  |           7 | Barista |
| keejob-249743     | keejob    | Autre                  |           7 | Profils |
| keejob-249593     | keejob    | Ingénierie & Industrie |           7 | Ouvrier |
| farojob-172839    | farojob   | Autre                  |           7 | Peintre |
| farojob-149348    | farojob   | Autre                  |           7 | Profils |

### 10 shortest descriptions (preview)

| id                | source    | category               |   desc_len | title                                                                                             | description                                                                                                              |
|:------------------|:----------|:-----------------------|-----------:|:--------------------------------------------------------------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------|
| tanitjobs-967256  | tanitjobs | Commercial & Marketing |        122 | Délégué(e) médical(e) – industrie pharmaceutique, déplacements, permis de conduire                | Une société recrute un(e) délégué(e) médical(e). Pour postuler : envoyez CV + lettre de motivation via le bouton Postule |
| farojob-185522    | farojob   | Commercial & Marketing |        139 | Commercial                                                                                        | Société en plasturgie à besoin d’un(e) jeune commercial pour notre showroom à l’ouardanine. Informations complémentaires |
| tanitjobs-2079321 | tanitjobs | Ingénierie & Industrie |        141 | Ingénieur(e) Génie Civil – bâtiment                                                               | Une société générale de travaux et d’équipement (SOGETEQ) recrute un(e) ingénieur(e) en génie civil (Bâtiment), spéciali |
| farojob-176240    | farojob   | Commercial & Marketing |        148 | Infographiste                                                                                     | Promohotel.tn recrute Infographiste Comment postuler Merci d’envoyer votre CV Ville › Ariana Nom / Entreprise › Promohot |
| tanitjobs-2081034 | tanitjobs | Ingénierie & Industrie |        151 | Chef de production textile expérimenté(e) – Lean Production, usine textile allemande              | Une usine allemande du secteur textile, installée près de Bizerte, recherche un(e) chef de production répondant aux comp |
| tanitjobs-2080190 | tanitjobs | Ingénierie & Industrie |        154 | Technicien en menuiserie aluminium – débitage, usinage et assemblage                              | Hangar Menuiserie et Aluminium Djerba recrute Technicien en Menuiserie Aluminium Missions principales Débitage Usinage A |
| tanitjobs-1986888 | tanitjobs | RH & Administration    |        158 | Secrétaire – bureau d'études en topographie et géomatique, poste stable                           | Le Bureau d’Études et d'ingénierie en Géomatique ( BEI-Géo ) à Sousse, spécialisé en topographie et géomatique, cherche  |
| tanitjobs-2079964 | tanitjobs | Ingénierie & Industrie |        160 | Technicien supérieur en génie civil – métré, 2 ans d'expérience                                   | Technicien Supérieur en Génie CivilNous recrutons un(e) Technicien(ne) Supérieur(e) en Génie Civil. Missions principales |
| tanitjobs-2082650 | tanitjobs | Ingénierie & Industrie |        165 | Technicien(ne) supérieur(e) en génie civil – suivi de chantiers et métrés, débutant(e) accepté(e) | Nous sommes à la recherche d’un(e) technicien(ne) en génie civil. Missions principales Assurer le suivi et le contrôle d |
| farojob-176714    | farojob   | Santé                  |        171 | Techniciens Imagerie Médicale                                                                     | Clinique Elmourouj recrute Techniciens Imagerie Médicale Comment postuler Envoyer vos cv Ville › Tunis Entreprise › Clin |

### 5 longest descriptions (preview)

| id                | source    | category               |   desc_len | title                                                                                                         | description                                                                                                              |
|:------------------|:----------|:-----------------------|-----------:|:--------------------------------------------------------------------------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------|
| tanitjobs-2079581 | tanitjobs | Ingénierie & Industrie |      10330 | Directeur(trice) de production – groupe multi-activités : textile, chaussure, injection plastique, fromagerie | Missions principales Le Groupe Fiore cherche un(e) Directeur(trice) de Production responsable de la performance industri |
| keejob-250707     | keejob    | Commercial & Marketing |       7636 | Digital Marketing & AI Specialist                                                                             | Qui sommes-nous ? NEO SUPPORT est une société tunisienne, filiale d'un groupe français indépendant spécialisé depuis plu |
| keejob-250161     | keejob    | Commercial & Marketing |       7603 | Branding & Communications Manager                                                                             | The Branding and Communications Manager is responsible for enhancing Greenpeace MENA's public image, reputation, and bra |
| tanitjobs-2080436 | tanitjobs | Data & IA              |       7473 | Ingénieur IA – Opérations & Logistique                                                                        | Ingénieur IA – Opérations & Logistique (H/F) NEO SUPPORT — Tunis, sur site Contrat : CDI Le contexte NEO SUPPORT est un  |
| farojob-188510    | farojob   | RH & Administration    |       7231 | D’un(e) Directeur (trice) Exécutif (ve)                                                                       | Introduction Reconnue pour son engagement en faveur de la promotion de la santé sexuelle et reproductive et des droits y |

## 5. Token Lengths (`almanach/camembertav2-base`) & Rare-Class Export (`dev` only)

- **Token percentiles** on `Titre: {title} | Description: {description}`: median (p50): **204**, p90: **443**, p95: **584**, p99: **997**, max: **1949**, pct_over_512: **7.6**
- **Rare-class review CSV:** exported 70 rows (all 30 `Data & IA`, 20 `Santé`, 20 `Service Client`) to [rare_class_review.csv](eda/rare_class_review.csv).
