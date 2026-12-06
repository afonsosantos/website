"""Cloudflare Turnstile form field for the contact form.

Small enough not to warrant a third-party package: the widget is a
`<div class="cf-turnstile">` plus Cloudflare's external api.js (no inline
script, so the Caddyfile CSP only needs challenges.cloudflare.com), and the
token is checked server-side against the siteverify endpoint.
https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.html import format_html

logger = logging.getLogger(__name__)

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
SCRIPT_URL = "https://challenges.cloudflare.com/turnstile/v0/api.js"
# Cloudflare posts the token under this name, not the Django field's name.
RESPONSE_FIELD = "cf-turnstile-response"


def turnstile_enabled():
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


class TurnstileWidget(forms.Widget):
    def value_from_datadict(self, data, files, name):
        return data.get(RESPONSE_FIELD)

    def render(self, name, value, attrs=None, renderer=None):
        return format_html(
            '<script src="{}" async defer></script>'
            '<div class="cf-turnstile" data-sitekey="{}"></div>',
            SCRIPT_URL,
            settings.TURNSTILE_SITE_KEY,
        )


class TurnstileField(forms.Field):
    widget = TurnstileWidget
    default_error_messages = {
        "required": "Please complete the verification challenge.",
        "invalid": "Verification failed, please try again.",
    }

    def __init__(self, **kwargs):
        kwargs.setdefault("label", "")
        super().__init__(required=True, **kwargs)

    def validate(self, value):
        super().validate(value)
        payload = urllib.parse.urlencode(
            {"secret": settings.TURNSTILE_SECRET_KEY, "response": value}
        ).encode()
        try:
            with urllib.request.urlopen(SITEVERIFY_URL, payload, timeout=10) as resp:
                result = json.load(resp)
        except (urllib.error.URLError, TimeoutError, ValueError):
            logger.exception("Turnstile siteverify request failed")
            raise ValidationError(self.error_messages["invalid"], code="invalid")
        if not result.get("success"):
            logger.warning("Turnstile rejected token: %s", result.get("error-codes"))
            raise ValidationError(self.error_messages["invalid"], code="invalid")
