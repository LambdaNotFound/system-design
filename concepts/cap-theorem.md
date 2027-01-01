# CAP theorem

## What it is
The CAP theorem says that when the network splits a replicated store into parts that can't talk, the store can't both answer every request and behave as if there were one up-to-date copy. During a split each operation is either refused (consistency kept) or answered from what the local part knows (availability kept). Without a split, CAP forbids nothing.

## Why it matters
Two data centers hold copies of a seat map and the link between them fails. A fan in the east and a fan in the west both ask for seat 12. If both sides answer, the seat is sold twice. If the west refuses, its fans see an error although its servers and its copy of the data are healthy. No product avoids this choice. One that is made in advance, per operation, is a design. One that isn't shows up as a surprise in an outage.

Used in: [rate-limiter](../design_docs/rate-limiter/) (availability: a gateway cut off from the shared counts uses its own), [yelp](../design_docs/yelp/) (pages keep opening from copies, and mark the author's own review as possibly outdated), [google-docs](../design_docs/google-docs/) and [whatsapp](../design_docs/whatsapp/) (consistency: a write needs two of three zones), [netflix](../design_docs/netflix/) (each region keeps playing on its own)

## How it works
The three letters have narrow meanings in the proof [1]:

- **Consistency** is linearizability: once one client has seen a value, no later read returns an older one. It isn't the C in ACID, which is about a transaction keeping the data's own rules [2].
- **Availability** means every request to a working node gets a real answer. An error doesn't count, and there's no allowance for "99.99% of the time".
- **Partition tolerance** means the above has to hold while messages between nodes are lost.

Networks do lose messages, so P isn't a choice. "Pick two of three" misleads for that reason, as its author later wrote: the real choice is between C and A, it's made only during a partition, and it can differ for each operation [3].

**The argument in three steps.** Nodes East and West hold `x = 0`, and the link is down.

```mermaid
sequenceDiagram
    participant A as Client A
    participant E as East
    participant W as West
    participant B as Client B
    A->>E: write x = 1
    E--xW: copy lost
    E-->>A: done
    B->>W: read x
    Note over W: 0 would be wrong, and 1 is unknown.<br/>Answer 0 (keep A), or refuse (keep C).
```

East could have protected consistency by refusing client A's write instead. Either way, somebody is refused, or somebody gets a wrong answer.

**With a majority,** the refusal is confined to the smaller side. Of three copies in three zones, two can still confirm writes, so only clients stuck with the third are turned away. Since a load balancer can send those clients to the other zones, a "consistent" system may look fully available from outside. That's why three zones with majority writes is a common default, and why an outage of two zones stops it.

## Trade-offs and variants
**The split is rare, and the delay is daily.** Abadi's extension, PACELC, adds the other half: if Partitioned, choose Availability or Consistency; Else choose Latency or Consistency [4]. Even on a good day a consistent write waits for another machine: about a millisecond between zones, 60 to 150 ms between continents. Many stores that weaken consistency do so for this daily latency and not for the rare split.

| Choice | On a split | On a good day | Pick it when |
|---|---|---|---|
| Consistent in both (PC/EC) | the minority side refuses | writes wait for a majority | money, stock, seats, permissions, and anything that must not happen twice |
| Available, fast (PA/EL) | both sides answer, then merge | writes and reads stay local | feeds, carts, view counts, presence |
| Available on a split only (PA/EC) | both sides answer | writes wait for a copy | the data should be right, and serving something beats serving nothing |

**The question is per operation.** One product holds several answers. Ticket sales refuse when unsure, while the event page shows a copy that may be a minute old. Hello Interview's advice is the same: ask whether it would be harmful for users to briefly see old data, for each feature [5].

**Choosing availability creates work.** Someone must decide what happens when the sides meet again: keep the latest write and lose the other, merge (a union of two carts), or settle the difference in the real world, as a bank does with an overdraft fee. A design that says "eventually consistent" and doesn't name its merge rule isn't finished.

**Labels mislead.** Calling a product "CP" or "AP" hides its settings. Many databases are neither under the strict definitions: a single-leader database whose clients can't reach the leader isn't available, and if its replicas serve reads, it isn't linearizable either [2].

At ten times the size, splits stop being rare: more machines, racks and links mean that some part is always cut off or slow. A very slow link and a dead one look the same until a timeout decides, so the timeout is where the choice between C and A is really made.

## In real systems
- **Google Spanner** picks consistency and then buys availability with Google's private network. Brewer calls it "effectively CA": technically CP, with partitions so rare that users can ignore them [6].
- **Dynamo**, which ran Amazon's carts, picks availability. Every write is accepted, conflicting versions are kept, and the application merges them [7].
- **A cash machine** that loses its link to the bank still pays out, up to a limit, and the bank settles any overdraft afterwards. Brewer uses it to show that even banking often chooses availability and then compensates [3].

## Check your understanding
1. A document editor commits with 2 of 3 zones, and one zone loses its links to the others. Describe what an editor whose connection ends in that zone sees, and what the other two zones do.
2. A "like" button and a "transfer money" button use the same database. Give each its choice during a split, its merge rule if it has one, and its cost on a day without splits.
3. A vendor claims its database is "CA, so it's both consistent and available". What question exposes the claim, and under what conditions could it be true in practice?

## My notes
<!-- yours -->

## Sources
1. [Perspectives on the CAP Theorem](https://groups.csail.mit.edu/tds/papers/Gilbert/Brewer2.pdf), Gilbert and Lynch, 2012. Read 12/31/26.
2. [Please stop calling databases CP or AP](https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html), Martin Kleppmann, 2015. Read 12/31/26.
3. [CAP Twelve Years Later: How the "Rules" Have Changed](https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/), Eric Brewer, 2012. Read 12/31/26.
4. [Consistency Tradeoffs in Modern Distributed Database System Design](https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf), Daniel Abadi, 2012. Read 12/31/26.
5. [CAP Theorem](https://www.hellointerview.com/learn/system-design/core-concepts/cap-theorem), Hello Interview, undated. Read 12/31/26.
6. [Spanner, TrueTime and the CAP Theorem](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/45855.pdf), Eric Brewer, Google, 2017. Read 12/31/26.
7. [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf), DeCandia et al., Amazon, 2007. Read 12/31/26.
