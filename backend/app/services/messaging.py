"""Outbound messages. In-app notifications always; SMS only when an SMS gateway is configured.

The SMS adapter posts {"to": "+91XXXXXXXXXX", "text": "..."} to SMS_GATEWAY_URL with a bearer token. It was
written for a generic HTTP gateway and has NOT been tested against a real provider: confirm the provider's
request format before relying on it. Failures are logged and never block the workflow.
"""
import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger("firstgear.messaging")


def send_sms(phone: str | None, text: str) -> str:
    """Returns NOT_CONFIGURED, NO_PHONE, SENT or FAILED. Message text is never logged (it may name the learner)."""
    s = get_settings()
    if not s.sms_gateway_url:
        return "NOT_CONFIGURED"
    if not phone:
        return "NO_PHONE"
    try:
        r = httpx.post(s.sms_gateway_url, json={"to": f"+91{phone}", "text": text[:300]},
                       headers={"Authorization": f"Bearer {s.sms_gateway_token}"} if s.sms_gateway_token else {}, timeout=5)
        return "SENT" if r.status_code < 300 else "FAILED"
    except httpx.HTTPError as e:
        log.warning("SMS gateway error: %s", type(e).__name__)
        return "FAILED"
