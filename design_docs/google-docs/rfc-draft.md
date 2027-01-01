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
| NFR5 | **Access.** We send a person no text, and save no edit of theirs, later than 10 seconds after the access service says they may not have it or make it, nor while it hasn't confirmed for 5 minutes that its reports are complete, when edits wait as if offline and no document can be deleted or brought back, and while it doesn't answer, no document can be created, nor opened, deleted or brought back from a device that hasn't had it open in the last hour, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, NFR4, EC2, EC4 and EC5 (assumed). |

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

NFR1's loads, 150 B an edit and the latency budget are assumed.

- **Edits.** 5M/s × 3 rows × 3 replicas ÷ 346,000 rows/s a server (assumed) = 130; × 3/2 to outlive a zone: build 201.
- **History.** 5M/s ÷ 4 on average × 86,400 s × 150 B = 16.2 TB a day, 5.9 PB a year: object storage.
- **Memory.** 0.45 MB an open document (assumed) × 20M ÷ 134 servers, a zone gone = 67 GB each. Worst: 4.8 GB, 2 million characters, 100 people typing all month.

## Proposed Solution

### Overview

This RFC defines an editor where one machine at a time, a document's home, orders and saves its edits, which name characters by permanent IDs. Sharing pauses about 6 s when a home dies (assumed).

Here's one partition of 8,192:

```mermaid
flowchart TB
  apps(["Apps<br/>outbox of unsaved edits"]):::external
  access["Access service"]:::external

  subgraph region [Region, three zones]
    relay[("Access relay<br/>16 Raft groups")]:::store
    gw("Gateways ×150<br/>one copy of each text read")
    home("Home, zone 1<br/>the partition's Raft leader<br/>edits in RocksDB")
    r2[("Replica<br/>zone 2")]:::store
    r3[("Replica<br/>zone 3")]:::store
    workers("Archive workers")
    files[("Object storage<br/>edit blocks, snapshots")]:::store
  end

  apps <==>|edits up, changes down| gw
  access -.->|each change| relay
  gw -.->|first opens| access
  relay <-.->|reports down,<br/>owners' deletes up| gw
  relay -.->|reports<br/>and deletes| home
  gw <==>|edits, changes,<br/>readers' asks each 3 s| home
  home ==>|each edit| r2
  home ==>|each edit| r3
  home -->|256 KB of edits| workers
  workers <-->|write, then check| files
  files -->|closed documents,<br/>past versions| home

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers. **Green:** stores. **Gray:** outside. **Thick:** live edits. **Dashed:** access, deletes.

Deep dives: Merging Edits (lost words), Document Home (two orders).

### API

A device's tabs share one numbered outbox of unsaved edits, sent singly; empty means "Saved" (FR2).

- `create(doc)`: the app draws the ID; confirmed once the access service has the owner (assumed).
- `open(doc, tab, rev, sum, role)` returns the device's last saved number, then `NO_ACCESS` to anyone without a level, or the state, a new signed role and, unless deleted, text and live `change`s to editors with a place, a reader's text and `patch`es to others. `close(tab)`.
- `edit(doc, device, n, sync, ops)`: `saved(rev)` or `refused(reason)`. `sync` is our signed time of last contact (FR4).
- `cursor(doc, char)`: relayed, never saved.
- `history(doc, before)`: changed minutes and named versions, 100 a page. `version(doc, minute | rev)`, `name(doc, rev, name)`.
- `delete(doc, role)`, `reopen(doc, role)`: an owner's role, the same in every repeat. Neither takes effect if either has since that role's position, nor after 65 minutes. Both answer with the state and a new role.

Repeated edits get the first answer, because a device's row outlives the 30 days until `LATE` (NFR3). `TRY_LATER` (access service silent, NFR5): edits wait. Refusals: `NO_ACCESS`, `DELETED`, `LATE`, `DIFFERS`, `OLD_FORMAT`, `INVALID`, `FULL`: from 1 million characters for lengthening edits, except `Undelete` and `Restore`; past 2 million for all (LLD4).

### Data model and storage

Saving, opening and finding a past minute each touch one document, the partition key:

```mermaid
erDiagram
    partitions {
        int partition PK
        int applied "last relay position, committed with what it changed"
    }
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
        time saved_at "never runs backwards. Showing a past minute first commits a later-dated marker, if no later edit exists"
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
        time seen_at "the row lasts 31 days more"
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
        kind snapshot "none, text, or text and graves, as of last_rev"
    }
    copies["copies of open documents: every replica's disk"] {
        id doc PK
        bytes snapshot "the latest with graves"
        bytes blocks "those sealed since"
    }
    block_files["edit blocks: object storage"] {
        bytes edits "256 KB or less, never changed"
    }
    snapshot_files["snapshots: object storage"] {
        bytes text "characters, IDs, authors, styles"
        bytes graves "the same, and the edit that deleted each. Only the newest such snapshot keeps them"
    }
    reports["reports: access relay"] {
        int group PK "one of 16, by partition"
        int position PK "kept 65 minutes, and until its partition has applied it"
        id doc
        id person "none if it is about the document or its link"
        change change "the person's level by name, the level the link gives, deleted, reopened or, for the whole group, complete so far"
    }
    roles["signed role: kept by the app, renewed each minute"] {
        id doc
        id person
        id device
        level by_name "owner, editor, viewer or none"
        level by_link "editor, viewer, none or, if the link was turned on or changed since, ask. The same for all its holders (assumed). The better of the two levels counts"
        int position "the relay position it is as of"
        bytes signature "ours"
    }
    partitions ||--o{ documents : "hold"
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
    roles }o--|| documents : "opens, or an owner's deletes"
```

Documents hash onto 8,192 partitions, each a Raft group with a replica in every zone (LLD1); a write counts once two hold it. Rows sit in RocksDB, a library of sorted keys on disk. Open documents' copies, 42 GB a server, mean a lost zone needs no object storage (NFR3). Added servers take replicas (NFR1).

### Merging Edits

Edits say what authors saw:

```text
Insert   {after: CharId, run, text, seen: Rev}
Delete   {ids}
Undelete {ids, if_deleted_by: EditId}   // undo
Style    {ids, property, value, if_set_by?: EditId}
Restore  {version: Rev, seen: Rev}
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

**Copies.** Apps place their outbox by the same rule. Saved edits arrive as positions, so copies agree even where apps guessed wrong (FR1).

**Undo** reverses only what its edit was last to change. Styles apply in arrival order, to graves too.

**Differing copies (EC2).** Apps check an edit's checksum every 30 s and before merging.

**Offline (FR4).** Graves stay 30 days after the deletion or, for undo, after its app last connected, so a returning copy's places all exist.

```mermaid
sequenceDiagram
    participant P as App, two days offline
    participant G as Gateway
    participant X as Access service
    participant H as Home
    P->>G: open at edit 812, its checksum, its signed role
    G->>X: that role is over 65 minutes old: may this person edit?
    X-->>G: their level by name, and by link
    G->>H: open
    H->>H: compare with the checksum stored with edit 812
    H-->>P: your edits up to number 40 are saved
    Note over P: drops number 40 from its outbox, its reply was lost
    alt checksums differ (EC2)
        H-->>P: DIFFERS, and the server's text
        Note over P: the outbox moves to "Not saved", a notice links to history
    else may not edit, deleted, or last contact over 30 days ago (EC3, FR4)
        H-->>P: refused, outbox kept for copying
        Note over P: without access, the document leaves the device,<br/>and who may still view keeps the reader's text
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

A partition's Raft leader is its documents' home. It places every edit (LLD3), commits it with its device's counter, and only then tells anyone (FR2):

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
    H2->>H2: new home, applies the relay's reports since its partition's stored position,<br/>then loads the document from its own disk when first asked,<br/>or from object storage if it was opened only seconds before
    B->>H2: open again from 813, with his role
    A->>H2: open again, with her role, and edit 41 again
    H2-->>A: saved as 813, not applied twice
    Note over H1: wakes
    H1->>H3: store change 814
    H3-->>H1: refused, a newer leader exists
    Note over H1: steps down, and told nobody
    Note over H1,H3: in a planned move, the next home loads open documents first,<br/>then takes over within 2 s
```

**One order (NFR3).** A replaced home can't commit, nor pass off old text as the latest: opens first commit a place, reads check that a majority still follows.

**Sealing:**

```mermaid
flowchart LR
    t(["256 KB of edits,<br/>or 10 quiet minutes"]) --> w["Archive worker writes<br/>the edits as a block, a<br/>text snapshot once edits<br/>since the last outweigh it,<br/>and one with graves<br/>by the same rule"]
    w --> v["Reads both back, replays<br/>from the previous snapshot"]
    v --> q{"Checksums<br/>match?"}
    q -->|yes| c["Home, in one commit:<br/>add the block's row,<br/>drop the edits' rows.<br/>Open documents' copies<br/>keep the block"]
    c --> d["For those, each replica<br/>fetches any new snapshot,<br/>then drops what it replaces"]
    q -->|no| s["Keep the rows, alert,<br/>stop any rollout"]
```

Any version is a text snapshot plus edits no larger than its size when taken plus 512 KB (NFR2).

**Pros:** one mechanism orders and replicates. **Cons:** replica repair is ours to build.

### Gateways and readers

Gateways admit sessions from one line, recently edited documents first; homes put live edits before opens (EC4). A reader's first text comes from their gateway's one copy of the visible text (FR5). Every 3 s the gateway asks each partition once for all its documents' net changes, naming their longest-waiting editors; a copy over 8 s old serves no newcomer (FR3). 100,000 readers cost the home 150 copies (EC5).

### Access and deletion

The access relay, 16 Raft groups, takes the access service's reports (LLD2) and owners' deletes, which need no home (NFR4):

```mermaid
flowchart LR
    svc["Access service"]:::external
    own(["Owner's app"]):::external
    app(["Any app"]):::external
    relay[("Access relay")]
    gw["Gateways<br/>send all text"]
    hm["Homes<br/>save all edits"]
    svc -->|"changes, and<br/>complete so far"| relay
    own -->|"delete or reopen, by any<br/>gateway, with signed role"| relay
    relay -->|"pulled each second"| gw
    relay -->|"pulled each second"| hm
    app -->|"open, with<br/>signed role"| gw
    gw -->|"role and<br/>its position"| hm
    gw -.->|"first opens"| svc
    classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
```

Machines stop a group's documents 8 s after their last answered pull began, or 5 minutes after the service last confirmed it (NFR5). Opens carry the last signed role; gateway and home apply the reports since, asking the service only at first opens, and once after a link is turned on or changed. One report on a link lowers everyone it let in.

### History and formats

Workers rebuild versions from stored results, not merge rules, so new code can't change one (NFR4).

Homes convert old formats for 60 days and tell apps when typing ends; old apps carry styles they can't show (LLD5).

## Alternatives Considered

### Merging Edits

**Chosen:** Permanent character IDs, placed in one server order.

- **Operational transformation, as in Google Docs.** Pro: memory holds little beyond the text. Con: two days offline must transform past 1.15M missed edits in 5 s (NFR2), or need prebuilt summaries. An undone deletion returns as new text, which a style set offline misses (EC1). It splits words unless edits name the run they continue.
- **A CRDT such as Yjs, merging in any order.** Pro: no home to lose. Con: refusals still need one decider (FR2, LLD4), and deleted IDs stay forever, slowing opens (NFR2).

### Document Home

**Chosen:** A Raft leader; history sealed into object storage.

- **Homes over CockroachDB, a distributed SQL database.** Pro: replication and repair ready-made. Con: 15M rows/s ÷ 13,300 = 1,128 nodes, and a lost zone takes 35 s (NFR3).

## Failure Modes and Observability

Four failure modes matter:

- **A home or zone is lost or slow.** A zone's 2 million recent documents reload in 3 s. A home whose commits exceed 1 s hands over.
- **The access service or relay fails.** Without the service, `create` fails and only recent signed roles open or delete; a slow one delays only those asking. A lost relay group stops its sixteenth of documents; a lost machine or zone, nobody. Releases shadow the relay a day, then replace a replica daily.
- **Object storage slows or dies.** Closed documents and past versions don't open; open ones work, filling 240 GB a server daily.
- **A bad release damages documents.** Workers run the previous one: failed seals or differing copies stop the rollout. Repair replays edits as sent. Faults in both go unseen.

Metrics that track:

- Differing copies, failed seals, oldest unsealed edit, oldest relay answer, takeover time.

## Open Questions

1. **Do 10% of open sessions type, twice a second?** Current design: assumed. At 30%, servers and memory triple.
2. **Do recently edited documents hold 30% of sessions?** Current design: assumed. If all, a lost zone takes 60 s (NFR3).
3. **Will lone viewers accept text 10 s old?** Current design: assumed. If not, add a live path.
4. **Can a server write 346,000 rows/s, a gateway take 1,500 logins/s?** Current design: assumed. At half, double them.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Merging Edits | Placing, undo (FR1, FR2, FR4, EC1, EC2, LLD4). | none |
| 2 | Document Home | Partitions, takeover (NFR1, NFR2, NFR3). | Task 1 |
| 3 | Archive | Sealing, versions, erasing, formats (FR5, NFR4, LLD5). | Task 2 |
| 4 | Gateways | Places, readers, logins and asks, load-tested (FR3, EC4, EC5). | Task 2 |
| 5 | Access relay | Reports, roles, deletes, a takeover drill within 8 s (NFR4, NFR5, EC3). | Task 4, **access service** (external, reports by group and link, both levels) |

## Appendix

**Time to recover:**

```text
machine   silence 3 s + election 2 s + load 1 s             6 s of 10
zone      the same 5 s, then
          2.5M logins ÷ (100 gateways × 1,500/s, assumed) = 17 s,
          beside 3 s loading                               22 s of 30
```

**Speed (NFR2)**, 99th percentile, assumed ms:

```text
edit      to the home 10, place 5, commit 50, send 10            75 of 200
open      access 150, place 50, files 400, replay 50             650 of 1,000
version   access 150, find 50, up to 50 MB 1,000, replay 300     1,500 of 3,000
```

**Gateways.** 25M sessions ÷ 250,000 each (assumed) × 3/2 = 150.

**Access relay.** 5,000 changes/s (assumed) × 100 B × 351 machines = 176 MB/s, 16 times that at fourfold load: 16 groups. Each machine caches 65 minutes: × 3,900 s = 2 GB.

**Readers.** EC5: 150 gateways × 1 MB = 150 MB from the home. Asks: 150 × 8,192 partitions ÷ 3 s = 410,000/s, 2,000 a server, listing at most 25M sessions ÷ 3 s = 8.3M documents/s, writing nothing.

**Erasing:**

```text
day 14   reopening ends; rows, files and, within a day, Raft logs erased
day 29   last recovery copies expire, of 30
```

**The checksum** sums hashes of each visible character, left neighbour and styles.

**Graves** load after an editor opens, so first edits rarely wait.

**Restoring** replays the device's own edits on `seen`'s text, removes only what that showed, and returns missing text with ID and author.

**Device IDs** stay out of phone backups: restored apps would reuse numbers.

**Large edits** reach two replicas' disks before committing, delaying no other document. A new home fetches missing ones first.

**Minor rival.** Any server commits if the revision is unchanged: no takeover, but 10 ms commits allow 100 edits/s, not 200 (NFR2).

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
| 346,000 rows/s a server | 86,617 random overwrites/s, [RocksDB benchmarks](https://raw.githubusercontent.com/wiki/facebook/rocksdb/Performance-Benchmarks.md), test 5; × 4 for a larger machine is a guess, and Raft's log isn't in it. Same figure as `design_docs/whatsapp/rfc.md`. Settled by a load test after Task 2 | assumed |
| A full document takes 200 edits/s in and sends 19,800 messages/s, so one machine can be its home | FR1's 100 people × 2 edits/s (scoping record) × 99 | assumed |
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
| A replaced Raft leader can't commit, a read can be made safe, leadership can be handed over | [etcd raft README](https://raw.githubusercontent.com/etcd-io/raft/main/README.md) (read index, leadership transfer) and `raft.go` (`MsgTimeoutNow`; `ReadOnlySafe`, where the leader asks a quorum before it answers a read, writes nothing, and waits until it has committed in its own term); the majority rule is from memory of the Raft paper, whose host is blocked | assumed |
| 6 s for a machine: 3 s silence, 2 s election, 1 s load | none yet; the failover drill in Task 2 | assumed |
| A commit in 10 ms | none yet; `design_docs/job-scheduler/rfc.md` assumes the same | assumed |
| CockroachDB: 13,300 rows/s a node, 35 s after a zone loss | `design_docs/job-scheduler/rfc.md`, Estimates and Run Owner; 15M ÷ 13,300 = 1,128 | assumed |
| Object storage takes thousands of requests a second for each key prefix, and answers small ones in 100 to 200 ms | [S3 optimizing performance](https://raw.githubusercontent.com/awsdocs/amazon-s3-userguide/main/doc_source/optimizing-performance.md): at least 3,500 writes or 5,500 reads; 100,000 documents/s needs tens of prefixes | observed |
| The latency budget: 75 of 200 ms for an edit, 650 of 1,000 for an open, 1,500 of 3,000 for a version | NFR2. Sums of guesses at each step's 99th percentile, none measured; object storage at 400 ms is twice the slow end of its stated usual range. Settled by load tests in Tasks 2 to 4 | assumed |
| A first edit rarely waits for graves | 1 edit in 90 is an open's first (scoping record: 108B edits ÷ 1.2B opens), 1.1%, over NFR2's 1% if every one waited; loading starts with the open, so only one typed in the load's first 400 ms or so waits. The worst document's 0.87 GB takes about 9 s, inside the 1% | assumed |
| The worst past version reads 50 MB | `mem.cc`: 0.87 GB ÷ 70M pieces = 12.4 B a piece; × 2 million living ones = 25 MB of text snapshot, and by the sealing rule as much again in edits, and 0.5 MB. With only one kind of snapshot, graves included, the rule let 0.87 GB of edits gather | assumed |
| If every open asked the access service, a lost zone would send it 150,000 checks/s, three times the peak of opens | 100 gateways left × 1,500 logins/s, against NFR1's 50,000 opens/s. With signed roles, only first opens ask, and roles without a level by link when the link is turned on or changed. After a network cut of over an hour (EC4) no role is fresh: 8.3M sessions ÷ 300 s = 28,000 checks/s, within NFR1's opens | assumed |
| A signed role adds no staleness | `role.py`, 300 random runs of 6 hours, one document, gateways up to 8 s behind, reports up to 5 s late: 35,540 opens on a signed role, 0 let in against a report over 10 s old; without checking the reports since, 22,180. The role is bound to the person, device and document, and the sign-in is checked as at any open | observed |
| Whoever had the document open in the last hour gets in while the access service is silent, until NFR5's 5 minutes are over | roles are renewed each minute and a pull can lag 8 s, so one may be 61 minutes and 8 s old at the hour's end, and 65 minutes cover it. `role.py` with the service down: 0 failed at 65 minutes, 3 at 60. The exception, decided at checkpoint 5: someone with no level by name whose link was turned off and on again in that hour gets `TRY_LATER`, since only the service can say that they still hold it | observed |
| 2 GB of reports in each machine's memory, 7.8 GB at four times the load | 5,000/s × 100 B × 3,900 s = 1.95 GB; an index on top is left out. Every gateway and home already pulls them all, so this adds memory, not traffic. A machine that starts loads them from the relay first | assumed |
| Renewing roles costs a gateway 4,200 signatures a second | NFR1: 25M sessions ÷ 60 s = 417,000/s; ÷ 100 gateways, a zone gone. A keyed hash each, none measured | assumed |
| 240 GB a server each day while nothing is sealed | 16.2 TB × 3 ÷ 201 = 242 GB | assumed |
| Text stops within 10 s of a report (NFR5) | a pull starting just before the report stays valid 8 s, by the puller's own clock, kept for each relay group; a group's election takes about 5 s and the next pull 1 s, under 8, so it stops nobody. Both are guesses: the drill in Task 5 measures them | assumed |
| 176 MB/s of reports, 16 times that at four times the load | 5,000/s = NFR1's 50,000 opens/s ÷ 10, a guess; × 100 B, a guess; × (201 homes + 150 gateways) = 175.5 MB/s. Changes and machines both grow fourfold: 2.8 GB/s, 22 Gbit/s, too much for one leader. By 16 groups: 11 MB/s each now, 176 MB/s each then. 8,192 partitions ÷ 16 = 512 a group, so a partition reads one group | assumed |
| A lost relay group stops its sixteenth of the documents, however long it's out | NFR4 and NFR5: without its answers nobody can know who lost access to them or which were deleted. The access service confirms each group by a report in that group, so the other 15 stay confirmed. LLD2 promises confirmations, not that they come by group: ask its team before Task 5. If they don't, a group out for 5 minutes stops everything | assumed |
| No confirmed delete or reopening is lost by replacing a home | `takeover.py`: 300 random runs with homes dying before and after their commits and the relay trimming; position committed with the change: 0 documents left wrong; position not stored: 811 | observed |
| The relay can keep every report until its partition applied it | 5,000/s × 100 B × 86,400 s = 43 GB a day, 2.7 GB a group, if a partition has no home for a day. Homes store their position with each change and once a minute, so a new one reads back a minute at most. A gateway more than 65 minutes behind drops its sessions and starts afresh | assumed |
| With the access service down, `create` and first opens fail at once, and so does a delete or reopening without a role under 65 minutes old | only it can say what a newcomer may do and who owns a document (LLD2, NFR5 as amended the second time); people already in, and back within the hour, go on until NFR5's 5 minutes are over. Gateways cap the checks in flight, so a slow service makes first opens queue and holds up no edit and no returning app | inferred |
| A role with two levels is never too generous, and never refuses who still has access, without asking when a level drops | `link2.py`, 200 random runs of 4 hours, one document, 6 people, half of them holding the link, gateways up to 8 s behind, reports up to 5 s late, the service answering no questions about a fifth of the time: 1,678 drops, 0 seconds with more access than NFR5's 10 allow, and of 1,052 told `NO_ACCESS`, 0 who still had access; 8 got `TRY_LATER`. Everyone taken to hold the link: 198,027 seconds of text for people who mayn't have it. `by_link` without the value `ask`, so that a link turned on since isn't remembered: 38 of 1,094 wrongly refused when later removed by name | observed |
| Only the present owner deletes, as far as reports say | `link.py`: 0 of 106,557 deletes by a former owner when the relay group checks the role against its own reports, 39 when only the gateway does, which can be 8 s behind. Handing a document over is a report on each of the two people | observed |
| Turning off the link of a document 100,000 people read takes one report and no question; turning it on again, one question a person | reported person by person it would be 100,000 ÷ 5,000 = 20 s of the relay's whole load, if the service could list them. Each of 100 to 150 gateways lowers its 670 to 1,000 readers itself. Turned on again, those who come back are first opens: 100,000 are 2 s of NFR1's 50,000 opens/s. Those connected by name ask after all first opens, keep their level meanwhile, and ask once however often the link changes before the answer | assumed |
| The access service reports a link's change as one report on the document, and its answers give a person's level by name and their level by link | LLD2 promises every change, not in what form, and says nothing of two levels; that it can't list who holds a link is the staff engineer's assumption (checkpoint 4). That someone asks about a document never counts as holding its link (checkpoint 5). Ask its team before Task 5 | assumed |
| A link gives the same level to everyone who holds it | the staff engineer's assumption (checkpoint 5). If a link could be limited to one organisation, a report would have to say whom it covers, and a role which organisation its person belongs to. Ask the access service's team before Task 5 | assumed |
| No resent edit is applied twice | `takeover.py`, part 2: 20,000 random devices with lost replies and gaps: rows kept 31 days, 0 twice; kept 20 days, 17,448. By argument: an edit saved at T whose answer never arrived has its last contact at or before T, so once the row is gone, a day after T + 30 days, the edit is `LATE` | observed |
| Devices' rows take 28 GB a server | 1.2B opens a day (scoping record) × 31 days × 50 B (a guess) × 3 ÷ 201, if every open came from a new device and document | assumed |
| `Undelete` and `Restore` can't carry typing past the cap (LLD4) | `Undelete` names a deletion by the same device, and brings back characters we hold; `Restore` names a version, whose characters, order and authors the home takes from our stored copy, deleting only what the author's copy showed (EC1) | inferred |
| `seen` tells the home what the author's copy showed | the home replays the device's own edits since on the text at `seen`. `seen.py`: 4,534 restores by random authors, some offline, with undos pending: the same characters as on the author's page in all. Ignoring their own edits, 4,338 differ | observed |
| Erased by day 29 | NFR4: 14 days to bring back, then the 65 minutes above, files erased at once with 14-day recovery copies, Raft logs within a day | inferred |
| The access service can be told who owns a new document, and `create` confirms only then | LLD2 says it knows the owner, not who tells it; accepted as an assumption at checkpoint 1. Ask its team before Task 5 | assumed |
| 60 days of old formats | LLD5's 30 days of typing and FR4's 30 to arrive | inferred |
| A text snapshot plus edits no larger than it was when taken and 512 KB | the sealing rule: a text snapshot is due once sealed edits since the last outweigh it, plus one 256 KB block that crossed it, plus up to 256 KB unsealed. The kind with graves follows the same rule against its own size, so a document with many graves doesn't rewrite them every few edits | inferred |
| A crowd costs the home 150 copies of the text, 150 MB, where sending it to each reader would be 100 GB | NFR1, EC5: 150 gateways × 1 MB, against 100,000 × 1 MB; 1 million characters without IDs or authors at 1 byte each is a guess, and a document of 2 million doubles it. At 10 Gbit/s that is 0.12 s. A gateway's readers who arrive during the fetch, which doesn't wait for the next 3 s, share that one. At four times the load, 600 gateways, 0.6 GB. Each gateway sends 50,000 opens/s (NFR1) × 1 MB ÷ 100 = 0.5 GB/s at most, which its network must carry. Settled by a load test after Task 4 | assumed |
| Only these opens reach the home: a gateway's first for a document, an editor's while a place is free, and any from a device with unsaved edits | the gateway knows the role, and learns from the home whether the document is full. While it is, the gateway keeps its own waiting editors and names the longest waiting in each ask, so the home compares at most 150, and a freed place is given within one ask, 3 s. Unsaved edits need the home's device row (EC3, FR4) | inferred |
| A reader's first text is at most 10 s old (FR3) | its age counts from the start of the gateway's last answered ask, by the gateway's own clock, and the home answers only once a majority, asked after the ask came in, says it still leads, so a replaced home can't answer with old text: 8 s, plus under 2 s to send (a guess). During a takeover, about 6 s (assumed), newcomers may wait for the next answer, which NFR3 allows. An ask names the revision the copy has, and the answer the one it leads to and its checksum: a copy that doesn't match is fetched again | inferred |
| Gateways' copies take 5 GB of memory each at most | NFR1: 25M sessions × 20 KB (scoping record, a guess) ÷ 100 gateways, if every session read a different document | assumed |
| A repeated delete or reopening changes nothing | `deletes.py`: 200 random runs of a day, one owner with 3 devices, requests and answers lost or up to 3 hours late, 32,702 presses: 0 applied twice, 0 applied over something newer, 0 first presses wrongly ignored. Applied whenever they differ from the state: 5,103 twice. With IDs remembered 65 minutes: 2,383 twice. With each repeat carrying a renewed role: 183 twice | observed |
| The relay group can tell whether the document was deleted or reopened since a role's position | it holds every report for 65 minutes, and orders the two requests and the reports in one log. The answer always gives the document's state and the owner's role as of now, so a later press starts from there. One older than 65 minutes is refused, and the app opens the document again and shows the person its state, never resending by itself. `open` gives both to anyone who still has a level, for a deleted document too, so an owner can bring it back from any device; a stranger gets `NO_ACCESS` and doesn't learn that it was deleted. After day 14 it gives no role, and erasing starts 65 minutes later, when no role given before can still act. A delete of a document that is already deleted changes nothing, `deleted_at` included, so gateways and homes that lag 8 s do no harm | inferred |
| An owner can undo their own delete, and a role from before it can't | `undo.py`: 200 random runs of a day, one owner with 3 devices, gateways and homes up to 8 s behind, lost and late messages. Within an hour of a device's own delete, 3,663 of 3,734 reopenings worked with the role the answer gave; of the other 71, 49 had another change within the minute; 15 were delayed on the way, and another device reopened the document 65 to 455 s after the press; 4 had a role over 65 minutes old; and 3 came as the run ended. Traced (`undo_trace.py`): all 68 that were answered were told the document's true state, and the 15 were told "open", which it was. So none was reported as done while the document stayed deleted. Where neither answers nor opens gave a role, 0 of 349 worked. In no run was a press applied twice, or over a change its person hadn't seen | observed |
| Gateways' asks: 410,000 a second, 2,000 a server, now and at four times the load | 150 gateways × 8,192 partitions ÷ 3 s; ÷ 201. With a zone gone, 100 and 134 give 2,000 again; at four times, 600 and 804 do too. They list at most 25M sessions ÷ 3 s = 8.3M documents/s (NFR1), if every session read a document of its own: 20 an ask, and with a zone gone 62,000 a second a server. At 24 B each that is 1.5 MB/s in; finding and comparing one took 33 ns (`asks.cc`, 150,000 documents), 0.2% of a core. Only that lookup was measured: Task 4's load test settles what the asks cost in all. The answer names only documents that changed or are still loading, so a slow one holds up no other. Changes are at most 22.5M readers ÷ 3 s × 6 edits × 150 B ÷ 134 = 50 MB/s a server, if every reader's document has one person typing | assumed |
| Asks write nothing, and can't pile up | the check that a majority still follows is a message to each replica, and one covers every read waiting when it is sent: at most 2,000 checks a second a server for asks even if none is shared, and 250 for NFR1's 50,000 opens/s if all were readers'. Under the former rule, a marker for each document asked about, it was 8.3M × 3 replicas = 25M rows/s, 55% more than the edits' 45M. A gateway has one ask out per partition, so a new home finds at most 150 waiting, and gateways spread theirs over the 3 s. A later-dated marker is still written where someone opens a past minute, one for each such view at most | inferred |
| What an open is checked against, in order | moved here from the body in round 2. The gateway takes opens only while its pulls and the service's confirmations for the group are recent. A role whose position is within the 65 minutes in memory: apply the reports since, one on the person to the level by name, one on the link to the level by link if the role has one. No role, an older one, or a link turned on or changed since: note its own position, ask the service, then apply the reports since that position; questions about links go after all first opens, and meanwhile the level by name holds and edits it doesn't allow wait. No answer, and no level by name: `TRY_LATER`. The home applies the reports since the role's position from its own memory. No level left: `NO_ACCESS` and the device's last saved number (EC3), never the state. `role.py` and `link2.py` simulate these rules | inferred |
| A minor rival, moved here from the Appendix in round 3: Eg-walker, positions plus an edit graph | holds only text in memory, but a merge reads the 173 MB of edits missed meanwhile | inferred |
| Rivals of the access design, moved here from the Appendix in round 2 | storing owners ourselves: deletes survive a silent service, but so do a former owner's. One level a role, asking again when it drops: simpler answers, but a silent service bars those with another way in (EC3). Asking at every open: nothing signed, but 150,000 checks/s after a lost zone, and outages block returns | inferred |

## Revision log

- R0: first draft.
- C1: to the staff engineer's correction. (a) Alternatives, Merging Edits: the OT bullet leads with two days offline, then undo, and names the patch for split words. (b) Data model and storage, Document Home (both diagrams), Failure Modes, Appendix: every replica keeps an open document's latest snapshot and the blocks since on its own disk; a zone takes 22 s, and the copies 42 GB a server. Replicas that keep only unsealed edits moved to Alternatives, and keeping all history to the Appendix's minor rivals. So that many graves aren't rewritten every few edits, a snapshot is now due once edits outweigh the last snapshot, not the text, and only the newest keeps graves. Large edits wait on two replicas' disks, not in object storage. (c), (g): unchanged. (d) Estimates, Merging Edits' cons: 0.45 MB on average, 4.8 GB at worst, 67 GB a server with a zone gone. (e) Failure Modes: closed documents don't open without object storage. (f) Document Home: the marker only when no later edit exists. (h) API: `create` confirms once the access service has the owner. Missing: Failure Modes has the access relay and its releases, and slow commits joined the home's bullet. Shortened: Placing, formats, restoring. Open Questions: object storage's load rate is closed by (b). Estimates: a lost zone's logins moved to the Appendix, two days offline into the offline diagram. Work Breakdown: formats joined the archive. No requirement breaks.
- R1: answers round 1 and D2's small edits. Data model: `partitions` with the last relay position applied, `reports` keyed by one of 16 relay groups, how long a report and a device's row last, text snapshots beside those with graves. API: a repeat's lifetime, `FULL`'s exceptions. Merging Edits: the `Restore` operation. Document Home: a new home applies missed reports before it serves; the rule for text snapshots; the clock rule moved into the data model. Access and deletion, Failure Modes, Open Questions, Work Breakdown: the relay's groups, the access service slow and down, its 150,000 checks/s, a takeover drill. Estimates: access changes. Appendix: the latency budget, graves loading after an open. D2: (a) "than it was when taken"; (b) a new home fetches a large edit it lacks; (c) old apps carry styles they can't show; (d) the drill in Task 5. Cut for words: one document's messages, replicas that keep only unsealed edits as an alternative (now its cost in Data model and storage), partitions that keep all history, live edits to viewers (Open Question 3 has it). No requirement breaks. changes confirmed: R1-1, R1-2, R1-4, R1-5
- C3: to the staff engineer's correction. (b) Access and deletion, Data model (`reports`), Failure Modes, Work Breakdown: the access service confirms by relay group, so a dead group stops only its sixteenth. (c) Requirements: NFR5 as amended 01/01/27. API: `open` takes and returns a signed role, and `TRY_LATER`. Access and deletion: a new diagram of an open on a signed role. Estimates: the reports sit in every gateway's and home's memory, 2 GB, kept 65 minutes, not 60, since a role is renewed each minute. Both other sequence diagrams carry the role. Failure Modes: first opens and `create` fail, signed roles work. Open Question 5 is closed; asking at every open moved to the Appendix's minor rivals. (e) Merging Edits, Appendix: `Restore {version, seen}`. Cut: the Overview's last two sentences; for words, the modulus of the checksum and the line that a cut-off machine silences itself, which the access diagram shows. One conflict to decide: deleting or reopening needs an owner's role, so while the service is silent, an owner who hasn't had the document open in the last hour can't, which neither NFR4 nor NFR5 excepts.
- C4: to the staff engineer's additions. (a) Requirements: NFR5 as amended the second time on 01/01/27. Failure Modes: without the service only recent signed roles delete or reopen. Access and deletion, first diagram: the relay confirms neither once the service is silent for 5 minutes. Appendix, minor rivals: storing owners ourselves. (b1) API: `delete(doc, role)`, `reopen(doc, role)`. Data model: the signed role's fields, with `owner` as a level. Access and deletion: the relay group checks an owner's role against its own reports. (b2) Data model: the role says name or link, and a report can say what the link gives. Access and deletion, text and both diagrams: one report lowers or ends every role a link gave, then gateways ask what each person still has. Beyond the correction: someone removed by name is asked about too, since the link may still let them in, and a link that now gives more makes those below it ask, keeping what they have. Work Breakdown: links in Task 5. Cut for words: who pulls from the relay, which its diagram shows, and wording in the API, Gateways and the Appendix. Two conflicts to decide, both only while the service doesn't answer. NFR5: someone whose link was turned off, or who was removed by name, and who still has access the other way can't come back until it answers, even if they had the document open in the last hour. EC3: someone with nothing left learns which edits are refused, and the text leaves their device, only once it answers.
- C5: to the staff engineer's correction. (a) Data model: the signed role has `by_name` and `by_link`, the better counting, in place of one level and `via`. Access and deletion, text and both diagrams: a report on a person sets the first, one on the link the second, and nobody is asked when a role drops, so C4's two conflicts (NFR5, EC3) are gone; the service's answers must give both levels. Merging Edits, offline diagram: the service's answer. Work Breakdown: both levels asked of the access service. Appendix, minor rivals: one level a role, asking again when it drops. (b) Access and deletion: a link report changes only roles with a level by link; the others ask the service once, and get `TRY_LATER` in a silence if nothing else lets them in. The text states that a link gives all its holders the same level. Evidence: that whoever asks is taken to have the link is gone. Needed by (b): `by_link` can say `ask`, or someone removed by name after the link was turned on, and before the service answered, would be refused though the link may still let them in. Moved for words: "Saved" into the API's first sentence. Cut for words: a home's 6 s in Failure Modes, which the Overview has; that `Undelete` and `Restore` carry no text, which the Evidence has; the checking of sums in History, which the sealing diagram shows; the erasing table's first row, which NFR4 has; wording in Estimates, Data model, Merging Edits, Gateways and the Appendix. No row breaks beyond what the correction decides: in a silence, someone let in only by a link that was turned off and on again within the hour waits, though their device had the document open.
- R2: answers round 2. Gateways and readers: a reader's first text comes from the gateway's copy, which the gateway now asks the home to bring up to date, where the home used to send; one waiting editor named per gateway (R2-1). Access and deletion: the two diagrams are replaced by a lead-in, a small diagram and a paragraph; the order of checks at an open is in the Evidence table, EC3's rule in Merging Edits' offline diagram, the link assumption in the data model's role (R2-2). API: a repeated `delete` or `reopen` carries its first role, and is ignored after a later change or 65 minutes (R2-3). Document Home: LLD3 (R2-4). Estimates, Appendix: the relay's sizing moved to the Appendix, beside the crowd's; the three access rivals moved to the Evidence table. Failure Modes, Work Breakdown: shorter, the stop rules being in Access and deletion. Cut for words: the example for undo, the comment on `seen` and what an open document's memory holds, which the Appendix and the cons have; the 100,000 loads a second a lost zone would need, which the Evidence has. No row breaks. changes confirmed: R2-1, R2-3
- R3: answers round 3, with D6's edit. API: `delete` and `reopen` answer with the state and a new role, in D6's words, and `open` returns both too, also for a deleted document (R3-2). Gateways and readers: a gateway sends each partition one ask every 3 s for all its documents there, not one a document; Document Home: a read no longer commits a marker, the home checks that a majority still follows, which writes nothing; Appendix: the asks' rate beside the crowd's (R3-1). The marker stays only where a past minute is shown. Cut for words: that roles keep levels by name and link apart, which the data model's role shows; that an edit stores its checksum, which the data model has; where a gateway fetches its copy from, which the next sentences say; Eg-walker as a minor rival and the crowd's 0.12 s, both now in the Evidence table. No row breaks. changes confirmed: R3-1, R3-2
- editorial: adopted with corrections: (1) API, `open` (R4-1, D7): it returns the device's last saved number, which EC3 owes even those who lost access, then `NO_ACCESS` to anyone without a level, and the state and a new role only to the others; Evidence, the rows on telling a deletion since a role's position and on the order of checks at an open, say the same. (2) Work Breakdown, Task 4 (D7): its load test includes the gateways' asks; Evidence, the asks' row, says that only the lookup was measured. (3) Evidence, the undo row: the cause of the 15 failed undos, traced; none was reported as done while the document stayed deleted. (4) Document Home, "no larger than its size when taken plus 512 KB": checked against the sealing rule and the 50 MB sum, where the two limits are added (25 MB of snapshot, 25 MB of edits, 0.5 MB), so the rewrite's sentence stands unchanged. (5) For words, no claim lost: Data model and storage no longer repeats what each replica copies, which its diagram's copies table shows; API, `FULL`, "lengthening edits" for "edits lengthening the text".
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 of 1,500 words.

## Objection responses

- R1-1 | accepted | Each partition's Raft group stores the last relay position it applied, in the same commit as what the report changed. A new home applies the reports past it before serving, and the relay keeps a report for 65 minutes and until its partition has applied it, so deletes and reopenings survive a takeover. Data model, Document Home's first diagram, Access and deletion. Simulated: 0 wrong in 300 runs, 811 documents wrong without the stored position.
- R1-2 | accepted | The Appendix has the load: 176 MB/s now, 2.8 GB/s at four times the load. The relay is 16 Raft groups from the start, chosen by partition, 176 MB/s each even then. Losing one stops a sixteenth of the documents, not everyone, also past 5 minutes, since the access service confirms by group (checkpoint 3).
- R1-3 | accepted | The failure mode now covers the access service: down, opens fail at once and everything stops after 5 minutes; slow, only opens wait. The 150,000 checks/s are Open Question 5, with what we'd do if it can't. Since checkpoint 3 that is the design: returning apps carry signed roles, so only first opens, `create` and roles without a level by link once the link is turned on or changed (checkpoint 5) ask the service (NFR5 as amended).
- R1-4 | accepted | The Appendix has a budget for edits, opens and versions, all assumed. Graves start loading after an editor's open, not at the first edit. Text snapshots now follow their own size, so the worst past version reads about 50 MB, not 0.87 GB.
- R1-5 | accepted | `FULL` lets through `Undelete` and the new `Restore`. The home knows them by the operation: neither carries text, one names the device's own deletion, the other a version whose text we take from our own copy and, since checkpoint 3, the revision its author had seen. 2 million stays the limit for all.
- R1-6 | accepted | A device's row lasts 31 days after its last contact, a day longer than FR4 lets an edit return, so an edit whose row is gone is refused as `LATE`. Simulated: 0 applied twice at 31 days, 17,448 at 20.
- R2-1 | accepted | Gateways and readers: a reader's first text comes from the gateway, which fetches the visible text from the home once and asks for the net change every 3 s; a copy over 8 s old serves no newcomer. EC5's crowd costs the home 150 copies, 150 MB (Appendix), and one waiting editor a gateway. The diagram that had the home send the text is gone.
- R2-2 | accepted | Access and deletion is one lead-in, one diagram of under 50 words and one paragraph. The open's order of checks and the three access rivals are now rows in the Evidence table, the relay's sizing is in the Appendix, and what stays on a device (EC3) is in the offline diagram.
- R2-3 | accepted | A repeat carries the same signed role as the first press, and the relay ignores it if the document was deleted or reopened since that role's position, or after 65 minutes, as long as it holds its reports. No request number is needed. Simulated: 0 applied twice in 32,702 presses, 5,103 without the rule.
- R2-4 | accepted | LLD3 is cited in Document Home, where every edit is placed by the home.
- R3-1 | accepted | Asking per document with a marker each was too dear, so both changed. A gateway asks each partition once every 3 s, for all its documents there: 410,000 asks/s, 2,000 a server, also at four times the load (Appendix). They list at most 8.3M documents/s, 62,000 a server with a zone gone, 0.2% of a core at the 33 ns measured. Reads commit nothing: before answering, the home checks that a majority still follows, one check for all reads then waiting (Document Home). The 55% more servers are gone.
- R3-2 | accepted | API: `delete` and `reopen` both answer with the state and a new role, and `open` returns both too, for a deleted document as well, so an owner can undo a delete at once or from another device within the 14 days (NFR4). Simulated with lagging gateways: 3,663 of 3,734 undos worked, the rest mostly overtaken by another device's press; without a new role, none did.
- R4-1 | accepted | API: `open` gives the state and a new role only to someone who still has a level. Anyone else gets `NO_ACCESS`, with only their device's own last saved number (EC3), so a stranger doesn't learn that a document was deleted. The Evidence table says the same.
