# SPDX-License-Identifier: MIT
import json
import unittest
from copy import deepcopy
from pathlib import Path

import verify as v


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.data = Path("catalog.json").read_bytes()
        self.doc = json.loads(self.data)

    def test_catalog(self):
        self.assertEqual(len(v.validate(self.data)), len(v.EXPECTED))
        v.validate(self.data, self.data)
        with self.assertRaisesRegex(ValueError, "increase serial"):
            v.validate(self.data + b"\n", self.data)
        self.doc["serial"] += 1
        v.validate(json.dumps(self.doc).encode(), self.data)

    def test_reject_changes(self):
        for field, value in [("schema", True), ("serial", False), ("serial", 0), ("extra", 1),
                             ("expires", "2040"), ("rules", []), ("rules", self.doc["rules"] * 2)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                v.validate(json.dumps({**self.doc, field: value}).encode())
        with self.assertRaisesRegex(ValueError, "duplicate"):
            v.validate(b'{"schema":2,"schema":1}')
        with self.assertRaises(ValueError):
            v.validate(b" " * (128 * 1024) + self.data)
        for i in range(len(self.doc["rules"])):
            for key, value in [("evidence", "https://example.org/"), ("id", "example.app"),
                               ("kind", "command"), ("value", "another/project"), ("extra", "x"),
                               ("evidence", None)]:
                doc = deepcopy(self.doc)
                rule = doc["rules"][i]
                if value is None:
                    del rule[key]
                else:
                    rule[key] = value
                with self.subTest(row=i, field=key), self.assertRaises(ValueError):
                    v.validate(json.dumps(doc).encode())

    def test_network_policy(self):
        with self.assertRaisesRegex(ValueError, "unreviewed request"):
            v.fetch("https://example.org/")

    def test_appcast(self):
        bundle = "io.tailscale.ipn.macsys"
        feed = v.FEEDS[bundle][2] + "appcast.xml"
        links = {v.FEEDS[bundle][2] + "Tailscale.zip"}
        xml = b"""<rss xmlns:s="http://www.andymatuschak.org/xml-namespaces/sparkle">
            <channel><title>Tailscale</title><item><s:version>2</s:version>
            <enclosure url="Tailscale.zip"/></item></channel></rss>"""
        v.check_feed(bundle, feed, links, xml)
        for wrong in [xml.replace(b"Tailscale", b"Other", 1), xml.replace(b">2<", b"><"),
                      xml.replace(b"Tailscale.zip", b"https://example.org/Tailscale.zip")]:
            with self.assertRaises(ValueError):
                v.check_feed(bundle, feed, links, wrong)
        with self.assertRaises(ValueError):
            v.check_feed(bundle, feed, set(), xml)

    def test_release(self):
        url = "https://github.com/VOICEVOX/voicevox"
        assets = [{"name": f"VOICEVOX.1.2-{cpu}.dmg"} for cpu in ("arm64", "x64")]
        release = dict(tag_name="1.2", draft=False, prerelease=False, assets=assets,
                       html_url=url + "/releases/tag/1.2")
        v.check_release({url}, release)
        for change in [dict(prerelease=True), dict(assets=assets[:1]), dict(html_url="https://example.org")]:
            with self.assertRaises(ValueError):
                v.check_release({url}, {**release, **change})
        with self.assertRaises(ValueError):
            v.check_release({url + "_engine"}, release)

    def test_successor(self):
        args = ("com.apple.iWork.Pages", "361309726", "Pages as new apps")
        row = dict(trackId=361309726, artistId=284417353, bundleId="com.apple.Pages")
        v.check_successor(*args, [row])
        for change in [dict(artistId=123), dict(trackId=456), dict(bundleId="com.apple.Numbers")]:
            with self.assertRaises(ValueError):
                v.check_successor(*args, [{**row, **change}])
        with self.assertRaises(ValueError):
            v.check_successor(*args[:2], "Pages update", [row])
