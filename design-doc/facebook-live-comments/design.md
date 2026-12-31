# RFC: Facebook Live Comments

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Live video viewers type comments that everyone watching sees within seconds. Nothing exists yet.

## Problem Statement

Sending everyone everything works for twelve relatives. For 8 million viewers and 10,000 comments a second it makes 80 billion deliveries a second, and a comment taken back stays on every cut-off screen. The forcing question is how to put a flood in one lasting order, choose a few comments, and take any back from every screen, whatever fails.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A signed-in viewer can post a comment of up to 500 characters on a live broadcast, at most one every 2 seconds per person across their devices; they see it at once and, unless it is removed, for as long as they watch on that device, marked failed if refused, and a resend stays one comment. |
| FR2 | A signed-in viewer sees every comment, in FR4's order, while at most 30 arrive in any 10 seconds; beyond that, a label says some are left out, and they see 30 per 10 seconds that everyone shares (picked the broadcaster's first, then by a given score among those of the same few seconds, and shown in one sequence as picked), plus up to 10 more per 10 seconds of their friends', each added at the end as it comes; from 10 seconds after either of two people blocks the other, neither is shown or loads the other's comments, which aren't replaced, though those already on screen stay until comments are next loaded, by a reconnect too, and the broadcaster and moderation still see everyone's. |
| FR3 | A viewer who joins or returns sees the last 100 comments of the shared selection, in FR4's order, and then live ones added at the end, with no repeat and no hole where live begins, and a mark where earlier ones can be loaded. |
| FR4 | A viewer can page back through every comment that isn't removed, or hidden from them by FR2's blocks, in one unchanging order, from now or from any moment of the broadcast, while it is live and for as long as its video is kept. |
| FR5 | A comment's author, the broadcaster or moderation can remove it, and the latter two can remove every comment of one person's confirmed so far on the broadcast, bar them from commenting on it again, which they are told, or both; what is removed is gone from every screen for good, its author's included, except that a page open when something is removed after the broadcast keeps it until comments are next loaded. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold with 20 million viewers on 200,000 broadcasts, 8 million of them and 10,000 comments a second on one, 30,000 a second on the others together and at most 2 million viewers and 2,500 a second on any of those, and no broadcast, busy or failing, slows another, except those on the same lost machine or zone as in NFR4 (assumed). |
| NFR2 | **Speed.** 99% of comments are confirmed within 500 ms and 99% of first screens answered within 1 second at 100,000 joins a second, both measured at the server, and 99% of the comments FR2 shows are on screens with a working connection within 2 seconds of being confirmed, or 5 for the shared ones when some are left out (assumed). |
| NFR3 | **Taking back.** A removal confirmed during the broadcast leaves 99% of connected screens within 2 seconds and every screen within 10, older pages included, through any failure, if need be by EC2's hiding; pages read after any removal never hold what it removed, whose text is kept 90 days for moderators only (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses no confirmed comment, removal or bar, and 99% of the viewers connected through it, or watching a broadcast it handled, see live comments, and can post and remove, within 10 seconds, or 30 for a zone, as an exception to the speeds in NFR2 and NFR5 and to NFR3's 2 seconds (assumed). |
| NFR5 | **Paging back.** 99% of pages of 50 are answered within 500 ms at 50,000 a second, and paging slows before anything live does (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Comments on any one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's for that broadcast once the 30 seconds end, may be refused, at once (assumed). |
| EC2 | A phone can't be sure it knows every removal confirmed over 10 seconds ago, because it or its server is cut off: during the broadcast it hides every comment, the viewer's own included, until it can, as an exception to FR1, FR2, FR3 and FR4. |
| EC3 | The friend and block graph is down: people who need no block list, or whose list the system still holds, see comments but no friends' beyond the shared ones, and everyone else sees none but their own until their list loads, but can post, as an exception to FR2, FR3, FR4, NFR2 and NFR4. |
| EC4 | Some must be left out and a comment competing by score has none: it waits 3 seconds for one, then until the 4th may only fill a place that scored ones leave empty, and after that is no longer picked, so the selection goes on when scores stop (assumed). |
| EC5 | The broadcast ends with comments on their way: those received are kept, later ones are refused, and a resend of a kept one is still confirmed. |

### Out of Scope

- Comments under ordinary posts or after the end: another system's.
- Reactions, viewer counts, replies, mentions, pinning, editing, pictures, stickers, paid comments, co-hosts, notifications, search, export, showing who watches, matching video delay or replay: other features.
- Choosing by language, translation, the ranking model, the classifier: scores are given (LLD3).
- Turning comments off, followers only, private audiences, signed-out viewers: access rules.
- Losing the region (LLD1).

## Estimates

All rest on assumed inputs.

- **One choice, sent.** 8 million messages/s × 7.9 µs ([Whatnot](../whatnot/rfc.md)) = 63 cores: ordinary gateways do it.
- **One order.** 80,000/s × 0.2 µs to judge (measured without network) = 2% of a core, so one process suffices; its 24 MB/s of 300-byte comments must spread over the store.
- **Friends.** By author, 10,000/s × 300 = 3 million lookups/s, 0.06 core (measured). By viewer, 100,000 joins/s exceed LLD2's 40,000 friend lists.
- **Gateways.** 20 million / 50,000 = 400; 600 survive a zone's loss.

## Proposed Solution

### Overview

This RFC defines live comments where one server per broadcast, its owner, numbers comments, chooses the shared ones and records both before others see them, and where a phone that can't prove it knows recent removals hides everything. It assumes fast commits in a flood and rare 10 s losses of contact.

*Diagram: phones, gateways, comment servers, CockroachDB, page servers, classifier, graph; posts up, choices and removals down, echoes dashed.*

Deep dives: Broadcast Loop, one order under floods and crashes, and Taking Back, NFR3 with machines cut off.

### API

Signed-in viewers hold one WebSocket, `GET /v1/broadcasts/{id}/live`, live or replay:

- `join`: sealed block list, own comments' numbers. Answers the last 100 shared comments, own ones since removed, `more_before` (FR3).
- `post`: `request_id`, `text`, `resend`. Answers `CONFIRMED` with `seq`, the same for a repeated `request_id`, or `REFUSED`: `INVALID`, `TOO_SOON`, `BARRED`, `ENDED`, `BUSY`.
- `page`: a number or a time (FR4). Page n is positions 50n to 50n + 49, less any removed or blocked.
- `remove`: a `seq`, or a person with `comments`, `bar` or both (FR5); repeatable; `FORBIDDEN`.
- Pushed: comments, removals, `some_left_out`, `barred`, `ended`.

Internal: `POST .../removals` (moderation, classifier), `GET .../removed` (moderation), `PUT /v1/broadcasts/{id}` (video: start, end, delete).

### Data model and storage

Access patterns: append a round; read 50 by position or time; remove one or a person's; find a resend.

```mermaid
erDiagram
    broadcasts ||--o{ comments : "numbered 1, 2, 3"
    broadcasts ||--o{ rounds : "one commit each"
    broadcasts ||--o{ bars : ""
    servers ||--o{ broadcasts : "owns"
    broadcasts {
        uuid broadcast_id PK
        id broadcaster
        enum state "LIVE, ENDED"
        id owner FK "a server_id, indexed"
        int epoch "raised by each new owner"
        int version "the last round"
        int last_seq "no comment above it counts"
    }
    comments {
        int slot PK "hash of broadcast_id and seq / 1000"
        uuid broadcast_id PK
        int seq PK "the one order"
        id author
        uuid request_id "unique with broadcast_id, author"
        string text "erased 90 days after removal, or with the video if not removed"
        time at
        time removed_at
        id removed_by
    }
    rounds {
        uuid broadcast_id PK
        int version PK
        time at "indexed with broadcast_id, for jumps"
        int last_seq
        json picked "seqs, in the order shown"
        json removed "seqs, or a person up to a seq"
    }
    bars {
        uuid broadcast_id PK
        id person PK
    }
    servers {
        id server_id PK "new at each start"
        string address
        int beat "raised every second"
        bool dead
    }
```

A round commits whole, in two of three zones (NFR4), so the store is CockroachDB, a SQL database split into ranges spread over machines. `slot` sends each 1,000 neighbours to another range, yet a page reads one.

### Gateways

Gateways keep each broadcast's last 100 shared comments, so joins read no store (NFR2). They find owners by hashing over live servers; a wrong one redirects.

**Blocks.** Gateways withhold by block lists and the graph's feed of new blocks (FR2). Phones keep a copy only gateways can open, so a lost zone's viewers reload none (NFR4), and a graph outage hides comments only from people without one (EC3).

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Gateway
    participant F as Friend and block graph
    participant O as Owner
    P->>G: join: token, sealed block list, own comments' numbers
    alt the broadcaster on their own broadcast, or moderation
        Note over G: needs no block list, sees everyone (FR2)
    else sealed list under 15 minutes old
        G->>G: open it, add newer blocks from the feed
    else none, or too old
        G->>F: block list, both directions
        F-->>G: list
        Note over F,G: no answer: only the viewer's own comments show,<br/>they can post, and the gateway keeps asking (EC3)
    end
    opt first viewer of this broadcast here
        G->>O: subscribe
        O-->>G: last 100 shared, then every round
    end
    G->>O: this person watches here
    Note over G: in one step: put the phone on the broadcast's list and copy the last 100,<br/>so the next round follows with no gap and no repeat (FR3)
    G-->>P: last 100 by seq, minus blocked people's, more_before,<br/>own comments since removed, a newly sealed list
    G-->>P: live comments, added at the end, and a newly sealed list every 10 minutes
```

### Broadcast Loop

One loop per broadcast, spread over 30 comment servers:

```mermaid
flowchart TB
    I["Posts, scores, removals and End, stamped as they arrive"] --> A
    A{"Admit"}
    A -->|"request_id known: from the last minute's memory,<br/>or for a resend the index"| R["Its first confirmation"]
    A -->|"invalid, too soon, barred, ended,<br/>or past NFR1's rate plus 30 s at 80,000/s (EC1)"| X["REFUSED"]
    A -->|yes| N["Number it: seq + 1, the one order (FR4)"]
    N --> Q{"At the next round, 250 ms after the last:<br/>did at most 30 arrive in the last 10 s?"}
    Q -->|yes| ALL["Pick every waiting comment, by seq"]
    Q -->|"no: a crowd"| P["Once a second pick up to 3, at most 30 in 10 s:<br/>the broadcaster's, however old<br/>then scored ones, best first, up to 4 s old<br/>then unscored ones, 3 to 4 s old (EC4)"]
    ALL --> C
    P --> C["Commit the round: comments, picks, bars, removals,<br/>if epoch is mine and version is my last"]
    C --> S["Release confirmations, picks, removals"]
    S -->|"a crowd comment<br/>its first round didn't pick"| F["Send at once to the author's friends watching;<br/>it can still be picked, and nobody sees it twice"]
    S -.->|"only now the next round"| Q
```

A crowd's oldest pick leaves 1 s of NFR2's 5.

**Floods.** A round over 1,000 comments first inserts them in parallel transactions, each checking `epoch`; its commit then raises `last_seq` over them. The classifier gets a broadcast's newest comments first, at most NFR1's rate, so bursts delay no other's scores.

**Friends.** Gateways tell owners who watches; the graph gives a friend list per crowd comment, at most NFR1's rate (LLD2). Gateways pass on 10 per 10 s (FR2).

```mermaid
sequenceDiagram
    participant A as Author's phone
    participant G as Gateways
    participant O as Owner
    participant S as Store
    participant X as Classifier and graph
    participant V as Viewers' phones
    A->>A: show it at once
    A->>G: post with request_id
    G->>O: post, at most 500/s a broadcast<br/>from each gateway, else BUSY
    O->>O: stamp, admit, number
    alt at most 30 arrived in the last 10 s
        O->>S: round: comments, all of them picked
        S-->>O: committed in two zones
        O-->>G: confirmed, and the picks
        G-->>A: CONFIRMED, seq
        G->>V: the comment, except across a block
        O->>X: text to check: the classifier may remove it
    else a crowd
        O->>S: round: comments, any picks due
        S-->>O: committed in two zones
        O-->>G: confirmed
        G-->>A: CONFIRMED, seq
        O->>X: text to score, and the author's friend list
        X-->>O: friends: those watching get it now
        O->>G: comment, for these people
        G->>V: friend's comment, at most 10 in 10 s
        X-->>O: score
        O->>S: within 4 s, a round picks it, or it's left out
        S-->>O: committed
        O->>G: picks, some_left_out
        G->>V: picks, minus what friends already got
    end
    Note over A,O: no answer: the phone resends with the same request_id, marked resend
    Note over O,S: no answer: the owner repeats<br/>the same round, and version lands it once
```

**Takeover.** Servers raise `beat` every second. One whose beat stays still through 3 s of another's own is marked dead, and its next beat is refused.

```mermaid
sequenceDiagram
    participant G as Gateways
    participant A as Owner A
    participant S as Store
    participant B as New owner B
    A->>S: insert comments 901 to 1,900
    Note over A: dies, or is cut off, before the round commits
    B->>S: A's beat still through 3 s of mine: mark A dead, if unchanged
    B->>S: A's broadcasts that hash to me: owner = me, epoch + 1
    A->>S: late: commit the round, old epoch
    S-->>A: refused
    B->>S: delete comments above last_seq, 900: never confirmed
    B->>S: load the last 100 picks, bars, arrivals of the last 10 s
    G->>B: subscribe, my last version, who watches here
    B-->>G: picks and removals of the rounds since
    G->>B: unanswered posts, resent by their phones
```

A machine's broadcasts are back in 7 s, a zone's in 16 (NFR4); waiting comments lose their turn.

End queues behind posts received; later ones get `ENDED`, but resends a lookup (EC5).

**Pros:** order, choice and confirmation are one commit. **Cons:** any store machine's loss stalls a flooded broadcast up to 7 s, as its slots are everywhere; as crowds thin, ten seconds can show 42.

### Taking Back

Pushing isn't enough: cut-off gateways still talk to phones, replaced owners to gateways.

**Recording.** The owner marks the rows, records the removal in a round, queues it to every subscribed gateway, then confirms. A person's covers every `seq` so far, after any bar (FR5). Gateways forward it to phones that may hold it, and drop anything still on its way that the last minute's removals name.

**Proving.** An echo's answer follows, on the same ordered connection, every removal confirmed before the echo was sent:

```text
gateway: echoes every comment server each second.
         proven = when I sent the owner's last answered echo
server:  answers "current" only within 3 s of sending a beat the store
         accepted: nobody can have replaced it sooner.
phone:   echoes every 2 s; the answer gives the gateway's proof's age.
         proven = when I sent my last answered echo - that age
         before drawing: if now - proven > 10 s, hide all (EC2)
```

Each reads only its own clock. Proof is normally under 4 s old, so 6 s of silence blanks nobody.

```mermaid
sequenceDiagram
    participant M as Moderator
    participant A as Owner A
    participant B as New owner B
    participant G1 as Gateway 1
    participant G2 as Gateway 2
    participant P as Phone
    Note over A,G1: 0 s: A and gateway 1 lose the store and everyone else, but not each other
    G1->>A: echo
    A-->>G1: current, until 3 s after its last accepted beat
    P->>G1: echo
    G1-->>P: my proof is 1 s old
    Note over B: 4 s: marks A dead, takes the broadcast
    M->>B: remove comment 812
    Note over B: marks the row, commits the round
    B->>G2: removed 812
    B-->>M: confirmed, at 7 s
    G1->>A: echo
    A-->>G1: not current
    Note over G1: hears almost no server: closes its connections
    P->>G2: join
    G2-->>P: last 100, without 812
    Note over P: had no gateway been reachable, everything would be hidden<br/>by 13 s: 10 after the last proof, before 812's 17 s
```

`ended` comes last, so phones holding it stop checking; later removals only mark rows (FR5).

**Pros:** it holds through any cuts, and no removal waits for 600 gateways. **Cons:** 158 cores of echoes; blank lists after 10 s.

### Page servers

Twelve servers read pages at the store's lowest priority, so paging slows first (NFR5). Pages are fixed, so one read, begun after they asked, serves everyone replaying one goal, without anything removed (NFR3).

## Alternatives Considered

### Broadcast Loop

**Chosen:** One owner per broadcast, one selection for everyone.

- **Several writers per big broadcast, merged by time.** Pro: no single process to outgrow. Con: order is settled only up to the slowest writer, so one dead one still stops picks (FR4).
- **Ranking for each viewer.** Pro: more personal. Con: 80 billion checks/s.

### Taking Back

**Chosen:** Phones hide unless echoes prove them current.

- **Push, with retries.** Pro: no echoes, no blanks. Con: cut-off phones keep showing removed comments (NFR3).
- **Confirm once every gateway has it.** Pro: a simple promise. Con: one dead gateway delays every removal.

### Store

**Chosen:** CockroachDB, one guarded commit a round.

- **Kafka, a replicated log, feeding a page store.** Pro: one partition takes 24 MB/s. Con: pages lag the log, so they show removed comments (NFR3).
- **Cassandra, a database spread by hash.** Pro: cheaper writes, no leader to lose. Con: no conditional commit spans partitions, so replaced owners' late writes can land (NFR4).

## Failure Modes and Observability

Five modes matter:

- **A comment server dies.** Its 6,700 broadcasts freeze up to 7 s; a crashing loop stops one (NFR1).
- **A gateway or zone dies.** Phones move after 4 s of silence, within 2 s, or 12 if told to wait; a zone's broadcasts blank for seconds (EC2).
- **The store stalls.** Nothing new shows; after 8 s, screens blank.
- **Scores stop.** Unchecked comments fill the selection (EC4).
- **The graph stops.** No friends' comments, no new blocks (EC3).

Metrics that track:

- Age of comments shown and of phones' proof; blank screens; removal times.
- Round time, unscored picks, `BUSY`.

## Open Questions

1. **May unscored comments reach 8 million screens?** Current design: assumed. If not, only the broadcaster's show meanwhile.
2. **Will viewers accept blank lists after 10 s offline?** Current design: assumed. If not, FR5 covers connected screens only.
3. **Does the graph report blocks within 5 s, rereadable for 15 minutes?** Current design: assumed. If slower, FR2's 10 s grow.
4. **Is one comment every 2 s per broadcast?** Current design: assumed. If not, a [limiter](../rate-limiter/requirement.md) precedes the loop.
5. **How long do rounds take?** Current design: assumed 100 ms for 2,500 comments, 400 for 20,000. If slower, rows pack 1,000 comments.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Broadcast Loop | Rounds, choosing, flood test (FR1, FR2, NFR2, EC1, EC4, EC5). | none |
| 2 | Taking Back | Removals, bars, echoes (FR5, NFR3, EC2). | Task 1 |
| 3 | Takeover | Beats, claims (NFR4). | Task 1 |
| 4 | Gateways | Joins, blocks (FR3, NFR1, EC3). | Task 1, **graph** (external, feed) |
| 5 | Friends and scores | Watchers, lists (FR2, EC1). | Task 4, **classifier** (external, scores) |
| 6 | Page servers | Pages, erasing (FR4, NFR5). | Task 1 |

## Appendix

**Back after a loss (assumed).**

```text
machine: 4 s until its beat is seen still + 1 s for others to reread the
         servers + 2 s to claim and load = 7 s
zone:    7 s for the store's leaders to move + 7 + 2 s more loading = 16 s
phones:  6.7 million / 400 gateways = 16,700 x 344 us a handshake = 5.7
         core-seconds, over 12 s
```

**Age of a phone's proof.** 1 s between gateway echoes + 2 s between phone echoes + two round trips, 0.6 s = 3.6 s.

**Choosing, simulated.**

| Load | Shown | Oldest pick |
| --- | --- | --- |
| At most 30 in any 10 s, 3,000 runs | every comment, in order | 0.25 s |
| 2,000/s, scores after 0.5 s | 30 per 10 s | 3.9 s |
| 2,000/s, scores after 1.5 s | 30 per 10 s | 4.0 s |
| 2,000/s, no scores | 30 per 10 s, all unscored | 4.0 s |

**Taking back, simulated.** 5,000 runs of random cuts, crashes, pauses and store stalls, 1,834 takeovers: none showed a removed comment past 10 s. Without the server's 3 s rule, 7 did; counting any answer as contact, 184.

**Echoes.** 20 million phones / 2 s × 2 messages × 7.9 µs = 158 cores, 0.4 for each of 400 gateways.

## References

- [Whatnot](../whatnot/rfc.md), whose version guard and beats this RFC reuses, and whose cost per message it borrows.
- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md), transactions across ranges, and reads that see every earlier commit.
- [CockroachDB: Hash-sharded Indexes](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/hash-sharded-indexes.md), why rising keys make one hot range.
- [CockroachDB: Performance Best Practices](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/performance-best-practices-overview.md), on splitting large inserts into batches.
- [CockroachDB: Admission Control](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/admission-control.md), background priority for a session's reads.
- [CockroachDB: `config.go`](https://github.com/cockroachdb/cockroach/blob/00273bd1ed9c4fbf59f1f6494a9b0d2158759959/pkg/base/config.go#L182-L190), the 2 to 7 seconds a range's leader takes to move.
- [Kafka: Design](https://github.com/apache/kafka/blob/15f080391ad9962f9849a6cc2a693fe654b21dd4/docs/design/design.md), one order per partition.
- [Cassandra: Guarantees](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/doc/modules/cassandra/pages/architecture/guarantees.adoc), batches and lightweight transactions.
- [Bladerunner](https://www.eecg.utoronto.ca/~stumm/Papers/Barber-sosp-21.pdf), Facebook's own system for live updates, live video comments included; read here only as a search excerpt.
- *Designing Data-Intensive Applications*, chapter 8, on leases, process pauses and fencing.

<!-- loop state below: not part of the RFC -->

## Evidence

The network here blocks most hosts, so pages outside `raw.githubusercontent.com` are search excerpts at best. Probes and simulations ran on 12/31/26 on 4 cores at 2.3 GHz; they are throwaway scripts, not in the repository.

| Claim | Source | Label |
| --- | --- | --- |
| Loads: 20 million viewers, 200,000 broadcasts, 8 million viewers and 10,000 comments/s on one, 30,000/s on the others, 80,000/s for 30 s | NFR1, EC1 | assumed |
| 80 billion deliveries a second | 10,000/s × 8,000,000 | assumed |
| 7.9 µs of CPU a 200-byte TLS message, 344 µs a handshake | `design-doc/whatnot/design.md`, Evidence: a Go probe over loopback. A frame of three comments is about 900 bytes, so Task 4 measures again | observed there, assumed here |
| 63 cores to send the choice, 158 for phones' echoes, 0.26 a gateway with 600 and 0.4 with 400 | 8 million frames/s × 7.9 µs; 20 million / 2 s × 2 messages × 7.9 µs = 158; / 600; / 400. Receiving is taken to cost what sending does | assumed |
| 600 gateways | 20 million / 50,000 connections (from `design-doc/whatnot/rfc.md`) = 400, two zones of three must hold them, × 3 / 2 | assumed |
| Judging a comment takes 0.2 µs, 1.6% of a core at 80,000/s | Rust probe, three runs of 2.4 million comments: bar set, last post by author, request IDs, copy of 300 bytes, a heap by score; 0.19 to 0.21 µs. No parsing or network in it, which gateways' batches keep small (none yet, Task 1 measures) | observed (the probe), assumed (for production) |
| 3 million friend lookups a second cost 0.06 core | the same probe: 19 to 21 ns a lookup in a map of 8 million watchers; the 300 friends an author has are a guess | observed (the probe), assumed (the rate) |
| Friends must be found from the author's side | NFR2: 100,000 joins/s, each needing one friend list; LLD2: 40,000 a second, which is NFR1's 10,000 + 30,000 comments, one each. Only crowds need them, and an author's list is kept while they keep commenting, so new friendships count late, which `scoping-interview.md` 2.10 accepts | inferred |
| A burst takes no graph or classifier capacity from other broadcasts | both are asked at most NFR1's rate for the broadcast: 10,000/s for one with over 2 million viewers, 2,500 for another. EC1 lets friends' comments go; unsent text goes to the classifier when the rate falls, and a crash in between loses that backlog, so those comments go unchecked, against no requirement | inferred |
| While at most 30 arrive in any 10 s, everyone gets every comment, in order, within a round | the rule counts arrivals, which is what FR2 counts. Python simulation, 3,000 random quiet broadcasts, 461,973 comments: none left out, none out of order, longest wait 0.250 s | observed (the simulation) |
| In a crowd, 30 per 10 s, none older than 4 s | the same script at 2,000/s for 60 s: scores after 0.5, 1.5 s and never gave oldest picks of 3.92, 3.98 and 4.00 s, never over 30 in 10 s | observed (the simulation) |
| As a crowd thins, ten seconds can show 42 | up to 4 seconds of earlier arrivals at 3 a second, 12, plus 30 that FR2 says are all shown; the simulation at 3.3/s showed 38. FR2 asks for both rules, and the arrival count decides | inferred |
| A budget by arrival would choose by arrival | the first 30 of 10,000/s take 3 ms (`scoping.md`, C1), so a crowd is picked once a second | inferred |
| Quiet comments are on screens within 2 s of confirmation, a crowd's within 5 | quiet: confirmed and picked in one commit, so only delivery is left, about 0.3 s (none yet, Task 4 measures). Crowd: 4 s + a round of 0.1 to 0.4 s + 0.3 s = 4.7 s | assumed |
| 99% of comments confirmed within 500 ms, or 2 s in a burst | 250 ms of waiting + 100 ms (2,500 comments) = 350 ms; a burst's rounds follow each other at 400 ms, so at most 800 ms. The two round times are none yet: Task 1 measures them, Open Question 5 | assumed |
| One connection's insert can't be trusted with a burst | PostgreSQL 16 here, one connection, no replication: 20,000 rows of 250 bytes with a second unique index in 81 to 88 ms, 2,500 in 11 ms. CockroachDB replicates each across zones, so it is slower; its docs say to batch large inserts and to keep them out of explicit transactions, https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/performance-best-practices-overview.md, read 12/31/26 | observed (the probe, the docs), inferred (the conclusion) |
| Comments inserted before their round's commit are never seen or kept wrongly | pages and joins use only positions up to a committed `last_seq`; each insert reads `epoch`, so under serializable isolation none from an old owner commits after the claim; the new owner then deletes what is above `last_seq`, whose slots it can compute. The transaction rules: https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md, read 12/31/26 | inferred |
| Rising keys make one hot range that can't split by load; a hash in front spreads them | https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/hash-sharded-indexes.md, read 12/31/26 | observed |
| A page reads one slot | 1,000 is a multiple of 50, and pages start at multiples of 50 | inferred |
| 24 MB/s in a burst, 80 slots a second | 80,000 × 300 bytes; 80,000 / 1,000. The 300 bytes are a guess (`scoping.md`) | assumed |
| At NFR1's peak all day, comments fill 1 TB a day before replication | 40,000/s × 300 bytes × 86,400 s = 1.04 TB; the real daily average is none yet. If it is near that, ended broadcasts' slots should move to files | assumed |
| A resend is one comment, however late | the owner knows the last minute's IDs, and a post marked `resend` is looked up in the unique index; should an old copy still slip through, the index refuses the round and the owner repeats it without that post | inferred |
| A commit without an answer lands once | `version` is checked, one round is in flight, and only the owner writes it. Whatnot's model tested the same guard: `design-doc/whatnot/design.md`, Evidence | inferred |
| A store machine's loss stalls its ranges 2 to 7 s | `pkg/base/config.go`, leader lease table, 2.04 to 6.70 s, https://raw.githubusercontent.com/cockroachdb/cockroach/00273bd1ed9c4fbf59f1f6494a9b0d2158759959/pkg/base/config.go, read 12/31/26 | observed |
| A commit survives a zone | majority of replicas, https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/replication-layer.md, read 12/31/26, with one replica in each of three zones | observed (the rule), inferred |
| A machine's broadcasts are back in 7 s, a zone's in 16 | Appendix. 200,000 / 30 = 6,700 broadcasts a server, 230 for each survivor; a zone's 67,000, 3,350 each. Loading is none yet, Task 3 measures it | assumed |
| A store stall makes no live server look dead | the count of a still beat runs only through the watcher's own accepted beats: `design-doc/whatnot/design.md`, Evidence, a model of 20,000 stalls | observed there |
| A crash loses no quiet comment's turn | in quiet times the pick is in the comment's own commit; only a crowd's waiting comments live in memory alone, and `scoping-interview.md` 2.10 lets them lose their turn | inferred |
| No phone shows a removed comment 10 s after its confirmation | Proof: the owner queues a removal to its gateways before it confirms, connections keep order, so an answer to an echo sent at time t follows every removal confirmed before t. An owner answers only within 3 s of sending an accepted beat; a watcher marks it dead only after that beat was still for 3 s, so no other owner has confirmed anything yet. After a takeover, `version` finds the removals missed. Each age is counted from sending, on one clock. Python model, 5,000 random runs of cuts, crashes, pauses of up to 15 s and store stalls, 1,834 takeovers: 0 violations, screens hidden 1.1% of the time under those faults | observed (the model), inferred (the proof) |
| Each part of that chain is needed | the same model: servers answering without a recent beat, 7 runs of 5,000 broken; phones counting any answer as contact, 184; no catch-up by version, 1,456 | observed (the model) |
| Clocks need the same pace, not the same time | over 10 s, a drift of 1 in 1,000 is 10 ms (assumed) | assumed |
| A phone's proof is normally under 4 s old | 1 + 2 + 0.6 = 3.6 s, Appendix; round trips of 0.3 s are a guess | assumed |
| A store stall blanks screens after 8 s | servers answer for at least 2 s of it (a beat a second, 3 s of credit), proof was at most 3.6 s old then: 2 + 10 − 3.6 = 8.4 s | assumed |
| A removal leaves 99% of screens within 2 s | it is confirmed as it is sent, so only delivery is left, 0.3 s (none yet, Task 2 measures) | assumed |
| A page in flight can't bring a removed comment back | rows are marked before the removal is sent, so only a page read before that can hold one; page reads time out after 2 s, and the gateway keeps a minute of removals. Friends' comments pass the same check | inferred |
| A person's removal covers what was confirmed so far, and nothing slips past a bar | the loop fixes the last `seq` given when the removal arrives, after the bar if both were asked, marks that person's rows by the index once their round has committed, and only then confirms. At one comment every 2 s, three hours are 5,400 rows | inferred |
| Block lists of a lost zone's viewers need no graph | 20 million / 3 = 6.7 million; NFR4 leaves about 20 s, 333,000/s, against LLD2's 100,000 (`scoping.md`, C14). The sealed copy is at most 10 minutes old and the feed goes back 15; sealing hides from a phone who blocked it, and stops it editing the list | inferred (the rule), assumed (the feed, Open Question 3) |
| A new block counts within 6 s | LLD2's 5 s + under 1 s to the gateways (none yet) | assumed |
| Twelve page servers need at most 1,200 store reads a second for one hot page | one read in flight a page at each, 10 ms a read (none yet, Task 6 measures); at 600 gateways there would be nothing to share, 50,000 / 600 = 83 requests/s each | assumed |
| Reads can run at a priority the store delays first | quality of service `background`, https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/admission-control.md, read 12/31/26 | observed |
| A zone's phones come back within 30 s | 4 s of silence + up to 12 s + a dead address or two at 1 s each; 16,700 a gateway × 344 µs = 5.7 core-seconds. Broadcasts owned in the lost zone answer from 16 s | assumed |
| A cut-off gateway sheds its phones without a store stall doing the same | in a stall servers still answer, as not current; only a gateway that hears no answer at all from most servers closes its connections | inferred |
| Kafka keeps one order per partition and counts a message as committed once all in-sync replicas have it | https://raw.githubusercontent.com/apache/kafka/15f080391ad9962f9849a6cc2a693fe654b21dd4/docs/design/design.md, read 12/31/26; that one partition takes 24 MB/s is from memory | observed, assumed (the rate) |
| Cassandra's batches across partitions are not conditional | https://raw.githubusercontent.com/apache/cassandra/trunk/doc/modules/cassandra/pages/architecture/guarantees.adoc, read 12/31/26, promises eventual completion of batches and separate lightweight transactions; that a condition can't span partitions is from memory | observed, assumed (the limit) |
| Facebook's own system filters updates per application and user before pushing them, and names live video comments as its example | Bladerunner, SOSP 2021, a search summary of 12/31/26; the paper is blocked here. How it picks comments for a viewer: not read | assumed |
| One comment every 2 s is counted per broadcast | FR1 says "per person across their devices" and doesn't say across broadcasts; Open Question 4 | assumed |

## Revision log

- R0: first draft.

## Objection responses
