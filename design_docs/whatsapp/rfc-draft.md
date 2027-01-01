# RFC: WhatsApp

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing runs today. Phones that poll hear late; those that wait miss what dead connections lose.

## Problem Statement

Connections die unnoticed, and any server or datacenter can vanish between two steps. The forcing question is how to keep one tick's promise through every lost step, without a repeated message or a false tick.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can send a text message to one person or a group they are in, and every device the chat's members have when the service accepts it can read it on connecting within 30 days. |
| FR2 | A person can create a group of up to 1,024 members; any member can add or remove others, or leave; new members get nothing accepted before joining. |
| FR3 | Within NFR2's 30 seconds of reconnecting, a device gets every waiting message, if its network can carry them; until then, a push notification without readable text tries to wake it just as fast. |
| FR4 | A person can use a phone and up to four linked devices; each linked one works without the phone until unlinked or itself offline for 30 days, as an exception to FR1 and NFR1. |
| FR5 | A sender sees one tick when the service has the message, two when a device of every recipient saved it readable, blue when all read it; 99% of later ticks reach a connected sender within 5 seconds, none ever wrong, none lost within 30 days. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Durability.** A message with one tick survives the loss of any one machine or datacenter until every device it is for has it, or 30 days pass. |
| NFR2 | **Peak speed.** With 950 million devices connected, 1.5 million connection changes and 3 million messages (9 million device copies) a second (assumed), 99% of first ticks and copies for working connections leave the service within 500 ms for each chat size, all within 30 seconds. |
| NFR3 | **Order.** No device shows a message twice, and all show a chat in one order, set as the service accepts messages, with each device's own messages in the order typed. |
| NFR4 | **Privacy.** Messages are end-to-end encrypted, readable only on the sender's and recipients' devices: the service hands out device lists and public keys, and keeps no copy of a message beyond 24 hours after every device it is for has it, or beyond 31 days. |
| NFR5 | **Availability.** When a datacenter is lost or cut off, everyone elsewhere is back within NFR2 in 30 seconds, and 99% of its devices get what EC2 promises within 5 minutes, as an exception to the speeds in FR3, FR5, NFR2, NFR4, EC2 and EC4. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A sender's app retries, up to 30 days later, a message already delivered and deleted: every device shows it once, in its first place, and the sender gets the right ticks. |
| EC2 | A device's connection dies unnoticed, or moves, with messages on the way: within NFR2's 30 seconds it has them if its app is on screen with a working network, otherwise a push tries to wake it. |
| EC3 | A member replaced their phone before any of their devices got the message, or the sender's app didn't know one they already had: the app encrypts it again when next online or, once 30 days pass, never, as an exception to FR1 and NFR1. |
| EC4 | A member leaves or is removed while others send: the change joins the chat's order, confirmed as fast as NFR2's first tick, and no later message reaches them. |
| EC5 | At 30 million messages a second for one minute, 3 copies each (assumed), 99% get one tick within 5 seconds, no ticked message is lost, and no backlog remains 10 minutes later, as an exception to the speeds in FR3, FR5, NFR2, EC2 and EC4. |

### Out of Scope

- Calls, online status, typing, status, channels, communities, businesses, group roles, editing, deleting, reactions, spam, blocking: other features.
- Storing photos and files: messages carry pointers.
- Sign-up, contacts: given.
- The encryption protocol: apps run it (NFR4).
- History, search, backups: this only relays.
- Losing a region and its waiting messages.

## Estimates

Loads (NFR2, EC5) and 1 KB copies are assumed, in one region.

- **Connection servers.** 950M devices ÷ 1M each; any two datacenters must hold all: 475 × 3 = 1,425.
- **Copies.** 3M messages/s × 3.1 = 9.3M/s. Clearing EC5's backlog, 60 × (90M - C), in 600 s beside that needs C = 16.6M/s. Build 18M/s: 8 minutes.
- **Waiting.** 100B messages/day × 3.1 × 5% to dead devices × 30 days × 1 KB = 465 TB, × 3 replicas ÷ 2,400 partition servers = 0.6 TB each.
- **Moving a datacenter.** Build 1.5M logins/s in each: beside the usual 1.5M, two have 1.5M/s free, or 2M/s while the third does its share. Apps notice from 5 s on: 317M are back in 5 + 211 = 216 s; a smaller fault's 45M, in 5 + 22.5 = 27.5 s.

## Proposed Solution

### Overview

This RFC defines a relay: one leader per chat orders and stores messages; one per person keeps a copy for each device. The first tick waits only for the chat's leader; later steps repeat until confirmed. NFR2's 30 seconds hold through any one fault, however long, that cuts off up to 45M devices, plus one second per further 2M; another fault restarts them (51 s). NFR5 rests on replacing leaders fast (Open Question 2); both bounds rest on the login rate (5).

One message's path:

```mermaid
flowchart TB
  apps(["Apps on phones<br/>and linked devices"]):::external
  push["Apple and Google"]:::external

  subgraph region [Region]
    conn("Connection servers<br/>475 in each datacenter")
    cl[("Chat's leader<br/>datacenter 1<br/>order, members")]:::leader
    bl[("Recipient's leader<br/>datacenter 2<br/>a copy per device")]:::leader
    al[("Sender's leader<br/>datacenter 3<br/>ticks")]:::leader
    r[("Two replicas of each<br/>in the other datacenters")]:::store
  end

  apps ==>|"sends,<br/>confirmations"| conn
  conn ==>|"copies,<br/>ticks"| apps
  conn -.->|"push,<br/>no text"| push
  push -.->|wake| apps
  conn <==>|"sends in,<br/>one tick out"| cl
  cl ==>|copies| bl
  conn <==>|"confirmations in,<br/>copies, pushes out"| bl
  bl ==>|"saved, read"| al
  al ==>|"two ticks,<br/>blue"| conn
  cl -->|Raft log| r
  bl -->|Raft log| r
  al -->|Raft log| r

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- Datacenter numbers are one example; any can lead.
- **Blue:** servers. **Green:** replicas, leaders thick-edged. **Gray:** external.
- **Thick arrows:** messages, confirmations, ticks.

Deep dives, the riskiest parts: Chat Partition (order, retries) and Person Partition (dying connections, ticks).

### API

Each `send`, `create` and `change` carries a random ID, so an app restored from a backup reuses none. An app has one on the way per chat, keeping the order typed (NFR3), and repeats it until answered.

- `send(chat, id, known, bodies)` returns the message's place: one tick (FR1). A chat of two is named by its sorted person IDs. `known` is the device-list version used per member; `bodies`, a ciphertext per device, or one for a group.
- `create(group, id, people)` and `change(group, id, add | remove | leave, person)` return a place too (FR2).
- `confirm(copies)` once saved, or `unreadable(copies)` (Encrypting again); `read(chat, sender, places)` (FR5).
- `again(chat, place, device, body | declined)` fills a `WANTED` row, or is dropped (EC3).
- `devices(people)`; `members(chat, place)`, up to where a removed caller left; `link`, `unlink`, `replace_phone` (FR4).

`copy`, `ticks` and `ask` arrive in windows of 256: confirming one releases the next.

Errors: `NOT_MEMBER`, `FULL` and `TOO_LARGE` are final. `BUSY`, also sent during elections, says how long to wait.

### Data model and storage

Ordering and retries touch one chat; scanning and deleting copies, one person. Hence two partition keys, the first fields:

```mermaid
erDiagram
    chats {
        id chat PK
        int next_place
        int last_change
    }
    members {
        id chat PK
        id person PK
        int joined_place PK
        int left_place
    }
    sent {
        id chat PK
        id device PK
        id message PK "random, drawn by the app"
        answer answer "place and last_change, or refusal"
    }
    entries {
        id chat PK
        int place PK
        time accepted_at
        id device
        map known
        int last_change
        bytes bodies
    }
    received {
        id person PK
        id chat PK
        int place "highest stored, none missing before it"
    }
    inbox {
        id person PK
        id device PK
        id chat PK
        int place PK
        id sender
        time accepted_at
        int last_change
        state state "READY with a body, or WANTED"
        bool pushed "set once Apple or Google has it"
    }
    ticks {
        id person PK
        id device PK
        id chat PK
        id reader PK
        key phone_key PK "the reader's phone"
        kind kind PK "saved or read"
        set places
    }
    asks {
        id person PK
        id device PK "each of the sender's"
        id chat PK
        int place PK
        id for_device PK
    }
    devices {
        id person PK
        id device PK
        bytes keys
        int list_version
        time last_seen
        session session "attempt, server, ended_at"
    }
    chats ||--o{ members : has
    chats ||--o{ sent : remembers
    chats ||--o{ entries : orders
    entries ||--o{ inbox : "fans out to"
    received ||--o{ inbox : "guards"
    devices ||--o{ inbox : "waits for"
    inbox ||--o{ ticks : "confirmed, becomes"
    inbox ||--o{ asks : "WANTED, sends"
```

Chats and people hash onto 80,000 partitions, which never split: none outgrows one. Each has a replica in every datacenter; its leader commits a write once two hold it (the Raft algorithm), so it outlives any one (NFR1). Rows live in RocksDB, a library keeping sorted keys on local disk.

A small Raft group maps partitions to servers. A replica moves or is replaced by snapshot, joining once caught up (80 s, Appendix).

Copies expire 30 days after acceptance, `sent` rows after 31; a later retry is a new message. Every 12 hours, deleted rows are purged from files, Raft's log and snapshots; nothing is backed up (NFR4).

### Chat Partition

The leader takes a chat's frames one at a time:

```mermaid
flowchart TB
    q1(["Step 1: device and message ID<br/>already in sent?"])
    same["Return that answer (EC1),<br/>also to a sender<br/>removed since"]
    q2(["Step 2: a member, room,<br/>no text over 64 KB?"])
    ref["Commit the refusal in sent,<br/>so no late duplicate is<br/>accepted, and return it"]
    c["Step 3: commit entry,<br/>sent row, any change<br/>of members"]
    a["Step 4: answer with<br/>its place, one tick"]
    f["Step 5: fan out per member, up to 256 past the last stored. Each copy names the member's previous place and is stored only after it; a missing one is resent at once"]
    x["Step 6: stored for all,<br/>delete the entry"]
    q1 -->|yes| same
    q1 -->|no| q2
    q2 -->|no| ref
    q2 -->|yes| c
    c --> a --> f --> x
```

**Removals.** Fan-out goes to the members at an entry's or a change's place: nothing later reaches the removed (EC4), nothing earlier a newcomer (FR2).

**Fan-out.** EC5's backlog waits in `entries` up to 4 minutes. At 200 ms an answer, a full group needs 21 of the 256 (NFR2). `received`, without gaps and committed with the copies, turns repeats away (NFR4).

**Pros:** one decider for order, membership and repeats. **Cons:** losing it pauses its chats about 10 s (assumed). Messages typed offline leave one round trip apart.

```mermaid
sequenceDiagram
    participant A as Alice's phone
    participant C as Chat's leader
    participant B as Bob's leader
    participant D as Bob's phone
    participant AL as Alice's leader
    Note over A,AL: connection servers relay between phones and leaders
    A->>C: send, ID 7f3a
    C->>C: commit entry and sent row in two datacenters
    C-->>A: place 812, one tick
    C->>B: copy of 812, after 811, with known
    B->>B: 811 is stored, so commit an inbox row per device, and received
    B-->>C: stored up to 812
    Note over B,D: a phone without a session gets a push at once (FR3)
    Note over C: every member stored: delete the entry
    B->>D: copy 812, its own 20 s timer starts
    D->>D: decrypt, save
    D->>B: confirm 812
    B->>AL: Bob saved 812
    AL->>AL: commit, add 812 to Bob's set
    AL-->>B: stored
    B->>B: delete the copy
    AL->>A: two ticks
    D->>B: read 812, repeated until answered
    B->>AL: Bob read 812
    AL-->>B: stored
    B-->>D: done
    AL->>A: blue
```

### Person Partition

**Handover.** Connecting commits a session; the same leader then streams the inbox and later writes, so none falls between (FR3). Apps number their attempts, recorded once let in: only the highest stays open, and an app restored with a lower one learns it.

**Silent breaks (EC2).** Whichever part breaks, another notices:

```mermaid
flowchart LR
    f1["The device's network"]
    f2["One copy, tick or<br/>confirmation is lost"]
    f3["The link between<br/>two servers"]
    f4["A connection server hears<br/>no leader on either path"]
    f5["The person's leader"]
    f6["Both paths from the app's<br/>server to a chat's leader"]
    n1["<b>App on screen</b><br/>checks every 10 s,<br/>waits 5"]
    n2["<b>Leader</b><br/>times each copy alone, starting over whenever the device's network stack acknowledges more of the bytes queued up to its end. At 20 s, ends the session, pushes, and repeats close for that attempt"]
    n3["<b>Both servers</b><br/>after 3 s, move all their traffic to the other path, repeat what is unanswered, and stay there until that path falls silent"]
    n4["<b>That server</b><br/>expects a greeting a second from each leader that has a majority. After 10 s without, closes the connections of that leader's people, unless two replicas say they're electing"]
    n6["<b>App</b><br/>has no answer, nor BUSY,<br/>10 s after its message<br/>was delivered"]
    n5["<b>New leader</b><br/>hands over again what<br/>is unconfirmed"]
    r["App connects to a server<br/>in another datacenter, gets<br/>every waiting copy"]
    k["Connection stays"]
    f1 --> n1 --> r
    f2 --> n2 --> r
    f4 --> n4 --> r
    f6 --> n6 --> r
    f3 --> n3 --> k
    f5 --> n5 --> k
```

Without the second path, through another datacenter, one dead link disconnects 211M devices (NFR2).

**Ticks (FR5)** are sets: a repeat changes nothing, and "up to 812" would be false if 811 couldn't be decrypted. Alice's app keeps a tick it can't match yet (EC1) and counts members, whom `last_change` names.

**Each step, lost in turn,** is repeated from the one before:

```mermaid
flowchart TB
    s1["<b>On Alice's phone, no tick</b><br/>If the datacenter is lost before the tick leaves,<br/>ID 7f3a, sent again, returns place 812"]
    s2["<b>In the chat's entries, one tick</b><br/>If the chat's leader is lost mid-way,<br/>the next one fans out again,<br/>ignored where already stored"]
    s3["<b>In Bob's inbox</b><br/>If the connection or Bob's leader is lost,<br/>the copy is handed over again"]
    s4["<b>Saved on Bob's phone</b><br/>If the confirmation is lost, the copy comes again,<br/>isn't shown, and is confirmed again"]
    s5["<b>In Alice's ticks, Bob's copy deleted</b><br/>If Alice is offline, her ticks wait 30 days"]
    s6["<b>Two ticks on Alice's phone</b>"]
    s1 -->|two datacenters hold it| s2
    s2 -->|Bob's leader stored it| s3
    s3 -->|handed over, decrypted| s4
    s4 -->|confirmed| s5
    s5 -->|connected| s6
```

**Pros:** one rule covers every loss. **Cons:** ticks write more rows than copies.

### Datacenters and regions

When a datacenter is lost, the other two elect leaders (NFR5). One that loses only its internet side keeps its leaders, but its connection servers, hearing no device, count as lost until they do. Sessions stay; other servers push, and these servers' devices go last in line.

**One line.** A login that finds its server full waits there in order of arrival, its checks answered, the app holding its messages. A push to a lost server's phone takes a place too, which the phone it wakes uses. If that server dies first, the person's current leader queues it again.

Two long legs between home regions take 200 ms (NFR2).

```mermaid
sequenceDiagram
    participant A as Alice's phone
    participant X as Datacenter 1
    participant Y as Datacenters 2 and 3
    participant D as Bob's phone
    A->>X: send, ID 7f3a
    X->>Y: commit
    Y-->>X: stored
    Note over X: lost, cut off, or without its internet side<br/>before the tick leaves. If cut off, it can't commit or tick,<br/>and its connection servers, hearing no leader, close
    Note over Y: a server counts as lost once silent for 3 s on both paths, or once it<br/>says no device has acknowledged anything for 2 s (with 1% of apps<br/>on screen, 1,000 a second do), until heard from again
    Y->>Y: unless Datacenter 1's leaders still answer,<br/>elect new ones, about 10 s (logins wait)
    A->>Y: send, ID 7f3a again
    Y-->>A: place 812, one tick
    Y->>Y: fan out remaining entries again
    alt Bob's app is on screen
        D->>D: no answer to its check within 15 s
        D->>Y: connect
        Note over Y: session row says a lost server held Bob's phone<br/>when it went silent, even if that session has ended since
        Y-->>D: in line if the server is full, 216 s at most,<br/>unless the old connection answers first
        Y->>D: let in, every waiting copy
    else Bob's phone is in a pocket
        Y->>Y: a copy unanswered for 20 s ends the session, as always
        Y->>D: push, at its turn in the same line
        D->>Y: connect, if it wakes
        Y->>D: every waiting copy
    end
    D->>Y: confirm, repeats included
    Y->>A: two ticks
```

### Encrypting again

A device missing from `known`, replacing a phone with copies waiting, or reporting one `unreadable` gets `WANTED` rows (EC3):

```mermaid
flowchart TB
    u["<b>A copy is unreadable</b><br/>Its row turns WANTED, its place in the window is freed, and no tick is sent. It waits until answered or its 30 days end. If the next body fails too, ask again only when the device reconnects"]
    q0["Bob's leader asks all of Alice's devices, once no 'saved' for that place is still on its way"]
    q1(["Did this device send the<br/>message, or get it from<br/>the service?"])
    q2(["Waiting ticks taken in, is<br/>the asker's phone key the<br/>one it encrypted for (unless<br/>its backup held the<br/>message unsent), or one<br/>kept with a tick?"])
    q3(["Has any device of<br/>Bob's saved it?"])
    q4(["Was this app restored from<br/>a backup since?"])
    wait["<b>Confirm the ask only</b><br/>This device may lack a tick.<br/>If the message itself comes<br/>later, answer then"]
    enc["<b>Encrypt it again</b><br/>same place in the chat"]
    no["<b>Decline</b><br/>a changed phone gets no<br/>delivered message"]
    m["<b>Held unsent by a backup</b><br/>A restored app marks such a message. Every later backup and restore keeps the mark, even once the message is sent. Without the mark, a second restore could hand a delivered message to whoever holds Bob's number now"]
    m -.-> q2
    u --> q0
    q0 --> q1
    q1 -->|no| wait
    q1 -->|yes| q2
    q2 -->|yes| enc
    q2 -->|no| q3
    q3 -->|yes| no
    q3 -->|no| q4
    q4 -->|yes| wait
    q4 -->|no| enc
```

Backups are marked, so a restored app knows. If it's Alice's only app, and Bob changed phones or its backup held the message unsent, he may never get it: a delivered one mustn't reach his number's new owner (EC3).

## Alternatives Considered

### Chat Partition

**Chosen:** One leader per chat, ticking before fan-out.

- **Write every copy, then tick.** Pro: no backlog. Con: a full group's tick waits for 1,023 partitions, and EC5 needs 90M copies/s.

### Person Partition

**Chosen:** One inbox row per device, deleted when confirmed.

- **Messages stay in the chat, with a pointer per device.** Pro: a full group's message is stored once, not 5,119 times. Con: each reconnect asks 59 chats, 44M reads/s.

### Store

**Chosen:** RocksDB under Raft, relay logic inside the leader.

- **TiKV, a distributed key-value database on the same two parts.** Pro: it moves and repairs replicas itself, which this design must build. Con: sessions live outside it; unless every write checks their owner, copies committed as it changes wait past 30 s (NFR2).

## Failure Modes and Observability

Four modes matter:

- **A datacenter is lost.** As above; a simultaneous spike isn't covered.
- **A partition leader is slow.** It hands over once commits pass 1 s, and before restarts.
- **A connection server answers checks but delivers nothing.** Two late test messages kill it within 15 s.
- **Pushes don't wake phones.** Only a trend shows it: connects within a minute.

Metrics that track:

- Test messages end to end; oldest entry and unconfirmed copy; servers on second paths; login lines.

## Open Questions

1. **Can a server write 346,000 rows/s?** Current design: assumed. At half, 3,880 servers.
2. **Are a third of leaders replaced within 30 s?** Current design: assumed. If not, NFR5 fails.
3. **Do pushes wake phones?** Current design: assumed. If not, all devices must check: 95M/s.
4. **Is a message 3.1 copies?** Current design: assumed. At 5.2, EC5's backlog takes 58 minutes.
5. **Can a connection server with 1M devices take 3,158 logins/s (1.5M ÷ 475)?** Current design: assumed. At 7% less, 45M devices miss 30 s; at 15%, a lost datacenter misses 5 minutes.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Partitions | Raft, partition map, replica moves, repair, load tests (NFR1, NFR5). | none |
| 2 | Chat Partition | Places, members, fan-out (FR1, FR2, NFR3, EC1, EC4, EC5). | Task 1 |
| 3 | Person Partition | Inbox, ticks, purging (FR3, FR5, NFR4, EC2). | Task 1 |
| 4 | Connection servers | Login line, push (NFR2, NFR5). | Task 3 |
| 5 | Devices | Linking, encrypting again (FR4, EC3). | Tasks 2, 3 |

## Appendix

**Rows per message**, before the three copies:

```text
accept    entry, sent, chat                               3
fan-out   delete the entry                                1
copies    3.1 written, 3.1 deleted                        6.2
received  one a person, 3.1 / 1.3 devices                 2.4
ticks     2.8 saved + 2.1 read = 4.9, for 1.3 sender
          devices, written and deleted                   12.7
total                                                    25.3
```

**Partition servers.** In a spike, (30M accepts × 3 + 18M copies ÷ 3 × 22.3) × 3 replicas = 671M rows/s; ÷ 346,000 a server (assumed, an 8-core benchmark × 4) = 1,940. Build 2,400.

**Retry memory.** 100B a day × 31 days × 50 B × 3 = 465 TB, 0.2 TB a server.

**Full groups.** 1,024 posts in 10 s make 0.84 Gbit/s of copies from one leader. Before a member's first post, and after anyone leaves, their app sends its key to up to 5,119 devices.

**Minor rivals.**

- Cassandra, a database whose replicas all accept writes: no election, but two can give out one place (NFR3).
- Kafka, a partitioned log: cheap accepts, but discards by age, not confirmation (NFR4).
- Order by server clocks: no leader, but a removal is ordered only after others' ticks (EC4).
- Numbered messages: several on the way, but a restored app reuses numbers (FR5).
- Ending sessions once servers count as lost: pushes leave 20 s sooner, but a blip silences 317M for minutes (NFR2).
- Logins spread over 240 s: no line, but 45M devices wait as long as 317M (NFR2).
- One shared line: no session read, but 6M untouched devices wait past 30 s (NFR5).

**Lost server.** (1,395 + 465) TB ÷ 240,000 replicas = 7.8 GB; 100 a server, copied by 100 others at 100 MB/s (assumed): 80 s.

**Linked devices.** One unseen for 30 days is unlinked, its copies deleted (FR4).

## References

- [Raft](https://raft.github.io/raft.pdf), how a majority commits and elects a leader that has every committed write.
- [RocksDB performance benchmarks](https://github.com/facebook/rocksdb/wiki/Performance-Benchmarks), the row rate behind the server count.
- [TiKV overview](https://docs.pingcap.com/tidb/stable/tikv-overview/), the ready-made rival for the store.
- [Cassandra tombstones](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/compaction/tombstones.html), how long deleted data stays.
- [Kafka design](https://kafka.apache.org/41/design/design/), discarding by age.
- [How WhatsApp Grew to Nearly 500 Million Users](https://highscalability.com/how-whatsapp-grew-to-nearly-500-million-users-11000-cores-an/), a million connections a server, and one owner per record.
- [WhatsApp Encryption Overview](https://www.whatsapp.com/security/WhatsApp-Security-Whitepaper.pdf), what the apps encrypt and for whom.
- [Building Mobile-First Infrastructure for Messenger](https://engineering.fb.com/2014/10/09/production-engineering/building-mobile-first-infrastructure-for-messenger/), a queue per person with pointers.
- [Firebase message priority](https://firebase.google.com/docs/cloud-messaging/android/message-priority) and [Apple's push requests](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns), what a push promises.
- [database-types](../../concepts/database-types.md), the kinds of store compared.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Requirement rows and loads; NFR2's 30 seconds hold through any one fault, grow by a second per 2M devices past 45M, and restart with a separate second fault; a copy that can't be decrypted falls under EC3; a restored app answers for the messages in its backup only when it can verify the member's phone | `requirements.md` and its four Amendments, of 12/30/26 and 12/31/26, the second counting a lost internet side as a lost datacenter; meanings from `scoping-record.md`, "How to read the rows" | observed |
| About 1M connections a server; one owner per record; 98% hit rate of the write-back cache | [High Scalability, 2014](https://highscalability.com/how-whatsapp-grew-to-nearly-500-million-users-11000-cores-an/), read 12/30/26 | observed |
| 950 connection servers, 1,425 to lose a datacenter | NFR2: 950M ÷ 1M, then 475 × 3 | assumed |
| 3.1 copies a message, 1.3 devices, 59 chats a person, 5% dead devices, 1 KB, 50 B an identity | `scoping-record.md`, Evidence | assumed |
| 18M copies/s clears EC5 in 8.0 minutes at 3 copies (8.6 at 3.1), longest wait 4.0; 15.5M/s, scoping's figure, takes 11.5 minutes when NFR2's 3M/s follows the spike instead of the 2.3M/s scoping used | second-by-second model, `capacity.py`; no skew, no ticks queue | assumed |
| At 5.2 copies: 57.5 minutes | same model | assumed |
| A lost datacenter's 317M devices are back in 216 s, a smaller fault's 45M in 27.5 s, with 1.5M logins/s in each datacenter | Apps on screen notice evenly between 5 and 15 s. All 1.5M connection changes a second are counted as logins and go first. Two survivors have 2 × 1.5M - 1.5M = 1.5M/s left: 5 + 316.7 ÷ 1.5 = 216 s. When the third still takes its share, 3M - 2/3 × 1.5M = 2M/s: 5 + 45 ÷ 2 = 27.5 s, and 5 + N ÷ 2 for N million, always 2.5 s inside the third Amendment's 30 + (N - 45) ÷ 2. At 1.4M/s in each: 249 and 30 s; at 1.3M/s, 293 and 33 s. So the smaller fault sets the 1.5M. `line.py` gives the same. How far the rate may fall (R3-3): with a share f of it, 45M are back in 5 + 45 ÷ (3f - 1) s and 317M in 5 + 316.7 ÷ (3f - 1.5) s. `rate.py`, which is `line.py` at lower rates: f = 0.94, 29.7 s and 245 s; 0.93, 30.2 s, late; 0.86, 298 s; 0.85, 307 s, late. No source gives the 3,158 logins/s a server, 1.5M ÷ 475, each of which commits a session, nor shows it beside 1M connections, which is what each survivor holds after a lost datacenter: Open Question 5, until a load test measures it | assumed |
| Taking the first wave is affordable: 317M ÷ 15 s ÷ 950 servers = 22,000 handshakes/s a server, one a device, since a login in line keeps its connection | `openssl speed` on a 2018 desktop: 22,320 X25519 operations and 27,376 P-256 signatures/s a core, so about 7,900 handshakes, 3 cores. Connections held: 667,000 of its own and 333,000 in line = the 1M each server is built for | inferred |
| The protocol keeps every invariant when messages are lost, repeated and reordered, leaders restart, members change, devices are linked and unlinked, phones are replaced, apps are restored from a backup (R1-1) and copies can't be decrypted (R1-4) | `protocol.py`, with the fourth Amendment's rule and, since round 3, a restored app that can't tell whether a message its backup held unsent was accepted before: 10,000 new random runs, 184,475 messages, 494,896 owed copies, 7,119 restores, 3,656 undecryptable copies, no failure. A restored app answered 632 asks for messages in its backup, each checked against the phone the member had at acceptance or a phone that had saved the message. Checked: shown once; owed copies arrive; typed order; nothing blocked for good; no copies for non-members; no false or lost ticks; no tick on a message the service never stored; no deleted copy returns; a device there at acceptance is never declined; a changed phone never gets a message whose "saved" the service has. Excused: 54,534 copies whose sender has no device left that may answer (a restored app may when it holds the asker's phone key, and not for a message its backup held unsent), 663 of them undecryptable ones; and a restored app's own lost history and ticks. A frame sent before a restore is taken as arrived or lost by its end. Not tested: Raft, disks, expiry, lying apps, a lying service, an app that doesn't know it was restored (it can lack a tick, as when a service withholds one); the window is 6, not 256 | observed |
| Each rule is needed | same model with one rule changed back, 2,000 runs each, runs that fail. R1-1: numbered messages, 202, each a tick on a message never stored; random IDs with many on the way, 1,315, typed order. In round 1's trace, played step by step in `restored_id.py`, numbers tick a fifth message that isn't stored; IDs store it. R2-2: a restored app answers no old ask, the rule before, 15, each a message that never arrives; it answers them all, 17. R3-1: it counts the phone it encrypted for even when its backup held the message unsent, 5, each a delivered message given to a changed phone; the reviewer's trace, `p32.py`, ends that way under this rule, and with nothing sent under the design's. The reviewer's trace, `restored_ask.py`: with Alice's only app restored, Bob's unchanged phone now gets the message it couldn't decrypt, and his changed phone doesn't. R1-4: `unreadable` leaves the row as it was, 289; counts as saved, 340. Older rules: a copy stored without the one before it, 978; each copy naming the place before it, not the member's previous one, 354; a laptop answers from a copied history, 8; `received` turns `again` away, 1,980; any saved device makes a phone "new", 525; only the sending device asked, 187; no rule for changed phones, 255; unmatched ticks dropped, 31; no `received`, 1,376; member check first, 53; today's member list, 1,109; copy deleted before the tick is stored, 53; "up to" ticks, 608; no `last_change`, 12; ticks taken in after encrypting again, 12. With one message on the way, an unstored refusal rarely shows: 2, and 1 when only `NOT_MEMBER` is stored (round 1's runs, not repeated). An ask that overtakes a "saved" is played step by step in `directed_p8.py` | observed |
| The mark that a backup held a message unsent must outlast later backups and restores (D16) | `twice.py`, rerun 12/31/26: two restores, the second backup taken before the message is sent again, while it is on the way, or once it is answered, and Bob's phone changed in between. With the mark kept, the app stays silent in all three; with the mark dropped, it answers the new phone in the last, a delivered message given to a changed phone (EC3) | observed |
| An app can tell by itself that it was restored (note on D10) | the app writes its own backups, so it can mark them, and it can keep its live data out of the copies the phone makes; from memory, not looked up. The attempt number in Handover is a second sign, which a dishonest service could withhold | assumed |
| One message on the way costs a round trip each | 50 typed offline in one chat at 200 ms: 10 s, spent before the service has them, so outside NFR2's times. If it ever hurts, one frame can carry several messages in order, still without numbers | inferred |
| A datacenter that loses only its internet side is known before its apps notice, and healthy logins don't wait (R1-2) | `capacity3.py`, fluid: only apps on screen check, so with 1% of them on screen a server gets 1M × 1% ÷ 10 s = 1,000 acknowledgements a second for its answers, copies not counted, and 2 s of silence by chance has odds of e^-2,000; 2 s without one, up to 1 s to the next greeting and 0.25 s on the way = 3.25 s, before the first apps notice at 5 s: no moved app passes as another, healthy logins wait 0 s; never noticed, 151 s; known at 6 s, 15 s. Acknowledgements, not checks, so it also shows when only the way out is broken. A connect counts as one, so a server that recovers stops counting as lost. Not tested: a server with few devices, where silence means little; a wrong verdict then only sorts its devices' logins and delays their pushes. If a little traffic still gets through, it never counts as lost, and the 317M share the line with healthy logins, up to 166 s | assumed |
| One line keeps every size of fault inside its bound, where the 240 s spread doesn't (R2-1) | `line.py`, extended from `blip.py`: 30,000 devices for each size, 1% to 100% of apps on screen, faults for good. Spread, dead servers, 45M: 22M to 40M copies late, worst 240 s. One line, worst copy, dead servers or a network that can't reach datacenter 1: 1M devices, 20 s; 45M, 27 s (30 allowed); 60M, 35 s (37.5); 100M, 54 s (57.5); 200M, 104 s (107.5). `balance.py`, a line on each of 950 servers and apps choosing at random: the fullest line adds 0.5 s at 45M and 1.6 s at 317M. Healthy logins go first, unless the fault is a network's: its devices then look healthy, all share the line, and the third Amendment allows it. Not tested: uneven load balancing, a server slower than it was built for, more healthy logins than all servers can take (the lost servers' devices then wait longer), a server that dies with its line (its apps join another's, a second fault) | assumed |
| A short outage of a datacenter's internet side ends nothing (P23) | `line.py`. If counting as lost ended sessions and closed connections (`blip.py`), a 4 s outage would mean 317M logins, 6M to 188M copies later than 30 s, worst 240 s. As designed, outages of 4 to 15 s: at most 37M logins, and no copy later than 16 s when TCP first sends again after 0.25 s and then doubles. That figure depends on the first wait (P29): from 0.2 to 1.5 s, outages of 8 to 15 s, the worst is 28.5 s, as the 20 s timer steps in. The old connection must be kept while in line: without that, `blip.py` has 101M copies late after 8 s. An app whose old connection answers leaves the line, so the others move up. Outages of 18 and 25 s, a lost datacenter under NFR5: worst 35 and 42 s | assumed |
| A healed outage of a smaller fault holds too (P28) | `line.py`, networks that lose datacenter 1 for 18 or 25 s: 45M devices, worst copy 26 s (30 allowed); 60M, 33 s (37.5) | assumed |
| After a real loss, pushes fit NFR5 | `line.py`, for good, also with a third of the leaders replaced only after 10 or 30 s: every app on screen back in 216 s; a push leaves 20 s after its copy, plus its wait in line, at most 200 s in all; if no phone wakes, at most 195 s, since a phone has one push in line at a time. The person's leader remembers the push, so the phone it wakes is let in at once, wherever it connects. Not tested here: a server that dies with its line (next row), phones whose connection doesn't survive the outage, partial loss of packets, rows whose server restarted (the timer covers them), phones that wake late | assumed |
| A push waiting in line survives its server and its leader (R3-2, P33) | `push_line.py`: a lost datacenter with every phone in a pocket, sampled as 20,000 phones on 20 servers; one server, one leader or both die at 30, 70, 150 or 220 s, 5 runs each. `pushed` set on joining the line: up to 800 phones are never pushed when the server dies. Set once Apple or Google has the push, and queued again once the server has been silent for 3 s: none, slowest push 240 s after its copy, 244 with both dead, of the 300 allowed. The cost is a second push: 1 phone when a server dies, up to 392 when a leader does, since the next one can't know what still waits in line. A second push only wakes the phone again. Not tested: Apple or Google slow or refusing | assumed |
| A move to the second path must last (R1-3) | `perframe.py`: 40 of the 81 placements of sender's server, chat leader, person leader and recipient's server cross one given link between datacenters; a rule per frame would add 3 s to each while it is down. `links.py` always kept the move | observed |
| The timer on a slow link (R1-6) | `slow.py`, bytes acknowledged reported each second. 26 kbit/s, 256 copies of 1 KB: counting bytes handed to the socket, 5 sessions; starting over on acknowledged bytes, 1 session, 81 s. One copy of 64 KB at 10 kbit/s: never arrives, against 53 s. A link that dies ends the session 20 s after its last acknowledged byte, and a copy acknowledged by the network stack but never confirmed, 20 s after that. Not tested: loss on the link | observed |
| A replica moves or is replaced by copying a snapshot, catching up without a vote, then joining (R1-5) | [Raft](https://raft.github.io/raft.pdf), sections 6 and 7, read 12/30/26 | observed |
| 80 s to replace a dead server's replicas; no partition needs to split | (465 TB × 3 + 465 TB) ÷ (80,000 × 3) = 7.75 GB; 240,000 ÷ 2,400 = 100 a server, among the 799 others in its datacenter; 7.75 GB ÷ 100 MB/s = 78 s, a guess until Task 1 measures it. The busiest chat is a full group, 102 posts/s. Servers keep a copy of the map, so losing its group only stops moves. After a lost datacenter nothing is rebuilt elsewhere | assumed |
| One place at a time leaves a far member minutes behind; 256 past the last stored keeps up (P13) | `fanout_rate.py`, 1,024 posts in 10 s to one member, 10 ms a commit, last copy late by: one at a time, 205 s when answers take 200 ms, 82 s at 80 ms, 2.3 s at 2 ms; 256 ahead, 0.1 s, with at most 22 on the way. One in 1,000 lost: resent only after 1 s, the 99th percentile is 1.3 s late, past NFR2's 500 ms; resent as soon as the member's leader reports the gap, 0.35 s or less in 297 of 300 runs. The member's leader gone for 10 s: last 10.2 s late. By hand: 102.4 posts/s × 0.21 s = 21.5; 256 ÷ 0.21 = 1,219 places/s. Not tested: many members at once | observed |
| One fault that never heals stays within 30 s (P14, P18) | `links.py`: one awake device, one leader, six connection servers in three datacenters, 1,000 runs a fault, worst delay (the same within 0.2 s in 300 runs with every reconnect going to another datacenter): a lost copy 22.6 s; the link between leader and server, both ways or one, 4.2 s, with the connection kept; a server that hears no other server, or not this leader, 12.9 s; a dead server 15.4 s; a move 15.3 s; a leader replaced in 4 to 14 s, 0.2 s and no connection closed; an app restored with a lower attempt number, 1.4 s. The rules of checkpoint 1: a dead link or a cut-off server leaves the device silent to the end in every run. Without the silence rule: the same for a cut-off server. Closing on silence without asking the replicas: 829 of 1,000 elections close the connection. Not tested: two faults, links that come and go, and a second path that is itself down. An app without an answer or `BUSY` for 10 s changes servers (P20): 10 s, then a login; not modelled | observed |
| Closing connections on a dead link between datacenters, with no second path, misses NFR2 | P14's 2 in 9: 950M × 2/9 = 211M devices, ÷ (3 × 1.5M - 1.5M usual) = 3M logins/s = 70 s. Copies on the second path meanwhile: 9.3M × 2/9 × 1 KB × 8 = 17 Gbit/s | inferred |
| Greetings are cheap | 1,425 connection servers × 2,400 partition servers × 2 paths = 6.8M/s, 2,850/s sent by each partition server; one names every partition its server leads | inferred |
| A lost link doesn't make leaders bounce | Raft's traffic uses both paths too, and [Raft](https://raft.github.io/raft.pdf), section 6, has servers ignore vote requests while they hear a leader, read 12/30/26. Not modelled | inferred |
| One chat for two people (P1) | the name is computed from the two person IDs alone, so every device computes the same partition key and reaches the same leader; not modelled | inferred |
| A device awake on a working network has every copy within 30 s of handover (P3) | `sessions.py`, from checkpoint 1: one device, one leader, 4,000 runs, 945,871 copies, one in 25 dropped on the way out or back, one slow connect after half the moves: worst 29.6 s. Earlier rules, runs with a copy later than 30 s: ending a session without closing the connection, 2,841; any confirmation resets the timer, 2,943; a late connect replaces a newer one and leaves it open, 1,445. A copy lost twice in a row, or a connect that is slow after a loss, takes up to 51 s, which the amendment allows | observed |
| Healthy logins must go before those from lost servers (P5, P15) | `capacity.py`, two classes, with the 240 s spread: of 7.5M connects from the healthy datacenters in the first 15 s, one queue refuses 6.8M and leaves 6.0M later than 30 s; reading the session row first refuses none, and 99% of the moved are back at the same second. Reads: 317M ÷ 15 s ÷ 1,600 surviving partition servers = 13,200/s each, against 346,000 rows/s. `capacity2.py`: apps notice between 5 and 15 s (a check every 10 s, 5 s to wait). Lost servers known at 10 s: 158M moved devices pass as others, and healthy ones wait up to 75 s; known at 3 s, none. If apps notice from 0 s because connections are reset, 63M pass, and healthy ones wait up to 29 s. Its 0.75M connects/s is half of NFR2's changes; not tested: rows whose leader is still being elected | assumed |
| A linked device's key is signed by the phone, and a new phone revokes every linked device, so a `phone_key` tells an old device from a changed phone | `scoping-record.md`, Evidence, rows on the WhatsApp whitepaper, pages 5, 14, 20 and 35; not reread. A service that withholds a "saved", or lies when it first hands one over, can still ask for that message, as it can under EC3 for any message with one tick | assumed |
| 0.6 TB of waiting copies a server (R3-4) | 465 TB × 3 replicas = 1,395 TB; ÷ 2,400 = 0.58 TB. The Appendix's 465 TB for retry memory already holds its × 3, hence 0.2 TB | assumed |
| 25.3 rows a message; 1,940 servers; 3,880 at half the row rate | Appendix; (90M + 6M × 22.3) × 3 = 671M; ÷ 346,000 and ÷ 173,000 | assumed |
| A committed write is on a majority, and every later leader has it; elections need a majority | [Raft](https://raft.github.io/raft.pdf), sections 5.2 to 5.4, read 12/30/26 | observed |
| Leaders replaced in about 10 s, a third at once | none yet; Task 1's datacenter drill | assumed |
| 86,617 overwrites/s on 8 CPUs and one SSD, so 346,000 on 32 | [RocksDB benchmarks](https://github.com/facebook/rocksdb/wiki/Performance-Benchmarks), test 5, read 12/30/26; × 4 is a guess, and Raft's log isn't in it | assumed |
| RocksDB is an embedded library of sorted keys, and can rewrite files past a set age | its [overview](https://github.com/facebook/rocksdb/wiki/RocksDB-Overview) and `include/rocksdb/advanced_options.h`, `periodic_compaction_seconds`, read 12/30/26 | observed |
| TiKV is built on Raft and RocksDB and balances itself | [TiKV overview](https://docs.pingcap.com/tidb/stable/tikv-overview/), read 12/30/26 | observed |
| A copy committed while an outside owner changes can go unannounced | the new owner reads the inbox before the old one's last commit; an ownership row checked in every write would close it | inferred |
| Cassandra keeps deleted data ten days by default | [Tombstones](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/compaction/tombstones.html), read 12/30/26 | observed |
| Kafka discards old log data by time or size | [Kafka design](https://kafka.apache.org/41/design/design/), read 12/30/26 | observed |
| 44M reads/s for pointers | 0.75M connects/s (half of NFR2's changes) × 59 chats | assumed |
| 0.84 Gbit/s in a full group | 1,024 ÷ 10 s × 1,023 people, × 1 KB × 8 | inferred |
| 95M checks/s for every device | 950M ÷ 10 s | inferred |
| Google attempts high-priority pushes at once and may slow apps whose pushes show nothing | [Firebase](https://firebase.google.com/docs/cloud-messaging/android/message-priority), read 12/30/26 | observed |
| Apple calls its service best effort, may reorder, and stores one notification an app | [Apple](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns), read 12/30/26 | observed |
| A new phone can't be trusted with a delivered message; a linked device signed by the phone can | `scoping-record.md`, Evidence, rows on the WhatsApp whitepaper and Signal's post; not reread | assumed |
| 200 ms for two long legs | 2 × 20,000 km ÷ 200,000 km/s | inferred |

## Revision log

- R0: first draft. Deep dives: Chat Partition and Person Partition. Delivery capacity is 18M copies/s, above the 15.5M that scoping assumed, because NFR2's peak can follow EC5's spike.
- C1: revised to D1. P1: a chat of two is named by its sorted person IDs. P2: every final refusal is stored and uses its number; `EXPIRED` is only for a number already answered. P3: one timer a copy, `close` repeated until the connection is dropped, numbered connection attempts. P4: an `ask` goes to all the sender's devices, and `phone_key` in a tick tells a device the person already had from a changed phone. P5: only a device whose session row was open on a lost server can get `BUSY` at login. Notes taken: P6 to P12; P10 and P11 by `received` and fan-out per member, which replace `fanned_to` and raise the rows a message from 22.9 to 25.3 (2,400 servers still hold). Preferences a, b, d, e and f as answered; c, g and h unchanged. The replaced options (app-picked IDs, one timer a connection, one login queue) are in the Appendix's minor rivals, for space. To hold the word budget, the schema and the accept steps became Mermaid diagrams, each with the rows and steps it had plus these changes. No conflict with a requirement. Sections edited: Background, Estimates, Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Open Questions 1 and 3, Appendix, Evidence. Body 1,453 words, above the 1,430 aimed for; Appendix 300.
- C2: revised to D2 and the Amendment that D3 decided. P13: a chat's leader runs up to 256 places past the last one a member has stored; each copy names the member's previous place and is stored only after it. P14: servers have a second path through another datacenter, so a dead link closes nothing; a connection server that hears a leader on neither path for 10 s closes that leader's connections, unless two replicas say they're electing. Closing alone, as P14's rule reads at its simplest, would have met it for one device but made 211M reconnect at once, 70 s of logins, so a check keeps succeeding when the second path works and fails only when neither does. Notes taken: P15, servers count as lost after 3 s, the session row counts after the session has ended, and everyone can get `BUSY` once ordinary logins alone exceed the budget; P16, a copied history answers no ask; P17, `again` fills its `WANTED` row or is dropped, and every ask is confirmed; P18, `close` names its attempt, and a lower number is told the highest. The 51 s and its reading are in the Overview; reconnects go to another server; logins wait for an election. Also changed: the timer's pause covers a copy still queued at its connection server, since a window of 256 on a slow phone would otherwise end sessions for good. The replaced option (one place at a time) and a rival to the silence rule (leaders answer checks) are in the Appendix's minor rivals, for space; the Appendix lost its purging and releases lines and the confirmations figure. No conflict with a requirement. Sections edited: Background, Out of Scope, Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Alternatives Considered, Failure Modes and Observability, Appendix, Evidence. Body 1,449 words, above the 1,430 aimed for; Appendix 300.
- R1: answered round 1; all six accepted. R1-1: a random ID replaces the send number, and an app has one message on the way per chat, so numbers, `GAP`, `EXPIRED` and the last `sent` row kept for good are gone; a retry after 31 days is a new message, as "How to read the rows" says. R1-2: a connection server says when no device acknowledges anything, and then counts as lost; pushes leave through the others. R1-3: the move to the second path lasts, and "lost" means silent on both. R1-4: `unreadable` turns the row `WANTED`. R1-5: a fixed 80,000 partitions, a map, replicas replaced by snapshot. R1-6: the timer starts over on acknowledged bytes. Checkpoint 3's notes: P19 to P22 all taken; P19 is R1-3, P21 is R1-2, P22 is R1-6, and P20 is the app that changes servers after 10 s. Found while testing: a restored app has lost ticks, so it answers no ask for older messages. Reconnects go to another datacenter. New limit, now Open Question 5 and in the Overview: a fault that cuts off more than 45M devices but not a whole datacenter misses NFR2's 30 seconds. To hold the budget, several sentences moved into the diagrams, and two minor rivals left the Appendix (app-picked IDs for chats of two, one timer a connection). Sections edited: Estimates, Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Alternatives Considered, Open Questions, Work Breakdown, Appendix, Evidence. Body 1,481 words, above the 1,430 aimed for; Appendix 297. changes confirmed: R1-1, R1-2, R1-4
- C4: revised to D7 and the third Amendment (D8). P23: counting as lost ends no session. It only spreads logins and pushes that exceed the budget and leaves pushing to other servers, until the server is heard from again; a session ends by its copy's 20 s timer or a new login, as everywhere else. Added while testing it: an app told `BUSY` keeps its old connection and stays on it if it answers. Without that, an outage of 8 s, over before most of the waiting is, still left apps silent for up to 240 s. With both, outages of up to 15 s make no copy later than 16 s, and a real loss still meets NFR5's 5 minutes. The replaced option, ending sessions at once, is in the Appendix's minor rivals, in the place of sending one place at a time, whose numbers stay in Evidence. Third Amendment: the Overview gives NFR2's extra second per 2M devices, Open Question 5 is closed, `BUSY` says how long to wait, which keeps the line in order, and an `unreadable` copy falls under EC3, so the last part of the R1-4 response, that FR1 isn't met, no longer applies. Notes: P24 taken, 1,000 acknowledgements a second with 1% of apps on screen; P25 taken, the row now shows both ways to count, and the 45M and the 2M stand; P26 left out of the body as nothing needs it yet, and named in Evidence as the way out. No conflict with a requirement. Sections edited: Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Alternatives Considered, Failure Modes and Observability, Open Questions, Appendix, Evidence. The edits to Data model and storage, Chat Partition, Person Partition, Alternatives Considered and Failure Modes only shorten sentences. Body 1,468 words, above the 1,430 aimed for; Appendix 297.
- R2: answered round 2; all three accepted. R2-1: one line replaces the 240 s spread for logins and pushes. A login that finds its server full waits on its new connection, in order of arrival, healthy devices first; a push to a lost server's phone takes a place too. No clock, no turn numbers and no second handshake, and an app whose old connection answers leaves the line, so a healed fault shortens it. 45M devices are back in 27.5 s and 317M in 216, where the spread took 240 for both. `BUSY` is now only for frames, no longer for logins. R2-2: the fourth Amendment (D10). An app compares the asker's phone key with the one it encrypted for, or one kept with a tick, before it looks at who saved the message; a restored app that finds no match stays silent, and the loss is stated under Encrypting again. R2-3: an attempt is recorded once let in. Notes of D9: P27 taken, it is R2-3; P28 taken, healed 18 s and 25 s outages of 45M to 200M devices hold; P29 taken, 16 s is named in Evidence as the model's figure, with 28.5 s as the worst over other first waits. D10's note taken: backups are marked, so an app knows it was restored without the service. The replaced option is in the Appendix's minor rivals, in the place of leaders answering apps' checks. Person IDs, removals, fan-out, silent breaks, ticks and other sentences were shortened to make room. No conflict with a requirement. Sections edited: Background, Estimates, Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Alternatives Considered, Failure Modes and Observability, Open Questions, Work Breakdown, Appendix, Evidence. Body 1,481 words, above the 1,430 aimed for; Appendix 300. changes confirmed: R2-1, R2-2
- R3: answered round 3; all four accepted. R3-1: the phone an app encrypted for doesn't count when its backup held the message unsent; the figure says so, and the text names the added loss. R3-2: `pushed` is set once Apple or Google has the push, and until then the person's current leader queues it again. R3-3: Open Question 5, with what fails at 7% and at 15% less; the Overview cites it. R3-4: the three replicas are shown. Notes of D11, all taken: P30 is R3-3, and the question names the 1M connections too; P31, an app in line has its checks answered and holds its messages, so neither its check nor its 10 s clock makes it change servers; P32 is R3-1; P33 is R3-2. To make room, repeated or shortened: that a change takes a place, the next leader's repeats, the 102 posts/s of a full group (the Appendix has the 1,024 in 10 s), refusals stored under their ID (Step 2 has it), why a short outage ends no session (the Appendix's rival has it), who draws the random ID (the schema has it). No conflict with a requirement. Sections edited: Estimates, Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Open Questions, Work Breakdown, Evidence. Body 1,485 words, above the 1,430 aimed for; Appendix 300. changes confirmed: R3-1, R3-2
- editorial: adopted with corrections: R4-1, Datacenters and regions, One line: the app, not the server, holds its messages while in line. R4-2, Encrypting again, the figure's second question: the key the app encrypted for counts for a message its backup held unsent if the backup held that key too; and the paragraph under the figure: the loss is "can't show that Bob's phone is unchanged", in place of "Bob changed phones or its backup held the message unsent". Evidence, the rows "The protocol keeps every invariant" and "Each rule is needed": the new runs. Notes of D12: P34 is R4-2, P36 is R4-1. P35, fetching the device lists before a restored app sends, is left out: nobody listed it as an objection, and no requirement as amended breaks without it. A laptop linked since the backup carries the same phone key, so its ask is answered; a phone changed since falls under the loss the text states. 4,000 runs with the backup's own lists hold. Fetching them first would still spare some of that loss, so Task 5 should do it. The rest of the rewrite is as the auditor left it. No conflict with a requirement. Body 1,491 words, no change from the rewrite; Appendix 300. changes confirmed: R4-2
- E1: answered editorial check 1; E1-1 accepted, as D14 decides. Section edited: Encrypting again, the figure's second question and the paragraph under the figure, both back to the text round 4 approved. Evidence, the rows "The protocol keeps every invariant" and "Each rule is needed": back to that text too, whose runs tested this rule. R4-1's edit and the rest of the adopted text stay. This corrects the `editorial:` entry and the R4-2 response. P34 is withdrawn: a key in a backup isn't always older than the restore, since a second backup can hold one learned after the first restore; R4-2 is now closed by stating the loss. On P35, fresh device lists don't make a restored app's sending safe: with them it encrypts an "unsent" message for whoever holds the number now, and only an honest service that still remembers the message's ID, for 31 days, drops that copy. So "Task 5 should do it" no longer stands. Left for Task 5: what a restored app may send again by itself, and when it asks Alice first; and the mark that a backup held a message unsent has to stay with it in later backups. No conflict with a requirement. Body 1,493 words, above the 1,430 aimed for, from 1,491; Appendix 300. changes confirmed: E1-1
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 of 1,500 words, from 1,493. Edited: Overview, the `*Diagram:` line only. The legend leaves out the thin and dashed arrows, which the picture labels itself.
- E2: answered editorial check 2, which listed no objection; D16 reopens it for its residual risk. Section edited: Encrypting again, the figure only: one new box, "Held unsent by a backup", with a dotted arrow to the question that uses the mark. It says that every later backup and restore keeps the mark, even once the message is sent, and what a second restore could do without it (EC3). It is in the figure because the rule it completes is there, and because the body has no words left. Evidence: one new row for it. No rule changes, and no other line above the loop's records does. No conflict with a requirement. Body 1,500 words, unchanged; Appendix 300.

## Objection responses

- R1-1 | accepted | Messages carry a random ID instead of a count (API, `sent`, Step 1), so a restored app can't reuse one, and new text gets a new place. One message on the way per chat keeps the typed order that numbers kept. The reviewer's trace now ends with the message stored; 10,000 runs with 7,154 restores hold, and the old rule fails 203 of 2,000.
- R1-2 | accepted | A server whose devices all stop acknowledging says so in its greeting after 2 s and counts as lost (Datacenters and regions), 3.25 s in and before the first apps notice at 5 s. Its devices then get `BUSY` when over budget, and healthy logins wait 0 s, not 151. Leaders in that datacenter stay, and push through the others.
- R1-3 | accepted | The figure in Person Partition says both servers move all their traffic and stay until that path falls silent; the text says only the first seconds are slow. A server counts as lost when silent for 3 s on both paths.
- R1-4 | accepted | Encrypting again, first box: the row turns `WANTED`, the window slot is freed, no tick is sent, and the message stays owed until an app of the sender's answers or the 30 days end. A second failure waits for a reconnect, so a broken app can't keep the sender's phone busy. If no app of the sender's comes back, FR1 isn't met, and no service that can't read messages can mend that (NFR4).
- R1-5 | accepted | Data model and storage: 80,000 partitions that never split, a small Raft group for the map, replicas moved or replaced by snapshot, 80 s for a dead server's (Appendix). The Store alternative says we must build this, and Task 1 holds it.
- R1-6 | accepted | The leader's timer for a copy starts over only when the device's network stack acknowledges more of the bytes queued up to that copy's end. 256 copies at 26 kbit/s take 81 s in one session; a dead link still ends it after 20 s.
- R2-1 | accepted | Datacenters and regions, One line: logins and pushes wait in one line per server, in order of arrival, on an open connection, so a device waits only for those ahead, whatever the size of the fault. `line.py`: dead servers with 45M devices, worst copy 27 s of the 30 allowed; 60M, 35 of 37.5; 100M, 54 of 57.5; a lost datacenter, 216 s of 300. The old rule fails the same check at 45M, at 240 s. Estimates shows the arithmetic, 5 + 22.5 = 27.5 s and 5 + 211 = 216 s.
- R2-2 | accepted | Encrypting again: a restored app answers when the asking device's phone key is the one it encrypted for, or one kept with a tick, and otherwise only confirms the ask. The text states what is lost: with no other app of Alice's and a changed phone, Bob may never get the message (EC3, fourth Amendment). `protocol.py` holds over 10,000 runs, and the old rule fails 16 of 2,000; the reviewer's trace now ends with the undecryptable copy read by Bob's unchanged phone.
- R2-3 | accepted | Handover: attempts are recorded once let in, so a login in line closes nothing.
- R3-1 | accepted | Encrypting again: the question in the figure now reads "the one it encrypted for (unless its backup held the message unsent)". Such a message may have been accepted and delivered before the restore, so only a phone key kept with a tick counts, and otherwise the app only confirms the ask. The text names the loss this adds. The reviewer's trace now sends nothing to the new phone; 10,000 new runs hold, and the rule without the exception fails 5 of 2,000.
- R3-2 | accepted | Data model and storage: `pushed` is "set once Apple or Google has it". One line: if the server dies first, the person's current leader queues the push again; a new leader finds the rows without the mark. `push_line.py`: setting it on joining leaves up to 800 of 20,000 phones unwoken when 1 server of 20 dies; as designed none, the slowest after 240 s of the 300 allowed.
- R3-3 | accepted | Open Question 5: whether a connection server with 1M devices takes 3,158 logins/s is assumed; at 7% less, 45M devices miss the 30 s (5 + 45 ÷ 1.79 = 30.1), and at 15% less, a lost datacenter misses the 5 minutes (5 + 316.7 ÷ 1.05 = 307). The Overview says both bounds rest on it. No spare capacity is added: it would rest on the same guess until a load test measures a server.
- R3-4 | accepted | Estimates: 465 TB, × 3 replicas ÷ 2,400 partition servers = 0.6 TB each.
- R4-1 | accepted | Datacenters and regions, One line: "its messages held" is now "the app holding its messages". The server never has them, so they don't count as delivered, and the app's 10 s clock doesn't start while it's in line.
- R4-2 | accepted | Encrypting again: for a message its backup held unsent, the phone key the app encrypted for now counts when the backup held that key too. A new phone brings a new key, so an asker with a key from the backup is on the phone Bob had before the message was accepted. A key the app first saw after the restore still doesn't count, so R3-1 stays closed. The loss is now stated as one condition: Alice's only app can't show that Bob's phone is unchanged. `protocol.py`: 10,000 new runs hold; the rule before fails 13 of 2,000, once the check expects these messages to arrive.
- E1-1 | accepted | Encrypting again: the rule round 4 approved is back, word for word, as D14 decides, in place of the condition the check proposed. For a message its backup held unsent, the key the app encrypted for never counts, whichever backup held it; only a phone key kept with a tick does. The paragraph under the figure states the loss, which is chosen: with no other app of Alice's, Bob may never get such a message, even on an unchanged phone, but Alice can see it and send it again. This is R4-2's second way out. `twice.py` plays two restores, the second backup taken before the message is sent again, while it is on the way, or once it is answered: the restored rule stays silent in all three, and R4-2's rule answers the new phone in the first. The last case holds because the "held unsent" mark stays with the message in later backups; without the mark, the app answers the new phone. `protocol.py` with this rule: 8,000 more random runs, 5,752 restores, no failure.
