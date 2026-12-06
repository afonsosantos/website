from pathlib import Path

import rcssmin
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Concatenate the site's stylesheets (settings.SITE_STYLESHEETS, in order) "
        "and minify them into one file (settings.SITE_STYLESHEET_BUNDLE). Run "
        "before collectstatic; the Dockerfile does."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            help="Write the bundle here instead of next to the source stylesheets.",
        )

    def handle(self, *args, **options):
        sources = []
        for name in settings.SITE_STYLESHEETS:
            path = finders.find(name)
            if not path:
                raise CommandError(f"Stylesheet not found: {name}")
            sources.append(Path(path))

        # Written next to the sources, so the relative url(../fonts/...)
        # references inside the stylesheets still point at the same files
        # (and get hashed by the manifest storage like any other).
        output = (
            Path(options["output"])
            if options["output"]
            else sources[0].parent / Path(settings.SITE_STYLESHEET_BUNDLE).name
        )

        combined = "\n".join(path.read_text(encoding="utf-8") for path in sources)
        minified = rcssmin.cssmin(combined)
        output.write_text(minified, encoding="utf-8")

        self.stdout.write(
            f"{len(sources)} stylesheets, {len(combined.encode()):,} bytes -> "
            f"{output.name}, {len(minified.encode()):,} bytes"
        )
