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

