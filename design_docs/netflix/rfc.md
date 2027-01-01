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

