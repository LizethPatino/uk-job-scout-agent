"""RSS feeds, e.g. jobs.ac.uk (UK universities, QMUL included).

Feeds are published so that other tools can read them. Paste feed links into
config.example.yaml under rss.feeds (on jobs.ac.uk, the "RSS Feed" links on the
feeds pages: right-click → Copy link).
"""

import html
import re
import xml.etree.ElementTree as ET

import requests

HEADERS = {"User-Agent": "uk-job-scout-agent (personal job search)"}


def _clean(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_feed(xml_text: str, feed_url: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    jobs = []
    for item in root.iter("item"):
        title = _clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        description = _clean(item.findtext("description"))
        jobs.append({
            "id": f"rss:{link or title}",
            "source": "rss",
            "title": title,
            "company": _clean(item.findtext("author")) or _employer_from(description) or "See ad",
            "location": "",
            "salary_min": None,
            "salary_max": None,
            "description": description,
            "redirect_url": link,
            "created": "",  # RSS dates vary; feeds are already newest-first
            "matched_query": feed_url,
        })
    return jobs


def _employer_from(description: str) -> str:
    match = re.search(r"(University of [A-Z][\w ]+|[A-Z][\w ]+ University|Queen Mary[\w ,]*)", description)
    return match.group(1).strip() if match else ""


def _matches(job: dict, include_keywords: list[str], location_keywords: list[str]) -> bool:
    text = f"{job['title']} {job['description']}".lower()
    if include_keywords and not any(k.lower() in text for k in include_keywords):
        return False
    if location_keywords and not any(k.lower() in text for k in location_keywords):
        return False
    return True


def fetch_rss_jobs(feeds: list[str], include_keywords: list[str], location_keywords: list[str]) -> list[dict]:
    jobs = []
    for url in feeds:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            items = parse_feed(resp.text, url)
        except (requests.RequestException, ET.ParseError) as exc:
            print(f"[warn] RSS feed skipped ({url}): {exc}")
            continue
        kept = [j for j in items if _matches(j, include_keywords, location_keywords)]
        print(f"[rss] {len(items)} items, {len(kept)} match: {url}")
        jobs.extend(kept)
    return jobs
