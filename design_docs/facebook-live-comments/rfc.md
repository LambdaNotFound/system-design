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

