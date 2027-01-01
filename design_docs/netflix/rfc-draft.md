# RFC: Netflix

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing runs today: files sit in one distant store (LLD3).

## Problem Statement

Video fetched on demand crosses other networks at peak. The forcing question is how to put the right files near viewers early and keep streams alive through failures.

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

Inputs are assumed.

- **Misses.** A 120 TB server holds 22% of titles, 86% of viewing (Zipf exponent 1). The other 14% × 250 = 35 Tbps crosses links from "full sites", which hold every file. So files go early.
- **Room.** 200 Gbps carries 28,000 streams at 70% busy, 400,000 at L (the lowest quality, 0.5 Mbps). So quality drops first.
- **Reports.** 50 million ÷ 45 s × 1.2 = 1.3 million a second, each a position write and a ranking. With one region lost, the others rank 670,000 each and store every report three times: 350 nodes at 11,500. Reports size regions.

## Proposed Solution

### Overview

This RFC defines edge servers filled before evening (LLD1) and three control regions that rank them. NFR3 and NFR4 rest on LLD1's links and spare room; a title at one site lacks NFR4 (FR4).

Data paths:

```mermaid
flowchart TB
  source[("Durable store")]:::external
  team(["Content team, operators"]):::external

  subgraph edge [Edge sites]
    full("Full sites<br/>hold every file")
    local("Providers' own sites<br/>hold popular titles")
  end

  subgraph regions [Control regions ×3]
    controller("Placement controller<br/>one, leased")
    play("Play servers<br/>rights in memory")
    rights[("Rights store<br/>CockroachDB")]:::store
    positions[("Position store<br/>Cassandra")]:::store
  end

  players(["Players"]):::external

  source ==>|new files| full
  team -->|releases, drains| play
  full ==>|nightly fill| local
  controller -->|files to hold| edge
  edge -->|room, titles held| play
  full ==>|the rest| players
  local ==>|most streams| players
  play <-->|reports, ranked servers| players
  play <-->|titles, rights| rights
  play <-->|positions| positions

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style regions fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style edge fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers. **Green:** stores. **Gray:** external. **Thick:** video.

Deep dives: Placement and Fill (locality), Steering and Failover (failures).

### API

Players try regions in turn, after 1 s, `421` or `503`, then jittered back-off. Repeats are safe.

- `POST /v1/plays`, `play_id`, profile, title, formats (FR1): signed 12-hour grant, versions, servers with site ranks, position, `started_at`; `403` and reason; `409 FULL` (EC1); `421` (EC2); `503 NO_POSITION`. With `without_position`, once all refuse: position `unknown` (FR1).
- `POST /v1/plays/{id}/reports`, every 45 s: `started_at`, `seq`, position, `unpaused_seconds_ago`, `tried`, `position_unseen`. Returns `started_at`, servers, unseen position.
- `GET /files/{id}/{segment}` on edge servers, which verify grants; `backup`, the first listed server at another site; `moved`, after a server failure: segment, quality cap; `403` expired (EC5); `404`; `409 FULL`.
- `PUT /v1/titles/{id}`: files, checksums, release times by country; `409` if pulled or changed.
- `PUT`, `DELETE /v1/titles/{id}/releases/{country}`: last accepted wins; `409` once released.
- `POST /v1/titles/{id}/pull`: countries.
- `GET /v1/titles/{id}`: pull progress; coverage by country (FR4).
- `PUT`, `DELETE /v1/drains/{target}` (FR5): `409 NO_ROOM`. `GET /v1/drains?after=`: 100 a page.

### Data model and storage

Access patterns: a title's rights, one position.

```text
titles     title_id: files, checksums
releases   title_id, country: release_at, placed, coverage, pulled_at
drains     server or site
positions  profile_id, title_id: {play_id, position}, stamp (started_at, seq)
plans      member_id: last answer, answered_at
```

The first three can't fork: CockroachDB, a SQL database, commits by majority across regions (NFR4). The rest may lag: Cassandra, a key-value store partitioned by profile, writes in any region; the highest stamp wins (FR3).

### Play and positions

No position in 100 ms: `503`, since zero would overwrite it.

`started_at` is the region's clock less `unpaused_seconds_ago`, so a delayed un-pause can't outrank a newer viewing. Reports 45 s apart leave 15 for copying (FR3).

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
        E-->>R: yes (or no answer in 150 ms: last yes, under 24 h old, EC3)
    and
        R->>S: position of this profile and title
        S-->>R: position (none in 100 ms: 503, next region)
    end
    R->>R: country from address (LLD2), rights open?, rank servers
    R->>S: new viewing, stamp (started_at, 0)
    R-->>P: grant, versions, servers and<br/>their sites' ranks, position
    par
        P->>D: grant
        D-->>P: key, ends with the grant
    and
        P->>H: first segment, about 1 Mbps, with the grant and backup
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
    R-->>P: grant, versions, servers, position unknown (nothing written)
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

Play servers hold rights in memory, complete up to time R. A title is open if due 1 s before R, not pulled, and `placed`: a site serving the country held every file (FR4). Losing or damaging the only full copy before release clears `placed`. `release_at` freezes once due, so nothing opens early (NFR5); `placed` can follow.

Once R is 30 s old, servers read by majority. Failing that, for 24 hours they start what was open at R, else answer `421` (EC2).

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
    Note over X: link lost, R stays at 19:59:30
    P->>X: 20:00:05, Play T
    Note over X: R is 35 s old, and a majority read fails:<br/>only what was open at R starts, and T wasn't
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

One leased controller plans files:

```text
plan   need = a title's forecast peak Gbps at this site
  1. Need over 2% of a server: a copy on every server (NFR1).
  2. Others by need per byte: one copy, consistently hashed, until full.
  3. Whole films and episodes, listed once every version is
     VERIFIED (FR2).
fill   nightly, 810 GB a server, most need per byte first
  4. Ten seeds read the store (LLD3).
  5. MISSING or damaged, FILLING, VERIFIED by checksum, LEAVING.
  6. Servers without viewers: uncapped, off-peak; if emptied,
     listed once filled.
  7. First, even at peak: any country's due or released titles
     under two sites (FR4), then damaged files.
live   every minute
  8. Rerun 1 on live need, copying at once, watched episodes first (EC4).
  9. Coverage by country, kept from submission until the title's first
     evening there ends: share of its forecast Gbps VERIFIED copies can
     serve beside other files (FR4).
```

**Pros:** 98% stays local (NFR3). **Cons:** a wrong forecast costs an hour's quality.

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
    F->>R: title VERIFIED, every version
    S->>F: fetch a title, every version, off-peak
    F-->>S: segments, then checksums
    S->>R: title VERIFIED, listed from now on
    T->>S: fetch the same hot title
    S-->>T: segments, then checksums
    T->>R: title VERIFIED
    Note over S: one file of a title fails its checksum
    S->>R: damaged: listed only while no whole copy has room,<br/>for the versions still sound
    S->>T: that file again, at peak too
    T-->>S: segments, then checksum
    S->>R: title VERIFIED, whole again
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
region  Viewer's order, fixed: its provider's sites, then linked
        sites, each by weighted hash, the rest as equals.
        home = its first with the title.
        List five servers: up to two at the first site with room, the
        rest elsewhere, if any (FR4), drawn by room at L:
        C/L-h-g-owed.
        No whole copy has room: list damaged ones, for the versions
        sound there (FR1). None suits the device: counts as failed (EC1).
server  C capacity, h home streams averaging r, g guests,
        owed = most streams any one other site's loss sends here.
        guest cap = max(L, (C-h*r)/g)
        home cap = (C-g*L)/h, once guests are at L
        moved stream enters if (h+g+1)*L<=C
        any other enters if (h+g+owed+1)*L<=C
link    room and rules repeat on each server's share of the viewer's
        link, split by streams plus owed; the lower wins.
player  best version under the cap and measured rate
        (FR2, NFR2).
        No byte for 3 s: next server, at L, then climb.
        1 s more: next site's. FULL or 404: next at once.
        404, none left: another version there.
        Under L: next site's, once.
        Two lists running put a higher-ranked site first: go there,
        unless left under L (NFR3).
        Neither counts as moved; if FULL, stay.
        List used up: ask a region.
```

**`owed`.** Every region sums servers' 5 s counts by `backup` into `owed` and link shares; servers obey the strictest answer, or the last.

**Drain.** One transaction checks its streams fit elsewhere at L (FR5).

**Pros:** nothing admits past capacity (EC1, LLD1), and a move takes 8.4 s and no region (NFR4). **Cons:** `owed` room refuses Plays; guests stay low until 95 s after a repair; refused under-L streams may stall (EC1).

```mermaid
sequenceDiagram
    participant P as Player, 10 s of video held
    participant A as Server 1, home site
    participant B as Server 2, home site
    participant F as Server 3, linked full site
    participant R as Control region
    loop every 5 s, every server to every region
        A->>R: copies, link capacity, streams by provider and backup
        F->>R: the same
        Note over A,R: each minute, streams by provider and title too
        R-->>F: owed (most streams one other site's loss sends here), link shares
    end
    P->>A: next segment, backup = Server 3
    Note over A,B: the whole site dies
    Note over P,A: 3 s without a byte
    P->>B: same segment, lowest quality, moved
    Note over P,B: 1 s more without a byte
    P->>F: same segment, lowest quality, moved
    alt room at the lowest quality, the owed room included
        F-->>P: guest cap, then the segment: 0.4 s to connect,<br/>4 s to load at L, so 8.4 s in all
    else full
        F-->>P: 409 FULL, try the next site at once
    end
    Note over R: a server silent for 15 s, as these are,<br/>is dropped from new lists
    P->>R: report, servers tried
    R-->>P: fresh servers
    Note over A,B: the site is back
    P->>R: its next reports, 45 s apart
    R-->>P: Server 1 first, in two lists running,<br/>its site ranked above Server 3's
    P->>A: next segment, entering as a new Play does
    alt room at the lowest quality beside owed
        A-->>P: segment and home cap
    else full
        A-->>P: 409 FULL, stay on Server 3 and try again after the next list
    end
```

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Control region
    participant DB as Rights store
    participant A as Server being drained
    participant P as Player
    O->>R: PUT /v1/drains/A
    R->>R: do A's streams, and other drains', fit at L on other<br/>servers holding their titles, and on the links to them,<br/>beside owed recounted without A?
    alt they don't fit, or A is a title's only holder
        R-->>O: 409 NO_ROOM
    else they fit
        R->>DB: save the drain, unless another landed meanwhile
        R-->>O: accepted
        DB-->>R: every region drops A from its lists, and leaves room<br/>for A's remaining streams out of new Plays' lists
        R-->>A: draining, on its next report: no stream enters now
        P->>A: next segment
        A-->>P: segment, and move away
        P->>P: next server listed, entering as a new<br/>Play does. If FULL, stays on A and tries the next
    end
```

## Alternatives Considered

### Placement and Fill

**Chosen:** Files pushed off-peak by forecast.

- **Push to full sites; providers' sites fetch on first miss.** Pro: no forecast per site. Con: before release those sites hold nothing. A hit needs 70 Gbps a server; links sized for misses carry 23, so coverage stops at a third, not 95% (FR4).

### Steering and Failover

**Chosen:** Regions rank, servers cap, players move.

- **A fixed reserve per server.** Pro: no `backup`, no sums. Con: the safe share is 25% between four linked sites, 86% behind a provider's only site, and shifts with drains. Too small strands viewers (NFR4); too big refuses Plays beside free room (EC1).

### Data model and storage

**Chosen:** CockroachDB for rights, Cassandra for positions.

- **Cassandra for both.** Pro: one database, writable anywhere. Con: a region can't tell it missed a postponement (NFR5).

## Failure Modes and Observability

Five modes matter:

- **A server, site or file fails.** A site's viewers spread; a server's mostly crowd its site, at lower quality beside free sites, until an operator drains it (EC1, FR5). Without a holder, they stop (FR4). On damaged copies, viewings may look worse throughout; refetches take about 8 minutes a title-hour.
- **A region dies or slows.** Players move on; 280,000 held-back Plays clear in 18 s (NFR4).
- **The rights store is out of reach.** R stops (EC2).
- **The forecast is wrong.** Hot files spread (EC4).
- **Entitlement, DRM or positions are slow or down.** A last "yes" under 24 hours old stands (EC3); without DRM, nothing starts (LLD2); without positions, viewings miss FR3.

Metrics that track:

- Local share, quality by site, stalls, start time, room beside `owed`, age of R; due titles under two sites; Plays without positions.

## Open Questions

1. **How is viewing spread?** Current design: assumed exponent 1. At 0.8, links carry 73 Tbps.
2. **Does 98% of viewing link to a full site?** Current design: assumed. Under 95%, NFR3 fails.
3. **How long may a pulled title's viewing go on?** Current design: assumed 12 hours; else grants shorten.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Edge server | Caps, grants (NFR4, EC1, EC5). | none |
| 2 | Player | Quality, moves; past 10 s, halve L's segments (FR2, NFR2, NFR4). | Task 1 |
| 3 | Rights | Store, cut-off drill (FR4, NFR5, EC2). | none |
| 4 | Placement | Plan, fills (NFR1, NFR3, EC4). | Task 1, **forecast** (external, daily) |
| 5 | Play and steering | Lists, drains, stamps (FR1, FR3, FR5, EC3). | Tasks 1, 3, **DRM, entitlement** (external, APIs) |

## Appendix

**Time to a picture** (NFR2), on 10 Mbps, trips assumed: Play 0.3 s + trip 0.15 s, then key and server connection side by side 0.4 s, then 4 s of video at 1 Mbps 0.4 s = 1.25 s. Three `NO_POSITION` refusals add 0.15 s each: 1.7 s.

**Oldest position after losing a region** (NFR4): lost report 45 s + successor 45 s + failover and copying 10 s (assumed) = 100 s.

**Fill tree.** 100 new title-hours a day (assumed) × 18 GB = 1.8 TB. Ten seeds take it in 6 h: 6.7 Gbps from the store, not 900.

**Hot files.** In a simulated 20-server site, half its streams on one title, step 1 copied 33 titles and left the busiest server 13% above average. With single copies, it needed 7.9 servers' capacity.

**At double the load** links to full sites fill first, at 70 Tbps, and are capped.

**Minor rivals.**

- Regions moving every stream: best balance, but a dead server's viewers await a region (NFR4).
- Anycast, the network's nearest site: any player works, but it ignores load, so a dead site swamps one neighbour (EC1).
- Placing versions singly: 1% more stays local, but quality changes can meet `404` (FR2).
- Returning to any site listed first: no ranks, but healthy streams hop between equals.
- Hashing files, not titles: evener load, but changing quality can change servers (FR2).
- Opening only at two sites: NFR4 holds, but late releases wait longer (NFR5).
- One fill cap for all: spares sources, but refilling a server takes 148 nights, not 27 hours at 10 Gbps.
- CockroachDB for positions: one database, but every report waits on a second region.
- No Play without a position: saves every viewing, but a failed store stops Plays (FR1).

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
| A server holds 120 TB and serves about 200 Gbps | `design_docs/netflix/scoping-record.md` Evidence, [4] there, a search excerpt | assumed |
| Servers fill at up to 300 Mbps in an off-peak window, from peers first | [Fill patterns](https://openconnect.zendesk.com/hc/en-us/articles/360035618071-Fill-patterns), search excerpt 12/30/26 (peer order); host blocked, page not opened. The rate is scoping [3], also an excerpt | assumed |
| Netflix ranks three or more servers per client from route announcements | [Network configuration](https://openconnect.zendesk.com/hc/en-us/articles/360035533071), search excerpt 12/30/26; page not opened. Precedent only | assumed |
| 810 GB a server a night; 900 Gbps for 3,000 | 300 Mbps × 21,600 s ÷ 8; 3,000 × 300 Mbps (one server a site) | assumed |
| 28,000 streams a server at 70% busy, 400,000 at the lowest quality | 200 Gbps × 0.7 ÷ 5 Mbps (NFR1's average); 200 Gbps ÷ 0.5 Mbps; no row sets 0.5, and D1 in `decisions.md` accepts it as an assumption; at 1 Mbps, room halves | assumed |
| An empty server takes 148 nights under the nightly cap, 27 hours at 10 Gbps | 120,000 GB ÷ 810 GB; 120 TB × 8 ÷ 10 Gbps = 96,000 s = 26.7 h of filling, pauses at peak not counted. A replaced server is listed only once wholly filled, since viewers would put it back under the cap (step 6); 10 Gbps is D1's guess, 5% of a 200 Gbps source; measure in Task 4. D1's 37 days is 300 Mbps around the clock | assumed |
| A five-server full site loses a fifth of its files' local copies with one server | five servers, one copy of each file outside step 1; the four left hold 480 TB, under the catalog's 540 | assumed |
| 70 Tbps of misses at double the load | 2 × 35 Tbps | assumed |
| 6.7 Gbps from the store | 10 seeds × 1.8 TB × 8 ÷ 21,600 s; 100 new title-hours a day is `scoping-interview.md` F5 | assumed |
| First picture in 1.25 s | arithmetic in the Appendix; trips assumed; measure on the reference device in Task 2 | assumed |
| 1.3 million reports a second; 670,000 in each region left after a loss | NFR1: 50M ÷ 45 s = 1.11M × 1.2; the 20% is `scoping-interview.md` 1.13; 1.33M ÷ 2, against 15,000 Plays (NFR1: 30,000 ÷ 2), so 44 to 1. At 0.1 ms a ranking (a guess) that is 67 cores a region; measure in Task 5 | assumed |
| 350 position-store nodes a region | every region holds every position, in three copies so a node's death loses none: 1.33M × 3 = 4M copy writes a second ÷ 11,500 = 348. The rate is Netflix's 2011 test, 1,099,837 client writes a second in three copies on 288 nodes (÷ 288 × 3 = 11,457), [seen as a search excerpt 12/30/26](https://purerom.blogspot.com/2011/11/benchmarking-cassandra-scalability-on.html); host blocked, page not opened. Newer hardware needs fewer; measure in Task 5 | assumed |
| `owed` makes any one site's loss fit at L | a server lets in a new Play only while (h + g + `owed` + 1) × L ≤ C, and one site's loss adds at most `owed`, since each stream names one `backup` at another site and `owed` is the largest sum over one site's streams. A server's loss is covered too: it sends no more than its site's. Counts are up to 5 s old, so an overshoot meets `409 FULL` and the next site on the list; a server past its room is drawn as nobody's `backup`, and lists refresh within 45 s. That enough backup room exists is LLD1's premise | inferred |
| A drain that ignores `owed` can leave no room; one that keeps it can't | simulation run 12/30/26, five sites of three servers, room for 1,000 streams each at L, filled to 80% streams plus `owed`, then one site drained and the worst next site loss taken: ignoring `owed`, a server ends at `1048` to `1061` of 1,000; keeping it, the check finds no room for `857` to `915` streams, so the drain is refused. At 62% both fit and nobody is refused, `888` to `891` with `owed` kept | observed (the simulation), its sizes assumed |
| Every region can compute `owed` alone | every server sends every region its own counts, so no region needs another's lists. With one region gone the others answer; with all gone, a server keeps its last. The strictest answer is the highest `owed` and the lowest link share, so a region missing some servers' reports can't loosen it | inferred |
| The 5 s reports are small | they are keyed by provider and `backup`, at most a few hundred rows a server; the counts by provider and title, at most 28,000 rows a server since each row needs a stream, go each minute: 50M ÷ 60 s = 830,000 rows a second into a region, at worst | assumed (rows a server) |
| `backup` and `moved` can't be used to fill a server | a grant counts once, so a false `backup` moves one stream's worth of `owed`, and a false `moved` takes one stream's room; no stream passes C | inferred |
| A full link behaves as a full server | the link's capacity K, read from the site's router so that a dead port counts, is split by streams + `owed` + 1; then a server's test on its share, (n + `owed` + 1) × L ≤ share, is the same as the link's, sum × L ≤ K. On a link, `owed` counts only that provider's streams. Checked on 10,000 random links of five servers, 12/30/26: `link split: server test == link test` | inferred, observed |
| No fixed reserve is safe and sparing at once: 25% is enough between four linked sites, 86% is needed behind a provider's only site | room 1,000 at L on each link, filled with new Plays until the rule refuses, then the worst site lost, run 12/30/26. The site inside a provider serves 86% and the one link behind it 14%, so its loss sends 86 ÷ 14 = 6.1 times the link's own streams. Reserve 25%: the link holds 750 and ends at `5357`; four linked sites hold 750 each and end at exactly `1000`. Reserve 86%: the link ends at `1000`, but each of the four refuses past `140` streams, though 750 are safe. `owed` gives 140 and 750 | observed (the simulation), its sizes assumed |
| A reserve set for each server every night doesn't fix it | drain the inside site of a provider with two linked sites: each link goes from 7 streams of its own and 43 owed (86%) to 50 and 50 (50%). Kept at 86%, it refuses the drained streams it has room for; set at 50%, it was short before the drain. Knowing the new share means adding up streams by `backup`, which is `owed` | inferred |
| Under L, a player goes to the next site, once | servers of a site share the viewer's link, so another there doesn't help; still under L at a second site, the viewer's own line is the cause, which NFR2 leaves out | inferred |
| A player under L enters as a new Play, never as `moved` | its server hasn't failed, and only NFR4's failures need the `owed` room: with N such movers let in as `moved`, up to N × L of that room is gone when a site dies, and home lines, which no failure bounds, set N. Under the new-Play test, `owed` still fits at L after each entry. Refused, it keeps its server, and its next report, at most 45 s away, brings a fresh list; a stall until then is EC1's exception to NFR2 | inferred |
| A hit needs 70 Gbps a server, links carry 23 | NFR1's half of a site's streams: 200 Gbps × 0.7 × 0.5; misses at 14 ÷ 86 × 140 Gbps = 22.8, 33% of 70. Assumes links sized for misses. Once fetched, a file crosses a link once, so links with room for a whole hit would make the rival work | assumed |
| Coverage counts room, not presence: what VERIFIED copies can serve beside other files, by server, then link | FR4's "cover 95% of its first evening's forecast demand": one full copy on a server with 60 Gbps spare, for a title forecast at 600 Gbps in that country, reads 10%. The controller computes it, since it holds the forecast, the copies and the capacities, and writes it to `releases` when it changes | inferred |
| Coverage is kept from submission until the title's first evening in a country ends, then cleared | FR4 asks for the first evening only. For every title and country it would be 30,000 × 190 = 5.7M rows to recompute each minute, up to 95,000 writes a second in a store that commits across regions; the window leaves 100 new title-hours a day (`scoping-interview.md` F5) × 190 × 8 days = 152,000 rows, up to 2,500 a second. 190 countries is D4's guess in `decisions.md`; 8 days is seven of lead plus the evening, a guess from files arriving "days early" (`scoping-interview.md` line 79). Older titles have step 8's rerun on live need | assumed |
| A 60 s report interval would miss FR3 | FR3's 1 minute less any copying or retry time leaves nothing at 60 s | inferred |
| Three regions, each able to take half of all calls and reports | NFR4 (lose one) and EC2 (most of all regions) force at least three; two survivors carry 30,000 | inferred |
| Hot files: step 1 copies 33 titles, busiest server 13% above average; single copies need 7.9 servers' capacity | simulation rerun 12/30/26 with titles placed whole, 20 servers, one title-hour half the streams, the rest Zipf 1 over 30,000 title-hours, 20 random placements, worst taken: `1.131`, `7.86`. Placing versions singly gave 35 files and `1.235`, as before. 33 title-hours × 18 GB = 594 GB on every server, 0.5% of 120 TB | assumed (the curve is) |
| At five servers the busiest is 7% above average, at 75% of capacity | same simulation, 5 servers, 70% busy: `1.073`, `0.75` | assumed |
| Placing titles whole costs at most a point of local bytes, and nothing the Estimates count | the 86% is a harmonic sum over whole title-hours. Placing the five versions singly by need per byte, simulated 12/30/26 over 30,000 title-hours with two assumed splits, keeps 87.2% and 86.8% of bytes local at 120 TB, but 4% of streams then want a version their site lacks of a title it holds | assumed (the splits are) |
| Any listed server can play any version the player is offered, so a list needn't name versions | a server is listed for a title only once every version of it is VERIFIED, so a change of quality never asks for a file the server isn't meant to hold, and a home, or the site a player goes back to, serves whatever it watches. This replaces D1's list of versions held (`decisions.md`), which was needed because a site could hold part of a title. A copy with a damaged file is the one exception, in the next row | inferred |
| A damaged file refuses no Play that a sound version could serve | D8 in `decisions.md`; FR1 excuses no such refusal: FR4 covers a server or site that fails, EC1 a lack of room. A server that finds a checksum wrong answers `404` for that file and says so in its next 5 s report, so regions know which versions each copy still has, with no new field. While a whole copy has room, only whole copies are listed, so nothing changes for a viewer but one `404` and a move. When none has, damaged copies are listed and Play returns the versions sound on at least one of them; if two copies lack different files, a `404` sends the player to the other. A player at its last listed server tries the title's other versions there, the next lower first, before it asks a region; there are five at most, so the tries end. If nothing there suits the device, the copy gives no room, so with no other holder the answer is EC1's `409 FULL` | inferred |
| A viewing begun on a damaged copy may look worse throughout; the refetch takes about 8 minutes a title-hour | versions come with Play, not with reports, so that viewing keeps its short list until the next Play, though the missing file is back sooner (R4-1); a Play after the refetch gets every version. 18 GB × 8 ÷ 300 Mbps = 480 s for every version of a title-hour, so one file takes less. Step 7 fetches it at once, at peak too, from another holder, or from the store through a seed when no sound copy is left; at 0.15% of a server's 200 Gbps it takes no room that matters | assumed (the rate and 18 GB are) |
| While a title's only other copy is damaged, NFR4 isn't promised to its viewers | the damaged copy isn't on the list, so it is nobody's `backup` and no `owed` room is kept there. FR4 lets a title's viewers stop until a second site holds a full copy, and a damaged one isn't full. A player whose only listed server dies asks a region and is then sent to the damaged copy, if it has room | inferred |
| Losing or damaging the only full copy before release makes the release wait; after it, the title stays open | D9 in `decisions.md`: a dead holder and a damaged copy both leave no full copy, which FR4 makes a release wait for. Clearing `placed` is a change to `releases` like any other: it commits only before `release_at`, so it can't close a title that opened. A holder counts as lost once silent for 15 s, as for lists. `placed` is set again when a full copy is back, after `release_at` too, which opens the title late and never early: the holder reports it VERIFIED, or step 7 has fetched another. Cost: a holder that goes silent just before the hour delays that release, an exception FR4 gives to NFR5. An accepted gap in FR4, not something FR4 permits (D11 in `decisions.md`): a loss in the last 15 s is noticed too late to clear `placed`, so the title opens when it should have waited, and its Plays are refused until step 7 has a copy back. Members see the same as for a loss just after release. A loss after release leaves viewers with no holder (FR4's exception to NFR4), and damage is handled by the listing rule | inferred |
| A title's second site takes 8 minutes a title-hour, at peak too | 18 GB × 8 ÷ 300 Mbps = 480 s; the sender gives up 0.3 of 200 Gbps, 0.15%; D2 in `decisions.md` asks for it before any other fill. If no holder is left, a seed reads the store again at the same rate | assumed (the rate and 18 GB are) |
| Room for a drain counts only on other holders of what the drained viewers watch, so a title's only holder is refused | FR5's "wouldn't fit elsewhere": a server without the title answers `404`; step 2 keeps one copy of a colder title a site. Step 7 ends the refusal once a second site holds the title | inferred |
| A drain is checked on links as on servers | each provider and title's streams on the target must fit at L on other holders, and through the links from those sites to that provider, beside `owed` on both; regions have the streams by provider and title, the copies and the links' capacity from the servers' reports. Without it, a provider's only site can be drained when its links are the limit: a server has room for 400,000 ÷ 28,000 = 14 times its evening's streams at L, while links sized for 14% misses at 70% busy have 5 × 0.14 ÷ 0.7 = 1 Mbps a viewer, room for twice at one linked site, and exactly once at two that back each other. Past that the drain is refused, not left unfinished | inferred; its sizes assumed |
| An accepted drain ends within 5 minutes | its streams' room is shown to exist, regions leave that room out of new Plays' lists, rerunning the check on every 5 s of counts, and a refused stream tries the next listed server with each segment and gets a fresh list, drawn by room on server and link, about six times in 5 minutes. Counts lag 5 s, so single refusals happen; measure in Task 5's drill | inferred |
| Refusing at once keeps an outage of positions within the regions' room | 14,000 usual Plays a second × (3 refusals + 1 repeat) = 56,000 calls, over the 45,000 three regions can do in full; only 14,000 of them do the full work | assumed (usual peak is) |
| Three refusals leave the first picture at 1.7 s | 1.25 + 3 × 0.15 s, connections to other regions already open; measure in Task 5 | assumed |
| A site's hot titles are at most 35 per server | 70% of capacity ÷ 2% of a server | inferred |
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
| A move takes 8.4 s at worst, 9.2 s after two refusals | 3 + 1 s of waiting + a 0.4 s connection (the trips of the Appendix's first picture) + 4 s of video × 0.5 Mbps ÷ 0.5 Mbps = 8.4 s, at the least rate a guest gets, L, on a server that is full. The second wait covers its own connection and first byte: the server sends the quality cap ahead of the video, so 1 s is over twice the 0.4 s assumed. Five servers listed, two at home, leave three to try, so at most two refusals of 0.4 s come first: 9.2 s. With the old second wait of 2 s that would be 10.2, past NFR4. Measure in Task 2. If it passes 10 s there, L's segments go from 4 s to 2: 2 s × 0.5 ÷ 0.5 Mbps saves 2 s, so 9.2 becomes 7.2, for twice the requests at L (D6 in `decisions.md`). LLD3's files never change once published, so this needs either a point every 2 s in L's files where a segment may start, which lets a server cut them shorter, or a new L version from the encoder; check which in Task 2 | assumed (trips and segment length are) |
| A guest gets at least L | the entry tests keep (h + g) × L ≤ C on the server and on its link share, and the guest cap is never under L. For scale, a site of 112,000 streams landing on one server 70% busy leaves 60 Gbps ÷ 112,000 = 0.54 Mbps each | inferred; its sizes assumed |
| Guests are low for up to 95 s after a repair | a returned server's report within 5 s, then two lists 45 s apart: 5 + 45 + 45 | inferred |
| Going back can't stall, flood or swing | the player asks for its next segment while the server it uses still serves it, so silence or `409 FULL` sends it back there; it enters under the new-Play test, so it can't use `owed` room; players report at their own times, so 112,000 return over 45 s, 2,500 a second; two lists running keep a site that comes and goes for under 45 s from pulling anyone; it goes only to a site ranked above its own in an order that doesn't change, so while no site fails or fills, each move is up and no player goes back and forth; and it never returns to a site it left under L, so a slow path to home can't send it back and forth. That last player stays remote until its next Play, at a rate under L. A site with no room isn't listed first, so a guest of a full site returns once it has room | inferred |
| Going to any site listed first makes healthy streams hop; one order of linked sites for a whole provider piles them on one site; an order hashed for each viewer does neither | simulation run 12/30/26: two equal linked sites, 28,000 streams each at 5 Mbps, 200 Gbps and room for 400,000 at L each, an hour a viewing, a list every 45 s, 3 hours. First place drawn by room, any site: `13.0` moves a viewing-hour. Drawn by room, only up a shared order: streams end at `53739/2261`, so `3.7` Mbps at the first site while the other idles. Only up a hashed order: `28497/27503`, `0.6` moves. Hashed order, and the first place goes to its first site with room, as the design has it: `28056/27944`, `0.0` moves | observed (the simulation), its sizes assumed |
| The order can be fixed and still fit the sites, several inside one provider too | a hash of the profile, weighted within each group by what each site can send this provider when whole, the lower of its servers and its link, so a planned change of capacity moves only that share of viewers. Simulation 12/30/26, two sites inside one provider with three servers and one, 112,000 streams at 5 Mbps: one order for all, small site first, leaves it `2.8` times its capacity in demand and `1.8` Mbps a stream while the large one idles; a weighted hash fills them to `0.7` and `0.69`. The hash ignores distance, so a viewer may be served across its own provider's network, which NFR3 counts as local; a provider that needs its nearest site used would have to tell us which addresses each site serves, and no row asks for it. Sites that are neither the provider's nor linked share one rank, so nobody moves between them. Each list carries its sites' ranks and the player keeps the rank its server came with. A viewer who changes network mid-play compares an old rank with new ones, so may stay remote until its next Play | inferred, observed (the simulation), its sizes assumed |
| Equal sites don't rebalance | an order that brings viewers back undoes any other spread within a few lists, so the hash sets the balance, for new Plays too: a new Play goes past its first site only when that has no room at L. So the viewers of a dead server stay at its site when another server there holds their title, as every server does for hot titles, and new Plays keep coming, all at lower quality until the site has no room at L; viewers of a title that server alone held at the site go to their next site, which is now their first with the title. The way out is the operator draining the weakened site, which FR5 allows when its streams fit elsewhere, and returning it once repaired (D7 in `decisions.md`); quality by site shows which one | inferred |
| Held-back plays clear in 18 s | 14,000 ÷ 3 × 60 s = 280,000; ÷ (30,000 − 14,000) = 17.5 s | assumed |

## Revision log

- R0: first draft, deep dives on Placement and Fill and on Steering and Failover.
- C1: positions no longer stop Plays: `503 NO_POSITION` from every region the player can reach, then `without_position`, nothing saved until the old position is read and offered (API, Play and positions with a new diagram, Alternatives, Failure Modes). Listed servers name the versions they hold, versions offered have holders at two listed sites, and colder files are hashed by title (API, Play diagram, Placement and Fill, Steering and Failover, Appendix). A server with no viewers fills without the nightly cap, pausing at peak, and is listed once filled (Estimates, Placement and Fill, Failure Modes, Appendix). Conflict: "always the lowest quality at two or more sites" can't hold for a title released on FR4's floor of one full copy, so it is listed from its one site, and NFR4 fails for its viewers if that site dies before a second copy lands. For the word budget: the anycast rival and the report rate moved to the Appendix, the hot-title estimate was cut (Hot files in the Appendix covers it), the 0.5 Mbps question moved to Evidence, and rights, steering and drain prose that the diagrams repeat was trimmed. Evidence updated.
- C2: FR4 carries the amended row of 12/30/26, which closes C1's conflict. A due or released title under two sites gets its second site before any other fill, at peak too, about 8 minutes a title-hour (Placement and Fill with its diagram, Evidence). The drain check counts room only on other holders of the drained viewers' titles, so a title's only holder can't be drained (Steering and Failover with the drain diagram, Evidence). The stated limit follows the row: a title at one site isn't covered by NFR4 (Overview), its viewers stop if no holder is left (Failure Modes), the metric counts due titles under two sites (Metrics), and opening only at two sites is a minor rival (Appendix). Also fixed: a title at one site is offered in every version, where the rule as written left it only the lowest (Steering and Failover). For the word budget, with no change of meaning: Estimates, Play and positions, Rights and the `*Diagram:` brief were tightened, the "seven title-hours" bound gave way to the rate in step 7, and the 12% figure for hashing files stays in Evidence only. No endpoint, entity, key or store changed.
- R1: all six objections accepted. `owed` is computed from each stream's `backup`, which players name in every segment request, and drains keep it (API, Steering and Failover with both diagrams, Play diagram). Links follow the servers' rules, and a player under L moves to the next site, once (Steering and Failover). Reports size the regions (Estimates). The placement rival is push to full sites with fetch on first miss (Alternatives Considered). Coverage counts room and is stored in `releases` (Placement and Fill, Data model and storage, API). The Rights diagram loses its link at 19:59:30. For the word budget, moved to the Appendix: the refill time and the rival that refuses a Play without a position. Now only in Evidence: the 300 Mbps × 6 h step, 8 minutes a title-hour, and the missing fifth of a five-server full site. Dropped: idle reserves as a rival, 360 GB a server in the fill tree, and refills loading their sources as a con of placement, which the fill-cap rival still names. What a player does after `without_position` is told by its diagram alone. changes confirmed: R1-1, R1-5
- C4: both gaps of D4 closed. A player under the lowest quality enters the next site as a new Play does, never as `moved`, and stays where it is if refused, so slow home lines can't use the room kept for a dead site; it may stall until its list refreshes (API, Steering and Failover, Evidence). Coverage is computed and stored only from submission until the title's first evening in a country ends, so older titles show none (API, Placement and Fill step 9, Evidence). For the word budget, with no change of meaning: the 15 s of silence that drops a server is told by the failover diagram alone, the drain's recount without its target by the drain diagram alone, and the video length behind a move's last 2 s by Evidence alone; Estimates, Play and positions, and step 8 lost a few words. Conflict with a requirement: none. No endpoint, entity, key or store changed.
- R2: all four objections accepted. The drain check covers the links to the other holders, and new Plays are kept off the room a drain was promised (Steering and Failover with the drain diagram, Evidence). A move is counted at one rate, L, with its connection: 8.4 s, after cutting the second wait from 2 s to 1 (Steering and Failover with the failover diagram, Evidence). A player goes back when two lists running put another site first, as a new Play enters (Steering and Failover with the failover diagram, Evidence). A fixed reserve per server is a rival with its kill reason (Alternatives Considered, Evidence). For the word budget: regions moving every stream moved to the Appendix's minor rivals; what servers report every 5 s, and each minute, is told by the failover diagram; the 112,000-stream example moved from the Appendix to Evidence; that coverage ends after the first evening is told by step 9 alone, that lists name versions by the API alone, and that a region refuses when no site has room by the API's `409 FULL`; a few words were trimmed in Play and positions, Rights, step 2 and Metrics. changes confirmed: R2-1, R2-2, R2-3
- C6: D6's gap closed, and its line for Task 2 added. A running stream goes back only when two lists running put first a site that ranks above its own in the viewer's fixed order: the provider's site, linked sites in one set order, the rest as equals (Steering and Failover with the failover diagram, Evidence). Two points go beyond D6's words. The order of linked sites is set by a hash for each viewer, not once for a provider: with one order for all, streams drift to the first linked site, and in a simulation it fell to 3.7 Mbps while its equal idled. And a list's first place is the first site in that order with room, where "the best site" was undefined, so a guest's return in 95 s holds between linked sites too; new Plays between equal sites therefore follow the hash, and go by room only once the first site has none. The player needs the rank, so a listed server carries its site's (API, Play diagram). Task 2 halves L's 4 s segments if a measured move passes 10 s, and Evidence says what that asks of the files (Work Breakdown, Evidence). For the word budget, with no change of meaning: that country comes from the address, and that a player refused by every region starts without a position, are told by the diagrams and the API; the parts of the 8.4 s by the failover diagram; which holders a drain is checked on by the drain diagram; L is named in Estimates. Conflict with a requirement: none. The rule C6 replaced, returning to any site listed first, is a minor rival, for which the rival without versions lost a few words that Evidence holds (Appendix). API: one field added to a listed server; no endpoint, entity, key or store changed.
- R3: all three objections accepted. Titles are placed whole, every version together, and a server is listed for one only once every version is VERIFIED, so home and the return hold for any version watched; a listed server no longer names its versions, and Play returns the versions once (API, both Play diagrams, Placement and Fill with its diagram, Steering and Failover with both diagrams, Estimates, Appendix, Evidence). A provider's own sites are ordered by weighted hash, as linked sites are (Steering and Failover, Evidence). A dead server's viewers mostly crowd its site until an operator drains it, and quality by site is a metric (Failure Modes and Observability, Evidence). In the Appendix, placing versions singly replaces the rival without versions, and the hot-file figures are rerun for whole titles. For the word budget: that equal sites don't rebalance is told by Failure Modes, no longer by Cons. Conflict with a requirement: none. changes confirmed: R3-1, R3-2
- C8: D8's correction made. A copy with a damaged file is listed when no whole copy has room for the viewer, and Play then returns only the versions still sound there; if none suits the device, that holder counts as failed and the Play is refused as in EC1 (Steering and Failover, Evidence). A player that meets `404` with no other server left tries another version on the same server before asking a region (Steering and Failover, Evidence). Damage to the only full copy before release clears `placed`, so the release waits (Rights, Evidence). The cost, a worse picture until the refetch, about 8 minutes a title-hour, is in Failure Modes and Observability. For that figure to hold, step 7 refetches damaged files right after the second-site copies, at peak too (Placement and Fill with its diagram). For the word budget, with no change of meaning: which peers a server fills from, and that a refilled server is listed again once filled, are told by the placement diagram alone; that a drain counts links and `owed`, by the drain diagram; that keys need a grant and end with it, and when reports are sent besides every 45 s, by the Play diagram; the refusal at once of a store known down, by the second Play diagram; that `421` means not open here yet, by Rights; the 150 ms limit on the plan's answer, by the Play diagram, with its 24 hours now in Failure Modes; that coverage counts links, and Task 2's segment lengths, by Evidence. Conflict with a requirement: none. No endpoint, field, entity, key or store changed.
- C9: D9's one wording made. Loss of the only full copy before release now clears `placed`, as damage does, so the release waits (Rights). Evidence says when a holder counts as lost, after 15 s of silence, what sets `placed` again, and the cost: a holder that goes silent just before the hour delays that release until a full copy is back, which FR4 allows. It also says what D9 doesn't: a loss in the last 15 s is noticed too late to delay the release. For the word budget, with no change of meaning: "finished" left Background, where LLD3 says it, and "the busiest hour" became "peak" (Problem Statement). Conflict with a requirement: none. No diagram, endpoint, field, entity, key or store changed.
- editorial: adopted with corrections: a viewing on a damaged copy may look worse throughout, not only until the refetch (R4-1, Failure Modes and Observability); `release_at` freezes once due and `placed` can follow (R4-2, Rights); step 6 lists an emptied server only once filled, and says "off-peak" for "paused at peak" (R4-3, Placement and Fill); the Play diagram cites EC3 (R4-4, Play and positions); three Evidence rows follow: the damaged copy's cost, the refill time with step 6's exception, and the only full copy, with `placed` set after `release_at` and the loss in the last 15 s before release, now worded as an accepted gap in FR4 (D11 in `decisions.md`). The rewrite itself had no drift. 1,500 words.
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 of 1,500 words. Edited: Overview, the `*Diagram:` line only.

## Objection responses

### Round 1

- R1-1 | accepted | Each segment request names its stream's `backup`, the first listed server at another site. Every 5 s each server sends its counts by `backup` to every region; any region sums them into `owed` and returns it, and a server keeps the strictest answer, or its last when no region answers. Lists are drawn by room net of `owed`. A drain is accepted only if its streams fit beside `owed`, recounted without the target, and drained streams enter under the new-Play rule, so only a `moved` stream, whose server failed, can use that room (API, Steering and Failover with both diagrams, Evidence).
- R1-2 | accepted | A link is now ruled like a server: its site's servers report its capacity and the streams on it, regions split the capacity over those servers, and each applies the same caps and entry tests to its share, the lower cap winning. A full link so lowers its viewers to L first, then answers `409 FULL`, and the next site is tried. A player under L skips the site's other servers, which share the link, and does so once (Steering and Failover, Appendix, Evidence).
- R1-3 | accepted | Reports are an estimate: 1.3 million a second, 670,000 to each region left after a loss, and 350 position-store nodes a region at an assumed 11,500 writes each. They size the regions; the rival in the Appendix no longer carries the arithmetic (Estimates, Data model and storage, Appendix, Evidence).
- R1-4 | accepted | The rival is now the strong form: push to full sites, fetch from them on first miss. It loses on FR4. Before release only full sites hold checked copies, and links sized for misses carry a third of a hit's demand, so coverage can't reach 95% (Alternatives Considered). Evidence says what would reverse it: links with room for a whole hit.
- R1-5 | accepted | Coverage is the share of a title's forecast Gbps in a country that VERIFIED copies can serve beside other files, by server, then link. The placement controller computes it every minute and stores it in `releases` (Placement and Fill step 9, API, Data model and storage, Evidence).
- R1-6 | accepted | The text stands and the diagram was wrong: the link is now lost at 19:59:30, so R is 35 s old at the Play, the majority read fails, and `421` follows (Rights).

### Round 2

- R2-1 | accepted | The check now needs room at L on the titles' other holders and on the links from them to the drained viewers' providers, beside `owed` on both; if links are short, the drain is refused. While an accepted drain empties, regions leave its streams' room out of new Plays' lists, and the draining server lets no stream in. Lists are drawn by room on the server and its link share, so a refused stream finds the room on a later list, within the 5 minutes (Steering and Failover with the drain diagram, Evidence).
- R2-2 | accepted | One rate now: L, 0.5 Mbps, the least a guest gets, so 4 s of video takes 4 s to load, plus 0.4 s to connect. With the old waits that is 9.4 s, and 10.2 after two refusals, so the second wait is 1 s, not 2: 8.4 s, and 9.2 after the most refusals a list allows (Steering and Failover with the failover diagram, Evidence).
- R2-3 | accepted | When two lists running put another site first, the player goes there at its next segment. It enters as a new Play does, not as `moved`, stays where it is if refused, and never returns to a site it left under L. Guests are home within 95 s of a repair, if there is room, and Cons says so (Steering and Failover with the failover diagram, Evidence).
- R2-4 | accepted | The rival is in Alternatives Considered. A reserve that is safe differs by server, 25% between four linked sites and 86% on the one link behind a provider's only site, and one drain changes it. A smaller one leaves a dead site's viewers no room (NFR4), a larger one refuses Plays beside free room (EC1). Evidence has the simulation, and why a share set nightly for each server fails too.

### Round 3

- R3-1 | accepted | Fixed at its cause rather than in the rule: a site no longer stores part of a title. Every film or episode is placed whole and a server is listed for it only once every version is VERIFIED, so home, the return and the backup are right for any version watched, and a list needn't name versions (Placement and Fill step 3 with its diagram, Steering and Failover with both diagrams, API, Play diagrams, Appendix, Evidence). Making home depend on the version was the other way. Lost because the version changes with the connection and the server's cap: at a full site a 4K viewer capped to HD goes home, climbs to 4K, which only the full site holds, is capped again, and so moves back and forth every two lists. Whole titles cost at most a point of local bytes, and the Estimates' 86% already counts them whole.
- R3-2 | accepted | A provider's own sites come first, ordered among themselves by the same weighted hash of the viewer as linked sites, so each takes its share by capacity: in a simulation, sites of three servers and one end 70% and 69% busy (Steering and Failover, Evidence).
- R3-3 | accepted | Failure Modes separates the two: a dead site's viewers spread, while a dead server's mostly crowd its site, at lower quality beside free sites, until an operator drains it. Quality by site joins the metrics, so the operator can see it (Failure Modes and Observability, Evidence).

### Round 4, the Unaddressed list

- R4-1 | accepted | The longer cost is stated: a viewing on a damaged copy may look worse throughout, though the refetch takes about 8 minutes a title-hour. Letting reports refresh versions would change the API, which an editorial pass doesn't do (Failure Modes and Observability, Evidence).
- R4-2 | accepted | What freezes is `release_at`, not the whole row: `placed` can follow, so a title that lost its only copy opens late (Rights, Evidence).
- R4-3 | accepted | Step 6 has the exception: an emptied server is listed once filled, as the diagram shows, so no viewer ends its uncapped fill early (Placement and Fill, Evidence).
- R4-4 | accepted | The Play diagram cites EC3 at the "yes" up to 24 hours old. Failure Modes already cited it (Play and positions).
