# RFC: YouTube Top K

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

YouTube starts up to 280,000 plays a second (assumed), each approved by a judge, and nothing counts them. A counter per video, sorted on demand, has a hot row, scans billions and knows only "ever".

## Terminologies

| Term | Meaning |
| --- | --- |
| **Sender** | A server that passes approved views on. |
| **Cut** | A saved position in every log partition. Between two cuts lies a **step**. |
| **Slice** | One of 256 groups of videos. |
| **Cell** | One video's count in one minute or hour. |

## Problem Statement

A running top 1,000 breaks when old views leave the window: the video that should move up was thrown away. A list made while senders or counters lag looks right but isn't. The forcing question is how to count each view once, and know what a list holds, through crashes, late views and the judge's rulings.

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

- **Intake.** A burst is 840,000 views/s × 100 B = 84 MB/s. One video's 30%, 252,000/s, would swamp a partition: split by view ID.
- **Counting.** Clearing an hour's backlog in an hour (NFR4) takes twice the peak, 560,000/s (Task 1).
- **Day.** At most 12 billion minute cells × 16 B = 192 GB, 47 million a slice. One core summed those in 0.4 s, so each list sums anew.
- **30 days.** 150 million × 720 hours × 12 B = 1.3 TB. Two copies on 48 machines, 54 GB each, read in a minute at 1 GB/s (assumed): anew too.
- **Ever.** 57 billion × 16 B = 912 GB: too much to read each minute.
- **Reads.** 100,000/s × 25 KB = 2.5 GB/s: 12 servers' memory.

## Proposed Solution

### Overview

This RFC defines lists that are exact over what was saved before their cut, not over every play: a list names its late and silent senders' share, while dropped views show only in metrics. A cut every 10 seconds fixes what a step holds, and two copies of each counter process it. Counting speed is untested.

*Diagram: senders, judge, intake, log; timekeeper, control database; ID checkers, step files, slices, two copies; publisher, lists, readers; status feed to readers and intake; archive, recount; three zones.*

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
        body event "ruling, status, copy cells, correction"
    }
    SENDERS["senders: control database"] {
        id sender PK
        time saved_up_to
        int recent_views
        int last_cut "when last heard"
        enum state
    }
    CUTS["cuts: control database"] {
        int step PK
        list positions "one per partition"
        minute closes "last full minute"
        share late
        share silent
        bool passes "NFR3"
    }
    IDS["ids: RocksDB, one per partition"] {
        hour start_hour PK
        id view_id PK "kept 25 hours"
        int step "one row, last committed"
    }
    FILES["step files: object storage"] {
        int step PK
        int partition PK
        rows changes "video, minute, count, kept 3 days"
    }
    SLICE["cells: RocksDB, one per slice"] {
        id video PK
        time minute_or_hour PK "kept 25 hours or 32 days"
        int count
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
    CUTS ||--o{ FILES : "bounds"
    CUTS ||--o{ ARCHIVE : "bounds"
    IDS ||--o{ FILES : "keep repeats out of"
    FILES }o--o{ SLICE : "change"
    SEEN }o--o{ SLICE : "keep repeats out of"
    SLICE }o--|| TOTALS : "add up to"
    SLICE }o--o{ LISTS : "are summed into"
    TOTALS }o--o{ LISTS : "are ranked in"
    ARCHIVE }o--o{ SAVED : "is added to"
    SAVED ||--o{ RECOUNTS : "start 'ever' in"
    LISTS ||--o{ RECOUNTS : "are checked by"
```

- **Kafka**, a replicated log, answers once two zones hold a record (NFR4).
- **RocksDB**, a store inside the process, commits a step's changes with its number.
- The SQL control database and object storage survive a zone.

### Intake

Stateless servers check and append. A ruling is one record, so it applies whole (FR3). With the log down they refuse, and senders keep views (EC2).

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
    I->>D: sender's row
    Note over T: 12:00:10
    T->>D: 1. read all reports
    T->>I: 2. mark all 512 partitions
    I->>L: append marks
    L-->>T: their positions
    T->>D: 3. insert cut 4711: positions, closes 12:00, shares, passes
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
    Note over Q: drop IDs seen before,<br/>add up by video and minute
    Q->>F: file 4711 of this partition
    Note over Q: then commit the IDs and step 4711.<br/>A crash before it: same input, same file
    F-->>C: its part of all 256 files
    S-->>C: its events between the cuts
    Note over C: commit cells, ruling IDs and step 4711 together
    C->>F: its best 2,000 per window
    Note over C: after a restart, first writes<br/>its last step's lists again
    F-->>P: once all 256 slices are there
    Note over P: insert the lists for 12:00
    Note over S,P: due by 12:01:00, at peak out by about 12:00:25 (assumed):<br/>checkers 5 s, slices 5 s, lists and publishing 5 s
```

**Once (FR2).** A repeat reaches the partition that remembers its ID. Adding up afterwards leaves a hot video few rows. A step's input is fixed and its work deterministic: a crashed copy redoes it, and either copy's files do.

**Nothing missing unnoticed (NFR3).** Reports are read before the marks go in, so views a report vouches for lie before the cut. A list needs all 256 slices and a cut that passes: late senders carry at most 1%, silent ones 40%.

```mermaid
stateDiagram-v2
    Live: Live, or late if saved_up_to is before the end of the minute the cut closes
    Silent: Silent, keeps the share it had
    Retired: Retired, not counted
    [*] --> Live: first report
    Live --> Silent: no report in 12 cuts, or clock a minute ahead (EC3)
    Silent --> Live: right clock, and all saved up to the last full minute
    Silent --> Retired: operator
    Retired --> Live: reports again
```

A cut needs every partition, so counting cuts measures silence only while views could be saved. Shares come from `recent_views`, what a sender took on in 10 minutes, saved or not: saved ones would hide one that can't save.

**Failures (NFR4).** A lost zone's senders are late, then silent after 12 cuts: lists return in about 4 minutes. Every counter's other copy is in another zone, under its usual load. New machines clone copies at a step (NFR1).

**Pros:** copies need no coordination. **Cons:** double work, and one stuck partition stops all lists.

### Slices

A list is summed from cells, never kept running: late views, rulings and corrections change cells, and a minute that leaves needs no subtracting. One thread per slice runs each step:

```mermaid
flowchart TD
    A["Each change: video, minute, count<br/>(below zero for a ruling)"] --> S{"Before the<br/>start moment?"}
    S -->|"yes, a ruling (LLD4)"| E["Add to 'ever'"]
    S -->|no| M["Add to the minute's cell,<br/>if under 25 hours old"]
    M -.-> W["Minute or hour cell<br/>now below zero? Kept, and<br/>checked after 24 hours (EC5)"]
    M --> B{"Is its minute<br/>already closed?"}
    B -->|"yes, it's late"| H["Add to the hour's cell<br/>and 'ever'"]
    B -->|"no, it waits"| X
    E --> X
    H --> X
    X{"Does this step<br/>close a minute?"} -->|no| K["Commit"]
    X -->|yes| N["Add its cells to their<br/>hours and 'ever'"]
    N --> K2["Commit"]
    K2 --> P{"Does the<br/>cut pass?"}
    P -->|no| Z["No list"]
    P -->|yes| R["Read minute cells by video,<br/>sum the last 60 and 1,440,<br/>keep the best 2,000: public,<br/>above zero, ties by lower ID"]
```

A video lives in one slice, so merging every slice's best 2,000 is exact. Half are spare (EC4).

**30 days.** At the hour's first passing cut, a second thread sums hour cells from a frozen on-disk copy.

**Ever.** Only rulings and corrections lower "ever", so a slice keeps all videos at or above a floor in memory. With under 2,000 public ones left, a scan of all 3.6 GB lowers it.

**Pros:** correcting a cell corrects its lists. **Cons:** reads up to 192 GB a minute.

### Lists and hiding

Readers follow the status feed themselves, so hiding works while counting doesn't (NFR5, FR4):

```mermaid
sequenceDiagram
    participant S as Status feed
    participant I as Intake, log
    participant C as Slice
    participant D as Lists
    participant R as Reader
    participant P as Page
    R->>D: each second: a newer list?
    D-->>R: 2,000 videos, video 7 public as of version 3
    S->>R: video 7 hidden, version 4
    S->>I: the same
    P->>R: GET /lists/day?k=1000
    R-->>P: the first 1,000 without video 7
    Note over R: a restarted reader first replays<br/>the feed from the list's cut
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

An hourly job archives views and rulings by video for 36 days, but none of deleted videos (FR4).

```mermaid
sequenceDiagram
    participant O as Operator
    participant A as API
    participant L as Log
    participant C as Slice
    participant D as Control database
    participant J as Recount job
    participant R as Archive
    O->>A: POST /recounts: list, video
    A->>L: event: copy this video's cells
    C->>D: cells as of step 5000
    J->>R: this video's views and rulings,<br/>once archived up to step 5000
    Note over J: distinct view IDs up to the list's cut: its count.<br/>Up to step 5000: each cell, and "ever" from a saved total
    J->>D: both counts, and each cell's difference
    O->>A: POST /corrections/recount
    A->>L: event: the differences
    Note over C: if corrected since step 5000: refused.<br/>Else added, whatever was counted meanwhile
    C->>D: applied or refused, and the next list
```

Daily, separate code recounts a list per window over all videos and saves the next total.

## Alternatives Considered

### Cuts and Steps

**Chosen:** Saved cuts, IDs checked before adding up, two copies.

- **One log split by video, IDs and counts in one commit.** Pro: one stage, no files. Con: one video's 252,000 views/s hit one partition, and splitting it only while hot parts a repeat from its original (FR2).
- **Flink, a stream processor, with checkpoints.** Pro: proven code saves state and log positions together. Con: one lost machine rolls every task back to a checkpoint, and FR5 still needs each list's cut.

### Slices

**Chosen:** Exact cells for every video, summed for each list.

- **A frequent-items sketch.** Pro: fixed memory, usually small errors. Con: telling the hour's ranks 1,000 and 1,001 apart, by 26 views, takes 1.2 GB against 2.4 exact, and LLD3 forbids less.
- **Running sums, minus expired minutes.** Pro: reads three minutes' cells, not 1,440. Con: one missed change stays wrong (FR1), to save 0.4 s.

### Storage

**Chosen:** RocksDB, inside the counting process.

- **ClickHouse, a column database, queried each minute.** Pro: replication and fast sums, built in. Con: "ever" reads 912 GB a minute, or needs our floor beside it, which doesn't commit with its tables (NFR4).

## Failure Modes and Observability

Four failure modes matter:

- **A step sticks.** A record crashes both copies, or storage or the database is slow. Lists freeze and someone is paged.
- **Both copies of a slice are lost.** Rebuilt from saved totals and archive: lists stop for hours.
- **A count is wrong.** The daily recount alarms, but readers see it.
- **Senders are cut off.** Past 40% silent, lists stop.

Metrics that track:

- List age, step lag, shares, copies whose files differ.
- Views dropped, by reason (FR2, EC3), cells below zero (EC5).

## Open Questions

1. **Can senders say "all saved up to here" within 10 seconds?** Current design: assumed. If not, NFR3 covers only our counting.
2. **Is a zone at most 40% of views?** Current design: assumed. If not, its loss stops lists.
3. **Can the judge rule by minute?** Current design: assumed. If not, view IDs take 5.8 TB.
4. **Are 150 million videos viewed an hour?** Current design: assumed. At 400 million, 1.3 TB become 3.5.
5. **Is the status feed replayable, with versions?** Current design: assumed. If not, we store it.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Steps | ID checkers, redo, 560,000/s (FR2, NFR4). | none |
| 2 | Slices | Cells, lists, rulings (FR1, FR3, EC5, LLD3, LLD4). | Task 1 |
| 3 | Cuts | Intake, timekeeper (NFR3, EC2, EC3). | **play servers** (external, reports) |
| 4 | Lists | Publisher, readers (FR1, FR4, NFR2, NFR5, EC4). | Task 2 |
| 5 | Recount | Archive, corrections (FR5). | Task 2 |
| 6 | Drill | Burst, zone loss, doubling (NFR1, NFR4, EC1). | Task 3, Task 4 |

## References

- [Kafka: Design](https://github.com/apache/kafka/blob/53afea8b2cd63cffb9bf8bff93969da1240b1025/docs/design/design.md), when a record counts as committed.
- [RocksDB: `write_batch.h`](https://github.com/facebook/rocksdb/blob/4735ecb1bdcc26c037cca6ecd0107a07caa5017a/include/rocksdb/write_batch.h) and [`checkpoint.h`](https://github.com/facebook/rocksdb/blob/4735ecb1bdcc26c037cca6ecd0107a07caa5017a/include/rocksdb/utilities/checkpoint.h), the atomic commit and the frozen copy.
- [Flink: Task Failure Recovery](https://github.com/apache/flink/blob/b7fdd538841d08b9d0f5465347ea24f2dec59092/docs/content/docs/ops/state/task_failure_recovery.md) and [Fault Tolerance](https://github.com/apache/flink/blob/b7fdd538841d08b9d0f5465347ea24f2dec59092/docs/content/docs/learn-flink/fault_tolerance.md), what a rival job rolls back.
- [DataSketches: Frequent Items error table](https://github.com/apache/datasketches-website/blob/e4b4bfbed7a4758df0c215281e5306a1606cbeeb/docs/Frequency/FrequentItemsErrorTable.md), the sketch's bound.
- [RFC: YouTube](../youtube/rfc.md), where the plays start.
- *Designing Data-Intensive Applications*, the chapter on stream processing.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Load: 280,000 views/s, 12 billion a day, 30% on one video, 150 million videos an hour, 57 billion in the catalog, 100,000 reads/s | NFR1 | assumed |
| 84 MB/s at three times the peak, 252,000/s on one video | EC1, NFR1: 3 × 280,000 × 100 B; × 30%. 100 B a view is the scoping record's guess | assumed |
| Counting needs twice the peak; a burst's backlog then clears in 10 minutes, inside EC1's 30 | NFR4: (C − 1) × 1 h ≥ 1 h; EC1: (3 − 2) × 10 min ÷ (2 − 1). Whether ID checkers and slices reach 560,000/s: none yet; measure in Task 1 with RocksDB | assumed |
| 192 GB of minute cells, 47 million a slice | NFR1: at most one cell a view, 12 billion × 16 B; ÷ 256 | assumed |
| One core sums 47 million minute cells into both windows, merges 200,000 changes in and keeps two top-2,000 heaps in 0.25 to 0.40 s | a C program, gcc -O2, 2.3 GHz Xeon, 16 B cells in one sorted array in memory: 119 to 189 million cells/s over three runs | observed |
| 1.3 TB of hour cells, 54 GB a machine, about a minute | NFR1: 150 million × 720 × 12 B; × 2 ÷ 48. 1 GB/s of flash a machine: none yet, measure in Task 2 | assumed |
| 912 GB of totals, 3.6 GB a slice | NFR1: 57 billion × 16 B; ÷ 256 | assumed |
| 2.5 GB/s of reads, 1.7 Gb/s a server on 12, 2.5 on the 8 left after a zone | NFR1: 100,000/s × 1,000 items × 25 B (assumed) | assumed |
| Every list the design makes equals a recount from the log by position, with repeats, views up to the limit late, rulings before their views, repeated rulings, missed cuts and copies restarted from an older commit | a Python model of the steps, slices, closing rule and "ever" floor: 200 random runs, 49,997 lists, no difference, 966 floor scans; files and lists redone after a crash were identical | observed |
| A record is committed once all in-sync replicas have it, with a minimum number of them, isn't lost while one lives, and consumers read only committed records | Kafka: Design, https://raw.githubusercontent.com/apache/kafka/trunk/docs/design/design.md, lines 302 to 309 and 353 to 356, read 12/31/26 | observed |
| A mark's position lies after every view answered before it | only a true leader can commit an append, partitions are ordered (Kafka: Design), and intake answers after the commit | inferred |
| A view a report vouches for lies before the cut | LLD2: a sender vouches after our answer; the report is read before the mark is appended | inferred |
| RocksDB applies a WriteBatch atomically, and a checkpoint is an openable copy at one point in time, hard-linked | https://raw.githubusercontent.com/facebook/rocksdb/main/include/rocksdb/write_batch.h and utilities/checkpoint.h, read 12/31/26 | observed |
| Object storage keeps a copy per zone and shows whole files only | general knowledge; the vendors' pages are blocked here | assumed |
| Lists return about 4 minutes after losing a zone | 12 cuts × 10 s = 2 min, about 20 s for new log leaders (assumed), up to 1 min to the next minute's cut, 25 s to publish: 3 min 45 s, inside NFR4's 5 | assumed |
| Lists are out about 25 s after the minute | cut at 10 s; at half load two stages take half of a 10 s step each; 5 s for sums, merge and insert is a guess | assumed |
| View IDs are kept long enough at 25 hours | FR2: intake takes nothing over 24 hours old, so a repeat of a dropped ID is refused; one hour covers requests in flight | inferred |
| Ruling IDs are kept long enough at 32 days | FR3: a repeat is refused once its oldest minute is 31 days old, at most 31 days after the first copy | inferred |
| A deleted video's data is gone within 40 days | FR4: archived views and rulings arrived before deletion and go after 36 days; log and step files 3 days, lists 5, saved totals 7 | inferred |
| The hour's ranks 1,000 and 1,001 are 26 views apart, and a sketch needs 1.2 GB to tell them apart | the scoping record's Zipf arithmetic: 3.5 × 500 million ÷ 26 = 67 million counters × 18 B; error of at most 3.5/M of the stream and 18 B a counter from https://raw.githubusercontent.com/apache/datasketches-website/master/docs/Frequency/FrequentItemsErrorTable.md and FrequentItemsOverview.md, read 12/31/26 | assumed |
| A keyed streaming Flink job restarts whole: tasks joined by pipelined exchanges are one region, and exchanges are pipelined in streaming mode; recovery rewinds to the last checkpoint, which holds state and log positions | https://raw.githubusercontent.com/apache/flink/master/docs/content/docs/ops/state/task_failure_recovery.md and learn-flink/fault_tolerance.md, read 12/31/26 | observed |
| ClickHouse commits one block of one partition at a time; transactions across tables are experimental and only for tables without replication | ClickHouse docs, commit 89036285, sql-reference/transactions.md, read 12/31/26 in the Russian copy, the only one the repository holds; that our in-memory floor can't commit with them follows | observed |
| 5.8 TB of view IDs if the judge rules by view | scoping record: 12 billion × 16 B × 30 | assumed |
| 36 TB read a day by the recount, 417 MB/s; 43 TB archived | 1.2 TB a day (12 billion × 100 B) × 30, ÷ 86,400 s; × 36 | assumed |
| 3.5 TB of hour cells at 400 million videos an hour | 400 million × 720 × 12 B | assumed |

## Revision log

- R0: first draft.

## Objection responses
