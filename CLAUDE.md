# CLAUDE.md

Guidance for coding agents working in this repository: links between five Met archives and the Egyptian Art (10)
and Greek and Roman Art (13) departments.

## Before changing anything
- Read `PROJECT_CONTEXT.md` and `docs/notes/INDEX.md`. State assumptions; ask when a change could go two ways.
- Browser pages read published data (`docs/data/`), never CONTENTdm or the Met API.
- The departments' objects come from the snapshots published by `met_semantic_mapping_d10` and
  `paa_met_semantic_mapping`; do not harvest the Met API here.

## Keep it small and checked
- Change only what the task needs; keep the design tokens and site bar shared with the two semantic-mapping sites.
- Run `make test` and open the pages you touched before committing.
- Every link must carry its evidence and a plain reason; do not publish a link without them.
- Generated data is committed by the Actions; do not hand-edit files under `docs/data/`.
