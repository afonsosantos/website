"""Empty the CDN cache whenever something a visitor can see changes.

Public pages are cached at Cloudflare for hours (see website/edge_cache.py),
so every content change has to purge: publishing or unpublishing a page,
deleting one, and saving the things pages are built from that aren't pages
themselves - site settings, the snippets (the taxonomies and the skills list),
and documents (the CV PDFs are replaced in place, under the same URL).
"""

from django.db.models.signals import post_delete, post_save
from wagtail.documents import get_document_model
from wagtail.models import Page
from wagtail.signals import page_published, page_unpublished

from website.edge_cache import purge_everything


def purge(**kwargs):
    purge_everything()


def connect():
    from about.models import Skill
    from base.models import SiteSettings
    from blog.models import BlogCategory
    from projects.models import Technology

    page_published.connect(purge, dispatch_uid="edge_cache_page_published")
    page_unpublished.connect(purge, dispatch_uid="edge_cache_page_unpublished")
    post_delete.connect(purge, sender=Page, dispatch_uid="edge_cache_page_deleted")
    models = (SiteSettings, BlogCategory, Technology, Skill, get_document_model())
    for model in models:
        uid = f"edge_cache_{model.__name__}"
        post_save.connect(purge, sender=model, dispatch_uid=f"{uid}_saved")
        post_delete.connect(purge, sender=model, dispatch_uid=f"{uid}_deleted")
