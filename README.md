<p align="center">
  <a href="https://www.roohandclay.in">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/logo-reverse.svg">
      <img src="frontend/public/brand/logo.svg" alt="Rooh & Clay" width="360">
    </picture>
  </a>
</p>

<p align="center"><em>Handcrafted for the soul.</em></p>

<p align="center">
  <a href="https://github.com/shinewithsachin/rooh-and-clay/actions/workflows/ci.yml"><img src="https://github.com/shinewithsachin/rooh-and-clay/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/shinewithsachin/rooh-and-clay/actions/workflows/deploy.yml"><img src="https://github.com/shinewithsachin/rooh-and-clay/actions/workflows/deploy.yml/badge.svg" alt="Deploy"></a>
</p>

<p align="center"><strong><a href="https://www.roohandclay.in">www.roohandclay.in</a></strong></p>

---

Rooh & Clay is a direct-to-customer e-commerce platform for an Indian handmade-goods brand. It has a fast storefront, a back office for running the shop (the **Studio**), UPI payments, invoicing, verified reviews and an AI support assistant. It runs in production on managed free tiers, and every merge to `main` is tested and deployed automatically.

| Collection | What it sells |
|---|---|
| **Shila** · The Stone Atelier | Jesmonite trays, coasters, vases, bookends, bowls |
| **Lau** · The Candle Studio | Soy candles, with a live candle customiser (size, scent, wax colour, label, gift wrap) |
| **Mrittika** · The Earthen Kitchen | Mitti handi, matka, kulhad, tawa, dahi handi, platters |

## Contents

[Features](#features) · [Architecture](#architecture) · [Tech stack](#tech-stack) · [Run locally](#run-locally) · [Testing](#testing) · [Deployment](#deployment) · [Security](#security) · [Performance](#performance) · [Data model](#data-model) · [Project layout](#project-layout) · [Roadmap](#roadmap) · [Documentation](#documentation) · [License](#license)

## Features

**For shoppers**
- Three collections, search from any page, product photos with a second photo on hover, and star ratings on every card.
- A live candle customiser, priced by the server.
- A bag that re-checks stock and prices live, and a checkout that fills in city and state from the PIN code (India Post's 19,299 PIN codes, bundled).
- **UPI** (one tap into GPay, PhonePe or Paytm on a phone, or a QR code on a computer) or cash on delivery, with coupons and MRP discounts.
- An account with order tracking, PDF invoices, verified-buyer reviews with photos, and password reset by email.
- Help through an **AI support chat** ([SupportOps Copilot](https://github.com/shinewithsachin/supportops-copilot)) that answers product questions, tracks orders and raises refund requests, plus WhatsApp.

**For the shop (Studio)**
- Orders with a timeline, shipping details (courier and tracking number), payment confirmation and printable invoices, numbered without gaps per financial year.
- Products with MRP and discount, photo uploads, and stock with a full inventory history.
- Coupons with rules (caps, minimum order, dates, usage limits, first order only), review moderation with public replies, and settings for payments, shipping, customer care and the storefront.

**Platform**
- Search engines: sitemap, robots.txt, product data for Google's rich results, and link previews on WhatsApp and Facebook.
- Compliance: privacy policy (Digital Personal Data Protection Act 2023), refund policy and a grievance officer.
- Security hardening across sign-in, pricing, uploads and headers ([details](#security)).

How each feature works, and where to change it, is in the **[Studio guide](docs/STUDIO-GUIDE.md)**.

## Architecture

```mermaid
flowchart LR
    U["Shopper's browser"] -->|"HTTPS"| V
    subgraph V["Vercel: www.roohandclay.in"]
        S["React storefront and Studio<br/>static build on a global CDN"]
        P["Proxy<br/>/api, /uploads, /robots.txt, /sitemap.xml"]
    end
    P --> R["Render: FastAPI API<br/>Docker image from GHCR"]
    R --> N[("Neon PostgreSQL<br/>catalogue, orders, photos")]
    R -->|"HTTPS API"| B["Brevo<br/>transactional email"]
    U -.->|"chat bubble in an iframe"| SO["SupportOps Copilot<br/>AI support agent"]
```

**Design decisions**
- **One origin for the browser.** Vercel proxies the API under the site's own domain, so sign-in cookies (httpOnly, `SameSite=Strict`) and CSRF checks work unchanged, including on Safari, which blocks third-party cookies. There is no CORS to configure.
- **Pages never wait for the API.** The storefront is static on Vercel's CDN, so it loads instantly even while the free Render instance is asleep. Vercel waits up to 120 seconds for the API to wake.
- **Photos live in PostgreSQL.** Render's free disk is wiped on every deploy, so uploads are stored in a `media` table and served with `CDN-Cache-Control: immutable`. Vercel's CDN keeps each photo after its first view, so the database serves it once.
- **Email over HTTPS.** Render's free tier blocks SMTP ports, so email goes through Brevo's API, with SPF and DKIM set up for the domain.
- **Only tested code ships.** Vercel's own Git deploys are switched off for `main`. The Deploy workflow ships the storefront only after CI passes and the new API reports healthy, and it refuses to deploy if the proxy points at a different API or the link-preview image URL is not absolute.
- **The database enforces the rules.** Stock is reserved with a conditional `UPDATE` so the last piece is never sold twice, invoice numbers are issued inside the order transaction, and `CHECK` constraints keep totals, discounts and ratings valid.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript (strict mode), Vite, React Router 7 |
| Backend | FastAPI on Python 3.13, served by Uvicorn |
| Database | PostgreSQL (18 locally and in CI, Neon in production), SQLAlchemy 2.0 (async) with asyncpg, Alembic migrations |
| Validation | Pydantic v2 |
| Authentication | Argon2id password hashing, JWT access token and rotating refresh token in httpOnly cookies |
| Documents and media | fpdf2 with HarfBuzz shaping (invoices with ₹ and Hindi), Pillow (WebP photos), segno (UPI QR codes) |
| Email | Brevo HTTPS API, or any SMTP server |
| Hosting | Vercel (storefront and proxy), Render (API container), Neon (database), GitHub Container Registry (images) |
| CI/CD | GitHub Actions |
| Tests | pytest, pytest-asyncio, httpx |

## Run locally

Prerequisites: Windows, Python 3.13, Node 22, PostgreSQL 18.

**1. Database.** Put a strong password into `backend/scripts/create_db.sql` and run it once as the `postgres` superuser, for example in DBeaver. It creates a `rooh_app` login with no superuser rights, the `rooh_and_clay` database and the `rooh_and_clay_test` database.

**2. Backend:**

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python scripts\setup.py <rooh_app-password>   # writes .env with random secrets
.venv\Scripts\python -m alembic upgrade head                 # creates the tables
.venv\Scripts\python -m app.seed                             # 3 collections, 18 products, admin account
```

**3. Frontend:**

```powershell
cd frontend
npm install
npm run build
```

**4. Run.** Double-click `start.cmd` (or run `.\start.ps1`, adding `-Dev` for hot reload). It checks PostgreSQL and the port, applies new migrations, rebuilds the storefront if the frontend changed, starts the server and opens the browser. One port serves the API and the site. To start it by hand:

```powershell
cd backend
.venv\Scripts\python -m app.serve --port 8000
```

Open http://localhost:8000 and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `backend/.env`, then open **Studio** in the menu. Interactive API docs are at http://localhost:8000/api/docs (disabled when `ENVIRONMENT=production`).

**Development with hot reload** (two terminals):

```powershell
cd backend;  .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
cd frontend; npm run dev        # http://localhost:5173, proxies /api to :8000
```

### Windows notes

- `app.serve` listens on both 127.0.0.1 and ::1 (still this computer only). On Windows, `localhost` tries IPv6 first, so this avoids a 2-second delay on every new connection.
- Use a **single worker on Windows**. In testing, `--workers 4` on Windows left about 1% of connections hanging, because of how Uvicorn shares its listening socket between processes there; the same code ran cleanly as one process. On Linux, run one worker per CPU core:

  ```bash
  uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers $(nproc) \
    --proxy-headers --forwarded-allow-ips=127.0.0.1 --no-server-header
  ```

### Temporary public link

`share.ps1` starts the server in sharing mode: docs hidden, only your link allowed to sign in or order, and real visitor IPs passed to the rate limits. It never changes `.env`.

```powershell
# after forwarding port 8000 as Public in VS Code's Ports panel:
powershell -ExecutionPolicy Bypass -File .\share.ps1 -PublicUrl https://<your-id>-8000.inc1.devtunnels.ms
```

Stop sharing with Ctrl+C, and remove the forwarded port in VS Code.

## Testing

```powershell
cd backend;  .venv\Scripts\python -m pytest -q      # 67 end-to-end API tests on rooh_and_clay_test
cd frontend; npm run typecheck                      # strict TypeScript
```

The tests run against a real PostgreSQL database, which is wiped and re-seeded on every run. They cover sign-in and lockout, refresh-token reuse detection, CSRF, server-side pricing, authorisation, overselling, coupons, invoices, fulfilment, reviews and photo storage, the storefront and SEO routes, email delivery and catalogue transfer. CI runs them on every pull request, after applying every migration to an empty PostgreSQL 18.

**Verified results** (Windows laptop, PostgreSQL 18, Chrome):

| Check | Result |
|---|---|
| Cross-process race | 40 buyers on 2 separate server processes competing for the last 4 units: exactly 4 orders, 36 clean "sold out" responses, stock ends at 0 |
| Browser walkthrough (production build) | register → customise candle → bag → checkout → confirmation → admin sees the order, with no JavaScript, console or CSP errors |
| Load (1 worker) | about 1,000 requests per second with 0 errors at 200 concurrent clients, using a load generator on the same laptop |
| Layout | no horizontal overflow at 390 px phone width |

## Deployment

| Piece | Service | Notes |
|---|---|---|
| Storefront and proxy | **Vercel** | Static build on a global CDN at [www.roohandclay.in](https://www.roohandclay.in); `roohandclay.in` redirects to it |
| API | **Render** (Singapore) | Docker image from GHCR; sleeps after 15 minutes idle, so the first API call after that takes about a minute |
| Database | **Neon** (AWS Singapore) | PostgreSQL, including uploaded photos |
| Email | **Brevo** | HTTPS API, sender `hello@roohandclay.in`, domain authenticated |
| Customer support | **SupportOps Copilot** | Chat bubble loaded only when its two GitHub variables are set |
| CI/CD | **GitHub Actions** | `ci.yml` on every pull request and on `main`; `deploy.yml` after CI passes on `main` |

```mermaid
flowchart LR
    PR["Pull request"] --> CI["CI: migrations on empty Postgres 18,<br/>API tests, TypeScript build, Docker build"]
    CI -->|"merge to main"| IMG["Build image,<br/>push to GHCR"]
    IMG --> RD["Render deploy hook<br/>with that exact image"]
    RD --> H1["Health check<br/>on the new API"]
    H1 --> VD["Vercel build and deploy<br/>with proxy and link-preview guards"]
    VD --> H2["Health check<br/>through the site's proxy"]
```

Database migrations run when the API container starts. Setup guides:
- **[deploy/RENDER-VERCEL.md](deploy/RENDER-VERCEL.md)**: the current production setup (Vercel, Render, Neon, Brevo, GitHub secrets and variables, custom domain).
- **[deploy/DEPLOY.md](deploy/DEPLOY.md)**: the alternative, one server in India (Oracle Cloud Always Free in Mumbai, or AWS Lightsail) with Docker Compose, Caddy for HTTPS and daily backups.

## Security

| Area | How it is handled |
|---|---|
| Passwords | Argon2id, hashed in a thread pool so the event loop never blocks. Unknown emails take the same time as wrong passwords, so attackers cannot discover which accounts exist. |
| Sessions | 15-minute JWT access token and 7-day refresh token, in `httpOnly`, `SameSite=Strict` cookies (`Secure` in production). JavaScript cannot read them. |
| Refresh rotation | Each refresh issues a new token and locks the old token's row (`SELECT … FOR UPDATE`). Reusing an old token (a sign of theft) revokes the whole session, and that revocation is committed even though the request fails. |
| Brute force | Accounts lock for 15 minutes after 5 wrong passwords, using an atomic counter. Failed sign-ins and checkouts each have their own per-IP limit, and there is a global API budget per IP. |
| Authorisation | Customer and admin roles. Admin rights are checked against the database on every request. Customers get a 404 for orders that are not theirs. |
| CSRF | SameSite=Strict cookies, a required `X-Requested-With` header and an Origin allow-list. |
| Input | Pydantic models reject unknown fields (`extra="forbid"`), so a browser cannot send its own price. All SQL goes through SQLAlchemy as parameterised queries, and LIKE wildcards are escaped. |
| Prices | The server prices every order, including candle options and coupons. |
| Photo uploads | Product photos are admin only; review photos need a delivered order and are limited to 20 per customer per 10 minutes. Both have a 10 MB limit. Each file must decode as a real JPEG, PNG or WebP image, and "decompression bomb" images are refused. Every photo is re-encoded to WebP, which strips metadata such as phone GPS location and neutralises disguised files. Saved names are random. |
| Request size | API bodies are capped at 64 KB, and photo uploads at 10 MB. The cap applies even to streamed bodies that declare no length. |
| Database account | In the self-hosted setup the app connects as `rooh_app`, which cannot create roles or databases. |
| Headers | Strict Content-Security-Policy, `X-Frame-Options: DENY`, nosniff, a strict referrer policy, a permissions policy, and HSTS in production. |
| Secrets | None in the repository. Production secrets live in Render's environment and GitHub Actions secrets. |

## Performance

| Technique | Detail |
|---|---|
| Async workers | Each Uvicorn worker is fully async (asyncpg) with a pooled set of database connections; self-hosted setups run one worker per CPU core. |
| No overselling | Stock is reserved with `UPDATE … SET stock = stock - n WHERE stock >= n`. Postgres row locks serialise concurrent buyers of the same product, and locks are taken in product-id order to avoid deadlocks. |
| Caching | The catalogue is cached in each worker for 30 seconds, and HTTP caching uses `stale-while-revalidate`. Built files are fingerprinted and cached for a year, and photos are cached by the CDN. Responses are gzip-compressed. |
| Middleware | Pure ASGI middleware with no per-request task overhead. |
| Frontend | Each page is loaded on demand, and the storefront refreshes expired sessions without the shopper noticing. |

**Connection budget:** workers × (`DB_POOL_SIZE` + `DB_MAX_OVERFLOW`) must stay below the Postgres `max_connections` setting. With 4 workers at 10 + 10, that is 80 connections at peak. Production on Render uses 1 worker at 5 + 5.

## Data model

All tables are in the `public` schema.

| Table | What it holds |
|---|---|
| `users` | Customer and admin accounts. Passwords are stored only as Argon2 hashes. |
| `refresh_tokens` | Sign-in sessions, stored as hashes. Expired rows are deleted automatically every 6 hours. |
| `password_reset_tokens` | Single-use reset links, stored as hashes, valid for 30 minutes. Old ones are deleted automatically. |
| `categories` | The three collections: Shila, Lau and Mrittika. |
| `products` | Products, prices, stock and photo links (`images`). |
| `media` | Uploaded photos as WebP (full and small size), served at `/uploads/...` and cached by the CDN. |
| `stock_movements` | **Inventory history**: every stock change (opening, sold, cancelled or edited), who made it, and the level after it. |
| `orders` | Orders, delivery address, totals, coupon discount, payment method and when it was paid, invoice number and frozen business details (`seller`). `checkout_token` prevents duplicate orders. |
| `order_items` | The items in each order, with the price paid and any candle personalisation. |
| `order_events` | The order timeline: each status change, when it happened and who made it. |
| `shipments` | Courier, tracking (AWB) number and link, plus shipped and delivered dates. |
| `invoice_counters` | The last invoice number issued in each financial year, which keeps numbering gapless. |
| `coupons` | Discount codes and their rules (type, value, minimum order, dates, limits, first order only, shown to shoppers). |
| `reviews` | Verified-buyer reviews: stars, text, photo links, the delivered order, visible or hidden, and the shop's public reply. One per customer per product. |
| `store_settings` | Settings edited in the Studio: invoice details, customer care, payments and shipping, and the storefront. |
| `alembic_version` | Which database migration has been applied. Don't edit it. |

**Built into the database itself:** stock can never go negative, an order's total must equal its subtotal plus shipping minus its discount, a discount can't exceed the subtotal, amounts can't be negative, ratings stay between 1 and 5, and a customer can only review a product once. Every foreign key is indexed.

**Changing the schema:** edit `backend/app/models.py`, then:

```powershell
.venv\Scripts\python -m alembic revision --autogenerate -m "describe the change"
.venv\Scripts\python -m alembic upgrade head
```

## Project layout

```
backend/
  app/main.py            app factory, error format, photo route, serves the built storefront locally
  app/config.py          settings from environment / .env (pydantic-settings)
  app/db.py              async engine + session dependency
  app/models.py          SQLAlchemy models
  app/schemas.py         Pydantic request bodies (camelCase, extra="forbid")
  app/serializers.py     response shapes
  app/security.py        Argon2, JWT, refresh-token rotation, cookies
  app/deps.py            current user / admin dependencies
  app/middleware.py      security headers, CSRF guard, API rate limit, body size caps
  app/routers/           auth, catalog, orders, coupons, reviews, admin, uploads, pincodes
  app/reviews.py         who may review, public review shape, unused-photo clean-up
  app/coupons.py         coupon rules and discount maths
  app/pricing.py         server-side pricing of a bag
  app/mailer.py          emails (Brevo API or SMTP, or saved to outbox/ locally)
  app/seo.py             robots.txt, sitemap.xml, link-preview URLs
  app/images.py          photo validation, WebP re-encoding, storage in the media table
  app/seed.py            idempotent seed data
  app/data/              India Post PIN code directory, invoice logo
  alembic/               migrations
  scripts/               setup, catalogue transfer, PIN code refresh
  tests/                 pytest suite
  brand/                 logo kit: SVG and PNG files and usage guide
frontend/
  src/api.ts             fetch client with silent token refresh
  src/types.ts           shared API types
  src/supportChat.ts     loads the SupportOps Copilot chat bubble
  src/pages/             Home, Shop, Product (customiser, reviews), Bag, Checkout, Account, orders, reviews, policies, Studio (admin/)
  src/components/        Layout, ProductCard, ProductArt (SVG illustrations), Stars, Reviews, Care (unboxing note, WhatsApp), guards
  src/context/           auth, bag, toasts
  vercel.json            proxy rewrites, security headers, caching
deploy/                  Dockerfile, Render + Vercel guide, single-server Docker Compose setup
docs/                    Studio guide
.github/workflows/       ci.yml, deploy.yml
```

## Roadmap

- **Card payments and automatic UPI confirmation** through a gateway such as Razorpay, with webhook signatures verified on the server.
- **GST invoices** with HSN codes, once the business has a GSTIN.
- **Saved addresses, wishlists and return tracking.** Checkout pre-fills the last address, and returns are handled on WhatsApp for now.
- **SMS order updates.**
- **Order sync to SupportOps Copilot**, replacing the manual import.
- **Redis** for rate limits and cache invalidation when the API runs on more than one server.

## Documentation

| Document | For |
|---|---|
| [docs/STUDIO-GUIDE.md](docs/STUDIO-GUIDE.md) | Running the shop: orders, payments, coupons, reviews, settings, the AI chat and the launch checklist |
| [deploy/RENDER-VERCEL.md](deploy/RENDER-VERCEL.md) | The production setup on Vercel, Render, Neon and Brevo |
| [deploy/DEPLOY.md](deploy/DEPLOY.md) | Self-hosting on one server |
| [backend/brand/README.md](backend/brand/README.md) | The logo kit and how to use it |
| [backend/app/data/PINCODES-SOURCE.md](backend/app/data/PINCODES-SOURCE.md) | Source and licence of the PIN code data |

## License

Copyright © 2026 Sachin Kumar (Rooh & Clay). All rights reserved. The source is public to read, not to reuse: running, copying or redistributing it, and using the brand, logo or photos, need written permission. Bundled fonts and the PIN code data keep their own open licences. See [LICENSE](LICENSE).
