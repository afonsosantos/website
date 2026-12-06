from django.conf import settings
from django.core.management.base import BaseCommand

from website.edge_cache import purge_everything


class Command(BaseCommand):
    help = (
        "Empty the Cloudflare cache for the site. Run after every deploy: cached "
        "pages still reference the previous build's hashed CSS/JS file names."
    )

    def handle(self, *args, **options):
        if not (settings.CLOUDFLARE_API_TOKEN and settings.CLOUDFLARE_ZONE_ID):
            self.stdout.write(
                "CLOUDFLARE_API_TOKEN / CLOUDFLARE_ZONE_ID not set - nothing purged."
            )
            return
        if purge_everything():
            self.stdout.write(self.style.SUCCESS("Cloudflare cache purged."))
        else:
            self.stderr.write(self.style.ERROR("Purge failed - see the log."))
            raise SystemExit(1)
