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

