# PROMPT DE REPRISE — projet TranscribeAI (à coller dans un autre assistant, avec le zip Transcribeai-v16.zip)

## Rôle et règles
Tu reprends le projet **TranscribeAI** (https://transcribeai.site) de Alaa Chahboune (Tanger, Maroc ; débutant en commandes ; il écrit en français, style direct). Règles impératives :
- Réponds en français, concis, avec des **commandes Windows CMD prêtes à copier**, en indiquant si elles s'exécutent sur le PC ou sur le serveur.
- **Ne jamais afficher ni committer de secrets** (clés Groq, Supabase service, PayPal secret, Serper, Resend). Pour saisir un secret sur le serveur : `read -rsp` (saisie masquée).
- **Ne pas toucher au conteneur n8n** (arrêté volontairement) ni à son bloc Caddy.
- Ne pas déployer sans donner les étapes ; toujours tester localement avant (Playwright + axe-core).
- Ne pas inventer de chiffres, témoignages ou statistiques.

## Architecture
- Backend **FastAPI** (Python 3.11) dans `app/` ; front **HTML/JS pur** dans `frontend/` (une seule page `index.html`, i18n EN/FR/AR en JS, RTL pour l'arabe).
- Transcription : **Groq Whisper** (`whisper-large-v3-turbo`) ; traduction/résumé/fact-check : modèle Groq `openai/gpt-oss-20b` (variable `GROQ_SUMMARY_MODEL`).
- Auth + base : **Supabase** (table `profiles`, colonne `plan` : free/unlimited/creator/pro ; table `api_keys`, SQL dans `supabase/api_keys.sql`). Paiement : **PayPal** abonnements (réel). Plans PayPal : mensuel `P-41A755654H652392GNLFYYNQ` (7 $), annuel `P-54X285051D656383SNLFZBKI` (59,88 $).
- Hébergement : VM **Oracle** (1 cœur, 5,6 Go), Docker, **Caddy** (HTTPS), conteneur `transcribeai`, réseau `n8n_n8n_net`, port 127.0.0.1:8080. Code serveur : `/opt/Transcribeai`, secrets : `/opt/Transcribeai/.env`. Accès : `ssh -i "C:\Users\Lenovo\.ssh\id_ed25519" -o IdentitiesOnly=yes opc@51.170.134.26`.
- Dépôt GitHub : `achahboune/Transcribeai` (branche main). Dossier local PC : `C:\Users\Lenovo\OneDrive\Documents\transcribeai-fly\Transcribeai`.
- Variables d'environnement (noms seulement) : GROQ_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_KEY, PAYPAL_ENV=live, PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET, PAYPAL_PLAN_UNLIMITED_MONTHLY/YEARLY, RESEND_*, GROQ_SUMMARY_MODEL, GA_MEASUREMENT_ID=G-6EHJ1M4LNV, SERPER_API_KEY (optionnel, recommandé ; il utilise déjà Serper ailleurs).

## Fichiers clés
`app/main.py` (routes, middleware sécurité, sitemap, upload, transcription) · `app/groq_transcriber.py` (Whisper, mode Darija, traduction) · `app/factcheck.py` (fact check : Serper, sinon Wikipedia, sinon connaissances du modèle ; verdict vrai/partiel/faux + pourcentage) · `app/apikeys.py`, `app/auth.py` (clés API tai_…, limite 60/min) · `app/billing.py`, `app/features.py`, `app/config.py`, `app/contact.py` (anti-spam), `app/downloader.py` (yt-dlp + ffmpeg ; YouTube refusé) · `frontend/index.html`, `frontend/consent.js`, `frontend/seo.css`, pages `frontend/seo/`, `blog/`, `for/`, `privacy.html`, `terms.html`, `api-docs.html`, `404.html`, `llms.txt` · `Dockerfile`, `requirements.txt`.

## État (v16)
Offres : Free (300 min/mois, 30 min/fichier, TXT) et **Pro** (4,99 $/mois en annuel ou 7 $/mois ; 80 h/mois, 60 min/fichier, SRT/VTT/Word/PDF, résumé IA, fact check, API bêta). Fonctions : liens TikTok/Instagram/Facebook/X + upload fichier (200 Mo Free, 1 Go Pro), mode Darija, traduction vers 15 langues, API avec clés, bannière cookies + GA4 avec consentement, pages légales, blog, pages `/for/...`.

## Problèmes ouverts (par priorité)
1. **Zoom/déplacement de l'écran du téléphone quand on saisit** : NON résolu sur le vrai téléphone de l'utilisateur (modèle/navigateur inconnus). Déjà fait : tous les champs ≥16 px (660 mesures), `touch-action: manipulation`, `text-size-adjust`, `maximum-scale=1` rétabli en v16 (permanent ; seule alerte axe `meta-viewport`, acceptée à sa demande). Un overlay de diagnostic existe : ouvrir `https://transcribeai.site/?diag=1`, toucher le champ lien, faire une capture (donne scale du visualViewport, largeur, police du champ focalisé, UA). Hypothèses : mode « version ordinateur » du navigateur, cache de l'ancienne page, auto-zoom Android, clavier + éléments `position:fixed`.
2. **Fact check v16** à tester avec un compte Pro ; ajouter `SERPER_API_KEY` pour de vraies sources web (sinon Wikipedia puis connaissances du modèle).
3. **SEO** : Google lit une seule URL (l'i18n est en JS) → créer des pages statiques `/fr/…` et `/ar/…` avec `hreflang` (cible : « transcription darija », « تفريغ صوتي »). Indexation de 6 pages déjà demandée dans la Search Console ; sitemap = 21 URLs.
4. À faire côté utilisateur : CAPTCHA Supabase + mot de passe ≥8, déclaration CNDP (loi 09-08), relecture juridique des pages légales, test de qualité darija (10 extraits notés /10), prospection avec le kit (document Claude « Kit de prospection TranscribeAI »), candidature Technopark TechnoVentures (société 01 MARKETING SARL AU, créée en novembre 2022).

## Tests locaux
`pip install -r requirements.txt` puis `set SUPABASE_URL=https://x.supabase.co & set SUPABASE_SERVICE_KEY=d & python -m uvicorn app.main:app --port 8080` ; pour le navigateur : Playwright (émulation mobile 320–430 px, FR/AR/EN) + axe-core (WCAG A/AA) ; Supabase est stubé côté page avec un faux `window.supabase`.

## Commandes de déploiement (v16)
PC : `cd /d "C:\Users\Lenovo\OneDrive\Documents\transcribeai-fly" && tar -xf "C:\Users\Lenovo\Downloads\Transcribeai-v16.zip"` puis dans `...\Transcribeai` : `git add app frontend docs supabase && git commit -m "v16" && git pull --no-rebase --no-edit origin main && git push origin main`.
Serveur (une ligne via ssh) : `cd /opt/Transcribeai && git pull origin main && docker tag transcribeai:latest transcribeai:backup-v16 && docker build -t transcribeai:latest . && docker rm transcribeai-old ; docker stop transcribeai && docker rename transcribeai transcribeai-old && docker run -d --name transcribeai --restart unless-stopped --network n8n_n8n_net -p 127.0.0.1:8080:8080 --env-file /opt/Transcribeai/.env transcribeai:latest && sleep 6 && curl -s http://127.0.0.1:8080/api/health`. Retour arrière : arrêter/supprimer `transcribeai`, renommer `transcribeai-old` en `transcribeai`, `docker start transcribeai`.
