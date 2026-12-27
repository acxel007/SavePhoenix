# SavePhoenix · Beta privada - Rescate 01 · Guide de prise en main

**Rescate 01.** Après avoir accepté les conditions, saisissez un nom facultatif à la première étape et passez à la suivante, ou laissez le champ vide. Ouvrez l’avatar → **Utilisateur actuel → Modifier le nom**. Ce menu permet aussi de connecter Google. Le mode local et chaque compte ont des noms distincts sur ce PC. Utilisez un pseudonyme comme Luna. Il apparaît dans le dossier des prochains exports USB sans déplacer les sauvegardes existantes. À la première connexion manuelle à Google, modifiez le nom local proposé et choisissez **Enregistrer le nom** ou **Passer**. Ce choix reste sur ce PC pour ce compte. Si vous passez cette étape, la question ne revient plus.

Lisez les projets de texte de la bêta privée (beta-2) avant de les accepter. Vous pouvez les relire dans les paramètres. Fermez le tutoriel avant de jouer, car la détection et la synchronisation sont en pause. La sauvegarde manuelle fonctionne sans exécutable. L’historique local est créé automatiquement. S’il contient des sauvegardes, un avertissement précède le choix du fichier PG. Pour récupérer une sauvegarde existante, cliquez sur **Restaurer la version choisie**. Ne videz jamais l’historique pour importer.

Les archives ZIP de sauvegarde PG acceptent uniquement les entrées non chiffrées de type STORED ou DEFLATED. Ce contrôle préserve les sauvegardes existantes et n’ajoute aucune limite de taille aux parties.

**Bénévoles** — Utilisez les sauvegardes locales ou USB sans connecter Google. Ne demandez et ne partagez jamais de fichier JSON OAuth, de jeton ou d’identifiants.

**Responsable autorisé uniquement** — Si le client manque, ouvrez **Paramètres → Google Drive → Importer un client OAuth Google** et choisissez le fichier JSON d’origine du client de bureau sans le renommer. Excluez-le de tout paquet destiné à des tiers. La mise à jour conserve les profils et le client déjà importé pour le même utilisateur Windows. Si vous changez de client, autorisez à nouveau le même compte et vérifiez la destination.

[Español](GUIA.md) · [English](GUIDE.en.md) · [Português](../README.pt.md) · [Deutsch](GUIDE.de.md) · [简体中文](GUIDE.zh-CN.md) · [日本語](GUIDE.ja.md)

**Protection des sauvegardes.** Avant toute importation ou restauration, SavePhoenix refuse les index PG endommagés ou en double et les chemins ambigus. La limite de 16 Mio concerne uniquement `index.json`. Après une interruption de la restauration à plusieurs emplacements, la récupération vérifie le journal, les destinations et les copies précédentes avant de déplacer des fichiers. En cas d’échec, gardez le jeu fermé, conservez les fichiers et le journal et rétablissez l’accès à tous les emplacements avant de réessayer.

Cette bêta privée propose sept langues. Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語. Les essais sur Windows et Legion Go avec une clé USB et un compte Google réels restent à faire. Google-Test est réservé aux essais autorisés du responsable du projet. Ne le distribuez pas.

Le catalogue de Rescate 01 comprend Stardew Valley, Factorio, Cyberpunk 2077, The Witcher 3, Hades II et Fallout 4. Pour compléter les dix titres, la version ajoute Baldur's Gate 3 (Public), Skyrim (2011), Hades et Transistor. Pour les autres jeux, sélectionnez manuellement les fichiers ou les dossiers. Steam est facultatif.

Extrayez le portable dans un nouveau dossier et suivez les instructions du fichier ABRIR.txt. Choisissez **Français** dans le menu des langues. Le choix est mémorisé. Commencez avec des données fictives, sans Google.

## Premier essai sur ce PC

1. Créez un dossier de test contenant un fichier nommé `test.sav` avec le texte « partie A ». Dans **Ajouter**, donnez un nom au jeu fictif.
2. Cliquez sur **+ Dossier** et choisissez le dossier de test. Pour un vrai jeu, indiquez où il écrit la progression. Le dossier d’installation et le dossier des copies ont d’autres usages.
3. Choisissez **Sur ce PC uniquement** et **Au clic sur « Sauvegarder »**. Laissez le chemin de l’exécutable vide pour cet essai. Cliquez sur **Enregistrer la configuration**.
4. Fermez le jeu ou l’éditeur, cliquez sur **Sauvegarder** et vérifiez l’historique. Remplacez A par B, fermez l’éditeur et sauvegardez à nouveau.
5. Dans **Historique**, choisissez la première version puis **Restaurer la version choisie**. Annulez et vérifiez que B est intact. Recommencez, vérifiez le dossier et confirmez avec le jeu fermé. Le fichier doit retrouver A.

Pour une copie à la fermeture, indiquez l’exécutable réel du jeu, activez le mode automatique et laissez SavePhoenix ouvert. Le choix de synchroniser les copies est indépendant du moment où elles sont créées.

**Rechercher des parties connues** ouvre un menu sans consulter Steam. Nous recommandons la recherche par titre. Avec **Choisir par titre sans Steam**, choisissez un seul titre et vérifiez la source et le chemin avant de les accepter. Les dossiers de Hades, Hades II et Transistor peuvent inclure des réglages et des journaux. Utilisez **+ Fichiers** pour limiter la sélection. Pour vérifier les installations du catalogue, utilisez **Rechercher les jeux Steam installés (facultatif)**. **Explorer les dossiers locaux et Steam (avancé)** conserve la recherche précédente dans les dossiers locaux et la bibliothèque Steam principale. Vous pouvez aussi utiliser directement **+ Dossier** ou **+ Fichiers** dans l’éditeur.

## Documents et applications

Les profils d’applications et de documents existants restent accessibles. **Ajouter** ouvre directement la fiche de jeu. Évitez les mots de passe, clés et profils de navigateur. Le filtrage a ses limites. Fermez l’application avant la copie et la restauration. Ces profils sont manuels et locaux, sans détection de processus, Drive ou copie USB automatique.

## USB et archives

Sélectionnez une version dans **Historique**. Dans **Récupération et USB**, utilisez **Exporter la sauvegarde** pour copier une version sur une clé. Les ZIP ne sont pas chiffrés. Sur l’autre PC, créez un profil local manuel du même nom avec un historique vide. Utilisez les mêmes identifiants d’emplacement et les chemins locaux. Utilisez **Importer un ZIP SavePhoenix** puis choisissez explicitement la version à restaurer.

Pour une ancienne partie sans archive SavePhoenix, **Importer une partie existante** accepte un seul emplacement configuré. Vérifiez la source et la destination. La copie reste à part jusqu’à votre intervention. **Restaurer une partie importée** permet de choisir la copie, jeu fermé.

Pour la copie externe automatique d’un jeu, choisissez **Automatisation → Copie externe à la fermeture**. En cas d’attente, reconnectez le volume choisi, même si un autre disque porte la même lettre. Attendez la confirmation de copie avant de retirer la clé.

## Google Drive entre PC et Legion Go

La version standard est fournie sans identifiants Google. Si la configuration manque, demandez les instructions du responsable du test ou continuez en local.

1. Choisissez **Se connecter avec Google**. Autorisez l’accès dans le navigateur et vérifiez le compte dans SavePhoenix. Utilisez **Créer ou utiliser SavePhoenix** ou retrouvez le dossier via **Paramètres → Google Drive → Changer de dossier**.
2. Dans le profil du jeu, choisissez **Synchroniser les copies** puis **Sur ce PC + Google Drive**. Sauvegardez le jeu fermé et utilisez **Synchroniser et actualiser l’historique**. Vérifiez le transfert avant de changer de machine.
3. Sur l’autre appareil, utilisez le même compte et le même dossier. Dans **Bibliothèque Drive**, associez le jeu à son exécutable et à ses dossiers sur cet appareil. Vérifiez les identifiants des emplacements.
4. Cochez uniquement les jeux prêts, fermez-les et vérifiez le résumé avant de confirmer **Restaurer la sélection**. En cas de conflit, conservez les deux versions et comparez-les avant de choisir. Rouvrez le jeu pour vérifier la progression.

Avec Google OAuth en mode External/Testing et l’accès drive.file, le jeton d’actualisation expire après sept jours. Autorisez de nouveau le même compte. En cas d’expiration ou de révocation, les tentatives de cette session sont suspendues. Choisissez **Se connecter avec Google** et vérifiez le dossier avant de synchroniser. La copie locale est conservée. Vérifiez sa présence dans l’historique.

## Confidentialité et assistance

Les statistiques locales sont facultatives et limitées à la session. **Désactiver et effacer** supprime les compteurs en mémoire. Les fichiers déjà exportés restent sur le disque.

Après une interruption possible, vous pouvez examiner le rapport minimal, reporter la décision ou ignorer l’avis. La version affichée est celle de l’application actuelle. L’avis ne permet pas de déterminer la cause de l’arrêt.

Dans **Signaler un problème**, relisez le texte avant l’exportation. Les commentaires peuvent révéler des données privées. Le résumé JSON des statistiques et les photos originales nécessitent chacun un accord distinct. Vérifiez les données visibles et les métadonnées EXIF, notamment les coordonnées GPS.

Choisissez un dossier local non synchronisé, hors des parties et des destinations de sauvegarde. Si un volume externe configuré ne peut pas être vérifié, reconnectez-le ou vérifiez sa configuration. SavePhoenix ne détecte pas tous les services de synchronisation. Aucun envoi automatique ni destinataire prédéfini. Joignez le fichier manuellement après vérification si vous souhaitez le partager. Les signalements GitHub sont publics.

Sous Linux, avec un jeu simulé en cours, la consommation moyenne représentait 0,29 à 0,72 % d’un cœur selon le nombre de profils, pour environ 33 Mio de mémoire résidente. Aucune opération ZIP, sauvegarde, copie, synchronisation ou connexion réseau pendant le jeu ou lorsque son état était incertain. Ces mesures ne concernent pas Windows. Les captures peuvent montrer une ancienne version.

Une fois connecté à Google, ouvrez la bibliothèque Drive et choisissez **Exporter la bibliothèque sur USB**. Confirmez un dossier privé. Toutes les versions vérifiables déjà sur Drive sont copiées, même sans profil local. Les ZIP ne sont pas chiffrés. Attendez le résultat avant de retirer le support. Sans index ou si `complete` vaut false, l’export est incomplet.
