import io
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.template import Context, Template
from django.test import SimpleTestCase, override_settings


def render_stylesheets():
    return Template("{% load asset_tags %}{% site_stylesheets %}").render(Context())


class SiteStylesheetsTagTests(SimpleTestCase):
    def test_development_links_every_source_file_in_order(self):
        html = render_stylesheets()
        positions = [html.index(name) for name in settings.SITE_STYLESHEETS]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(html.count("<link"), len(settings.SITE_STYLESHEETS))
        self.assertNotIn("site.min.css", html)

    @override_settings(USE_STYLESHEET_BUNDLE=True)
    def test_production_links_only_the_bundle(self):
        html = render_stylesheets()
        self.assertEqual(html.count("<link"), 1)
        self.assertIn("/static/css/site.min.css", html)


class BundleCssCommandTests(SimpleTestCase):
    def build(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site.min.css"
            out = io.StringIO()
            call_command("bundle_css", output=str(output), stdout=out)
            return output.read_text(encoding="utf-8"), out.getvalue()

    def test_bundle_is_smaller_and_keeps_the_cascade_order(self):
        bundle, report = self.build()
        source_size = sum(
            Path(finders.find(name)).stat().st_size for name in settings.SITE_STYLESHEETS
        )
        self.assertLess(len(bundle.encode()), source_size * 0.75)
        self.assertIn("5 stylesheets", report)
        # tokens.css defines the custom properties; motion.css comes last.
        self.assertLess(bundle.index("--color-accent:"), bundle.index("@view-transition"))
        self.assertNotIn("/*", bundle)

    def test_minifying_does_not_break_calc_or_font_urls(self):
        bundle, _ = self.build()
        # calc() needs the spaces around + and -; a careless minifier eats them.
        self.assertIn("calc(var(--header-height) + 1.5rem)", bundle)
        # Relative font URLs must survive untouched: the bundle is written
        # next to the source files so they keep resolving.
        self.assertIn("../fonts/ClashDisplay-Bold.woff2", bundle)
