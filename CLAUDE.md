# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A personal website (portfolio / CV / blog / contact form) built on Wagtail 7 + Django 5.2. All content is edited through the Wagtail admin at `/admin/` — page models exist so that Home, About, Projects, and Blog content can be changed without touching code.

## Commands

Local dev runs directly with `manage.py runserver` — no Docker, no separate database server. `website/settings/dev.py` defaults to SQLite (`db.sqlite3`) if `DATABASE_URL` isn't set.

```bash
uv sync                       # install/update deps into .venv

# migrations / superuser
uv run python manage.py migrate
uv run python manage.py createsuperuser

# after changing any model (including StreamField block definitions in
# base/blocks.py — Wagtail migrations track those too)
uv run python manage.py makemigrations
uv run python manage.py migrate

# tests — full suite or a single app/test
uv run python manage.py test
uv run python manage.py test blog
uv run python manage.py test contact.tests.ContactPageSubmissionTests.test_valid_submission_creates_record_and_sends_email

# lint / format
uv run ruff check .
uv run ruff format .

uv run python manage.py runserver
```

Dependencies are managed with [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock` — no `requirements.txt`). Use `uv add <package>` / `uv remove <package>` and commit the updated `uv.lock`; don't hand-edit dependency versions in `pyproject.toml`.

Site: http://localhost:8000 · Admin: http://localhost:8000/admin/ · Emails print to the console in dev (see `EMAIL_URL` in `.env.example`).

## Architecture

### App boundary: `base` holds shared StreamField blocks, not page content

`base/blocks.py` defines the blocks reused across apps: `BodyStreamBlock` (heading, richtext, image, quote, embed, code) is used by both `blog.BlogPage.body` and `projects.ProjectPage.body`, and `HomeStreamBlock` (hero, featured_projects, latest_posts, CTA) drives `home.HomePage.sections`. When adding a block type meant to appear in more than one page's StreamField, put it in `base/blocks.py`, not in the app that happens to need it first. `base` also holds `SiteSettings` (`base/models.py`, footer text, social links, default OG image) and the `primary_nav` template tag (`base/templatetags/navigation_tags.py`).

`base/wagtail_hooks.py` registers a custom admin-only tool, "Cover generator" (`base/views.py`'s `CoverGeneratorView`, template at `base/templates/base/admin/cover_generator.html`, extending `wagtailadmin/generic/base.html` so it gets the normal admin chrome/theme for free) — a canvas-based generator that draws a gradient-background cover image with the post title in Clash Display, matching the site's own design tokens, and exports it as WebP (`website/static/js/cover-generator.js`). It's registered like any other Wagtail admin extension (`register_admin_urls` + `register_admin_menu_item` hooks), not routed through the public-facing URLs.

Changing `base/blocks.py` changes the migration state of every app whose StreamField uses those blocks (see `blog/migrations/0002_alter_blogpage_body.py` / `projects/migrations/0002_alter_projectpage_body.py` for the precedent) — run `makemigrations` for all affected apps together, not just the one you were editing.

### CV/portfolio data model: Orderable + InlinePanel, not StreamField

`about.AboutPage`'s work experience, education, and certificates are `Orderable` child models with `ParentalKey`/`InlinePanel` (see `about/models.py`), not StreamField blocks. This is deliberate: they're homogeneous, schema-rigid, repeating records (a work history entry always has a job title, org, start/end date), where StreamField's freeform reordering-of-mixed-types doesn't add anything — the plain child-model + `InlinePanel` pattern gives typed fields and ordering for free.

Skills are the exception: `about.Skill` is a snippet (Snippets → Skills, registered through `SkillViewSet` in `about/wagtail_hooks.py`), not a child of the About page, because the list is site-wide — the About page shows it grouped by category (`AboutPage.get_grouped_skills()`) and the home page's marquee shows it as one line. It still subclasses `Orderable`: Wagtail picks up `sort_order` and gives the snippet listing drag-to-reorder, and that one order is what both places follow. It started as an `InlinePanel` on the About page; `about/migrations/0005_skill_as_snippet.py` only dropped the page link, keeping the rows and their order.

`projects.Technology` and `blog.BlogCategory` are `@register_snippet` models (shared taxonomies across pages), while `blog` tags use the standard Wagtail/taggit `ClusterTaggableManager` + `TaggedItemBase` pattern (`BlogPageTag`). Don't add a fifth taxonomy mechanism — extend one of these three depending on whether it's a controlled vocabulary (snippet) or freeform (taggit).

The CV itself is single-language. The only bilingual piece is the resume download — `AboutPage.resume_pdf` (English) and `resume_pdf_pt` (Português) are just two separate uploaded files, and the template shows both download buttons whenever both are set. This was a deliberate scope cut: don't extend it into full page-content translation (per-language `intro`/`intro_pt` fields, duplicated work-experience/education entries, etc.) unless explicitly asked for — that was tried once and explicitly rejected in favor of keeping this scoped to just the resume file.

`BlogIndexPage.get_context()` filters the category list down to categories actually used by a *live* post (`BlogCategory.objects.filter(blogpage__in=self.get_posts())`) rather than listing every snippet — an unused category is a dead filter option, not a useful one. Keep that pattern if you add a similar filter (e.g. a tag cloud) elsewhere.

### Settings split and env handling

`website/settings/{base,dev,production}.py`, all env-driven via `django-environ`. `dev.py` defaults `DATABASE_URL` to a local SQLite file and `EMAIL_URL` to the console backend, so local dev needs no external services. `production.py` does `from .base import *` and is intentionally exempted from ruff's F403/F405 in `pyproject.toml`. Media storage in `production.py` switches to S3 (`storages.backends.s3.S3Storage`) only if `AWS_STORAGE_BUCKET_NAME` is set — leave it unset for the VM deployment path, where media lives in a local Docker volume instead.

### Two deployment paths, one Dockerfile

Docker is a production-only concern in this repo — local dev runs `manage.py runserver` directly, no containers involved. `Dockerfile` is multi-stage: `builder` (uv-installed prod deps only) → `runtime` (the production image, COPYs the app in, runs `collectstatic` at build time with throwaway env values, then `migrate && gunicorn` at container start).

Gunicorn runs with `--workers 2 --threads 4 --worker-class gthread`, not the bare default (a single sync worker). With only one worker, every request — including the Wagtail admin's own autosave (fires on a 500ms debounce while editing) and its live-preview re-render — queued up behind whatever the process was already doing, which is what made admin editing feel slow. `gthread` was chosen over more sync workers because its threads share memory within a process, which matters on the small (2 vCPU / ~2GB RAM) VM this is deployed on. Note this doesn't fix the underlying cause of any *single* request being slow: no `TASKS` backend is configured, so Wagtail's per-save reference-index and search-index updates (`django_tasks`'s `ImmediateBackend`) still run synchronously inside the request instead of in the background. Configuring a real backend (e.g. `django_tasks`'s database backend) would fix that too, but needs a permanently-running worker process (`manage.py db_worker`) — a real memory cost on this VM, not done here.

- `docker-compose.prod.yml` — self-hosted VM deployment (the recommended path for this project): Postgres and uploaded media both live in named Docker volumes on the VM itself (no managed DB, no S3), fronted by Caddy (`Caddyfile`). Has its own explicit `name: website-prod`.
- PaaS deployment (Render/Fly/Railway) is also supported by the plain `runtime` stage against a managed Postgres + S3 media — see README for details.

Don't assume one when changing deployment-related code; check which path a change targets.

Caddy defaults to `{$DOMAIN}` for automatic Let's Encrypt HTTPS, which needs the VM directly reachable on 80/443 from the public internet. If the VM instead sits behind another reverse proxy that already terminates TLS (this repo's own deployment is set up this way, behind CloudPanel) — the Caddyfile switches to `:80` plain HTTP, the Caddy port mapping in `docker-compose.prod.yml` becomes `8080:80` instead of `80:80` (rootless Docker installs can't bind ports below 1024 without extra host config), and `.env.prod` keeps `SECURE_SSL_REDIRECT=false` as a defensive default even though the `trusted_proxies` fix below means Django now detects HTTPS correctly. Also note: Django's `urls.py` only serves `MEDIA_URL` when `DEBUG=True` — in production, Caddy serves `/media/*` directly from the same `media_data` volume (mounted read-only into the `caddy` service too), not Django/WhiteNoise.

The Caddyfile's global `servers { trusted_proxies static 172.16.0.0/12 }` block matters in the reverse-proxy-fronted mode: Docker's port-publishing NAT makes CloudPanel's connection appear to Caddy as coming from the Docker bridge gateway IP, not CloudPanel's real address, so without `trusted_proxies` Caddy doesn't trust the `X-Forwarded-Proto: https` CloudPanel actually sends and resets it to `http` (Caddy's own listener is plain HTTP) before forwarding to Django. That silently broke `request.is_secure()`/`request.scheme` — canonical URLs, `og:url`, and JSON-LD `url` fields rendered as `http://` despite every real visitor being on HTTPS, and Django's own HSTS header logic never fired. Confirmed via a temporary Caddy access log on the deployed VM showing the real inbound `X-Forwarded-Proto` and connecting IP; verify a fresh deployment's actual Docker bridge subnet with `docker network inspect <project>_default` if headers still look wrong after deploying — `172.16.0.0/12` covers Docker's default bridge range but isn't guaranteed for every Docker install. The list is the `TRUSTED_PROXIES` variable in `.env.prod` (space-separated CIDRs, defaulting to the Docker range): a proxy running on a *different host* - the live site's is Nginx Proxy Manager on 10.0.10.102 - reaches Caddy with its own LAN address, not the bridge gateway's, and must be added there. The giveaway that it's missing is a mixed picture: `robots.txt`'s `Sitemap:` line, `og:url` and the JSON-LD `url` say `http://` while the canonical `<link>` says `https://` - Cloudflare's Automatic HTTPS Rewrites fixes `href` attributes on the way out and hides the problem in exactly one place.

Security response headers are split by who has a config knob for them: `Content-Security-Policy`, `Permissions-Policy`, and `Cross-Origin-Resource-Policy` are set in `Caddyfile` since Django has no built-in setting for them, while `Strict-Transport-Security`, `X-Content-Type-Options`, and `X-Frame-Options` come from Django's `SecurityMiddleware`/`XFrameOptionsMiddleware` (`website/settings/production.py`) — don't add HSTS to the Caddyfile too, that produced two different `Strict-Transport-Security` values on the same response (see the `trusted_proxies` note above for why Django's copy didn't used to fire in the reverse-proxy-fronted mode). CSP/Permissions-Policy are scoped to skip `/admin/*` (via a Caddy `not path` matcher) because Wagtail admin and the front-end `{% wagtailuserbar %}` overlay need inline scripts/styles that a strict policy would break. If a reverse proxy in front of Caddy (e.g. CloudPanel) also injects its own default security headers, turn that off in the proxy's vhost config — otherwise the client sees two values for the same header (observed in practice: CloudPanel's own `X-Frame-Options: SAMEORIGIN` alongside Django's `X-Frame-Options: DENY`), which security scanners flag and browsers resolve inconsistently.

### Edge caching (Cloudflare)

The production site sits behind Cloudflare, and public pages are cached at its edge: rendering a page takes the small VM 200-350 ms, a cache hit takes none of that. The split of responsibilities is deliberate - **the app decides what may be cached, Cloudflare only obeys**:

- `website/edge_cache.py`'s `EdgeCacheMiddleware` (outermost in `MIDDLEWARE`) puts `Cache-Control: public, max-age=0, s-maxage=<EDGE_CACHE_SECONDS>, must-revalidate` on responses that are identical for every visitor, and `private, no-store` on everything else. "Everything else" is: non-GET, non-200, `/admin/` and `/documents/`, any request carrying a session cookie (a logged-in editor's pages have the Wagtail userbar in them), any response that sets a cookie, and any page whose HTML contains a CSRF token (forms - the contact page). Cloudflare ignores `Vary: Cookie`, so that header protects nothing here; per-visitor pages have to be excluded in `is_shareable()`. If you add a page that renders differently per visitor in some new way, add the condition there.
- On the Cloudflare side there is one cache rule for the zone: HTML is eligible for cache, edge TTL taken from the origin's `Cache-Control`. No TTLs or path lists live in the dashboard.
- Because the TTL is long (hours), every content change purges the whole zone: `base/signals.py` calls `purge_everything()` on page publish/unpublish/delete and on saves of site settings, the snippets (taxonomies and skills) and documents; the container's start command runs `manage.py purge_edge_cache` on every deploy (cached HTML would otherwise keep pointing at the previous build's hashed CSS/JS names). Purging everything rather than per-URL is on purpose - a published post also changes the blog index, the home page's latest-posts block and tag/category listings, and the site is small.
- All of it is env-driven and off by default: `EDGE_CACHE_SECONDS=0` adds no headers (dev, tests); without `CLOUDFLARE_API_TOKEN`/`CLOUDFLARE_ZONE_ID` purging is a silent no-op. Don't run a long TTL without the purge credentials.
- Content changed outside Django's request cycle (a `manage.py shell` script, a restored database) fires the same signals only if it goes through the ORM/`publish()`; after anything that doesn't, run `manage.py purge_edge_cache`.

Static files keep WhiteNoise's own year-long `immutable` header (hashed names); `/media/` is served by Caddy with a 30-day `Cache-Control` set in the `Caddyfile`.

### Design system

`website/static/css/{tokens,layout,components,code,motion}.css`, in that cascade order. The order lives in `SITE_STYLESHEETS` (`website/settings/base.py`), not in the template: `base.html` only calls `{% site_stylesheets %}` (`base/templatetags/asset_tags.py`), which links the five source files in development and, in production (`USE_STYLESHEET_BUNDLE`), the single minified `css/site.min.css` that `manage.py bundle_css` builds from them with rcssmin. The bundle is a build artifact - gitignored, generated in the Dockerfile right before `collectstatic` - so edit the source files, never the bundle, and add a new stylesheet by appending it to `SITE_STYLESHEETS`. It is written next to its sources on purpose: the stylesheets' relative `url(../fonts/...)` references keep resolving and still get hashed by the manifest storage. `tokens.css` defines the palette/type-scale as custom properties (light default, overridden under both `@media (prefers-color-scheme: dark)` and `:root[data-theme="dark"/"light"]` for an explicit toggle) — style everything through the tokens, not with hardcoded colors. Two font families carry the whole site (self-hosted under `website/static/fonts/`, no font CDN): Clash Display for headings and the header wordmark, General Sans for body copy. JetBrains Mono is used only inside code blocks, not as a UI font.

The layout is a slim sticky top bar over a single centered column (`base/templates/base/includes/primary_nav.html`, `.site-header`/`.site-nav` in `layout.css`): the wordmark on the left, a numbered index of pages and the theme toggle on the right, collapsing behind a "Menu" toggle into a full panel under the bar below the `48rem` breakpoint. (It replaced a fixed left sidebar, the "spine".) The bar is as wide as `.container`, so it lines up with the home page's sections; `body` is a flex column so the footer sits at the bottom on short pages. `primary_nav` (`base/templatetags/navigation_tags.py`) sets `aria-current="page"` on the current page's link and `aria-current="true"` on a section's link while one of its children is open. Project/post listings (`.index-list`/`.index-row` in `components.css`) are numbered rows rather than a card grid — `.card-grid` still exists, but only for the plain image gallery on project pages, with no card styling.

Everything that moves is in `motion.css` plus `website/static/js/motion.js` (loaded with `defer`; `website.js` stays synchronous in `<head>` for the theme): cross-document View Transitions between pages, the circular-reveal theme switch, the hero's canvas streamline field and letter-by-letter headline, the home page's skills marquee (`{% tech_marquee %}`, `about/templatetags/skill_tags.py`, fed from the `Skill` snippets minus the "Other" category), scroll reveals, the header's scroll-progress rule, and the footer wordmark. All of it is progressive enhancement and switches off under `prefers-reduced-motion`. Things to keep true when touching it:
- The Caddyfile CSP has no `'unsafe-inline'` for scripts — animation code goes in a static file, never an inline `<script>`.
- Scroll reveals hide their targets only by adding `.reveal` from `motion.js` itself, never from CSS alone, so a failed script load can't leave content invisible. The target list is the `REVEAL_SELECTOR` array in `motion.js`, not attributes in each template.
- Don't put a `transform` on `.index-row__title` (or animate the row's children with one): the title link's `::after` is the full-row click target, positioned against `.index-row`, and a transformed ancestor would become its containing block and shrink the clickable area to the title.
- Don't give `.site-header` a `backdrop-filter`/`transform`: it would become the containing block for the mobile nav panel's `position: fixed` and clip the panel to the bar.
- `.button` takes its colours from `--color-text`/`--color-bg`, with no per-theme override rules; `:root[data-theme] .button` overrides were tried and out-specified `.button--outline` and `:hover`.

Two non-obvious things worth knowing before you touch related markup:
- The mobile nav's checkbox (`#nav-toggle`) must stay the *first* child inside `.site-header__inner`, before `.wordmark`, the toggle `<label>`, and `.site-nav`. The CSS reveals the nav and swaps the toggle label's text via `:checked ~` (general sibling) selectors, which only match elements *after* the checkbox in the DOM — move the checkbox later and the toggle silently stops working (no error, it just never opens). A `<details>`/`<summary>` element was tried instead of this checkbox pattern early on and rejected: a closed `<details>`'s box collapses to 0×0 in every engine even if you force the child's `display` back open with CSS.
- Content-width containers come in three sizes (`tokens.css`'s `--content-width`/`--content-width-wide`/`--wide-width`, `.container--narrow`/`.container--medium`/`.container` in `layout.css`). About, Projects, and Blog (both index and detail pages) all deliberately use `.container--medium` so their content columns line up at the same width — don't reintroduce `.container--narrow` there without a reason.

Code blocks (the `code` block in `BodyStreamBlock`) are highlighted server-side with Pygments (`base/blocks.py`'s `CodeBlock.get_context`) — no client-side JS highlighter. `code.css` holds the generated Pygments theme (light + dark variants); regenerate it with `pygments.formatters.HtmlFormatter(style=...).get_style_defs(...)` if you change the styles, don't hand-edit the color rules.

There is no front-end search page — the `search` app (a custom `/search/` view over Wagtail's DB search backend) was removed as unused. Wagtail's built-in search (`wagtail.search`, used internally by the admin) is unaffected.
