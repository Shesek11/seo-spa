# SPA Pre-rendering Guide
# מדריך Pre-rendering לאתרי SPA

## הבעיה בשפה פשוטה

אתר SPA (כמו Lovable, Bolt, v0) בנוי כך שהתוכן נטען רק אחרי שהדפדפן מריץ JavaScript.
כשגוגל שולח את הבוט שלו לסרוק את האתר, הוא מקבל דף כמעט ריק - רק שלד HTML בלי תוכן.
זה כאילו מישהו נכנס לחנות והיא חשוכה - הסחורה שם, אבל לא רואים אותה.

Pre-rendering פותר את זה: כשבוט מגיע, השרת מזהה שזה בוט ומגיש לו גרסה מלאה של הדף,
כאילו מדליקים את האור בדיוק בשביל הבוט.

## איך זה עובד - סכמה

```
┌─────────────┐
│   Visitor    │
│ (Human/Bot)  │
└──────┬───────┘
       │
       ▼
┌─────────────┐     ┌─────────────────┐
│   Nginx     │────▶│  Is it a bot?   │
│  (Server)   │     └────────┬────────┘
└─────────────┘              │
                    ┌────────┴────────┐
                    │                 │
                   YES               NO
                    │                 │
                    ▼                 ▼
          ┌─────────────┐   ┌─────────────┐
          │  Prerender   │   │  Normal SPA  │
          │  Server      │   │  (React/Vue) │
          │  (Docker)    │   │              │
          └──────┬───────┘   └──────────────┘
                 │
                 ▼
          ┌─────────────┐
          │  Opens page  │
          │  in Chrome   │
          │  Waits for   │
          │  JS to load  │
          │  Returns     │
          │  full HTML   │
          └─────────────┘
```

## Option A: Deploy on xCloud with Docker

### Prerequisites
- xCloud account with Docker support enabled
- At least one SPA site hosted on the same server

### Step 1: Create Docker Site in xCloud

1. Go to https://app.xcloud.host
2. Click "Add New Site" on your server
3. Select "Custom Docker" as the site type
4. In the Docker Compose field, paste the content from `docker/prerender-compose.yml`
5. When asked for exposed port, select **3000**
6. Click Deploy

### Step 2: Wait for Deployment

The prerender server takes 1-2 minutes to start because it downloads Chromium.
You can verify it's running by visiting: `http://<your-server-ip>:3000`

### Step 3: Add Nginx Config to Your SPA Site(s)

For EACH SPA site that needs pre-rendering:

1. Go to the site's settings in xCloud
2. Find the Nginx configuration section
3. Add the content from `docker/nginx-bot-proxy.conf` inside the `server {}` block
4. Save and reload Nginx

**Important:** Adjust the `proxy_pass` URL based on your setup:
- Same server with Docker networking: `http://prerender-server:3000`
- Same server with host networking: `http://127.0.0.1:3000`

### Step 4: Verify It Works

Test with curl using a Googlebot User-Agent:

```bash
curl -A "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)" \
  https://your-site.com/
```

You should see full HTML content instead of an empty SPA shell.

Compare with a normal request:
```bash
curl https://your-site.com/
```

This should show the normal SPA shell (less content in raw HTML).

### Step 5: Test Inner Pages

```bash
# Test a specific inner page
curl -A "Googlebot" https://your-site.com/about
curl -A "Googlebot" https://your-site.com/pricing
curl -A "Googlebot" https://your-site.com/contact
```

Each should return full HTML with proper title, meta description, H1, and content.

---

## Option B: Local Batch Pre-render (For Small Sites)

If your site has fewer than 30 pages and content doesn't change frequently:

### Step 1: List All URLs

Get URLs from your sitemap or create a list:
```
https://your-site.com/
https://your-site.com/about
https://your-site.com/pricing
https://your-site.com/features
https://your-site.com/contact
```

### Step 2: Run Batch Pre-render

Use the `/seo spa prerender` command with your sitemap URL or URL list.
This will use chrome-devtools to render each page and save the HTML.

### Step 3: Upload Pre-rendered Files

Upload the generated HTML files to your server.
Configure Nginx to serve these static files to bots instead of the SPA.

### Step 4: Re-run When Content Changes

Every time you update your site content, re-run the batch pre-render
to generate fresh HTML snapshots.

---

## Managing Multiple Sites

### Adding a Site to Pre-rendering
1. Open the site's Nginx config in xCloud
2. Paste the bot-detection snippet from `docker/nginx-bot-proxy.conf`
3. Save and reload Nginx
4. Test with: `curl -A "Googlebot" https://new-site.com/`

### Removing a Site from Pre-rendering
1. Open the site's Nginx config
2. Delete the bot-detection snippet
3. Save and reload Nginx

### One Prerender Server, Multiple Sites
The prerender Docker container serves ALL sites. It doesn't need to be configured
per-site. It simply receives a URL, renders it, and returns HTML.
The per-site decision happens in Nginx.

---

## Troubleshooting

### Bot still sees empty HTML
- Check Nginx config is inside the correct `server {}` block
- Verify prerender container is running: `docker ps | grep prerender`
- Test prerender directly: `curl http://127.0.0.1:3000/render?url=https://your-site.com/`

### Prerender returns error/timeout
- Check container logs: `docker logs prerender-server`
- Ensure the container has enough memory (1GB minimum recommended)
- Check if the site is accessible from the server itself

### Content is stale/old
- Clear the cache by restarting the container: `docker restart prerender-server`
- Or reduce CACHE_TTL in docker-compose.yml

### Slow first load for bot
- First visit for each URL takes 3-5 seconds (Chrome needs to render)
- Subsequent visits are served from cache (instant)
- Consider warming the cache by pre-fetching important URLs

### Cache Warming Script
```bash
#!/bin/bash
# Warm the prerender cache for important pages
PRERENDER_URL="http://127.0.0.1:3000/render?url="
SITE="https://your-site.com"

URLS=(
  "/"
  "/about"
  "/pricing"
  "/features"
  "/contact"
)

for path in "${URLS[@]}"; do
  echo "Warming: ${SITE}${path}"
  curl -s -o /dev/null "${PRERENDER_URL}${SITE}${path}"
done

echo "Cache warming complete."
```

---

## Cost Comparison

| Solution | Monthly Cost | Setup Effort | Best For |
|----------|-------------|-------------|----------|
| prerender.io | $90+ | Low | Large sites, no DevOps knowledge |
| Self-hosted Docker (this guide) | $0 (uses existing server) | Medium | Anyone with xCloud/VPS |
| Local batch pre-render | $0 | Low | Sites <30 pages, rare content changes |
| ostr.io | $49+ | Low | Mid-size sites |
