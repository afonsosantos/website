from django import template
from wagtail.models import Site

register = template.Library()


@register.inclusion_tag("base/includes/primary_nav.html", takes_context=True)
def primary_nav(context):
    request = context["request"]
    site = Site.find_for_request(request)
    menu_pages = site.root_page.get_children().live().in_menu() if site else []

    menu_items = []
    for page in menu_pages:
        url = page.get_url(request)
        # aria-current: "page" on the page itself, "true" on its section
        # while one of its children (a project, a blog post) is open.
        if request.path == url:
            current = "page"
        elif request.path.startswith(url):
            current = "true"
        else:
            current = ""
        menu_items.append({"title": page.title, "url": url, "current": current})

    return {"menu_items": menu_items}
