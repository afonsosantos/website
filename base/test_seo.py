import datetime
from types import SimpleNamespace

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from wagtail.models import Page, Site

from base.templatetags.seo_tags import meta_description
from blog.models import BlogIndexPage, BlogPage
from home.models import HomePage


class MetaDescriptionTagTests(SimpleTestCase):
    def test_search_description_wins(self):
        page = SimpleNamespace(search_description="From the promote tab", intro="Intro")
        self.assertEqual(meta_description(page), "From the promote tab")

    def test_falls_back_to_summary_then_intro(self):
        self.assertEqual(
            meta_description(SimpleNamespace(search_description="", summary="A summary")),
            "A summary",
        )
        self.assertEqual(
            meta_description(SimpleNamespace(search_description="", intro="An intro")),
            "An intro",
        )

    def test_rich_text_is_flattened_and_truncated(self):
        page = SimpleNamespace(intro="<p>Tom &amp; Jerry</p>\n<p>" + "word " * 60 + "</p>")
        description = meta_description(page)
        self.assertTrue(description.startswith("Tom & Jerry word"))
        self.assertLessEqual(len(description), 160)
        self.assertNotIn("<", description)

    def test_nothing_to_describe(self):
        self.assertEqual(meta_description(SimpleNamespace()), "")
        self.assertEqual(meta_description(""), "")


class MetaDescriptionRenderingTests(TestCase):
    def setUp(self):
        root = Page.objects.get(id=1)
        home = HomePage(title="Home", slug="home-test")
        root.add_child(instance=home)
        Site.objects.filter(is_default_site=True).update(root_page=home)
        cache.clear()
        index = BlogIndexPage(title="Blog", slug="blog")
        home.add_child(instance=index)
        self.post = BlogPage(
            title="A post",
            slug="a-post",
            date=datetime.date(2026, 1, 1),
            intro="What this post is about.",
        )
        index.add_child(instance=self.post)

    def test_blog_post_without_search_description_uses_its_intro(self):
        response = self.client.get(self.post.url)
        self.assertContains(
            response, '<meta name="description" content="What this post is about." />'
        )
        self.assertContains(
            response,
            '<meta property="og:description" content="What this post is about." />',
        )

    def test_nav_checkbox_has_an_accessible_name(self):
        self.assertContains(self.client.get("/"), 'id="nav-toggle"')
        self.assertContains(self.client.get("/"), 'aria-label="Menu"')
