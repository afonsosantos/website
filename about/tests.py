import datetime

from django.core.cache import cache
from django.test import TestCase
from wagtail.models import Page, Site

from about.models import AboutPage, Skill, WorkExperience
from about.templatetags.skill_tags import tech_marquee
from home.models import HomePage


class AboutPageTests(TestCase):
    def setUp(self):
        root = Page.objects.get(id=1)
        home = HomePage(title="Home", slug="home-test")
        root.add_child(instance=home)
        Site.objects.filter(is_default_site=True).update(root_page=home)
        # Wagtail caches site root paths in the process cache, not the DB
        # transaction, so it survives across TestCase rollbacks unless
        # cleared explicitly.
        cache.clear()

        self.about_page = AboutPage(title="About", slug="about")
        home.add_child(instance=self.about_page)
        self.about_page.skills.add(
            Skill(name="Python", category="languages"),
            Skill(name="Django", category="frameworks"),
            Skill(name="Go", category="languages"),
        )
        self.about_page.save()

    def test_grouped_skills_groups_by_category(self):
        groups = self.about_page.get_grouped_skills()
        self.assertEqual({s.name for s in groups["languages"]}, {"Python", "Go"})
        self.assertEqual({s.name for s in groups["frameworks"]}, {"Django"})

    def test_page_renders(self):
        response = self.client.get(self.about_page.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Python")

    def test_work_experience_duration_counts_both_end_months(self):
        def duration(start, end):
            return WorkExperience(start_date=start, end_date=end).duration_display

        date = datetime.date
        self.assertEqual(duration(date(2023, 6, 1), date(2026, 4, 30)), "2 yrs 11 mos")
        self.assertEqual(duration(date(2021, 9, 1), date(2022, 8, 31)), "1 yr")
        self.assertEqual(duration(date(2024, 3, 1), date(2024, 3, 20)), "1 mo")
        self.assertEqual(duration(date(2020, 1, 1), date(2022, 2, 1)), "2 yrs 2 mos")

    def test_tech_marquee_lists_technologies_but_not_other_skills(self):
        self.about_page.skills.add(Skill(name="Team Leadership", category="other"))
        self.about_page.save()

        context = tech_marquee()

        self.assertEqual(context["skills"], ["Python", "Django", "Go"])
        self.assertGreater(context["duration"], 0)

    def test_tech_marquee_ignores_an_unpublished_about_page(self):
        self.about_page.unpublish()

        self.assertEqual(tech_marquee()["skills"], [])

    def test_home_page_shows_the_marquee_after_its_first_section(self):
        home = self.about_page.get_parent().specific
        home.sections = [("hero", {"heading": "Hello", "subheading": "Welcome"})]
        home.save()

        response = self.client.get(home.url)

        self.assertContains(response, 'class="marquee"')
        self.assertContains(response, "<li>Django</li>", count=2, html=True)
