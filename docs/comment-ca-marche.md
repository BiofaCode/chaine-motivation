# Comment on travaille

Tu fais trois choses : **ta voix, ton avis, la publication.** Le reste, c'est Claude.

## Un Short, de l'idée à la mise en ligne

| | Qui | Quoi | Ton temps |
|---|---|---|---|
| 1 | Claude | Propose les sujets et écrit le script | |
| 2 | Toi | Tu dis « ok » ou ce que tu changes | 2 min |
| 3 | Claude | Choisit les planches et fait un **brouillon sans voix** | |
| 4 | Toi | Tu regardes le brouillon, puis tu enregistres ta voix | 5 à 10 min |
| 5 | Toi | Si tu veux, tu envoies des extraits d'anime | facultatif |
| 6 | Claude | Nettoie la voix, monte, vérifie, écrit titre et description | |
| 7 | Toi | Tu regardes, tu dis ce qui cloche, tu publies | 5 min |

Le plus rapide : enregistrer **3 ou 4 Shorts d'affilée**, une fois par semaine.

## Ce que tu envoies, et comment

Tout se passe dans la conversation. Tu déposes le fichier et tu écris une phrase.

- **Ta voix** : un fichier par Short, avec le numéro dans ton message (« voix du Short 2 »). Si tu te trompes, répète la phrase et dis-le.
- **Des extraits** : envoie une vidéo en vrac, même de plusieurs minutes, sans rien couper ni renommer. Claude repère les plans, choisit et découpe (`outils/extraits.py`).
- **Une musique** : un MP3 de la bibliothèque audio de YouTube Studio. Elle sert ensuite à toutes les vidéos et baisse toute seule quand tu parles.
- **Une correction** : la seconde et ce qui ne va pas (« à 12 s, l'image ne colle pas »).

## Ce qui passe en premier à l'image

Pour chaque phrase, le montage prend le premier visuel qu'il trouve :
1. ton extrait (`extraits/`)
2. une vraie planche de manga libre de droits (`planches/`)
3. une image générée (`manga/`)

Un extrait manquant ne bloque donc jamais une vidéo.

## Pour reprendre plus tard

Écris « on en est où ? ». Claude lance `python3 outils/monter.py etat`, qui affiche chaque vidéo et la prochaine chose à faire.

## Avant de publier

1. Copier le titre et la description depuis `publication.md`, dans le dossier de la vidéo.
2. Vérifier que la ligne de crédit des planches y est.
3. Dans le mois, prévenir l'éditeur du manga (le message est dans le même fichier).
