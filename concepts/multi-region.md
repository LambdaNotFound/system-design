# Multi-region

## What it is
A multi-region system runs in data centers hundreds or thousands of kilometers apart. The reasons are to outlive the loss of one whole region, to be close to users everywhere, or to keep some data inside a country. The hard part is data that changes: a copy far away is either late, or makes every write wait for it.

## Why it matters
Three zones in one region protect against a fire or a power cut in one of them, and not against the faults that hit all three at once: a bad change to the region's network, a failure of a shared control system, a flood. In October 2025 DynamoDB was unreachable in one AWS region for almost three hours, whichever zones its customers used [8]. A company in one region can only wait. One with a second region that nobody has tested often finds out that day that the second region reads its settings from the first.

Used in: [netflix](../design_docs/netflix/) (three control regions, any of which can start a film). Others here accept the loss of their region as a known limit: [uber](../design_docs/uber/), [whatsapp](../design_docs/whatsapp/), [url-shortener](../design_docs/url-shortener/)

## How it works
Two numbers describe the goal. The **recovery point** is how much recent data may be lost, and the **recovery time** is how long until service is back. AWS's guide orders the options by cost [1]:

| Setup | In the second region | Data lost | Back after |
|---|---|---|---|
| Backup and restore | backups only | hours | hours |
| Pilot light | live database copy, servers switched off | seconds | tens of minutes |
| Warm standby | everything, small | seconds | minutes |
| Active in both | everything, in use | none to seconds | seconds |

**What a write costs.** A round trip from Virginia to Western Europe takes 85 ms, and to Singapore 224 ms [2]. Inside a region, crossing zones takes one or two.

**Worked example.** A shop writes in Virginia, with copies in Europe and Singapore.

| Replication | A write takes | If Virginia is lost |
|---|---|---|
| Later (asynchronous), lag 1 s | 5 ms | the last second of orders is gone: at 2,000 orders/s, 2,000 orders |
| Majority of the three regions | 5 + 85 ms | nothing confirmed is lost |
| All three regions | 5 + 224 ms | nothing is lost, but losing any region stops all writes |

The majority version waits only for the nearer of the two others. That is why such systems use three regions or five, and place two of them close together. A page that makes six dependent writes pays 85 ms six times, so the work must be packed into one transaction.

**Directing users.** DNS or an address announced from everywhere sends a user to the nearest healthy region. Moving all users of a failed region takes as long as DNS answers live in caches, usually a minute or more.

## Trade-offs and variants
**Where may a row be written?** This one choice decides the rest.

| | Conflicts | A user far from the writer | Pick it when |
|---|---|---|---|
| One region writes, others read | none | slow writes, fast but older reads | reads dominate: the first step for most |
| Each row has a home region | none | fast at home, slow when traveling | users, accounts, cities: most data has a natural owner |
| Any region writes, merged later | yes: usually the last writer wins, and the other write vanishes | fast | carts, positions, presence, counters that can merge |
| Any region writes, by majority | none | every write pays a round trip between regions | small, precious data: rights, configuration, payments |

Most large systems mix them. Netflix's design here keeps film rights in a database that commits by majority across regions, and viewing positions in one where any region writes and the latest time wins. A wrong position costs a viewer some seconds, and a wrong right breaks a contract.

**Home regions are the most useful idea.** Hello Interview makes the same point with Uber: a rider in Miami never needs a driver in London, so each area's data can live near it [3]. It also limits damage, since losing a region hurts only its own users. The difficulty moves to what crosses borders: a unique username, a message between two continents, a user who emigrates.

**Spare capacity.** Two active regions that each run at 70% can't cover for each other. With two, each must stay below 50%, and with three, below 67%. Three active regions therefore cost less in idle machines than two.

**Failing over is a decision with a price.** With asynchronous copies it discards the last seconds of writes, and going back later means reconciling two histories. So many teams want a human to press the button, which sets the recovery time to a human's.

**Isolation has to be real.** A region that calls another for sign-in, flags or keys goes down with it. The test is to cut one off on purpose, during working hours, and often.

**Is it worth it?** For most products, no. Three zones already survive the common failures, and a second region doubles the cost of data and testing. Good reasons are a contract, a law, users on several continents, or an outage whose cost per hour is known and large. An intermediate step is to copy backups to another region, which protects the data for very little.

At ten times the users, independent copies of the whole system (cells), each serving a share of the users, limit the damage of any failure, including a bad deploy. Regions then hold several cells each [4].

## In real systems
- **DynamoDB global tables** let every region write. By default, regions catch up later and the last writer wins. A newer mode confirms a write only once another region has it, and needs three regions [5].
- **CockroachDB** survives a zone by default, with three copies. Asked to survive a region, it keeps five copies over three regions and accepts slower writes [6].
- **Cassandra** treats regions as data centers and can confirm a write with a majority in the local one, leaving the others to catch up [7].

## Check your understanding
1. A chat system stores each conversation in its creator's region. Two friends in Tokyo and Berlin chat. Estimate what each experiences, and propose a better rule for the home.
2. A system has a warm standby with a lag that is normally 1 second. During a traffic surge the primary region fails and the lag was 90 seconds. What does the operator have to decide, and what should have been measured?
3. Choose a write rule for each and defend it: a shopping cart, a unique email address, an account balance, a "last seen" time.

## My notes
<!-- yours -->

## Sources
1. [Disaster recovery options in the cloud](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html), Amazon Web Services, undated. Read 12/31/26.
2. [Azure network round-trip latency statistics](https://learn.microsoft.com/en-us/azure/networking/azure-network-latency), Microsoft, undated. Read 12/31/26.
3. [Networking Essentials](https://www.hellointerview.com/learn/system-design/core-concepts/networking-essentials), Hello Interview, undated. Read 12/31/26.
4. [What is a cell-based architecture?](https://docs.aws.amazon.com/wellarchitected/latest/reducing-scope-of-impact-with-cell-based-architecture/what-is-a-cell-based-architecture.html), Amazon Web Services, undated. Read 12/31/26.
5. [Global tables: How it works](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/V2globaltables_HowItWorks.html), Amazon Web Services, undated. Read 12/31/26.
6. [Multi-Region Survival Goals](https://www.cockroachlabs.com/docs/stable/multiregion-survival-goals), Cockroach Labs, undated. Read 12/31/26.
7. [Cassandra: Dynamo](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html), Apache Cassandra, undated. Read 12/31/26.
8. [Summary of the Amazon DynamoDB Service Disruption in the Northern Virginia Region](https://aws.amazon.com/message/101925/), Amazon Web Services, 2025. Read 12/31/26.
