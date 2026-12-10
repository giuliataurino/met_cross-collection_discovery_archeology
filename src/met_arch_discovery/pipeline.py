"""Harvest the archives, link their records to Met objects, check the links, and publish.

    python -m met_arch_discovery.pipeline [--archives kharga,carter] [--no-harvest] [--no-images] [--limit N]

Writes docs/data/archives/<archive>.jsonl.gz (the records and what was read from them), docs/data/links/links.json.gz
(every link with its evidence, score and reason) and docs/data/links/summary.json (counts, the people shared by the
archives and the departments, and the tests).
"""
from __future__ import annotations

import argparse
import re
import gzip
import json
import time
from collections import Counter, defaultdict

import numpy as np

from . import archives, embed, met
from .config import ARCHIVES, COLLECTIONS, DEPARTMENTS, LINKS
from .link import GROUP, WEIGHT, Index, classify, collection_relations, reason

KEEP = 8                 # links kept per record
SUGGEST_KEEP = 3         # suggestions kept per record
SUGGEST_MARGIN = 0.05    # a suggestion must beat the 99.9th percentile of random pairs by this much
LETTER = r"(Letter|Telegram|Post ?card|Card|Envelope|Note)\b"


def load_or_harvest(keys, harvest: bool, limit: int) -> list[dict]:
    recs = []
    for k in keys:
        f = ARCHIVES / f"{k}.jsonl.gz"
        if not harvest and f.exists():
            rs = [json.loads(x) for x in gzip.decompress(f.read_bytes()).decode().splitlines() if x.strip()]
        else:
            rs = archives.harvest(k, limit)
        recs += rs
    return recs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archives", default=",".join(COLLECTIONS))
    ap.add_argument("--no-harvest", action="store_true", help="reuse the published records")
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="records per archive (for a quick test)")
    ap.add_argument("--max-images", type=int, default=2500, help="archive photographs compared with object images")
    a = ap.parse_args()
    t0 = time.time()
    keys = a.archives.split(",")
    print("Met objects:", flush=True)
    objs = met.objects()
    ents = met.entities()
    ix = Index(objs, ents)
    print(f"  {len(ix.names)} site names, {len(ix.person)} people, {len(ix.ruler)} rulers, {len(ix.locus)} tomb and locus keys", flush=True)
    print("Archives:", flush=True)
    recs = load_or_harvest(keys, not a.no_harvest, a.limit)
    feats = [ix.features(r, COLLECTIONS[r["archive"]].get("site_aliases")) for r in recs]
    for k in keys:
        fs = [f for r, f in zip(recs, feats) if r["archive"] == k]
        print(f"  {k}: {len(fs)} records; with a site {sum(bool(f['sites']) for f in fs)}, a person {sum(bool(f['persons']) for f in fs)}, "
              f"an accession number {sum(bool(f['accessions']) for f in fs)}, a tomb or locus {sum(bool(f['loci']) for f in fs)}", flush=True)
    cands = [ix.candidates(f) for f in feats]

    # ---- text similarity: rank the candidates, and find suggestions for records with none
    print(f"Text embeddings ({embed.TEXT_MODEL}) ...", flush=True)
    RV = embed.texts([r["text"] for r in recs])
    OV = embed.texts([o["text"] for o in objs])
    links, best_free = [], []
    rng = np.random.default_rng(10)
    rand = np.einsum("nd,nd->n", RV[rng.integers(0, len(recs), 20000)], OV[rng.integers(0, len(objs), 20000)])
    suggest_min = float(np.percentile(rand, 99.9)) + SUGGEST_MARGIN
    print(f"  random record-object pairs: text similarity mean {rand.mean():.3f}, 99.9th percentile {np.percentile(rand, 99.9):.3f}; "
          f"suggestions need {suggest_min:.3f}", flush=True)
    for ri, (r, f, c) in enumerate(zip(recs, feats, cands)):
        if c:
            idx = np.fromiter(c, int)
            sim = OV[idx] @ RV[ri]
            sc = [(sum(WEIGHT[e] for e in c[i]) + 3 * float(s), i, float(s)) for i, s in zip(idx, sim)]
            same_ev = Counter(tuple(e) for e in c.values())
            for score, i, s in sorted(sc, reverse=True)[:KEEP]:
                ev = c[i]
                group = same_ev[tuple(ev)]
                l = {"record": r["id"], "archive": r["archive"], "object": objs[i]["id"], "dept": objs[i]["dept"],
                     "evidence": ev, "class": classify(ev, group), "score": round(score, 3), "text": round(s, 3), "_r": ri, "_o": i}
                if group > GROUP and "accession" not in ev:
                    o = objs[i]
                    l["group"] = {"objects": group, "site": o["site"], "excavation": o["excavation"] or o["credit"]}
                links.append(l)
        elif not re.match(LETTER, r["title"], re.I) and len(re.findall(r"[A-Za-z]{3,}", r["title"])) >= 2:
            # no shared entity: the most similar objects, kept only when far above random pairs (lectures, notes,
            # photographs; a letter's title names people, not things)
            sims = OV @ RV[ri]
            top = np.argsort(-sims)[:SUGGEST_KEEP]
            best_free.append(float(sims[top[0]]))
            for i in top:
                if sims[i] >= suggest_min:
                    links.append({"record": r["id"], "archive": r["archive"], "object": objs[i]["id"], "dept": objs[i]["dept"],
                                  "evidence": ["text"], "class": "suggested", "score": round(3 * float(sims[i]), 3),
                                  "text": round(float(sims[i]), 3), "_r": ri, "_o": int(i)})
    if best_free:
        print(f"  records with no shared entity (letters left out): {len(best_free)}; best text similarity median "
              f"{np.median(best_free):.3f}, {sum(s >= suggest_min for s in best_free)} at or above {suggest_min:.3f}", flush=True)

    # ---- images: archive photographs against their linked objects (CLIP), with random pairs as the baseline
    img_stats = None
    if not a.no_images:
        pairs = [l for l in links if recs[l["_r"]].get("image") and objs[l["_o"]]["image"]]
        by_rec = defaultdict(list)
        for l in pairs:
            by_rec[l["_r"]].append(l)
        chosen = sorted(by_rec, key=lambda ri: -max(l["score"] for l in by_rec[ri]))[:a.max_images]
        pairs = [l for ri in chosen for l in by_rec[ri]]
        if pairs:
            print(f"Images ({embed.IMAGE_MODEL}): {len(chosen)} photographs, {len(pairs)} links ...", flush=True)
            rnd_o = rng.choice([i for i, o in enumerate(objs) if o["image"]], size=min(400, len(pairs)), replace=False)
            V = embed.images([recs[ri]["image"] for ri in chosen] + [objs[l["_o"]]["image"] for l in pairs] + [objs[i]["image"] for i in rnd_o])
            base = [float(V[recs[ri]["image"]] @ V[objs[i]["image"]]) for ri, i in zip(rng.choice(chosen, len(rnd_o)), rnd_o)
                    if recs[ri]["image"] in V and objs[i]["image"] in V]
            mu, sd = (float(np.mean(base)), float(np.std(base))) if base else (0.0, 1.0)
            n_img = 0
            for l in pairs:
                u, w = recs[l["_r"]]["image"], objs[l["_o"]]["image"]
                if u in V and w in V:
                    s = float(V[u] @ V[w])
                    l["image"] = round(s, 3)
                    if s >= mu + 2 * sd:
                        l["evidence"] = sorted(set(l["evidence"]) | {"image"})
                        l["score"] = round(l["score"] + 1, 3)
                        n_img += 1
            img_stats = {"photographs": len(chosen), "links_compared": sum("image" in l for l in pairs), "random_mean": round(mu, 3),
                         "random_sd": round(sd, 3), "threshold": round(mu + 2 * sd, 3), "links_with_image_evidence": n_img,
                         "mean_by_class": {c: round(float(np.mean([l["image"] for l in pairs if "image" in l and l["class"] == c])), 3)
                                           for c in ("exact", "strong", "context", "suggested") if any("image" in l and l["class"] == c for l in pairs)}}
            print("  images:", img_stats, flush=True)

    # ---- tests: hide the accession number of exact links; is the object still found, and where is it ranked?
    tests = {}
    exact = [l for l in links if l["class"] == "exact"]
    ranks = []
    for l in exact:
        f = dict(feats[l["_r"]], accessions=[])  # noqa: the same features without the number
        c = ix.candidates(f)
        if l["_o"] not in c:
            ranks.append(None)
            continue
        idx = np.fromiter(c, int)
        sim = OV[idx] @ RV[l["_r"]]
        order = sorted(((sum(WEIGHT[e] for e in c[i]) + 3 * float(s), i) for i, s in zip(idx, sim)), reverse=True)
        ranks.append(1 + [i for _, i in order].index(l["_o"]))
    if ranks:
        found = [x for x in ranks if x]
        tests["accession_hidden"] = {"links": len(ranks), "found": len(found), "top1": sum(x == 1 for x in found),
                                     "top5": sum(x <= 5 for x in found), "median_rank": float(np.median(found)) if found else None}
    # text similarity by class: do the descriptions of linked pairs resemble each other more than random pairs?
    tests["text_by_class"] = {c: round(float(np.mean([l["text"] for l in links if l["class"] == c])), 3)
                              for c in ("exact", "strong", "context", "suggested") if any(l["class"] == c for l in links)}
    tests["text_random"] = {"mean": round(float(rand.mean()), 3), "p99_9": round(float(np.percentile(rand, 99.9)), 3)}
    if img_stats:
        tests["image"] = img_stats
    print("Tests:", tests, flush=True)

    # ---- reasons and publication
    for l in links:
        l["reason"] = reason(recs[l["_r"]], objs[l["_o"]], l["evidence"], feats[l["_r"]])
        if l.get("group"):
            g = l["group"]
            l["reason"] += (f" The same evidence holds for {g['objects']:,} objects{' at ' + g['site'] if g['site'] else ''}: "
                            "the record is about the group, and this object is one of the closest to it by description.")
    people = collection_relations(links, recs, feats, ix)
    ARCHIVES.mkdir(parents=True, exist_ok=True)
    LINKS.mkdir(parents=True, exist_ok=True)
    linked_objs = {l["_o"] for l in links}
    for k in keys:
        rows = [dict(r, found=f) for r, f in zip(recs, feats) if r["archive"] == k]
        (ARCHIVES / f"{k}.jsonl.gz").write_bytes(gzip.compress("\n".join(json.dumps(x, ensure_ascii=False) for x in rows).encode(), mtime=0))
    objects_out = {objs[i]["id"]: {k: objs[i][k] for k in ("dept", "accession", "title", "name", "site", "locus", "excavation", "credit", "period", "dynasty", "reign", "culture", "date", "image", "url")} for i in linked_objs}
    rec_out = {recs[ri]["id"]: {k: recs[ri].get(k) for k in ("archive", "title", "date", "format", "url", "image")} for ri in {l["_r"] for l in links}}
    for l in links:
        l.pop("_r"), l.pop("_o")
    (LINKS / "links.json.gz").write_bytes(gzip.compress(json.dumps({"links": links, "objects": objects_out, "records": rec_out}, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0))
    per = {}
    objs_site = {o["id"]: o["site"] for o in objs}
    objs_ex = {o["id"]: o["excavation"] or o["credit"] for o in objs}
    for k in keys:
        L = [l for l in links if l["archive"] == k]
        R = [r for r in recs if r["archive"] == k]
        Lc = [l for l in L if l["class"] != "suggested"]  # links through shared evidence; "suggested" are comparisons
        per[k] = {"name": COLLECTIONS[k]["name"], "short": COLLECTIONS[k]["short"], "alias": COLLECTIONS[k]["alias"], "records": len(R),
                  "records_linked": len({l["record"] for l in Lc}), "objects_linked": len({l["object"] for l in Lc}),
                  "links": len(L), "by_class": dict(Counter(l["class"] for l in L)),
                  "by_department": dict(Counter(str(l["dept"]) for l in Lc)),
                  "groups": len({(objs_site[l["object"]], objs_ex[l["object"]]) for l in Lc}),
                  "records_with_similar": len({l["record"] for l in L if l["class"] == "suggested"}),
                  "formats": Counter((r["format"].split(";")[-1].strip() or "undescribed") for r in R).most_common(6),  # the kind, not the extent
                  "top_sites": Counter(s for r, f in zip(recs, feats) if r["archive"] == k for s in f["sites"]).most_common(8),
                  "top_people": Counter(p for r, f in zip(recs, feats) if r["archive"] == k for p in f["persons"]).most_common(8)}
    (LINKS / "summary.json").write_text(json.dumps({
        "generated": time.strftime("%Y-%m-%d"), "minutes": round((time.time() - t0) / 60, 1),
        "departments": {str(d): {"name": v["name"], "repo": v["repo"], "objects": sum(o["dept"] == d for o in objs)} for d, v in DEPARTMENTS.items()},
        "vocabulary": bool(ents), "archives": per, "people": people, "tests": tests,
        "models": {"text": embed.TEXT_MODEL, "image": embed.IMAGE_MODEL}, "suggest_min": round(suggest_min, 3)}, indent=1, ensure_ascii=False) + "\n")
    print(f"written: {len(links)} links, {len(recs)} records, {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
