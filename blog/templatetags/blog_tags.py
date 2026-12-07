from django import template
from wagtail.models import Site

from blog.models import BlogIndexPage

register = template.Library()


@register.simple_tag(takes_context=True)
def blog_feed_url(context):
    """Absolute URL of the site's blog RSS feed, or "" if there is no blog.

    Used for the ``<link rel="alternate">`` in ``base.html`` so feed readers
    can discover the feed from any page.
    """
    request = context.get("request")
    site = Site.find_for_request(request) if request else None
    if site is None:
        return ""
    index = BlogIndexPage.objects.live().descendant_of(site.root_page).first()
    if index is None:
        return ""
    return request.build_absolute_uri(index.get_feed_url(request=request))
