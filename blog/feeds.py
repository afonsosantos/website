from django.contrib.syndication.views import Feed
from django.utils.feedgenerator import Rss201rev2Feed

FEED_LENGTH = 20


class BlogFeed(Feed):
    """RSS 2.0 feed of a blog index's live posts, newest first.

    Served from ``BlogIndexPage``'s ``feed/`` route. Links are relative page
    URLs; ``Feed`` makes them absolute from the request's host and scheme.
    """

    feed_type = Rss201rev2Feed

    def get_object(self, request, index_page):
        self.request = request
        return index_page

    def title(self, index_page):
        site = index_page.get_site()
        if site and site.site_name:
            return f"{index_page.title} - {site.site_name}"
        return index_page.title

    def link(self, index_page):
        return index_page.get_url(request=self.request)

    def description(self, index_page):
        return index_page.intro or index_page.title

    def items(self, index_page):
        return index_page.get_posts()[:FEED_LENGTH]

    def item_title(self, post):
        return post.title

    def item_description(self, post):
        return post.intro

    def item_link(self, post):
        return post.get_url(request=self.request)

    def item_pubdate(self, post):
        return post.first_published_at

    def item_updateddate(self, post):
        return post.last_published_at

    def item_categories(self, post):
        return [category.name for category in post.categories.all()]
