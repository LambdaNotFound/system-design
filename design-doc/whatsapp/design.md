# RFC: WhatsApp

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing runs today. Phones that poll hear late; phones that wait miss what's sent over dead connections.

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
- Losing a region, with messages waiting there.

## Estimates

Loads (NFR2, EC5) and 1 KB copies are assumed, in one region.

- **Connection servers.** 950M devices ÷ 1M each; any two datacenters must hold all: 475 × 3 = 1,425.
- **Copies.** 3M messages/s × 3.1 = 9.3M/s. Clearing EC5's backlog, 60 × (90M - C), in 600 s beside that needs C = 16.6M/s. Build 18M/s: 8 minutes.
- **Waiting.** 100B messages/day × 3.1 × 5% to dead devices × 30 days × 1 KB = 465 TB: 0.6 TB on each of 2,400 partition servers (Appendix).
- **Moving a datacenter.** 317M devices noticing within 15 s, spread over 240 s, add 1.32M logins/s to the usual 1.5M: 1.41M/s per survivor. Build 1.5M/s: 99% are back in 248 s (simulated).

## Proposed Solution

### Overview

This RFC defines a relay: one leader per chat orders and stores messages; one per person keeps a copy for each device until confirmed. The first tick waits only for the chat's leader; later steps repeat until confirmed. NFR5 rests on replacing leaders fast (Open Question 2).

*Diagram: connection servers between apps, chat partitions and person partitions; sends, fan-out, copies, confirmations, ticks, pushes through Apple and Google; three datacenters.*

The deep dives are the riskiest parts: Chat Partition (order, retries, removals) and Person Partition (dying connections, true ticks).

### API

An app numbers its frames per chat and repeats each until answered.

- `send(chat, number, known, bodies)` returns the message's place in the chat: one tick (FR1). A chat of two is named by its sorted person IDs, so whoever starts opens the same one. `known` is the device-list version used per member; `bodies`, a ciphertext per device, or one for a group.
- `create(group, number, people)`, with an app-picked ID, and `change(group, number, add | remove | leave, person)` return a place too (FR2).
- `confirm(copies)` once saved, or `unreadable(copies)`; `read(chat, sender, places)` (FR5).
- `again(chat, place, device, body | declined)` answers an `ask` (EC3).
- `devices(people)`; `members(chat, place)`, up to where a removed caller left; `link`, `unlink`, `replace_phone` (FR4).

`copy`, `ticks` and `ask` arrive in windows: confirming one releases the next.

Errors: `NOT_MEMBER`, `FULL` and `TOO_LARGE` (a ciphertext over 64 KB) are final: stored, using up their number. `GAP`: send the skipped number first. `EXPIRED`: answered over 31 days ago. `BUSY`: retry later; nothing else holds up later messages.

### Data model and storage

Ordering and retries touch one chat; scanning and deleting copies, one person. Hence two partition keys, each table's first field:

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
        int number PK
        answer answer "place and last_change, or refusal"
    }
    entries {
        id chat PK
        int place PK
        time accepted_at
        id device "with its number"
        map known
        int last_change
        bytes bodies
    }
    received {
        id person PK
        id chat PK
        int place "highest stored"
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
        bool pushed "kept for the next leader"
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

Each partition has a replica in every datacenter; their leader commits a write once two hold it (the Raft algorithm), so it outlives any one (NFR1). Rows live in RocksDB, a library keeping sorted keys on local disk.

Copies expire 30 days after acceptance, `sent` rows after 31, except a device's last. Every 12 hours deleted rows are purged from files, Raft's log and snapshots; nothing is backed up (NFR4).

### Chat Partition

The leader takes a chat's frames one at a time:

```mermaid
flowchart TB
    q1(["Step 1: is (device, number)<br/>already in sent?"])
    same["Return that answer (EC1)"]
    q2(["Step 2: is number last + 1?"])
    gap["Higher: GAP<br/>Lower: EXPIRED"]
    q3(["Step 3: a member, with room,<br/>and no text over 64 KB?"])
    ref["Commit the refusal<br/>in sent, return it"]
    c["Step 4: commit entry, sent row,<br/>any member change"]
    a["Step 5: answer with its place,<br/>one tick"]
    f["Step 6: fan out per member,<br/>next once the last is stored"]
    x["Step 7: stored for all,<br/>delete the entry"]
    q1 -->|yes| same
    q1 -->|no| q2
    q2 -->|no| gap
    q2 -->|yes| q3
    q3 -->|no| ref
    q3 -->|yes| c
    c --> a --> f --> x
```

**Retries.** Step 1 precedes step 3, so a removed sender still learns an earlier message was accepted. A stored refusal can't block the next number, or be accepted later from a delayed duplicate. Step 2 keeps typed order (NFR3).

**Removals.** A change takes a place too. Fan-out goes to the members at an entry's place: nothing later reaches the removed (EC4), nothing earlier a newcomer (FR2).

**Fan-out.** It has its own budget: EC5's backlog waits in `entries`, already durable, up to 4 minutes. One member's slow partition delays nobody else. A new leader repeats what `entries` holds; `received`, committed with the copies, turns repeats away, so no deleted copy returns (NFR4).

**Pros:** one decider for order, membership and repeats. **Cons:** losing it pauses its chats about 10 s (assumed); planned restarts hand over first.

```mermaid
sequenceDiagram
    participant A as Alice's phone
    participant C as Chat's leader
    participant B as Bob's leader
    participant D as Bob's phone
    participant AL as Alice's leader
    Note over A,AL: connection servers relay between phones and leaders
    A->>C: send, number 5
    C->>C: commit entry and sent row in two datacenters
    C-->>A: place 812, one tick
    C->>B: copy of 812, with known
    B->>B: commit an inbox row per device, and received
    B-->>C: stored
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

**Handover.** Connecting commits a session; the same leader then streams the inbox and later writes, so none falls between (FR3). Apps number their attempts; only the highest stays open, so a late connect never replaces a newer one.

**Dead connections (EC2).** An app on screen checks its connection every 10 s, waits 5, then reconnects. The leader times each copy: one unconfirmed 20 s after handover, whatever else was confirmed, ends the session. It pushes, and repeats `close` until the connection is dropped, so even an app on a healthy one reconnects within the 30 s. The timer pauses only while the connection server reports the copy's own bytes moving. Phones without a session are pushed at once (FR3).

**Ticks (FR5).** Bob's leader commits "Bob saved 812" in Alice's partition, then deletes his copy. Ticks are sets: a repeat changes nothing, and "up to 812" would be false if 811 couldn't be decrypted. Alice's app keeps a tick it can't match yet (EC1), and counts, since reading can take months; `last_change` names the member list.

**Each step, lost in turn,** is repeated from the one before:

```mermaid
flowchart TB
    s1["<b>On Alice's phone, no tick</b><br/>If the datacenter is lost before the tick leaves,<br/>number 5, sent again, returns place 812"]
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

Two replicas elect leaders and continue (NFR5). A cut-off datacenter can't commit, so it gives no ticks; its connection servers close everything after 10 s without a majority. Survivors read the session row at login: only a device whose session was open on a lost server can get `BUSY`, for up to 240 s; everyone else goes straight in.

Each chat and person has a home region; two long legs cost 200 ms of NFR2's 500.

```mermaid
sequenceDiagram
    participant A as Alice's phone
    participant X as Datacenter 1
    participant Y as Datacenters 2 and 3
    participant D as Bob's phone
    A->>X: send, number 5
    X->>Y: commit
    Y-->>X: stored
    Note over X: lost or cut off before the tick leaves
    Y->>Y: elect new leaders, about 10 s
    A->>Y: send, number 5 again
    Y-->>A: place 812, one tick
    Y->>Y: fan out remaining entries again
    alt Bob's app is on screen
        D->>D: no answer to its check within 15 s
        D->>Y: connect
        Note over Y: session row says datacenter 1 held Bob's phone
        Y-->>D: BUSY if over budget, wait up to 240 s
        D->>Y: connect again
        Y->>D: every waiting copy
    else Bob's phone is in a pocket
        Y->>Y: end sessions on lost servers
        Y->>D: push, within the same 240 s
        D->>Y: connect, if it wakes
        Y->>D: every waiting copy
    end
    D->>Y: confirm, repeats included
    Y->>A: two ticks
```

### Encrypting again

A device missing from `known`, or replacing a phone with copies waiting, gets `WANTED` rows (EC3). Once no "saved" for that place is still on its way, an `ask` goes to all of Alice's devices:

```mermaid
flowchart TB
    q1(["Does this device of Alice's<br/>hold the message?"])
    wait["<b>Leave the ask</b><br/>for her other devices, until<br/>30 days after acceptance"]
    q2(["Waiting ticks taken in, has<br/>any device of Bob's saved it?"])
    enc["<b>Encrypt it again</b><br/>same place in the chat"]
    q3(["Is the asking device under<br/>the same phone as that one?"])
    no["<b>Decline</b><br/>a changed phone gets no<br/>delivered message"]
    q1 -->|no| wait
    q1 -->|yes| q2
    q2 -->|no| enc
    q2 -->|yes| q3
    q3 -->|yes| enc
    q3 -->|no| no
```

The `phone_key` her app kept with the tick settles the last question, whatever the service says now.

## Alternatives Considered

### Chat Partition

**Chosen:** One leader per chat, ticking before fan-out.

- **Write every copy, then tick.** Pro: no backlog. Con: a full group's tick waits for 1,023 partitions, and EC5 needs 90M copies/s.

### Person Partition

**Chosen:** One inbox row per device, deleted when confirmed.

- **Messages stay in the chat, with a pointer per device.** Pro: a full group's message is stored once, not 5,119 times. Con: each reconnect asks about 59 chats, 44M reads/s, or a list of changed chats, an inbox again.

### Store

**Chosen:** RocksDB under Raft, our logic inside the leader.

- **TiKV, a distributed key-value database on the same two parts.** Pro: it splits and repairs itself. Con: sessions need an owner outside it; unless every write checks ownership, copies committed while it changes sit unannounced past 30 s (NFR2).

## Failure Modes and Observability

Four modes matter:

- **A datacenter is lost.** As above; a simultaneous spike isn't covered.
- **A partition leader is slow.** It hands over once commits pass 1 s.
- **A connection server delivers nothing but answers checks.** Two late test messages get it killed within 15 s.
- **Pushes don't wake phones.** Only a trend shows: the share connecting within a minute.

Metrics that track:

- Test messages end to end; oldest waiting entry; oldest unconfirmed copy.

## Open Questions

1. **Can a server write 346,000 rows/s?** Current design: assumed. At half, 3,880 servers.
2. **Are a third of leaders replaced within 30 s?** Current design: assumed. If not, NFR5 fails.
3. **Do pushes wake phones?** Current design: assumed. If not, background phones need checks: 95M/s.
4. **Is a message 3.1 copies?** Current design: assumed. At 5.2, EC5's backlog takes 58 minutes.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Partitions | Raft, load tests (NFR1, NFR5). | none |
| 2 | Chat Partition | Places, members, fan-out (FR1, FR2, NFR3, EC1, EC4, EC5). | Task 1 |
| 3 | Person Partition | Inbox, ticks, purging (FR3, FR5, NFR4, EC2). | Task 1 |
| 4 | Connection servers | Admission, push (NFR2, NFR5). | Task 3 |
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

**Partition servers.** In a spike, 30M accepts × 3 + 18M copies ÷ 3 × 22.3 = 224M rows/s, 671M in three replicas; ÷ 346,000 a server (assumed, an 8-core benchmark × 4) = 1,940. Build 2,400.

**Retry memory.** 100B a day × 31 days × 50 B × 3 = 465 TB, 0.2 TB a server.

**Purging.** 0.6 TB every 12 hours is 14 MB/s a server.

**Full groups.** 1,024 posts in 10 s make 0.84 Gbit/s of copies from one leader, and 105,000 confirmations/s, spread across senders. Before a member's first post, and after anyone leaves, their app sends its key to up to 5,119 devices, as hidden messages first.

**Minor rivals.**

- Cassandra, a database whose replicas all accept writes: no election, but two can give out one place (NFR3).
- Kafka, a partitioned log: cheap accepts, but it discards by age, not confirmation (NFR4).
- Order by server clocks: no leader to replace, but a removal is ordered only after others' ticks (EC4).
- App-picked IDs for chats of two: one naming rule, but two first messages at once make two chats (NFR3).
- One timer a connection, reset by any confirmation: less to track, but a dropped copy waits behind confirmed ones (NFR2).
- One login queue: no session read, but 6M untouched devices wait past 30 s (NFR5).

**Linked devices.** One unseen for 30 days is unlinked, its copies deleted (FR4).

**Releases.** Restarting all connection servers in an hour adds 264,000 logins/s.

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
| Requirement rows and loads | `requirement.md`; meanings from `scoping.md`, "How to read the rows" | observed |
| About 1M connections a server; one owner per record; 98% hit rate of the write-back cache | [High Scalability, 2014](https://highscalability.com/how-whatsapp-grew-to-nearly-500-million-users-11000-cores-an/), read 12/30/26 | observed |
| 950 connection servers, 1,425 to lose a datacenter | NFR2: 950M ÷ 1M, then 475 × 3 | assumed |
| 3.1 copies a message, 1.3 devices, 59 chats a person, 5% dead devices, 1 KB, 50 B an identity | `scoping.md`, Evidence | assumed |
| 18M copies/s clears EC5 in 8.0 minutes at 3 copies (8.6 at 3.1), longest wait 4.0; 15.5M/s, scoping's figure, takes 11.5 minutes when NFR2's 3M/s follows the spike instead of the 2.3M/s scoping used | second-by-second model, `capacity.py`; no skew, no ticks queue | assumed |
| At 5.2 copies: 57.5 minutes | same model | assumed |
| 99% of 317M devices back in 248 s with 1.5M logins/s in each survivor, 252 s with 1.4M, 295 s with 1.3M | `capacity.py`: noticed evenly over 15 s, delays even over 240 s, refused ones retry after 10 to 30 s, all apps on screen, all 1.5M changes counted as logins; not tested: networks, uneven servers | assumed |
| Refusing the first wave is affordable: 317M ÷ 15 s ÷ 950 servers = 22,000 handshakes/s a server | `openssl speed` on a 2018 desktop: 22,320 X25519 operations and 27,376 P-256 signatures/s a core, so about 7,900 handshakes, 3 cores | inferred |
| The protocol keeps every invariant when messages are lost, repeated and reordered, leaders restart, members change, devices are linked and unlinked, and phones are replaced | `protocol.py`, extended for checkpoint 1: 10,000 random runs, 200,543 messages, 502,989 owed copies, no failure. Checked: shown once; owed copies arrive; typed order; nothing blocked for good; no copies for non-members; no false or lost ticks; no ticked message the service never stored; no deleted copy returns; a device there at acceptance is never declined; a changed phone never gets a message whose "saved" the service has. Not tested: Raft, disks, expiry, lying apps, and a lying service. Copies are excused when no device of the sender's holds the message any more (52,210) | observed |
| Each rule is needed | same model with one rule changed back, 2,000 runs each, runs that fail. P2: only `NOT_MEMBER` stored, 824; a refused number reused, 30. P4: any saved device makes a phone "new", 496; only the sending device asked, 74; no rule for changed phones, 214. P8: an ask may overtake a "saved", 1. P7: unmatched ticks dropped, 41. P10: no `received`, 1,547; the next copy sent before the last is stored, more than half. Older rules: member check first, 187; no gap check, 1,329; no refusals stored, 614; today's member list, more than half; copy deleted before the tick is stored, 72; "up to" ticks, 494; no `last_change`, 21; ticks taken in after encrypting again, 14 | observed |
| One chat for two people (P1) | the name is computed from the two person IDs alone, so every device computes the same partition key and reaches the same leader; not modelled | inferred |
| A device awake on a working network has every copy within 30 s of handover (P3) | `sessions.py`: one device, one leader, 4,000 runs, 945,871 copies, one in 25 dropped on the way out or back, one slow connect after half the moves: worst 29.6 s. Earlier rules, runs with a copy later than 30 s: ending a session without closing the connection, 2,841; any confirmation resets the timer, 2,943; a late connect replaces a newer one and leaves it open, 1,445. A copy lost twice in a row, or a connect that is slow after a loss, takes up to 51 s. Not tested: slow links and the pause (P6), a leader that can't reach a connection server | observed |
| Healthy devices never wait in the 240 s queue (P5) | `capacity.py`, two classes: of 7.5M connects from the healthy datacenters in the first 15 s, one queue refuses 6.8M and leaves 6.0M later than 30 s; reading the session row first refuses none, and 99% of the moved are back at the same second. Reads: 317M ÷ 15 s ÷ 1,600 surviving partition servers = 13,200/s each, against 346,000 rows/s. Its 0.75M connects/s is half of NFR2's changes; not tested: rows whose leader is still being elected | assumed |
| A linked device's key is signed by the phone, and a new phone revokes every linked device, so a `phone_key` tells an old device from a changed phone | `scoping.md`, Evidence, rows on the WhatsApp whitepaper, pages 5, 14, 20 and 35; not reread. A service that withholds a "saved", or lies when it first hands one over, can still ask for that message, as it can under EC3 for any message with one tick | assumed |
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
| 0.84 Gbit/s, 105,000 confirmations/s in a full group | 1,024 ÷ 10 s × 1,023 people, × 1 KB × 8 | inferred |
| 95M checks/s for every device | 950M ÷ 10 s | inferred |
| Google attempts high-priority pushes at once and may slow apps whose pushes show nothing | [Firebase](https://firebase.google.com/docs/cloud-messaging/android/message-priority), read 12/30/26 | observed |
| Apple calls its service best effort, may reorder, and stores one notification an app | [Apple](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns), read 12/30/26 | observed |
| A new phone can't be trusted with a delivered message; a linked device signed by the phone can | `scoping.md`, Evidence, rows on the WhatsApp whitepaper and Signal's post; not reread | assumed |
| 200 ms for two long legs | 2 × 20,000 km ÷ 200,000 km/s | inferred |

## Revision log

- R0: first draft. Deep dives: Chat Partition and Person Partition. Delivery capacity is 18M copies/s, above the 15.5M that scoping assumed, because NFR2's peak can follow EC5's spike.
- C1: revised to D1. P1: a chat of two is named by its sorted person IDs. P2: every final refusal is stored and uses its number; `EXPIRED` is only for a number already answered. P3: one timer a copy, `close` repeated until the connection is dropped, numbered connection attempts. P4: an `ask` goes to all the sender's devices, and `phone_key` in a tick tells a device the person already had from a changed phone. P5: only a device whose session row was open on a lost server can get `BUSY` at login. Notes taken: P6 to P12; P10 and P11 by `received` and fan-out per member, which replace `fanned_to` and raise the rows a message from 22.9 to 25.3 (2,400 servers still hold). Preferences a, b, d, e and f as answered; c, g and h unchanged. The replaced options (app-picked IDs, one timer a connection, one login queue) are in the Appendix's minor rivals, for space. To hold the word budget, the schema and the accept steps became Mermaid diagrams, each with the rows and steps it had plus these changes. No conflict with a requirement. Sections edited: Background, Estimates, Overview, API, Data model and storage, Chat Partition, Person Partition, Datacenters and regions, Encrypting again, Open Questions 1 and 3, Appendix, Evidence. Body 1,453 words, above the 1,430 aimed for; Appendix 300.

## Objection responses
