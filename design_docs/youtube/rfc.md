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

