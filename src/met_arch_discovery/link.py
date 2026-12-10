"""Link archive records to Met objects, with the evidence for each link.

Evidence, strongest first:
  accession   the record cites the object's accession number (checked against the department's records)
  locus       the record names the object's tomb, pit, burial or excavation number ("K-112", "TT 280", "Tomb of
              Meketre", "Chamber B"), at the same site
  site        the record names the object's site (the Met's Subregion, or the Wikidata name it was matched to)
  person      the record and the object share a person: an excavator in the object's Excavation field or a donor in
              its credit line (Carter, Davis, Carnarvon, Winlock, Cesnola ...) who is the record's author or is named in it
              with a first name, initials or a title ("H. E. Winlock", "Mr. Davis"), so a bare surname is not enough
  cited       a publication that cites the record names the object's tomb at the object's site (Reeves 2013 on the
              tomb of Yuya and Tjuyu cites many of Weigall's letters): the record is relevant to the tomb, not to one object
  season      the record's dates overlap the years of the object's excavation
  ruler       the record names the ruler in the object's Reign field
  text        similarity of the two descriptions (a sentence-embedding model), used to rank candidates
  image       similarity of the record's photograph and the object's image (CLIP), for photographs only

A link's class follows from its evidence:
  exact       the accession number
  strong      the site and the locus, or the site with both the person and the season
  context     the site with one of person, season, ruler or cited; or a strong link shared by many objects (a whole
              excavation season at a site): the record is about the group, and the objects shown are the closest
              examples by description
  suggested   ("similar only" on the site) no shared evidence, but the two descriptions are much closer than random
              pairs: a comparison, not a connection (for lectures, notes and photographs, not letters; three at most
              per record; counted apart from the links)
The place a letter was written from ("Letter from Weigall in Luxor to ...") is not evidence: it is where the writer was.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict

STOP_SITES = {"egypt", "unknown", "provenance unknown", "lower egypt", "upper egypt", "middle egypt", "deir", "temple",
              "tomb", "north", "south", "east", "west", "said", "said to be from", "probably", "eastern desert",
              "western desert", "nubia", "delta", "memphite region", "thebes", "giza",
              "nuri"}  # Nuri (Sudan) is also a common personal name in the Herzfeld papers
REGIONAL = {"thebes", "giza", "memphite region", "nubia", "delta", "fayum"}
LOCUS = re.compile(r"\b(?:(TT|KV|WV|MMA|K|BB|DB|QV)\s?-?\s?(\d{1,4}[A-Za-z]?)|(?:Tomb|Pit|Burial|Chamber|Shaft|Grave|Chapel|House)\s+"
                   r"(?:No\.?\s*)?([0-9]{1,4}[A-Za-z]?|[A-Z]{1,2}\b|[IVXL]{1,6}\b)|(?:Tomb|Burial|Chapel|Mastaba|Pyramid) of ([A-Z][a-z]+(?:[ -](?:[A-Z][a-z]+|[IVX]{1,4}\b))?))")
ACC = re.compile(r"\b((?:\d{2}|\d{4})\.\d{1,4}(?:\.\d{1,5}){1,2}[a-z]{0,2})\b")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(el|al|er|es|ed|en|ez|et)[- ]", "", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


def locus_keys(text: str) -> set[str]:
    keys = set()
    for m in LOCUS.finditer(text or ""):
        if m.group(1):
            keys.add(f"{m.group(1).upper()}{m.group(2).upper()}")
        elif m.group(3):
            kind = m.group(0).split()[0].lower()
            keys.add(f"{kind} {m.group(3).upper()}")
        elif m.group(4):
            keys.add(f"of {m.group(4).lower()}")
    return keys


def rulers_in(reign: str) -> list[str]:
    m = re.search(r"reigns? of (.+)", re.sub(r"\b(joint|sole|early|late|probably|possibly)\b|\?", "", reign or "", flags=re.I), re.I)
    if not m:
        return []
    return [p.strip(" .()") for p in re.split(r"\band\b|\bor\b|,|–|;|/", m.group(1)) if 3 < len(p.strip(" .()")) < 30]


class Index:
    def __init__(self, objs: list[dict], ents: dict | None):
        self.objs = objs
        self.acc = defaultdict(list)
        self.site = defaultdict(list)
        self.names = {}  # normalized name -> site value
        self.person = defaultdict(list)
        self.ruler = defaultdict(list)
        self.locus = defaultdict(list)
        for i, o in enumerate(objs):
            if o["accession"]:
                self.acc[o["accession"].lower()].append(i)
            if o["site"]:
                self.site[o["site"]].append(i)
                for k in locus_keys(o["locus"] + " " + o["title"] + " " + o["name"]):
                    self.locus[(o["site"], k)].append(i)
            for p in o["people"]:
                self.person[p].append(i)
            for r in rulers_in(o["reign"]):
                self.ruler[norm(r)].append(i)
        for s in self.site:
            for form in [s, *re.findall(r"\(([^)]+)\)", s), re.sub(r"\s*\([^)]*\)", "", s)]:
                n = norm(form)
                if len(n) >= 4 and n not in STOP_SITES:
                    self.names.setdefault(n, s)
        if ents:  # Wikidata names of the matched sites ("Deir el-Bahari" for the Met's "Deir el-Bahri")
            for v, e in (ents.get("site") or {}).items():
                n = norm(e.get("label", ""))
                if v in self.site and len(n) >= 4 and n not in STOP_SITES:
                    self.names.setdefault(n, v)
        self.site_re = re.compile(r"\b(" + "|".join(sorted(map(re.escape, self.names), key=len, reverse=True)) + r")\b") if self.names else None
        persons = [p for p in self.person if len(p) > 3]
        alt = "|".join(sorted(map(re.escape, persons), key=len, reverse=True))
        self.person_re = re.compile(r"(?<![-\w])(" + alt + r")\b") if persons else None
        # in running text a surname counts only after a first name, initials or a title: "H. E. Winlock", "Mr. Davis"
        self.person_ctx = re.compile(r"(?:\b(?:Mr|Mrs|Dr|Prof|Lord|Lady|Sir|Rev|Capt|Major|Col)\.? |\b[A-Z]\. ?(?:[A-Z]\. ?)*|\b[A-Z][a-z]+ (?:[A-Z]\. )?)(" + alt + r")\b(?!-)") if persons else None
        rul = [r for r in self.ruler if len(r) > 3]
        self.ruler_re = re.compile(r"\b(" + "|".join(sorted(map(re.escape, rul), key=len, reverse=True)) + r")\b") if rul else None

    def features(self, rec: dict, aliases: dict | None = None) -> dict:
        t = rec["text"]
        if re.match(r"(Letter|Telegram|Post ?card|Card|Envelope|Note)\b", rec.get("title", ""), re.I):
            # "Letter from Weigall in Medinet Habu, Luxor to Hortense Schleiter": the writer's place is not the subject
            t = re.sub(r"\bin ([A-Z][\w.'()?-]*(?:,? [A-Z][\w.'()?-]*)*)(?= to\b| \[|\.|$)", " ", t, count=2)
        nt = norm(t)
        f = {"accessions": [], "sites": [], "persons": [], "rulers": [], "loci": sorted(locus_keys(t)), "years": rec.get("years", []),
             "ref_loci": sorted(locus_keys(rec.get("refs", ""))), "ref_sites": []}
        for m in ACC.finditer(t):
            a = m.group(1).lower()
            if a in self.acc:
                f["accessions"].append(a)
        if self.site_re:
            f["sites"] = list(dict.fromkeys(self.names[m.group(1)] for m in self.site_re.finditer(nt)))
        if self.site_re and f["ref_loci"]:
            f["ref_sites"] = list(dict.fromkeys(self.names[m.group(1)] for m in self.site_re.finditer(norm(rec.get("refs", "")))))
        for site, pat in (aliases or {}).items():
            if site in self.site and re.search(pat, t):
                f["sites"].append(site)
        if self.person_re:
            ppl = " ".join(rec.get("people", []))
            named = set(m.group(1) for m in self.person_re.finditer(ppl))
            for m in self.person_ctx.finditer(t):
                named.add(m.group(1))
            f["persons"] = sorted(named)
        if self.ruler_re:
            f["rulers"] = list(dict.fromkeys(m.group(1) for m in self.ruler_re.finditer(nt)))
        return f

    def candidates(self, f: dict, max_site: int = 4000) -> dict[int, list[str]]:
        """object index -> evidence names."""
        ev = defaultdict(set)
        for a in f["accessions"]:
            for i in self.acc[a]:
                ev[i].add("accession")
        yrs = set(f["years"])
        persons = set(f["persons"])
        rulers = set(f["rulers"])
        for s in f["sites"]:
            idx = self.site[s]
            for k in f["loci"]:
                for i in self.locus.get((s, k), []):
                    ev[i] |= {"site", "locus"}

            if len(idx) > max_site:
                continue
            for i in idx:
                o = self.objs[i]
                e = set()
                if yrs and yrs & set(o["ex_years"]):
                    e.add("season")
                if persons & set(o["people"]):
                    e.add("person")
                if rulers and rulers & {norm(r) for r in rulers_in(o["reign"])}:
                    e.add("ruler")
                if e:
                    ev[i] |= e | {"site"}
        for s in dict.fromkeys(f["sites"] + f.get("ref_sites", [])):  # a citing publication names the tomb
            for k in f.get("ref_loci", []):
                for i in self.locus.get((s, k), []):
                    if "locus" not in ev[i]:
                        ev[i] |= {"site", "cited"} | ({"season"} if yrs & set(self.objs[i]["ex_years"]) else set())
        return {i: sorted(e) for i, e in ev.items()}


WEIGHT = {"accession": 10, "locus": 4, "site": 2, "person": 1.5, "season": 1.5, "ruler": 1, "cited": 1.5, "text": 0, "image": 1}


GROUP = 12  # more objects than this with the same evidence: the record is about the group, not one object


def classify(ev: list[str], group: int = 1) -> str:
    e = set(ev)
    if "accession" in e:
        return "exact"
    if {"site", "locus"} <= e and group <= GROUP:
        return "strong"
    if {"site", "person", "season"} <= e and group <= GROUP:
        return "strong"
    if "site" in e and e & {"person", "season", "ruler", "locus", "cited"}:
        return "context"
    return "suggested"


def reason(rec: dict, o: dict, ev: list[str], f: dict) -> str:
    """A plain sentence saying why the record and the object are linked."""
    parts = []
    if "accession" in ev:
        parts.append(f"the record cites accession number {o['accession']}")
    if "locus" in ev:
        k = sorted(set(f["loci"]) & locus_keys(o["locus"] + " " + o["title"] + " " + o["name"]))
        parts.append(f"both name {k[0] if k else o['locus']} at {o['site']}")
    elif "site" in ev and o["site"] in f["sites"]:
        parts.append(f"both concern {o['site']}")
    if "person" in ev:
        who = [p for p in f["persons"] if p in o["people"]]
        src = "excavation" if any(p in o["excavation"] for p in who) else "credit line"
        parts.append(f"{', '.join(who)} {'is' if len(who) == 1 else 'are'} named in the record and in the object's {src}")
    if "season" in ev:
        ys = sorted(set(f["years"]) & set(o["ex_years"]))
        parts.append(f"the record dates from {ys[0] if len(ys) == 1 else f'{ys[0]}–{ys[-1]}'}, the season of the object's excavation ({o['excavation']})")
    if "cited" in ev:
        k = sorted(set(f.get("ref_loci", [])) & locus_keys(o["locus"] + " " + o["title"] + " " + o["name"]))
        tomb = ("the Tomb " + k[0][:3] + k[0][3:].title()) if k and k[0].startswith("of ") else "the tomb"
        parts.append(f"a publication that cites the record concerns {tomb} ({o['site']}), where the object was found")
    if "ruler" in ev:
        parts.append(f"both name {', '.join(r.title() for r in f['rulers'] if r in {norm(x) for x in rulers_in(o['reign'])})}")
    if "text" in ev:
        parts.append("the two descriptions are very similar")
    s = "; ".join(parts)
    return s[:1].upper() + s[1:] + "." if s else ""


def collection_relations(links: list[dict], recs: list[dict], feats: list[dict], ix: Index) -> list[dict]:
    """People through whom records and objects are linked (an excavator or donor named in both), per archive: how
    many records and objects they connect, and in which excavations or gifts. Only people that made a link are
    listed, so a namesake (A. M. Jones at Kharga, Harold Jones in the Valley of the Kings) does not appear."""
    recs_by, objs_by = defaultdict(set), defaultdict(set)
    for l in links:
        if "person" not in l["evidence"]:
            continue
        o = ix.objs[l["_o"]]
        for p in set(feats[l["_r"]]["persons"]) & set(o["people"]):
            recs_by[(l["archive"], p)].add(l["_r"])
            objs_by[(l["archive"], p)].add(l["_o"])
    out = []
    for (arch, p), rs in sorted(recs_by.items(), key=lambda x: -len(x[1])):
        objs = [ix.objs[i] for i in ix.person[p]]
        out.append({"archive": arch, "person": p, "records": len(rs), "objects_linked": len(objs_by[(arch, p)]),
                    "objects": len(objs), "by_department": dict(Counter(o["dept"] for o in objs)),
                    "as": Counter(o["excavation"] or o["credit"] for o in objs).most_common(3)})
    return out
