"""The Met objects of Egyptian Art (10) and Greek and Roman Art (13), from the snapshots their semantic-mapping
repositories publish, with the fields the linking uses, and the Egyptian Art vocabulary reconciliation (sites,
rulers and other values matched to Wikidata), when it has been published."""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import requests

from .config import DEPARTMENTS

S = requests.Session()


def _read(base: str, path: str) -> bytes | None:
    if base.startswith("http"):
        r = S.get(f"{base}/{path}", timeout=180)
        return r.content if r.ok else None
    p = Path(base) / path
    return p.read_bytes() if p.exists() else None


ORGS = {"Museum", "Fund", "Anonymous", "Rogers", "Harkness", "Subscription", "Society", "Service", "Place", "Trust",
        "Foundation", "Club", "Institute", "University", "College", "Library", "Expedition", "Exploration", "Antiquities",
        "Sardis", "Egypt", "America", "Friends", "Council", "Department", "Government", "Collection", "Gift", "Exchange",
        "Excavations", "Excavation", "House", "Court", "Archaeology", "Love", "Graves", "White", "Hill", "Street", "Hall",
        "Church", "Temple", "Field", "Stone", "Green", "Young", "King", "Rich", "Cook", "Wood", "Bell", "Bay", "Abraham",
        "Family", "Estate", "Heirs", "Children", "Memory", "Honor", "Sons", "Brothers"}


def people_in(s: str) -> list[str]:
    """Excavators and donors named in an excavation or credit line: "Carnarvon/Carter excavations, 1911" ->
    Carnarvon, Carter; "Gift of Theodore M. Davis, 1909" -> Davis."""
    s = re.sub(r"\d{4}(?:[-–]\d{2,4})?", "", s or "")
    m = re.match(r"\s*([A-Z][A-Za-z.' /&-]+?)\s+excavations?\b", s)
    names = [x.strip() for x in re.split(r"/|&|\band\b", m.group(1))] if m else []
    for m in re.finditer(r"(?:Gift|Bequest|Collection|Purchase)[^,;]*?\bof (?:the )?(?:Estate of )?([A-Z][A-Za-z.' -]+?)(?:,|;|$| Collection| Gift)", s):
        names.append(m.group(1).strip())
    for m in re.finditer(r"\b(?:The )?([A-Z][A-Za-z.' -]+?) Collection\b", s):  # "The Cesnola Collection", "Theodore M. Davis Collection"
        names.append(m.group(1).strip())
    out = []
    for n in names:
        last = re.sub(r"^(Earl of|Lord|Mrs?\.|Dr\.|Sir)\s+", "", n).split()[-1] if n.split() else ""
        if len(last) > 2 and last[0].isupper() and not last.isupper() and last not in ORGS:
            out.append(last)
    return list(dict.fromkeys(out))


def ex_years(s: str) -> list[int]:
    ys = set()
    for m in re.finditer(r"\b(1[89]\d\d)(?:\s*[-–]\s*(\d{2,4}))?\b(?!-)", s or ""):
        a, b = int(m.group(1)), m.group(2)
        b = int(b) if b and len(b) == 4 else (a // 100 * 100 + int(b) if b else a)
        if a <= b <= a + 15:
            ys.update(range(a, b + 1))
    return sorted(ys)


def objects() -> list[dict]:
    out = []
    for dept, d in DEPARTMENTS.items():
        man = json.loads(_read(d["base"], f"{d['slug']}/manifest.json"))
        n = 0
        for p in man["parts"]:
            for line in gzip.decompress(_read(d["base"], f"{d['slug']}/{p['file']}")).decode("utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                g = lambda k: (r.get(k) or "").strip() if isinstance(r.get(k), str) else ""
                o = {"id": r["objectID"], "dept": dept, "accession": g("accessionNumber"), "title": g("title"),
                     "name": g("objectName"), "medium": g("medium"), "culture": g("culture"), "period": g("period"),
                     "dynasty": g("dynasty"), "reign": g("reign"), "region": g("region"), "site": g("subregion"),
                     "locus": g("locus"), "excavation": g("excavation"), "credit": g("creditLine"),
                     "date": g("objectDate"), "begin": r.get("objectBeginDate"), "end": r.get("objectEndDate"),
                     "image": g("primaryImageSmall"), "url": g("objectURL") or f"https://www.metmuseum.org/art/collection/search/{r['objectID']}",
                     "tags": [t.get("term", "") for t in (r.get("tags") or []) if isinstance(t, dict)]}
                o["people"] = list(dict.fromkeys(people_in(o["excavation"]) + people_in(o["credit"])))
                o["ex_years"] = ex_years(o["excavation"])
                o["text"] = ". ".join(x for x in (o["title"], o["name"], o["medium"], o["culture"],
                                                  " > ".join(x for x in (o["region"], o["site"], o["locus"]) if x),
                                                  o["excavation"], " > ".join(x for x in (o["period"], o["dynasty"], o["reign"]) if x),
                                                  o["date"], ", ".join(o["tags"])) if x)
                out.append(o)
                n += 1
        print(f"  department {dept} ({d['name']}): {n} objects, harvested {man.get('harvested')}", flush=True)
    return out


def entities() -> dict | None:
    """The Egyptian Art reconciliation: kind -> value -> entity (only accepted matches)."""
    raw = _read(DEPARTMENTS[10]["base"], "reconciled/entities.json")
    if not raw:
        print("  no vocabulary reconciliation published yet for department 10", flush=True)
        return None
    J = json.loads(raw)
    out = {}
    for kind, k in J["kinds"].items():
        out[kind] = {e["value"]: e for e in k["entities"] if e["status"] in ("matched", "broader", "met")}
    print("  department 10 vocabulary:", {k: len(v) for k, v in out.items()}, flush=True)
    return out
