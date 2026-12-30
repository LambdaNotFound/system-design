# Review ledger: netflix

## Round 1

12/30/26 · design-doc/netflix/design.md

Summary: The shape holds: files are pushed early, players move without asking a region, and nothing opens early. One guarantee has nothing behind it. The room kept for a dead site's viewers rests on a number nothing computes, and an operator's drain can use that room up.

Derivation, from the brief alone:
- The key is the gate: given after the plan, country, release and pull checks, dead 12 hours after the Play.
- Bytes are placed off-peak: everything at linked sites, popular files inside providers.
- Every play holds servers at two sites; each site enforces its own room.
- Regions answer Play locally; rights and drains commit by majority.
- Positions are ordered by the system's stamp of the last start or un-pause.

Objections:
- R1-1 | blocking | Servers admit Plays by `owed`, but only regions know backup lists, and nothing computes or sends it. Drains ignore it, so a drain, then a site loss, can leave viewers no room (NFR4). | Name who computes `owed` and how servers learn it; make drains keep it.
- R1-2 | should-fix | Room counts only servers' `C`, yet the Appendix says links to full sites fill first. Caps, new Plays and "under L" moves on a full link are unexplained (EC1). | Say who detects a full link and what follows.
- R1-3 | should-fix | Regions are sized by calls, but 1.3 million reports a second, each a write and a ranking, outnumber Plays 43 to 1 and appear only under a rejected rival. | Put reports in Estimates; size regions and positions from them.
- R1-4 | should-fix | "Fetch on first miss" isn't steel-manned: push to full sites, let provider sites fetch from them. Bytes stay local and copies are checked before release. | Name the failure that kills that version.
- R1-5 | should-fix | FR4's 95% coverage is only an API field. Counted by presence, one full copy reads 100% though it can't carry the evening. | Define "cover" and who computes it.
- R1-6 | nit | The Rights diagram answers `421` at R 25 s old; the text does only past 30 s. | Make them agree.

Spot-checks:
- 86% of viewing; 35 Tbps; 18 s; 0.54 Mbps | recomputed | held
- 35 hot files, 24% above average | re-simulated, 25% | held
- Closed and resolved timestamps | both CockroachDB pages | held
- Highest timestamp wins | dynamo.adoc | held
- 10 s first-byte wait | hls.js config.ts | held
- Netflix pages | blocked | unchecked
- Rows verbatim, scripts clean, 1,500 words | run | held

Verdict: revise
