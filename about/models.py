import datetime

from django.db import models
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField
from wagtail.models import Orderable, Page
from wagtail.search import index


class AboutPage(Page):
    intro = RichTextField(blank=True, features=["bold", "italic", "link"])
    profile_image = models.ForeignKey(
        "wagtailimages.Image",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    resume_pdf = models.ForeignKey(
        "wagtaildocs.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Resume (PDF)",
        help_text="Upload a downloadable PDF version of your resume.",
    )
    resume_pdf_pt = models.ForeignKey(
        "wagtaildocs.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Resume (PDF, Português)",
        help_text="Optional. If provided, a second download link is shown alongside the English resume.",
    )

    content_panels = Page.content_panels + [
        FieldPanel("intro"),
        InlinePanel("gallery_images", label="Gallery images"),
        FieldPanel("profile_image"),
        FieldPanel("resume_pdf"),
        FieldPanel("resume_pdf_pt"),
        InlinePanel("work_experiences", label="Work experience"),
        InlinePanel("education_entries", label="Education"),
        InlinePanel("certificates", label="Certificates"),
    ]

    search_fields = Page.search_fields + [
        index.SearchField("intro"),
    ]

    parent_page_types = ["home.HomePage"]
    subpage_types = []

    class Meta:
        verbose_name = "About page"

    def get_grouped_skills(self):
        """Every Skill snippet, grouped by category in the order they are listed."""
        groups = {}
        for skill in Skill.objects.all():
            groups.setdefault(skill.category, []).append(skill)
        return groups


class WorkExperience(Orderable):
    page = ParentalKey(
        AboutPage, on_delete=models.CASCADE, related_name="work_experiences"
    )
    job_title = models.CharField(max_length=255)
    organization = models.CharField(max_length=255)
    organization_url = models.URLField(blank=True)
    location = models.CharField(max_length=255, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(
        null=True, blank=True, help_text="Leave blank if this is your current role."
    )
    description = RichTextField(
        blank=True, features=["bold", "italic", "ul", "ol", "link"]
    )
    logo = models.ForeignKey(
        "wagtailimages.Image",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    panels = [
        FieldPanel("job_title"),
        FieldPanel("organization"),
        FieldPanel("organization_url"),
        FieldPanel("location"),
        MultiFieldPanel(
            [FieldPanel("start_date"), FieldPanel("end_date")],
            heading="Dates",
        ),
        FieldPanel("description"),
        FieldPanel("logo"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Work experience"
        verbose_name_plural = "Work experience"

    def __str__(self):
        return f"{self.job_title} at {self.organization}"

    @property
    def duration_display(self):
        """Length of the role, e.g. "2 yrs 11 mos" (to today if current).

        Counts both the start and the end month, the way LinkedIn does:
        Jun 2023 - Apr 2026 is 2 yrs 11 mos, not 2 yrs 10 mos.
        """
        end = self.end_date or datetime.date.today()
        months = (
            (end.year - self.start_date.year) * 12
            + (end.month - self.start_date.month)
            + 1
        )
        years, months = divmod(max(months, 1), 12)
        parts = []
        if years:
            parts.append(f"{years} yr" + ("s" if years > 1 else ""))
        if months:
            parts.append(f"{months} mo" + ("s" if months > 1 else ""))
        return " ".join(parts)


class EducationEntry(Orderable):
    page = ParentalKey(
        AboutPage, on_delete=models.CASCADE, related_name="education_entries"
    )
    qualification = models.CharField(max_length=255)
    institution = models.CharField(max_length=255)
    institution_url = models.URLField(blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    description = RichTextField(
        blank=True, features=["bold", "italic", "ul", "ol", "link"]
    )

    panels = [
        FieldPanel("qualification"),
        FieldPanel("institution"),
        FieldPanel("institution_url"),
        MultiFieldPanel(
            [FieldPanel("start_date"), FieldPanel("end_date")],
            heading="Dates",
        ),
        FieldPanel("description"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Education entry"
        verbose_name_plural = "Education entries"

    def __str__(self):
        return f"{self.qualification}, {self.institution}"


class Certificate(Orderable):
    page = ParentalKey(AboutPage, on_delete=models.CASCADE, related_name="certificates")
    name = models.CharField(max_length=255)
    issuer = models.CharField(max_length=255)
    date_awarded = models.DateField()
    url = models.URLField(blank=True, help_text="Optional link to the credential.")

    panels = [
        FieldPanel("name"),
        FieldPanel("issuer"),
        FieldPanel("date_awarded"),
        FieldPanel("url"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Certificate"
        verbose_name_plural = "Certificates"

    def __str__(self):
        return f"{self.name} ({self.issuer})"


class Skill(Orderable):
    """A snippet, not a child of the About page: the list is site-wide, shown
    grouped on the About page and as the home page's marquee. Registered in
    about/wagtail_hooks.py; Orderable gives the snippet listing drag-to-reorder.
    """

    CATEGORY_CHOICES = [
        ("languages", "Languages"),
        ("frameworks", "Frameworks & libraries"),
        ("tools", "Tools & platforms"),
        ("other", "Other"),
    ]

    name = models.CharField(max_length=100)
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, default="other"
    )

    panels = [
        FieldPanel("name"),
        FieldPanel("category"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Skill"
        verbose_name_plural = "Skills"

    def __str__(self):
        return self.name

    def get_category_display_name(self):
        return dict(self.CATEGORY_CHOICES).get(self.category, self.category)


class AboutPageGalleryImage(Orderable):
    page = ParentalKey(AboutPage, on_delete=models.CASCADE, related_name="gallery_images")
    image = models.ForeignKey(
        "wagtailimages.Image", on_delete=models.CASCADE, related_name="+"
    )
    caption = models.CharField(max_length=255, blank=True)
    alt_text = models.CharField(
        max_length=255,
        help_text="Describe the image for screen reader users.",
    )

    panels = [
        FieldPanel("image"),
        FieldPanel("caption"),
        FieldPanel("alt_text"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Gallery image"
