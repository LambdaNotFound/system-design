# RFC: Facebook Live Comments

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Live video viewers type comments that everyone watching sees within seconds. Nothing exists.

## Problem Statement

For 8 million viewers and 10,000 comments a second, sending everyone everything makes 80 billion deliveries a second, and a removed comment stays on cut-off screens. The forcing question is how to put a flood in one lasting order, choose a few, and take any back from every screen, whatever fails.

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
| EC1 | Comments on any one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's for that broadcast once the 30 seconds end, may be refused, at once, and losing a machine or a zone during the burst may hold up its shared comments and confirmations for up to 20 seconds, or 45 for a zone, as an exception to NFR4 and to those 2 seconds (assumed). |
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

Inputs are assumed.

- **One choice, sent.** 8 million messages/s × 7.9 µs ([Whatnot](../whatnot/rfc.md)) = 63 cores: gateways do it.
- **One order.** 80,000/s × 0.2 µs to judge (measured) = 2% of a core: one process suffices.
- **Store.** Small broadcasts commit each comment alone, five rows: 27,500/s × 5 + a flood's 90,000 × 2 = 317,500 rows/s ÷ 250 = 1,270 vCPUs. Pages: 50,000 × 3 key reads ÷ 625 = 240. Both × 1.5 for a lost zone: 72 machines of 32 vCPUs.
- **Friends.** By author, 10,000/s × 300 = 3 million lookups/s, 0.06 core (measured). By viewer, 100,000 joins/s exceed LLD2's 40,000 friend lists.
- **Gateways.** 20 million / 50,000 × 1.5 = 600.

## Proposed Solution

### Overview

This RFC defines live comments: one server per live broadcast, its owner, numbers comments, chooses the shared ones and records both before others see them; a phone that can't prove it knows recent removals hides everything. It assumes fast commits in a flood and rare 10 s losses of contact.

Owners decide, gateways deliver:

```mermaid
flowchart TB
  phones(["Phones"]):::external
  graph_(["Friend and block graph"]):::external
  classifier(["Classifier"]):::external
  outside(["Moderation, video"]):::external

  subgraph region [Region]
    gateways("Gateways ×600")
    owners("Comment servers ×30<br/>one owns each broadcast")
    pages("Page servers ×12")
    store[("CockroachDB, 72 machines<br/>comments, picks,<br/>owners, beats")]:::store
  end

  phones <==>|posts up, comments down| gateways
  phones <-.->|echo every 2 s| gateways
  gateways -->|pages, ended broadcasts| pages
  gateways <==>|posts up, rounds down| owners
  gateways <-.->|echo every second| owners
  graph_ -->|block lists| gateways
  graph_ -->|friends, new blocks| owners
  classifier <-->|scores for text| owners
  outside -->|removals, start, end| owners
  pages -->|reads, late removals| store
  owners ==>|rounds, beats| store

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** ours; **green:** store; **gray:** external.
- **Thick:** comments, choices, removals; **dashed:** echoes.

Deep dives: Broadcast Loop (order under floods and crashes) and Taking Back (NFR3 with machines cut off).

### API

Signed-in viewers hold one WebSocket, `GET /v1/broadcasts/{id}/live`, live or replay:

- `join`: sealed block list, last `version` seen. Answers the last 100 shared comments, removals since, `more_before` (FR3).
- `post`: `request_id`, `text` (LLD3), `resend`. Answers `CONFIRMED` with `seq`, the same for a repeated `request_id`, or `REFUSED`: `INVALID`, `TOO_SOON` (per broadcast), `BARRED`, `ENDED`, `BUSY`. A resend sent too fast, or any post past 30 in a minute, gets no answer, so phones repeat it (EC1).
- `page`: a number or a time (FR4). Page n: 50 positions from 50n, less removed and blocked.
- `remove`: a `seq`, or a person with `comments`, `bar` or both (FR5); repeatable; `FORBIDDEN`.
- Pushed: comments, removals, `some_left_out`, `barred`, last `ended`, after which phones stop checking (FR5).

Internal: `POST .../removals` (moderation, classifier), `GET .../removed` (moderation), `PUT /v1/broadcasts/{id}` (video: start, end, delete).

### Data model and storage

Access patterns: append a round; read 50 by position or time; remove one or a person's; find a resend or own removed ones.

```mermaid
erDiagram
    broadcasts ||--o{ comments : "numbered 1, 2, 3"
    broadcasts ||--o{ rounds : "one commit each"
    broadcasts ||--o{ bars : ""
    servers |o--o{ broadcasts : "owns"
    new_blocks
    broadcasts {
        uuid broadcast_id PK
        id broadcaster
        enum state "LIVE, ENDED"
        id owner FK "a server_id, indexed; none once ENDED"
        int epoch "raised by each new owner and at the end; stored apart from version and last_seq, so batches checking it don't wait for rounds"
        int version "the last round"
        int last_seq "no comment above it counts"
    }
    comments {
        int slot PK "hash of broadcast_id and seq / 1000: a flood spreads, a page reads one"
        uuid broadcast_id PK
        int seq PK "the one order"
        id author
        int piece "hash of broadcast_id and author, 1 to 256: 80,000 comments/s are 313 for each piece"
        uuid request_id "unique index: piece, broadcast_id, author, request_id, so one person's are together"
        string text "erased 90 days after removal, or with the video if not removed"
        time at
        time removed_at "also in that index"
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
        int copy PK "1, 2 or 3, each led from a zone of its own"
        id server_id PK "new at each start"
        string address
        int beat "raised every second"
        bool dead
    }
    new_blocks {
        time at PK "kept 15 minutes"
        id blocker PK
        id blocked PK
    }
```

A round commits whole, in two of three zones (LLD1, NFR4), so the store is CockroachDB, a SQL database split into ranges over machines, with slots and pieces pre-split: a flood starts spread.

### Gateways

Gateways keep each broadcast's last 100 shared comments and last minute of removals, so joins read no store (NFR2).

**Blocks.** Gateways filter by block lists and new blocks (FR2, Appendix). Phones keep their list, sealed, so a lost zone's viewers reload none (NFR4).

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Gateway
    participant F as Friend and block graph
    participant O as Owner
    Note over G: holds the last 15 minutes of blocks: new ones are pushed to it,<br/>and at its start it reads new_blocks
    P->>G: join: token, sealed block list, last version seen
    alt the broadcaster on their own broadcast, or moderation
        Note over G: needs no block list, sees everyone (FR2)
    else sealed list under 14 minutes old
        G->>G: open it, add the blocks since
    else none, or too old
        G->>F: block list, both directions
        F-->>G: list
        Note over F,G: no answer: only the viewer's own comments show,<br/>they can post, and the gateway keeps asking (EC3)
    end
    opt first viewer of this broadcast here
        G->>O: subscribe: the owner is found by hashing<br/>over live servers, and a wrong one redirects
        O-->>G: last 100 shared, the last minute's removals, then every round
        Note over G,O: ended: whoever is asked sends the rounds since the gateway's version, less<br/>what the rows show removed, then ended. Page servers answer joins from then on,<br/>and phones that joined since the gateway's last proof join again (FR5)
    end
    G->>O: this person watches here
    Note over G: in one step: put the phone on the broadcast's list and copy the last 100,<br/>so the next round follows with no gap and no repeat (FR3)
    G-->>P: last 100 by seq, minus blocked people's, more_before,<br/>removals since its version, a newly sealed list
    opt its version is over a minute old, and it has comments of its own
        Note over P,G: it hides them until a page server has read, by author, which were removed
    end
    G-->>P: live comments, added at the end, and a newly sealed list every 10 minutes
```

### Broadcast Loop

One loop per broadcast, over 30 comment servers:

```mermaid
flowchart TB
    I["Posts, scores, removals and End, stamped as they arrive"] --> A
    A{"Admit"}
    A -->|"request_id known: from the last minute's memory,<br/>or for a resend the index"| R["Its first confirmation"]
    A -->|"invalid, barred, ended,<br/>a new one under 2 s after its author's last new one, or past 80,000/s,<br/>any past NFR1's rate once 30 s at 80,000/s are spent, counted afresh by a new owner (EC1)<br/>End queues behind posts received (EC5)"| X["REFUSED"]
    A -->|"any post, past 30 in<br/>its author's last minute"| W["No answer: its phone<br/>sends it again"]
    A -->|yes| N["Number it: seq + 1, the one order (FR4)"]
    N --> Q{"At the next round, 250 ms after the last:<br/>did at most 30 arrive in the last 10 s?"}
    N -->|"a flood: once 1,000 wait"| B["Insert them ahead of the round, in batches of up to 1,000,<br/>cut every 50 ms or sooner, up to 256 at once,<br/>each only if epoch is mine;<br/>past my NFR1 rate, they rank below everyone's rounds"]
    B -->|landed| Q
    Q -->|yes| ALL["Pick every waiting comment, by seq"]
    Q -->|"no: a crowd"| P["Once a second pick up to 3, at most 30 in 10 s:<br/>the broadcaster's, however old<br/>then scored ones, best first, up to 4 s old, which leaves 1 of NFR2's 5<br/>then unscored ones, 3 to 4 s old (EC4)"]
    ALL --> C
    P --> C["Commit the round: comments, picks, bars, removals,<br/>if epoch is mine and version is my last.<br/>In a flood: raise last_seq over the batches landed,<br/>up to the first still missing.<br/>At End, the last round, sent after telling gateways I give<br/>the broadcast away: state ENDED, owner none, epoch + 1"]
    C --> S["Release confirmations, picks, removals"]
    S -->|"a crowd comment<br/>its first round didn't pick"| F["Send at once to the author's friends watching;<br/>it can still be picked, and nobody sees it twice"]
    S -.->|"only now the next round,<br/>at once while batches are out"| Q
```

EC1 holds while no batch exceeds 1.6 s (Appendix). The store serves rounds, beats and batches within NFR1's rate first, excess batches next, pages last, so a flood slows no other broadcast (NFR1, NFR5).

**Scores (LLD3) and friends.** Owners ask classifier and graph within NFR1's rate, so bursts delay no other broadcast's answers (LLD2).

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
    G->>O: post, at most 500/s a broadcast from each gateway, new ones first<br/>(past that, a new one gets BUSY, a resend no answer)
    O->>O: stamp, admit, number
    alt at most 30 arrived in the last 10 s
        O->>S: round: comments, all of them picked
        S-->>O: committed in two zones
        O-->>G: confirmed, and the picks
        G-->>A: CONFIRMED, seq
        G->>V: the comment, except across a block
        O->>X: text to check: the classifier may remove it
    else a crowd
        O->>S: round: comments, or in a flood the batches landed, and any picks due
        S-->>O: committed in two zones
        O-->>G: confirmed
        G-->>A: CONFIRMED, seq
        O->>X: text to score, and the author's friend list
        X-->>O: friends: those watching get it now
        O->>G: comment, for these people
        G->>V: friend's comment, at most 10 in 10 s (FR2)
        X-->>O: score
        O->>S: within 4 s, a round picks it, or it's left out
        S-->>O: committed
        O->>G: picks, some_left_out
        G->>V: picks, minus what friends already got
    end
    Note over A,O: no answer: the phone sends it again every 2 s, not shown as failed, with the same<br/>request_id, marked resend, as are posts typed while it was cut off
    Note over O,S: no answer: the owner repeats<br/>the same round, and version lands it once
```

**Takeover.** Each second a server raises three beats. It's marked dead once two stay still through 3 s of another's beats; both rows then refuse it.

```mermaid
sequenceDiagram
    participant G as Gateways
    participant A as Owner A
    participant S as Store
    participant B as New owner B
    A->>S: insert comments 901 to 1,900
    Note over A: dies, or is cut off, before the round commits
    B->>S: two of A's beats still through 3 s of mine: mark A dead, if both are unchanged
    B->>S: A's broadcasts that hash to me: owner = me, epoch + 1
    A->>S: late: another batch, or the round, old epoch
    S-->>A: refused
    B->>S: find the last comment landed above last_seq, 900:<br/>raise it to 1,900, so those are kept, and resends find them
    Note over B,S: numbers that never landed stay empty
    B->>S: load the last 100 picks, the last minute's removals,<br/>bars, arrivals of the last 10 s
    Note over B: a crowd's comments not yet picked lose their turn
    G->>B: subscribe, my last version, who watches here
    B-->>G: picks and removals of the rounds since
    G->>B: unanswered posts, resent by their phones every 2 s,<br/>as fast as the 500/s allows, and none is refused for it (EC1)
```

**Stuck loop.** When a loop leaves pings, queued like posts, unanswered for 3 s, the server tells gateways, then gives that broadcast away: back in 6 s (NFR1).

**Pros:** one commit settles order, choice and confirmation. **Cons:** small broadcasts' commits take 26 of 72 machines; as crowds thin, ten seconds can show 42; a changed phone can land 30 posts at once.

### Taking Back

**Recording.** The owner marks the rows, records the removal in a round, queues it to subscribed gateways, then confirms. A person's covers every `seq` so far, after any bar (FR5). Gateways forward it, and drop late comments it names.

**Proving.** On one ordered connection, an echo's answer follows every removal confirmed before the echo was sent:

```text
gateway: echoes every comment server each second.
         proven = when I sent the owner's last answered echo
server:  answers "current" only if two of its three beats were accepted,
         both sent under 3 s ago: nobody can have replaced it yet.
         For broadcasts subscribed to here, not given away or ending.
phone:   echoes every 2 s, and when told of a proof renewed after 4 s;
         the answer gives the gateway's proof's age and version.
         proven = when I sent my last answered echo - that age
         before drawing: if now - proven > 10 s, hide all (EC2)
```

Proof is normally under 4 s old: neither 6 s of silence nor a lost store machine blanks anyone.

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
    A-->>G1: current, until 3 s after its last accepted beats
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

**Pros:** holds through any cuts; removals wait for no gateway. **Cons:** 158 cores of echoes; blank lists after 10 s.

### Page servers

Twelve serve pages and, for ended broadcasts, joins, resends (EC5) and removals, marked on the rows pages read (FR5).

## Alternatives Considered

### Broadcast Loop

**Chosen:** One owner per broadcast, one selection for everyone.

- **Several writers per big broadcast, merged by time.** Pro: no single process to outgrow. Con: one dead writer stops the merged order (FR4).
- **Ranking for each viewer.** Pro: more personal. Con: 80 billion checks/s.

### Taking Back

**Chosen:** Phones hide unless echoes prove them current.

- **Push, with retries.** Pro: no echoes, no blanks. Con: cut-off phones keep showing removed comments (NFR3).
- **One beat a server.** Pro: fewer writes. Con: one lost store machine can blank every broadcast (NFR1).

### Store

**Chosen:** CockroachDB, one guarded commit a round.

- **Kafka, a replicated log, feeding page rows, marked before a removal is confirmed.** Pro: cheap appends, bulk row writes. Con: in a shared partition a flood's backlog delays neighbours' pages and removals (NFR1); apart, each round needs a fenced transaction, so small commits stay.
- **One commit for many small broadcasts.** Pro: fewer writes. Con: one stalled range holds up all (NFR1).

## Failure Modes and Observability

Five modes:

- **A comment server dies.** Its 6,700 broadcasts are back in 7 s, a zone's in 11 (NFR4), a flood's confirmations within about 17, or 40 for a zone (EC1, Appendix). Few screens blank.
- **A gateway or zone dies.** Phones move after 4 s of silence, spread over 2 s, or 12 for a zone, whose broadcasts blank for seconds (EC2).
- **A store machine dies.** Ranges it led stall up to 7 s, and a flood's picks about 12 (EC1, Appendix). If all stop, screens blank after 8 s.
- **Scores stop.** Unchecked comments fill the selection (EC4).
- **The graph stops.** No friends' comments, no new blocks (EC3).

Metrics that track:

- Age of comments shown and phones' proof; blank screens.
- Removal, batch and round times; loops given away; unscored picks; `BUSY`.

## Open Questions

1. **May unscored comments reach 8 million screens?** Current design: assumed. If not, only the broadcaster's show.
2. **Will viewers accept blank lists after 10 s offline?** Current design: assumed. If not, FR5 covers connected screens only.
3. **Does the graph report blocks within 5 s?** Current design: assumed. If slower, FR2's 10 s grow.
4. **How fast is the store?** Current design: assumed. 72 machines and the Appendix's times rest on unmeasured speeds. A store 12% slower than assumed breaks EC1. Remedies: smaller batches, more machines, then a looser NFR2.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Broadcast Loop | Rounds, batches, choosing; measures Question 4 (FR1, FR2, NFR2, EC1, EC4, EC5). | none |
| 2 | Taking Back | Removals, bars, echoes (FR5, NFR3, EC2). | Task 1 |
| 3 | Takeover | Beats, claims, stuck loops; measures recovery against 10 s, a flood's 20, and the store's rate, a zone down (NFR4, EC1). | Task 1 |
| 4 | Gateways | Joins, blocks (FR3, NFR1, EC3). | Task 1, **graph** (external, feed) |
| 5 | Friends and scores | Watchers, lists (FR2, EC1). | Task 4, **classifier** (external, scores) |
| 6 | Page servers | Pages beside a flood, ended broadcasts, erasing (FR4, FR5, NFR5). | Task 1 |

## Appendix

**Back after a loss (assumed).**

```text
machine: 4 s until two beats are seen still + 1 s for others to reread the
         servers + 2 s to claim and load = 7 s; screens 0.6 s later
zone:    7 s for the store's leaders to move
         + 2 s to claim and load + 2 s more loading = 11 s
phones:  6.7 million / 400 gateways = 16,700 x 344 us a handshake = 5.7
         core-seconds, over 12 s
```

**Age of a phone's proof.** 1 s between gateway echoes + 2 s between phone echoes + two round trips, 0.6 s = 3.6 s.

**New blocks.** Three comment servers, one a zone, read the graph's feed, push every block to all gateways and save it, so losing one delays nothing.

**Simulated.**

- Confirming, 99th percentile, rounds landing in 100 ms (assumed): 0.46 s at 10,000/s, batches in 100 ms; 1.1 s at 80,000/s, batches in 400; 1.9 if half take 1.6 s.
- Flood catch-up: others' commits take up to 0.25 s, 2.8 if ranked equal. A store machine lost: picks back by 12.1 s, confirmations 13.6; its comment server: 16.6; a zone, leaving 384,000 rows/s: both 39.8.
- Choosing: 3,000 quiet runs showed every comment, in order; at 2,000/s, 30 per 10 s, none over 4.0 s old.
- Taking back: 20,000 runs of cuts, crashes, pauses and stalls showed no removed comment past 10 s; trusting one beat of three, 20 did.
- Stuck loops: 5,807 given away amid such faults, none did; without telling gateways first, 51 of 2,905.

**Pages:** all waiting for one share one read, begun after they asked (NFR3).

**Also rejected:** Cassandra, a hash-spread database: cheaper writes, but no conditional commit spans partitions, so replaced owners' late writes can land (NFR4).

## References

- [Whatnot](../whatnot/rfc.md), whose version guard and beats this RFC reuses, and whose cost per message it borrows.
- [How we stress test and benchmark CockroachDB](https://www.cockroachlabs.com/blog/how-we-stress-test-and-benchmark-cockroachdb-for-global-scale/), 250 row writes or 625 reads a second a vCPU, as read for [News Feed](../news-feed/rfc-draft.md).
- [CockroachDB: Replication Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/replication-layer.md), why no single range holds every machine's lease.
- [CockroachDB: Replication Controls](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/configure-replication-zones.md), choosing the zone a table is led from.
- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md), transactions across ranges, and reads that see every earlier commit.
- [CockroachDB: Hash-sharded Indexes](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/hash-sharded-indexes.md), why rising keys make one hot range.
- [CockroachDB: Performance Best Practices](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/performance-best-practices-overview.md), on splitting large inserts into batches, and on which columns contend.
- [CockroachDB: Admission Control](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/admission-control.md), the three priorities a session's work can have.
- [CockroachDB: `config.go`](https://github.com/cockroachdb/cockroach/blob/00273bd1ed9c4fbf59f1f6494a9b0d2158759959/pkg/base/config.go#L182-L190), the 2 to 7 seconds a range's leader takes to move.
- [Kafka: Design](https://github.com/apache/kafka/blob/15f080391ad9962f9849a6cc2a693fe654b21dd4/docs/design/design.md), one order per partition.
- [Kafka: `KafkaProducer.java`](https://github.com/apache/kafka/blob/15f080391ad9962f9849a6cc2a693fe654b21dd4/clients/src/main/java/org/apache/kafka/clients/producer/KafkaProducer.java), how a replaced producer is fenced.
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
| 7.9 µs of CPU a 200-byte TLS message, 344 µs a handshake | `design_docs/whatnot/rfc-draft.md`, Evidence: a Go probe over loopback. A frame of three comments is about 900 bytes, so Task 4 measures again | observed there, assumed here |
| 63 cores to send the choice, 158 for phones' echoes, 0.26 a gateway with 600 and 0.4 with 400 | 8 million frames/s × 7.9 µs; 20 million / 2 s × 2 messages × 7.9 µs = 158; / 600; / 400. Receiving is taken to cost what sending does | assumed |
| 600 gateways | 20 million / 50,000 connections (from `design_docs/whatnot/rfc.md`) = 400, two zones of three must hold them, × 3 / 2 | assumed |
| Judging a comment takes 0.2 µs, 1.6% of a core at 80,000/s | Rust probe, three runs of 2.4 million comments: bar set, last post by author, request IDs, copy of 300 bytes, a heap by score; 0.19 to 0.21 µs. No parsing or network in it, which gateways' batches keep small (none yet, Task 1 measures) | observed (the probe), assumed (for production) |
| 3 million friend lookups a second cost 0.06 core | the same probe: 19 to 21 ns a lookup in a map of 8 million watchers; the 300 friends an author has are a guess | observed (the probe), assumed (the rate) |
| Friends must be found from the author's side | NFR2: 100,000 joins/s, each needing one friend list; LLD2: 40,000 a second, which is NFR1's 10,000 + 30,000 comments, one each. Only crowds need them, and an author's list is kept while they keep commenting, so new friendships count late, which `scoping-interview.md` 2.10 accepts | inferred |
| A burst takes no graph or classifier capacity from other broadcasts | both are asked at most NFR1's rate for the broadcast: 10,000/s for one with over 2 million viewers, 2,500 for another. EC1 lets friends' comments go; unsent text goes to the classifier when the rate falls, and a crash in between loses that backlog, so those comments go unchecked, against no requirement | inferred |
| While at most 30 arrive in any 10 s, everyone gets every comment, in order, within a round | the rule counts arrivals, which is what FR2 counts. Python simulation, 3,000 random quiet broadcasts, 461,973 comments: none left out, none out of order, longest wait 0.250 s | observed (the simulation) |
| In a crowd, 30 per 10 s, none older than 4 s | the same script at 2,000/s for 60 s: scores after 0.5, 1.5 s and never gave oldest picks of 3.92, 3.98 and 4.00 s, never over 30 in 10 s | observed (the simulation) |
| As a crowd thins, ten seconds can show 42 | up to 4 seconds of earlier arrivals at 3 a second, 12, plus 30 that FR2 says are all shown; the simulation at 3.3/s showed 38. FR2 asks for both rules, and the arrival count decides; accepted at checkpoint 1, `decisions.md` D1 (a) | inferred |
| A budget by arrival would choose by arrival | the first 30 of 10,000/s take 3 ms (`scoping-record.md`, C1), so a crowd is picked once a second | inferred |
| Quiet comments are on screens within 2 s of confirmation, a crowd's within 5 | quiet: confirmed and picked in one commit, so only delivery is left, about 0.3 s (none yet, Task 4 measures). Crowd: 4 s + the round before and its own, 0.2 s, + 0.3 s = 4.5 s | assumed |
| 99% of comments are confirmed within 500 ms | up to 4,000/s: 250 ms of waiting + a round of 100 ms = 350 ms. At 10,000/s, batches: up to 50 ms to fill + 100 to land + up to 100 for the round in hand + 100 for its own = 350 ms; Python simulation with the tails added (batches 100 ms, 200 at the 99th percentile; rounds the same): 0.46 s at the 99th percentile. The times are none yet: Task 1 measures them at 10,000/s. If they miss, batches are cut sooner first, and then the staff engineer would rather loosen NFR2 to 1 s for the biggest broadcast than add a mechanism (`decisions.md` D3), Open Question 4 | assumed |
| 99% are confirmed within 2 s in a burst | the same simulation, 80,000/s for 30 s, batches of 400 ms (800 at the 99th percentile), rounds of 100 (200): 0.76 s at the median, 1.07 at the 99th percentile, 123 batches out at most. Batches count in order, so one slow batch holds back those after it: with half of all batches at the worst time, 1.6 s gives 1.90 at the 99th percentile and 1.7 gives 2.00. A long tail breaks it too: 400 ms at the median with 1.4 s at the 99th percentile gives 2.44. Batches of 1,000 at 400 ms are the old draft's assumption for 20,000 comments, now for a twentieth of them | observed (the simulation), assumed (its inputs) |
| Confirming isn't capped at one commit's size any more | one round at a time took 20,000 comments per 400 ms = 50,000/s against 80,000 (R1-1). Up to 256 batches of 1,000 past `last_seq`, each 400 ms: 640,000/s, so the store's own rate is the limit. After a zone's loss up to 960,000 comments wait, for 48 machines that take 384,000 rows/s, 157,500 of them other broadcasts': the row on confirmations after a loss | inferred, assumed (the 400 ms) |
| When batches start and stop | once 1,000 comments wait they go as a batch, cut at each slot's end, at 1,000, or after 50 ms; from then every comment goes in a batch, and rounds follow one another, until a round finds no batch out. A quiet broadcast, and any under 4,000/s, never leaves the one-commit path | inferred |
| One connection's insert can't be trusted with a burst | PostgreSQL 16 here, one connection, no replication: 20,000 rows of 250 bytes with a second unique index in 81 to 88 ms, 2,500 in 11 ms. CockroachDB replicates each across zones, so it is slower; its docs say to batch large inserts and to keep them out of explicit transactions, https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/performance-best-practices-overview.md, read 12/31/26 | observed (the probe, the docs), inferred (the conclusion) |
| Comments inserted before their round's commit are never seen early, lost or counted twice | pages and joins use only positions up to a committed `last_seq`, and confirmations wait for it. Each batch reads `epoch` under serializable isolation, so none from an old owner commits after the claim. The new owner then reads the at most 256 slots past `last_seq` and raises it to the last comment that landed: those had been admitted, a resend finds them through the index as confirmed, and nothing needs deleting (256,000 comments would be 512,000 row deletes, over the 2 s the claim has). Numbers whose batch never landed stay empty, as a removed comment's do. A batch without an answer is sent again; if its rows are there under the same numbers, it had landed. The transaction rules: https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md, read 12/31/26 | inferred |
| Batches that read `epoch` don't wait for rounds that write `version` and `last_seq` | conflicts are per column family of a row, and separate families operate without conflict: https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/performance-best-practices-overview.md (Transaction contention) and https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/_includes/v26.3/performance/reduce-contention.md, both read 12/31/26. In one family, each of 80 batches a second would meet a round's write in progress, wait, and fail its read refresh | observed (the docs), inferred |
| A flood's index entries are spread from its first second, and one person's stay together | `piece` is computed from `broadcast_id` and author, so a resend and a person's removal each know the one piece to read, and uniqueness still holds because the key fixes the piece. An author posts at most every 2 s, so pieces fill evenly: 80,000 / 256 = 313 rows/s each. A random placement of 256 pieces on 72 machines, 300 draws: the busiest machine leads 2,800 rows/s at the median and 3,750 at the 99th percentile, against 32 × 250 = 8,000; with 64 pieces it would be 7,500. The pieces are cut when the table is made, so load splitting, which has no time bound, isn't needed; comments' slots, hashed over a table cut the same way, likewise. More pieces would cost each batch more ranges, which is why not 1,024. A real flood on a new broadcast: none yet, Task 1 measures it | inferred, observed (the draws) |
| Rising keys make one hot range that can't split by load; a hash in front spreads them | https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/hash-sharded-indexes.md, read 12/31/26 | observed |
| A page reads one slot | 1,000 is a multiple of 50, and pages start at multiples of 50 | inferred |
| 24 MB/s in a burst, 80 slots a second | 80,000 × 300 bytes; 80,000 / 1,000. The 300 bytes are a guess (`scoping-record.md`) | assumed |
| Nearly every comment on a small broadcast is a commit of its own | 30,000/s / 199,999 broadcasts = 0.15/s each, one every 6.7 s against a round of 250 ms | inferred |
| The store takes 317,500 row writes a second at worst, 170,000 at NFR1's peak | five a quiet commit: comment and its unique index, round and its time index, broadcast (its `epoch` is only read); two a comment in a flood, whose rounds add a few dozen a second. Worst (`scoping-record.md`, C26): 80,000/s on a smaller broadcast + 10,000 on the biggest = 90,000 × 2 = 180,000, and 27,500 others × 5 = 137,500. NFR1: 10,000 × 2 + 30,000 × 5 = 170,000 | assumed |
| Paging takes 240 vCPUs | NFR5: 50,000 pages/s × 50 comments = 2.5 million comments/s, × 300 bytes = 750 MB/s, 10 MB/s a machine and 62 a page server. A page is one lookup of the position or time and one scan of 50 neighbours in one slot. The vendor bills a scan of 15 KB in one request at 0.5 + 0.125 + 0.23 = 0.86 units against 0.63 for one row, https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/cockroachcloud/resource-usage.md, read 12/31/26, processor time for 50 rows apart; so three key reads a page is a guess on the high side of two: 150,000/s / 625 a vCPU (`design_docs/news-feed/rfc-draft.md`, Evidence, its rate for 99% reads) = 240. No sharing between viewers is counted. If each of the 50 rows cost a key read, it would be 4,000 vCPUs, so Task 6 measures a page beside a flood | assumed |
| 72 store machines of 32 vCPUs | 317,500 / 250 = 1,270 vCPUs, + 240 for pages = 1,510, × 1.5 = 2,265, / 32 = 70.8, rounded up to three equal zones. Of 2,304 vCPUs: NFR1's peak with pages 680 + 240 = 920, 40% busy, 60% with a zone lost; a flood 66%, and 98% with a zone lost too. The store's write rate is 72 × 32 × 250 = 576,000 rows/s, and 48 × 32 × 250 = 384,000 with a zone lost; every row here uses these two, though two copies may cost less to write than three (not measured), which is why an earlier draft took 576,000 for both. A flood then clears its backlog slowly, as EC1 allows (`decisions.md` D6): holding a zone to 30 s would take about 108 machines. 250 writes/s a vCPU is from the vendor's write-only test, read in `design_docs/news-feed/rfc-draft.md`, Evidence, not here; an index entry is counted as a row, and a commit over several ranges may cost more: none yet, Task 1 measures it on small broadcasts as well as a flood | assumed |
| Small broadcasts' commits take 26 of the 72 machines | 27,500 × 5 = 137,500 rows/s, / 250 = 550 vCPUs, × 1.5 / 32 = 25.8; 27,500 commits a second are about 380 a machine and 920 a comment server | assumed |
| At NFR1's peak all day, comments fill 1 TB a day before replication | 40,000/s × 300 bytes × 86,400 s = 1.04 TB; the real daily average is none yet. If it is near that, ended broadcasts' slots should move to files | assumed |
| A resend is one comment, however late | the owner knows the last minute's IDs, and a post marked `resend` is looked up in the unique index; should an old copy still slip through, the index refuses its round or batch, and the owner repeats it without that post, whose number stays empty if later ones are already out | inferred |
| A commit without an answer lands once | `version` is checked, one round is in flight, and only the owner writes it. Whatnot's model tested the same guard: `design_docs/whatnot/rfc-draft.md`, Evidence | inferred |
| A store machine's loss stalls its ranges 2 to 7 s | `pkg/base/config.go`, leader lease table, 2.04 to 6.70 s, https://raw.githubusercontent.com/cockroachdb/cockroach/00273bd1ed9c4fbf59f1f6494a9b0d2158759959/pkg/base/config.go, read 12/31/26 | observed |
| A commit survives a zone | majority of replicas, https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/replication-layer.md, read 12/31/26, with one replica in each of three zones | observed (the rule), inferred |
| A machine's broadcasts are back in 7 s, a zone's in 11, and screens follow 0.6 s later | Appendix. 200,000 / 30 = 6,700 broadcasts a server, 230 for each survivor; a zone's 67,000, 3,350 each. In a zone's loss the watchers count on the two beats still led elsewhere, so only the claim waits for the store's leaders. Loading, with the up to 256 slots of a flood, is none yet: Task 3 reports the whole recovery, screens included, against NFR4's 10 s (`decisions.md` D2), or EC1's 20 for a flood's comments and 45 with a zone gone (D6). Without the phones' extra echo, 7 + 3.6 = 10.6 s would break NFR4's 10; Python model of the crash, 2,000 runs, two phones each: the extra echo cuts the runs that hide a screen from 182 to 2, the last back at 9.6 s, though there a gateway learns of the new owner only after the claim | assumed (the times), observed (the model) |
| A store stall makes no live server look dead | the count of a still beat runs only through the watcher's own accepted beats in the same row group: `design_docs/whatnot/rfc-draft.md`, Evidence, a model of 20,000 stalls with one group. A stalled group stops both, and marking needs two groups that move for the watcher and not for the server | observed there, inferred here |
| A crash loses no quiet comment's turn | in quiet times the pick is in the comment's own commit; only a crowd's waiting comments live in memory alone, and `scoping-interview.md` 2.10 lets them lose their turn | inferred |
| No phone shows a removed comment 10 s after its confirmation | Proof: the owner queues a removal to its gateways before it confirms, connections keep order, so an answer to an echo sent at time t follows every removal confirmed before t. An owner answers only while two of its beats, sent within 3 s, were accepted. A watcher marks two rows in one transaction, each still for 3 s, and both then refuse beats: any two of three rows share one with those two, whose last accepted beat was sent over 3 s before the mark, so the old owner has stopped answering before another can confirm anything. After a takeover, `version` finds the removals missed. Each age is counted from sending, on one clock. Python model with three beat rows, 20,000 random runs of cuts, crashes, pauses of up to 15 s and stalls of each row group and of the store: 0 violations; in the first 3,000 runs, 792 takeovers, and screens hidden 2.2% of the time under those faults | observed (the model), inferred (the proof) |
| Each part of that chain is needed | the same model: servers trusting one beat of three, 20 runs of 17,000 broken; servers answering without recent beats, 4 of 3,000; phones counting any answer as contact, 257 of 3,000; no catch-up by version, 372 of 3,000 | observed (the model) |
| One lost store machine blanks no screen | the three beat rows are led from different zones, so one machine leads at most one; two of three replicas remain for the others, and each beat goes over its own connection through a machine of its zone. The rows' leaders can be placed by zone (`lease_preferences`): https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/configure-replication-zones.md, and leases no longer hang on one liveness range since v25.2: .../architecture/replication-layer.md, Leader leases, both read 12/31/26. Same Python model without slow messages, 2,000 runs of one lost machine, with and without the broadcast's own rows on it: 0 runs hid a screen. On CockroachDB itself, none yet: Task 3 kills each store machine in turn. While the lost machine's old leader place is empty, two rows can be led by one machine; that needs a second loss to matter | observed (the docs, the model), inferred |
| With one beat a server, one lost store machine could blank every broadcast | the worst case summed: 6.7 s of stall + 0.1 for a new beat + 1 to the gateway's echo + 2 to the phone's + 0.6 of round trips = 10.4 s, against blanking at 8.4 s (the store stall row). It takes the worst alignment of the three timers: 0 of 2,000 modelled runs with two phones reached it, 13 of 500 when 2% of messages are up to 3 s late; with millions of phones some always would | inferred |
| An owner whose rows wait for a new leader can go on proving | its beats still land, so nobody has claimed its broadcasts, and a removal it can't commit is not confirmed, so nothing is missing from any screen. End's round is the exception: see the row on joins around the end | inferred |
| Clocks need the same pace, not the same time | over 10 s, a drift of 1 in 1,000 is 10 ms (assumed) | assumed |
| A phone's proof is normally under 4 s old | 1 + 2 + 0.6 = 3.6 s, Appendix; round trips of 0.3 s are a guess | assumed |
| A stall of the whole store blanks screens after 8 s | servers answer for at least 2 s of it (a beat a second, 3 s of credit), proof was at most 3.6 s old then: 2 + 10 − 3.6 = 8.4 s. The same model with everything stalled for 12 s hid the first screen at 10.5 s | assumed |
| A removal leaves 99% of screens within 2 s | it is confirmed as it is sent, so only delivery is left, 0.3 s (none yet, Task 2 measures) | assumed |
| A page in flight can't bring a removed comment back | rows are marked before the removal is sent, so only a page read before that can hold one; page reads time out after 2 s, and the gateway keeps a minute of removals. Friends' comments pass the same check | inferred |
| A person's removal covers what was confirmed so far, and nothing slips past a bar | the loop fixes the last `seq` given when the removal arrives, after the bar if both were asked, marks that person's rows by the index once a round has covered that `seq`, and only then confirms. Comments a new owner keeps were numbered before any bar the old one had confirmed, or are covered by none. At one comment every 2 s, three hours are 5,400 rows | inferred |
| Joins of a lost zone's viewers read no store, though each asks what was removed | the phone sends the `version` of the last round its gateway had when it last answered; connections keep order, so the phone knows every removal up to it. Any gateway holds the last minute's removals by version, or gets them from the owner when it subscribes, and an owner that has just taken over loads them. A lost zone's phones are back within 30 s, inside the minute. A phone away longer has hidden everything by EC2, so its own comments stay hidden until a page server has read its entries in one piece of the index, which carry `removed_at`; a phone with none of its own asks nothing. At most every join asks, NFR2's 100,000/s = 160 vCPUs at 625, at the pages' low priority: 1,670 of 2,304 in a flood, 680 + 240 + 160 = 1,080 of 1,536 with a zone lost, and 1,670 of 1,536 in both at once, when pages and these reads wait and nothing live does (NFR5) | inferred, assumed (the rate) |
| A stuck loop is noticed and moved in 6 s, and no removed comment comes back through it | a ping a second through the loop's own queue, 3 s without an answer, 2 s to claim and load. A loop waiting for the store still answers, since it goes on taking posts while a round is out. Proof: the server puts the notice on every connection subscribed to the broadcast before it writes the new owner, so each answer it had given for the broadcast is to an echo sent before the hand-over, and the new owner confirms removals only after it; what the stuck loop still tries to commit fails on `epoch`, and what it had committed the new owner finds by `version`. The same Python model with a loop stuck at 20 s: alone, 2,000 runs, 0 hid a screen; among random cuts, crashes, pauses and stalls, 6,000 runs, 5,807 hand-overs, 0 broken; without the notice, 51 of 3,000 runs broken (2,905 hand-overs) | observed (the model), inferred (the proof) |
| Moving loops can't run away | a broadcast that stops each loop it gets would travel, so after three moves in a minute it stays stopped and an operator is called: one broadcast down, no other. When over 1% of a server's loops are silent the server is at fault, so it exits and is taken over like a dead one, 7 s. The 1% and the three are guesses | assumed |
| Block lists of a lost zone's viewers need no graph | 20 million / 3 = 6.7 million; NFR4 leaves about 20 s, 333,000/s, against LLD2's 100,000 (`scoping-record.md`, C14). The sealed copy is at most 10 minutes old while the phone is connected, resealed from the gateway's memory, not from the graph; gateways take one under 14 minutes, a minute less than they hold, for clocks and late rows. Sealing hides from a phone who blocked it, and stops it editing the list. An unblock counts from the next list the graph gives | inferred |
| Our own copy of new blocks asks nothing more of the graph (LLD2) | three servers in three zones each read the feed as it comes, and saving a block twice changes nothing, so no block has to be offered again when one server or zone is lost. A new gateway listens for 10 s, then reads the table, then takes phones. A stall of the table's range delays only the saving, not the push. How many blocks come is a guess: at 1,000/s, 15 minutes are 900,000, about 22 MB of IDs and times in each gateway | inferred, assumed (the rate) |
| A new block counts within 6 s, a lost server or zone included | LLD2's 5 s + under 1 s for the push (none yet, Task 4 measures); the other two readers push the same block | assumed |
| Twelve page servers need at most 1,200 store reads a second for one hot page | one read in flight a page at each, 10 ms a read (none yet, Task 6 measures); at 600 gateways there would be nothing to share, 50,000 / 600 = 83 requests/s each. The sizing doesn't count on it: 50,000 different pages a second are 4,200 a page server, 6,300 with a zone lost | assumed |
| The store can serve rounds, beats and batches within NFR1's rate first, excess batches next, pages last | a session's or a transaction's quality of service is `critical`, `regular` or `background`, and each machine serves higher ones first, for CPU and for disk writes, within one the earliest transaction first: https://raw.githubusercontent.com/cockroachdb/docs/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/admission-control.md, read 12/31/26. Its known limitation, .../_includes/v26.3/known-limitations/admission-control-limitations.md, read 12/31/26: the first class can take everything. Here it can't: only what a broadcast sends within its NFR1 rate goes there, catch-ups included, so NFR1's 170,000 rows/s and beats' 90 bound it, of 576,000, and of 384,000 with a zone lost. The owner counts what it sends in batches against the rate it already admits by, 10,000/s with over 2 million viewers and 2,500 otherwise, with a second's worth saved up and a fifth to spare, so chance peaks don't rank a broadcast below (both guesses; the fifth makes the bound 204,000). Claims and removals go with rounds | observed (the docs), inferred |
| A flood's catch-up slows no other broadcast, the biggest included, with a zone gone too (R2-2, R3-1) | 80,000/s × 7 s = 560,000 comments wait; 256 batches of 1,000 landing in 400 ms would be 1.28 million rows/s against 72 × 32 × 250 = 576,000. Python queue model of 72 machines at that rate, three copies of each row, 27,500 other commits/s of five rows, the biggest broadcast's 10,000/s in batches, the flood going on. All ranked alike, 6.7 s of stall, three seeds: others' commits take 1.42 to 1.60 s at the 99th percentile. All batches below rounds, five seeds: others' rounds 0.06 s, the model's bare commit, but the biggest's batches up to 2.8 s, for about 4 s, when the flood's own server dies and 560,000 posts come back at up to 300,000/s (600 gateways × 500), each with one index read, and up to 2.1 s, for about 5, when a store machine is lost: R3-1 confirmed. As designed now, the same two cases and seeds: the biggest's batches take at most 0.17 s and others' rounds at most 0.20 at the 99th percentile; after a lost store machine, which stops the biggest's batches too, its own 67,000 waiting comments land within 0.65 s. With a zone gone, 48 machines at 384,000 rows/s, two seeds: the biggest's batches at most 0.25 s, others' rounds 0.19 at the 99th percentile, and 0.26 in the first half second. No work outside the queues is modelled, and on CockroachDB itself none yet: Task 1 measures other broadcasts' rounds and the biggest's batches during a catch-up | observed (the model), assumed (its inputs) |
| A flood's picks are back about 12 s after a store machine's loss, inside EC1's 20 (R3-3) | the model of the next row, at the longest stall, 6.7 s, five seeds, on the 71 machines left: a comment under 4 s old, which a round may still pick, has landed, + 0.1 for the round + 0.3 to deliver = 11.2 to 11.7 s after the loss; 11.6 to 12.1 if a score takes 0.5 s after the comment lands (a guess). Round 3's figure, 10.3 to 10.8, spread the lost machine's work perfectly. The broadcaster's have no age limit, and the first confirmations and friends' comments are back earlier. Capping the catch-up at 100,000 comments/s instead, the most that leaves room for NFR1 with a zone lost, takes 13 s after the stall, 19.7 in all, which leaves nothing of EC1's 20. Task 3 measures it: a store machine lost in a flood | observed (the model), assumed (its inputs) |
| In a flood, any machine's loss holds up confirmations for at most 16.6 s and a zone's for at most 39.6, inside EC1's 20 and 45 (R4-1, R4-2) | Python model of 12/31/26, five seeds a case: phones, gateways, owner, batches and store queues in one, 80,000 comments/s for 30 s from random people among 2 million, a loss 1 s in, since the store then has the longest to catch up against the full rate, everything unanswered at the loss sent again, NFR1's other load beside it. Counted from the loss to the confirmation of the last comment that took over 2 s. **The flood's comment server**, back in 7 s, all zones up, 576,000 rows/s: 16.0 to 16.6, and posts typed from 13.5 to 14.5 s on meet the 2 s; the last draft's 14.6 let posts return at the full 300,000/s from the first moment, where phones really come back over 2 s and some are turned away more than once. **A store machine:** 12.5 to 13.6. **A zone with that server**, back in 11 s, 48 store machines at 384,000 rows/s, 400 gateways, a third of the phones reconnecting over 12 s: 38.2 to 39.6; at 576,000, the last draft's slip, 25.1. **A zone without it:** 31.5 to 34.0. The longest wait of one comment is 17.4 s for a machine, 40.5 for a zone. Picks: within 1 s of a new comment server when a machine is lost, since returning posts are stamped again; with a zone gone they stop again, because landing falls more than 4 s behind stamping, and are back for good at 38.5 to 39.8, or 26.2 to 34.3 when the comment server lives. With 200,000 or 8 million people instead of 2: 16.0 and 16.3 for a machine, 37.8 and 37.6 for a zone. The margins in store speed: a machine's 20 s holds down to about 500,000 rows/s, a zone's 45 to about 340,000, 220 a vCPU: at 338,000, 12% slower, two seeds give 45.1 for confirmations and 45.4 for picks, past EC1's 45, while a machine's loss at 507,000, also 12%, stays at 18.1 to 18.5. Nobody has measured either, so Task 3 loses a comment server in a flood and measures the store's rate with a zone gone | observed (the model), assumed (its inputs) |
| No post within EC1's load is refused or shown as failed because a server died (R4-2) | A gateway passes on 500 posts/s a broadcast, new ones first. New ones within EC1's load are 80,000 / 600 = 133/s a gateway, 200 with a zone lost, so none meets `BUSY` unless a gateway has 2.5 times its share of the authors (viewers spread evenly: assumed; in the model's five-seed runs, none did). Returning posts, 640,000 / 600 = 1,070 a gateway or 960,000 / 400 = 2,400, take the 300 to 370/s left, and those past it get no answer, so their phones send them again, as they already did. The owner doesn't refuse them either: what returns was posted within the 30 s at 80,000/s, and a new owner counts that allowance from zero; only new posts are held to 80,000/s by the second, with a fifth to spare (a guess) so chance peaks pass. Two posts typed 2 s apart come back in the same second, so `TOO_SOON` looks only at new posts, and every admitted post, new or resent, counts toward 30 in the author's last minute, FR1's rate on average; past that a post gets no answer, never `TOO_SOON` (R5-1). In the model, whose owner already counts both kinds, 0 were held by it, even with 200,000 people posting every 2.5 s. Replaying the rule for one person (Python, 12/31/26): posting every 2.5 s through an 11 s outage, none waits; every 2.2 s, about 3 posts wait, at most 6 s; at FR1's limit without a pause, 17 wait, at most 10 s; none is refused | inferred, observed (the model) |
| The resend rule can't be used to flood (R4-2) | A changed phone that marks every post `resend` gains silence in place of `BUSY`, ranks below new posts at its gateway, and can send 30 at once but no more than FR1's rate over a minute, since new posts share the count (R5-1: replayed with every post it can send of both kinds, one owner admits at most 30 in any 60 s, against 58 while only resends were held to it); its index reads and rows rank below other broadcasts' work past the NFR1 rate. The gateway's 500/s covers new and resent together, so an owner still gets at most 300,000/s. Repeating every 2 s costs a gateway little: at worst 500/s of admitted new posts for 11 s, 5,500 waiting, 2,750 messages/s, 0.02 core. Only in a load past EC1's can new posts fill the 500 and make resends wait until it eases | inferred, observed (the replay) |
| An ended broadcast has no owner, and needs none (R2-1) | The End round goes once the posts and removals received before End are committed and every batch is answered; it sets `ENDED`, clears `owner` and raises `epoch`, so nothing the old owner still sends can land, and a takeover, which reads by `owner`, never meets it. Before it sends that round, the owner tells its gateways that it gives the broadcast away, as it does for a stuck loop, so no answer after that proves anything for it (R3-2). If the round's answer is lost, the row says whether it landed; if the owner dies first, the broadcast is still live, is taken over, and the video service repeats its End. From then on pushes stop by FR5, so only the rows matter: a page server marks `removed_at` in one transaction that also checks that the state is `ENDED` and who asks, at the rounds' priority, and only then confirms; a person's comments are found in their one piece of the index, up to the final `last_seq`. Reads begun later miss them (NFR3). Sent to the wrong side of End, a removal is refused and the gateway sends it to the other; the state changes once, so it can't circle. A bar is written with it and told in that person's next join, though nobody can post. A resend is looked up in the index: found, confirmed; not found, `ENDED` (EC5) | inferred |
| No removal is lost at the moment of the end | `ended` follows every removal on each ordered connection, to gateways and to phones, and a phone that hasn't received it goes on checking, so it hides after 10 s (EC2). A gateway that missed it asks as after a takeover: any comment server reads the row, sends the rounds since the gateway's version, without comments the rows show removed, then `ended`. The gateway then drops its last 100, so no later join is answered from memory | inferred |
| A join answered from memory around the end keeps no removed comment (R3-2) | until `ended` arrives, a gateway can answer a join from memory after a page server has confirmed a removal the gateway never hears of. So on `ended`, phones that joined since the gateway's last proof join again, through a page server, and are told `ended` only with that answer; until then they go on checking, so they hide by 10 s like any other. Proof: such a removal is confirmed after End's commit; the gateway's last proof is to an echo sent before the owner sent End's round, because the notice goes ahead of it on the same connection; so a phone that joined before that proof loaded before the removal, and may keep the comment by FR5. A phone's own comments are covered, since the join reads them too. Python model, 20,000 runs, three gateways, cuts, slow messages, lost answers, an owner dying around End, a removal a second after it: with the old rule a removed comment stayed in 13,259 runs; joining again without the notice, 2,982; with both, 0, and none was shown past 10 s. If End's round waits for a lost store machine, proofs age meanwhile, so that broadcast's screens can hide for under a second (EC2) | observed (the model), inferred (the proof) |
| Joining again costs page servers little (R3-2) | normally about a second's joins, since gateways prove every second; with the owner dead, about 8 s of them. If all of NFR2's 100,000/s joined the one that ends, 800,000: each gateway asks once for the last 100, 600 shared reads, and one index read for each phone with comments of its own, at most 800,000 / 625 = 1,280 vCPU-seconds at the pages' low priority, so only paging slows | inferred, assumed (the 8 s) |
| Joins of ended broadcasts fit what page servers do | the last 100 shared are one scan of the last `rounds` and their comments, shared by everyone waiting, two or three pages' worth, and the viewer's own come from one read of the index, as for a phone gone longer than a minute. They are taken to be within NFR5's 50,000 pages a second, since NFR1's viewers, and so NFR2's 100,000 joins, are on live broadcasts; more would slow paging, not anything live | inferred, assumed (the rate) |
| A zone's phones come back within 30 s | 4 s of silence + up to 12 s + a dead address or two at 1 s each; 16,700 a gateway × 344 µs = 5.7 core-seconds. Broadcasts owned in the lost zone answer from 11 s | assumed |
| A cut-off gateway sheds its phones without a store stall doing the same | in a stall servers still answer, as not current; only a gateway that hears no answer at all from most servers closes its connections | inferred |
| Kafka keeps one order per partition and counts a message as committed once all in-sync replicas have it | https://raw.githubusercontent.com/apache/kafka/15f080391ad9962f9849a6cc2a693fe654b21dd4/docs/design/design.md, read 12/31/26; that one partition takes 24 MB/s is from memory | observed, assumed (the rate) |
| Kafka feeding page rows needs a transaction a round, or shares a backlog | a partition is read in order by one consumer (the same page), so rows behind a flood's 80,000/s wait, and a removal must wait for its row, or a person's rows, before it is confirmed. A replaced owner is fenced by `transactional.id`: a newer producer with the same one shuts the old out, each producer has one open transaction, and every message it sends must be in one, https://raw.githubusercontent.com/apache/kafka/15f080391ad9962f9849a6cc2a693fe654b21dd4/clients/src/main/java/org/apache/kafka/clients/producer/KafkaProducer.java, read 12/31/26. So fencing each broadcast alone means its own producer and a transaction for each of its rounds, 27,500 a second; fencing a whole partition at once brings back the shared backlog. Marking the row before confirming does keep removed comments off pages, so the old con was wrong | observed (the docs), inferred |
| Cassandra's batches across partitions are not conditional | https://raw.githubusercontent.com/apache/cassandra/trunk/doc/modules/cassandra/pages/architecture/guarantees.adoc, read 12/31/26, promises eventual completion of batches and separate lightweight transactions; that a condition can't span partitions is from memory | observed, assumed (the limit) |
| Facebook's own system filters updates per application and user before pushing them, and names live video comments as its example | Bladerunner, SOSP 2021, a search summary of 12/31/26; the paper is blocked here. How it picks comments for a viewer: not read | assumed |
| One comment every 2 s is counted per person and broadcast | FR1 doesn't say across broadcasts; settled at checkpoint 1, `decisions.md` D1 (f) | inferred |

## Revision log

- R0: first draft.
- C1: made the three corrections and the rulings; no conflict with a requirement. (1) Each server raises three beats, led from three zones; it is current on any two, and marked dead by two, so one lost store machine, or zone, stops no proof. In the model of one lost store machine no screen hid; with one beat the worst case is 10.4 s against 8.4, as the correction says. The same sum showed a second hole, a dead comment server's own viewers back at 10.6 s, past NFR4's 10: phones now echo at once when their gateway's proof is renewed, 7.6 s by the sum and 9.6 at worst in the model. A zone's broadcasts are back in 11 s, not 16, since marking no longer waits for the store. (2) Three comment servers, one a zone, read the graph's feed, push new blocks to every gateway and save them for 15 minutes in our own `new_blocks`; the graph keeps nothing for us. (3) 27,500 small commits a second of five rows each, plus a flood, come to 317,500 row writes a second and 60 machines of 32 vCPUs. (a), (c), (e): as they were. (f): stated in the API, Question 4 dropped. The stored data changes: `servers` has three rows a server (`copy`), and `new_blocks` is new; the takeover and join diagrams changed with them. The replaced options, one beat a server and rereading the feed, are in Alternatives. To stay at 1,500 words, Cassandra and confirming at every gateway moved to the Appendix, the echo arithmetic to Evidence, and how floods are inserted, how End queues and how gateways find owners into the diagrams. Edited: Problem Statement and Overview (wording), Estimates, API, Data model and storage, Gateways, Broadcast Loop, Taking Back, Page servers (wording), Alternatives Considered, Failure Modes and Observability, Open Questions, Work Breakdown, Appendix, References, Evidence.
- R1: answered all six objections, all accepted. (1) A flood's comments go to the store in overlapping batches ahead of the round, which raises `last_seq` over those landed; `epoch` is stored apart from `version` and `last_seq` so the two don't wait for each other; a new owner keeps what landed instead of deleting it. (2) The unique index leads with `piece`, one of 256 cut in advance. (3) `join` sends the last `version` seen, not the phone's own comment numbers; gateways answer from a minute of removals, page servers for phones gone longer. (4) Paging is in the sizing: 72 store machines, not 60. (5) A loop silent for 3 s is given to another server, after its gateways are told. (6) Kafka's bullet answers the version that marks the row first. Also from `decisions.md` D2: (a) Task 3 reports the whole recovery time against 10 s; (c) the Cons carry the 26 of 72 machines that small broadcasts' commits take. To stay at 1,500 words, the block copy and the rejected reread of the feed moved to the Appendix (D2 (d)), whose simulation table became a list. Edited: Problem Statement (wording), Estimates, API, Data model and storage, Gateways, Broadcast Loop, Taking Back, Page servers (wording), Alternatives Considered, Failure Modes and Observability, Open Questions, Work Breakdown, Appendix, References, Evidence. changes confirmed: R1-1, R1-2, R1-3, R1-5
- R2: answered all four objections, all accepted; no component or mechanism added, and one duty removed: comment servers no longer own ended broadcasts. (1) The last round clears the owner; page servers then answer joins and resends and mark removals on the rows. (2) The store's priorities, until now used only for pages, also put rounds and beats ahead of batches. (3) The Appendix carries the 1.6 s case. (4) LLD1 and LLD3 are cited where they are honored. From `decisions.md` D3: Open Question 4 names 72 machines, 0.46 s and 1.1 s as resting on speeds nobody has measured, Task 1 measures them, and the order of remedies is D3's. To stay at 1,500 words, some wording is shorter, the crashing loop's line left Failure Modes for the stuck loop's NFR1, and the Appendix lost the rejected option of confirming a removal once every gateway has it, whose cost one Pro of Taking Back still states. Edited: Estimates (wording), Overview (one word), API, Data model and storage, Gateways (diagram, wording), Broadcast Loop, Page servers, Alternatives Considered (wording), Failure Modes and Observability, Open Questions, Work Breakdown, Appendix, References, Evidence. changes confirmed: R2-1
- R3: answered all three objections, all accepted; no component or mechanism added. (1) The existing ranking now splits batches at their broadcast's NFR1 rate: those within it rank with rounds, the excess below. (2) At `ended`, phones that joined since their gateway's last proof join again through a page server, and the owner tells gateways before it sends End's round, with the notice a stuck loop already gives. (3) Failure Modes says what `decisions.md` D4 asked for, with "or just past" added: once the biggest broadcast's own waiting comments, which the last draft's model left out, are counted, the sum is 10.3 to 10.8 s, not 10.1. To stay at 1,500 words, two repeats left the body: the Con that a lost store machine stalls a flood, which Failure Modes states, and the load of own-comment reads, which Evidence holds. Edited: Data model and storage (wording), Gateways (diagram, wording), Broadcast Loop (diagram, ranking, Cons), Taking Back (the proof rules, wording), Failure Modes and Observability, Appendix, Evidence. changes confirmed: R3-2
- C5: carried EC1 from Amendment 12/31/26 verbatim and made the one line D5 asks for; no conflict with a requirement, no component, mechanism, stored data or flow changed. Failure Modes says a flood's picks take "about 11 (EC1, Appendix)" after a store machine's loss. Checked against the amended row by running round 3's queue model on for confirmations and for a zone: at worst 14.6 s for a machine, the flood's own comment server, and 23.1 for a zone. The Appendix's catch-up line now gives the picks' and the confirmations' worst, and Task 3 measures a flood's recovery against 15 s. Edited: Edge Cases (EC1), Failure Modes and Observability, Work Breakdown (Task 3), Appendix (Simulated), Evidence.
- R4: answered both objections, both accepted; no component or mechanism added, no stored data changed; EC1 carried from the second Amendment 12/31/26 verbatim, within `decisions.md` D6's limits. (1) One capacity everywhere: 576,000 rows/s, 384,000 with a zone gone. A flood that loses a zone is whole again after at most 39.8 s, inside EC1's 45, and Failure Modes says 40. (2) A returning post past a rate gets no answer instead of `BUSY`, so its phone sends it again, as it already does every time it gets none; the gateway's 500/s stands, new posts first; `TOO_SOON` and the 80,000/s now apply to new posts only, and resends count by the minute. Computed again with the slower return, a machine's loss holds up confirmations for at most 16.6 s, not 14.6, inside 20, and Failure Modes says 17. A flood's picks after a store machine's loss are 12 s, not 11, now that the 71 machines left are modelled. To stay at 1,500 words, the pages' shared read moved to the Appendix (D2 (d)), whose line on rereading the feed went, since Evidence holds it, and Gateways lost a sentence its diagram repeats. Edited: Edge Cases (EC1), API, Data model and storage (one word), Gateways, Broadcast Loop (two diagrams' rules, the takeover diagram, wording), Page servers, Failure Modes and Observability, Open Questions (4), Work Breakdown (Task 3), Appendix, Evidence. changes confirmed: R4-2
- C6: put in the two wordings D7 asks for; no conflict with a requirement, no component, mechanism, stored data or flow changed. Broadcast Loop's Cons say that a changed phone can land 30 posts at once, and Open Question 4 that a store 12% slower than assumed breaks EC1. The model run again at 12% agrees: a zone's loss passes 45 s, a machine's stays inside 20. Trimmed to stay at 1,500 words: Question 4's wording ("unmeasured speeds", "Remedies"); in Broadcast Loop, that beats are led from three zones, which the data model says, and the word "first" before "then"; in Page servers, that the last round clears the owner, which the loop's diagram and the data model say. Edited: Broadcast Loop (Cons, wording), Page servers (wording), Open Questions (4), Evidence.
- editorial: adopted with corrections: R5-1, in `decisions.md` D8's words: the edge to "No answer" now reads "any post, past 30 in its author's last minute" (Broadcast Loop, first diagram), and `post` says "A resend sent too fast, or any post past 30 in a minute, gets no answer" (API). For the eight words that adds, to stay at 1,500: "positions 50n to 50n + 49" is "50 positions from 50n" (API, `page`); "Batches overlap: EC1 holds while none exceeds 1.6 s" is "EC1 holds while no batch exceeds 1.6 s", the overlap being in the diagram above it (Broadcast Loop); "Takeovers skip ended ones." is cut, since the data model says an ended broadcast has no owner (Page servers); "Five modes matter:" is "Five modes:" (Failure Modes and Observability). The rewrite's own eight changes kept the meaning. Also edited: Evidence, the rows on refusing and on flooding.
- diagram: embedded (Mermaid, from diagrams/architecture.md), 1,500 of 1,500 words.

## Objection responses

### Round 1

- **R1-1: accepted.** One commit at a time did cap a flood at 50,000/s. Comments now go ahead in batches of up to 1,000, up to 256 at once, and rounds only raise `last_seq` over what has landed, so the cap is the store's own rate. The 800 ms sum is replaced: 1.07 s at the 99th percentile in a simulation with assumed batch and round times, and the condition is stated, that no batch takes over about 1.6 s, because a slow one holds back those after it. At 10,000/s the same path gives 0.46 s against NFR2's 500 ms. Two consequences are handled: batches read `epoch`, now stored apart from what rounds write, and a new owner keeps landed comments, since deleting up to 256,000 wouldn't fit its 2 s. Evidence: the rows on confirming, on batches and on `epoch`. Task 1 measures it.
- **R1-2: accepted.** The unique index now leads with `piece`, a hash of `broadcast_id` and author, 1 of 256, cut when the table is made. A flood's first second lands on all of them, 313 rows/s each. A resend and a person's removal compute their one piece, so both lookups stay single reads, and uniqueness holds because the key fixes the piece. Evidence: the row on index entries.
- **R1-3: accepted.** The phone sends the last `version` it saw. The gateway answers with the removals since, from the minute it holds or got from the owner on subscribing, so a lost zone's phones, back within 30 s, read no store. Only a phone away for over a minute with comments of its own needs one read of its index piece, by a page server, at most 100,000/s, 160 vCPUs at low priority, and those comments stay hidden until then (EC2). Evidence: the row on joins of a lost zone's viewers.
- **R1-4: accepted.** Estimates now show 2.5 million comments/s read. At three key reads a page (assumed) and 625 a vCPU, that is 240 vCPUs, and the store grows from 60 to 72 machines. Task 6 measures a page beside a flood.
- **R1-5: accepted.** Each loop answers a ping through its own queue. One silent for 3 s is given to another server in 6 s, only after the server has told the subscribed gateways, which keeps the removal proof: modelled 5,807 times among random faults with no removed comment shown, against 51 broken runs without the notice. Evidence: the two rows on stuck loops.
- **R1-6: accepted.** The old con was wrong for a version that marks the row first. The bullet now takes that version and its real gain, bulk writes. It loses on fencing: broadcasts that share a partition share a flood's backlog (NFR1), and a producer for each broadcast needs a transaction for each round, so the 27,500 small commits a second stay. Evidence: the row on Kafka feeding page rows.

### Round 2

- **R2-1: accepted.** Nobody owns an ended broadcast. Its last round sets `ENDED` and clears `owner`, so nothing piles up and a takeover moves only the 6,700 live ones a server. From then on page servers, which already serve and erase those rows, mark removals on them; FR5 asks for no push after the end, and a page read after the confirmation misses the comment. They also answer joins and resends (EC5). Evidence: the three rows on ended broadcasts, on the moment of the end and on their joins.
- **R2-2: accepted.** The catch-up is ranked, not capped. The store already served pages last; it now serves rounds and beats first and batches next, so the flood takes only what others leave. In a queue model others' commits stay at 0.06 s, against 1.6 s without the ranking. A cap low enough to be safe would keep the flood's own selection stopped for 13 s after the stall, past NFR4's 10. Evidence: the rows on the store's order, on the catch-up and on capping.
- **R2-3: accepted.** The Appendix's first simulation line now gives the case: 1.9 s at the 99th percentile if half the batches take 1.6 s.
- **R2-4: accepted.** LLD1 is cited at the store's two of three zones, LLD3 at `text` in the API and at the scores in Broadcast Loop.

### Round 3

- **R3-1: accepted.** The first option is taken. Batches within a broadcast's NFR1 rate now rank with rounds, and only the excess ranks below, by the ranking and the rate the design already had. The first class can't be flooded: it holds at most what NFR1 allows, catch-ups included. The queue model showed the objection's case (up to 2.8 s for about 4 s, with the returning posts' index reads counted); with the split, the biggest's batches take at most 0.17 s and other rounds 0.20. Evidence: the rows on the store's order and on a flood's catch-up.
- **R3-2: accepted.** When `ended` reaches a gateway, phones that joined since its last proof join again through a page server, and stop checking only with that answer. That needs the last proof to be older than End, so the owner tells its gateways before it sends End's round, with the notice a stuck loop already uses. Rounds sent late leave out what the rows show removed. In a model of 20,000 ends among faults, none left a removed comment on a phone that joined after its removal; without the notice, 2,982 did. Evidence: the two rows on joining around the end.
- **R3-3: accepted.** Failure Modes now reads "a flood's picks about 10, NFR4's limit, or just past (Appendix)", D4's words and four more, and the Appendix gives the figure. It is a little worse than the 10.1 s D4 accepted: the model behind it had left out the biggest broadcast's own backlog, and with it the sum is 10.3 to 10.8 s, on the same assumed speeds. Task 3 measures it. Evidence: the row on a flood's picks.

### Round 4

- **R4-1: accepted.** The model did give 48 machines the rate of 72. Every figure now uses 384,000 rows/s with a zone gone, the sizing's own. The size stays and the miss is stated: EC1, amended (`decisions.md` D6), allows 45 s for a zone, the model rerun at that rate gives at most 39.8, picks included, and Failure Modes says 40, beside 17 for a machine. The margin is about 11% of the store's speed, so Task 3 measures its rate with a zone gone. Evidence: the rows on the 72 machines and on confirmations after a loss.
- **R4-2: accepted.** `BUSY` is now only for new posts. A returning post past the gateway's 500/s gets no answer, and its phone, which already resends whatever goes unanswered, sends it again 2 s later, never shown as failed. New posts go first, so those within EC1's load, 133 to 200/s a gateway, never meet the limit. Two refusals behind it would have caught the same posts and are closed too: the owner's 80,000/s, and `TOO_SOON` for one person's posts that come back together. With the return modelled phone by phone, the last held comment is confirmed 16.0 to 16.6 s after the loss, inside EC1's 20. Evidence: the rows on confirmations after a loss, on refusing and on flooding.

### Round 5

- **R5-1: accepted.** One count holds both kinds, as `decisions.md` D8 words it: any post past 30 in its author's last minute goes unanswered and is sent again, never `TOO_SOON`. Replayed, a changed phone that sends every post it can lands at most 30 in any 60 s, where the old rule let 58 through, so the Con's "30 posts at once" and Evidence's "no more than FR1's rate over a minute" are now true together. The wait falls only on someone who posts about every 2 s for a minute through an outage: up to 10 s at FR1's limit, none at one post every 2.5 s. Two edges stay. A new owner's count starts with it, so a takeover can let a changed phone land up to 30 more. And a post still waiting when the broadcast ends is refused as `ENDED`, as a resend past the count already was. Evidence: the rows on refusing and on flooding.
