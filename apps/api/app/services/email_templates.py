"""Branded, responsive transactional e-mails (HTML + plain text) for account security links.

Inline styles and a single table layout keep the message readable in Gmail, Outlook and mobile
clients. Every variable is HTML-escaped; links are built by the caller from APP_URL only.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

GREEN = "#227557"
GREEN_DARK = "#16543d"
GREEN_SOFT = "#eaf3ed"
INK = "#22382e"
MUTED = "#5b6b63"
BG = "#f7f9f7"


@dataclass(frozen=True)
class Email:
    subject: str
    html: str
    text: str


COPY = {
    "reset": {
        "subject": "Reset your ScholarAI password",
        "preheader": "Use this link within {hours} to choose a new password.",
        "heading": "Reset your password",
        "intro": (
            "We received a request to reset the password for your ScholarAI account. "
            "Choose a new password with the button below."
        ),
        "button": "Choose a new password",
        "after": (
            "For your security, resetting your password signs you out of every device. "
            "If you did not ask for this, ignore this email: your password stays unchanged."
        ),
    },
    "verify": {
        "subject": "Verify your ScholarAI email address",
        "preheader": "Confirm your email address within {hours}.",
        "heading": "Confirm your email address",
        "intro": (
            "Welcome to ScholarAI. Please confirm that this is your email address so we can "
            "help you recover your account if you ever lose access."
        ),
        "button": "Verify my email",
        "after": "If you did not create a ScholarAI account, you can safely ignore this email.",
    },
}


def _hours(hours: int) -> str:
    return "1 hour" if hours == 1 else f"{hours} hours"


def render(purpose: str, name: str, link: str, hours: int, app_url: str) -> Email:
    c = COPY[purpose]
    validity = _hours(hours)
    greeting = f"Hello {name}," if name else "Hello,"
    e = {k: escape(v.format(hours=validity)) for k, v in c.items()}
    link_e, app_e, greeting_e = (
        escape(link, quote=True),
        escape(app_url, quote=True),
        escape(greeting),
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{e["subject"]}</title>
</head>
<body style="margin:0;padding:0;background:{BG};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{e["preheader"]}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{BG};">
<tr><td align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
 style="max-width:560px;background:#ffffff;border:1px solid #dfe8e2;border-radius:14px;">
<tr><td style="padding:28px 32px 8px 32px;font-family:Arial,Helvetica,sans-serif;">
<span style="display:inline-block;width:34px;height:34px;line-height:34px;text-align:center;
 background:{GREEN};color:#ffffff;border-radius:9px;font-size:18px;font-weight:bold;">S</span>
<span style="font-size:20px;font-weight:bold;color:{INK};vertical-align:middle;
 padding-left:8px;">ScholarAI</span>
</td></tr>
<tr><td style="padding:16px 32px 0 32px;font-family:Arial,Helvetica,sans-serif;color:{INK};">
<h1 style="margin:0 0 16px 0;font-size:24px;line-height:1.3;color:{INK};">{e["heading"]}</h1>
<p style="margin:0 0 12px 0;font-size:16px;line-height:1.6;">{greeting_e}</p>
<p style="margin:0 0 24px 0;font-size:16px;line-height:1.6;">{e["intro"]}</p>
</td></tr>
<tr><td align="center" style="padding:0 32px 24px 32px;">
<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td style="border-radius:10px;background:{GREEN};">
<a href="{link_e}" target="_blank" rel="noopener"
 style="display:inline-block;padding:14px 28px;font-family:Arial,Helvetica,sans-serif;
 font-size:16px;font-weight:bold;color:#ffffff;text-decoration:none;border-radius:10px;
 border:1px solid {GREEN_DARK};">{e["button"]}</a>
</td></tr></table>
</td></tr>
<tr><td style="padding:0 32px;font-family:Arial,Helvetica,sans-serif;color:{INK};">
<p style="margin:0 0 8px 0;font-size:14px;line-height:1.6;color:{MUTED};">
This link works once and expires in {escape(validity)}. If the button does not work, copy this
address into your browser:</p>
<p style="margin:0 0 20px 0;font-size:13px;line-height:1.5;word-break:break-all;
 background:{GREEN_SOFT};padding:10px 12px;border-radius:8px;">
<a href="{link_e}" style="color:{GREEN_DARK};">{link_e}</a></p>
<p style="margin:0 0 24px 0;font-size:14px;line-height:1.6;color:{MUTED};">{e["after"]}</p>
</td></tr>
<tr><td style="padding:16px 32px 28px 32px;border-top:1px solid #e6ede8;
 font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:1.6;color:{MUTED};">
ScholarAI evaluates scholarship fit. It never predicts admission.<br>
Sent because of an action on your account at <a href="{app_e}" style="color:{GREEN_DARK};">{app_e}</a>.
ScholarAI staff will never ask for your password.
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>"""
    text = (
        f"{greeting}\n\n{c['intro']}\n\n{c['button']}: {link}\n\n"
        f"This link works once and expires in {validity}.\n\n{c['after']}\n\n"
        f"ScholarAI - {app_url}\nScholarAI staff will never ask for your password.\n"
    )
    return Email(subject=c["subject"], html=html, text=text)
