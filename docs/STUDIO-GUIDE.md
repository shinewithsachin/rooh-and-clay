# Studio guide: running the shop

How each feature of [www.roohandclay.in](https://www.roohandclay.in) works, and where to change it. Sign in with the admin account and open **Studio** from the menu.

**Contents:** [Launch checklist](#launch-checklist) · [Orders, invoices and stock](#orders-invoices-and-stock) · [Discounts, coupons and payments](#discounts-coupons-and-payments) · [Emails and sign-in](#emails-and-sign-in) · [Storefront and search engines](#storefront-and-search-engines) · [Reviews](#reviews) · [Customer care and policies](#customer-care-and-policies) · [AI support chat](#ai-support-chat-supportops-copilot) · [PIN code lookup](#pin-code-lookup) · [Moving the catalogue](#moving-the-catalogue)

## Launch checklist

| # | Task | Where |
|---|---|---|
| 1 | Add your **UPI ID**, and decide on cash on delivery and the shipping charge. Customers can't pay by UPI without it. | Studio → Settings → Payments & shipping |
| 2 | Fill in invoice details, customer-care WhatsApp number and the grievance officer | Studio → Settings |
| 3 | Use your own photos for every active product | Studio → Products |
| 4 | Place one test order, then mark it paid, shipped and delivered | Storefront and Studio |
| 5 | Have a lawyer or CA review the privacy and refund policies | `frontend/src/pages/Policies.tsx` |
| 6 | Add the site to Google Search Console and submit `https://www.roohandclay.in/sitemap.xml` | Google Search Console |
| 7 | Keep a backup routine: Neon keeps a short restore history, and a scheduled `pg_dump` gives longer retention. Photos live in the database, so the dump includes them. | Neon |

## Orders, invoices and stock

**Admin order page:** in Studio → Orders, click any order (or open `/admin/orders/RC-…`) to see the customer, delivery address (with a Copy button), items with full personalisation, the gift note, cash to collect, status actions and a dated timeline showing who did what.

**Invoices:**
- Every order gets a sequential invoice number per Indian financial year, for example `RC/26-27/00001`. Numbers are issued inside the order transaction, so concurrent checkouts never share or skip one.
- Customers download the PDF from their order page. Admins download it from the order page, print it and put it in the parcel.
- Your business details live in Studio → Settings. Each order freezes a copy of them, so later changes never alter an issued invoice.
- PDFs are generated on the server with fpdf2. Fonts are bundled in `backend/app/fonts` (SIL Open Font License), so ₹, ♥ and Hindi text render correctly.
- **GST:** invoices don't show a tax breakdown yet. Once you have a GSTIN, ask your CA for the HSN codes and rates for each product and they can be added.

**Stock limits:**
- Shoppers can add at most what's in stock, capped at 10 per product per order. Quantity pickers stop there, with messages like "Only 3 available".
- The bag re-checks live stock and prices (`GET /api/stock`) whenever it, the bag page or checkout opens. It explains any change and blocks checkout while a sold-out item is in it.
- The server re-checks everything when the order is placed, so the last piece is never sold twice.
- Every stock change (opening, sold, cancelled or edited) is recorded with who made it and the level after it.

## Discounts, coupons and payments

**Product discounts:** in Studio → Products, enter the **MRP** and a **Discount (%)** and the selling price is worked out for you (or type both prices and the discount is shown). Shoppers see the MRP struck through, "25% off" on cards and the product page, "You save ₹150", and their total savings in the bag.

**Coupons (Studio → Coupons):**
- Percentage (optionally capped, for example 10% off up to ₹300) or a fixed amount off.
- Optional minimum order, start and end dates, a total number of uses, uses per customer, and "first order only".
- "Show to shoppers" puts the code in the welcome pop-up and lists it at checkout. Other codes work only when typed.
- The server checks every rule again when the order is placed, under a database lock, so a limited code is never overused. Cancelling an order gives its use back.
- The invoice shows the discount line. The Studio shows how many times each code was used and how much it gave away.

**Welcome pop-up:** new visitors see it once, after about 9 seconds or when they scroll (never on arrival, which Google penalises on phones). It never appears on checkout, sign-in or account pages, never to signed-in customers, and at most once a month. When a coupon is shown to shoppers, the pop-up offers it, and the code is applied automatically at checkout.

**Payments (Studio → Settings → Payments & shipping):**
- **UPI:** add your UPI ID. Customers choose UPI at checkout, then pay from their order page: on a phone, one tap opens GPay, PhonePe or Paytm with the amount filled in; on a computer, they scan a QR code. They can enter the UPI reference (UTR). Check the money arrived, then press **Mark payment received** on the order. There are no fees and no sign-up.
- **Cash on delivery:** on or off. Speed Post booked at the counter can't collect cash, so switch it off unless your courier collects it.
- **Shipping charge and free-shipping amount:** used at checkout, in the bag, the announcement bar and the product pages.

## Emails and sign-in

**Emails:** order placed (with the UPI step when needed), order shipped (courier and tracking number) and password reset. They are sent from `hello@roohandclay.in` through Brevo's HTTPS API (`BREVO_API_KEY`; free for 300 emails a day), with the domain authenticated in Brevo so they land in the inbox. SMTP also works (`SMTP_HOST` and related settings) on hosts that allow it. With neither set, emails are saved in `backend/outbox/` so you can open and check them locally.

**Forgot password:** "Forgot your password?" on the sign-in page emails a single-use link that works for 30 minutes. Resetting signs the customer in and signs them out everywhere else. The form never reveals whether an email has an account. The admin account uses the same flow.

## Storefront and search engines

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

**WhatsApp:** a floating "Chat with us" button (hidden at checkout and in the Studio); on a product page the message names the product. Product pages also have a **Share** button (the phone's share sheet, or WhatsApp on a computer).

**Search engines:** `/robots.txt`, `/sitemap.xml` (every product and collection), page titles and descriptions, and product data (price, stock, star rating) for Google's rich results. Link previews on WhatsApp and Facebook use the full image address from `SITE_URL`.

## Reviews

**Verified buyers only:**
- A customer can review a piece once their order with it is **delivered**: one review per product, with 1 to 5 stars, an optional headline and text, and up to 4 photos. They can edit or delete it later.
- Prompts appear on the delivered order page ("Rate & review") and in the account under "Waiting for your review".
- Product pages show the average, a 5-to-1 star breakdown, sorting (recent, highest, lowest, with photos) and a photo viewer. Product cards show stars and the review count.
- Reviews are public straight away and show the first name and surname initial (for example "Kavya I."), marked "Verified buyer". Emails are never shown.

**Studio → Reviews:** see every review with the customer and order, reply publicly, and hide or show a review. Hide only abusive, spam or personal-detail reviews; hiding honest negative reviews misleads shoppers.

**Photos:** shrunk on the phone before upload (a 6 MB camera photo becomes about 400 KB), then re-encoded to WebP on the server with location data removed. Only customers with a delivered order can upload. Photos that no review uses are deleted automatically after a day.

## Customer care and policies

**Customer care (Studio → Settings):**
- **WhatsApp number:** where customers send unboxing videos. Shown as a WhatsApp button on shipped and delivered orders, with the order number typed in for them.
- **Days to report a problem:** default 2 days (48 hours) after delivery. Used everywhere the deadline is shown.
- **Grievance officer:** the name Indian e-commerce rules require on the site. Contact details come from the invoice details.

**Unboxing video:** customers are asked to record one while opening the parcel on the product page, at checkout, on the order confirmation, while the order is shipped, and in the returns policy.

**Policy pages:** `/privacy-policy` (Digital Personal Data Protection Act 2023 and IT Act) and `/refund-policy` (returns, refunds and cancellations). Both are linked in the footer, at sign-up and at checkout, and fill in your business details automatically. Have a lawyer or CA review them, and update the "last updated" dates in `frontend/src/pages/Policies.tsx` whenever the text changes.

## AI support chat (SupportOps Copilot)

The chat bubble on every page is [SupportOps Copilot](https://github.com/shinewithsachin/supportops-copilot). It answers product and care questions from your documents, tracks orders after checking the customer's phone number, and raises refund requests that wait for your approval in its dashboard.

| Task | Where |
|---|---|
| Turn the bubble on or off | GitHub → rooh-and-clay → Settings → Variables: `SUPPORTOPS_URL` and `SUPPORTOPS_WIDGET_KEY`, then run **Deploy**. Without both, the site builds without the bubble. |
| Update what it knows | SupportOps → **Knowledge base**: upload policy and care documents after any change to them |
| Let it track orders | SupportOps → **Orders** → import |
| Approve or reject refunds | SupportOps → **Approvals** |

The bubble sits bottom-right, and the WhatsApp button moves up above it. The site's Content-Security-Policy in `frontend/vercel.json` allows the SupportOps address in `script-src` and `frame-src`; update both if that address changes.

## PIN code lookup

At checkout, a 6-digit PIN code fills in **City** and **State** and suggests local area names. The data is India Post's official directory: 19,299 PIN codes across all 36 states and UTs. It is bundled in `backend/app/data/pincodes.json.gz`, so lookups take microseconds, never call an outside service, and never share a shopper's PIN.

- **Ordering:** an order whose state doesn't match its PIN is rejected with a clear message. An unknown (new) PIN is never blocked.
- **Refreshing the data** (about once a year): `python scripts/build_pincodes.py path/to/pincode.csv`. Source and licence are in `backend/app/data/PINCODES-SOURCE.md`.

## Moving the catalogue

`backend/scripts/catalog_transfer.py` moves products, photos, coupons and Studio settings between databases (for example from your computer to production) without test orders or accounts:

```powershell
.venv\Scripts\python scripts\catalog_transfer.py export ..\catalog-export.zip   # from the source database
.venv\Scripts\python scripts\catalog_transfer.py import ..\catalog-export.zip   # into the target database
```

Importing never overwrites a photo that already exists. Step 4 of [deploy/RENDER-VERCEL.md](../deploy/RENDER-VERCEL.md) shows how to point the import at production.
