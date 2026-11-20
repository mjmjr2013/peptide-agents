"""Twilio webhook signature check (HANDOFF §39).

`/sms` used to accept any POST, so anyone who knew the URL could forge an
inbound WhatsApp message "from" any number — including a customer mid-order.
Twilio signs every webhook with the account auth token over the exact URL it
called plus the form fields; `RequestValidator` recomputes that.

Behind Railway's proxy the URL Flask sees is not always the public one Twilio
signed (scheme and host can differ), so several reconstructions are tried and
any match is accepted. Because a wrong reconstruction would reject EVERY real
message, the mode starts on "log" (TWILIO_SIGNATURE_MODE): every request is
checked and the verdict printed, nothing is refused. Switch to "enforce" once
the Railway logs show `[Twilio] signature ok` on real traffic.
"""
from __future__ import annotations

from config import settings


def candidate_urls(url: str, full_path: str, host: str, forwarded_proto: str,
                   public_base: str) -> list[str]:
    path = full_path[:-1] if full_path.endswith("?") else full_path
    out = []
    if public_base:
        out.append(public_base.rstrip("/") + path)
    if host:
        out.append(f"{(forwarded_proto or 'https').split(',')[0].strip()}://{host}{path}")
        out.append(f"https://{host}{path}")
    out.append(url)
    seen, uniq = set(), []
    for u in out:
        if u not in seen:
            seen.add(u)
            uniq.append(u)
    return uniq


def is_valid(urls: list[str], form: dict, signature: str, auth_token: str) -> bool:
    if not (signature and auth_token):
        return False
    from twilio.request_validator import RequestValidator
    v = RequestValidator(auth_token)
    return any(v.validate(u, form, signature) for u in urls)


def allow(request) -> bool:
    """True if the request may be handled. Logs the verdict in every mode but off."""
    mode = getattr(settings, "twilio_signature_mode", "log")
    if mode == "off":
        return True
    urls = candidate_urls(request.url, request.full_path, request.headers.get("Host", ""),
                          request.headers.get("X-Forwarded-Proto", ""),
                          getattr(settings, "railway_public_url", ""))
    ok = is_valid(urls, request.form.to_dict(), request.headers.get("X-Twilio-Signature", ""),
                  settings.twilio_auth_token)
    print(f"[Twilio] signature {'ok' if ok else 'BAD'} on {request.path} (mode={mode})")
    return ok or mode != "enforce"
