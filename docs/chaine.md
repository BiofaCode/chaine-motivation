# Fiche de la chaîne

Visuels dans `branding/biofa/` et `branding/fabs/` (planche de comparaison : `branding/apercu.png`).
Pour les refaire : `python3 branding/carnet.py`.

## Description YouTube

### Version BIOFA
> Je bosse à 60 % en informatique, j'étudie à 40 %, je lance mon agence et je reprends le sport. En même temps.
>
> Ici, je documente tout : mes semaines, mes projets, mes habitudes, mes défis de 30 jours. Ce qui marche, ce qui rate, l'avant et l'après. Pas de motivation dans le vide : des méthodes testées sur une vraie vie chargée.
>
> 🎬 Une vidéo chaque semaine
> ⚡ Des Shorts pour te remettre en mouvement
>
> Bio, ça veut dire la vie. Biofa, c'est la mienne, en construction.
>
> Si toi aussi tu jongles entre tout et que tu veux tenir sur la durée, abonne-toi. On avance ensemble.

### Version FABS
> Je bosse à 60 % en informatique, j'étudie à 40 %, je lance mon agence et je reprends le sport. En même temps.
>
> Ici, je documente tout : mes semaines, mes projets, mes habitudes, mes défis de 30 jours. Ce qui marche, ce qui rate, l'avant et l'après. Pas de motivation dans le vide : des méthodes testées sur une vraie vie chargée.
>
> 🎬 Une vidéo chaque semaine
> ⚡ Des Shorts pour te remettre en mouvement
>
> Si toi aussi tu jongles entre tout et que tu veux tenir sur la durée, abonne-toi. On avance ensemble.

## Mots-clés de la chaîne
discipline, habitudes, motivation, routine du matin, productivité, organisation, étudiant, alternance, entrepreneur, agence web, développement personnel, défi 30 jours, sport, fitness, vlog sans visage, vie d'étudiant, informatique

## Phrases récurrentes
- **Intro** (juste après l'accroche) : « Moi c'est Fabio. Job, école, business, sport : je documente tout. »
- **Compteur du défi** : « Jour 12 sur 30. »
- **Fin de vidéo** : « Moi c'est Fabio. Si toi aussi tu construis quelque chose, abonne-toi. On se retrouve la semaine prochaine. »
- **Fin de Short** : « La suite, c'est sur la chaîne. »

## Bio Instagram / TikTok (150 caractères max)
- BIOFA : `Job 60 % · École 40 % · Agence · Sport. Je documente tout. 1 vidéo / semaine ⤵️` (80 caractères)
- FABS : `Job, école, business, sport. Je construis tout en même temps et je documente. ⤵️` (81 caractères)

## Configuration YouTube Studio (checklist)
- [ ] **Créer la chaîne** depuis le compte Google : photo de profil, Paramètres, « Créer une chaîne ». Nom : BIOFA ou FABS.
- [ ] **Identifiant** : `@biofa` (sinon `@biofa.off`, `@itsbiofa`) ou `@fabs` (sinon `@fabs.off`, `@fabsvlog`). À choisir avec soin : YouTube limite les changements.
- [ ] **Photo de profil** : `logo.png` (800×800).
- [ ] **Bannière** : `banniere.png` (2560×1440), puis vérifier l'aperçu sur mobile, ordinateur et TV.
- [ ] **Filigrane** (Personnalisation, Branding) : `filigrane.png`, affiché « jusqu'à la fin de la vidéo ».
- [ ] **Description** et **liens** : Instagram, TikTok, et plus tard le site d'Osmo Digital.
- [ ] **Mots-clés** (Paramètres, Chaîne) : la liste ci-dessus.
- [ ] **Pays** : Suisse. **Langue** : français.
- [ ] **Playlists** : « Défi 30 jours », « Ma semaine », « Organisation & méthodes », « Shorts motivation ».
- [ ] **Page d'accueil** (Personnalisation, Mise en page) :
  1. Vidéo à la une pour les non-abonnés : la vidéo de présentation (« ma vraie semaine »).
  2. Sections : dernières vidéos, puis playlist « Défi 30 jours », puis Shorts.
- [ ] **Paramètres d'importation par défaut** (Paramètres, Importation par défaut) :
  - Catégorie : « Vie pratique et style » (ou « Éducation »).
  - Langue de la vidéo : français. Sous-titres : français.
  - Description par défaut :
    ```
    Moi c'est Fabio. Job, école, business, sport : je documente tout.
    🔔 Une vidéo chaque semaine.

    ⏱️ Chapitres
    0:00

    Instagram : …
    ```
  - Quand une vidéo contient des extraits de *Sintel*, ajouter la ligne :
    `Extraits : « Sintel » © Blender Foundation | durian.blender.org — CC BY 3.0`
- [ ] **Miniatures personnalisées** : vérifier le compte par téléphone (Paramètres, Fonctionnalités) pour pouvoir importer `miniature-*.png`.
- [ ] **Modèle de miniature** : `miniature-modele.png` (titre court sur une feuille déchirée à gauche, sujet de la photo à droite, dernière ligne en rouge). Claude les fait pour chaque vidéo : `python3 branding/carnet.py miniature PHOTO "LIGNE 1|LIGNE 2" SORTIE.png --jours 3`.
