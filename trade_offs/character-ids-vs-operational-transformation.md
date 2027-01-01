# Character IDs vs operational transformation for Google Docs

Design: [google-docs](../design_docs/google-docs/rfc.md) · Compared with: Hello Interview's [Google Docs](https://www.hellointerview.com/learn/system-design/problem-breakdowns/google-docs) · Reviewed in: rounds 1 to 4 ([ledger](../design_docs/google-docs/review-ledger.md)) · Decided: 01/01/27, as its log dates it, character IDs, by the staff engineer on the user's delegation

## Mostly the same design

In both, one server at a time is in charge of a document. Every editor of that document connects to it or through it, it puts all edits in one order, stores each before others see it, and folds old edits into a snapshot. They differ in what an edit says.

## The question

Two people edit "cat" at the same moment. Ana puts "the " in front, and Bo adds "s" at the end. Bo's app sends "insert s at position 3". By the time it is applied, position 3 is right behind Ana's "the", and the result would read "thes cat".

## The two answers

| | Operational transformation (OT) | Character IDs |
| --- | --- | --- |
| Bo sends | "s at position 3, and I had seen edit 40" | "s after the character with ID t9", the t of "cat" |
| The server | Shifts the position past every edit Bo hadn't seen: 3 becomes 7 | Finds t9, wherever it is now |
| Work for an edit | Grows with the number of edits missed | Stays the same |
| Kept in memory | The text | The text, an ID for each run of typing, and deleted characters for 30 days: 20 times the text |
| Needs one order | Yes | Yes, in this design |

Hello Interview compares OT with CRDTs, data types whose edits give the same result in any order, and picks OT for its small memory. Its requirement of at most 100 editors makes that safe. This design takes the IDs from CRDTs and keeps the single server from OT. Since the server sets the order, its IDs stay simpler than a real CRDT's.

## Where they part

**Weeks offline.** FR4 lets a person edit without a connection for up to 30 days, and NFR2 gives the merge 5 seconds for stretches of up to two days. Two busy days hold 1.15 million edits by others. With OT, each returning edit has to be shifted past all of them, or past summaries prepared in advance. With IDs, each finds its neighbour directly.

Live, the two are equal. An editor who is 200 milliseconds behind has missed a handful of edits, and shifting past five is nothing. That is the whole of Hello Interview's case, since offline editing is on its list of further topics.

**Deleted places.** Bo types inside a paragraph while Ana deletes it. With IDs the deleted characters stay as hidden markers for 30 days, so Bo's words still know where they belong (EC1). OT keeps no markers and has to guess the place from what is left.

**The price is memory and care.** An open document takes 0.45 MB on average and 4.8 GB at worst. Marker lifetimes, undo, and copies that come back after weeks each need their own rule.

## When OT is better

- Editing is live, or offline for minutes.
- Memory is the limit: many open documents for each server.
- The team uses a library. Good ones exist for both, and the choice is then mostly about the library.
- In an interview. OT takes one example to explain, and the follow-up questions are well known.

## The second difference: two servers in charge

Hello Interview spreads documents over servers by [consistent hashing](../concepts/consistent-hashing.md), and ZooKeeper holds the map. Edits go to Cassandra, ordered by a timestamp from the document's server. That works until the map changes while the old server is only slow:

```mermaid
sequenceDiagram
    participant A as Old server
    participant DB as Edit log
    participant B as New server
    A->>DB: edit 50
    Note over A: freezes
    Note over B: takes the document over<br/>and loads edits 1 to 50
    B->>DB: edit 51, from Bo
    Note over A: wakes, and still<br/>believes it is in charge
    A->>DB: edit 51, from Ana
    Note over A,B: two orders, and two groups<br/>of editors see different text
```

NFR3 asks for one order through any failure. Here each part of the documents belongs to a group of three replicas that elect a leader, and a leader that has been replaced can no longer store anything. The smaller repair in Hello Interview's design is a [conditional write](../concepts/optimistic-concurrency-control.md): "store as edit 51 only if there is no 51", and a server that fails it stops and reloads.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Folding old edits | When the last editor leaves, by the same server at low priority | Continuously, and every past minute stays readable (FR5) |
| Who may open | Out of scope | Access ends within 10 seconds of a change (NFR5) |
| Cursors | Kept in memory and sent to the others | The same |
| Many readers | Named as a further topic | Text at most 10 seconds old, through gateways, so 100,000 readers cost the document's server 150 copies (EC5) |
| Going to the right server | The first server redirects the browser | Gateways hold the connection and pass edits on |

## In an interview

Show the position problem with "cat", then OT, then one server for each document and why OT needs it. Add snapshots when the last editor leaves. If the interviewer asks about offline work, bring in IDs: "Shifting past a million edits is slow, and naming the neighbour isn't." Mention the frozen server when the talk turns to failures. It's the flaw most answers leave open.

## Check your understanding

1. Work out "cat" with both answers when Bo's edit arrives first. Do the results match?
2. Ana and Bo both type a word at the same spot. What keeps the letters from mixing in each answer?
3. A laptop returns after 29 days, and one after 31. What does this design do with each, and what would OT need to keep to do as well?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/google-docs/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own reasoning:** the two servers in charge. The article names failures and moves as hard parts of its design without giving this case.
