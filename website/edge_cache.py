"""Caching public pages at the CDN edge (Cloudflare).

Two halves:

- ``EdgeCacheMiddleware`` marks responses that are the same for every visitor
  with ``Cache-Control: public, max-age=0, s-maxage=<EDGE_CACHE_SECONDS>``:
  the CDN may keep them, browsers always revalidate. Everything else is marked
  ``private, no-store``. A Cloudflare cache rule makes HTML eligible for
  caching and takes its TTL from this header, so the app - not the dashboard -
  decides what is safe to share.
- ``purge_everything`` empties the zone's cache; it is called whenever content
  changes (see ``base/signals.py``) and after a deploy (``purge_edge_cache``
  management command), so a long TTL never means stale pages.

Both are off unless configured: with ``EDGE_CACHE_SECONDS=0`` (the default)
the middleware adds nothing, and without ``CLOUDFLARE_API_TOKEN`` /
``CLOUDFLARE_ZONE_ID`` purging is a no-op.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

# Never shared: the admin (and anything it embeds), and Wagtail's document
# view, which checks per-user permissions.
PRIVATE_PREFIXES = ("/admin/", "/django-admin/", "/documents/")
PURGE_URL = "https://api.cloudflare.com/client/v4/zones/{zone}/purge_cache"


class EdgeCacheMiddleware:
    """Must be the outermost middleware, so it sees the cookies that
    SessionMiddleware and CsrfViewMiddleware add on the way out."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        ttl = settings.EDGE_CACHE_SECONDS
        # Static files (WhiteNoise) and views that chose their own policy.
        if not ttl or response.has_header("Cache-Control"):
            return response
        if self.is_shareable(request, response):
            response["Cache-Control"] = (
                f"public, max-age=0, s-maxage={ttl}, must-revalidate"
            )
        else:
            response["Cache-Control"] = "private, no-store"
        return response

    @staticmethod
    def is_shareable(request, response):
        """True if every anonymous visitor would get this exact response.

        Cloudflare ignores ``Vary: Cookie``, so anything per-visitor has to be
        kept out of the cache here rather than left to that header.
        """
        if request.method not in ("GET", "HEAD") or response.status_code != 200:
            return False
        if request.path.startswith(PRIVATE_PREFIXES):
            return False
        # A logged-in editor's pages carry the Wagtail userbar; a response
        # that sets a cookie is addressed to one browser.
        if settings.SESSION_COOKIE_NAME in request.COOKIES or response.cookies:
            return False
        # A page with a form embeds a CSRF token tied to one visitor's cookie.
        # (Checking for the cookie isn't enough: Django only re-sends it to
        # visitors who don't have one yet.)
        if response.streaming or b"csrfmiddlewaretoken" in response.content:
            return False
        return True


def purge_everything():
    """Empty the Cloudflare cache for the site's zone.

    The site is small enough that purging everything is simpler and safer
    than working out which listings, tag pages and home-page blocks a changed
    page appears in. Returns True if a purge was sent and accepted. Never
    raises: a failed purge must not break publishing a page.
    """
    token = settings.CLOUDFLARE_API_TOKEN
    zone = settings.CLOUDFLARE_ZONE_ID
    if not (token and zone):
        return False
    request = urllib.request.Request(
        PURGE_URL.format(zone=zone),
        data=json.dumps({"purge_everything": True}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            ok = bool(json.load(resp).get("success"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        logger.exception("Cloudflare cache purge failed")
        return False
    if not ok:
        logger.error("Cloudflare cache purge was rejected")
    return ok
