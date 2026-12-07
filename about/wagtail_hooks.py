from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from about.models import Skill


class SkillViewSet(SnippetViewSet):
    model = Skill
    icon = "pick"
    list_display = ["name", "category"]
    # Open the listing in the skills' own order, which is the one with the
    # drag handles (and the order the site shows them in).
    ordering = "sort_order"


register_snippet(SkillViewSet)
