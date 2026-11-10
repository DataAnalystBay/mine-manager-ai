"""
Send email through Microsoft 365 (Graph sendMail), with optional
attachments. Uses the same MS_GRAPH_* settings as the website lead
notification (app/services/public_lead_notification_service.py), which
keeps its own sender unchanged.
"""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from typing import Callable, Iterable, Optional
from urllib.parse import quote

import httpx

GRAPH_SCOPE = "https://graph.microsoft.com/.default"


class MailNotConfigured(RuntimeError):
    """MS_GRAPH_* settings are missing; nothing was sent."""


@dataclass(frozen=True)
class GraphMailSettings:
    tenant_id: str
    client_id: str
    client_secret: str
    sender: str
    timeout_seconds: float = 10.0

    @classmethod
    def from_environment(cls) -> "GraphMailSettings":
        return cls(
            tenant_id=os.getenv("MS_GRAPH_TENANT_ID", "").strip(),
            client_id=os.getenv("MS_GRAPH_CLIENT_ID", "").strip(),
            client_secret=os.getenv("MS_GRAPH_CLIENT_SECRET", ""),
            sender=os.getenv("MS_GRAPH_SENDER", "").strip(),
            timeout_seconds=float(os.getenv("MS_GRAPH_TIMEOUT_SECONDS", "10")),
        )

    @property
    def configured(self) -> bool:
        return all((self.tenant_id, self.client_id, self.client_secret, self.sender))


def mail_configured(settings: Optional[GraphMailSettings] = None) -> bool:
    return (settings or GraphMailSettings.from_environment()).configured


def _token(client: httpx.Client, settings: GraphMailSettings) -> str:
    response = client.post(
        f"https://login.microsoftonline.com/{quote(settings.tenant_id, safe='')}/oauth2/v2.0/token",
        data={
            "client_id": settings.client_id,
            "client_secret": settings.client_secret,
            "scope": GRAPH_SCOPE,
            "grant_type": "client_credentials",
        },
    )
    response.raise_for_status()
    token = (response.json() or {}).get("access_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("Graph token response did not include an access token.")
    return token


def send_graph_mail(
    to: Iterable[str],
    subject: str,
    html: str,
    attachments: Iterable[tuple[str, bytes, str]] = (),
    *,
    settings: Optional[GraphMailSettings] = None,
    client_factory: Callable[..., httpx.Client] = httpx.Client,
) -> None:
    """Send one message to every address in `to` (Bcc, so recipients
    don't see each other). Attachments are (filename, bytes, mime type)."""

    resolved = settings or GraphMailSettings.from_environment()
    if not resolved.configured:
        raise MailNotConfigured("Email is not configured (MS_GRAPH_* settings).")
    addresses = [a for a in to if a]
    if not addresses:
        raise ValueError("No recipients.")

    message = {
        "subject": subject[:255],
        "body": {"contentType": "HTML", "content": html},
        "toRecipients": [{"emailAddress": {"address": resolved.sender}}],
        "bccRecipients": [{"emailAddress": {"address": a}} for a in addresses],
    }
    files = list(attachments)
    if files:
        message["attachments"] = [
            {
                "@odata.type": "#microsoft.graph.fileAttachment",
                "name": name,
                "contentType": mime,
                "contentBytes": base64.b64encode(content).decode("ascii"),
            }
            for name, content, mime in files
        ]

    with client_factory(timeout=resolved.timeout_seconds) as client:
        token = _token(client, resolved)
        response = client.post(
            f"https://graph.microsoft.com/v1.0/users/{quote(resolved.sender, safe='')}/sendMail",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"message": message, "saveToSentItems": True},
        )
        if response.status_code != 202:
            raise RuntimeError(f"Graph sendMail failed ({response.status_code}).")
