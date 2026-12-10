"""Harvest the five archive collections from the Met's CONTENTdm through OAI-PMH (Dublin Core).

CONTENTdm's search API sits behind a Cloudflare check; OAI-PMH and IIIF are open. Each record keeps its title,
description, subjects, places (coverage), dates, people (creator, contributor), format and identifiers. A page of a
compound object (a letter's second leaf, a scan without description) is dropped: its parent record carries the
description. Photographs get a IIIF thumbnail address for image comparison.
"""
from __future__ import annotations

import re
import sys
import time
import xml.etree.ElementTree as ET

import requests

from .config import CDM, COLLECTIONS

NS = {"o": "http://www.openarchives.org/OAI/2.0/"}
DC = "{http://purl.org/dc/elements/1.1/}"
S = requests.Session()
S.headers["User-Agent"] = "met_cross-collection_discovery_archeology (https://github.com/giuliataurino/met_cross-collection_discovery_archeology)"
PICTURE = re.compile(r"photograph|image|negative|lantern slide|glass plate|print|drawing|sketch|plan|map", re.I)
FIELDS = ("title", "alternative", "description", "subject", "coverage", "date", "creator", "contributor", "type",
          "format", "identifier", "relation", "source", "publisher")


def get(params: dict, tries: int = 5):
    for k in range(tries):
        try:
            r = S.get(CDM + "/oai/oai.php", params=params, timeout=120)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return ET.fromstring(r.content)
        except (requests.RequestException, ET.ParseError) as e:
            if k == tries - 1:
                raise
            print(f"    retry {k + 1}: {e}", file=sys.stderr, flush=True)
            time.sleep(3 * 2 ** k)


def clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", s.replace("‪", "").replace("‬", "")).strip()


def dublin_core(rec) -> dict[str, list[str]]:
    vals: dict[str, list[str]] = {}
    md = rec.find("o:metadata", NS)
    if md is None:
        return vals
    for e in md.iter():
        if e.tag.startswith(DC) and e.text and clean(e.text):
            vals.setdefault(e.tag[len(DC):], []).append(clean(e.text))
    return vals


def years(*texts: str) -> list[int]:
    ys = set()
    for t in texts:
        t = re.sub(r"\b(1[89]\d\d)-\d\d-\d\d\b", r"\1", t or "")  # ISO dates: the year only
        for m in re.finditer(r"\b(1[89]\d\d)(?:\s*[-–]\s*(\d{2,4}))?\b(?!-)", t):
            a = int(m.group(1))
            b = m.group(2)
            b = int(b) if b and len(b) == 4 else (a // 100 * 100 + int(b) if b else a)
            if a <= b <= a + 40:
                ys.update(range(a, b + 1))
    return sorted(ys)


def record(key: str, alias: str, ptr: str, v: dict[str, list[str]]) -> dict:
    j = lambda k, sep="; ": sep.join(dict.fromkeys(v.get(k, [])))
    title = j("title") or "(untitled)"
    # the record's own description; publications that cite it (relation, source) are kept apart as references
    text = ". ".join(x for x in (title, j("alternative"), j("description"), j("subject"), j("coverage"), j("creator"),
                                 j("contributor")) if x)
    refs = "; ".join(x for x in (j("relation"), j("source")) if x and not re.fullmatch(r"(Manuscripts; )?[\w .'-]+ Papers|Manuscripts", x))
    r = {"id": f"{alias}/{ptr}", "archive": key, "title": title, "description": j("description"),
         "subjects": v.get("subject", []), "places": v.get("coverage", []), "date": j("date"),
         "years": years(j("date"), title),
         "people": list(dict.fromkeys(v.get("creator", []) + v.get("contributor", []) + ([COLLECTIONS[key]["person"]] if COLLECTIONS.get(key, {}).get("person") else []))),
         "format": j("format") or j("type"), "identifiers": v.get("identifier", []), "text": text[:4000], "refs": refs[:1500],
         "url": f"{CDM}/digital/collection/{alias}/id/{ptr}"}
    if PICTURE.search(r["format"] + " " + j("alternative")):
        r["image"] = f"{CDM}/iiif/2/{alias}:{ptr}/full/400,/0/default.jpg"
    return r


def harvest(key: str, limit: int = 0) -> list[dict]:
    c = COLLECTIONS[key]
    who = re.compile(c["creator"], re.I) if c.get("creator") else None
    params = {"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": c["alias"]}
    out, seen, pages, dropped = [], 0, 0, 0
    while params:
        root = get(params)
        pages += 1
        for rec in root.iterfind(".//o:record", NS):
            seen += 1
            h = rec.find("o:header", NS)
            if h.get("status") == "deleted":
                continue
            m = re.search(r":([^:/]+)/(\d+)$", h.findtext("o:identifier", "", NS))
            v = dublin_core(rec)
            if not m or not v:
                continue
            if who and not any(who.search(p) for p in v.get("creator", []) + v.get("contributor", []) + v.get("subject", [])):
                continue
            title = (v.get("title") or [""])[0]
            if not v.get("description") and not v.get("subject") and re.search(r"(?:page|leaf|p\.)\s*\d+$|_\d{3}$|\b(recto|verso)$", title, re.I):
                dropped += 1
                continue
            out.append(record(key, m.group(1), m.group(2), v))
            if limit and len(out) >= limit:
                return out
        tok = root.findtext(".//o:resumptionToken", "", NS)
        params = {"verb": "ListRecords", "resumptionToken": tok} if tok else None
        if pages % 10 == 0:
            print(f"    {key}: {pages} pages, {seen} read, {len(out)} kept", flush=True)
    print(f"  {key} ({c['alias']}): {seen} read, {len(out)} kept, {dropped} pages of compound objects dropped", flush=True)
    return out
