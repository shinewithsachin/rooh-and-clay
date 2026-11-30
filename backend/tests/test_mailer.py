"""Brevo's HTTPS API: used where SMTP ports are blocked (Render free)."""

import json
import urllib.error

from app import mailer
from app.config import settings


class _Ok:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return b'{"messageId": "<1@brevo>"}'


async def test_brevo_api_is_used_when_a_key_is_set(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append((request, timeout))
        return _Ok()

    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test")
    monkeypatch.setattr(settings, "mail_from", "Rooh & Clay <hello@roohandclay.in>")
    monkeypatch.setattr(mailer.urllib.request, "urlopen", fake_urlopen)

    await mailer.send_email("asha@example.com", "Order RC-1 placed", "plain text", "<p>html</p>")

    (request, timeout), = sent
    assert request.full_url == mailer.BREVO_URL and request.get_method() == "POST" and timeout == 20
    assert request.get_header("Api-key") == "xkeysib-test"
    body = json.loads(request.data)
    assert body["sender"] == {"name": "Rooh & Clay", "email": "hello@roohandclay.in"}
    assert body["to"] == [{"email": "asha@example.com"}]
    assert body["subject"] == "Order RC-1 placed" and body["textContent"] == "plain text"


async def test_a_brevo_failure_never_breaks_the_caller(monkeypatch, caplog):
    def refuse(request, timeout):
        raise urllib.error.HTTPError(mailer.BREVO_URL, 400, "Bad Request", {}, None)

    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test")
    monkeypatch.setattr(mailer.urllib.request, "urlopen", refuse)

    await mailer.send_email("asha@example.com", "Reset your password", "t", "<p>h</p>")  # must not raise
    assert "Could not send the email" in caplog.text
