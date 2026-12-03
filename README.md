# Rooh & Clay

Handcrafted for the soul. An e-commerce site for three collections:

| Collection | What it sells |
|---|---|
| **Shila** · The Stone Atelier | Jesmonite trays, coasters, vases, bookends, bowls |
| **Lau** · The Candle Studio | Soy candles, with a live candle customiser (size, scent, wax colour, label, gift wrap) |
| **Mrittika** · The Earthen Kitchen | Mitti handi, matka, kulhad, tawa, dahi handi, platters |

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript (strict mode), Vite, React Router |
| Backend | FastAPI on Python 3.13, served by Uvicorn |
| Database | PostgreSQL, with SQLAlchemy 2.0 (async) and asyncpg |
| Migrations | Alembic |
| Validation | Pydantic v2 |
| Authentication | Argon2id password hashing, JWT access token and rotating refresh token in httpOnly cookies |
| Tests | pytest, pytest-asyncio, httpx |

## First-time setup (Windows)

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

## Run

**Shortcut:** double-click `start.cmd` (or run `.\start.ps1`, add `-Dev` for hot reload). It checks PostgreSQL and the port, applies new migrations, rebuilds the storefront if the frontend changed, starts the server and opens the browser. The manual commands follow.

**On this Windows machine:** one port serves the API and the site.

```powershell
cd backend
.venv\Scripts\python -m app.serve --port 8000
```

`app.serve` listens on both 127.0.0.1 and ::1 (still this computer only). On Windows, `localhost` tries IPv6 first, so this avoids a 2-second delay on every new connection.

> Use a **single worker on Windows**. In testing, `--workers 4` on Windows left about 1% of connections hanging. This is a limitation of how Uvicorn shares its listening socket between processes on Windows, and the same code ran cleanly as one process. To use more cores on Windows, run several single-worker instances on different ports behind a reverse proxy.

**On a Linux server (production):** one worker per CPU core, behind Nginx or Caddy.

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers $(nproc) \
  --proxy-headers --forwarded-allow-ips=127.0.0.1 --no-server-header
```

Open http://localhost:8000. The admin login is `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `backend/.env`. Sign in, then open **Studio** in the menu.

**Development with hot reload** (two terminals):

```powershell
cd backend;  .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
cd frontend; npm run dev        # http://localhost:5173, proxies /api to :8000
```

Interactive API docs are at http://localhost:8000/api/docs. They are disabled when `ENVIRONMENT=production`.

## Sharing a temporary public link

`share.ps1` starts the server in sharing mode: docs hidden, only your link allowed to sign in or order, and real visitor IPs passed to the rate limits. It never changes `.env`.

```powershell
# after forwarding port 8000 as Public in VS Code's Ports panel:
powershell -ExecutionPolicy Bypass -File .\share.ps1 -PublicUrl https://<your-id>-8000.inc1.devtunnels.ms
```

Stop sharing with Ctrl+C, and remove the forwarded port in VS Code. On networks that block `trycloudflare.com`, the Cloudflare option will not work.

## Tests and checks

```powershell
cd backend;  .venv\Scripts\python -m pytest -q      # end-to-end API tests on rooh_and_clay_test
cd frontend; npm run typecheck                      # strict TypeScript
```

The test database is wiped and re-seeded on every run.

## Verified results (Windows 10 laptop, PostgreSQL 18, Chrome 154)

| Check | Result |
|---|---|
| API test suite | 16 tests pass: auth, lockout, token-reuse detection, CSRF, server-side pricing, authorisation, overselling, admin |
| Cross-process race | 40 buyers on 2 separate server processes competing for the last 4 units: exactly 4 orders, 36 clean "sold out" responses, stock ends at 0 |
| Browser walkthrough (production build) | register → customise candle → bag → checkout → confirmation → admin sees the order, with no JavaScript, console or CSP errors |
| Load (1 worker) | about 1,000 requests per second with 0 errors at 200 concurrent clients, using a load generator on the same laptop |
| Layout | no horizontal overflow at 390 px phone width |

## Orders, invoices and stock

**Admin order page:** in Studio → Orders, click any order (or open `/admin/orders/RC-…`) to see the customer, delivery address (with a Copy button), items with full personalisation, the gift note, cash to collect, status actions and a dated timeline showing who did what.

**Invoices:**
- Every order gets a sequential invoice number per Indian financial year, for example `RC/26-27/00001`. Numbers are issued inside the order transaction, so concurrent checkouts never share or skip one.
- Customers download the PDF from their order page. Admins download it from the order page, print it and put it in the parcel.
- Your business details live in Studio → Settings. Each order freezes a copy of them, so later changes never alter an issued invoice.
- PDFs are generated on the server with fpdf2. Fonts are bundled in `backend/app/fonts` (SIL Open Font License), so ₹, ♥ and Hindi text render correctly.
- **GST:** invoices don't show a tax breakdown yet. Once you have a GSTIN, ask your CA for the HSN codes and rates for each product and we can add them.

**Stock limits:**
- Shoppers can add at most what's in stock, capped at 10 per product per order. Quantity pickers stop there, with messages like "Only 3 available".
- The bag re-checks live stock and prices (`GET /api/stock`) whenever it, the bag page or checkout opens. It explains any change and blocks checkout while a sold-out item is in it.
- The server re-checks everything when the order is placed, so the last piece is never sold twice.

## Discounts, coupons and payments

**Product discounts:** in Studio → Products, enter the **MRP** and a **Discount (%)** and the selling price is worked out for you (or type both prices and the discount is shown). Shoppers see the MRP struck through, "25% off" on cards and the product page, "You save ₹150", and their total savings in the bag.

**Coupons (Studio → Coupons):**
- Percentage (optionally capped, for example 10% off up to ₹300) or a fixed amount off.
- Optional minimum order, start and end dates, a total number of uses, uses per customer, and "first order only".
- "Show to shoppers" puts the code in the welcome pop-up and lists it at checkout. Other codes work only when typed.
- The server checks every rule again when the order is placed, under a database lock, so a limited code is never overused. Cancelling an order gives its use back.
- The invoice shows the discount line. The studio shows how many times each code was used and how much it gave away.

**Welcome pop-up:** new visitors see it once, after about 9 seconds or when they scroll (never on arrival, which Google penalises on phones). It never appears on checkout, sign-in or account pages, never to signed-in customers, and at most once a month. When a coupon is shown to shoppers, the pop-up offers it, and the code is applied automatically at checkout.

**Payments (Studio → Settings → Payments & shipping):**
- **UPI:** add your UPI ID. Customers choose UPI at checkout, then pay from their order page: on a phone, one tap opens GPay, PhonePe or Paytm with the amount filled in; on a computer, they scan a QR code. They can enter the UPI reference (UTR). Check the money arrived, then press **Mark payment received** on the order. There are no fees and no sign-up.
- **Cash on delivery:** on or off. Speed Post booked at the counter can't collect cash, so switch it off unless your courier collects it.
- **Shipping charge and free-shipping amount:** used at checkout, in the bag, the announcement bar and the product pages.

**Emails:** order placed (with the UPI step when needed), order shipped (courier and tracking number) and password reset. Set `SMTP_HOST` and the related settings in `.env` (Brevo is free for 300 emails a day). Until then, emails are saved in `backend/outbox/` so you can open and check them.

**Forgot password:** "Forgot your password?" on the sign-in page emails a single-use link that works for 30 minutes. Resetting signs the customer in and signs them out everywhere else. The form never reveals whether an email has an account.

**WhatsApp:** a floating "Chat with us" button (hidden at checkout and in the Studio); on a product page the message names the product. Product pages also have a **Share** button (the phone's share sheet, or WhatsApp on a computer).

**Storefront (Studio → Settings → Storefront):**
- **Announcement bar:** your own text and an optional link (empty shows the shipping offer).
- **Seasonal banner:** a home-page banner (it starts with Diwali) with its own button and an end date, after which it hides itself.
- **Social links:** Instagram and Facebook links in the footer (a handle like @roohandclay is enough).

**Home page and photos:**
- **Your photos replace the drawings:** the top section and collection tiles use your product photos (featured products first) as soon as you upload them.
- **Customer reviews:** the newest 4 and 5 star reviews appear on the home page.
- **Second photo on hover:** product cards show a product's second photo when you hover over them.
- **Search from any page:** the search icon in the header works everywhere.
- **Trust line on product pages:** handmade, ways to pay, shipping time and returns, under "Add to bag".

**Search engines:** `/robots.txt`, `/sitemap.xml` (every product and collection), page titles and descriptions, and product data (price, stock, star rating) for Google's rich results. Link previews on WhatsApp and Facebook use the full image address from `SITE_URL`.

## Reviews, customer care and policies

**Reviews (verified buyers only):**
- A customer can review a piece once their order with it is **delivered**: one review per product, with 1 to 5 stars, an optional headline and text, and up to 4 photos. They can edit or delete it later.
- Prompts appear on the delivered order page ("Rate & review") and in the account under "Waiting for your review".
- Product pages show the average, a 5-to-1 star breakdown, sorting (recent, highest, lowest, with photos) and a photo viewer. Product cards show stars and the review count.
- Reviews are public straight away and show the first name and surname initial (for example "Kavya I."), marked "Verified buyer". Emails are never shown.
- **Studio → Reviews:** see every review with the customer and order, reply publicly, and hide or show a review. Hide only abusive, spam or personal-detail reviews; hiding honest negative reviews misleads shoppers.
- Photos are shrunk on the phone before upload (a 6 MB camera photo becomes about 400 KB), then re-encoded to WebP on the server with location data removed. Only customers with a delivered order can upload. Photos that no review uses are deleted automatically after a day.

**Customer care (Studio → Settings):**
- **WhatsApp number:** where customers send unboxing videos. Shown as a WhatsApp button on shipped and delivered orders, with the order number typed in for them.
- **Days to report a problem:** default 2 days (48 hours) after delivery. Used everywhere the deadline is shown.
- **Grievance officer:** the name Indian e-commerce rules require on the site. Contact details come from the invoice details.

**Unboxing video:** customers are asked to record one while opening the parcel on the product page, at checkout, on the order confirmation, while the order is shipped, and in the returns policy.

**Policy pages:** `/privacy-policy` (Digital Personal Data Protection Act 2023 and IT Act) and `/refund-policy` (returns, refunds and cancellations). Both are linked in the footer, at sign-up and at checkout, and fill in your business details automatically. Have a lawyer or CA review them before launch, and update the "last updated" dates in `frontend/src/pages/Policies.tsx` whenever the text changes.

## PIN code lookup

At checkout, a 6-digit PIN code fills in **City** and **State** and suggests local area names. The data is India Post's official directory: 19,299 PIN codes across all 36 states and UTs. It is bundled in `backend/app/data/pincodes.json.gz`, so lookups take microseconds, never call an outside service, and never share a shopper's PIN.

- **Ordering:** an order whose state doesn't match its PIN is rejected with a clear message. An unknown (new) PIN is never blocked.
- **Refreshing the data** (about once a year): `python scripts/build_pincodes.py path/to/pincode.csv`. Source and licence are in `backend/app/data/PINCODES-SOURCE.md`.

## Database tables

All tables are in the `rooh_and_clay` database, schema `public` (in DBeaver: rooh_and_clay → Schemas → public → Tables).

| Table | What it holds |
|---|---|
| `users` | Customer and admin accounts. Passwords are stored only as Argon2 hashes. |
| `refresh_tokens` | Sign-in sessions, stored as hashes. Expired rows are deleted automatically every 6 hours. |
| `categories` | The three collections: Shila, Lau and Mrittika. |
| `products` | Products, prices, stock and photos (`images`). |
| `stock_movements` | **Inventory history**: every stock change (opening, sold, cancelled or edited), who made it, and the level after it. |
| `orders` | Orders, delivery address, totals, coupon discount, payment method and when it was paid, invoice number and frozen business details (`seller`). `checkout_token` prevents duplicate orders. |
| `order_items` | The items in each order, with the price paid and any candle personalisation. |
| `order_events` | The order timeline: each status change, when it happened and who made it. |
| `shipments` | Courier, tracking (AWB) number and link, plus shipped and delivered dates. |
| `invoice_counters` | The last invoice number issued in each financial year, which keeps numbering gapless. |
| `coupons` | Discount codes and their rules (type, value, minimum order, dates, limits, first order only, shown to shoppers). |
| `password_reset_tokens` | Single-use reset links, stored as hashes, valid for 30 minutes. Old ones are deleted automatically. |
| `reviews` | Verified-buyer reviews: stars, text, photo links, the delivered order, visible or hidden, and the shop's public reply. One per customer per product. |
| `store_settings` | Shop settings edited in the Studio: invoice details, customer care (WhatsApp, grievance officer, reporting window), payments and shipping (UPI ID, cash on delivery, shipping charge), and the storefront (announcement bar, seasonal banner, social links). |
| `alembic_version` | Which database migration has been applied. Don't edit it. |

**Built into the database itself:** stock can never go negative, an order's total must equal its subtotal plus shipping minus its discount, a discount can't exceed the subtotal, amounts can't be negative, ratings stay between 1 and 5, and a customer can only review a product once. Every foreign key is indexed.

**Deliberately not added yet:** each of these arrives with the feature that needs it.
- **Card payments and automatic UPI confirmation:** with a gateway such as Razorpay, once its KYC is approved.
- **Saved addresses:** checkout pre-fills the last address for now.
- **Wishlists and return tracking:** when you decide how they should work. Returns are handled on WhatsApp for now.

## Database changes

Edit `backend/app/models.py`, then:

```powershell
.venv\Scripts\python -m alembic revision --autogenerate -m "describe the change"
.venv\Scripts\python -m alembic upgrade head
```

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
| Prices | The server prices every order, including candle options. |
| Photo uploads | Product photos are admin only; review photos need a delivered order and are limited to 20 per customer per 10 minutes. Both have a 10 MB limit. Each file must decode as a real JPEG, PNG or WebP image, and "decompression bomb" images are refused. Every photo is re-encoded to WebP, which strips metadata such as phone GPS location and neutralises disguised files. Saved names are random. |
| Request size | API bodies are capped at 64 KB, and photo uploads at 10 MB. The cap applies even to streamed bodies that declare no length. |
| Database account | The app connects as `rooh_app`, which cannot create roles or databases. |
| Headers | Strict CSP, `X-Frame-Options: DENY`, nosniff, a strict referrer policy, a permissions policy, and HSTS in production. |

## Performance and handling many shoppers

| Technique | Detail |
|---|---|
| Multiple processes | Uvicorn runs several worker processes, and each worker is fully async (asyncpg) with a pooled set of database connections. |
| No overselling | Stock is reserved with `UPDATE … SET stock = stock - n WHERE stock >= n`. Postgres row locks serialise concurrent buyers of the same product, and locks are taken in product-id order to avoid deadlocks. |
| Caching | The catalogue is cached in each worker for 30 seconds, and HTTP caching uses `stale-while-revalidate`. Built files are fingerprinted and cached for a year. Responses are gzip-compressed. |
| Middleware | Pure ASGI middleware with no per-request task overhead. |
| Frontend | Each page is loaded on demand, and the storefront refreshes expired sessions without the shopper noticing. |

**Connection budget:** workers × (`DB_POOL_SIZE` + `DB_MAX_OVERFLOW`) must stay below the Postgres `max_connections` setting (default 100). With 4 workers at 10 + 10, that is 80 connections at peak.

## Putting it online

**Managed free tiers (current):** [deploy/RENDER-VERCEL.md](deploy/RENDER-VERCEL.md). The storefront is on Vercel's CDN, the API on Render, the database (including photos) on Neon and email on Brevo, with GitHub Actions running CI and deploys.

**One server:** follow **[deploy/DEPLOY.md](deploy/DEPLOY.md)**, a step-by-step guide for roohandclay.in on one server in India: Oracle Cloud's Always Free ARM server in Mumbai (₹0), or AWS Lightsail Mumbai (about $7 a month) as the paid alternative. It covers Docker, automatic HTTPS (Caddy), daily backups and Brevo email. `backend/scripts/catalog_transfer.py` moves your products, photos, coupons and Studio settings from this computer to the server without test orders or accounts.

## Before going live

1. **Payments:** add your UPI ID in Studio → Settings, and decide on cash on delivery. Later, a gateway such as Razorpay adds cards and confirms payments automatically (verify its webhook signatures on the server).
2. **Hosting:** use Linux behind Nginx or Caddy with HTTPS. Set `ENVIRONMENT=production`, `SITE_URL=https://roohandclay.in`, `ALLOWED_ORIGINS=["https://roohandclay.in"]`, the `SMTP_*` email settings and a fresh `JWT_ACCESS_SECRET`. Start Uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` so rate limits see real client IPs.
3. **Backups:** use managed Postgres, or nightly `pg_dump` plus point-in-time recovery. Also back up `backend/uploads/`, which holds the product photos.
4. **Scaling past one server:** move rate limits and cache invalidation to Redis.
5. **Customer care and policies:** fill in Studio → Settings (WhatsApp number, grievance officer, business address and email), and have a lawyer or CA review the privacy and refund policies.
6. **Search:** add the site to Google Search Console and submit `https://<your domain>/sitemap.xml`.
7. **Still to add:** GST invoices (once you have a GSTIN) and SMS updates.

## Project layout

```
backend/
  app/main.py            app factory, error format, static hosting
  app/config.py          settings from environment / .env (pydantic-settings)
  app/db.py              async engine + session dependency
  app/models.py          SQLAlchemy models
  app/schemas.py         Pydantic request bodies (camelCase, extra="forbid")
  app/serializers.py     response shapes
  app/security.py        Argon2, JWT, refresh-token rotation, cookies
  app/deps.py            current user / admin dependencies
  app/middleware.py      security headers, CSRF guard, API rate limit
  app/routers/           auth, catalog, orders, coupons, reviews, admin, uploads, pincodes
  app/reviews.py         who may review, public review shape, unused-photo clean-up
  app/coupons.py         coupon rules and discount maths
  app/pricing.py         server-side pricing of a bag
  app/mailer.py          emails (SMTP, or saved to outbox/ locally)
  app/seo.py             robots.txt, sitemap.xml, link-preview URLs
  app/images.py          photo validation + WebP re-encoding (full + small size)
  uploads/               uploaded product photos (back this up)
  app/seed.py            idempotent seed data
  alembic/               migrations
  tests/                 pytest suite
brand/                   logo kit: SVG + PNG files and usage guide (see brand/README.md)
frontend/
  src/types.ts           shared API types
  src/api.ts             fetch client with silent token refresh
  src/pages/             Home, Shop, Product (+ customiser, reviews), Bag, Checkout, Account, WriteReview, Policies, Admin
  src/components/        Layout, ProductCard, ProductArt (SVG illustrations), Stars, Reviews, Care (unboxing note, WhatsApp), guards
  src/context/           auth, bag, toasts
```
