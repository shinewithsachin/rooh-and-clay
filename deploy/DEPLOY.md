# Putting roohandclay.in online

About 1 to 2 hours the first time. Each step says where to type: **PowerShell** on your laptop, the **server** (after `ssh`), or a **website**.

**What you get:**
- one server in India running the shop, the database and HTTPS (the padlock);
- daily backups of the database and photos;
- automatic security updates.

**Cost:** **₹0 a month** on Oracle Cloud's Always Free plan (2 CPUs, 12 GB memory, 100 GB disk). Prefer a paid server with support? See [Paid alternative: AWS Lightsail](#paid-alternative-aws-lightsail-about-7-a-month) (about $7 a month); everything after step 1 is the same.

---

## 1. Create your free server (website: oracle.com/cloud/free)

### a. Before you start
- Turn on **international online payments** for your Visa or Mastercard card in your bank's app (often under *Card controls* or *Manage card*). Set a low limit, such as ₹2,000, and leave it on. RuPay and prepaid cards are not accepted.
- Turn off any VPN. Oracle rejects sign-ups that come through one.

### b. Create the account
1. Click **Start for free**. Use your real name and the address the card is registered to.
2. **Home region: India West (Mumbai).** You can't change it later, and free resources only exist there. India South (Hyderabad) is also fine.
3. Oracle places a small hold on the card (about $1) to verify it, then releases it within a few days.
4. The account starts with a 30-day trial and some credit. Ignore it: **only create things marked "Always Free-eligible"**. Anything else stops when the trial ends.

### c. Create the server (Oracle console → Compute → Instances → Create instance)
- **Name:** `rooh-and-clay`
- **Shape:** *Change shape* → **Ampere** → **VM.Standard.A1.Flex**, with **2 OCPUs** and **12 GB** memory. It must show *Always Free-eligible*.
- **Image:** *Change image* → **Canonical Ubuntu 24.04**. The console picks the ARM (aarch64) build to match the shape.
- **Networking:** create a new virtual cloud network and a new **public** subnet, and **assign a public IPv4 address**.
- **SSH keys:** *Generate a key pair for me* → **Download private key**. Move it to `Downloads` and rename it `rooh-and-clay-oracle.key`. Never share it.
- **Boot volume:** *Specify a custom boot volume size* → **100 GB** (Always Free covers 200 GB in total).

Click **Create** and wait until it says *Running*. Note the **Public IP address**, for example `203.0.113.10`. It stays the same unless you delete the server.

> **"Out of capacity for shape VM.Standard.A1.Flex"?** Oracle's free ARM servers are popular. Try again a few hours later, or do step e first; Pay As You Go accounts get capacity more easily.

### d. Open the website ports (Oracle console → Networking → Virtual cloud networks)
Open your network → **Security** (or *Security Lists*) → **Default Security List** → **Add Ingress Rules**. Add three rules:

| Source CIDR | IP protocol | Destination port range |
|---|---|---|
| `0.0.0.0/0` | TCP | `80` |
| `0.0.0.0/0` | TCP | `443` |
| `0.0.0.0/0` | UDP | `443` |

SSH (22) is already open. The server's own firewall is opened in step 4 by `server-setup.sh`.

### e. Keep it free and always on (Oracle console → Billing & Cost Management)
1. **Upgrade and Manage Payment → Upgrade to Pay As You Go.** This does **not** start a bill: Always Free resources stay free. It stops Oracle from shutting the server down for being "idle" (under 20% use for 7 days, which a new shop will be). Oracle may verify the card again, and approval can take up to a day.
2. **Budgets → Create Budget:** amount **₹100** (or $1), alert at **1% of actual spend**, sent to your email. If anything ever starts costing money, you hear about it the same day.

## 2. Point roohandclay.in at the server (website: where you bought the domain)

Open the domain's **DNS / Manage DNS** page and set these two records, replacing `203.0.113.10` with your server's IP:

| Type | Name / Host | Value / Points to | TTL |
|---|---|---|---|
| A | `@` | `203.0.113.10` | 1 hour (or the lowest offered) |
| A | `www` | `203.0.113.10` | 1 hour |

Then:
- Delete any other `A` record for `@` or `www`, such as the registrar's "parking" page.
- Turn off any "domain forwarding" on the domain.
- **Leave Zoho Mail's records alone:** the `MX` records and the `TXT`/`CNAME` records for SPF, DKIM and verification. Changing them stops your email.

Changes take from a few minutes up to a few hours. To check, run this in **PowerShell**:

```powershell
nslookup roohandclay.in
```

When it shows your server's IP, you're ready for step 5. You can do steps 3 and 4 while you wait.

## 3. Prepare the files (PowerShell, in the project folder)

```powershell
cd "C:\Users\Lenovo\Desktop\Sachin\Rooh & Clay"
powershell -ExecutionPolicy Bypass -File deploy\package.ps1
cd backend; .venv\Scripts\python scripts\catalog_transfer.py export ..\catalog-export.zip; cd ..
```

This gives you two files in the project folder:
- `rooh-and-clay-release.tgz`: the code. It contains no passwords and no local data.
- `catalog-export.zip`: your products, MRPs, stock, photos, coupons and Studio settings. It contains no test orders or test accounts.

## 4. Upload and set up the server

**PowerShell.** Set your key and IP once per window, allow the key to be used (needed once), upload both files, then connect:

```powershell
$key = "$HOME\Downloads\rooh-and-clay-oracle.key"
$ip  = "203.0.113.10"
icacls $key /inheritance:r /grant:r "$($env:USERNAME):(R)"
scp -i $key rooh-and-clay-release.tgz catalog-export.zip "ubuntu@${ip}:~"
ssh -i $key "ubuntu@$ip"
```

Type `yes` if asked about the fingerprint. You are now on the **server**:

```bash
mkdir -p ~/rooh-and-clay && tar -xzf ~/rooh-and-clay-release.tgz -C ~/rooh-and-clay
cd ~/rooh-and-clay/deploy
sudo bash server-setup.sh
exit
```

The setup takes about 3 minutes. It installs Docker, opens the website ports in the firewall, and turns on automatic security updates and swap. Then connect again with the same `ssh` command.

## 5. Start the shop (server)

`hello@roohandclay.in` becomes your Studio sign-in and receives the certificate notices:

```bash
cd ~/rooh-and-clay/deploy
bash make-env.sh roohandclay.in hello@roohandclay.in
```

**Save the password it prints.** Then:

```bash
docker compose up -d --build
```

The first build takes 5 to 10 minutes. Then check:

```bash
docker compose ps
docker compose logs --tail=30 caddy
```

All four services should be *running*, and the app should show *healthy*. Caddy logs `certificate obtained successfully` once the domain points here.

## 6. Load your catalogue and sign in (server)

```bash
docker compose exec app python -m app.seed
docker compose cp ~/catalog-export.zip app:/tmp/catalog-export.zip
docker compose exec app python scripts/catalog_transfer.py import /tmp/catalog-export.zip
```

Open **https://roohandclay.in**. You should see the padlock. Sign in with your email and the saved password, then in the **Studio**:

- [ ] **Settings → Payments & shipping:** add your UPI ID, decide on cash on delivery, and set the shipping charge.
- [ ] **Settings → Invoice details:** add the business address, phone and email.
- [ ] **Settings → Customer care:** add your WhatsApp number and the grievance officer's name.
- [ ] **Settings → Storefront:** add your Instagram and Facebook links, and check the Diwali banner.
- [ ] **Products:** check stock levels, and remove the copied "Handi" photo.
- [ ] **Coupons:** create WELCOME10 if you want the welcome offer.
- [ ] Place one real test order with UPI, then cancel it in the Studio.

## 7. Email: order confirmations and password resets

You can do this after launch. Until then, emails wait in the server's outbox instead of being sent. Your Zoho Mail inbox keeps working as it is either way.

**Zoho Mail's free plan can't send email from other apps** (no SMTP), so pick one:

**Option A: Brevo (free, 300 emails a day).** Website: brevo.com.
1. Create a free account.
2. Go to **Senders, domains & IPs → Domains → Add a domain**, type `roohandclay.in` and pick *Authenticate*.
3. Brevo lists a few DNS records (TXT and CNAME). Add each one on the same DNS page as in step 2, then click **Verify** in Brevo.
   - Your domain can have **only one SPF record** (the TXT record starting `v=spf1`). Zoho already has one, so if Brevo asks for SPF, add Brevo's `include:` part to Zoho's record instead of creating a second. Same for DMARC (`_dmarc`): keep one.
4. Go to **SMTP & API → SMTP → Generate a new SMTP key**. Note the **login** and the **key**.
5. Use these values below:

   ```
   SMTP_HOST=smtp-relay.brevo.com
   SMTP_PORT=587
   SMTP_USER=<the login Brevo shows>
   SMTP_PASSWORD=<the SMTP key>
   ```

**Option B: Zoho Mail Lite (about ₹59 per user a month).** Upgrade in Zoho, then create an *app-specific password* (Zoho account → Security → App passwords). Use:

```
SMTP_HOST=smtp.zoho.in
SMTP_PORT=465
SMTP_USER=hello@roohandclay.in
SMTP_PASSWORD=<the app-specific password>
MAIL_FROM=Rooh & Clay <hello@roohandclay.in>
```

`SMTP_USER` and the address in `MAIL_FROM` must be your Zoho mailbox or one of its aliases.

**Then put the values on the server:**

```bash
cd ~/rooh-and-clay/deploy
nano .env
```

Fill in the `SMTP_` lines, save with Ctrl+O, Enter, Ctrl+X, then run:

```bash
docker compose up -d
```

Test it: on the shop, use **Forgot your password?** with your email.

---

## Updating the shop later

**On your laptop:**
1. Run the `package.ps1` line from step 3.
2. Set `$key` and `$ip` as in step 4, then upload: `scp -i $key rooh-and-clay-release.tgz "ubuntu@${ip}:~"`

**On the server:**

```bash
tar -xzf ~/rooh-and-clay-release.tgz -C ~/rooh-and-clay
cd ~/rooh-and-clay/deploy
docker compose up -d --build
```

The update leaves your passwords (`deploy/.env`), database, photos and backups alone, and applies database changes on its own.

## Backups

- **Daily, automatic:** saved in `~/rooh-and-clay/deploy/backups/` and kept for 14 days. `db_…sql.gz` is the database; `photos_…tar.gz` is the uploaded photos.
- **Keep a copy off the server** about once a week. With `$key` and `$ip` set as in step 4, run this in **PowerShell**:

  ```powershell
  New-Item -ItemType Directory -Force "$HOME\Documents\RoohAndClay-backups" | Out-Null
  scp -i $key "ubuntu@${ip}:~/rooh-and-clay/deploy/backups/*" "$HOME\Documents\RoohAndClay-backups\"
  ```

**To restore the database from a backup,** run this on the server, replacing `DATE` with the backup's date. It replaces everything with that day's copy:

```bash
cd ~/rooh-and-clay/deploy
docker compose stop app
docker compose exec -T db psql -U postgres -c "DROP DATABASE rooh_and_clay" -c "CREATE DATABASE rooh_and_clay OWNER rooh_app"
gunzip -c backups/db_DATE.sql.gz | docker compose exec -T db psql -U rooh_app -d rooh_and_clay
docker compose start app
```

**Moving to another server** (for example from Oracle to Lightsail): set up the new server with steps 1 to 5, copy the latest `db_…` and `photos_…` files across, restore the database as above, and unpack the photos into the `uploads` volume. Then point the domain's `A` records at the new IP.

## If something goes wrong

| What you see | What to do |
|---|---|
| Oracle: "Out of capacity" when creating the server | Try again a few hours later, or upgrade to Pay As You Go first (step 1e). |
| The browser shows "Not secure" or a certificate error | The domain doesn't point here yet, or port 443 isn't open (Oracle: step 1d; Lightsail: its firewall). Fix that, then run `docker compose restart caddy`. |
| The site doesn't load at all | Run `docker compose ps`; every service should be *running*. To see why one stopped: `docker compose logs --tail=80 app`. On Oracle, also check the three rules in step 1d, and that `sudo iptables -L INPUT -n` lists ports 80 and 443 above the `REJECT` line (if not, run `sudo bash server-setup.sh` again). |
| Oracle: the server stopped by itself | Oracle stops "idle" free servers. Start it in the console (Compute → Instances → Start), then upgrade to Pay As You Go (step 1e) so it doesn't happen again. |
| You forgot the Studio password | Use **Forgot your password?** once email works. Before that, the password is in `deploy/.env` as `ADMIN_PASSWORD`. |
| The server feels slow | Run `docker stats`. If memory stays above 90%, the server needs more memory: on Lightsail, upgrade the plan; on Oracle, 12 GB is far more than the shop needs, so check the app logs instead. |

**Never share** `deploy/.env` or your key file (`.key` or `.pem`). Anyone with them controls the shop.

---

## Paid alternative: AWS Lightsail (about $7 a month)

Use this instead of step 1 if you'd rather pay for a server with AWS support, or if Oracle sign-up doesn't work. Everything from step 2 onwards is the same.

1. Sign in (or create an AWS account) at **lightsail.aws.amazon.com**. Click **Create instance**.
2. Choose: **Region** Mumbai (`ap-south-1`); **Platform** Linux/Unix; **Blueprint** OS Only → **Ubuntu 24.04 LTS**; **Plan** the **1 GB** plan *with* a public IPv4 address; **Name** `rooh-and-clay`.
3. Click **Create instance** and wait until it says *Running*.
4. Open the instance, then the **Networking** tab:
   - **Static IP:** *Create static IP* and attach it to `rooh-and-clay`. It is free while attached. Use it as `$ip`.
   - **IPv4 Firewall:** *Add rule* → **HTTPS (443)**. SSH (22) and HTTP (80) are already there.
5. **Key:** in **Account → SSH keys**, download the default key for **Mumbai** (`LightsailDefaultKey-ap-south-1.pem`). In step 4, use `$key = "$HOME\Downloads\LightsailDefaultKey-ap-south-1.pem"`.
6. **Extra safety:** turn on **Automatic snapshots** (instance → *Snapshots* tab). It costs a few rupees a month.
