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

## Round 2

12/30/26 · design-doc/netflix/design.md

Summary: Round 1's hole is closed: players name their backup server, any region can add up the room each server must keep, and drains respect it. Nothing left is blocking. Four gaps remain. The drain check forgets links, a move takes longer than the stated 7 seconds, nothing brings viewers back to a repaired site, and a simpler fixed reserve is never ruled out.

Derivation, carried from round 1 and changed only by the FR4 amendment:
- The key is the gate: given after the plan, country, release and pull checks, dead 12 hours after the Play.
- Bytes are placed off-peak: everything at linked sites, popular files inside providers.
- Every play holds servers at two sites, except while only one site has the title (the amendment); each site enforces its own room.
- Regions answer Play locally; rights and drains commit by majority.
- Positions are ordered by the system's stamp of the last start or un-pause.

Closed: R1-1 to R1-6, all resolved.

Objections:
- R2-1 | should-fix | The drain check counts room on servers only, yet links fill first. An accepted drain's streams can meet `409 FULL` on a full link and stay, so it never finishes in 5 minutes (FR5). | Make the check cover links.
- R2-2 | should-fix | "7 s" loads 2 Mb at 1 Mbps, but the Appendix gives a guest 0.54, or 0.5 when full: about 9 s before connection trips, near NFR4's 10. | Use one rate and count the trips.
- R2-3 | should-fix | Cons says refreshed lists lift guests, but no player rule moves a healthy stream to a better server, and no entry test names it. After a repair, viewers stay remote and at low quality (NFR3). | Say when a player goes back and how it enters.
- R2-4 | should-fix | `owed` adds a client field, five-second sums in every region and a per-server answer. The simpler rival, each server refusing Plays past a fixed share of its room, has no kill reason. | Name the failure that kills a fixed reserve.

Spot-checks:
- Drain and link-split simulations | re-run | held
- 1.3 million reports, 350 nodes, 18 s, 23 Gbps | recomputed | held
- Move takes 7 s at worst | recomputed at the guest rate, 8.7 to 9 s | failed (R2-2)
- Closed and resolved timestamps, clock crash | CockroachDB pages | held
- Hint window, timestamp guardrail | cassandra.yaml | held
- 11,500 writes a node | blog blocked | unchecked
- Rows match the amended brief, 1,500 words, scripts clean | run | held

Verdict: revise

## Round 3

12/30/26 · design-doc/netflix/design.md

Summary: Nothing is blocking. Round 2's four gaps are closed: drains count links, a move takes 8.4 seconds at the rate a guest really gets, viewers go home after a repair, and the fixed reserve is ruled out with numbers. The new rule that sends viewers home has two holes. It ranks sites by title although sites store single versions, and it doesn't say which site comes first when a provider has several.

Derivation, carried from round 2, unchanged:
- The key is the gate: given after the plan, country, release and pull checks, dead 12 hours after the Play.
- Bytes are placed off-peak: everything at linked sites, popular files inside providers.
- Every play holds servers at two sites, except while only one site has the title; each site enforces its own room.
- Regions answer Play locally; rights and drains commit by majority.
- Positions are ordered by the system's stamp of the last start or un-pause.

Closed: R2-1 to R2-4, all resolved.

Objections:
- R3-1 | should-fix | Sites store single versions, but `home` and "go there" work by title. A site with HD but not 4K keeps drawing a 4K viewer back, to a `404` or lower quality (FR2). | Make home and the return depend on the version watched.
- R3-2 | should-fix | The fixed order starts at "its provider's site", as if each provider had one. All streams follow that order, so with several inside, one can fill while another idles. | Say how a provider's own sites are ordered.
- R3-3 | nit | Failure Modes says a dead server's viewers spread. Under the fixed order they stay at their weakened site, at low quality beside a free one, until an operator drains it. | Say so, and name the drain.

Spot-checks:
- Version gap behind R3-1: 2 to 4% of streams want a version their site lacks | simulated, assumed splits | held
- Order simulation: 13.0, 0.6, 0.0 moves | re-run | held
- Fixed reserve: 25% and 86% | re-run | held
- Move takes 8.4 s, 9.2 s after two refusals | recomputed | held
- Guests low up to 95 s; 18 s; 350 nodes | recomputed | held
- Closed and resolved timestamps, clock crash, highest timestamp wins | pinned pages read | held
- Player follows a refreshed ranking | hls.js source | held
- 11,500 writes a node; Netflix pages | not opened | unchecked
- Rows match the amended brief, 1,500 words, scripts clean, changed diagrams viewed | run | held

Verdict: revise
