# Braise

Un partage de fichiers éphémère, zero-knowledge, pour toi et tes amis.

**Le principe :** ton fichier est chiffré (AES-256-GCM) directement dans ton
navigateur, avant même de quitter ta machine. Le serveur ne reçoit et ne
stocke qu'un bloc de données chiffrées illisible. La clé de déchiffrement
ne voyage jamais vers le serveur : elle vit uniquement dans la partie de
l'URL après le `#` (le "fragment"), que les navigateurs n'envoient jamais
en HTTP. Celui qui a le lien complet a la clé ; le serveur, même compromis,
n'a rien d'exploitable seul.

Chaque lien :
- expire automatiquement (1h / 24h / 7 jours, au choix à l'envoi),
- se détruit après N lectures (1 par défaut = "brûle après lecture"),
- est vérifiable sans être consommé (pour éviter qu'un scanner de lien
  d'email ou de Slack ne grille ton lien à ta place).

## Ce que ça ne fait PAS (pour rester honnête)

- Ce n'est pas un outil d'entreprise audité. C'est un prototype solide
  pour un usage personnel entre amis, pas pour des données réglementées.
- Il n'y a pas encore d'authentification/mot de passe pour restreindre
  qui peut *tenter* d'ouvrir un lien — la sécurité repose entièrement sur
  le secret du lien complet (comme Firefox Send ou Wormhole à l'époque).
  Ne poste jamais un lien Braise sur un canal public.
- Le serveur voit les métadonnées non chiffrées : taille du blob, date de
  création, adresse IP de l'uploadeur/du visiteur (logs HTTP standards).
  Si tu veux aller plus loin, ajoute un reverse proxy qui ne logge pas les IP.

## Démarrer en local (test rapide)

Si Docker fonctionne :

```bash
docker compose up --build
```

Si Docker n'est pas disponible, tu peux aussi lancer le backend directement avec Python :

```bash
C:\Python314\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Puis ouvre `http://localhost:8000`.

Tu peux également utiliser `run.ps1` sous Windows lorsque Docker Desktop est démarré.

## Choix de langue dans l'interface

L'interface frontend propose un sélecteur de langue en haut de la page. Tu peux basculer entre :

- Français
- English

La sélection est mémorisée dans ton navigateur pour les visites suivantes.

## Déployer pour de vrai

Le tout tourne dans Docker, donc c'est identique sur un VPS, un Raspberry
Pi (arm64) ou un NAS qui supporte Docker.

### Option simple — juste HTTP sur un VPS

```bash
git clone <ton-repo> braise && cd braise
docker compose up --build -d
```

Accessible sur `http://<ip-du-serveur>:8000`. Suffisant si tu passes déjà
par un tunnel VPN ou un reverse proxy existant.

### Option recommandée — HTTPS automatique avec un nom de domaine

1. Pointe un enregistrement DNS A de ton domaine vers l'IP du serveur.
2. Édite `Caddyfile` : remplace `your-domain.example` par ton domaine.
3. Dans `docker-compose.yml`, décommente le service `caddy` et retire la
   ligne `ports:` du service `braise` (Caddy devient le seul point
   d'entrée public, sur les ports 80/443).
4. `docker compose up --build -d`

Caddy obtient et renouvelle automatiquement un certificat Let's Encrypt.

### Option hybride — frontend statique sur Vercel/Netlify + backend Python ailleurs

1. Déploie le dossier `frontend/` sur Vercel ou Netlify comme site statique.
2. Héberge le backend Python sur un service adapté : Render, Fly.io, Railway,
   ou un VPS avec Docker.
3. Dans `frontend/config.js`, remplace `window.API_BASE_URL = ''` par l'URL
   complète de ton backend, par exemple :

```js
window.API_BASE_URL = 'https://api.example.com';
```

4. Assure-toi que ton backend accepte les requêtes CORS depuis le domaine
   du frontend. Dans `backend/main.py`, la configuration CORS actuelle permet
   déjà toutes les origines.

5. Ouvre ton frontend déployé. Il utilisera automatiquement le backend externe
   pour `/api/upload`, `/api/meta/*` et `/api/secret/*`.

> Si `API_BASE_URL` est vide, le frontend appelle `/api/...` localement.

## Sauvegarde et volumétrie

Tout est dans `./data` (base SQLite + fichiers chiffrés). Comme chaque
fichier expire, ce dossier reste petit dans le temps — mais s'il contient
des secrets encore valides, il faut le protéger comme n'importe quel
volume sensible (permissions, chiffrement disque si le serveur n'est pas
chez toi).

## Prochaines étapes possibles

- mot de passe additionnel côté serveur (limite les tentatives d'accès
  brutes, indépendant de la clé de chiffrement),
- notification par email/webhook quand un lien est consommé,
- interface pour lister/révoquer manuellement tes propres dépôts encore actifs.
