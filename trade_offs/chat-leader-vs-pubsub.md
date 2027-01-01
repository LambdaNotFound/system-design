# One leader per chat vs publish-subscribe for WhatsApp

Design: [whatsapp](../design_docs/whatsapp/rfc.md) · Compared with: Hello Interview's [WhatsApp](https://www.hellointerview.com/learn/system-design/problem-breakdowns/whatsapp) · Reviewed in: rounds 1 to 4 ([ledger](../design_docs/whatsapp/review-ledger.md)) · Decided: 12/30/26, a leader per chat, by the persona standing in for the user

## The question

Ana's phone is connected to one server and Bo's to another. A message has to cross over, survive any crash on the way, and land in the same place in both chats.

## The two answers

| | Hello Interview | This design |
| --- | --- | --- |
| Who accepts a message | Any chat server | The one leader of that chat |
| Stored in | DynamoDB: a message, and an inbox entry for each recipient's device | The leader's own log, copied to two of three datacenters before the sender sees a tick |
| Crosses over by | Redis publish-subscribe, one channel for each user, which may drop it | The leader of each recipient's own partition, which repeats until confirmed |
| A dropped message is found by | A number in each heartbeat that says how many there should be | The step before, which hasn't been confirmed |
| Order in a chat | By the time each server stamped | The place the leader gave it |

Both share the part that matters most: **store first, push second.** The live push may fail because an inbox entry stays until the device confirms. Hello Interview's design loses no message either.

## Where they part

Without a single decider for each chat, two servers can act on the same group at once:

```mermaid
sequenceDiagram
    participant B as Bo
    participant S1 as Server 1
    participant DB as Database
    participant S2 as Server 2
    participant C as Cy
    B->>S1: message to the group
    S1->>DB: who is in it?
    DB-->>S1: Ana, Bo, Cy
    C->>S2: remove Ana
    S2->>DB: remove Ana
    S2-->>C: done
    S1->>DB: inbox entries for Ana and Cy
    Note over DB: Ana gets a message accepted<br/>after her removal was confirmed
```

EC4 forbids that: once a removal is confirmed, no later message reaches the person. Three more rows lean the same way:

- **One order on every device (NFR3).** Server clocks differ by milliseconds, so an answer can sort above its question. Hello Interview accepts that and says that users do too.
- **No repeats, even 30 days later (EC1).** Something has to remember each message ID and compare it in the step that accepts.
- **Ticks that are never wrong (FR5).** "Everyone has it" needs a fixed list of who everyone was.

Each is easy for one leader that handles a chat's events in turn, and a race for many servers.

**The cost is large.** This design runs its own storage: 80,000 partitions with three copies each on 2,400 servers, with leader elections, repairs and moves to build. Losing a leader pauses its chats for about 10 seconds. Hello Interview leaves all of that to DynamoDB and runs nothing with state but connections.

**There's a step in between.** Keep DynamoDB, and give each chat a row with a counter and the member list. Accepting a message becomes a conditional write on that row: next number, membership unchanged. One chat sees a few messages a second, far below what one row can take. It gives order and removals without a storage system of one's own, for one more write on each message.

## When publish-subscribe is better

- No promise about exact order or about the moment of a removal. Most chat products live with both.
- A small team, or a load such as Hello Interview's 40,000 messages a second, against 3 million here.
- Anything that may be lost: typing signs, "online" dots, "last seen". Those suit publish-subscribe even beside a leader.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Photos and video | Uploaded straight to object storage with a signed link; the message carries a pointer | Out of scope, and the message carries a pointer |
| Last seen | Time of the last disconnect, plus a question to the live server | Out of scope |
| Encryption | Left aside with the rest of security | End to end, so one copy is encrypted for each device and the server can't read or merge them (NFR4) |
| Dead connection | Heartbeats every 10 to 30 seconds | Checks on every part of the path, and a push to wake the phone (EC2) |
| Group size | 100 | 1,024, up to 5,119 devices |
| A lost datacenter | Not covered | Everyone back within 5 minutes (NFR5) |

Media is a core requirement in Hello Interview's version and worth a minute in any interview. The signed-link upload is a standard answer, and this design doesn't teach it.

## In an interview

Draw Hello Interview's answer: chat servers, inbox by device, publish-subscribe by user, heartbeats that carry a sequence number. Say early that the inbox makes the push safe to lose. If asked about order, give the timestamp answer and its flaw, then the numbered chat row. A leader per chat is worth naming, and too much to build on a whiteboard.

## Check your understanding

1. In the race above, would it help if server 1 read the member list after writing the message? Find the order of events that still breaks.
2. Redis drops one message, and the chat then goes quiet. After how long does each design notice, and what does noticing cost for 200 million connected users?
3. Why one channel for each user and not for each chat? At which group size does the answer change?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/whatsapp/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own reasoning:** the race between a message and a removal in the stateless design, which the article doesn't discuss, and the design in between.
