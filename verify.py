# SPDX-License-Identifier: MIT
"""Validate the public source map and corroborate it against publisher metadata."""
import argparse
import http.client
import json
import re
import time
import xml.etree.ElementTree as ET
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

# Review each binding separately from the remotely consumed JSON. Never let a
# catalog edit alone choose where the CI runner connects.
FEEDS = {
    "com.openai.codex": ("Codex", "https://learn.chatgpt.com/docs/app",
                         "https://persistent.oaistatic.com/codex-app-prod/"),
    "com.mitchellh.ghostty": ("Ghostty", "https://ghostty.org/download",
                              "https://release.files.ghostty.org/"),
    "io.tailscale.ipn.macsys": ("Tailscale", "https://pkgs.tailscale.com/stable/",
                                 "https://pkgs.tailscale.com/stable/"),
}
PROJECT = "VOICEVOX/voicevox"
SITE = "https://voicevox.hiroshiba.jp/"
RELEASE = f"https://api.github.com/repos/{PROJECT}/releases/latest"
APPLE = "https://support.apple.com/en-us/126151"
PRODUCTS = {"Keynote": "361285480", "Numbers": "361304891", "Pages": "361309726"}
LOOKUP = "https://itunes.apple.com/lookup?id=" + ",".join(PRODUCTS.values()) + "&country=us"
EXPECTED = {bundle: ("sparkle", directory + "appcast.xml", page)
            for bundle, (_, page, directory) in FEEDS.items()}
EXPECTED["jp.hiroshiba.voicevox"] = ("github", PROJECT, SITE)
EXPECTED.update({f"com.apple.iWork.{name}": ("successor", number, APPLE)
                 for name, number in PRODUCTS.items()})
ENDPOINTS = {SITE, RELEASE, APPLE, LOOKUP}
for _, page, directory in FEEDS.values():
    ENDPOINTS.update((page, directory + "appcast.xml"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def validate(data, previous=None):
    require(len(data) <= 128 * 1024, "catalog too large")
    doc = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    require(type(doc) is dict and doc.keys() == {"schema", "serial", "rules"}, "unexpected fields")
    require(type(doc["schema"]) is int and doc["schema"] == 2, "expected schema 2")
    serial = doc["serial"]
    require(type(serial) is int and 1 <= serial <= 2**31 - 1, "invalid serial")
    if previous is not None and previous != data:
        require(serial > json.loads(previous)["serial"], "increase serial when changing catalog.json")
    rules = doc["rules"]
    require(type(rules) is list and 1 <= len(rules) <= 512, "invalid rule count")
    seen = set()
    for rule in rules:
        require(type(rule) is dict and rule.keys() == {"id", "kind", "value", "evidence"}
                and all(type(v) is str and 0 < len(v) <= 1024 for v in rule.values()), "invalid rule")
        bundle = rule["id"]
        require(bundle.lower() not in seen, f"duplicate ID {bundle}")
        seen.add(bundle.lower())
        require(EXPECTED.get(bundle) == (rule["kind"], rule["value"], rule["evidence"]),
                f"{bundle}: update source or evidence does not match reviewed binding")
    require(len(seen) == len(EXPECTED), "missing reviewed rule")
    return rules


@lru_cache(maxsize=None)
def fetch(url):
    require(url in ENDPOINTS, "unreviewed request")
    parsed = urlsplit(url)
    path = parsed.path + ("?" + parsed.query if parsed.query else "")
    limit = 2 * 1024 * 1024
    for attempt in range(3):
        conn = http.client.HTTPSConnection(parsed.hostname, timeout=20)
        try:
            conn.request("GET", path, headers={"User-Agent": "Matoi-Catalog/2.0"})
            response = conn.getresponse()
            if response.status != 200:
                raise OSError(f"HTTP {response.status}")
            data = response.read(limit + 1)
            require(0 < len(data) <= limit, "empty or oversized response")
            return data
        except (OSError, http.client.HTTPException) as error:
            if attempt == 2:
                raise ValueError(f"could not verify {url}: {error}") from error
            time.sleep(2 ** attempt)
        finally:
            conn.close()


class Links(HTMLParser):
    def __init__(self, page, data):
        super().__init__()
        self.page = page
        self.urls = set()
        self.feed(data.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            self.urls.add(urljoin(self.page, href))


def check_feed(bundle, feed, links, data):
    title, _, directory = FEEDS[bundle]
    require(b"<!DOCTYPE" not in data.upper(), "unexpected XML doctype")
    channel = ET.fromstring(data).find("channel")
    require(channel is not None and channel.findtext("title") == title, "unexpected appcast title")
    namespace = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"
    files = set()
    for item in channel.findall("item"):
        if not (item.findtext(namespace + "version") or "").strip():
            continue
        for enclosure in item.findall("enclosure"):
            url = urljoin(feed, enclosure.get("url", ""))
            if url.startswith(directory) and url.endswith((".zip", ".dmg")):
                files.add(url)
    require(files, "no versioned enclosure on the expected host")
    if title == "Codex":
        require(directory + "Codex.dmg" in links, "official Mac download directory changed")
    else:
        require(files & links, "no release shared by the appcast and download page")


def check_release(links, release):
    repo = f"https://github.com/{PROJECT}"
    require(repo in links, "project is absent from the official site")
    tag = release["tag_name"]
    require(re.fullmatch(r"v?[0-9]{1,9}(?:\.[0-9]{1,9}){1,4}", tag)
            and release["html_url"] == repo + "/releases/tag/" + tag
            and release["draft"] is False and release["prerelease"] is False, "wrong release or channel")
    for cpu in ("arm64", "x64"):
        name = f"VOICEVOX.{tag.lstrip('v')}-{cpu}.dmg"
        require(any(a["name"] == name for a in release["assets"]), f"missing Mac image for {cpu}")


def check_successor(bundle, value, guidance, records):
    name = bundle.split(".")[-1]
    require(name in guidance and "as new apps" in guidance, "check the Apple migration guidance")
    matches = [r for r in records if r["trackId"] == int(value)]
    require(len(matches) == 1 and matches[0]["artistId"] == 284417353
            and matches[0]["bundleId"] == f"com.apple.{name}", "wrong App Store product or developer")


def check_sources(rules, get=fetch):
    for rule in rules:
        bundle, value, page = rule["id"], rule["value"], rule["evidence"]
        try:
            evidence = get(page)
            if rule["kind"] == "successor":
                check_successor(bundle, value, evidence.decode("utf-8"), json.loads(get(LOOKUP))["results"])
            else:
                links = Links(page, evidence).urls
                if rule["kind"] == "sparkle":
                    check_feed(bundle, value, links, get(value))
                else:
                    check_release(links, json.loads(get(RELEASE)))
        except (ValueError, KeyError, TypeError, ET.ParseError) as error:
            raise ValueError(f"{bundle} ({page}): {error}") from error
        print(f"Verified {bundle} against {page}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    entries = validate(Path("catalog.json").read_bytes(), args.previous.read_bytes() if args.previous else None)
    print(f"Validated {len(entries)} source bindings.")
    if args.live:
        check_sources(entries)
