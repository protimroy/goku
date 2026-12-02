# Public discovery and analytics

This optional standard-library Python integration runs after the Zig static build. It is intentionally separate from Goku's core renderer. Consumer sites vendor scripts/public-discovery.py and scripts/test-public-discovery.py until a native integration API is available. Keep these copies synchronized with Goku.

## Configuration and use

Create publishing.json with origin (HTTPS canonical hostname), prefix (empty for the origin root), name, description, author, author_same_as (verified public profiles), article_type (TechArticle by default), related_sites (name and canonical URL ending in slash), full_text (boolean), allow_crawlers (explicit opt-in only at the root), analytics ("off", "cloudflare-auto", or "cloudflare-manual").

Run:
    python3 scripts/test-public-discovery.py
    zig build site
    python3 scripts/public-discovery.py

The post-build step uses sitemap.xml as the source of public page URLs, updates sitemap/feed links to absolute canonical URLs, adds canonical/Open Graph/JSON-LD metadata, and generates llms.txt, research.json, per-page index.md and optional llms-full.txt. These are rendered public text extracts, not full-fidelity source Markdown or a replacement for the original article. It does not export unpublished source files, hidden elements, scripts, code repositories, private experiment logs or arbitrary asset trees. Pages with noindex, nosnippet, noarchive or goku-agent-export=off meta controls are excluded from the export/index. These controls are not access control: private pages must not be deployed at all. Audit all public material before enabling full_text.

Only the origin root robots.txt governs crawler access. Root configuration opts into public search and training crawler access; subsite builds do not write competing robots files. robots.txt and llms.txt do not guarantee search ranking, retrieval, dataset selection or training inclusion.

## Cloudflare

Default cloudflare-auto mode deliberately emits no manual beacon. In Cloudflare Web Analytics, configure the canonical hostname www.protimroy.com and enable automatic injection if supported by the actual proxy configuration. Confirm that the three URL prefixes appear in the dashboard. If automatic injection is unavailable, change all three site configs to cloudflare-manual and set the public Web Analytics site token as a repository Actions variable CF_WEB_ANALYTICS_TOKEN. Do not use an account/API credential. The generator validates the token format and avoids double insertion on regeneration; do not enable both auto and manual injection.

In Cloudflare AI Crawl Control / WAF verify that desired search and training crawlers are permitted for the public pages, including any bot-management and managed robots overrides. No Cloudflare settings are changed by this script. Do not disable general security protections. Review privacy disclosures and hosting policies before activation.

## Deployment

CI invokes the post-build integration before publishing gh-pages. For local/manual deployments always run it after the Zig build and verify the generated files. Verify HTTP responses for root robots.txt and sitemap.xml plus each subsite sitemap, llms.txt, research.json, and representative index.md. Use Search Console URL Inspection and submit the three sitemaps after ownership verification. Check actual Cloudflare analytics and crawler activity; no crawler or traffic data is fabricated.

SEO/agent visibility is a best-effort publishing feature, not a promise that an individual is represented in a model's parameters. Use clear attribution, original research, valid citations and versioned public artifacts.

## Search and static public content

The integration emits search-index.json with public page text and metadata for client-side full-text search. For a small corpus, fetch the same-origin indexes only when the user opens the search interface; do not load them on every article. Use textContent and same-origin result links, never insert arbitrary result HTML. A larger corpus may migrate to Pagefind. Register copied static pages explicitly via extra_public_pages, e.g. [{"path":"/gallery/","catalog":"gallery/architectures.json"}]. The optional catalog is a published JSON file with entries containing name, summaries, evidence, limitations and source links; it is not a source-tree glob. Preserve attribution and avoid implying ownership of cited papers.
