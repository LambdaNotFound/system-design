# RFC: Netflix

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing runs today: finished files sit in one distant store (LLD3).

## Problem Statement

Video fetched on demand crosses other networks at the busiest hour. The forcing question is how to put the right files near viewers before evening and keep streams alive when a server, site or region dies.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A member can play a title that their plan, their country and its release time allow, in a version their device supports; any other Play is refused with its reason, and no key is given; every start of a title or episode on a device is a Play, also after reopening the app or changing device, but an un-pause within 12 hours of the last Play is not (assumed). |
| FR2 | While a title plays, the player lowers or raises quality as the connection changes, and moves to another server when its own fails, without the viewer doing anything. |
| FR3 | Any device on a profile can resume a title from the position, at most 1 minute out of date, of the viewing that last started or un-paused, by the system's clock. |
| FR4 | The content team can submit a finished title with a release time for each country, see for each whether checked copies cover 95% of its first evening's forecast demand, change a country or its time until that release, and pull the title afterwards everywhere or by country, for good, since a title submitted again is a new title; a release goes ahead with fewer copies, as an exception to NFR2's 2 seconds and NFR3, with any shortage handled as in EC1, but waits for one full copy at a site serving the country, as an exception to NFR5, and until a second such site holds one, that title's viewers may stop if the server or site they use fails, as an exception to FR2 and NFR4. |
| FR5 | An operator can drain a server or a site, which sends it no new viewers and moves the rest within 5 minutes without stopping them, and return it; a drain is refused, and the operator told, if its load wouldn't fit elsewhere at the lowest quality (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 50 million streams at once at 5 Mbps on average, 30,000 Play calls a second (about twice the usual peak, retries included), 30,000 hours of titles (540 TB) and 3,000 given sites, where one title can be half of a site's streams (assumed). |
| NFR2 | **Speed.** 99% of Play calls are answered within 300 ms at the server, 99% of plays show a picture within 2 seconds on a current device with a steady 10 Mbps line, and 99% of viewing hours have no stall on a line that holds twice the lowest quality (assumed). |
| NFR3 | **Locality.** Across all viewers together, at least 95% of the bytes sent to players at peak come from a site inside the viewer's provider or one whose network links directly to it (assumed). |
| NFR4 | **Surviving a failure.** Losing any one server or site at peak moves its viewers within 10 seconds, without a stall for anyone holding 10 seconds of video; losing one control region leaves running streams alone, and everything else works again within 1 minute, with held-back plays cleared within another at the usual peak and positions up to 2 minutes out of date, as an exception to FR1, FR3 to FR5, NFR2 and NFR5's 1 minute; with more regions lost, only running streams, EC2 and NFR5's "never before" are promised. |
| NFR5 | **Release and pull.** A title is playable in each of its countries within 1 minute of its release time and never before, and new plays are refused within 1 minute of a pull. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Sites run out of room, for one title or for all, as when a provider's only site is down at peak: running streams keep NFR4, and quality drops first for the viewers of the sites that are down or full, then at the sites taking over; a new Play is refused only when no site the viewer can use has room for it at the lowest quality; no other site fails under the load; all as an exception to FR1, NFR2's 2 seconds and stalls, and NFR3. |
| EC2 | A control region can't reach most of all the regions, itself counted: for up to 24 hours it starts titles that were open in the viewer's country when the cut began, going by the positions, pulls and drains it knew then, and it sends every other Play to another region, or refuses it if it can reach none, as an exception to FR1, FR3 to FR5, NFR2, NFR5's 1 minute and EC5; the regions that can reach most carry on as if it were lost (assumed). |
| EC3 | The entitlement service is down: if its last answer about a member's plan was "yes" and is at most 24 hours old, a play still starts, as an exception to FR1 (assumed). |
| EC4 | A title is far more popular than forecast: EC1 may apply to it for up to 1 hour after demand passes the forecast (assumed). |
| EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, but stops 12 hours after its Play, and any new Play is refused as in NFR5 (assumed). |

### Out of Scope

- Browsing, search, recommendations, encoding, billing, profiles, ads, downloads, analytics, entitlement and DRM insides, household limits: separate systems.
- Live: nothing to place early.
- Site building, popularity forecasts: given.

## Estimates

All inputs are assumed.

- **Misses.** A 120 TB server holds 22% of files, 86% of viewing (Zipf exponent 1). The rest, 14% × 250 = 35 Tbps, crosses links from "full sites", which hold every file. So files are pushed early.
- **Fill.** 300 Mbps × 6 h = 810 GB a server nightly, so fills are ranked. An empty server's 120 TB: 148 nights capped, 27 hours at 10 Gbps.
- **Room.** 200 Gbps is 28,000 streams at 5 Mbps and 70% busy, or 400,000 at the lowest quality, 0.5. So quality drops first.

## Proposed Solution

### Overview

This RFC defines edge servers filled before evening (LLD1) and three control regions, each sized for half the calls, that rank them. NFR3 and NFR4 rest on LLD1's links and spare room; a title at one site lacks NFR4 (FR4).

*Diagram: players calling three regions, streaming from a provider's or linked full site; servers reporting to every region; both stores; the durable store filling sites.*

Deep dives: Placement and Fill (locality), Steering and Failover (failures).

### API

Players try regions in turn, moving on after 1 s, `421` or `503`, then jittered back-off. Repeats are safe.

- `POST /v1/plays`, `play_id`, profile, title, formats (FR1): signed 12-hour grant, ranked servers and the versions each holds, position, `started_at`; `403` and reason; `409 FULL` (EC1); `421`, not open here yet (EC2); `503 NO_POSITION`. With `without_position`: position `unknown`.
- `POST /v1/plays/{id}/reports`, every 45 s, pause, un-pause, seek, stop: `started_at`, `seq`, position, `unpaused_seconds_ago`, `tried`, `position_unseen`. Returns `started_at`, servers, any unseen position.
- `GET /files/{id}/{segment}` on edge servers, which verify grants: segment, quality cap; `403` expired (EC5); `404`; `409 FULL`.
- `PUT /v1/titles/{id}`: files, checksums, release times by country; `409` if pulled or changed.
- `PUT`, `DELETE /v1/titles/{id}/releases/{country}`: last accepted wins; `409` once released.
- `POST /v1/titles/{id}/pull`: countries.
- `GET /v1/titles/{id}`: pull progress; by country, forecast share checked copies cover (FR4).
- `PUT`, `DELETE /v1/drains/{target}` (FR5): `409 NO_ROOM`. `GET /v1/drains?after=`: 100 a page.

### Data model and storage

Access patterns: a title's rights, one position.

```text
titles     title_id: files, checksums
releases   title_id, country: release_at, placed, pulled_at
drains     server or site
positions  profile_id, title_id: {play_id, position}, stamp (started_at, seq)
plans      member_id: last answer, answered_at
```

The first three can't fork: CockroachDB, a SQL database, commits by majority across regions (NFR4). The rest may lag: Cassandra, a key-value store, writes in any region, and the highest stamp wins (FR3).

### Play and positions

Country comes from the address (LLD2). No plan answer in 150 ms: a last "yes" under 24 hours old passes (EC3). DRM keys need a grant and end with it (EC5).

No position in 100 ms, or a store known down: `503`, since starting at zero would overwrite it. Once every region in reach says so, the player repeats the Play with `without_position`, which writes nothing (FR1). It starts from the place it remembers, else zero, and says so. Its reports, marked `position_unseen`, aren't saved until the player has offered the old position.

`started_at` is the region's clock less `unpaused_seconds_ago`, so a delayed un-pause can't outrank a newer viewing. 45 s between reports leaves 15 for copying (FR3).

```mermaid
sequenceDiagram
    participant P as Player
    participant R as Play server, nearest region
    participant E as Entitlement
    participant S as Position store
    participant D as DRM service
    participant H as Edge server
    P->>R: POST /v1/plays
    par
        R->>E: plan of this member?
        E-->>R: yes (or no answer in 150 ms: last yes, under 24 h old)
    and
        R->>S: position of this profile and title
        S-->>R: position (none in 100 ms: 503, next region)
    end
    R->>R: country from address, rights open?, rank servers
    R->>S: new viewing, stamp (started_at, 0)
    R-->>P: grant, servers and the versions each holds, position
    par
        P->>D: grant
        D-->>P: key, ends with the grant
    and
        P->>H: first segment, about 1 Mbps, with the grant
        H-->>P: segment, quality cap
    end
    loop every 45 s, and on pause, un-pause, seek, stop
        P->>R: report (started_at, seq, position)
        opt un-pause
            R->>R: started_at = now less unpaused_seconds_ago
        end
        R->>S: write with stamp (started_at, seq), highest wins
        R-->>P: started_at, fresh servers
    end
```

```mermaid
sequenceDiagram
    participant M as Member
    participant P as Player
    participant R as Play servers, any region
    participant S as Position store
    Note over R,S: positions unreachable in every region
    loop each region in turn
        P->>R: POST /v1/plays
        R-->>P: 503 NO_POSITION, at once
    end
    P->>R: POST /v1/plays, without_position
    R-->>P: grant, servers and the versions each holds, position unknown (nothing written)
    P->>M: starts from the place this device remembers, else zero, and says so
    P->>R: report, position_unseen
    R-->>P: fresh servers (nothing saved)
    Note over R,S: positions reachable again
    P->>R: report, position_unseen
    R->>S: old position?
    S-->>R: old position
    R-->>P: old position (nothing saved)
    P->>M: resume from there instead?
    P->>R: report, mark dropped
    R->>S: write with stamp (started_at, seq), highest wins
```

### Rights

Play servers hold all rights in memory, complete up to time R. A title is open if due 1 s before R, not pulled, and `placed`: a site serving the country held every file (FR4). Releases change only before they're due, so nothing opens early (NFR5).

Once R is 30 s old, servers read by majority. Failing that, a cut-off region for 24 hours starts what was open at R, answering other Plays `421` (EC2).

```mermaid
sequenceDiagram
    participant C as Content team
    participant DB as Rights store, majority of 3 regions
    participant A as Play server, connected region
    participant X as Play server, cut-off region
    participant P as Player
    Note over DB,X: title T is due at 20:00:00
    C->>DB: 19:59:50, move T to 21:00
    DB->>DB: 19:59:50 is before the release: commit
    DB-->>C: accepted
    DB-->>A: change, then R = 20:00:02
    Note over X: link lost, R stays at 19:59:40
    P->>X: 20:00:05, Play T
    Note over X: due, but not open at R
    X-->>P: 421, next region
    P->>A: Play T
    A-->>P: 403 NOT_RELEASED, 21:00
    C->>DB: later, pull T
    DB-->>C: accepted, in force in no region yet
    DB-->>A: pull, then R past it: refused here from now on
    Note over X: link back, R catches up past the pull
    DB-->>C: in force everywhere, once every region's R has passed it
```

### Placement and Fill

One leased controller plans each server's files:

```text
plan   need = a file's forecast peak Gbps at this site
  1. Need over 2% of a server: a copy on every server (NFR1).
  2. Others by need per byte: one copy, by consistent hashing of the
     title, until full. Full sites take every file.
  3. Any version brings its title's lowest quality (FR2).
fill   nightly, most need per byte first
  4. From the same site, else a full site. Ten seeds read the store (LLD3).
  5. MISSING, FILLING, VERIFIED by checksum, LEAVING.
     Only VERIFIED is advertised; damaged copies return to MISSING.
  6. A server with no viewers: uncapped, paused at peak, listed once
     filled.
  7. Before all, at peak too: any country's due or released titles
     under two sites (FR4), 8 minutes a title-hour.
hits   every minute
  8. Rerun 1 on live need, copying at once, watched episodes first,
     within EC4's hour.
```

**Pros:** linked full sites serve misses: 98% stays local, 3 points over NFR3. **Cons:** a wrong forecast costs an hour's quality; refills load their sources.

```mermaid
sequenceDiagram
    participant K as Placement controller
    participant O as Durable store
    participant F as Full site (ten are seeds)
    participant S as Server A, provider's site
    participant T as Server B, same site
    participant R as Every control region
    K->>F: target list
    K->>S: target list, ranked
    K->>T: target list, ranked
    F->>O: new files, seeds only
    O-->>F: segments, then checksum
    F-->>F: other full sites copy from seeds,<br/>a due title's second site first, at peak too
    F->>R: VERIFIED
    S->>F: fetch a file, off-peak
    F-->>S: segments, then checksum
    S->>R: VERIFIED, advertised from now on
    T->>S: fetch the same hot file
    S-->>T: segments, then checksum
    T->>R: VERIFIED
    Note over S: dies, and is replaced by an empty server with no viewers
    S->>T: files this site holds, no nightly cap, paused at peak
    T-->>S: segments, then checksum
    S->>F: the rest, no nightly cap, paused at peak
    F-->>S: segments, then checksum
    S->>R: all VERIFIED, listed again
```

### Steering and Failover

The rules:

```text
region  home = this viewer's site if none were down or full.
        List five servers and their versions: up to two at
        the best site, the rest elsewhere, drawn by room at the
        lowest quality, L.
        Offer versions held at two listed sites, L always, and all of
        a title at one site (FR4).
server  C capacity, h home streams averaging r, g guests,
        owed = most streams another site's loss sends here.
        guest cap = max(L, (C-h*r)/g)
        home cap = (C-g*L)/h, once guests are at L
        moved stream enters if (h+g+1)*L<=C
        new Play enters if (h+g+owed+1)*L<=C
player  best offered version under the cap and measured rate
        (FR2, NFR2).
        No byte for 3 s, or under L: next holder of L, then climb.
        No byte for 2 s: next site's. FULL or 404: next at once.
        List used up: ask a region, which refuses if no site has room.
```

**In time.** Waits of 3 s and 2 s, then 4 seconds of video at 1 Mbps, 2 s: 7 of NFR4's 10.

**No spread.** No server admits past C (EC1); `owed` keeps new Plays out of running streams' room (LLD1).

**Refresh.** Servers report copies and load to every region each 5 s; silent for 15, they leave lists.

**Drain.** One transaction checks drained streams fit at L on their titles' other holders; a title's only holder can't drain (FR5).

**Pros:** surviving needs no region. **Cons:** guests stay low until lists refresh.

```mermaid
sequenceDiagram
    participant P as Player, 10 s of video held
    participant A as Server 1, home site, holds all versions
    participant B as Server 2, home site, holds all versions
    participant F as Server 3, linked full site, holds all versions
    participant R as Control region
    P->>A: next segment
    Note over A,B: the whole site dies
    Note over P,A: 3 s without a byte
    P->>B: same segment, lowest quality
    Note over P,B: 2 s without a byte
    P->>F: same segment, lowest quality, moved
    alt room at the lowest quality
        F-->>P: segment and guest cap, about 7 s in
    else full
        F-->>P: 409 FULL, try the next site at once
    end
    Note over R: site silent for 15 s, dropped from new lists
    P->>R: report, servers tried
    R-->>P: fresh servers, and the versions each holds
```

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Control region
    participant DB as Rights store
    participant A as Server being drained
    participant P as Player
    O->>R: PUT /v1/drains/A
    R->>R: do A's streams, and other drains', fit at L<br/>on other servers holding their titles?
    alt they don't fit, or A is a title's only holder
        R-->>O: 409 NO_ROOM
    else they fit
        R->>DB: save the drain, unless another landed meanwhile
        R-->>O: accepted
        DB-->>R: every region drops A from its lists
        R-->>A: draining, on its next report
        P->>A: next segment
        A-->>P: segment, and move away
        P->>P: next server listed with this version, picture unbroken
    end
```

## Alternatives Considered

### Placement and Fill

**Chosen:** Files pushed off-peak by forecast.

- **Fetch on first miss.** Pro: no forecast. Con: copies arrive during the first evening, unchecked before release (FR4).

### Steering and Failover

**Chosen:** Regions rank, servers cap, players move.

- **Regions move every stream.** Pro: best balance. Con: a dead server's streams wait for a region (NFR4).

### Data model and storage

**Chosen:** CockroachDB for rights, Cassandra for positions.

- **Cassandra for both.** Pro: one database, writable anywhere. Con: a region can't tell it missed a postponement (NFR5).
- **No Play without a position.** Pro: every viewing is saved. Con: a failed store stops every Play (FR1).

## Failure Modes and Observability

Five modes matter:

- **A server or site dies.** Viewers spread, at lower quality (EC1), or stop without a holder (FR4). A five-server full site lacks a fifth of its files until refilled.
- **A region dies or slows.** Players move on; a minute's 280,000 held-back Plays clear in 18 s (NFR4).
- **The rights store is out of reach.** R stops (EC2).
- **The forecast is wrong.** Hot files spread (EC4).
- **Entitlement, DRM or positions are slow or down.** A "yes" stands (EC3); without DRM, nothing starts (LLD2); without positions, viewings go unsaved and miss FR3.

Metrics that track:

- Local share, stalls, start time, sites' room at L.
- Age of R; due titles under two sites; Plays without positions.

## Open Questions

1. **How is viewing spread?** Current design: assumed exponent 1. At 0.8, links carry 73 Tbps.
2. **Does 98% of viewing link to a full site?** Current design: assumed. Under 95, NFR3 fails.
3. **How long may a pulled title's viewing go on?** Current design: assumed 12 hours; else grants shorten.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Edge server | Caps, grants (NFR4, EC1, EC5). | none |
| 2 | Player | Quality, moves (FR2, NFR2). | Task 1 |
| 3 | Rights | Store, cut-off drill (FR4, NFR5, EC2). | none |
| 4 | Placement | Plan, fills (NFR1, NFR3, EC4). | Task 1, **forecast** (external, daily) |
| 5 | Play and steering | Lists, drains, stamps (FR1, FR3, FR5, EC3). | Tasks 1, 3, **DRM, entitlement** (external, APIs) |

## Appendix

**Time to a picture** (NFR2), on 10 Mbps, trips assumed: Play 0.3 s + trip 0.15 s, then key and server connection side by side 0.4 s, then 4 s of video at 1 Mbps 0.4 s = 1.25 s. Three `NO_POSITION` refusals add 0.15 s each: 1.7 s.

**Oldest position after losing a region** (NFR4): lost report 45 s + successor 45 s + failover and copying 10 s (assumed) = 100 s.

**Fill tree.** 100 new title-hours a day (assumed) × 18 GB = 1.8 TB. Ten seeds take it in 6 h: 6.7 Gbps from the store, not 900. A full site's five servers take 360 GB each.

**Hot files.** In a simulated 20-server site, half its streams on one title, step 1 copied 35 files and left the busiest server 24% above average. Single copies needed 7.9 servers' capacity on one.

**A site of 112,000 streams dies.** One full-site server, 70% busy, has 60 Gbps spare: 0.54 Mbps a guest.

**At double the load** links to full sites fill first: 70 Tbps of misses.

**Minor rivals.**

- Idle reserves: no quality drop, but idle hardware.
- Anycast, the network's nearest site: any player works, but it ignores load, so a dead site swamps one neighbour (EC1).
- Server lists without versions: smaller answers, but colder files have one copy a site, so a move can meet only `404`s (FR2, NFR4).
- Hashing files, not titles: evener load, but changing quality can change servers (FR2).
- Opening only at two sites: NFR4 always holds, but late releases wait longer (NFR5).
- One fill cap for all: spares sources, but see Fill.
- CockroachDB for positions: one database, but each of 1.3 million reports a second (50 million ÷ 45 s × 1.2) waits on a second region.

## References

- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md), closed timestamps, the promise behind R.
- [CockroachDB: Changefeed Messages](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/changefeed-messages.md), the resolved timestamps that carry R.
- [CockroachDB: Multi-Region Survival Goals](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/multiregion-survival-goals.md), three regions outliving the loss of one.
- [Cassandra: Dynamo](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/doc/modules/cassandra/pages/architecture/dynamo.adoc), highest timestamp wins, in any region.
- [hls.js: content steering](https://github.com/video-dev/hls.js/blob/2655911e99e8298fc8a28688c9f08e57976c9149/src/controller/content-steering-controller.ts), a player that follows a refreshed server ranking and moves on errors.
- [Open Connect Overview](https://openconnect.netflix.com/Open-Connect-Overview.pdf), Netflix's own edge servers; not opened.
- [Fill patterns](https://openconnect.zendesk.com/hc/en-us/articles/360035618071-Fill-patterns), off-peak fills from peers first; read as a search excerpt.
- [Follower reads](../../concepts/follower-reads.md), the concept note on closed timestamps.
- *System Design Interview*, vol. 1, the consistent hashing and YouTube chapters.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 250 Tbps at peak | NFR1: 50M streams × 5 Mbps | assumed |
| 22% of files draw 86% of viewing at exponent 1, 71% at 0.8, 96% at 1.2; 35, 73 and 11 Tbps miss | 120 ÷ 540 TB; harmonic sums over 30,000 title-hours, run 12/30/26: `s 0.8 share 0.707 miss 73.3`, `s 1.0 share 0.862 miss 34.6`, `s 1.2 share 0.955 miss 11.3` | assumed (exponent and 120 TB are) |
| A server holds 120 TB and serves about 200 Gbps | `design-doc/netflix/scoping.md` Evidence, [4] there, a search excerpt | assumed |
| Servers fill at up to 300 Mbps in an off-peak window, from peers first | [Fill patterns](https://openconnect.zendesk.com/hc/en-us/articles/360035618071-Fill-patterns), search excerpt 12/30/26 (peer order); host blocked, page not opened. The rate is scoping [3], also an excerpt | assumed |
| Netflix ranks three or more servers per client from route announcements | [Network configuration](https://openconnect.zendesk.com/hc/en-us/articles/360035533071), search excerpt 12/30/26; page not opened. Precedent only | assumed |
| 810 GB a server a night; 900 Gbps for 3,000 | 300 Mbps × 21,600 s ÷ 8; 3,000 × 300 Mbps (one server a site) | assumed |
| 28,000 streams a server at 70% busy, 400,000 at the lowest quality | 200 Gbps × 0.7 ÷ 5 Mbps; 200 Gbps ÷ 0.5 Mbps; no row sets 0.5, and D1 in `loop.md` accepts it as an assumption; at 1 Mbps, room halves | assumed |
| An empty server takes 148 nights under the nightly cap, 27 hours at 10 Gbps | 120,000 GB ÷ 810 GB; 120 TB × 8 ÷ 10 Gbps = 96,000 s = 26.7 h of filling, pauses at peak not counted; 10 Gbps is D1's guess, 5% of a 200 Gbps source; measure in Task 4. D1's 37 days is 300 Mbps around the clock | assumed |
| A five-server full site loses a fifth of its files' local copies with one server | five servers, one copy of each file outside step 1; the four left hold 480 TB, under the catalog's 540 | assumed |
| 70 Tbps of misses at double the load | 2 × 35 Tbps | assumed |
| 6.7 Gbps from the store, 360 GB a server at a full site | 10 seeds × 1.8 TB × 8 ÷ 21,600 s; 1.8 TB ÷ 5 servers (540 ÷ 120 = 4.5); 100 new title-hours a day is `scoping-interview.md` F5 | assumed |
| First picture in 1.25 s | arithmetic in the Appendix; trips assumed; measure on the reference device in Task 2 | assumed |
| 1.3 million reports a second | NFR1: 50M ÷ 45 s = 1.11M × 1.2; the 20% is `scoping-interview.md` 1.13 | assumed |
| A 60 s report interval would miss FR3 | FR3's 1 minute less any copying or retry time leaves nothing at 60 s | inferred |
| Three regions, each half of all calls | NFR4 (lose one) and EC2 (most of all regions) force at least three; two survivors carry 30,000 | inferred |
| Hot-file step: 35 files, busiest server 24% above average, 12% when each file is hashed alone; single copies need 7.9 servers' capacity | simulation rerun 12/30/26 with titles hashed whole, 20 servers, one title-hour half the streams, the rest Zipf 1 over 30,000 title-hours in five versions (45, 25, 15, 10, 5%), 20 random placements, worst taken: by title `1.235`, `7.86`; by file `1.118`, `5.19` | assumed (the split and curve are) |
| At five servers the busiest is 21% above average, at 85% of capacity | same simulation, 5 servers, 70% busy: `1.207`, `0.84` | assumed |
| A flat list can answer `404` on a move | steps 2 and 3 keep one copy of a colder file a site, and versions are separate files | inferred |
| Every version offered, and the lowest always, can have holders at two listed sites | full sites hold every file; the exception is a title at one site only, which FR4, as amended 12/30/26, lets stop with its server or site; it is offered in every version, since `placed` means that site held every file | inferred |
| A title's second site takes 8 minutes a title-hour, at peak too | 18 GB × 8 ÷ 300 Mbps = 480 s; the sender gives up 0.3 of 200 Gbps, 0.15%; D2 in `loop.md` asks for it before any other fill. If no holder is left, a seed reads the store again at the same rate | assumed (the rate and 18 GB are) |
| Room for a drain counts only on other holders of what the drained viewers watch, so a title's only holder is refused | FR5's "wouldn't fit elsewhere": a server without the title answers `404`; step 2 keeps one copy of a colder title a site. Step 7 ends the refusal once a second site holds the title | inferred |
| Refusing at once keeps an outage of positions within the regions' room | 14,000 usual Plays a second × (3 refusals + 1 repeat) = 56,000 calls, over the 45,000 three regions can do in full; only 14,000 of them do the full work | assumed (usual peak is) |
| Three refusals leave the first picture at 1.7 s | 1.25 + 3 × 0.15 s, connections to other regions already open; measure in Task 5 | assumed |
| A site's hot files are at most 35 per server | 70% of capacity ÷ 2% of a server | inferred |
| 98% of viewing can be local, 3 points for spills | LLD1's 98% less NFR3's 95%; a linked full site counts as local by NFR3's wording | inferred |
| Seven title-hours in the hour | 18 GB × 8 ÷ 300 Mbps = 480 s; 3 min + 7 × 8 min = 59 min | assumed |
| No new write commits at or below a closed timestamp, also after a leaseholder change | [transaction-layer.md, lines 124 to 132](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md?plain=1#L124-L132) | observed |
| A resolved timestamp guarantees no unseen earlier change | [changefeed-messages.md, line 188](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/changefeed-messages.md?plain=1#L188) | observed |
| The database outlives a region with at least three regions, at the cost of a cross-region trip per write | [multiregion-survival-goals.md](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/multiregion-survival-goals.md) | observed |
| A node whose clock drifts from half the others crashes, so R is within the allowed offset, under the 1 s margin | [transaction-layer.md, line 96](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md?plain=1#L96); the default offset of 500 ms is from memory | assumed |
| A change can check its own commit time against `release_at` | from memory: `cluster_logical_timestamp()`; settle with a test in Task 3 | assumed |
| Nothing opens early | a change needs commit time c < old `release_at`; a title opens at R > `release_at` > c, and R means c has arrived | inferred |
| Cassandra keeps the highest timestamp and accepts one the caller sets | [dynamo.adoc, lines 268 to 279](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/doc/modules/cassandra/pages/architecture/dynamo.adoc?plain=1#L268-L279); [dml.adoc, line 422](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/doc/modules/cassandra/pages/developing/cql/dml.adoc?plain=1#L422) | observed |
| Its guardrail on future timestamps is off by default, so the packed stamp is accepted (64 bits: 42 of `started_at` in ms, 21 of `seq`) | [cassandra.yaml, line 2435](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/conf/cassandra.yaml#L2435), commented out; 1.8e12 ms × 2^21 = 3.8e18, under 9.2e18 | observed, arithmetic |
| After a cut over 3 hours, stored hints aren't enough and regions need a repair pass | [cassandra.yaml, line 80](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/conf/cassandra.yaml#L80), `max_hint_window: 3h` | observed |
| A stock player waits 10 s for a first byte, so ours needs shorter limits | [hls.js config.ts, line 600](https://github.com/video-dev/hls.js/blob/2655911e99e8298fc8a28688c9f08e57976c9149/src/config.ts#L600), `maxTimeToFirstByteMs: 10000` | observed |
| A player can follow a refreshed ranking and drop a failing server by itself | [content-steering-controller.ts](https://github.com/video-dev/hls.js/blob/2655911e99e8298fc8a28688c9f08e57976c9149/src/controller/content-steering-controller.ts) | observed |
| A move takes about 7 s at worst | 3 + 2 + 4 s × 0.5 Mbps ÷ 1 Mbps = 7 s, connection trips left out; measure in Task 2 | assumed |
| 0.54 Mbps for each of 112,000 guests | (200 − 28,000 × 5 Mbps = 60 Gbps) ÷ 112,000 | assumed |
| Held-back plays clear in 18 s | 14,000 ÷ 3 × 60 s = 280,000; ÷ (30,000 − 14,000) = 17.5 s | assumed |

## Revision log

- R0: first draft, deep dives on Placement and Fill and on Steering and Failover.
- C1: positions no longer stop Plays: `503 NO_POSITION` from every region the player can reach, then `without_position`, nothing saved until the old position is read and offered (API, Play and positions with a new diagram, Alternatives, Failure Modes). Listed servers name the versions they hold, versions offered have holders at two listed sites, and colder files are hashed by title (API, Play diagram, Placement and Fill, Steering and Failover, Appendix). A server with no viewers fills without the nightly cap, pausing at peak, and is listed once filled (Estimates, Placement and Fill, Failure Modes, Appendix). Conflict: "always the lowest quality at two or more sites" can't hold for a title released on FR4's floor of one full copy, so it is listed from its one site, and NFR4 fails for its viewers if that site dies before a second copy lands. For the word budget: the anycast rival and the report rate moved to the Appendix, the hot-title estimate was cut (Hot files in the Appendix covers it), the 0.5 Mbps question moved to Evidence, and rights, steering and drain prose that the diagrams repeat was trimmed. Evidence updated.
- C2: FR4 carries the amended row of 12/30/26, which closes C1's conflict. A due or released title under two sites gets its second site before any other fill, at peak too, about 8 minutes a title-hour (Placement and Fill with its diagram, Evidence). The drain check counts room only on other holders of the drained viewers' titles, so a title's only holder can't be drained (Steering and Failover with the drain diagram, Evidence). The stated limit follows the row: a title at one site isn't covered by NFR4 (Overview), its viewers stop if no holder is left (Failure Modes), the metric counts due titles under two sites (Metrics), and opening only at two sites is a minor rival (Appendix). Also fixed: a title at one site is offered in every version, where the rule as written left it only the lowest (Steering and Failover). For the word budget, with no change of meaning: Estimates, Play and positions, Rights and the `*Diagram:` brief were tightened, the "seven title-hours" bound gave way to the rate in step 7, and the 12% figure for hashing files stays in Evidence only. No endpoint, entity, key or store changed.

## Objection responses
