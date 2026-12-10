"""Probe the five archive collections on the Met's CONTENTdm (libmma.contentdm.oclc.org) and print what OAI-PMH and
IIIF return for each: set name and size, the Dublin Core fields of a few records, and one IIIF manifest's metadata.
CONTENTdm's search API sits behind a Cloudflare check; OAI-PMH and IIIF are open (as for the Brummer records).

    python -m met_arch_discovery.probe
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

import requests

CDM = "https://libmma.contentdm.oclc.org"
NS = {"o": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
SETS = {"p16028coll10": "Kharga Oasis excavations", "p16028coll11": "Ernst Herzfeld Papers",
        "p16028coll22": "Arthur Weigall Papers", "p16028coll24": "(collection 24)", "p15324coll13": "(collection 13: D. Cady Eaton)"}
S = requests.Session()
S.headers["User-Agent"] = "met_cross-collection_discovery_archeology (https://github.com/giuliataurino/met_cross-collection_discovery_archeology)"


def oai(**params):
    r = S.get(CDM + "/oai/oai.php", params=params, timeout=90)
    print(f"  HTTP {r.status_code} {r.url}")
    return ET.fromstring(r.content)


root = oai(verb="ListSets")
for st in root.iterfind(".//o:set", NS):
    print("  set", st.findtext("o:setSpec", "", NS), "=", st.findtext("o:setName", "", NS))
for alias, name in SETS.items():
    print(f"\n===== {alias} {name}", flush=True)
    try:
        root = oai(verb="ListRecords", metadataPrefix="oai_dc", set=alias)
    except Exception as e:  # noqa: BLE001
        print("  FAILED", repr(e)); continue
    tok = root.find(".//o:resumptionToken", NS)
    print("  completeListSize:", tok.get("completeListSize") if tok is not None else "(one page)")
    recs = root.findall(".//o:record", NS)
    creators = {}
    for rec in recs:
        md = rec.find(".//o:metadata", NS)
        if md is None:
            continue
        for e in md.iter("{%s}creator" % NS["dc"]):
            creators[e.text] = creators.get(e.text, 0) + 1
    print("  creators on page 1:", sorted(creators.items(), key=lambda x: -x[1])[:8])
    ptr = None
    for rec in recs[:200]:
        md = rec.find(".//o:metadata", NS)
        if md is None:
            continue
        vals = {}
        for e in md:
            if e.text and e.text.strip():
                vals.setdefault(e.tag.split("}")[1], []).append(e.text.strip()[:220])
        if len(vals.get("description", [""])[0]) > 40 or vals.get("subject"):
            print("  ---", rec.findtext("o:header/o:identifier", "", NS))
            for k, v in vals.items():
                print(f"    {k}: {' | '.join(v)[:400]}")
            m = re.search(r"/(\d+)$", rec.findtext("o:header/o:identifier", "", NS))
            ptr = ptr or (m.group(1) if m else None)
            if sum(1 for _ in range(1)) and len([1 for r in recs]) and ptr and vals.get("title") and 0:
                break
        if ptr and len(vals) > 3:
            break
    if ptr:
        for url in (f"{CDM}/iiif/2/{alias}:{ptr}/manifest.json", f"{CDM}/iiif/{alias}:{ptr}/manifest.json", f"{CDM}/iiif/info/{alias}/{ptr}/manifest.json"):
            try:
                r = S.get(url, timeout=60)
                print(f"  IIIF {url}: HTTP {r.status_code}")
                if r.ok:
                    j = r.json()
                    for m in (j.get("metadata") or [])[:40]:
                        print(f"    {json.dumps(m.get('label'))[:60]}: {json.dumps(m.get('value'))[:240]}")
                    print("    sequences/items:", len(j.get("sequences") or j.get("items") or []))
                    break
            except Exception as e:  # noqa: BLE001
                print("  IIIF failed", repr(e))
