# seo-spa — SPA SEO Diagnosis, Pre-rendering & Deployment

Claude Code skill for diagnosing and fixing SEO issues in Single Page Applications (React, Vue, Angular, Svelte) built with tools like Lovable, Bolt, v0.

## What This Skill Does

1. **Diagnose** (`/seo spa diagnose <url>`) — Detects SPA rendering issues by comparing raw HTML (what bots see) vs rendered content (what users see)
2. **Pre-render** (`/seo spa prerender <url>`) — Generates static HTML snapshots for small sites
3. **Deploy** (`/seo spa deploy`) — Sets up a self-hosted prerender server via Docker on xCloud

## The Problem

SPA sites render content via JavaScript. Search engine crawlers receive empty HTML (`<div id="root"></div>`) and can't index the content.

## The Solution

A prerender server (Docker container with headless Chrome) intercepts bot requests and serves them pre-rendered HTML. One container serves all sites on the server.

## Files

```
skills/seo-spa/
├── agents/
│   └── seo-spa.md              # Agent definition (install to ~/.claude/agents/)
├── scripts/
│   └── spa_diagnose.py          # Core diagnostic script
├── docker/
│   ├── prerender-compose.yml    # Docker Compose for prerender server
│   └── nginx-bot-proxy.conf    # Nginx config for bot detection
└── references/
    └── spa-prerender-guide.md   # Step-by-step deployment guide
```

## Installation

Copy agent to Claude Code agents directory:
```bash
cp skills/seo-spa/agents/seo-spa.md ~/.claude/agents/
```

Copy supporting files to SEO skill directory:
```bash
cp skills/seo-spa/scripts/spa_diagnose.py ~/.claude/skills/seo/scripts/
cp -r skills/seo-spa/docker/ ~/.claude/skills/seo/docker/
cp skills/seo-spa/references/spa-prerender-guide.md ~/.claude/skills/seo/references/
```

## Requirements

- Python 3 with `requests` library (for diagnosis)
- Chrome DevTools MCP (for browser rendering comparison)
- Docker support on server (for prerender deployment)
