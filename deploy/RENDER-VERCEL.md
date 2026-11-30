# Deploying Rooh & Clay on Render + Vercel + Neon (free tiers)

The other option to [DEPLOY.md](DEPLOY.md) (one Oracle VM with Docker Compose). Here each piece runs on a managed free tier:

| Piece | Service | Notes |
|---|---|---|
| Storefront | **Vercel** (Hobby) | Static build on a global CDN, so pages load instantly even while the API sleeps |
| API | **Render** web service (Free, Singapore), image from **GHCR** | Sleeps after 15 minutes idle; the first API call after that takes about a minute |
| Database | **Neon** (Free, AWS Singapore) | Also stores uploaded photos (table `media`), so they survive Render restarts |
| Email | **Brevo** HTTPS API | Render free blocks SMTP ports |
| CI/CD | **GitHub Actions** | `ci.yml` on every PR; `deploy.yml` after CI passes on `main` |

**One origin for the browser.** Vercel forwards `/api/*`, `/uploads/*`, `/robots.txt` and `/sitemap.xml` to Render ([`frontend/vercel.json`](../frontend/vercel.json)). Sign-in cookies (httpOnly, `SameSite=Strict`) and CSRF checks work unchanged, including on Safari, which blocks third-party cookies. Vercel waits up to 120 seconds for a sleeping Render instance. Photos are sent with `CDN-Cache-Control`, so Vercel's CDN keeps them after the first view.

**Pipeline:** PR -> CI (migrations on an empty Postgres 18, backend tests, frontend type check and build, Docker build). `main` -> CI -> Deploy: image to GHCR -> Render deploy hook (that exact image) -> `/api/health` -> Vercel build and deploy -> `<site>/api/health` through the proxy. The Vercel job refuses to deploy if `vercel.json` doesn't point at `BACKEND_URL` or if the build lacks the absolute link-preview image URL.

## 1. Neon

1. New project `rooh-and-clay`, region **AWS Asia Pacific (Singapore)**.
2. **Connect** -> turn **Connection pooling off** -> copy the string and change it to
   `postgresql+asyncpg://USER:PASSWORD@HOST/neondb?ssl=require` (drop `sslmode` and `channel_binding`).

## 2. Brevo

1. Sign up, then **Senders, domains & dedicated IPs** -> add sender `hello@roohandclay.in` and confirm the code sent to that mailbox.
2. **SMTP & API** -> **API keys** -> create a key (`xkeysib-...`).

## 3. Render

1. GitHub -> Settings -> Developer settings -> **Personal access tokens (classic)** -> scope **read:packages** only. The repo is private, so its image is private.
2. Render -> **Settings** -> **Registry credentials** -> add: registry GitHub, username, that token.
3. **New** -> **Web Service** -> **Existing image** `ghcr.io/<you>/rooh-and-clay:latest` with that credential, name `rooh-and-clay-api`, region **Singapore**, instance **Free**.
4. Environment:

   | Key | Value |
   |---|---|
   | `ENVIRONMENT` | `production` |
   | `DATABASE_URL` | the Neon URL from step 1 |
   | `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `5` |
   | `JWT_ACCESS_SECRET` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `SITE_URL` | `https://<your-site>.vercel.app` |
   | `ALLOWED_ORIGINS` | `["https://<your-site>.vercel.app"]` (the CSRF check compares the browser's Origin) |
   | `WEB_WORKERS` | `1` (512 MB instance) |
   | `BREVO_API_KEY` / `MAIL_FROM` | your key / `Rooh & Clay <hello@roohandclay.in>` |

   Render sets `PORT`; the image reads it.
5. Health check path: `/api/health`. Settings -> **Deploy Hook**: copy the URL.
6. If Render's address isn't exactly `https://rooh-and-clay-api.onrender.com`, change the four rewrites in `frontend/vercel.json` to match.

## 4. First data (from your computer)

Your computer must resolve `*.neon.tech` (if it can't, set Windows DNS to 1.1.1.1 / 8.8.8.8). In `backend`:

```powershell
# 1. Export the catalogue from your local shop (uses backend\.env as usual)
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python scripts\catalog_transfer.py export ..\catalog-export.zip

# 2. Point this window at Neon (environment variables win over backend\.env)
$env:DATABASE_URL = '<the Neon URL>'
$env:ADMIN_EMAIL = 'hello@roohandclay.in'
$env:ADMIN_PASSWORD = '<a strong password for the Studio>'
.\.venv\Scripts\python -m alembic upgrade head        # Render does this too; harmless to repeat
.\.venv\Scripts\python -m app.seed                    # collections, products and the admin account
.\.venv\Scripts\python scripts\catalog_transfer.py import ..\catalog-export.zip   # your prices, stock, photos, settings

# 3. Back to local
Remove-Item Env:DATABASE_URL, Env:ADMIN_EMAIL, Env:ADMIN_PASSWORD
```

## 5. Vercel

1. Import the repo, **Root Directory** `frontend`, framework Vite. No environment variables are needed: `/api` is proxied.
2. IDs for GitHub: Project -> Settings -> General -> **Project ID**; Team -> Settings -> General -> **Team ID**; Account Settings -> **Tokens** -> create one.

## 6. GitHub: secrets and variables

**Secrets:** `RENDER_DEPLOY_HOOK_URL`, `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.

**Variables:**

| Variable | Value |
|---|---|
| `BACKEND_URL` | `https://rooh-and-clay-api.onrender.com` |
| `SITE_URL` | `https://<your-site>.vercel.app` (later `https://roohandclay.in`) |
| `SUPPORTOPS_URL`, `SUPPORTOPS_WIDGET_KEY` | optional: the SupportOps Copilot chat bubble (dashboard URL, and the key from its Settings) |

## Custom domain later

Add `roohandclay.in` in Vercel -> Domains and set the DNS records it shows (your Zoho MX records stay as they are). Then update `SITE_URL` (GitHub variable and Render), `ALLOWED_ORIGINS` on Render, and redeploy.
