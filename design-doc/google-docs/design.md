# RFC: Google Docs

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People share files, where the last save wins, or lock them.

## Problem Statement

Edits move each other's positions, so copies applying "insert at 120" as received silently differ for good. The forcing question is how to keep one order of edits per document through lost replies, dead machines and weeks offline.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own while the app stays open, which reverses only what that edit itself changed and nobody else has changed since; all copies end the same, with every character saved and not deleted there once. |
| FR2 | A person sees "Saved" only when every edit they made so far, refused ones aside, is stored safely, and others see an edit only once it is; until then it stays on the device, lost only if the device's storage is, and a refused one is taken off the page, together with every later unsaved one on that device to the same document, and kept for copying, with the reason. |
| FR3 | A person can create a document, or open one: an editor who gets one of its 100 places, one for each open tab or app, freed when it is closed or 5 minutes after its connection is lost, gets the latest text with every edit saved before and then live edits without a gap, and everyone else gets text at most 10 seconds old, from the first screen on (assumed). |
| FR4 | A person can edit offline any document that device synced in the last 30 days, after which the app, having warned them, stops taking edits, and on return within those 30 days the edits merge without a question or a need for one of the 100 places, as one change dated when it merged and marked with when it was typed, with the text from just before kept in history, while edits that return later are refused. |
| FR5 | An editor can see the text as it was at the end of any past minute since the document was created, and named versions, with who changed each piece of it, and restore any as a new edit, until the owner deletes the document, and again if the owner brings it back, while a viewer is sent only FR3's text, never history. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 25 million open sessions, 20 million open documents, 5 million batches of edits and 50,000 opens a second, and 50 billion documents, and at four times that by adding machines without stopping, though a document's 100 places stay 100 (assumed). |
| NFR2 | **Speed.** Measured at the server, 99% of edits are saved, confirmed and on their way to the other editors within 200 ms, and 99% of opens are answered within 1 second, of past versions within 3, and of offline stretches merged within 5, or a minute if over two days long, whatever the document's age (assumed). |
| NFR3 | **Surviving a failure.** Losing or pausing any machine or zone loses no saved edit, applies none twice and leaves one order; after each failure, 99% of documents edited in the last minute can be opened and edited together within 10 seconds, or 30 for a zone, and all others, those only being read included, within 5 minutes, and a planned move pauses a document for at most 2 seconds, as an exception to FR1, FR3, FR5, NFR2, EC2, EC4 and EC5 (assumed). |
| NFR4 | **Keeping and erasing.** Every saved edit is kept as long as its document, and a version once shown always shows the same text and authors, through every change of format; a document can be deleted even while it can't be edited, and is then closed to everyone within 10 seconds of our confirming it, through any failure, can be brought back by its owner for 14 days, and is erased everywhere we store it, backups included, within 30 (assumed). |
| NFR5 | **Access.** We send no text to a person, and save no edit of theirs, later than 10 seconds after the access service reports that they may not have it or make it, or while the service hasn't confirmed for 5 minutes that its reports are complete, when edits wait on the device as if offline, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, EC2, EC4 and EC5 (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | People change the same text at once, live, after being offline or by a restore: what each types in one go at one spot stays whole, one after the other, a deletion or a restore removes only what its author's copy showed, so text typed meanwhile inside the removed range stays where that was, and for each style property the last change to reach the server wins, even one made earlier offline. |
| EC2 | A copy differs from the server's: it is found within a minute at any time while connected, and on return before any offline edits merge, and is replaced by the server's text, while its unsaved edits are kept for copying, not merged, and the person is told, as an exception to FR1 and FR4 (assumed). |
| EC3 | Someone loses access, or may only view, or the document is deleted, with edits unsaved: edits the server hasn't saved are refused and kept for copying, those it has saved stay, the app learns which is which when it next connects, and the rest of the document then leaves the device, except that someone who may still view it keeps the current text, without history, as an exception to FR4. |
| EC4 | The network between us and a third of all sessions fails and returns while our machines stay up, and they reconnect within a minute, each with unsaved edits: none is lost, people who stayed connected notice nothing, and everyone is back within 5 minutes, recently edited documents first, as an exception to FR3 and NFR2 (assumed). |
| EC5 | 100,000 people open one document: its 100 live editors notice nothing, everyone else gets text at most 10 seconds old, a waiting editor gets a place when one frees, and beyond 100,000 the text may be older, as an exception to FR3 (assumed). |

### Out of Scope

- Comments, suggested edits, search, import, export, tables, spreadsheets, slides, mail, AI writing: other features.
- File list, folders, copying, sharing screens, storing images: other services.
- Creating offline, end-to-end encryption (LLD3), losing the region (LLD1).

## Estimates

Loads (NFR1) and 150 B an edit are assumed.

- **Edits.** 5M/s × 3 rows × 3 replicas ÷ 346,000 rows/s a server (assumed) = 130; × 3/2 to outlive a zone: build 201.
- **One document.** 100 editors × 2 edits/s × 99 others = 19,800 messages/s: one machine.
- **History.** 5M/s ÷ 4 on average × 86,400 s × 150 B = 16.2 TB a day, 5.9 PB a year: object storage.
- **Memory.** 0.45 MB an open document, with IDs and a month's deletions (assumed) × 20M ÷ 134 servers, a zone gone = 67 GB each. At worst, 2 million characters and 100 people's month of typing: 4.8 GB.

## Proposed Solution

### Overview

This RFC defines an editor where one machine at a time, a document's home, orders and saves its edits, which name characters by permanent IDs. Sharing pauses about 6 s when a home dies (assumed). For 30 days, offline stretches merge without reading what they missed. Viewers lag up to 10 s.

*Diagram: apps, gateways, access service, relay, homes and replicas by zone, archive workers, object storage, and their flows.*

Deep dives: Merging Edits (lost words), Document Home (two orders).

### API

A device's tabs share an outbox of unsaved edits, numbered, sent one at a time.

- `create(doc)`: the app draws the ID; confirmed once the access service has the owner (assumed).
- `open(doc, tab, rev, sum)` returns the device's last saved number, then text and live `change`s to editors with a place, a reader's text and `patch`es to others. `close(tab)`.
- `edit(doc, device, n, sync, ops)`: `saved(rev)` or `refused(reason)`. `sync` is our signed time of last contact (FR4).
- `cursor(doc, char)`: relayed, never saved.
- `history(doc, before)`: changed minutes and named versions, 100 a page. `version(doc, minute | rev)`, `name(doc, rev, name)`. Restoring is an `edit`.
- `delete(doc)`, `reopen(doc)`: owners only.

Repeats get the first answer. Refusals: `NO_ACCESS`, `DELETED`, `LATE`, `DIFFERS`, `OLD_FORMAT`, `INVALID`, `FULL`: from 1 million characters for edits lengthening the text, past 2 million for all (LLD4).

### Data model and storage

Saving, opening and finding a past minute each touch one document, the partition key:

```mermaid
erDiagram
    documents {
        id doc PK
        int rev "the last edit's"
        int length
        state state "OPEN or DELETED"
        time deleted_at
        bool in_use "someone has it open"
    }
    edits {
        id doc PK
        int rev PK
        id device
        int n "the device's edit number"
        id person
        time saved_at
        span typed "from, to, by the device's clock"
        bytes as_sent "operations on IDs"
        bytes result "positions and text really changed"
        int sum "of the whole text after it"
    }
    devices {
        id doc PK
        id device PK
        int last_n
        answer answer "rev, or the refusal"
        time seen_at
    }
    places {
        id doc PK
        id tab PK
        id device
        time lost_at "freed 5 minutes later"
    }
    versions {
        id doc PK
        int rev PK
        text name "or: before an offline merge"
    }
    blocks {
        id doc PK
        int first_rev PK
        int last_rev
        time first_at
        time last_at
        bool snapshot "one taken at last_rev"
    }
    copies["copies of open documents: every replica's disk"] {
        id doc PK
        bytes snapshot "the latest, with its graves"
        bytes blocks "those sealed since"
    }
    block_files["edit blocks: object storage"] {
        bytes edits "256 KB or less, never changed"
    }
    snapshot_files["snapshots: object storage"] {
        bytes text "characters, IDs, authors, styles"
        bytes graves "the same, and the edit that deleted each. Only the newest snapshot keeps them"
    }
    reports["reports: access relay"] {
        int position PK
        id doc
        id person
        change change "role, deleted or reopened"
    }
    documents ||--o{ edits : "not yet sealed"
    documents ||--o| copies : "while in use"
    documents ||--o{ devices : "remembers"
    documents ||--o{ places : "up to 100, freed ones to the longest waiting"
    documents ||--o{ versions : "named"
    documents ||--o{ blocks : "sealed"
    edits }o--|| blocks : "move to"
    blocks ||--|| block_files : "points to"
    blocks ||--o| snapshot_files : "may have"
    reports }o--|| documents : "close or reopen"
```

Documents hash onto 8,192 partitions, each a Raft group with a replica in every zone (LLD1); a write counts once two hold it. Rows sit in RocksDB, a library keeping sorted keys on local disk. Each replica also copies an open document's latest snapshot and later blocks, 42 GB a server, so a lost zone needs no object storage (NFR3). Added servers take replicas (NFR1).

### Merging Edits

Edits say what authors saw:

```text
Insert   {after: CharId, run, text, seen: Rev}
Delete   {ids}
Undelete {ids, if_deleted_by: EditId}   // undo
Style    {ids, property, value, if_set_by?: EditId}
CharId = {run, offset}   // run: typed without moving the cursor
```

**Placing.** Text lands right after its left neighbour, past what its author hadn't seen of that neighbour's run, so no growing word splits (EC1). A neighbour may be a grave: a deleted character, hidden but in place:

```mermaid
flowchart TB
    subgraph one ["Two people at one spot"]
      direction LR
      a1["Ann types hello after P,<br/>her hel is saved first<br/><b>P hel</b>"] --> a2["Bo types world after P,<br/>not having seen hel<br/><b>P wor hel</b>"] --> a3["Ann's lo, after her l<br/><b>P wor hello</b>"] --> a4["Bo's ld, after his r<br/><b>P world hello</b>"]
    end
    subgraph two ["After a growing word"]
      direction LR
      b1["Bo's ld saved first<br/><b>world</b>"] --> b2["Cy, who saw only wor,<br/>types !! after r, and it<br/>passes the unseen ld<br/><b>world !!</b>"]
      b3["or Cy's !! saved first<br/><b>wor !!</b>"] --> b4["Bo's ld, after his own r<br/><b>world !!</b>"]
    end
    subgraph three ["Inside a deleted range"]
      direction LR
      c1["Saved text<br/><b>the big cat</b>"] --> c2["Di deletes big by its IDs<br/><b>the cat</b>, big a grave"] --> c3["Ed, offline, typed red<br/>after big<br/><b>the red cat</b>"]
    end
    one ~~~ two ~~~ three
```

**Copies.** Apps place their outbox on top of the saved text by the same rule. Saved edits arrive as positions to replay in order, so copies agree even where an app guessed wrong (FR1).

**Undo** works only where its edit had the last word: of two deletions, only the first can be undone. Styles apply in arrival order, to graves too.

**Saved** means an empty outbox; a refusal empties it into a "Not saved" panel (FR2).

**Differing copies (EC2).** Each edit stores a checksum of the text after it, which apps check every 30 s and before merging.

**Offline (FR4).** Graves stay 30 days after the deletion or, for undo, after its app last connected, so all a returning copy showed is still in place.

```mermaid
sequenceDiagram
    participant P as App, two days offline
    participant G as Gateway
    participant X as Access service
    participant H as Home
    P->>G: open at edit 812, its checksum
    G->>X: may this person edit?
    X-->>G: the person's role
    G->>H: open
    H->>H: compare with the checksum stored with edit 812
    H-->>P: your edits up to number 40 are saved
    Note over P: drops number 40 from its outbox, its reply was lost
    alt checksums differ (EC2)
        H-->>P: DIFFERS, and the server's text
        Note over P: the outbox moves to "Not saved", a notice links to history
    else no access, deleted, or last contact over 30 days ago (EC3, FR4)
        H-->>P: refused, outbox kept for copying
        Note over P: without access, the document leaves the device
    else
        P->>H: edit 41, the whole stretch, no place needed
        H->>H: load graves, place it: 0.15 s on one core in a test
        Note over H: unread: the 1.15M edits it missed,<br/>20 people × 2 days × 4 h × 2/s (assumed)
        H->>H: one commit: edit 9407, and a version at 9406, "before an offline merge"
        H-->>P: saved as 9407, and the latest text
    end
```

**Pros:** one rule, live or offline. **Cons:** IDs and graves take 20 times the text's memory, and words typed meanwhile in a moved paragraph stay behind.

### Document Home

A partition's Raft leader is its documents' home. It places an edit, commits it with its device's counter, and only then tells anyone (FR2):

```mermaid
sequenceDiagram
    participant A as Ann's app
    participant H1 as Home, zone 1
    participant H2 as Replica, zone 2
    participant H3 as Replica, zone 3
    participant B as Bo's app
    Note over A,B: gateways relay between apps and homes
    A->>H1: edit 41
    H1->>H1: new for this device? access, size? place it
    par
        H1->>H2: edit row and device's counter
    and
        H1->>H3: the same
    end
    H2-->>H1: stored, two of three hold it
    H1->>B: change 813
    H1--xA: saved, but the reply is lost
    Note over H1: pauses
    Note over H2,H3: 3 s without a word, then<br/>an election, about 2 s (assumed)
    H2->>H2: new home, loads the document from its own disk when first asked,<br/>or from object storage if it was opened only seconds before
    B->>H2: I have 813
    A->>H2: edit 41 again
    H2-->>A: saved as 813, not applied twice
    Note over H1: wakes
    H1->>H3: store change 814
    H3-->>H1: refused, a newer leader exists
    Note over H1: steps down, and told nobody
    Note over H1,H3: in a planned move, the next home loads open documents first,<br/>then takes over within 2 s
```

**One order (NFR3).** A replaced home can't commit, nor pass off old text as the latest: opens first commit a place, reads a marker.

**Time** never runs backwards: showing a past minute first commits a later-dated marker, if no later edit exists (FR5).

**Sealing:**

```mermaid
flowchart LR
    t(["256 KB of edits,<br/>or 10 quiet minutes"]) --> w["Archive worker writes<br/>the edits as a block, and<br/>a snapshot once edits since<br/>the last outweigh it"]
    w --> v["Reads both back, replays<br/>from the previous snapshot"]
    v --> q{"Checksums<br/>match?"}
    q -->|yes| c["Home, in one commit:<br/>add the block's row,<br/>drop the edits' rows.<br/>Open documents' copies<br/>keep the block"]
    c --> d["For those, each replica<br/>fetches any new snapshot,<br/>then drops what it replaces"]
    q -->|no| s["Keep the rows, alert,<br/>stop any rollout"]
```

Any version is a snapshot plus edits no larger than it and 512 KB (NFR2).

**Pros:** one mechanism orders and replicates. **Cons:** replica repair is ours to build.

### Gateways and readers

Gateways admit sessions from one line, recently edited documents first, and homes put live edits before opens (EC4). Every 3 s a home sends each gateway with readers the net change in visible text: 100,000 readers cost it at most 150 messages, and no deleted text leaves (EC5, FR5).

### Access and deletion

Whoever sends text or saves edits checks the access relay (LLD2):

```mermaid
flowchart LR
    svc["Access service<br/>reports each change, and<br/>that its reports are complete"]:::external
    del(["Owner's delete<br/>or reopen"]):::external
    relay[("Access relay<br/>one Raft group,<br/>confirms deletes")]
    gw["Every gateway<br/>sends all text"]
    hm["Every home<br/>saves all edits"]
    act["Drop whoever lost access.<br/>Close deleted documents"]
    stop["Stop sending or saving<br/>if the last answered pull<br/>began over 8 s ago, or the<br/>service last confirmed over<br/>5 minutes ago. Edits wait<br/>in outboxes"]
    svc --> relay
    del --> relay
    relay <-->|pull each second| gw
    relay <-->|pull each second| hm
    gw --> act
    hm --> act
    gw --> stop
    hm --> stop
    classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
```

A cut-off machine silences itself, and deleting needs no home (NFR4, NFR5). An app without access keeps only refused edits; a viewer's, the reader's text too (EC3).

### History and formats

Workers rebuild versions from stored results, not merge rules, checking sums, so new code can't change one (NFR4).

Homes convert old formats for 60 days, and tell apps when typing ends (LLD5).

## Alternatives Considered

### Merging Edits

**Chosen:** Permanent character IDs, placed in one server order.

- **Operational transformation, as in Google Docs.** Pro: memory holds little beyond the text. Con: two days offline transform past 1.15M missed edits in 5 s (NFR2), or need summaries prebuilt. An undone deletion returns as new text, which a style set offline misses (EC1). Split words ("wor!!ld") have a patch: edits that name the run they continue.
- **A CRDT such as Yjs, merging in any order.** Pro: no home to lose. Con: refusals still need one decider (FR2, LLD4), and without one deleted IDs stay forever, slowing opens (NFR2).

### Document Home

**Chosen:** A Raft leader; history sealed into object storage.

- **Homes over CockroachDB, a distributed SQL database.** Pro: replication and repair come ready. Con: 15M rows/s ÷ 13,300 = 1,128 nodes, and a lost zone takes 35 s (NFR3).
- **Replicas that keep only unsealed edits.** Pro: 42 GB less a server. Con: a lost zone needs 100,000 loads a second from object storage, or nothing opens (NFR3).

## Failure Modes and Observability

Five failure modes matter:

- **A home dies, pauses or slows.** Its documents wait 6 s. Past 1 s a commit, it hands over.
- **A zone is lost.** Its 2 million recently edited documents reload from local disks in 3 s.
- **The access relay is lost or slow.** After 8 s nobody, anywhere, gets text or saves; edits wait on devices (NFR5). Losing a machine or zone costs 5 s, stopping nobody. Releases shadow it for a day, answers compared, then replace one replica a day.
- **Object storage slows or dies.** Closed documents and past versions don't open. Open ones work, even through a lost zone, filling 240 GB a server daily.
- **A bad release damages documents.** Workers run the previous one: failed seals or differing copies stop the rollout. Repair replays edits as sent and saves the difference. Faults in both go unseen.

Metrics that track:

- Differing copies and failed seals by release, oldest unsealed edit, oldest relay answer in use, takeover time.

## Open Questions

1. **Do 10% of open sessions type, twice a second?** Current design: assumed. At 30%, servers and memory triple.
2. **Do recently edited documents hold 30% of sessions?** Current design: assumed. If all, a lost zone takes 60 s (NFR3).
3. **Will lone viewers accept text 10 s old?** Current design: assumed. If not, add a live path.
4. **Can a server write 346,000 rows/s, a gateway take 1,500 logins/s?** Current design: assumed. At half, both counts double.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Merging Edits | Placing, undo (FR1, FR2, FR4, EC1, EC2, LLD4). | none |
| 2 | Document Home | Partitions, takeover (NFR1, NFR2, NFR3). | Task 1 |
| 3 | Archive | Sealing, versions, erasing, format conversion (FR5, NFR4, LLD5). | Task 2 |
| 4 | Gateways | Places, readers, logins (FR3, EC4, EC5). | Task 2 |
| 5 | Access relay | Reports, deletes (NFR5, EC3). | Task 4, **access service** (external, reports) |

## Appendix

**Time to recover:**

```text
machine   silence 3 s + election 2 s + load 1 s             6 s of 10
zone      the same 5 s, while apps notice dead connections,
          then 2.5M logins ÷ (100 gateways × 1,500/s, assumed) = 17 s,
          beside 3 s of loads                              22 s of 30
```

**Gateways.** 25M sessions ÷ 250,000 each (assumed) × 3/2 = 150.

**Erasing:**

```text
day 0    closed within 10 s
day 14   reopening ends; rows, files and, within a day, Raft logs erased
day 29   last recovery copies of files expire, of 30
```

**The checksum** adds up, modulo 2^64, a hash of each visible character with its left neighbour and styles, so an edit updates only the terms it touches.

**Graves** load with a document's first edit; opens skip them.

**Restoring** deletes what is extra and puts back what is missing, each after its left neighbour in the version, under its old ID and author.

**An open** carries the relay position its gateway read before asking the access service: no report slips between.

**Device IDs** stay out of phone backups: a restored app would reuse edit numbers.

**Large edits** go to two replicas' disks first and the commit points to them, so big pastes hold up no other document.

**Minor rivals.**

- Partitions that keep all history: no sealing, but 88 TB more a server each year, a day to replace (NFR1).
- Eg-walker, positions plus a graph of edits: memory holds only text, but a merge reads the 173 MB missed.
- Any server commits if the revision is unchanged: no takeover, but at 10 ms a commit a document takes 100 edits/s, and a full one sends 200 (NFR2).
- Live edits to viewers: no lag, but crowds load the home and deleted words leave (FR5).

## References

- [Collaborative Text Editing with Eg-walker](https://raw.githubusercontent.com/josephg/egwalker-paper/master/eg-walker.tex), what OT and CRDTs each cost, and that Google Docs uses OT.
- [ot.js server](https://raw.githubusercontent.com/Operational-Transformation/ot.js/master/lib/server.js), the rejected protocol in one short file.
- [Yjs internals](https://raw.githubusercontent.com/yjs/yjs/main/INTERNALS.md), what a CRDT keeps of deleted text.
- [etcd's Raft library](https://raw.githubusercontent.com/etcd-io/raft/main/README.md), safe reads and handing over leadership.
- [RocksDB performance benchmarks](https://github.com/facebook/rocksdb/wiki/Performance-Benchmarks), the row rate behind the server count.
- [Amazon S3: optimizing performance](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/optimizing-performance.md), request rates that grow with key prefixes.
- [RFC: Job Scheduler](../job-scheduler/rfc.md), one owner at a time by an epoch, and the SQL store's figures.
- *Designing Data-Intensive Applications*, the chapters on replication and consensus.

<!-- loop state below: not part of the RFC -->

## Evidence

Scripts named here ran in the session's scratch folder and aren't in the repository. Outside pages were read on 01/01/27.

| Claim | Source | Label |
| --- | --- | --- |
| 130 servers, 201 built, 402 at half the row rate | NFR1: 5M × 3 rows × 3 replicas = 45M rows/s; ÷ 346,000 = 130; × 3/2 = 195, rounded to 67 a zone; ÷ 173,000 = 260, × 3/2 = 390, rounded to 402. Three rows: the edit, the device's counter, the document | assumed |
| 346,000 rows/s a server | 86,617 random overwrites/s, [RocksDB benchmarks](https://raw.githubusercontent.com/wiki/facebook/rocksdb/Performance-Benchmarks.md), test 5; × 4 for a larger machine is a guess, and Raft's log isn't in it. Same figure as `design-doc/whatsapp/rfc.md`. Settled by a load test after Task 2 | assumed |
| 19,800 messages/s out of a full document, 200 in | FR1's 100 people × 2 edits/s (scoping record) × 99 | assumed |
| 16.2 TB a day, 5.9 PB a year | NFR1: 5M ÷ 4 × 86,400 × 150 B; × 365. The factor 4 and 150 B are the scoping record's guesses | assumed |
| 1.15M missed edits, 173 MB | 20 people × 2 days × 14,400 s × 2/s; × 150 B (scoping interview, 2.7) | assumed |
| 8.3M sessions after a zone, 2.5M on recent documents, 17 s and 55 s | NFR1: 25M ÷ 3; × 30% (scoping record); ÷ (100 × 1,500/s). 1,500 logins/s is half of what whatsapp assumes, none yet: load test after Task 4 | assumed |
| 2M documents reload in 3 s from local disks | NFR1: 20M open × 30% ÷ 3 = 2M; ÷ 134 servers left = 15,000 each; × 0.14 MB = 2.1 GB, 2.1 s at 1 GB/s (a guess); building them, 0.1 µs a piece (`merge.cc`) × 5,800 pieces × 15,000 = 9 s of one core, under 1 s on 16. Settled by the failover drill in Task 2 | assumed |
| A document opened seconds before its home is lost may have no copy yet | the replicas copy it after the first open commits; until then the new home loads it from object storage, as any closed document | inferred |
| A lost zone without copies needs 100,000 loads a second | 2M ÷ 20 s, what the 30 s of NFR3 leave | assumed |
| An average open document: 5,800 pieces, 0.45 MB in memory, 71 KB packed | `mem.cc`, a made-up document: 14,600 older characters in pieces of 20, then 5,400 edits of 2.5 characters, 70% of them typing; 74 to 75 B a piece in memory, 8 B packed, plus text. 5,400 edits: 108B a day ÷ 1.2B opens = 90 an open (scoping record) × 2 opens a day × 30 days, a guess. A piece is a stretch of one run with one edit, style and state. Pieces older than 30 days merge, since no returning copy saw less. Settled by sampling real documents after Task 1 | assumed |
| 67 GB of memory a server with a zone gone, 45 GB otherwise | 20M × 0.45 MB ÷ 134, ÷ 201; every open document counted as if edited, and the other memory uses left out | assumed |
| 42 GB of copies on each server's disk | 20M × 3 × 0.14 MB ÷ 201; 0.14 MB is the 71 KB snapshot and as much again in blocks, the most the sealing rule lets gather on average | assumed |
| The worst document: 4.8 GB in memory, 0.87 GB packed | `mem.cc`: 2 million characters in pieces of one, then 100 people × 4 h × 3,600 s × 2/s × 30 days = 86.4M edits, half of them deleting; 70M pieces of 68 B. Loading it after a failure takes about 8 s beyond the takeover (0.87 GB at 1 GB/s, and 70M × 0.1 µs), so it falls in the 1% NFR3 leaves | assumed |
| Graves' text stays out of memory | undoing a deletion reads it from the home's own copy; `mem.cc` counts living text only | inferred |
| The placing rule makes all copies agree, applies each edit once and splits no run | `sim.py 100`: 5 clients, 100 random runs, 12,724 edits, with lost replies, repeats, offline authors, undo and styles; copies equal to the server's, each character there once, 0 split runs; also replaying the stored results gives every past text. Without the skip for unseen text: 119 split runs | observed |
| An author who clicks back into their own run can split it themselves | `sim.py`, excluded from the count; accepted in scoping interview 1.2 | observed |
| A restore gives the version exactly, also after graves are dropped, and leaves text typed unseen whole | `restore.py`: 1,440 restores | observed |
| Of two deletions only the effective one can be undone; a style set offline reaches text deleted and brought back | `restore.py`, its assertions | observed |
| Either fixed tie rule on positions can split a word | `restore.py`: "AA" and "ld" at position 3 of "wor" give "worAAld" in one arrival order under each rule | observed |
| 0.15 s to place 57,600 edits among 1.15M runs | `merge.cc`, g++ -O2, synthetic spans, half of them graves: 116 to 124 ms to build, 27 to 29 ms to place; loading from storage isn't in it | observed |
| 57,600 edits are one person's two days | 2 × 14,400 s × 2/s | assumed |
| Everything a returning copy showed is still there as text or grave | a character its copy showed died after its last contact, which was at most 30 days ago (FR4); graves are kept 30 days from death | inferred |
| Google Docs uses OT (Jupiter) | [Eg-walker paper](https://raw.githubusercontent.com/josephg/egwalker-paper/master/eg-walker.tex), line 130 | observed |
| An OT server transforms an edit past each one it missed | [ot.js server](https://raw.githubusercontent.com/Operational-Transformation/ot.js/master/lib/server.js), `receiveOperation` | observed |
| Two days offline are too slow for OT without summaries | `ot.cc`: 576 edits past 1.15M took 2.8 s on one core, so 57,600 take about 280 s, against NFR2's 5 s. Merging the stretch into fewer edits first, or the missed ones into prebuilt summaries, cuts that. The Eg-walker paper, line 136, has a real document that took OT an hour | observed |
| Yjs keeps the IDs of deleted text, dropping only the content | [Yjs internals](https://raw.githubusercontent.com/yjs/yjs/main/INTERNALS.md), Deletions. That opens slow with age follows, unmeasured | inferred |
| Eg-walker replays the edits concurrent with a merge | the paper, its graph-walk section | observed |
| A replaced Raft leader can't commit, a read can be made safe, leadership can be handed over | [etcd raft README](https://raw.githubusercontent.com/etcd-io/raft/main/README.md) (read index, leadership transfer) and `raft.go` (`MsgTimeoutNow`); the majority rule is from memory of the Raft paper, whose host is blocked | assumed |
| 6 s for a machine: 3 s silence, 2 s election, 1 s load | none yet; the failover drill in Task 2 | assumed |
| A commit in 10 ms | none yet; `design-doc/job-scheduler/rfc.md` assumes the same | assumed |
| CockroachDB: 13,300 rows/s a node, 35 s after a zone loss | `design-doc/job-scheduler/rfc.md`, Estimates and Run Owner; 15M ÷ 13,300 = 1,128 | assumed |
| Object storage takes thousands of requests a second for each key prefix | [S3 optimizing performance](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/optimizing-performance.md): at least 3,500 writes or 5,500 reads; 100,000 documents/s needs tens of prefixes. Latency: none yet | assumed |
| 88 TB a server each year, a day to copy | 5.9 PB × 3 ÷ 201; ÷ 1 GB/s (a guess) = 88,000 s | assumed |
| 240 GB a server each day while nothing is sealed | 16.2 TB × 3 ÷ 201 = 242 GB | assumed |
| Text stops within 10 s of a report (NFR5) | a pull starting just before the report stays valid 8 s, by the puller's own clock; a relay election takes about 5 s, under 8, so it stops nobody | inferred |
| Losing the relay stops everyone | NFR4 and NFR5: without its answers nobody can know who lost access or what was deleted | inferred |
| Erased by day 29 | NFR4: 14 days to bring back, files erased at once with 14-day recovery copies, Raft logs within a day | inferred |
| The access service can be told who owns a new document, and `create` confirms only then | LLD2 says it knows the owner, not who tells it; accepted as an assumption at checkpoint 1. Ask its team before Task 5 | assumed |
| 60 days of old formats | LLD5's 30 days of typing and FR4's 30 to arrive | inferred |
| A snapshot plus edits no larger than it and 512 KB | the sealing rule: a snapshot is due once sealed edits since the last outweigh it, plus one 256 KB block that crossed it, plus up to 256 KB unsealed. Weighing against the snapshot, not the text, keeps a document with many graves from rewriting them every few edits | inferred |

## Revision log

- R0: first draft.
- C1: to the staff engineer's correction. (a) Alternatives, Merging Edits: the OT bullet leads with two days offline, then undo, and names the patch for split words. (b) Data model and storage, Document Home (both diagrams), Failure Modes, Appendix: every replica keeps an open document's latest snapshot and the blocks since on its own disk; a zone takes 22 s, and the copies 42 GB a server. Replicas that keep only unsealed edits moved to Alternatives, and keeping all history to the Appendix's minor rivals. So that many graves aren't rewritten every few edits, a snapshot is now due once edits outweigh the last snapshot, not the text, and only the newest keeps graves. Large edits wait on two replicas' disks, not in object storage. (c), (g): unchanged. (d) Estimates, Merging Edits' cons: 0.45 MB on average, 4.8 GB at worst, 67 GB a server with a zone gone. (e) Failure Modes: closed documents don't open without object storage. (f) Document Home: the marker only when no later edit exists. (h) API: `create` confirms once the access service has the owner. Missing: Failure Modes has the access relay and its releases, and slow commits joined the home's bullet. Shortened: Placing, formats, restoring. Open Questions: object storage's load rate is closed by (b). Estimates: a lost zone's logins moved to the Appendix, two days offline into the offline diagram. Work Breakdown: formats joined the archive. No requirement breaks.

## Objection responses
