# met_cross-collection_discovery_archeology

Links records in five Met archives (the Kharga Oasis excavations, and the papers of Howard Carter, Arthur Weigall,
Ernst Herzfeld and D. Cady Eaton) to objects in the Met's Egyptian Art and Greek and Roman Art departments. Each link
gives its evidence (accession number, site, tomb, person, excavation season, ruler, text and image similarity), a
class (exact, strong, context, possible, suggested) and a plain reason.

It builds on the two semantic-mapping repositories: the department snapshots of
[met_semantic_mapping_d10](https://github.com/giuliataurino/met_semantic_mapping_d10) (Egyptian Art, with its
vocabulary reconciliation) and [paa_met_semantic_mapping](https://github.com/giuliataurino/paa_met_semantic_mapping)
(Greek and Roman Art).

- Site: `index.html` (overview, tests) and `docs/links.html` (every link).
- Run: the **Discover links** GitHub Action (weekly, by hand, and on code changes), or `make run` locally.
- Code: `src/met_arch_discovery/` (`archives.py` harvest, `met.py` objects, `link.py` evidence, `embed.py`
  text and images, `pipeline.py` everything in order). Tests: `make test`.
