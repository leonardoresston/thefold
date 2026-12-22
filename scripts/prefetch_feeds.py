"""Fetch configured RSS/Atom feeds and write a digest of the last 24 hours."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree as ET


ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
DC = "{http://purl.org/dc/elements/1.1/}"
MEDIA = "{http://search.yahoo.com/mrss/}"
RSS1 = "{http://purl.org/rss/1.0/}"
XML_BASE = "{http://www.w3.org/XML/1998/namespace}base"


class FeedTree(ET.TreeBuilder):
    def doctype(self, name, public_id, system_id):
        raise ValueError("feed contains a document type declaration")


def https_url(value, base=""):
    value = value.strip()
    if not value or value.startswith("#"):
        return None
    parts = urlsplit(urljoin(base, value))
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    return urlunsplit(parts._replace(scheme="https", fragment=""))


class FeedHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.images = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        tag = tag.rsplit(":", 1)[-1]
        if self.hidden:
            return
        if tag in ("script", "style"):
            self.hidden = tag
        if tag in ("p", "br", "li", "div"):
            self.text.append(" ")
        if tag == "img":
            attrs = dict(attrs)
            if attrs.get("src"):
                self.images.append((attrs["src"], attrs.get("alt") or ""))

    def handle_endtag(self, tag):
        tag = tag.rsplit(":", 1)[-1]
        if tag == self.hidden:
            self.hidden = None
        if tag in ("p", "li", "div"):
            self.text.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def html_field(field, *, atom=False):
    parsed = FeedHTML()
    if field is not None:
        if atom and field.get("type", "text") == "text":
            parsed.text.extend(field.itertext())
        elif len(field):
            parsed.feed("".join(ET.tostring(child, encoding="unicode") for child in field))
        else:
            parsed.feed(field.text or "")
        parsed.close()
    return " ".join("".join(parsed.text).split()), parsed.images


def publication_time(entry):
    for tag in ("pubDate", DC + "date", ATOM + "published", ATOM + "updated"):
        raw = entry.findtext(tag, "").strip()
        if not raw:
            continue
        try:
            try:
                stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                stamp = parsedate_to_datetime(raw)
            if stamp.tzinfo is not None:
                return stamp.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            continue
    return None


def parse_entry(entry, base, now):
    stamp = publication_time(entry)
    if stamp is None or not now - timedelta(hours=24) <= stamp <= now:
        return None
    atom = entry.tag == ATOM + "entry"
    prefix = ATOM if atom else RSS1 if entry.tag == RSS1 + "item" else ""
    base = urljoin(base, entry.get(XML_BASE, ""))
    for link in entry.findall(prefix + "link"):
        if link.get("rel", "alternate") == "alternate":
            url = https_url(link.get("href") or link.text or "", urljoin(base, link.get(XML_BASE, "")))
            if url:
                break
    else:
        return None

    title, _ = html_field(entry.find(prefix + "title"), atom=atom)
    if not title:
        return None
    images = {}

    def add_image(raw, credit="", alt="", image_base=base):
        if raw:
            image_url = https_url(raw, image_base)
            if image_url and image_url not in images:
                images[image_url] = {"url": image_url, "credit": credit, "alt": alt}

    credit = entry.findtext(".//" + MEDIA + "credit", "").strip()
    for media in entry.iter():
        if media.tag == MEDIA + "thumbnail" or (
            media.tag in (MEDIA + "content", "enclosure")
            and (media.get("medium") == "image" or media.get("type", "").startswith("image/"))
        ):
            add_image(media.get("url"), media.findtext(MEDIA + "credit") or credit,
                      image_base=urljoin(base, media.get(XML_BASE, "")))
        if media.tag == ATOM + "link" and media.get("rel") == "enclosure":
            if media.get("type", "").startswith("image/"):
                add_image(media.get("href"), credit, image_base=urljoin(base, media.get(XML_BASE, "")))

    fields = {}
    for key, tag in (
        ("description", ATOM + "summary" if atom else prefix + "description"),
        ("content", ATOM + "content" if atom else CONTENT + "encoded"),
    ):
        field = entry.find(tag)
        if field is None:
            continue
        value, embedded_images = html_field(field, atom=atom)
        if value:
            fields[key] = value
        for raw, alt in embedded_images:
            add_image(raw, credit, alt, urljoin(base, field.get(XML_BASE, "")))

    return {"title": title, "url": url, "published_at": stamp.isoformat(),
            **fields, "images": list(images.values())}


def parse_feed(payload, url, now):
    root = ET.fromstring(payload, parser=ET.XMLParser(target=FeedTree()))
    base = urljoin(url, root.get(XML_BASE, ""))
    if root.tag == ATOM + "feed":
        entries = root.findall(ATOM + "entry")
    elif root.tag == "rss" and (channel := root.find("channel")) is not None:
        base = urljoin(base, channel.get(XML_BASE, ""))
        entries = channel.findall("item")
    elif root.tag == "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}RDF":
        entries = root.findall(RSS1 + "item")
    else:
        raise ValueError("expected an RSS or Atom feed")
    items = []
    for entry in entries:
        item = parse_entry(entry, base, now)
        if item:
            items.append(item)
    return items


def fetch(feed, now):
    url = https_url(feed["url"])
    if not url:
        raise ValueError("invalid feed URL")
    result = subprocess.run(
        ["curl", "-q", "--fail", "--silent", "--show-error", "--location",
         "--proto", "=https", "--proto-redir", "=https", "--max-redirs", "5",
         "--connect-timeout", "8", "--max-time", "25", "--max-filesize", "8388608",
         "--write-out", "\n%{url_effective}", "--", url],
        capture_output=True, timeout=30, check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"curl exit {result.returncode}")
    payload, _, effective_url = result.stdout.rpartition(b"\n")
    return parse_feed(payload, effective_url.decode(), now)


def main(config_path, output_path):
    feeds = json.loads(Path(config_path).read_text(encoding="utf-8"))["feeds"]
    now = datetime.now(timezone.utc)
    items = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fetch, feed, now) for feed in feeds]
        for feed, future in zip(feeds, futures):
            name = feed["name"]
            try:
                fresh = future.result()
            except (OSError, ValueError, LookupError, ET.ParseError, subprocess.TimeoutExpired) as error:
                print(f"WARNING  {name}: {error}", file=sys.stderr)
                continue
            print(f"{name}: {len(fresh)} fresh items")
            items.extend({"source": name, "category": feed["category"], **item} for item in fresh)
    if not items:
        sys.exit("ERROR   No fresh news with a usable link in the configured feeds.")
    items.sort(key=lambda item: item["published_at"], reverse=True)
    digest = {"fetched_at": now.isoformat(), "window_hours": 24, "items": items}
    Path(output_path).write_text(json.dumps(digest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
