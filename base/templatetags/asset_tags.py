from django import template
from django.conf import settings
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join

register = template.Library()


@register.simple_tag
def site_stylesheets():
    """The <link> tags for the site's CSS.

    In production one combined, minified file (built by `manage.py bundle_css`
    during the Docker build): five render-blocking requests become one. In
    development the individual source files, so edits show up on reload with
    nothing to rebuild.
    """
    if settings.USE_STYLESHEET_BUNDLE:
        return format_html(
            '<link rel="stylesheet" type="text/css" href="{}">',
            static(settings.SITE_STYLESHEET_BUNDLE),
        )
    return format_html_join(
        "\n        ",
        '<link rel="stylesheet" type="text/css" href="{}">',
        ((static(name),) for name in settings.SITE_STYLESHEETS),
    )
