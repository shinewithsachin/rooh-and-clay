"""
Outgoing email: password resets and order updates. Messages are sent after the response
(FastAPI background tasks), so a slow mail server never slows a customer down. With
BREVO_API_KEY they go through Brevo's HTTPS API, with SMTP_HOST over SMTP, and with neither
they are saved to backend/outbox/ as .eml files you can open in any mail app.
"""

import json
import logging
import smtplib
import ssl
import time
import urllib.error
import urllib.request
import uuid
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from html import escape

from starlette.concurrency import run_in_threadpool

from .config import settings
from .invoices import format_inr
from .models import Order, Shipment

log = logging.getLogger("rooh_and_clay.mail")

INK, SOFT, CLAY, CREAM, LINE = "#2B211B", "#6B5A4E", "#B5532F", "#F6F0E7", "#E2D5C3"


def _build(to: str, subject: str, text: str, html: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain="roohandclay.in")
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return msg


def _deliver(msg: EmailMessage) -> None:
    if not settings.email_enabled:
        settings.outbox_dir.mkdir(parents=True, exist_ok=True)
        path = settings.outbox_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**9:09d}-{uuid.uuid4().hex[:6]}.eml"
        path.write_bytes(bytes(msg))
        log.info("SMTP_HOST is not set, so the email was saved to %s", path)
        return
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.smtp_host, 465, context=context, timeout=20)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
        server.starttls(context=context)
    with server:
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)


BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _send_brevo(to: str, subject: str, text: str, html: str) -> None:
    """Brevo's transactional email API: plain HTTPS, so it works where SMTP ports are blocked."""
    name, address = parseaddr(settings.mail_from)
    payload = {
        "sender": {"name": name or "Rooh & Clay", "email": address},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
    }
    request = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(payload).encode(),
        method="POST",
        headers={"api-key": settings.brevo_api_key, "accept": "application/json", "content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
    except urllib.error.HTTPError as exc:  # keep Brevo's reason (e.g. an unverified sender) in the log
        raise RuntimeError(f"Brevo refused the email: HTTP {exc.code} {exc.read()[:300]!r}") from None


async def send_email(to: str, subject: str, text: str, html: str) -> None:
    try:
        if settings.brevo_api_key:
            await run_in_threadpool(_send_brevo, to, subject, text, html)
        else:
            await run_in_threadpool(_deliver, _build(to, subject, text, html))
    except Exception:  # an email failure must never break the order or sign-in that triggered it
        log.warning("Could not send the email %r to %s", subject, to, exc_info=True)


# ---------- templates ----------

def _page(heading: str, body_html: str, button: tuple[str, str] | None = None, footnote: str = "") -> str:
    action = (
        f'<p style="margin:28px 0"><a href="{escape(button[1])}" style="background:{CLAY};color:#fff;'
        f'text-decoration:none;padding:13px 26px;border-radius:999px;font-weight:700;display:inline-block">'
        f"{escape(button[0])}</a></p>"
        if button else ""
    )
    return f"""<!doctype html><html><body style="margin:0;background:{CREAM};font-family:Arial,Helvetica,sans-serif;color:{INK}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{CREAM};padding:28px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#fff;border:1px solid {LINE};border-radius:16px">
<tr><td style="padding:28px 32px 8px;font-family:Georgia,serif;font-size:24px">Rooh <span style="color:{CLAY};font-style:italic">&amp;</span> Clay</td></tr>
<tr><td style="padding:8px 32px 28px;font-size:15px;line-height:1.6">
<h1 style="font-family:Georgia,serif;font-weight:normal;font-size:26px;margin:8px 0 16px">{escape(heading)}</h1>
{body_html}{action}
<p style="color:{SOFT};font-size:13px;margin-top:28px;border-top:1px solid {LINE};padding-top:16px">
{footnote + "<br>" if footnote else ""}Handcrafted for the soul. <a href="{escape(settings.site)}" style="color:{CLAY}">{escape(settings.site.split('//')[-1])}</a></p>
</td></tr></table></td></tr></table></body></html>"""


def password_reset_email(name: str, link: str) -> tuple[str, str, str]:
    first = name.split()[0] if name.split() else "there"
    subject = "Reset your Rooh & Clay password"
    text = (
        f"Hi {first},\n\nSomeone (hopefully you) asked to reset the password for your Rooh & Clay account.\n"
        f"Choose a new password here (the link works for 30 minutes, once):\n\n{link}\n\n"
        "If you didn't ask for this, you can ignore this email. Your password stays the same.\n"
    )
    html = _page(
        "Reset your password",
        f"<p>Hi {escape(first)},</p><p>Someone (hopefully you) asked to reset the password for your Rooh &amp; Clay account. "
        "The button below works for 30 minutes, once.</p>",
        ("Choose a new password", link),
        footnote="If you didn't ask for this, ignore this email: your password stays the same.",
    )
    return subject, text, html


def _items_html(order: Order) -> str:
    rows = "".join(
        f'<tr><td style="padding:6px 0">{escape(i.name)} × {i.quantity}</td>'
        f'<td align="right" style="padding:6px 0">{format_inr(i.unit_price_paise * i.quantity)}</td></tr>'
        for i in order.items
    )
    totals = [("Subtotal", format_inr(order.subtotal_paise))]
    if order.discount_paise:
        totals.append((f"Coupon {order.coupon_code or ''}".strip(), f"-{format_inr(order.discount_paise)}"))
    totals.append(("Shipping", "Free" if not order.shipping_paise else format_inr(order.shipping_paise)))
    total_rows = "".join(
        f'<tr><td style="padding:4px 0;color:{SOFT}">{escape(label)}</td><td align="right" style="padding:4px 0;color:{SOFT}">{escape(value)}</td></tr>'
        for label, value in totals
    )
    return (
        f'<table role="presentation" width="100%" style="border-top:1px solid {LINE};border-bottom:1px solid {LINE};margin:16px 0">'
        f"{rows}{total_rows}"
        f'<tr><td style="padding:8px 0;font-weight:700">Total</td><td align="right" style="padding:8px 0;font-weight:700">'
        f"{format_inr(order.total_paise)}</td></tr></table>"
    )


def _payment_line(order: Order) -> tuple[str, str]:
    if order.payment_method == "upi":
        return (
            f"Please pay {format_inr(order.total_paise)} by UPI from your order page. We start making your order once the payment arrives.",
            f"<p><strong>Next step: pay {format_inr(order.total_paise)} by UPI</strong> from your order page. "
            "We start making your order as soon as the payment arrives.</p>",
        )
    return (
        f"You'll pay {format_inr(order.total_paise)} when your parcel arrives.",
        f"<p>You'll pay <strong>{format_inr(order.total_paise)}</strong> in cash when your parcel arrives.</p>",
    )


def order_placed_email(order: Order, name: str) -> tuple[str, str, str]:
    first = name.split()[0] if name.split() else "there"
    link = f"{settings.site}/account/orders/{order.public_id}"
    pay_text, pay_html = _payment_line(order)
    subject = f"Order {order.public_id} placed · Rooh & Clay"
    items = "\n".join(f"- {i.name} × {i.quantity}: {format_inr(i.unit_price_paise * i.quantity)}" for i in order.items)
    text = (
        f"Hi {first},\n\nThank you for your order {order.public_id}.\n\n{items}\nTotal: {format_inr(order.total_paise)}\n\n"
        f"{pay_text}\n\nWhen your parcel arrives, please record a video while you open it. We need it for any refund or replacement.\n\n"
        f"Follow your order: {link}\n"
    )
    html = _page(
        "Thank you for your order",
        f"<p>Hi {escape(first)}, your order <strong>{order.public_id}</strong> is placed. Every piece is made and packed by hand.</p>"
        f"{_items_html(order)}{pay_html}"
        "<p style=\"background:#EEF3EA;color:#2F4A32;padding:12px 14px;border-radius:10px\">"
        "<strong>Record a video while you open your parcel.</strong> We need it for any refund or replacement.</p>",
        ("View your order", link),
    )
    return subject, text, html


def order_shipped_email(order: Order, name: str, shipment: Shipment) -> tuple[str, str, str]:
    first = name.split()[0] if name.split() else "there"
    link = f"{settings.site}/account/orders/{order.public_id}"
    tracking = f"Tracking number: {shipment.tracking_number}\n" if shipment.tracking_number else ""
    subject = f"Your order {order.public_id} is on its way · Rooh & Clay"
    text = (
        f"Hi {first},\n\nYour order {order.public_id} has been shipped with {shipment.courier}.\n{tracking}"
        f"{'Track it: ' + shipment.tracking_url + chr(10) if shipment.tracking_url else ''}\n"
        "When it arrives, please record a video while you open it. We need it for any refund or replacement.\n\n"
        f"Your order: {link}\n"
    )
    tracking_html = (
        f"<p>Tracking number: <strong style=\"font-family:monospace;font-size:16px\">{escape(shipment.tracking_number)}</strong></p>"
        if shipment.tracking_number else ""
    )
    html = _page(
        "Your order is on its way",
        f"<p>Hi {escape(first)}, your order <strong>{order.public_id}</strong> has been shipped with "
        f"<strong>{escape(shipment.courier)}</strong>.</p>{tracking_html}"
        "<p style=\"background:#EEF3EA;color:#2F4A32;padding:12px 14px;border-radius:10px\">"
        "<strong>Record a video while you open your parcel.</strong> We need it for any refund or replacement.</p>",
        ("Track your order", shipment.tracking_url or link),
    )
    return subject, text, html
