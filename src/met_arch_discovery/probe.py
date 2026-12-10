"""Probe the five archive collections on the Met's CONTENTdm (libmma.contentdm.oclc.org) and print what OAI-PMH and
IIIF return: how many records each set holds, a few records in full, and one IIIF manifest's metadata.
CONTENTdm's search API sits behind a Cloudflare check; OAI-PMH and IIIF are open (as for the Brummer records).

    python -m met_arch_discovery.probe
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections import Counter

import requests

CDM = "https://libmma.contentdm.oclc.org"
NS = {"o": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
SETS = {"p16028coll10": "Kharga Oasis excavations", "p16028coll11": "Ernst Herzfeld Papers",
        "p16028coll22": "Arthur Weigall Papers", "p16028coll24": "Howard Carter Papers", "p15324coll13": "Manuscripts (D. Cady Eaton)"}
S = requests.Session()
S.headers["User-Agent"] = "met_cross-collection_discovery_archeology (https://github.com/giuliataurino/met_cross-collection_discovery_archeology)"


def page(params):
    r = S.get(CDM + "/oai/oai.php", params=params, timeout=120)
    return ET.fromstring(r.content)


def dc(rec) -> dict:
    md = rec.find(".//o:metadata", NS)
    vals = {}
    for e in (md if md is not None else []):
        if e.text and e.text.strip():
            vals.setdefault(e.tag.split("}")[1], []).append(e.text.strip())
    return vals


def manifest(alias, ptr):
    for url in (f"{CDM}/iiif/2/{alias}:{ptr}/manifest.json", f"{CDM}/iiif/{alias}:{ptr}/manifest.json"):
        r = S.get(url, timeout=60)
        print(f"  IIIF {url}: HTTP {r.status_code}")
        if r.ok:
            j = r.json()
            for m in (j.get("metadata") or [])[:40]:
                print(f"    {json.dumps(m.get('label'))[:60]}: {json.dumps(m.get('value'))[:300]}")
            seq = j.get("sequences") or []
            canv = (seq[0].get("canvases") if seq else j.get("items")) or []
            print(f"    canvases: {len(canv)}; first: {json.dumps(canv[0])[:300] if canv else ''}")
            return


for alias, name in SETS.items():
    print(f"\n===== {alias} {name}", flush=True)
    params, n, deleted, shown, kinds, creators, eaton, pages = {"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": alias}, 0, 0, 0, Counter(), Counter(), [], 0
    maxpages = 400 if alias == "p15324coll13" else 60
    while params and pages < maxpages:
        try:
            root = page(params)
        except Exception as e:  # noqa: BLE001
            print("  FAILED", repr(e)); break
        pages += 1
        for rec in root.iterfind(".//o:record", NS):
            n += 1
            if rec.find("o:header", NS).get("status") == "deleted":
                deleted += 1; continue
            v = dc(rec)
            kinds[(v.get("type") or ["?"])[0][:40]] += 1
            for c in v.get("creator", []):
                creators[c[:70]] += 1
            ident = rec.findtext("o:header/o:identifier", "", NS)
            if alias == "p15324coll13" and any("Eaton" in c for c in v.get("creator", [])):
                eaton.append((ident, v))
            if shown < 4 and (alias != "p15324coll13") and (v.get("description") or v.get("subject")):
                shown += 1
                print("  ---", ident)
                for k, x in v.items():
                    print(f"    {k}: {' | '.join(x)[:500]}")
        tok = root.findtext(".//o:resumptionToken", "", NS)
        params = {"verb": "ListRecords", "resumptionToken": tok} if tok else None
    print(f"  records read: {n} ({deleted} deleted) in {pages} pages{' (stopped early)' if params else ''}")
    print("  types:", kinds.most_common(8))
    print("  creators:", creators.most_common(8))
    if alias == "p15324coll13":
        print(f"  Eaton records: {len(eaton)}")
        for ident, v in eaton[:5]:
            print("  ---", ident)
            for k, x in v.items():
                print(f"    {k}: {' | '.join(x)[:500]}")
        sample = eaton[0][0] if eaton else ""
    else:
        sample = ident
    m = re.search(r":([^:/]+)/(\d+)$", sample or "")
    if m:
        try:
            manifest(m.group(1), m.group(2))
        except Exception as e:  # noqa: BLE001
            print("  IIIF failed", repr(e))
