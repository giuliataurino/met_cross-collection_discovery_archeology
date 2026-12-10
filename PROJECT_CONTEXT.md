# Project context

**Question.** Which records in the Met's excavation and scholars' archives concern which objects in Egyptian Art and
Greek and Roman Art, and how sure is each connection?

**Archives** (the Met's CONTENTdm, read through OAI-PMH; IIIF for images):

| Key | Collection | Alias |
|---|---|---|
| kharga | Excavations of the Late Roman and Early Byzantine Sites in the Kharga Oasis | p16028coll10 |
| carter | Howard Carter Papers | p16028coll24 |
| weigall | Arthur Weigall Papers | p16028coll22 |
| herzfeld | Ernst Herzfeld Papers | p16028coll11 |
| eaton | Manuscripts, records by D. Cady Eaton (1837–1912) | p15324coll13 |

**Objects.** The snapshots of departments 10 and 13 published by `met_semantic_mapping_d10` and
`paa_met_semantic_mapping`, and the Egyptian Art vocabulary reconciliation (sites matched to Wikidata), when published.

**Method.** Evidence (accession number, site, tomb or locus, person, season, ruler), then text similarity
(BAAI/bge-small-en-v1.5) to rank, and CLIP image similarity for photographs. Classes: exact, strong, context,
possible, suggested (see `src/met_arch_discovery/link.py`). A link shared by many objects is a link to the group.

**Tests.** Hide the accession number of exact links and see whether the rest finds the object; compare text and
image similarity of linked pairs with random pairs.

**Limits.** Many archive records are described only by title and box/folder; the Kharga and Herzfeld records concern
objects mostly in departments not covered here (Medieval Art, Ancient Near Eastern Art, Islamic Art).
