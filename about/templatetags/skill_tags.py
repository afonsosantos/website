from django import template

from about.models import Skill

register = template.Library()

# Seconds of travel per skill - keeps the marquee's speed constant however
# many skills are listed, instead of a fixed duration that speeds up as the
# list grows.
MARQUEE_SECONDS_PER_ITEM = 2.6


@register.inclusion_tag("about/includes/tech_marquee.html")
def tech_marquee():
    """The About page's toolbox as a scrolling line of type (home page).

    "Other" skills (Agile, Team Leadership, ...) are left out: the marquee is
    a wall of technology names, and those read as filler in it.
    """
    skills = list(
        Skill.objects.filter(page__live=True)
        .exclude(category="other")
        .order_by("sort_order")
        .values_list("name", flat=True)
    )
    return {
        "skills": skills,
        "duration": round(len(skills) * MARQUEE_SECONDS_PER_ITEM),
    }
