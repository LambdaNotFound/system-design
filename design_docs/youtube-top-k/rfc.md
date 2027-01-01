# RFC: YouTube Top K

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

YouTube starts up to 280,000 plays a second (assumed), and nothing counts them. A counter per video, sorted on demand, has a hot row, scans billions and knows only "ever".

## Terminologies

| Term | Meaning |
| --- | --- |
| **Sender** | A server that passes approved views on. |
| **Cut** | A saved position in every log partition. Between two cuts lies a **step**. |
| **Slice** | One of 256 groups of videos. |
| **Cell** | One video's count in one minute or hour. |

## Problem Statement

A running top 1,000 breaks when old views leave the window: the video that should move up was thrown away. The forcing question is how to count each view once, and know what a list holds, through crashes, late views and the judge's rulings.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can ask for the K most viewed public videos, K up to 1,000, in the latest list of the last 60 full minutes, the last 1,440 full minutes or ever, each made every minute, or of the last 720 full hours, made every hour, and gets their IDs in order with exact counts of the views and rulings saved here by the list's cutoff, ties by lower video ID, and the window's start and end. |
| FR2 | Every view that the judge approved, except those EC3 and LLD4 refuse, counts once however often it is sent, in the minute its play started: it is in every list whose window covers that minute and whose cutoff came after it was saved here, published lists are not rewritten, and a view or repeat that reaches us more than 24 hours after its start is dropped and its number reported (assumed). |
| FR3 | The judge can take back a number of views of one video in each of some minutes, in one ruling that applies whole, and once however often it is sent, to every list with a later cutoff that covers those minutes, and is refused whole if any of them is more than 31 days old (assumed). |
| FR4 | A video that becomes private, blocked or deleted leaves every list, published ones included, as an exception to FR2, and the next one moves up; made public again, it returns with the next list at the rank of its count, which went on growing, while a deleted one never returns and everything held about it but its ID is erased within 40 days (assumed). |
| FR5 | An operator can have one video's count in a list published in the last 5 days worked out again from stored views and rulings up to that list's cutoff, "ever" starting from the given or a saved total, and can correct the minutes or hours that were wrong, and "ever" with them, or "ever" alone, from the next list on, and once a day one list per window is worked out again over all videos, with an alarm on any difference (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 280,000 views a second at peak and 12 billion a day, 150 million different videos in an hour, up to 30% of all views on one, 1,000 rulings a minute with 1 million minutes in all, 100,000 reads a second, a catalog growing from 20 to 57 billion videos, and twice the views by adding machines without stopping, while lists stay exact but may be 15 minutes late, as an exception to NFR2 (assumed). |
| NFR2 | **Freshness.** In a month, 99% of the hour's, day's and "ever" lists are out within 1 minute of their window's end, with a cutoff 10 seconds after it, and of the 30 days' within 5, with the first minute's cutoff after it that passes NFR3, where a skipped list is a miss, but misses under a row that is an exception to this one don't count (assumed). |
| NFR3 | **Never silently incomplete.** As an exception to FR1, a list is skipped if, at its cutoff, silent senders carry more than 40% of all recent views, or late ones, who are not silent but had not said that all their views started up to the last full minute were saved here, more than 1%, though the 30 days' list tries again at each minute's cutoff until the next hour. A sender is silent once it has said nothing for 2 minutes while views could be saved, and stays so, at the share it had when last heard, until it has caught up or an operator has retired it. Any other list comes out once everything saved before its cutoff is counted, unless a newer one is out, and says what share the late and the silent carry (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses no saved view, ruling or total and counts none twice, new lists are out within 5 minutes and on time within 15, unless NFR3 skips them, and after up to an hour without counting or saving views they are on time within another hour, as an exception to NFR2 (assumed). |
| NFR5 | **Reading.** 99.99% of reads in a month are answered, 99% within 100 ms at our servers, from the last published list, with its age, and a hidden video is gone from all lists within 1 minute of the other service saying so, and that service's last word holds while it is down (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Views come at three times the peak for 10 minutes: all are saved, lists may be late, and are on time again within 30 minutes of its end, as an exception to NFR2 (assumed). |
| EC2 | The place where views are saved is down: they are not saved, and their senders keep them and send them again for up to FR2's 24 hours, and lists are skipped until NFR3 allows one, as an exception to NFR2. |
| EC3 | A view comes from a server whose clock is more than a minute ahead: it is refused for good and counted as dropped, with an alarm, and its sender counts as silent under NFR3 until the clock is right (assumed). |
| EC4 | A list has fewer than K videos to show, because its window began a short while ago, because too few have a count above zero, or because more than 1,000 of its videos and their replacements were hidden since it was made: it is shorter and says so, as an exception to FR1 (assumed). |
| EC5 | A ruling comes before the views it takes back: it applies at once, one video's count in a minute or hour may be below zero until they come, a video whose count in a window is zero or less isn't listed there, and a minute's or hour's count still below zero 24 hours after the ruling is reported and left as it is (assumed). |

### Out of Scope

- Trending or other scores; lists by country, category, language or person; chosen windows, past charts, channels, playlists, rank changes, live or unique viewers, watch time: other products.
- Titles, thumbnails, the watch page's counter, judging and reinstating views: other services.
- Losing the region (LLD1).

## Estimates

On NFR1's assumed load:

- **Intake.** A burst is 840,000 views/s. One video's 30%, 252,000/s, swamps a partition: split by view ID.
- **Counting.** Clearing an hour's backlog in an hour (NFR4) takes twice the peak, 560,000/s. Each is 4 writes (ID, minute, hour, "ever") on 2 copies: 4.5 million/s, 52 machines at a RocksDB benchmark's 87,000. 72 leave room.
- **Day.** At most 12 billion minute cells × 16 B = 192 GB: two copies take 5.3 GB of a machine's memory. One core summed a slice in 0.23 s, so lists are summed anew.
- **30 days.** 150 million × 720 hours × 12 B = 1.3 TB: 36 GB a machine, 36 s at 1 GB/s (unmeasured): anew too.
- **Ever.** 57 billion × 16 B = 912 GB: too much to read each minute.
- **Step files.** 72 machines × 256 whole files ÷ 10 s = 1,840 reads/s, doubled when catching up.
- **Reads.** 100,000/s × 25 KB = 2.5 GB/s: 12 servers' memory.

## Proposed Solution

### Overview

This RFC defines lists exact over what was saved before their cut: each names its late and silent senders' share. A cut every 10 seconds fixes what a step holds, and two copies of each counter, in different zones, process it. Counting speed is untested.

The architecture:

```mermaid
flowchart TB
  senders(["Senders, the judge"]):::external
  feed(["Status feed"]):::external
  pages(["Pages"]):::external

  subgraph zones [Three zones]
    intake("Intake ×N")
    timekeeper("Timekeepers ×2")
    log[("Log, Kafka<br/>views and events")]:::store
    control[("Control database<br/>cuts, senders, lists")]:::store
    subgraph fleet [72 machines]
      checkers("ID checkers ×256<br/>two copies, in two zones")
      slices("Slices ×256<br/>two copies, in two zones")
    end
    objects[("Object storage<br/>step files, slice bests,<br/>daily copies, archive")]:::store
    publisher("Publisher")
    recount("Hourly archive,<br/>daily recount")
    readers("Readers ×N")
  end

  senders ==>|views, rulings, reports| intake
  feed -->|hide, show, delete| intake
  intake ==>|append| log
  intake -->|reports, feed position| control
  timekeeper -->|marks| log
  control <-->|reports in, cuts out| timekeeper
  log ==>|views between two cuts| checkers
  log -->|rulings, status, corrections| slices
  checkers ==>|step files| objects
  objects ==>|step files| slices
  slices ==>|best 2,000, daily copies| objects
  objects ==>|all 256 slices' bests| publisher
  publisher ==>|lists| control
  control ==>|newest lists| readers
  feed -->|hide, show, delete| readers
  readers ==>|top K, hidden ones out| pages
  log -.->|views, rulings| recount
  recount <-.->|archive, daily copies| objects
  recount -.->|corrections| log

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style zones fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style fleet fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue** servers, **green** stores, **gray** outside.
- **Thick:** views to lists; **thin:** reports, cuts, rulings, hides; **dashed:** archive, recount.

Deep dives: Cuts and Steps (once, nothing missing unnoticed), Slices (sliding windows).

### API

Callers are limited by service.

- `GET /lists/{hour|day|month|ever}?k=` (FR1): items, window, cutoff, age, `counting_since` (LLD4), late and silent shares, `short` and why (EC4). `400` past 1,000, `503` before the first list. Unpaged.
- `POST /views`: up to 1,000 of view ID, video, start. Each is `saved`, or `dropped` for good: over 24 hours old (FR2), a minute ahead (EC3), before the start moment (LLD4). Repeats are safe.
- `POST /reports`: sender, its clock, `saved_up_to`, `recent_views` (LLD2).
- `PUT /rulings/{id}` (FR3): video, count per minute. Repeats change nothing. `410` past 31 days, `429` past NFR1's rate.
- `POST /recounts`: list, video; `404` past 5 days. `GET /recounts/{id}`: both counts, wrong cells, correction's outcome (FR5).
- `POST /corrections/{recount}`: cells and "ever", or "ever" alone.
- `POST /senders/{id}/retire`.

### Data model and storage

Access patterns: is this view ID new; change a cell; read all cells by video, the newest list, one video's stored views.

```mermaid
erDiagram
    VIEWS["views: log"] {
        id view_id "picks one of 256 partitions"
        id video
        time start
        time received "kept 3 days"
    }
    EVENTS["events: log"] {
        id video "picks one of 256 partitions"
        body event "ruling, status, copy cells, correction; kept 3 days"
    }
    SENDERS["senders: control database"] {
        id sender PK
        time saved_up_to
        int recent_views "last 10 minutes, saved or not, so a stuck sender still shows"
        int last_cut "when last heard"
        enum state
    }
    CUTS["cuts: control database"] {
        int step PK "a second cut with this number is refused"
        list positions "one per partition"
        minute closes "last full minute"
        share late
        share silent
        bool passes "NFR3"
        list feed "status changes up to here lie before the cut"
    }
    FEED["status feed progress: control database"] {
        int feed_partition PK
        position logged_up_to
    }
    IDS["ids: RocksDB, one per partition"] {
        hour start_hour PK "dropped by the step's first cut"
        id view_id PK "kept 25 hours"
        int step "one row, last committed"
    }
    FILES["step files: object storage"] {
        int step PK
        int partition PK
        rows changes "video, minute, count, kept 3 days"
    }
    SLICE["cells: RocksDB, one per slice"] {
        enum kind PK "minute or hour"
        id video PK
        time start PK "kept 25 hours or 32 days"
        int count "a day of minutes is also in memory"
    }
    COPIES["slice copies: object storage"] {
        date day PK
        int slice PK "kept 3 days"
        int step "the last one inside"
        file store "a frozen copy of its RocksDB"
    }
    TOTALS["totals: same RocksDB"] {
        id video PK
        int ever
        enum status "public, hidden, deleted"
        int status_version
        int last_correction "its step"
    }
    SEEN["rulings seen: same RocksDB"] {
        id ruling PK "kept 32 days"
        int step "one row, last committed"
    }
    LISTS["lists: control database"] {
        enum window PK
        time end PK "kept 5 days"
        int step
        list feed "its cut's"
        rows best "2,000 of video, count, status version"
    }
    RECOUNTS["recounts: control database"] {
        id recount PK
        id video
        int step "of the copied cells"
        rows differences "by cell, and in ever"
        enum outcome "none, applied, refused"
    }
    ARCHIVE["archive: object storage"] {
        hour arrival PK
        id video PK "kept 36 days"
        rows views "view ID, minute, step"
        rows rulings
    }
    SAVED["saved totals: object storage"] {
        date day PK
        id video PK "kept 7 days"
        int ever
    }
    VIEWS }o--|| CUTS : "lie before"
    EVENTS }o--|| CUTS : "lie before"
    SENDERS }o--|| CUTS : "are checked at"
    FEED }o--|| CUTS : "is read before"
    CUTS ||--o{ FILES : "bounds"
    CUTS ||--o{ ARCHIVE : "bounds"
    IDS ||--o{ FILES : "keep repeats out of"
    FILES }o--o{ SLICE : "change"
    SEEN }o--o{ SLICE : "keep repeats out of"
    SLICE }o--o{ COPIES : "are saved daily in"
    SLICE }o--|| TOTALS : "add up to"
    SLICE }o--o{ LISTS : "are summed into"
    TOTALS }o--o{ LISTS : "are ranked in"
    ARCHIVE }o--o{ SAVED : "is added to"
    SAVED ||--o{ RECOUNTS : "start 'ever' in"
    LISTS ||--o{ RECOUNTS : "are checked by"
```

- **Kafka**, a replicated log, answers once two zones hold a record (NFR4).
- **RocksDB**, a store inside the process, commits a step's changes with its number.
- Object storage and the control database must survive zone loss.

### Intake

Stateless servers check and append. A ruling is one record, so it applies whole (FR3). With the log down, senders keep views (EC2).

### Cuts and Steps

A cut, every 10 seconds:

```mermaid
sequenceDiagram
    participant V as Sender
    participant I as Intake
    participant L as Log
    participant T as Timekeeper
    participant D as Control database
    V->>I: views
    I->>L: append, by view ID
    L-->>I: held in two zones
    I-->>V: saved
    V->>I: report: all started before 12:00 are saved
    I->>D: sender's row, and how far<br/>the status feed is logged
    Note over T: 12:00:10
    T->>D: 1. read all reports and the feed's position
    T->>I: 2. mark all 512 partitions
    I->>L: append marks
    L-->>T: their positions
    T->>D: 3. insert cut 4711: positions, closes 12:00,<br/>shares, passes, feed position
    Note over T,D: of two timekeepers, the second to insert cut 4711<br/>is refused, and its marks mean nothing
```

Its step:

```mermaid
sequenceDiagram
    participant S as Log and cuts
    participant Q as ID checker<br/>two copies
    participant F as Object storage
    participant C as Slice<br/>two copies
    participant P as Publisher
    S-->>Q: views between cuts 4710 and 4711
    Note over Q: drop IDs seen before, then add up by video<br/>and minute, which leaves a hot video few rows
    Q->>F: file 4711 of this partition
    Note over Q: then commit the IDs and step 4711.<br/>A crash before it: same input, same file
    F-->>C: all 256 files, read whole,<br/>once for all slices of a machine
    S-->>C: its events between the cuts
    Note over C: commit cells, ruling IDs and step 4711 together
    C->>F: its best 2,000 per window
    Note over C: after a restart, first writes<br/>its last step's lists again
    F-->>P: once all 256 slices are there
    Note over P: insert the lists for 12:00
    Note over S,P: due by 12:01:00, at peak out by about 12:00:25 (assumed):<br/>checkers 5 s, slices 5 s, lists and publishing 5 s
```

**Once (FR2).** A repeat reaches the partition that remembers its ID. A step's input is fixed and its work deterministic, so a crashed copy redoes it and either copy's files serve. IDs expire by a step's first cut, not the clock, so a stall forgets none.

**Nothing missing unnoticed (NFR3).** Reports are read before partitions are marked, so views they vouch for lie before the cut. A list needs all 256 slices and a passing cut: at most 1% late, 40% silent.

```mermaid
stateDiagram-v2
    Live: Live, or late if saved_up_to is before the end of the minute the cut closes
    Silent: Silent, keeps the share it had
    Retired: Retired, not counted
    [*] --> Live: first report
    Live --> Silent: no report in 12 cuts (a cut needs every partition,<br/>so views could be saved), or clock a minute ahead (EC3)
    Silent --> Live: right clock, and all saved up to the last full minute
    Silent --> Retired: operator
    Retired --> Live: reports again
```

**Failures (NFR4).** A lost zone's senders are late, then silent after 12 cuts: lists return in about 4 minutes. New machines clone copies at a step (NFR1).

**Pros:** copies need no coordination. **Cons:** double work, and one stuck partition stops all lists.

### Slices

A list is summed from cells, so late views, rulings and corrections only change cells. The day's minute cells sit in memory, sorted by video; RocksDB is the committed copy. One thread per slice runs each step:

```mermaid
flowchart TD
    A["Each change: video, minute, count<br/>(below zero for a ruling)"] --> S{"Before the<br/>start moment?"}
    S -->|"yes, a ruling (LLD4)"| E["Add to 'ever'"]
    S -->|no| M["Add to the minute's cell,<br/>if under 25 hours old"]
    M -.-> W["Minute or hour cell<br/>now below zero? Kept, and<br/>the daily recount reports it (EC5)"]
    M --> B{"Is its minute<br/>already closed?"}
    B -->|"yes, it's late"| H["Add to the hour's cell<br/>and 'ever'"]
    B -->|"no, it waits"| X
    E --> X
    H --> X
    X{"Does this step<br/>close a minute?"} -->|no| K["Commit"]
    X -->|yes| N["Add its cells to their<br/>hours and 'ever'"]
    N --> K2["Commit, then merge the<br/>minute's changes into<br/>the array in memory"]
    K2 --> P{"Does the<br/>cut pass?"}
    P -->|no| Z["No list"]
    P -->|yes| R["Go through the array,<br/>sum each video's last<br/>60 and 1,440 minutes,<br/>keep the best 2,000, half<br/>of them spare (EC4): public,<br/>above zero, ties by lower ID"]
    P -->|"yes, and it's<br/>the hour's first"| Y["A second thread sums<br/>720 hour cells a video<br/>from a frozen copy:<br/>the 30 days' best 2,000"]
```

A video lives in one slice, so merging every slice's best 2,000 is exact.

**Ever.** Only rulings and corrections lower it, so videos above a floor stay in memory. With under 2,000 public ones left, a full scan lowers the floor.

**Pros:** correcting a cell corrects its lists. **Cons:** 5.3 GB a machine, and a half-minute reload on restart (assumed, Appendix).

### Lists and hiding

Readers follow the status feed, so hiding works while counting doesn't (NFR5, FR4):

```mermaid
sequenceDiagram
    participant S as Status feed
    participant I as Intake, log
    participant C as Slice
    participant D as Lists
    participant R as Reader
    participant P as Page
    R->>D: each second: a newer list?
    D-->>R: feed position 90 and 2,000 videos,<br/>video 7 public as of version 3
    S->>R: position 91: video 7 hidden, version 4
    S->>I: the same
    P->>R: GET /lists/day?k=1000
    R-->>P: the first 1,000 without video 7
    Note over R: a restarted reader serves only after<br/>replaying the feed from its oldest list's position:<br/>earlier changes were logged before that list's cut
    I-->>C: with the next step: status hidden, still counted
    S->>R: video 7 public again, version 5
    Note over R: hidden until a list has version 5
    S->>I: the same
    I-->>C: with the next step
    C->>D: next list has video 7, version 5
    R->>D: a newer list?
    P->>R: GET /lists/day?k=1000
    R-->>P: with video 7: no hide newer than version 5
    Note over S,C: deleted instead: its cells and total go,<br/>and later views of it are ignored for good
```

### Recount and correction

An hourly job archives views and rulings by video for 36 days, except deleted videos' (FR4). A recount works out a video's count from the archive, and checks its slice's cells and "ever", copied at one step; a correction adds the differences, unless another came since. Daily, separate code recounts a list per window, saves new "ever" totals, and reports minutes and hours below zero a day after a ruling (EC5).

## Alternatives Considered

### Cuts and Steps

**Chosen:** Saved cuts, IDs checked before summing, two copies.

- **One log, split by video, one commit.** Pro: one stage, no files. Con: a hot video swamps a partition, and splitting it separates repeats (FR2).
- **Flink, a stream processor.** Pro: proven code checkpoints state with log positions. Con: lists await a lost machine's restore, which our second copy avoids: 6 minutes at 100 MB/s (Appendix); NFR4's 5 needs about 250, unmeasured.
- **A log topic instead of step files.** Pro: a slice reads one partition in order. Con: two copies can triple the log's records, and a crashed one's open transaction blocks every slice until timeout.

### Slices

**Chosen:** Exact cells for every video, summed in memory for each list.

- **A frequent-items sketch.** Pro: fixed memory, usually small errors. Con: telling the hour's rank 1,000 from 1,001 takes 1.2 GB against 2.4 exact (LLD3).
- **Running sums, minus expired minutes.** Pro: reads three minutes' cells, not 1,440. Con: one missed change stays wrong (FR1) until the daily recount.

### Storage

**Chosen:** RocksDB, inside the counting process.

- **ClickHouse, a column database.** Pro: built-in replication and fast sums. Con: "ever" reads 912 GB a minute, or needs a floor that doesn't commit with its tables (NFR4).

## Failure Modes and Observability

Three failure modes matter:

- **A step sticks.** A record crashes both copies, or storage or the database is slow: lists freeze, someone is paged.
- **Both copies of a slice or ID checker are lost.** Daily copies and later steps rebuild a slice in under an hour, and 25 hours of log the IDs in 9 minutes (assumed, Appendix): no lists meanwhile.
- **A count is wrong.** The daily recount alarms, but readers see it.

Metrics that track:

- List age, step and feed lag, shares, files that differ.
- Views dropped, by reason (FR2, EC3), cells below zero (EC5).

## Open Questions

1. **Can senders vouch for their views within 10 seconds?** Current design: assumed. If not, NFR3 covers only our counting.
2. **Is a zone at most 40% of views?** Current design: assumed. If not, its loss stops lists.
3. **Can the judge rule by minute?** Current design: assumed. If not, view IDs take 5.8 TB.
4. **Are 150 million videos viewed an hour?** Current design: assumed. At 400 million, 1.3 TB become 3.5.
5. **Is the status feed replayable?** Current design: assumed. If not, a restarted reader replays our events log from its lists' cuts, and serves once that reaches where it joined the feed: fewer readers meanwhile.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Steps | ID checkers, redo, 560,000/s (FR2, NFR4). | none |
| 2 | Slices | Cells, lists, rulings, rebuild (FR1, FR3, EC5, LLD3, LLD4). | Task 1 |
| 3 | Cuts | Intake, timekeeper (NFR3, EC2, EC3). | **play servers** (external, reports) |
| 4 | Lists | Publisher, readers (FR1, FR4, NFR2, NFR5, EC4). | Task 2 |
| 5 | Recount | Archive, corrections (FR5). | Task 2 |
| 6 | Drill | Burst, zone loss, doubling (NFR1, NFR4, EC1). | Task 3, Task 4 |

## Appendix

Arithmetic behind a reload, a rebuild and a lost zone (assumed):

| Step | Arithmetic | Time |
| --- | --- | --- |
| Reload: minute cells | 192 GB × 2 ÷ 72 = 5.3 GB, at 1 GB/s | 5 s |
| Reload: "ever" | 912 GB × 2 ÷ 72 = 25 GB, at 1 GB/s | 25 s |
| Copy | 0.75 GB of minutes + 5.1 of hours + 3.6 of totals = 9.4; × 256 = 2.4 TB a day | |
| Day's list from flash instead | 5.3 GB a minute beside the writes, at 1 GB/s (unmeasured) or a benchmark's 0.3 | 5 to 18 s |
| Rebuild: fetch | 9.4 GB at 100 MB/s | 2 min |
| Rebuild: read a day's steps | 8,640 × 256 file parts, at 5,000/s | 7 min |
| Rebuild: apply them | 47 million changes × 3 writes, at 87,000/s on an idle machine | 27 min |
| Rebuild from the archive instead | 1.4 billion views, at 87,000/s | 4.5 h |
| Rebuild: an ID checker | 25 hours of log, 49 million IDs, at 87,000/s | 9 min |
| Flink: a lost machine | 200 GB of IDs + 200 of minutes + 1,300 of hours + 912 of totals, ÷ 72 = 36 GB, at 100 MB/s | 6 min |
| Lost zone: its senders are silent | 12 cuts | 2 min |
| Lost zone: new log leaders | a guess | 20 s |
| Lost zone: next minute's cut | at most | 1 min |
| Lost zone: list out | nothing reloads: the other copies hold their cells | 25 s |

## References

- [Kafka: Design](https://github.com/apache/kafka/blob/53afea8b2cd63cffb9bf8bff93969da1240b1025/docs/design/design.md), when a record counts as committed.
- [Kafka: `KafkaConsumer.java`](https://github.com/apache/kafka/blob/53afea8b2cd63cffb9bf8bff93969da1240b1025/clients/src/main/java/org/apache/kafka/clients/consumer/KafkaConsumer.java), how an open transaction holds readers back.
- [RocksDB: `write_batch.h`](https://github.com/facebook/rocksdb/blob/4735ecb1bdcc26c037cca6ecd0107a07caa5017a/include/rocksdb/write_batch.h) and [`checkpoint.h`](https://github.com/facebook/rocksdb/blob/4735ecb1bdcc26c037cca6ecd0107a07caa5017a/include/rocksdb/utilities/checkpoint.h), the atomic commit and the frozen copy; [Performance Benchmarks](https://github.com/facebook/rocksdb/wiki/Performance-Benchmarks), its write rate.
- [Flink: Task Failure Recovery](https://github.com/apache/flink/blob/b7fdd538841d08b9d0f5465347ea24f2dec59092/docs/content/docs/ops/state/task_failure_recovery.md) and [Fault Tolerance](https://github.com/apache/flink/blob/b7fdd538841d08b9d0f5465347ea24f2dec59092/docs/content/docs/learn-flink/fault_tolerance.md), what a rival job rolls back.
- [DataSketches: Frequent Items error table](https://github.com/apache/datasketches-website/blob/e4b4bfbed7a4758df0c215281e5306a1606cbeeb/docs/Frequency/FrequentItemsErrorTable.md), the sketch's bound.
- [RFC: YouTube](../youtube/rfc.md), where the plays start.
- *Designing Data-Intensive Applications*, the chapter on stream processing.

