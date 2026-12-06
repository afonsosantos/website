import io
import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from wagtail.models import Page, Site

from home.models import HomePage
from website.edge_cache import EdgeCacheMiddleware, purge_everything

SHARED = "public, max-age=0, s-maxage=600, must-revalidate"
PRIVATE = "private, no-store"


class EdgeCachePageSetup(TestCase):
    def setUp(self):
        root = Page.objects.get(id=1)
        self.home = HomePage(title="Home", slug="home-test")
        root.add_child(instance=self.home)
        Site.objects.filter(is_default_site=True).update(root_page=self.home)
        cache.clear()


@override_settings(EDGE_CACHE_SECONDS=600)
class EdgeCacheMiddlewareTests(EdgeCachePageSetup):
    def test_public_page_is_shared(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], SHARED)

    def test_logged_in_visitor_gets_a_private_page(self):
        user = get_user_model().objects.create_superuser("editor", "e@example.com", "pw")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/")["Cache-Control"], PRIVATE)

    def test_missing_page_is_not_shared(self):
        response = self.client.get("/nope/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Cache-Control"], PRIVATE)

    def test_admin_is_never_shared(self):
        response = self.client.get("/admin/login/")
        self.assertNotIn("s-maxage", response.get("Cache-Control", ""))

    def test_page_with_a_csrf_token_is_not_shared(self):
        # Also the case of a visitor who already has the csrftoken cookie:
        # Django doesn't set it again, so only the body gives the form away.
        request = RequestFactory().get("/contact/")
        response = HttpResponse(b'<input name="csrfmiddlewaretoken" value="x">')
        self.assertFalse(EdgeCacheMiddleware.is_shareable(request, response))

    def test_response_that_sets_a_cookie_is_not_shared(self):
        request = RequestFactory().get("/")
        response = HttpResponse(b"hello")
        response.set_cookie("csrftoken", "abc")
        self.assertFalse(EdgeCacheMiddleware.is_shareable(request, response))

    def test_post_is_not_shared(self):
        request = RequestFactory().post("/")
        self.assertFalse(EdgeCacheMiddleware.is_shareable(request, HttpResponse(b"ok")))

    def test_existing_cache_control_is_left_alone(self):
        def view(request):
            response = HttpResponse(b"ok")
            response["Cache-Control"] = "max-age=60"
            return response

        response = EdgeCacheMiddleware(view)(RequestFactory().get("/"))
        self.assertEqual(response["Cache-Control"], "max-age=60")


class EdgeCacheDisabledTests(EdgeCachePageSetup):
    def test_off_by_default(self):
        self.assertNotIn("Cache-Control", self.client.get("/"))


def _api_response(success):
    resp = mock.MagicMock()
    resp.__enter__.return_value = io.BytesIO(json.dumps({"success": success}).encode())
    return resp


class PurgeTests(EdgeCachePageSetup):
    def test_noop_without_credentials(self):
        with mock.patch("website.edge_cache.urllib.request.urlopen") as urlopen:
            self.assertFalse(purge_everything())
        urlopen.assert_not_called()

    @override_settings(CLOUDFLARE_API_TOKEN="tok", CLOUDFLARE_ZONE_ID="zone123")
    def test_purges_the_whole_zone(self):
        with mock.patch(
            "website.edge_cache.urllib.request.urlopen",
            return_value=_api_response(True),
        ) as urlopen:
            self.assertTrue(purge_everything())
        request = urlopen.call_args.args[0]
        self.assertIn("/zones/zone123/purge_cache", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer tok")
        self.assertEqual(json.loads(request.data), {"purge_everything": True})

    @override_settings(CLOUDFLARE_API_TOKEN="tok", CLOUDFLARE_ZONE_ID="zone123")
    def test_a_failed_purge_does_not_raise(self):
        with mock.patch(
            "website.edge_cache.urllib.request.urlopen", side_effect=TimeoutError
        ):
            with self.assertLogs("website.edge_cache", level="ERROR"):
                self.assertFalse(purge_everything())

    def test_publishing_and_unpublishing_a_page_purge(self):
        with mock.patch("base.signals.purge_everything") as purge:
            self.home.save_revision().publish()
            self.assertEqual(purge.call_count, 1)
            self.home.unpublish()
            self.assertEqual(purge.call_count, 2)

    def test_management_command_reports_when_unconfigured(self):
        out = io.StringIO()
        call_command("purge_edge_cache", stdout=out)
        self.assertIn("nothing purged", out.getvalue())
