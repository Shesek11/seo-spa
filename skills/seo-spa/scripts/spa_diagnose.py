#!/usr/bin/env python3
"""
SPA SEO Diagnostic Script

Fetches a page's raw HTML (without JavaScript execution) and analyzes
whether the site is a Single Page Application with SEO rendering issues.

Usage:
    python spa_diagnose.py https://example.com
    python spa_diagnose.py https://example.com --bot-ua
    python spa_diagnose.py https://example.com --output report.json
"""

import argparse
import ipaddress
import json
import re
import socket
import sys
from typing import Optional
from urllib.parse import urlparse

try:
    import requests
except ImportError:
    print("Error: requests library required. Install with: pip install requests")
    sys.exit(1)

# User-Agent strings
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
GOOGLEBOT_UA = (
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
)

# SPA framework detection patterns
SPA_MARKERS = {
    "react": [
        r'<div\s+id=["\']root["\']',
        r'<div\s+id=["\']__next["\']',
        r"__REACT_DEVTOOLS_GLOBAL_HOOK__",
        r"_reactRootContainer",
    ],
    "vue": [
        r'<div\s+id=["\']app["\']',
        r"__vue__",
        r"data-v-[a-f0-9]+",
    ],
    "angular": [
        r"<app-root",
        r"ng-version=",
        r"ng-app=",
    ],
    "svelte": [
        r"__svelte",
        r'class="svelte-',
    ],
}

# Build tool detection patterns
BUILD_TOOL_MARKERS = {
    "vite": [r"/@vite/", r"/assets/index-[a-zA-Z0-9]+\.js"],
    "webpack": [r"webpackJsonp", r"/static/js/main\.", r"__webpack_require__"],
    "next": [r"/_next/static/", r"__NEXT_DATA__"],
    "nuxt": [r"/_nuxt/", r"__NUXT__"],
}


def fetch_raw_html(url: str, user_agent: str = BROWSER_UA, timeout: int = 30) -> dict:
    """Fetch raw HTML without JavaScript execution."""
    parsed = urlparse(url)
    if not parsed.scheme:
        url = f"https://{url}"
        parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return {"error": f"Invalid URL scheme: {parsed.scheme}"}

    # SSRF prevention
    try:
        resolved_ip = socket.gethostbyname(parsed.hostname)
        ip = ipaddress.ip_address(resolved_ip)
        if ip.is_private or ip.is_loopback or ip.is_reserved:
            return {"error": f"Blocked: URL resolves to private/internal IP ({resolved_ip})"}
    except (socket.gaierror, ValueError):
        pass

    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
            },
            timeout=timeout,
            allow_redirects=True,
        )
        return {
            "url": response.url,
            "status_code": response.status_code,
            "html": response.text,
            "headers": dict(response.headers),
            "error": None,
        }
    except requests.exceptions.RequestException as e:
        return {"error": str(e)}


def analyze_spa_signals(html: str) -> dict:
    """Analyze HTML for SPA framework signals."""
    results = {
        "is_spa": False,
        "framework": None,
        "build_tool": None,
        "spa_markers_found": [],
        "content_analysis": {},
        "meta_analysis": {},
        "heading_analysis": {},
        "prerender_signals": {},
    }

    # Detect SPA framework
    for framework, patterns in SPA_MARKERS.items():
        for pattern in patterns:
            if re.search(pattern, html, re.IGNORECASE):
                results["framework"] = framework
                results["spa_markers_found"].append(f"{framework}: {pattern}")
                results["is_spa"] = True

    # Detect build tool
    for tool, patterns in BUILD_TOOL_MARKERS.items():
        for pattern in patterns:
            if re.search(pattern, html, re.IGNORECASE):
                results["build_tool"] = tool

    # Analyze body content
    body_match = re.search(r"<body[^>]*>(.*?)</body>", html, re.DOTALL | re.IGNORECASE)
    if body_match:
        body_content = body_match.group(1)
        # Strip scripts and styles
        clean_body = re.sub(r"<script[^>]*>.*?</script>", "", body_content, flags=re.DOTALL | re.IGNORECASE)
        clean_body = re.sub(r"<style[^>]*>.*?</style>", "", clean_body, flags=re.DOTALL | re.IGNORECASE)
        clean_body = re.sub(r"<[^>]+>", " ", clean_body)
        clean_body = re.sub(r"\s+", " ", clean_body).strip()

        text_length = len(clean_body)
        word_count = len(clean_body.split()) if clean_body else 0

        results["content_analysis"] = {
            "body_text_length": text_length,
            "word_count": word_count,
            "has_meaningful_content": word_count > 50,
            "content_preview": clean_body[:300] if clean_body else "(empty)",
        }

        # Check for empty SPA shell
        if word_count < 10 and results["is_spa"]:
            results["content_analysis"]["verdict"] = "EMPTY_SPA_SHELL"
        elif word_count < 50 and results["is_spa"]:
            results["content_analysis"]["verdict"] = "MINIMAL_CONTENT"
        elif results["is_spa"]:
            results["content_analysis"]["verdict"] = "HAS_CONTENT_SSR_OR_PRERENDER"
        else:
            results["content_analysis"]["verdict"] = "STANDARD_HTML"

    # Analyze meta tags
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    desc_match = re.search(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']*)["\']', html, re.IGNORECASE)
    if not desc_match:
        desc_match = re.search(r'<meta\s+content=["\']([^"\']*?)["\']\s+name=["\']description["\']', html, re.IGNORECASE)

    results["meta_analysis"] = {
        "has_title": bool(title_match),
        "title": title_match.group(1).strip() if title_match else None,
        "title_is_generic": bool(title_match and title_match.group(1).strip() in [
            "React App", "Vite App", "Vue App", "Angular App", "Vite + React",
            "Vite + React + TS", "Vite + Vue", "Vite + Svelte",
        ]),
        "has_description": bool(desc_match),
        "description": desc_match.group(1).strip() if desc_match else None,
    }

    # Analyze headings
    h1_matches = re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.IGNORECASE | re.DOTALL)
    h2_matches = re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.IGNORECASE | re.DOTALL)

    results["heading_analysis"] = {
        "h1_count": len(h1_matches),
        "h1_texts": [re.sub(r"<[^>]+>", "", h).strip() for h in h1_matches[:5]],
        "h2_count": len(h2_matches),
        "has_heading_hierarchy": len(h1_matches) > 0 and len(h2_matches) > 0,
    }

    # Check pre-rendering signals
    results["prerender_signals"] = {
        "has_noscript": bool(re.search(r"<noscript", html, re.IGNORECASE)),
        "has_prerender_meta": bool(re.search(r'name=["\']prerender-status-code["\']', html, re.IGNORECASE)),
        "has_ssr_data": bool(re.search(r"__NEXT_DATA__|__NUXT__|__SSR_DATA__", html)),
        "has_prerender_header_hint": bool(re.search(r"prerender|prerendered", html, re.IGNORECASE)),
    }

    return results


def compare_bot_vs_browser(url: str, timeout: int = 30) -> dict:
    """Compare what a browser UA sees vs what Googlebot sees."""
    browser_result = fetch_raw_html(url, user_agent=BROWSER_UA, timeout=timeout)
    bot_result = fetch_raw_html(url, user_agent=GOOGLEBOT_UA, timeout=timeout)

    comparison = {
        "browser_ua": {},
        "googlebot_ua": {},
        "differences": {},
    }

    if browser_result.get("error"):
        comparison["browser_ua"]["error"] = browser_result["error"]
        return comparison
    if bot_result.get("error"):
        comparison["googlebot_ua"]["error"] = bot_result["error"]
        return comparison

    # Check if prerender is serving different content to bots
    browser_html = browser_result["html"]
    bot_html = bot_result["html"]

    browser_analysis = analyze_spa_signals(browser_html)
    bot_analysis = analyze_spa_signals(bot_html)

    comparison["browser_ua"] = {
        "status_code": browser_result["status_code"],
        "content_length": len(browser_html),
        "word_count": browser_analysis["content_analysis"].get("word_count", 0),
        "has_meaningful_content": browser_analysis["content_analysis"].get("has_meaningful_content", False),
    }

    comparison["googlebot_ua"] = {
        "status_code": bot_result["status_code"],
        "content_length": len(bot_html),
        "word_count": bot_analysis["content_analysis"].get("word_count", 0),
        "has_meaningful_content": bot_analysis["content_analysis"].get("has_meaningful_content", False),
        "has_prerender_header": "x-prerender" in {k.lower(): v for k, v in bot_result["headers"].items()},
    }

    # Analyze differences
    content_ratio = 0
    if comparison["browser_ua"]["word_count"] > 0:
        content_ratio = comparison["googlebot_ua"]["word_count"] / comparison["browser_ua"]["word_count"]

    comparison["differences"] = {
        "html_length_diff": abs(len(bot_html) - len(browser_html)),
        "bot_has_more_content": len(bot_html) > len(browser_html) * 1.5,
        "content_ratio": round(content_ratio, 2),
        "prerender_detected": comparison["googlebot_ua"]["has_prerender_header"]
            or comparison["differences"].get("bot_has_more_content", False)
            if "bot_has_more_content" in comparison.get("differences", {})
            else len(bot_html) > len(browser_html) * 1.5,
    }

    # Recalculate prerender_detected properly
    comparison["differences"]["prerender_detected"] = (
        comparison["googlebot_ua"]["has_prerender_header"]
        or len(bot_html) > len(browser_html) * 1.5
    )

    return comparison


def generate_report(url: str, analysis: dict, comparison: dict = None) -> dict:
    """Generate a structured diagnostic report."""
    report = {
        "url": url,
        "verdict": "UNKNOWN",
        "severity": "info",
        "findings": [],
        "recommendations": [],
        "details": analysis,
    }

    # Determine verdict
    if not analysis["is_spa"]:
        report["verdict"] = "NOT_SPA"
        report["severity"] = "ok"
        report["findings"].append("This site does not appear to be a Single Page Application.")
        return report

    content_verdict = analysis["content_analysis"].get("verdict", "UNKNOWN")

    if content_verdict == "EMPTY_SPA_SHELL":
        report["verdict"] = "SPA_NO_PRERENDER"
        report["severity"] = "critical"
        report["findings"].extend([
            f"Site is a {analysis['framework'].upper()} SPA with virtually no content in raw HTML.",
            f"Search engines will see an empty page with only {analysis['content_analysis']['word_count']} words.",
            "No pre-rendering detected.",
        ])
        report["recommendations"].extend([
            "Set up a pre-rendering server (Docker + prerender) to serve full HTML to bots.",
            "Ensure all meta tags (title, description) are injected per-page.",
            "Add an H1 heading to each page.",
        ])
    elif content_verdict == "MINIMAL_CONTENT":
        report["verdict"] = "SPA_PARTIAL_CONTENT"
        report["severity"] = "high"
        report["findings"].extend([
            f"Site is a {analysis['framework'].upper()} SPA with minimal content in raw HTML.",
            f"Only {analysis['content_analysis']['word_count']} words visible without JavaScript.",
        ])
        report["recommendations"].extend([
            "Consider pre-rendering to ensure all content is available to crawlers.",
            "Check if critical content (pricing, features, CTAs) is visible without JS.",
        ])
    elif content_verdict == "HAS_CONTENT_SSR_OR_PRERENDER":
        report["verdict"] = "SPA_WITH_SSR_OR_PRERENDER"
        report["severity"] = "ok"
        report["findings"].extend([
            f"Site is a {analysis['framework'].upper()} SPA but has content in raw HTML.",
            "This suggests SSR, SSG, or pre-rendering is active.",
        ])

    # Meta tag findings
    meta = analysis["meta_analysis"]
    if meta["title_is_generic"]:
        report["findings"].append(f"Title tag is generic: '{meta['title']}'. This hurts SEO.")
        report["recommendations"].append("Set unique, descriptive title tags per page via CMS.")
        if report["severity"] == "ok":
            report["severity"] = "medium"

    if not meta["has_description"]:
        report["findings"].append("No meta description found in raw HTML.")
        report["recommendations"].append("Add meta descriptions per page. Ensure they're in the initial HTML, not injected by JS.")

    # Heading findings
    headings = analysis["heading_analysis"]
    if headings["h1_count"] == 0:
        report["findings"].append("No H1 heading found in raw HTML.")
        report["recommendations"].append("Add an H1 heading that appears in the initial HTML render.")

    # Pre-render comparison findings
    if comparison:
        report["bot_vs_browser"] = comparison
        if comparison.get("differences", {}).get("prerender_detected"):
            report["findings"].append("Pre-rendering detected: Googlebot receives different (fuller) content.")
        elif analysis["is_spa"] and content_verdict == "EMPTY_SPA_SHELL":
            report["findings"].append("No pre-rendering detected: Googlebot sees the same empty shell as raw HTML.")

    return report


def main():
    parser = argparse.ArgumentParser(description="SPA SEO Diagnostic Tool")
    parser.add_argument("url", help="URL to diagnose")
    parser.add_argument("--bot-ua", action="store_true", help="Also test with Googlebot User-Agent")
    parser.add_argument("--output", "-o", help="Output file path for JSON report")
    parser.add_argument("--timeout", "-t", type=int, default=30, help="Request timeout in seconds")

    args = parser.parse_args()

    print(f"Diagnosing: {args.url}", file=sys.stderr)
    print("=" * 60, file=sys.stderr)

    # Fetch and analyze
    result = fetch_raw_html(args.url, timeout=args.timeout)
    if result.get("error"):
        print(f"Error fetching URL: {result['error']}", file=sys.stderr)
        sys.exit(1)

    analysis = analyze_spa_signals(result["html"])

    # Optional bot comparison
    comparison = None
    if args.bot_ua:
        print("Comparing browser vs Googlebot responses...", file=sys.stderr)
        comparison = compare_bot_vs_browser(args.url, timeout=args.timeout)

    # Generate report
    report = generate_report(args.url, analysis, comparison)

    # Output
    report_json = json.dumps(report, indent=2, ensure_ascii=False)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report_json)
        print(f"Report saved to {args.output}", file=sys.stderr)
    else:
        print(report_json)

    # Summary to stderr
    print(f"\nVerdict: {report['verdict']}", file=sys.stderr)
    print(f"Severity: {report['severity']}", file=sys.stderr)
    print(f"Framework: {analysis.get('framework', 'N/A')}", file=sys.stderr)
    print(f"Build Tool: {analysis.get('build_tool', 'N/A')}", file=sys.stderr)
    print(f"Words in raw HTML: {analysis['content_analysis'].get('word_count', 0)}", file=sys.stderr)
    if report["findings"]:
        print("\nFindings:", file=sys.stderr)
        for f in report["findings"]:
            print(f"  - {f}", file=sys.stderr)
    if report["recommendations"]:
        print("\nRecommendations:", file=sys.stderr)
        for r in report["recommendations"]:
            print(f"  - {r}", file=sys.stderr)


if __name__ == "__main__":
    main()
