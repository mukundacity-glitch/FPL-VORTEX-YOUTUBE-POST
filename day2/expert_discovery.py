"""Discover public uploads and episodes for review; never infer an expert call."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from day2.expert_shortlist import https, rows, write_json

COLUMNS = ("source_id", "kind", "locator")
API = "https://www.googleapis.com/youtube/v3/"
YOUTUBE_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="
ATOM = "{http://www.w3.org/2005/Atom}"


def metadata_xml(content):
    if re.search(rb"<!\s*(doctype|entity)", content, re.I):
        raise ValueError("Unsupported XML declarations")
    return ET.fromstring(content)


def fetch_public(url):
    # Operator-curated endpoints only. Metadata only, no media downloads.
    for attempt in range(2):
        try:
            with urlopen(Request(url, headers={"User-Agent": "VortexDay2Editorial/1"}), timeout=12) as response:
                raw = response.read(10_000_001)
            if len(raw) > 10_000_000:
                raise ValueError("Public metadata response too large")
            return raw
        except HTTPError as exc:
            if attempt or exc.code < 500:
                raise
        except (URLError, TimeoutError):
            if attempt:
                raise
    raise RuntimeError("Unreachable discovery retry state")


def discover(path, *, api_key="", limit=5, fetch=fetch_public):
    if not 1 <= limit <= 25:
        raise ValueError("Discovery limit must be 1–25 per source")
    links, failures = {}, {}
    configured = list(rows(path, COLUMNS))
    if len(configured) > 250:
        raise ValueError("Batch at most 250 sources per run")
    seen = set()

    def api(endpoint, **params):
        return json.loads(fetch(API + endpoint + "?" + urlencode(dict(params, key=api_key))))["items"]

    for line, row in configured:
        source, kind, locator = (row[k] for k in COLUMNS)
        if not source or source in seen:
            raise ValueError(f"Duplicate or missing source ID on line {line}")
        seen.add(source)
        try:
            if kind == "youtube":
                if not re.fullmatch(r"UC[\w-]{22}", locator, re.ASCII):
                    raise ValueError("Use the canonical YouTube channel ID")
                if api_key:
                    playlist = api("channels", part="contentDetails", id=locator)[0][
                        "contentDetails"]["relatedPlaylists"]["uploads"]
                    items = api("playlistItems", part="snippet", playlistId=playlist, maxResults=limit)
                    entries = [(f"https://www.youtube.com/watch?v={i['snippet']['resourceId']['videoId']}",
                                i["snippet"]["title"], i["snippet"].get("publishedAt")) for i in items]
                else:
                    root = metadata_xml(fetch(YOUTUBE_FEED + locator))
                    entries = [(next((link.get("href") for link in item.findall(ATOM+"link")
                                      if link.get("rel") == "alternate"), None),
                                item.findtext(ATOM+"title"), item.findtext(ATOM+"published"))
                               for item in root.findall(ATOM+"entry")[:limit]]
            elif kind == "rss":
                parsed = https(locator)
                if parsed.query or parsed.fragment:
                    raise ValueError("Use a public RSS URL without access tokens")
                root = metadata_xml(fetch(locator))
                entries = []
                for item in root.findall("./channel/item")[:limit]:
                    link = item.findtext("link")
                    enclosure = item.find("enclosure")
                    if not link and enclosure is not None and enclosure.get("type", "").startswith("audio/"):
                        link = enclosure.get("url")  # link for reviewer only; never fetched here
                    entries.append((link, item.findtext("title"), item.findtext("pubDate")))
            else:
                raise ValueError("Unsupported discovery source")
            for url, title, published in entries:
                if url and urlsplit(url).scheme == "https":
                    links.setdefault(url, {"source_id": source, "url": url,
                                          "title": title, "published_at": published,
                                          "review_status": "to_review"})
        except (OSError, ValueError, KeyError, IndexError, ET.ParseError) as exc:
            # Never persist exception text that could carry credentials or query URLs.
            failures[source] = type(exc).__name__
    return {"items": sorted(links.values(), key=lambda r: (r["source_id"], r["url"])),
            "sources_checked": len(seen), "failures": failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--limit", default=5, type=int)
    args = parser.parse_args()
    result = discover(args.sources, api_key=os.environ.get("YOUTUBE_DATA_API_KEY", ""), limit=args.limit)
    write_json(args.out, result)
    print(f"{len(result['items'])} items to review; {len(result['failures'])} sources not read.")


if __name__ == "__main__":
    main()
