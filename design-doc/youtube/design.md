# RFC: YouTube

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Creators upload any format over bad connections; strangers watch. Nothing runs today.

## Problem Statement

The fleet can't encode the daily peak, and no site can hold the catalog or guess what goes viral. The forcing question is how to make any upload watchable in a minute, and any video playable by a million people, delaying nobody else.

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
| EC4 | The service that decides who may play is down, and not because one machine or zone was lost, which NFR4 covers: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, other plays are refused, after the hour every play is refused or stopped until the service is back, and a withdrawal made meanwhile shows as pending until then, as an exception to FR3, FR4, FR5, NFR2 and NFR5 (assumed). |
| EC5 | A file can't be read, or crashes the workers that try it: after 3 tries that failed because of the file, not because a machine or zone was lost, the versions that can't be made show as failed, the whole video fails if the low quality is one of them, any ready version otherwise still plays, and no other video misses NFR2 because of it. |

### Out of Scope

- Search, recommendations, feeds, live, comments, likes, subscriptions, notifications, view counts, ads, payouts, captions, thumbnails, editing, downloads, DRM, link sharing, release times, resuming playback, replacing files, region loss: no row needs them.
- Checker, codecs, steering, quality switching, choosing sites: given (LLD1, LLD3).

## Estimates

Inputs assumed.

- **Encoding.** 460 uploads/s × 3 minutes × 8 core-hours an hour (LLD2) = 662,000 cores at peak, 331,000 on average, against 500,000: work queues daily, so low quality (82,800 cores) goes first.
- **Sites.** 83 million × 2.5 Mbps ÷ 3,000 = 69 Gbps each, 374 TB a day at half that. The 7% new to a site (LLD5) is 26 TB, so 500 TB holds 19 days' arrivals: sites drop the least recently played.

## Proposed Solution

### Overview

This RFC defines a video service that encodes low quality first and serves from sites whose permission lasts 4 minutes. It assumes at most 8.8 core-hours per video-hour, and LLD5 (Open Questions 1, 2).

*Diagram: API servers, object store, encoding leader and cores, checker, catalog, decision copies, Play servers, home servers, sites; bytes and decisions on the arrows.*

Deep dives: Encoding, short of cores; Edge Serving, facing viral and withdrawn videos.

### API

- `POST /uploads`, `request_id`, `size`: `201`, video ID, the same on repeats (FR1); `413` past 100 GB; `429` past the channel's 20 TB declared a day (EC2).
- `PUT /uploads/{id}/parts/{n}`, 1 to 16 MB, hashed: `200`; `409` if another part is there; `410` once deleted, or idle 8 days. `GET /uploads/{id}` lists parts.
- `POST /uploads/{id}/finish`, a hash of the hashes: `202`, repeats too; `409` naming bad parts.
- `GET /videos/{id}`, `GET /videos?cursor`: setting, decision, versions (FR2, FR3).
- `PUT /videos/{id}/visibility`, `public`, `setting_version` as read: `409` if a newer change won. `DELETE /videos/{id}`.
- `POST /decisions`, `sequence`: the checker's; older ones change nothing.
- These three: `503` while pending, `200` once confirmed; repeats return the first one's state.
- `POST /plays`, to a site: play ID, versions; `404` if not allowed; `503` if undecidable.
- `GET /plays/{id}/{version}/{n}`: a piece, naming new versions; `403` once permission ends.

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
        time next_low
        time next_standard
    }
    videos {
        id video_id PK "random"
        id channel_id FK "indexed with created_at"
        id request_id "unique with channel_id"
        time created_at
        bool public "the owner's setting"
        int setting_version "raised by the owner's changes only; a late retry can't republish"
        bool allowed "the checker's answer"
        int decision_seq "the checker's sequence"
        bool deleted
        bytes video_key "erased by a delete"
        int row_version "raised by every change"
        list plan "where pieces are cut; empty until probed"
        time due_low "set at finish; indexed if waiting"
        time due_standard "indexed if waiting"
        list versions "waiting, ready or failed; reason, file, tries"
    }
    objects {
        name part "video / original / part, written once"
        name piece "video / version / piece / attempt"
        name file "video / version / joined / attempt"
    }
    decisions {
        id video_id PK
        id channel_id "whose owner may watch"
        bool public
        int setting_version
        bool allowed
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

Decision copies are key-value servers on flash: 11 TB and 650,000 lookups a second each (Appendix).

Files, originals included (LLD4), sit in an object store as 21 fragments over three zones, any 12 enough, encrypted by a key per video. Listings show every finished object (FR1, NFR4).

### Upload

A part is confirmed once every live zone has its fragments (FR1, NFR4).

### Encoding

One leader, elected across zones, orders all tasks:

```text
1. Probe    plan 10-second pieces, cut alike in every version
            due = max(now, channel.next)
            channel.next = due + core-hours / 5,000 cores
2. Order    low quality already due, standard already due, the rest by due
3. Encode   one piece of one version
4. Join     each piece's first good attempt, checked, into one file
5. Publish  one transaction: waiting -> ready, unless deleted
```

**Order.** Ordinary uploads are due at once, so the standard set runs oldest first, waiting at most 1.9 simulated hours (NFR2). A channel's 50,000 clips fall due ever later: they get 1% of the fleet plus idle cores (EC2). EC3's 166,000 low-quality cores fit even without a zone; the standard set recovers in 18 hours.

**The minute.** Short tasks free cores faster than low-quality work arrives (Appendix). A piece unfinished after 20 s gets a second attempt: with 1% of tasks five times slow (assumed), 99% of simulated videos take 38 s, not 67.

**Attempts** are published once, so late workers and old leaders can't change ready versions (NFR4). A new leader, elected in 15 s, asks workers what they run and lists the pieces of every video in progress: 34,000, 4 s at 10,000 a second (assumed).

**Failures.** Tasks run sandboxed. A crash or timeout is a try; a machine silent for 15 s isn't, but after three such losses the piece runs on one set aside, where it counts. Three tries fail the version, and a failed low quality the video (EC5).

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
    A->>U: finish, hash of hashes<br/>(two devices can't mix files)
    U->>C: low quality due now
    U-->>A: 202
    L->>W: probe
    W->>C: pieces, due times
    par every piece of the low quality
        L->>W: encode piece n
        W->>S: read its byte range, write a new attempt
        W-->>L: done, hash
    end
    L->>W: join the first good attempts
    W->>S: one new file
    W->>C: low quality ready, unless deleted
    Note over A,C: the owner can watch
    C->>K: low-quality copy
    K->>C: allow
    Note over A,C: public if the owner said so,<br/>standard set follows the same steps
```

### Edge Serving

**Pieces.** A hash gives each piece one server per site and one home server per zone. The first request for a missing piece fetches it; later ones join and get bytes as they land. Homes do likewise, for minutes, so EC1's million cost three store reads a piece, and each site 1% more streams. After 1 s without bytes, a site asks another home; a missed start still takes 2.1 s (NFR3, Appendix).

**Grants.** A site serves a play only under a Play server's grant: the ready versions (FR4) and the key, for 4 minutes from asking, by its own clock. It renews after 2, learning of new versions. "Can't decide" is retried, ever less often, until the grant ends; only "not allowed" is final (NFR4). A cut-off site stops (NFR5).

**Decision copies.** Each zone's Play servers read their own copy, complete up to `as_of`:

```text
30 s old or less    the owner, unless blocked or deleted; others if public and allowed (FR3)
up to 1 hour old    ask a second zone's copy too, newer row wins; public and
                    allowed videos only, grants ending by as_of + 1 hour (EC4)
otherwise           refuse
```

A change is confirmed once two of three copies show its `setting_version`, `decision_seq` or deletion. The third is at most 30 s behind, so running plays stop within 4.5 minutes (NFR5); in an outage, any two include one that knows. A spare Play fleet, one release behind, covers bad ones.

**Delete** erases the key. Stores purge old rows in 9 days, backups last 20 and failed key disks are shredded, so leftovers are unreadable (FR5).

**Pros:** no message must reach a site. **Cons:** sites decrypt every byte; every play needs the region.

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
            E-->>V: next piece, naming new versions
        else can't decide
            P-->>E: ask again, ever less often
        else not allowed
            P-->>E: refused, final
            E-->>V: 403 once the grant ends
        end
    end
```

```mermaid
sequenceDiagram
    participant O as Owner's app
    participant U as API server
    participant C as Catalog
    participant D as Decision copies
    participant P as Play server
    participant E as Site
    participant V as Viewer
    O->>U: PUT private, setting_version 5
    U->>C: still 5: set private, now 6
    U-->>O: 503, pending
    C->>D: feed, new as_of
    O->>U: the same again
    U->>C: 6 and private: already made
    U->>D: which copies show 6?
    D-->>U: two of three
    U-->>O: 200, confirmed
    E->>P: renew
    P->>D: facts, as_of
    P-->>E: refused, final
    E-->>V: 403 once the grant ends
    Note over C,D: catalog silent: as_of stops,<br/>changes stay pending
    E->>P: new play
    P->>D: two zones' copies
    P-->>E: public and allowed:<br/>grant ending by as_of + 1 hour
```

## Alternatives Considered

### Encoding

**Chosen:** One leader, tasks by due time, low quality first.

- **Cores reserved for low quality.** Pro: fast whatever the scheduler does. Con: EC3 needs 166,000, so the standard set waits 5.1 hours (NFR2).

### Edge Serving

**Chosen:** Merged fetches, and 4-minute grants.

- **Push new videos to every site.** Pro: first plays are local. Con: 3.6 PB a day replaces a site's disk every 3.4 hours.
- **Signed links held by the player.** Pro: sites keep no state. Con: sites still need the key: from the region anyway, or in the link, where a saved one unlocks leftovers (FR5).

### Storage

**Chosen:** CockroachDB, a decision copy per zone, erasure-coded objects.

- **MySQL split by video, as at YouTube.** Pro: proven. Con: no transaction spans a video and its channel's total (EC2).
- **Play servers read the catalog.** Pro: nothing stale. Con: its outage stops every play (EC4).

## Failure Modes and Observability

Five modes matter:

- **A zone is lost.** Standard work waits up to 7.8 hours, recovering 7 after its return.
- **The catalog goes silent.** EC4's rule applies. With one copy left, plays stop: a gap.
- **The store or a home is slow.** Everyone on that fetch stalls 1 s.
- **A bad encoder build fails good files.** Past 1% failing, tries stop counting and it rolls back.
- **The checker is slow or down.** New videos wait; owners see why (FR3).

Metrics that track:

- p99 to low quality; oldest due work; failed tries by build.
- `as_of` ages; pending withdrawals; sites' byte share; dropped pieces' age, alerting under 10 days.

## Open Questions

1. **Is it 8 core-hours?** Current design: assumed. Above 8.8 NFR2 breaks; above 12.1, the backlog never clears.
2. **Do sites reach 90%?** Current design: assumed, if pieces stay in demand under 9 days. Past 10% missed, homes send lower qualities.
3. **Does the checker erase deleted videos in 30 days?** Current design: assumed, or FR5 breaks.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Encoding | Order, attempts (FR2, NFR2, EC2, EC3, EC5). | Task 3 |
| 2 | Site cache | Merging, homes (FR4, NFR3, EC1). | none |
| 3 | Storage | Schema, fragments, keys (FR5, NFR4). | none |
| 4 | Grants | Decision copies (FR3, NFR5, EC4). | Task 3 |
| 5 | Upload, checker | Parts, daily limit, decisions (FR1, EC2, LLD3). | Task 3, **checker** (external, its API) |

## Appendix

**Standard set**, 8 Mbps in all (rates assumed), audio one task per file:

| Version | Mbps | Core-seconds per piece |
| --- | --- | --- |
| 360p, the low quality | 0.6 | 10 |
| 240p | 0.3 | 4 |
| 480p | 1.1 | 10 |
| 720p | 2.0 | 20 |
| 1080p | 4.0 | 36 |

4K tasks get more cores, so low-quality pieces still take about 10 s.

**Missed start**, 50 ms from the site and 300 from the region (assumed):

```text
connect, three trips               0.15 s
grant                              0.35 s
piece via home server and store    0.50 s
2 s of 360p at 10 Mbps             0.12 s
total                              1.12 s
```

**Decision copies.** 57 billion × 200 B (assumed) = 11 TB. 280,000 plays/s + 83 million renewals ÷ 120 s = 972,000 lookups a second, × 2 in EC4 ÷ 3 copies = 650,000.

**Freed cores.** 333,000 cores ÷ 17.5 s a standard task = 19,000 a second without a zone; EC3 needs 165,600 ÷ 10 s = 16,560.

**Minor rivals.**

- Channels in turn: no cost estimates, but with 2.4 million videos waiting, an ordinary channel's second file waits another round (NFR2).
- Sites read the store directly: one layer fewer, but EC1's 3,000 sites pull one 3 MB piece from a few disks, 16 s at 600 MB/s (assumed).
- One version number per row: one column fewer, but a finished encode makes "go private" fail.
- Catalog rows for pieces: one query, but 41,000 more commits a second.
- Three full copies: one-disk reads, but 57 billion 405 MB videos take 69 EB, not 40.
- Erasing bytes, or purging sites by message: simpler, but neither reaches a cut-off site (FR5, NFR5).

## References

- [tus resumable upload protocol](https://raw.githubusercontent.com/tus/tus-resumable-upload-protocol/main/protocol.md), asking the server what it has before resuming.
- [Amazon S3: multipart upload](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/mpuoverview.md), numbered parts in any order.
- [Amazon S3: consistency model](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/Welcome.md), listings that show every finished write.
- [RocksDB: benchmarks](https://raw.githubusercontent.com/wiki/facebook/rocksdb/Performance-Benchmarks.md), random reads from flash, behind the decision copies.
- [CockroachDB: changefeed messages](https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v25.2/changefeed-messages.md), the resolved timestamp behind `as_of`.
- [nginx: `proxy_cache_lock`](https://raw.githubusercontent.com/nginx/nginx.org/main/xml/en/docs/http/ngx_http_proxy_module.xml), one request filling a missing cache entry while others wait.
- [Vitess: history](https://raw.githubusercontent.com/vitessio/website/prod/content/en/docs/archive/18.0/overview/history.md), how YouTube split MySQL.
- [Database types](../../concepts/database-types.md) and [Follower reads](../../concepts/follower-reads.md), the concept notes behind the catalog and its copies.
- [Netflix requirements](../netflix/requirement.md), the given edge, steering and quality switching.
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
| 99% of videos in 38 s with second attempts, 67 s without | task simulation: 37.4 s and 66.6 s at peak; 37.7 s and 67.0 s with EC3's surge and a zone lost; the 1% of slow tasks is a guess | assumed |
| One leader can hand out about 28,000 tasks a second | 500,000 cores ÷ 17.5 s; none yet that one process does it, measure in Task 1 | assumed |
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
| New plays stop within 30 s of a confirmed withdrawal, running ones within 4.5 minutes | at most 30 s of lag in the third copy, plus a 4-minute grant counted from the request; servers' clocks in the region agree within 1 s (assumed) | inferred |
| Any two copies include one that knows of a confirmed withdrawal | 2 written + 2 read > 3 copies | inferred |
| EC4's hour can't run over | `as_of` is never later than the outage's start, and every grant ends by `as_of` + 1 hour | inferred |
| 972,000 lookups a second, 650,000 on one copy in EC4 | NFR1: 280,000 + 83 million ÷ 120 s; two of three copies asked for each. With a zone lost it is 972,000 ÷ 2 = 486,000 | assumed |
| A copy is 11 TB | NFR1: 57 billion × 200 B: about 150 for IDs, versions, key and five file names, the rest overhead; the row size is none yet, measure after Task 4 | assumed |
| A few dozen flash servers carry one copy | RocksDB benchmarks, https://raw.githubusercontent.com/wiki/facebook/rocksdb/Performance-Benchmarks.md, read 12/30/26: 137,000 random reads a second from one 8-core server with one 300 GB flash drive and 900 million keys. 650,000 needs 5 of them; 11 TB needs 38 | inferred |
| Parts and pieces in the catalog would add 41,000 commits a second | NFR1: 460/s × 18 pieces × 5 versions = 41,400 | assumed |
| A listing shows every finished write | Amazon S3 docs, consistency model, https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/Welcome.md, read 12/30/26: a LIST started after a successful PUT returns it. The store here must give the same | observed |
| A part's name is written once, so a second, different part gets `409` | the store must refuse to create a name that exists. S3's page above says the later of two PUTs wins by default; its create-only-if-absent option is from memory | assumed |
| 34,000 videos are in progress when a leader dies | a third simulation at 1/20 scale: 500,000 cores never idle, tasks in due order, low quality at NFR1's peak and at twice it, 1% of tasks five times slow, 17 pieces a video on average with a long tail: at most 29,500 and 33,800 have begun and aren't published. They are the first in due order, so the new leader finds them at the front of the two due indexes | assumed |
| A new leader has listed them in about 19 s, inside NFR4's minute | 15 s to elect + 34,000 ÷ 10,000 a second = 3.4 s. A list call returns up to 1,000 names and an average video has 90, so one call each; a 12-hour video has 21,600, 22 calls. The 10,000 a second is a guess, measure in Task 3. A video missed by the listing costs repeated work, not a wrong version | assumed |
| Overwritten keys are gone within 29 days of a delete | 9 days until stores purge old rows + 20 days for a backup taken just before, inside FR5's 30 | inferred |
| A renewal has 2 minutes to succeed | 4 − 2 minutes, against NFR4's 1 minute to recover from a zone loss | inferred |
| 57 TB outgrows one server | 57 billion × 1 KB; the row size is none yet, measure after Task 3 | assumed |
| CockroachDB splits tables into ranges and commits by majority | concepts/database-types.md:36, which cites its docs | inferred |
| Numbered parts, sent in any order, each confirmed by itself | Amazon S3 docs, multipart upload, https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/mpuoverview.md, read 12/30/26 | observed |
| A client resumes by asking the server what it has | tus protocol, https://raw.githubusercontent.com/tus/tus-resumable-upload-protocol/main/protocol.md, read 12/30/26 | observed |
| YouTube split MySQL by hand once writes outgrew one primary | Vitess history, https://raw.githubusercontent.com/vitessio/website/prod/content/en/docs/archive/18.0/overview/history.md, read 12/30/26 | observed |
| How YouTube itself splits, orders and checks its encoding work | "Warehouse-Scale Video Acceleration", ASPLOS 2021: every copy tried is blocked here, so nothing rests on it | assumed |

## Revision log

- R0: first draft; deep dives Encoding and Edge Serving.
- C1: made the four corrections. (1) The owner's setting has its own `setting_version`, raised only by the owner's changes; a visibility change, `DELETE` and a decision all return `503` pending or `200` confirmed, and a repeat gets the first one's state. A visibility repeat is known by finding the version one higher with the same setting; if the owner has since made a newer change, the repeat still gets `409`, so it can't undo that change. (2) Parts and pieces are recorded by object name and found by listing, with no catalog rows; a new leader lists 34,000 videos in 4 s after 15 s to elect (simulated count, assumed listing rate), inside NFR4's minute. The video row now shows the plan and due times that leader reads. (3) The data model shows the decision copy, its fields and its `as_of` per slice; it is a key-value store on flash, 11 TB and up to 650,000 lookups a second a copy. Such a store keeps old rows for a while, so FR5's sum now counts 9 days to purge them. (4) "Can't decide" at a renewal is retried, ever less often, until the grant ends; only "not allowed" is final; a renewal brings newly ready versions, which the player learns with its next piece. No conflict with a requirement. The replaced option (one version number per row) and the catalog rows are under the Appendix's minor rivals. To stay in budget, the schema moved from a text block to an `erDiagram`, the withdrawal got its own sequence diagram, and the Appendix's region bandwidth went, since nothing used it. Edited: Estimates (wording only), Overview (wording only), API, Data model and storage, Encoding, Edge Serving, Alternatives Considered (wording only), Failure Modes and Observability (wording only), Appendix, References, Evidence.

## Objection responses
