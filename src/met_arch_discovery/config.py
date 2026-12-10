"""Paths, the archive collections read, and where the departments' published data come from."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "docs" / "data"
ARCHIVES = DATA / "archives"
LINKS = DATA / "links"
CACHE = Path(os.environ.get("MAD_CACHE", ROOT / "out" / "cache"))

CDM = "https://libmma.contentdm.oclc.org"

# The five archives, as CONTENTdm collections (OAI-PMH sets). "creator" keeps only one person's papers from a
# shared collection; "person" is whose papers they are, counted as named in every record.
COLLECTIONS = {
    "kharga": {"alias": "p16028coll10", "name": "Excavations of the Late Roman and Early Byzantine Sites in the Kharga Oasis",
               "short": "Kharga Oasis excavations", "years": "1907–1989",
               # in the Kharga records "Deir" alone is the Kharga site the Met calls el-Deir (not Deir Mustafa Kashef)
               "site_aliases": {"el-Deir": r"\bDeir\b(?! (?:Mustafa|el)\b)"}},
    "carter": {"alias": "p16028coll24", "name": "Howard Carter Papers", "short": "Howard Carter Papers", "person": "Carter"},
    "weigall": {"alias": "p16028coll22", "name": "Arthur Weigall Papers", "short": "Arthur Weigall Papers", "years": "1900–1926", "person": "Weigall"},
    "herzfeld": {"alias": "p16028coll11", "name": "Ernst Herzfeld Papers", "short": "Ernst Herzfeld Papers", "years": "1899–1944", "person": "Herzfeld"},
    "eaton": {"alias": "p15324coll13", "name": "Manuscripts: D. Cady Eaton (1837–1912)", "short": "D. Cady Eaton manuscripts", "person": "Eaton",
              "creator": r"Eaton, D\.? ?Cady|Eaton, Daniel Cady"},
}

# The departments' records, as published by their semantic-mapping repositories (GitHub Pages data), and the
# Egyptian Art department's vocabulary reconciliation. MAD_DEPT10 / MAD_DEPT13 may point at local clones instead.
RAW = "https://raw.githubusercontent.com/giuliataurino"
DEPARTMENTS = {
    10: {"name": "Egyptian Art", "base": os.environ.get("MAD_DEPT10", f"{RAW}/met_semantic_mapping_d10/main/docs/data"),
         "slug": "dept10", "repo": "met_semantic_mapping_d10"},
    13: {"name": "Greek and Roman Art", "base": os.environ.get("MAD_DEPT13", f"{RAW}/paa_met_semantic_mapping/main/docs/data"),
         "slug": "dept13", "repo": "paa_met_semantic_mapping"},
}
