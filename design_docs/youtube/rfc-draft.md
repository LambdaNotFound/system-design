# RFC: YouTube

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Creators upload over bad connections; strangers watch. Nothing runs today.

## Problem Statement

The fleet can't encode the daily peak, and no site can hold the catalog or guess what goes viral. The forcing question is how to make any upload watchable in a minute and any video playable by a million, delaying nobody else.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A creator can upload a file in any common format, up to 100 GB and 12 hours, and after a break of up to 7 days the app goes on from what the server had confirmed; each upload a creator starts makes one video, even if the same file was uploaded before (assumed). |
| FR2 | An uploaded video becomes watchable in a low quality first and in the standard set, up to 1080p, later, never above its source, and its owner sees each version as waiting, ready or failed, with the reason. |
| FR3 | A video starts private: its owner can watch it once a version is ready, and anyone else only while the owner has it public and the checker allows it; the owner sees which is missing. |
| FR4 | Anyone allowed, without signing in if the video is public, can play a video, seek to any point, and get the best ready version their connection holds. |
| FR5 | A video stops playing for everyone else when its owner makes it private, and for everyone when its owner deletes it or the checker blocks it, as an exception to FR3; only a delete can't be undone, and within 30 days of it every copy is beyond recovery (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold while uploads, 3 minutes and 225 MB on average, follow a smooth daily wave (a sine) that peaks at 460 a second, twice its average, with 280,000 plays started a second, 83 million streams at 2.5 Mbps, and a catalog that grows from 20 to 57 billion videos in five years (assumed). |
| NFR2 | **Ready soon.** From the last byte, 99% of readable videos are watchable by their owner in a low quality within 1 minute or a tenth of their length, whichever is longer, and in the standard set within 3 hours; a video is open to everyone within 1 minute of its low quality being ready, the checker allowing it and its owner making it public, whichever comes last, and the checker's own time counts toward no limit (assumed). |
| NFR3 | **Speed and locality.** On a current device with a steady 10 Mbps line, 99% of plays and seeks show a picture within 2 seconds when the edge has the video and 4 when it doesn't, and at least 90% of the bytes at peak come from edge sites (assumed). |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses no confirmed upload byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working within 1 minute, which NFR2 and NFR3 don't count, though the standard set may miss NFR2 until a day after a lost zone returns; a version shown as ready is whole and never changes, a better one being added beside it, and the low quality and the standard set, once ready, stay until the video is deleted. |
| NFR5 | **Withdrawal.** Within 1 minute of a video being confirmed as private, deleted or blocked, no new play starts for those who lost it, and within 5 minutes their running ones stop, also at an edge site that is cut off, which stops every play whose permission it can't see renewed, as an exception to FR3, FR4, NFR2 and NFR4 (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A million people, spread over the sites like other viewers, open a video within 5 minutes that nobody has watched in a year: 99% start within NFR3's 4 seconds, and nobody watching anything else notices (assumed). |
| EC2 | One channel uploads 50,000 videos at once: only its own versions wait, low quality included, and an upload that would take it past 20 TB a day is refused before sending, as an exception to FR1 and NFR2 (assumed). |
| EC3 | Uploads run above NFR1's daily wave, up to twice its peak for up to 3 hours in any 2 days: low-quality versions keep their time, and the standard set may miss its 3 hours until a day after the surge ends, as an exception to NFR2 (assumed). |
| EC4 | The service that decides who may play is down, and not because one machine or zone was lost, which NFR4 covers: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, other plays are refused, after the hour every play is refused or stopped until the service is back, uploads started at least a minute before still take bytes while newer ones, starting or finishing one, publishing and seeing a video's state wait until then, a withdrawal made meanwhile shows as pending until then, and after an outage of up to 1 hour NFR2 may be missed for a day, as an exception to FR1, FR2, FR3, FR4, FR5, NFR2 and NFR5 (assumed). |
| EC5 | A file can't be read, or crashes the workers that try it: after 3 tries that failed because of the file, not because a machine or zone was lost, the versions that can't be made show as failed, the whole video fails if the low quality is one of them, any ready version otherwise still plays, and no other video misses NFR2 because of it. |

### Out of Scope

- Search, recommendations, feeds, live, comments, likes, subscriptions, notifications, view counts, ads, payouts, captions, thumbnails, editing, downloads, DRM, link sharing, release times, resuming playback, replacing files, region loss: no row needs them.
- Checker, codecs, steering, quality switching, choosing sites: given (LLD1, LLD3).

## Estimates

Inputs assumed.

- **Encoding.** 460 uploads/s × 3 minutes × 8 core-hours an hour (LLD2) = 662,000 cores at peak, 331,000 on average, against 500,000: work queues daily, so low quality (82,800) goes first.
- **Sites.** 83 million × 2.5 Mbps ÷ 3,000, halved on average, is 374 TB a day each. LLD5's 7% new is 26 TB, so 500 TB holds 19 days' arrivals: sites drop the least recently played.

## Proposed Solution

### Overview

This RFC defines a video service that encodes low quality first and serves from sites whose permission lasts 4 minutes. It assumes LLD5, and at most 8.8 core-hours per video-hour.

Video bytes reach viewers only under a grant:

```mermaid
flowchart TB
  creators(["Creators' apps"]):::external
  checker["Checker"]:::external

  subgraph region [Region, three zones]
    api("API servers ×N")
    catalog[("Catalog<br/>CockroachDB")]:::store
    leader("Encoding leader<br/>one, elected")
    workers("Encoding workers<br/>500,000 cores")
    store[("Object store<br/>originals, versions")]:::store
    copies[("Decision copies<br/>one per zone")]:::store
    play("Play servers ×N")
    home("Home servers<br/>one per piece and zone")
  end

  sites("Edge sites ×3,000<br/>500 TB each")
  viewers(["Viewers' players"]):::external

  creators ==>|parts of a file| api
  api ==>|fragments| store
  api -->|uploads, settings, decisions| catalog
  catalog -->|work by due time| leader
  leader -->|tasks| workers
  store <==>|originals out, versions in| workers
  workers -->|ready versions| catalog
  workers ==>|low-quality copy| checker
  checker -->|allow or block| api
  catalog -.->|changefeed| copies
  copies -->|decisions, as_of| play
  store ==>|missing pieces| home
  play -->|4-minute grants| sites
  home ==>|one copy per site| sites
  sites ==>|pieces, seconds left| viewers

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue** servers, **green** stores, **gray** outside the service.
- **Thick** bytes, **thin** control, **dashed** changefeed.

Deep dives: Encoding, short of cores; Edge Serving, facing viral and withdrawn videos.

### API

- `POST /uploads`, `request_id`, `size`: `201`, video ID, the same on repeats (FR1); `413` past 100 GB; `429` past the channel's 20 TB declared a day (EC2).
- `PUT /uploads/{id}/parts/{n}`, 1 to 16 MB, hashed: `200`; `409` if another part is there; `410` once deleted, or idle 8 days. `GET /uploads/{id}` lists parts.
- `POST /uploads/{id}/finish`, a hash of the hashes: `202`, repeats too; `409` naming bad parts.
- `GET /videos/{id}`, `GET /videos?cursor`: setting, decision, versions (FR2, FR3).
- `PUT /videos/{id}/visibility`, `public`, `setting_version` as read, plus the app's unanswered changes: `409` if a newer change won. `DELETE /videos/{id}`.
- `POST /decisions`, allow or block, `sequence`: older ones change nothing.
- All three: `202` saved, pending; `200` confirmed; `503` not saved, resend. Repeats return the first's state.
- `POST /plays`, to a site: play ID, versions; `404` if not allowed; `503` if undecidable.
- `GET /plays/{id}/{version}/{n}`: a piece, the seconds permission has left, new versions; `HEAD` omits the piece; `403` once it ends.

### Data model and storage

Access patterns: one video, its parts and pieces, who may play it, a channel's list and daily total, work by due time.

```mermaid
erDiagram
    channels ||--o{ videos : "owns; one transaction counts an upload"
    videos ||--o{ objects : "found by listing the video"
    videos ||--|{ decisions : "fed to one copy in each zone"
    slices ||--o{ decisions : "says how current"
    channels {
        id channel_id PK
        date day
        int bytes_declared "on that day"
        time next_low "a file is due at the later of this and now"
        time next_standard "both raised by core-hours / 5,000 cores a file"
    }
    videos {
        id video_id PK "random"
        id channel_id FK "indexed with created_at"
        id request_id "unique with channel_id"
        time created_at
        bool public "the owner's setting"
        int setting_version "raised by the owner's changes only; a late retry can't republish"
        enum decision "the checker's: waiting, allowed or blocked"
        int decision_seq "the checker's sequence"
        bool deleted
        bytes video_key "erased by a delete"
        int row_version "raised by every change"
        list plan "versions, and where pieces are cut; empty until probed"
        time due_low "set at finish; indexed if waiting"
        time due_standard "indexed if waiting"
        time due_check "next send to the checker; indexed until decided"
        list versions "waiting, ready or failed; reason, file, tries"
    }
    objects {
        name part "video / original / part, written once"
        name piece "video / version / piece / attempt"
        name file "video / version / joined / attempt"
        name withdrawal "withdrawals / video / private and its setting_version, block and its sequence, or delete; removed once applied"
    }
    decisions {
        id video_id PK
        id channel_id "whose owner may watch"
        bool public
        int setting_version
        enum decision "waiting, allowed or blocked"
        int decision_seq
        bool deleted
        bytes video_key
        int row_version "a feed message with a lower one is dropped"
        list versions "ready ones, with files"
    }
    slices {
        int zone PK
        int slice PK "a range of video IDs"
        time as_of "every earlier change is in; one stuck slice spares the rest"
    }
```

57 billion 1 KB rows (assumed) outgrow one server. CockroachDB, a SQL database spread over servers, commits by majority across zones (NFR4).

Decision copies are key-value servers on flash (Appendix).

Files, originals included (LLD4), sit in an object store as 21 fragments over three zones, any 12 enough, encrypted by a key per video. Listings show every finished object (FR1, NFR4).

### Upload

A part is confirmed once every live zone has its fragments (FR1, NFR4).

### Encoding

A probe plans each file's versions, none larger than the source. Low quality is the largest up to 360p, or the source's size under 240p (FR2). All are cut into the same 10-second pieces. One leader, elected across zones, hands out tasks:

```mermaid
stateDiagram-v2
    direction LR
    state "Waiting for a core" as W
    state "Running.<br/>Only low-quality pieces<br/>get a second attempt,<br/>after 20 s, at most<br/>a tenth of a file's" as R
    state "Done,<br/>first good attempt kept" as D
    state "Failed,<br/>and its version with it" as F
    state "Waiting for a machine set aside,<br/>where silence is a try" as A
    [*] --> W: cut by the probe
    W --> R: first low quality already due,<br/>then standard already due,<br/>then the rest by due time
    A --> R
    R --> W: machine silent for 15 s,<br/>which is not a try
    R --> W: try 1 or 2 crashed or timed out,<br/>try 3 runs the previous build
    R --> A: silent a third time
    R --> D: whole and checked
    R --> F: try 3 fails too
```

**Order.** The standard set runs oldest first, waiting at most 1.9 simulated hours (NFR2). A channel's 50,000 clips fall due ever later, on 1% of the fleet plus idle cores (EC2). EC3's 166,000 low-quality cores fit even without a zone; the standard set recovers in 18 hours.

**The minute.** Short tasks free cores faster than low-quality work arrives (Appendix). With 1% of tasks five times slow (assumed), a second attempt after 20 s puts 99% of simulated videos at 38 s, not 67. Standard pieces get none: hours absorb minutes.

**Attempts** are published once, so late workers and leaders can't change ready versions (NFR4). A new leader, elected in 15 s, lists 34,000 videos in progress in 4 s (assumed).

**Failures.** Tasks run sandboxed. Three failed tries fail the version, and a failed low quality the video (EC5).

**Pros:** exact order, little state. **Cons:** a leader bug stops all encoding; joining writes everything twice.

```mermaid
sequenceDiagram
    participant A as Creator's app
    participant U as API server
    participant S as Object store
    participant C as Catalog
    participant L as Encoding leader
    participant W as Worker
    participant K as Checker
    A->>U: POST /uploads, size
    U->>C: channel total + size, new private video, one transaction
    U-->>A: video ID
    loop each part, any order
        A->>U: PUT part, hash
        U->>S: fragments in every zone
        U-->>A: 200, confirmed
    end
    opt after a break
        A->>U: GET /uploads/{id}
        U->>S: list the video's parts
        U-->>A: confirmed parts, send the rest
    end
    Note over A,C: catalog silent: parts of an upload begun a minute before still go on,<br/>checked against two decision copies. Parts of a newer one, a new upload<br/>or a finish get 503 and are resent ever less often.<br/>Until a finish is taken, the app says the upload isn't finished yet
    A->>U: finish, hash of hashes<br/>(two devices can't mix files)
    U->>C: low quality due now
    U-->>A: 202
    L->>W: probe
    W->>C: versions up to the source's size, pieces, due times
    par every piece of the low quality
        L->>W: encode piece n
        W->>S: read its byte range, write a new attempt
        W-->>L: done, hash
    end
    L->>W: join each piece's first good attempt, checked
    W->>S: one new file
    W->>C: low quality ready, unless deleted
    Note over A,C: the owner can watch
    loop ever less often, until decided
        L->>W: send the checker the low quality
        W->>K: low-quality copy
    end
    K->>U: POST /decisions, allow, sequence
    U->>C: decision: waiting -> allowed
    Note over A,C: public if the owner said so,<br/>standard set follows the same steps
```

### Checker

Once low quality is ready, a worker sends the checker a copy, ever less often until decided (LLD3, FR3).

### Edge Serving

**Pieces.** A hash gives each piece one server per site and one home server per zone. The first request for a missing piece fetches it; later ones join. Homes do likewise, for minutes, so EC1's million cost three store reads a piece, and each site 1% more streams. After 1 s without bytes, a site asks another home: a 2.1 s start (NFR3, Appendix).

**Grants.** A site serves only under a Play server's grant: the ready versions (FR4) and the key, for 4 minutes of its own clock from asking. It renews after 2, retrying "can't decide" until the grant ends; only "not allowed" is final (NFR4). A cut-off site stops. Every piece tells the player the time left, counted from its request, asleep or not. At zero it stops, whatever it has fetched (NFR5); back online, it starts a new play there.

**Decision copies.** Each zone has its own, complete up to `as_of`; any fresh one decides (NFR4):

```mermaid
flowchart LR
    Q["Play server reads<br/>its zone's copy, or<br/>another if that one is lost,<br/>slow or over 30 s old"] --> A{"How old is as_of?"}
    A -- "30 s or less" --> F["Owner: yes, unless blocked or deleted<br/>Others: if public and allowed (FR3)"]
    A -- "every copy over 30 s,<br/>newest up to 1 hour" --> S["Ask two zones' copies,<br/>newer row wins"]
    S --> G["Public and allowed videos only,<br/>grant ends by as_of + 1 hour (EC4)"]
    A -- "older, or no second copy" --> N["Can't decide: refuse"]
```

A change is confirmed once two of three copies show it. Any two include one that does. The third lags at most 30 s, so running plays stop within 4.5 minutes (NFR5). A spare Play fleet, one release behind, covers bad releases.

**Catalog silent.** Uploads begun a minute before still take parts. Newer ones, starting, finishing and publishing get `503`; the app resends, showing uploads unfinished (EC4). Withdrawals are saved in the object store, checked against two decision copies. Once the catalog answers, before the video can go public, saved privates and deletes are always applied, blocks by `sequence`.

**Delete** erases the key. Stores purge old rows in 9 days, backups last 14 and failed key disks are shredded, so leftovers are unreadable a week early (FR5).

**Pros:** no message must reach a site. **Cons:** sites decrypt every byte; every play needs the region; 2 minutes offline may pause play.

```mermaid
sequenceDiagram
    participant V as Viewers
    participant E as Site
    participant P as Play server
    participant D as Decision copies
    participant R as Home server
    participant S as Object store
    V->>E: play video
    E->>P: new play
    P->>D: facts, as_of
    P-->>E: grant, 4 minutes
    E-->>V: play ID, versions, seconds left
    V->>E: piece 0
    alt held
        E-->>V: bytes
    else missing
        E->>R: one fetch, however many viewers
        R->>S: one read, however many sites
        S-->>R: bytes
        R-->>E: bytes as they land
        E-->>V: bytes as they land
    end
    loop from 2 minutes in, until the grant ends
        E->>P: renew
        P->>D: facts, as_of
        alt allowed
            P-->>E: new grant, versions now ready
            V->>E: next piece, or HEAD if none is needed
            E-->>V: piece, seconds left, new versions
            Note over V: counts from sending the request,<br/>on a clock that runs while asleep
        else can't decide
            P-->>E: ask again, ever less often
        else not allowed
            P-->>E: refused, final
            Note over V,E: at the grant's end the site sends 403 and<br/>the player stops, whatever it has fetched
        end
    end
    opt the player stopped because it or the site was cut off
        V->>E: once back, new play, ever less often until answered
        E-->>V: play ID, versions, seconds left<br/>(it goes on from the same spot)
    end
```

```mermaid
sequenceDiagram
    participant O as Owner's app
    participant U as API server
    participant C as Catalog
    participant S as Object store
    participant D as Decision copies
    participant P as Play server
    participant E as Site
    participant V as Viewer
    O->>U: PUT private, setting_version 5
    U->>C: still 5: set private, now 6
    U-->>O: 202, saved, pending
    C->>D: feed, new as_of
    O->>U: the same again
    U->>C: 6 and private: already made
    U->>D: which copies show 6?
    D-->>U: two of three
    U-->>O: 200, confirmed
    E->>P: renew
    P->>D: facts, as_of
    P-->>E: refused, final
    E-->>V: 403 at the grant's end, player stops
    rect rgb(245, 245, 245)
        Note over C,D: catalog silent, as_of stops
        E->>P: new play
        P->>D: two zones' copies
        P-->>E: public and allowed:<br/>grant ending by as_of + 1 hour
        O->>U: PUT private, setting_version 7
        U->>D: two copies: the owner, and 7 not outdated?
        U->>S: save it: private, setting_version 7
        U-->>O: 202, saved, pending (503 if the store fails too)
    end
    Note over C,D: catalog back
    U->>S: list saved withdrawals
    U->>C: set private, now 8: always applied,<br/>whatever setting_version the catalog holds
    U->>S: remove it
    Note over U,D: two copies show 8: confirmed
```

## Alternatives Considered

### Encoding

**Chosen:** One leader, tasks by due time, low quality first.

- **Workers leasing from a partitioned queue.** Pro: no leader to lose or outgrow. Con: 80,000 row changes a second, to keep what a leader rebuilds in 19 s (NFR4).

### Edge Serving

**Chosen:** Merged fetches, and 4-minute grants.

- **Push new videos to every site.** Pro: first plays are local. Con: 3.6 PB a day, a site's disk every 3.4 hours.
- **Signed links held by the player.** Pro: sites keep no state. Con: the key still comes from the region, or sits in the link, where a saved one unlocks leftovers (FR5).

### Storage

**Chosen:** CockroachDB, a decision copy per zone, erasure-coded objects.

- **MySQL split by channel.** Pro: proven, and a video shares a shard with its channel's total (EC2). Con: lossless failover, splitting full shards and `as_of` become ours to run (NFR4, EC4).
- **Play servers read the catalog.** Pro: nothing stale. Con: its outage stops every play (EC4).

## Failure Modes and Observability

Three modes matter:

- **A zone is lost.** Standard work waits up to 7.8 hours, recovering 7 after its return.
- **The catalog goes silent.** Owners can't see states. After an hour's outage low quality catches up in 20 minutes; the standard set may run late for a day (EC4). With one copy left, plays stop: a gap.
- **A bad encoder build fails good files.** The previous build saves them, late; 10 such channels in an hour trigger a rollback.

Metrics that track:

- p99 to low quality; oldest due work; files saved by the previous build.
- `as_of` ages; pending withdrawals; sites' byte share; alerts: late purges, pieces dropped before 10 idle days.

## Open Questions

1. **Is it 8 core-hours?** Current design: assumed. Above 8.8 NFR2 breaks.
2. **Do sites reach 90%?** Current design: assumed, if pieces stay in demand under 9 days. Past 10% missed, homes send lower qualities.
3. **Can one leader hand out 40,000 tasks a second (EC3)?** Current design: assumed; a loopback test did 100,000. If not, leaders split videos and cores.
4. **Does the checker erase deleted videos in 30 days?** Current design: assumed, or FR5 breaks.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Encoding | Order, attempts (FR2, NFR2, EC2, EC3, EC5). | Task 3 |
| 2 | Site cache | Merging, homes (FR4, NFR3, EC1). | none |
| 3 | Storage | Schema, fragments, keys (FR5, NFR4). | none |
| 4 | Grants | Decision copies (FR3, NFR5, EC4). | Task 3 |
| 5 | Upload, checker | Parts, daily limit, decisions (FR1, EC2, LLD3). | Task 3, **checker** (external, its API) |

## Appendix

**Standard set**, 8 Mbps in all (assumed), audio one task per file:

| Version | Mbps | Core-seconds per piece |
|---|---|---|
| 360p (low) | 0.6 | 10 |
| 240p | 0.3 | 4 |
| 480p | 1.1 | 10 |
| 720p | 2.0 | 20 |
| 1080p | 4.0 | 36 |

4K tasks get more cores, so low-quality pieces still take about 10 s.

**Missed start**, 50 ms from the site, 300 from the region (assumed):

```text
connect, three trips               0.15 s
grant                              0.35 s
piece via home server and store    0.50 s
2 s of 360p at 10 Mbps             0.12 s
total                              1.12 s
```

**Decision copies.** 57 billion × 200 B (assumed) = 11 TB. 280,000 plays/s + 83 million renewals ÷ 120 s = 972,000 lookups/s, × 2 in EC4 ÷ 3 copies = 650,000.

**Freed cores.** 333,000 cores ÷ 17.5 s a standard task = 19,000 a second without a zone; EC3 needs 165,600 ÷ 10 s = 16,560.

**Minor rivals.**

- Channels in turn: no cost estimates, but a second file waits behind 2.4 million others (NFR2).
- Sites read the store directly: one layer fewer, but EC1's 3,000 sites pull one 3 MB piece from a few disks, 16 s at 600 MB/s (assumed).
- One version number per row: one column fewer, but a finished encode makes "go private" fail.
- Withdrawals checked by version: newer publics survive, but accepted privates can be dropped.
- Catalog rows for pieces: one query, but 41,000 more commits a second.
- Three full copies: one-disk reads, but 69 EB, not 40.
- Cores reserved for low quality: simple, but EC3's 166,000 leave standard waiting 5.1 hours.
- Erasing bytes, or purging sites: neither reaches a cut-off site (FR5, NFR5).

## References

- [tus resumable upload protocol](https://raw.githubusercontent.com/tus/tus-resumable-upload-protocol/main/protocol.md), asking the server what it has before resuming.
- [Amazon S3: multipart upload](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/mpuoverview.md), numbered parts in any order.
- [Amazon S3: consistency model](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/Welcome.md), listings that show every finished write.
- [RocksDB: benchmarks](https://raw.githubusercontent.com/wiki/facebook/rocksdb/Performance-Benchmarks.md), random reads from flash, behind the decision copies.
- [CockroachDB: changefeed messages](https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v25.2/changefeed-messages.md), the resolved timestamp behind `as_of`.
- [nginx: `proxy_cache_lock`](https://raw.githubusercontent.com/nginx/nginx.org/main/xml/en/docs/http/ngx_http_proxy_module.xml), one request filling a missing cache entry while others wait.
- [Vitess: history](https://raw.githubusercontent.com/vitessio/website/prod/content/en/docs/archive/18.0/overview/history.md), how YouTube split MySQL.
- [Database types](../../concepts/database-types.md) and [Follower reads](../../concepts/follower-reads.md), the concept notes behind the catalog and its copies.
- [Netflix requirements](../netflix/requirements.md), the given edge, steering and quality switching.
- *System Design Interview*, vol. 1, the YouTube chapter.

<!-- loop state below: not part of the RFC -->

## Evidence

Three throwaway simulations are cited below. **Fluid:** arrivals of 41,400 × (1 + sin) video-hours an hour, low quality served first, the rest first in, first out, in steps of 30 s to 1 minute over 6 to 8 days. **Tasks:** NFR1's peak at 1/100 scale (5,000 cores kept busy with standard tasks), low-quality tasks of about 10 s of which 1% take five times as long, 2 s to probe and 3 s to join and publish.

| Claim | Source | Label |
| --- | --- | --- |
| 662,000 cores at peak, 331,000 on average, 82,800 for low quality | NFR1, LLD2: 460/s × 0.05 h × 3,600 s = 82,800 video-hours an hour, × 8 and × 1; half on average | assumed |
| The standard set waits at most 1.9 hours; the backlog peaks at 841,000 core-hours, 2.4 million videos at 0.35 core-hours | fluid simulation: 1.90 h; NFR1, LLD2. The scoping record's 2.1 hours holds low quality at its peak all day | assumed |
| 3 hours break above 8.8 core-hours; nothing queues below 6.0; the backlog never clears above 12.1 | fluid simulation: 2.97 h at 8.8, 3.10 h at 8.9; 500,000 ÷ 82,800; 500,000 ÷ 41,400. The scoping record's 5 and 10.4 set aside 67,000 cores for an efficient codec, which this design leaves out | assumed |
| The fleet can lose 9% to overhead before the 3 hours break | fluid simulation: 2.84 h at 460,000 cores, 3.12 h at 450,000 | assumed |
| After EC3's surge the standard set recovers in 18 hours | fluid simulation, 920 uploads/s for 3 hours at every hour of the day: 17.3 h at worst | assumed |
| A lost zone: waits up to 7.8 hours, recovering 7 after the return | fluid simulation at 333,333 cores, returning at every hour of the day: 7.83 h and 6.5 h; 13 h if 5% of the fleet is overhead | assumed |
| Reserving 166,000 cores leaves a 5.1-hour wait | fluid simulation, 334,400 cores for the standard set | assumed |
| 99% of videos in 38 s with second attempts, 67 s without | task simulation, second attempts for low-quality pieces only, at most a tenth of a file's pieces, rounded up: 37.0 to 37.1 s at peak, 38.2 to 38.6 s with EC3's surge and a zone lost, over three seeds; without the tenth, 36.9 to 38.8 s; without second attempts, 66.6 and 67.0 s. The 1% of slow tasks is a guess | assumed |
| Second attempts can't break the 8.8 core-hours | a tenth of a file's low-quality pieces, rounded up, is 13% of all of them in the task simulation's mix of lengths, so at most 0.13 of the 1 core-hour, 8.13 in all, even if every low-quality piece runs past 20 s. The limit is per file, so one channel's heavy files can't use up another's second attempts | assumed |
| Standard pieces need no second attempt | the Appendix: a 1080p piece five times slow takes 36 × 5 = 180 s, against the 1.1 hours between the longest wait and NFR2's 3. If LLD2's 8 leaves such slow tasks out, the uncured 1% makes it 1.03 + 7 × 1.04 = 8.31 core-hours, and the fluid simulation's longest wait 2.3 hours. Repeating every 1080p piece would make 9.6 and 4.1 hours | assumed |
| EC3 needs about 40,000 tasks a second | EC3, LLD2, the Appendix's rates: 165,600 cores ÷ 10 s = 16,560, and 334,400 ÷ 17.5 s = 19,100; with 920 probes, 1,980 joins (920 low, 265 videos × 4 standard), 920 audio tasks and 920 sends to the checker, 40,400. | assumed |
| One leader can keep up with that | a throwaway C probe run 12/30/26, not kept in the repository: one thread, 2.4 million queued videos in two heaps by due time, 500 loopback TCP connections, one message in and one out per task; 102,000 to 122,000 tasks a second in three runs on a shared 4-CPU machine. It leaves out real networks, catalog writes and 5,000 machines' connections; measure in Task 1 | assumed |
| Workers leasing from a queue would change 80,000 rows a second | 40,000 tasks × 2, one change to lease and one to finish and count. Leasing in batches cuts the commits, not the rows. It breaks no requirement, so it is the fallback if one leader can't keep up | assumed |
| Second attempts are a known cure for slow tasks | *MapReduce* (Dean and Ghemawat, OSDI 2004), from memory; the paper was not opened | assumed |
| 374 TB a day, 26 TB new, 19 days of arrivals, and 9 days of continued demand | NFR1, LLD1, LLD5: 41.5 million × 2.5 Mbps × 86,400 s ÷ 8 ÷ 3,000; × 7%; 500 ÷ 26.1 = 19.1; a piece stays from first play to last play plus ten days, so 19.1 − 10 | assumed |
| EC1 adds 333 streams, about 1%, to a site's 28,000 | EC1, NFR1, LLD1: 1,000,000 ÷ 3,000; 83 million ÷ 3,000 = 27,700 | inferred |
| Three store reads a piece under EC1 | one home server per zone, each fetching once while it holds the piece | inferred |
| A cache can hold later requests while one fills the entry | nginx `proxy_cache_lock`, https://raw.githubusercontent.com/nginx/nginx.org/main/xml/en/docs/http/ngx_http_proxy_module.xml, read 12/30/26. nginx makes waiters wait for the whole response; joining the bytes as they land is this design's own | observed |
| A missed start takes 1.1 s, 2.1 s with a second try | the Appendix's sum plus 1 s; round trips are guesses, measure with a probe from sites | assumed |
| Pushing every video to every site is 3.6 PB a day, 3.4 hours of a site's disk | NFR1 and 8 Mbps: 230/s × 180 MB × 86,400 s; 500 TB ÷ 41.4 GB/s | assumed |
| 23 EB, 40 EB coded, 69 EB as three copies | NFR1: 57 billion × 405 MB, × 21/12, × 3 | assumed |
| A lost zone leaves 14 of 21 fragments, 12 needed | 7 fragments a zone | inferred |
| A feed can prove what it has delivered | CockroachDB docs, changefeed messages, https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v25.2/changefeed-messages.md, read 12/30/26: a resolved timestamp "guarantees that no previously unseen rows with an earlier update timestamp will be emitted"; the default checkpoint is 30 s and can be lowered | observed |
| New plays stop within 30 s of a confirmed withdrawal, running ones within 4.5 minutes, what a player has fetched included | at most 30 s of lag in the third copy, plus a 4-minute grant counted from the site's request; servers' clocks in the region agree within 1 s (assumed). The site sends the seconds left when it answers, and the player counts them from when it sent the request, which is earlier, so its end is never later than the site's by more than the difference in clock speed. It counts on a clock that runs while the device sleeps, and checks it before the next frame: a laptop opened an hour later shows nothing fetched before. A player altered to ignore this can also record the picture, and DRM is out of scope | inferred |
| A viewer offline for under 2 minutes isn't stopped | a grant is renewed with 2 minutes left, and the player hears of it with the next piece, or by asking | inferred |
| A stop for being offline costs a pause, not the place | the player knows its position and keeps it; when the connection returns, or the site gets grants again, it sends `POST /plays`, spaced at random and ever less often until answered, and fetches from that position. The new play passes the same check as any other, so one withdrawn meanwhile gets `404`. Resume across devices or visits stays out of scope | inferred |
| A saved withdrawal is neither lost nor undone | the object store confirms it in every live zone, under a name holding the owner's `setting_version` or the checker's `sequence`, so two never overwrite each other. A saved private or delete is always applied, whatever `setting_version` the catalog holds, and the object is removed last. No public is accepted while the catalog is silent, and none afterwards until the saved ones are applied, since making a video public applies them first. So a public found in the catalog was accepted before the withdrawal, or in the same moment, and the last change accepted wins (the staff engineer's rule at checkpoint 4). A private raises `setting_version` to one above the higher of what it carried and what the row holds, so an older public that arrives late gets `409`. A saved block is dropped if the row's `decision_seq` is higher, so it can't replace a newer allow | inferred |
| "Always applied" can't undo a public accepted after recovery | the danger is a job that read the saved private, stalled, and writes after another server has applied it, removed it and taken a new public. So the job reads the row, then checks that the object is still there, and commits only if `setting_version` hasn't moved, or starts again. An object that is gone was applied already and is skipped | inferred |
| An app isn't refused because of its own lost answer | public on 5 commits as 6 and its answer is lost. A private carrying 5 would get `409`, from the two decision copies or from the catalog; with the count of unanswered changes it carries 6 and is taken. A repeat isn't counted: it carries what the first one did. A private that finds the video already private is answered as made, whatever version it carries, and one that would get `409` first has the video's saved withdrawals applied, so a repeat after a `202` never gets `409` before a newer public is accepted | inferred |
| A delayed old retry of a private can hide a video whose newer public wasn't confirmed yet | a confirmed public shows in one of the two copies checked, so the old retry gets `409`; an unconfirmed one may not show, and the private is then saved and applied. The owner sees the video as private in `GET /videos/{id}` and publishes again. This is the accepted cost: the mistake hides a video, never shows one | inferred |
| A bad release alone fails no file | a file fails only if the previous build, which served before it, fails on it too. One channel's 50,000 broken files fail on both builds, so they fail as EC5 says and count for nothing towards the rollback | inferred |
| Broken files never cause a rollback, and one channel can't | only a file the previous build saves on the third try counts, one per channel, from 10 channels in one hour. A broken file fails on both builds. A good file can be saved so by bad luck, two crashes in a row: at 144 million tasks an hour (40,000 a second) that reaches 10 an hour if more than 1 task in 3,800 crashes at random (10 ÷ 144 million = 7 × 10⁻⁸, its square root 2.6 × 10⁻⁴). The crash rate is none yet: measure it in Task 1 and set the 10 above it. A needless rollback returns to a build that worked | assumed |
| Any two copies include one that knows of a confirmed withdrawal | 2 written + 2 read > 3 copies | inferred |
| Any copy 30 s old or less decides as safely as the zone's own | a copy's `as_of` says it holds every change up to then, in whichever zone it sits. A confirmed withdrawal shows in two copies, and the one left is used alone only if at most 30 s behind, so the 30 s and 4.5 minutes above don't depend on which copy is asked. The rule works per slice, so one lost server moves only its slices' reads | inferred |
| Losing one copy's server, or a whole copy, overloads nothing | normal load is 972,000 ÷ 3 = 324,000 a copy; with one copy gone, 972,000 ÷ 2 = 486,000, under the 650,000 a copy is sized for. Private plays go on, since a fresh copy is left; a rebuilt server decides again once its `as_of` is fresh | assumed |
| Uploads started at least a minute before the catalog goes silent go on | the decision copies hold what a part needs: whose video it is, whether it is deleted, and its key; the object store refuses a second, different part. Every copy is normally at most 30 s behind, and of any two asked one is enough to know the video, so a minute leaves room for a copy that runs late. A younger upload may not show yet: its parts get `503` until the catalog is back and the app resends them, which EC4 as reworded at checkpoint 7 allows. The 8 idle days outlast the outage. Adds at most 460/s × 225 MB ÷ 1 MB × 2 lookups ÷ 3 copies = 69,000 lookups a second a copy, with every part at the smallest size | inferred |
| A new upload, a finish, a publish and a look at a video's state can't go on | a new upload is checked against the channel's daily total, which only the catalog holds (EC2); a finish sets the due times the leader reads; a public is accepted only by the catalog, which the recovery rule for saved withdrawals rests on; waiting and failed versions, with their reasons, are only in the catalog, since a decision copy holds the ready ones (FR2). EC4 as amended allows all four. `request_id` and the hash of hashes make the resent calls safe | inferred |
| An hour's low-quality backlog clears in 20 minutes | NFR1, at the daily peak: 460/s × 3,600 = 1.66 million videos × 22 tasks (18 pieces, audio, probe, join, checker) = 36.4 million tasks, over 40,000 − 460 × 22 = 29,900 a second, the leader's rate less new arrivals: 1,220 s. By cores alone it is 12 minutes: 82,800 ÷ (500,000 − 82,800). Resent calls, spread over 10 minutes, add about 5,500 a second (1.66 million starts and as many finishes) | assumed |
| After an hour's outage the standard set may miss 3 hours, for less than a day | fluid simulation with no encoding for 1 hour, starting at every hour of the day: the longest wait is 2.98 h at 8 core-hours, 3.14 at 8.13 and 4.01 at 8.8; the last late set is ready 11.5 h after the outage at 8.13 and 15.3 h at 8.8, inside EC4's day | assumed |
| EC4's hour can't run over | `as_of` is never later than the outage's start, and every grant ends by `as_of` + 1 hour | inferred |
| 972,000 lookups a second, 650,000 on one copy in EC4 | NFR1: 280,000 + 83 million ÷ 120 s; two of three copies asked for each. With a zone lost it is 486,000, below | assumed |
| A copy is 11 TB | NFR1: 57 billion × 200 B: about 150 for IDs, versions, key and five file names, the rest overhead; the row size is none yet, measure after Task 4 | assumed |
| A few dozen flash servers carry one copy | RocksDB benchmarks, https://raw.githubusercontent.com/wiki/facebook/rocksdb/Performance-Benchmarks.md, read 12/30/26: 137,000 random reads a second from one 8-core server with one 300 GB flash drive and 900 million keys. 650,000 needs 5 of them; 11 TB needs 38 | inferred |
| Parts and pieces in the catalog would add 41,000 commits a second | NFR1: 460/s × 18 pieces × 5 versions = 41,400 | assumed |
| A listing shows every finished write | Amazon S3 docs, consistency model, https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/Welcome.md, read 12/30/26: a LIST started after a successful PUT returns it. The store here must give the same | observed |
| A part's name is written once, so a second, different part gets `409` | the store must refuse to create a name that exists. S3's page above says the later of two PUTs wins by default; its create-only-if-absent option is from memory | assumed |
| 34,000 videos are in progress when a leader dies | a third simulation at 1/20 scale: 500,000 cores never idle, tasks in due order, low quality at NFR1's peak and at twice it, 1% of tasks five times slow, 17 pieces a video on average with a long tail: at most 29,500 and 33,800 have begun and aren't published. They are the first in due order, so the new leader finds them at the front of the two due indexes | assumed |
| A new leader has listed them in about 19 s, inside NFR4's minute | 15 s to elect + 34,000 ÷ 10,000 a second = 3.4 s. A list call returns up to 1,000 names and an average video has 90, so one call each; a 12-hour video has 21,600, 22 calls. The 10,000 a second is a guess, measure in Task 3. A video missed by the listing costs repeated work, not a wrong version | assumed |
| Overwritten keys are gone within 23 days of a delete | 9 days until stores purge old rows + 14 days for a backup taken just before, a week inside FR5's 30; the staff engineer's choice at checkpoint 2 | inferred |
| A renewal has 2 minutes to succeed | 4 − 2 minutes, against NFR4's 1 minute to recover from a zone loss | inferred |
| 57 TB outgrows one server | 57 billion × 1 KB; the row size is none yet, measure after Task 3 | assumed |
| CockroachDB splits tables into ranges and commits by majority | concepts/database-types.md:36, which cites its docs | inferred |
| Numbered parts, sent in any order, each confirmed by itself | Amazon S3 docs, multipart upload, https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/mpuoverview.md, read 12/30/26 | observed |
| A client resumes by asking the server what it has | tus protocol, https://raw.githubusercontent.com/tus/tus-resumable-upload-protocol/main/protocol.md, read 12/30/26 | observed |
| YouTube split MySQL by hand once writes outgrew one primary | Vitess history, https://raw.githubusercontent.com/vitessio/website/prod/content/en/docs/archive/18.0/overview/history.md, read 12/30/26. It doesn't name the key; the split by channel is this design's strongest form of the rival, with the channel's part of the key inside the video ID | observed |
| How YouTube itself splits, orders and checks its encoding work | "Warehouse-Scale Video Acceleration", ASPLOS 2021: every copy tried is blocked here, so nothing rests on it | assumed |

## Revision log

- R0: first draft; deep dives Encoding and Edge Serving.
- C1: made the four corrections. (1) The owner's setting has its own `setting_version`, raised only by the owner's changes; a visibility change, `DELETE` and a decision all return `503` pending or `200` confirmed, and a repeat gets the first one's state. A visibility repeat is known by finding the version one higher with the same setting; if the owner has since made a newer change, the repeat still gets `409`, so it can't undo that change. (2) Parts and pieces are recorded by object name and found by listing, with no catalog rows; a new leader lists 34,000 videos in 4 s after 15 s to elect (simulated count, assumed listing rate), inside NFR4's minute. The video row now shows the plan and due times that leader reads. (3) The data model shows the decision copy, its fields and its `as_of` per slice; it is a key-value store on flash, 11 TB and up to 650,000 lookups a second a copy. Such a store keeps old rows for a while, so FR5's sum now counts 9 days to purge them. (4) "Can't decide" at a renewal is retried, ever less often, until the grant ends; only "not allowed" is final; a renewal brings newly ready versions, which the player learns with its next piece. No conflict with a requirement. The replaced option (one version number per row) and the catalog rows are under the Appendix's minor rivals. To stay in budget, the schema moved from a text block to an `erDiagram`, the withdrawal got its own sequence diagram, and the Appendix's region bandwidth went, since nothing used it. Edited: Estimates (wording only), Overview (wording only), API, Data model and storage, Encoding, Edge Serving, Alternatives Considered (wording only), Failure Modes and Observability (wording only), Appendix, References, Evidence.
- R1: a player stops at the grant's end, whatever it has fetched (R1-1); a withdrawal made with the catalog silent is saved in the object store and applied before the video can be public again, and `202` saved is told from `503` not saved (R1-2); two rivals answered, the leader's rate corrected to 40,000 tasks a second, probed and made Open Question 3 (R1-3); the probe picks versions no larger than the source (R1-4); the third try runs the previous build, in place of the 1% rule (R1-5); a Checker section and a three-state decision (R1-6). Also decisions.md D2's preference: backups last 14 days, 23 in all, and a late purge alerts. To stay in budget, the encoding steps became a state diagram and the Play servers' rule a flowchart, "Cores reserved" moved to the Appendix, the modes for a slow store and a slow checker went, since Edge Serving and Checker answer them, and the copies' size stays in the Appendix only. Edited: Background, Problem Statement and Estimates (wording only), Overview (wording only), API, Data model and storage, Encoding, Checker (new), Edge Serving, Alternatives Considered, Failure Modes and Observability, Open Questions, Appendix, Evidence. changes confirmed: R1-1, R1-2, R1-4, R1-6
- C3: closed the three gaps. (1) A saved withdrawal's name holds the change it was, the owner's `setting_version` or the checker's `sequence`, and it is applied by the normal request's rule, so one that a newer change has overtaken is dropped; a delete always applies. Taken alone, that rule would also drop a private saved right after the same app's own public whose answer was lost, after a `202`. So the app adds its unanswered changes to the `setting_version` it read, and the API server checks two decision copies, not one. A public from the owner's other device, not yet confirmed when the private is saved, can still win; the Evidence says so. (2) The player counts the seconds left from when it sent the request, on a clock that runs while the device is asleep. (3) After a stop for being offline, or because the site was, the player starts a new play from the same spot. No conflict with a requirement. To stay in budget, the sentence on what counts as a try went, since the encoding state diagram says it. Edited: API, Data model and storage, Encoding (wording only), Edge Serving, Failure Modes and Observability (wording only), Evidence.
- C4: changed the recovery rule. When the catalog returns, a saved private or delete is always applied, whatever `setting_version` the catalog holds; a saved block still follows the checker's `sequence`. The exception for the owner's other device is gone. Both of C3's fixes stay: the count of unanswered changes, and the check of two decision copies. The rule needs one guard the version check used to give: a stalled job must not apply a private a second time, over a public accepted after recovery, so it commits only if the saved object is still there and the setting hasn't moved since it looked. The Evidence says this, how a repeat of such a private is answered, and the accepted cost, an old retry hiding a video whose newer public wasn't confirmed. No conflict with a requirement. The replaced check is under the Appendix's minor rivals; small wording cuts there made room. Edited: Edge Serving (Catalog silent, the withdrawal diagram), Appendix, Evidence.
- R2: second attempts are for low-quality pieces only, at most a tenth of a file's (R2-1); a zone's Play servers use any copy that is 30 s old or less, not only their own (R2-2); a rollback counts only files the previous build saved, from 10 channels in one hour (R2-3); with the catalog silent, started uploads still take parts, while new uploads, finishes and publishing get `503` and are resent, and the backlog's recovery time is stated (R2-4). To stay in budget, the Checker section's line on who may watch meanwhile went, since the decision flowchart says it, with the note on a bad release under Failures, which Failure Modes says, and Open Question 1's 12.1 core-hours, which the Evidence keeps. Edited: Encoding, Checker (wording only), Edge Serving, Failure Modes and Observability, Open Questions (wording only), Evidence. changes confirmed: R2-2, R2-4
- C6: carried EC4 as amended 12/30/26, verbatim, and closed the two gaps. (1) "The catalog goes silent" now says that owners can't see states and that the standard set may run late for a day after an hour's outage. Simulated with no encoding for that hour, the last late set is ready 11.5 h after it at 8.13 core-hours and 15.3 h at 8.8 (Evidence). (2) Until a finish is taken, the app shows the upload as unfinished, in the text and in the upload diagram. One narrow conflict with the amended row stays, stated in Evidence since R2: an upload started so shortly before the outage that two decision copies don't show it yet gets `503` for its parts until the catalog is back, though EC4 says uploads already started still take bytes. Answering `POST /uploads` only once two copies show the video would close it, at the cost of a slower start for every upload; that changes the API, so it is left to the lead. To stay in budget, the line saying the third try runs the previous build went from Failures, since the state diagram and Failure Modes say it, with a pointer to the Open Questions in the Overview. Edited: Requirements (EC4), Overview (wording only), Encoding (Failures, the upload diagram), Checker (wording only), Edge Serving (Catalog silent; Decision copies, wording only), Failure Modes and Observability, Evidence.
- C7: carried EC4 as reworded in place on 12/30/26, verbatim, and made the body match it: with the catalog silent, uploads at least a minute old still take parts, while the parts of newer ones get `503` until it is back, and the app resends them. This closes the conflict C6 named; the design itself is unchanged. No conflict with a requirement. Edited: Requirements (EC4), Encoding (a note in the upload diagram), Edge Serving (Catalog silent, reordered to stay in budget), Evidence.
- editorial: adopted with corrections: R3-1, wording only, the minute now counts back from the start of the outage, as EC4 says: Edge Serving (Catalog silent), "Uploads begun a minute before still take parts. Newer ones, ... get `503`; the app resends", with one "and" cut to stay at 1,500 words; and Encoding (the note in the upload diagram), "parts of an upload begun a minute before still go on". The rewrite's own three changes kept the meaning.
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 of 1,500 words. Edited: Overview, the `*Diagram:` line only.

## Objection responses

- R1-1 | accepted | Every piece now carries the seconds the grant has left. At zero the player stops, held pieces included, and it asks again before then, with `HEAD` if it needs no piece. Both ends come from one 4-minute grant, so 30 s of lag plus 4 minutes is 4.5, inside NFR5's 5. Limiting how far ahead a site serves was the other choice; it fails for a paused viewer, whose allowance keeps growing. The cost is stated: a viewer offline for 2 minutes may stop.
- R1-2 | accepted | With the catalog silent, an API server checks the owner and the version against a decision copy, saves the withdrawal in the object store, and answers `202`. If the store fails too, or the change isn't a withdrawal, it answers `503`, not saved. Once the catalog answers, a job applies the saved ones, and making a video public applies its own first, so the owner can leave. NFR5's clock starts when two copies show it, as before.
- R1-3 | accepted | Both rivals are in Alternatives Considered. MySQL split by channel replaces the weaker split by video; it does meet EC2, and loses on what we'd have to run. Leasing breaks no requirement either and loses on 80,000 row changes a second. The leader's rate is 40,000 a second under EC3, not 28,000; a one-thread probe over loopback did 102,000 to 122,000. That isn't a proof, so it is Open Question 3, with the fallback.
- R1-4 | accepted | The probe picks the versions, none larger than the source. Low quality is the largest up to 360p, so 240p for a 240p source, and a source under 240p gets one version at its own size.
- R1-5 | accepted | The 1% rule is gone. The third try runs the previous build, so a good file is saved however many fail, and one channel's broken files fail both builds and are marked failed (EC5). Rollback comes when 10 channels have needed the previous build; a channel can't cause that alone, and a needless rollback only returns to a build that worked.
- R1-6 | accepted | The Checker section says who sends the copy and resends it, by an indexed `due_check`. `allowed` became `decision`: waiting (the owner may watch), allowed, or blocked (nobody may), in the catalog and in the decision copies.
- R2-1 | accepted | Only low-quality pieces get a second attempt after 20 s, twice their usual 10. Standard pieces get none: one that runs five times slow costs 3 minutes, out of more than an hour to spare. Second attempts cover at most a tenth of a file's pieces, rounded up, so even if every piece ran long they add 0.13 core-hours at most, 8.13 against 8.8, and one channel's heavy files can't use up another's. Simulated again with both limits: 99% within 39 s, with EC3's surge and a zone lost.
- R2-2 | accepted | Play servers read their own zone's copy, or another zone's when that one is lost, slow or over 30 s old, and any copy 30 s old or less decides, private plays included. EC4's branch is taken only when every copy is older. NFR5's bound doesn't change: a copy used alone is still at most 30 s behind. The other two copies carry 486,000 lookups a second each, under the 650,000 they are sized for.
- R2-3 | accepted | The Evidence row was wrong to count broken files. Only a file the previous build saves on the third try counts, one per channel, and it takes 10 channels in one hour. Unreadable files fail on both builds and never count. Random crashes can still save a file so; the Evidence gives the rate at which they would reach 10, to measure in Task 1.
- R2-4 | accepted | Edge Serving's "Catalog silent" now says it. Uploads already started go on taking parts, checked against two decision copies like a withdrawal. A new upload needs the channel's total, a finish the due times, and a public the catalog itself, so these get `503`; the app resends them, ever less often, and no confirmed part is lost, so for FR1 the outage is one more break. A creator who closes the app before the finish is taken sends it on the next visit, within the 8 idle days. The delay to a new upload is a real cost, stated rather than hidden. After an hour's outage the low-quality backlog clears in about 20 minutes.
- R3-1 | accepted | The minute counts back from the start of the outage, as EC4 and the Evidence row have it: an upload begun a minute before still takes parts, and one begun 10 s before waits, however old it has grown when the part arrives. The same words were in the upload diagram's note, so both say it now. The design is unchanged.
