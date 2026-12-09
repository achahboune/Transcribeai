# Launch checklist status (TranscribeAI)

Done in code: sitemap (21 URLs with lastmod), robots.txt, llms.txt, canonical, unique titles (<=60) and descriptions (70-160), one H1 per page, heading order, structured data (Organization, WebSite, FAQPage, SoftwareApplication, Article, BreadcrumbList, TechArticle), clean URLs, HTTPS + HSTS, security headers, CORS limited to transcribeai.site, no secrets in the front-end, contact anti-spam (honeypot, timing, 5/hour/IP, escaping), form validation (client and server), privacy policy, terms, cookie consent (analytics only after consent), self-hosted fonts, compressed responses, lazy PayPal, optimized social image, favicon + touch icons + manifest, custom 404, internal link check, skip link and main landmark, color contrast (axe: 0 violations), mobile (no overflow 320-430 px).

To do by the owner: submit the sitemap in Search Console, create GA4 and set GA_MEASUREMENT_ID, enable CAPTCHA and min password length in Supabase Auth, optional www -> apex redirect in Caddy, run PageSpeed Insights on the live URL, CNDP declaration (law 09-08), legal review of the policy and terms.

Added later: AI fact check (Pro): POST /api/v1/fact-check, optional web search via SERPER_API_KEY (otherwise labelled "model knowledge only"), 10 checks per hour per account. Fixed an RTL (Arabic) mobile overflow caused by off-screen hidden elements.
