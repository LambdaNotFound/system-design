# Scoping record: Distributed Cache

Mode: interview
Origin: scope-problem 12/29/26
Frame: 12/29/26
Grounded: 12/29/26
Exit check: 12/29/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26

The interview's answers come from a persona, at the user's request on 12/29/26. They are not the user's approval. The same day the user left the questions that shape the system to the persona ("let the staff engineer persona to make a call for these design questions"), so those are recorded as the persona's decisions at the user's request, not as the user's answers. Later on 12/29/26 the user handed over signing as well ("let the persona sign the requierments too"), and the persona signed the doc on 12/30/26 (SO1). The user has not reviewed or approved it. Building the core in Rust stays the user's to say.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: whether values may be lost and old values seen, what callers and operators do, the popular missing key, the boundary | done |
| 2 | Scale, failure and correctness: the load, the origin's limit while machines or a zone are lost, what a failure costs each promise | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases that make the cut, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| The null option | settled: the origins can't carry the reads, and one machine as the cache fails as a whole (F6, F7) | Problem Statement |
| Who it serves | settled: other teams' services, the owners of the origins behind them, and the operators (F2) | Problem Statement; FR1, FR4 |
| Done means | settled: each of the six checks has a row (F3) | NFR1, NFR2, NFR4, FR3, FR4, EC1, EC2 |
| Scale | settled: a peak of 10 million calls a second over 10 TB, growth met by adding machines (2.1) | NFR1; Problem Statement |
| Correctness bar | settled: values may vanish (1.9), an old value may show for 1 second (1.10) and never comes back after that (2.10, 2.11, 1.12) | FR2, NFR3, EC3, EC4 |
| Failure behavior | settled: twice the normal reads at most for any origin, and calls work again within 10 seconds of losing a machine or a zone (2.4, 2.9, 3.1) | NFR2, NFR4, NFR5, EC3 |
| The boundary | settled (1.5, 1.7, 2.12) | `Out of scope:` line |
| Imposed constraints | settled: no existing cache product inside it, by the persona (F4, 1.6); no deadline | LLD1 |
| Why now | collapsed: a design exercise with no live system (F4) | |
| Existing state | collapsed: greenfield, nothing to migrate; the cache starts empty | |
| Blast radius | collapsed: greenfield; the callers are other teams' services in one company, and the origins behind them (F2) | |
| Operations | collapsed: left to the RFC's Failure Modes; default metrics are the hit rate, the origin's reads, p99 latency and "unavailable" answers per machine, and how long a change takes to reach every copy, with an alert when origin reads near their limit | |

Left to the design, each with its default:

- sizes: a key up to 250 bytes and a value up to 1 MB, larger ones refused
- a bar for stores and deletes: none set; the design proposes one (2.3)
- "unavailable" on an overwrite or a delete means "unknown": the caller retries with a delete, which is safe to repeat (2.3)
- what callers agree to: on "unavailable", fail or leave the data out rather than read the origin (1.2); commit a change before deleting the key, and fetch from a copy of the origin that has it (1.12); store a short-lived "nothing there" value when the origin has nothing (1.1)
- refreshing a popular value shortly before its lifetime ends, so that waiting is rare (1.11)
- help for values that end together: the caller varies lifetimes (2.8)
- how soon one planned step or repair is done and the next is safe: every machine restarted within 48 hours, about 7 minutes each for 400 machines (2.5, 3.8)
- how the cache knows an origin's normal reads (3.6)
- which values get a second copy: all of them, or only the most read (2.9), which NFR2 judges for each origin, so an origin with a high hit rate can leave out very little (final check 2)
- who decides that a machine is lost, without that decider being able to silence the cache (2.11, 3.1)
- what a full or slow origin does with the excess when the cache is empty: the origin's own limit (2.12)
- the window for EC2's 1 in 1,000: an hour, on one full machine (reader test)
- how two services avoid using the same key: each puts its own name in front (reader test)
- how callers retry "unavailable": NFR1's load counts no retries (3.8)
- the number of caller machines: 5,000 is the persona's guess (3.8)
- two huge machines as an alternative, which NFR4 rejects (3.1); a comparison with Redis Cluster and Memcached is welcome (F4)

Agreed, with no row of its own: NFR4's 10 seconds start at the fault, not when it is noticed (sweep); NFR2's "never" means in any second, or in any minute for an origin with only a few reads a second (sweep); planned work is not a loss, and it hands a machine's values to others in its zone before it stops (S6); EC1's 10 seconds don't start again when the hot key itself knocks a machine over (S8); a waiting reader is one whose key a caller has already been sent to fetch, so a lost machine's keys aren't excused by calling them missing (S9).

What to watch in the design, from the persona at sign-off (SO1):

- who decides that a machine is lost: a cut-off machine must have stopped answering before anyone confirms a change without it, and losing the decider must not silence the cache
- extra copies of a hot key: each must learn of a delete within 1 second
- what waits for the second zone: overwrites and deletes do, refills don't (2.10)
- spare capacity: after a zone loss the machines left carry 1.5 times their load inside NFR1
- two deep dives for three hard parts: the hot key with the rule on who may fetch, then loss, moves and freshness together, since they share one mechanism

Out, and not named in the doc: fetching many keys in one call, carrying database changes to the cache, hot writes to one key, emptying the cache or dropping keys in bulk, and data where a one second old answer is unsafe, such as permissions and balances (1.7).

## Evidence

Pages were read on 12/29/26.

- [1] [Slack's Incident on 2-22-22](https://slack.engineering/slacks-incident-on-2-22-22/), Slack Engineering, 2022
- [2] [A decade of major cache incidents at Twitter](https://danluu.com/cache-incidents/), Dan Luu
- [3] [Lecture notes on Scaling Memcache at Facebook](https://pdos.csail.mit.edu/6.824/notes/l-memcached.txt) and their [FAQ](https://pdos.csail.mit.edu/6.824/papers/memcache-faq.txt), MIT 6.5840
- [4] [Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/), Meta Engineering, 2022
- [5] [Redis cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/), Redis: the parts on write safety, availability and performance
- [6] [Distributed Cache problem breakdown](https://www.hellointerview.com/learn/system-design/problem-breakdowns/distributed-cache), Hello Interview. The requirements are free to read; the design is behind a paywall and was not read.
- [7] [Twitter cache trace statistics, March 2020](https://raw.githubusercontent.com/twitter/cache-trace/master/stat/2020Mar.md)
- [8] [Redis benchmark](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/), Redis
- [9] [Scaling Memcache at Facebook](https://pdos.csail.mit.edu/6.824/papers/memcache-fb.pdf), Nishtala et al., NSDI 2013: pages 388 and 389 read
- [10] [A large scale analysis of hundreds of in-memory cache clusters at Twitter](https://junchengyang.com/publication/osdi20-twemcache.pdf), Yang et al., OSDI 2020: sections 1 and 4 read in part
- [11] [EC2 U7i machines](https://aws.amazon.com/ec2/instance-types/u7i), AWS, read by the persona
- [12] [MICA](https://www.usenix.org/conference/nsdi14/technical-sessions/presentation/lim), Lim et al., NSDI 2014: an extract of the abstract, read by the persona
- [13] [EC2 R7g machines](https://aws.amazon.com/ec2/instance-types/r7g/), AWS, read by the persona
- [14] [Memcached meta commands](https://docs.memcached.org/protocols/meta/), Memcached: an extract, read by the persona

| Claim | Source | Label |
| --- | --- | --- |
| At 95% hits, 9.1M gets a second leave 455,000 for the origin; losing every entry sends it all 9.1M, 20 times as many | arithmetic on the persona's load | inferred |
| 300M daily users x 40 requests x 24 keys, times 3 at peak, is 10M calls a second: 9.1M gets, 455,000 refills and 455,000 updates or deletes | the persona's dump | assumed |
| 10 billion entries of 1 KB is 10 TB, one copy | the persona's dump | assumed |
| Refilling 10 TB at 455,000 reads a second of 1 KB takes about 6 hours; the popular part returns sooner | arithmetic | inferred |
| Losing 1 of 200 machines raises misses from 5% to about 5.5%, and losing a third raises them to about 37%, 7 times normal | arithmetic | inferred |
| Going from 200 to 201 machines with hash(key) mod N moves 99.5% of keys: one key in 201 stays | arithmetic | inferred |
| In 24 parallel reads, 11% touch one dead machine of 200, and 21% meet at least one read slower than the p99 | arithmetic | inferred |
| Slack's 2022 outage came from replacing cache nodes in 25% steps at peak; the database timed out, so the cache could not refill, and it did not recover until traffic was throttled | [1] | observed |
| Slack empties a cache node that left and came back before using it, "to avoid inconsistent data" | [1] | observed |
| In Twitter's April 2018 outage hot keys filled 1 Gbit network cards; the detector sampled 1% of requests, too few to notice large values soon enough | [2] | observed |
| At Facebook the cache protects the databases rather than saving user-visible delay; at a 99% hit rate, one point lost doubles the database's load | [3] | observed |
| At Facebook data old by a few seconds is fine, and data old by hours is not | [3], the FAQ | observed |
| A slow reader can store an old value after the key was changed and deleted, and it then stays indefinitely | [3], [4] | observed |
| Facebook's lease, a token given with a miss, both rejects such a late store and lets one caller at a time refetch a popular key; peak database queries fell from 17,000 to 1,300 a second on the keys studied | [9], page 388 | observed |
| Facebook did not let its databases absorb a failed cache server's misses: a pool of about 1% spare servers took them | [9], page 389; [3] | observed |
| One memcached server answers about 500,000 requests a second in the paper's example, and about 1 million in the notes | [9], page 389; [3] | observed |
| One Redis process does 72,000 to 180,000 SETs a second, one command at a time, and 1.5M SETs or 1.8M GETs in batches of 16 | [8] | observed |
| Redis Cluster copies writes without waiting, so confirmed writes can be lost when a node fails | [5] | observed |
| Over Twitter's 53 clusters with figures, the median miss ratio is 3.75%, the median value 224 bytes and the mean of the values about 2.8 KB; 31 of 51 have a Zipf exponent above 1.0 | [7] | observed |
| More than 35% of Twitter's clusters are write-heavy, over 30% writes | [10] | observed |
| 66% of Twitter's clusters have a mean lifetime of 12 hours or less, and fewer than 25% have one over two days | [10] | observed |
| The usual interview scope is get, set and delete, an expiry, LRU eviction, 1 TB, 100,000 requests a second and under 10 ms | [6] | observed |
| One rented machine can hold the data and carry the load: 13.2 TB and up to 35 TB of memory, and 100 Gbit a second against 73 of reads | [11], arithmetic | observed |
| A research store reports 65.6 to 76.9 million operations a second on one machine; the abstract gives no value size | [12] | observed |
| The largest machine in AWS's ordinary memory family has a 30 Gbit card; 500,000 reads a second of 10 KB is 40 Gbit | [13], arithmetic | observed |
| If callers go to the origin until they stop using a dead machine, that machine may hold at most 1/19 of the cached reads for the origin to stay under twice normal | arithmetic (F7) | inferred |
| Copying 10 TB to a replacement takes about 49 minutes at 27 Gbit a second; 50 GB takes about 40 seconds at 10 | arithmetic (F7) | inferred |
| In Slack's outage the replacement nodes were empty, so callers got true misses, not errors | [1] | observed |
| Stock Memcached lets one client refill a missing value while others are told to wait, and can refuse a late store | [14] | observed |
| About 9,100 fetches are in progress at any moment: 455,000 a second of 20 ms each | arithmetic; the 20 ms is the persona's | inferred |
| A full 10 TB turns over in about 6 hours or more: only the 455,000 refills a second need new room | arithmetic (2.7) | inferred |
| In a minute at most 546M of 10 billion values are read, 5.5%, so dropping at random hits a recently read value about 1 to 5 times in 100 | arithmetic (2.7); the 1 is a guess about skew | inferred |
| For an origin at 95% hits, values that get up to 15.8% of its reads can go without a second copy and a zone loss still stays under twice normal; at 99% hits it is about 3% | arithmetic (2.9, final check 2): 5.3% and 1.01%, each divided by a third | inferred |
| After a zone loss the machines left carry 1.5 times their usual load | arithmetic (2.9) | inferred |
| The hot key is 500,000 of 10M calls, 5% | arithmetic | inferred |
| Copies that lag 10 ms lose about 23 deletes with one machine of 200 and about 1,500 with a third of them | arithmetic; the 10 ms is the persona's | inferred |
| url-shortener needs its caches to answer 88% of opens, and its store reads grow from 68,000 to 242,000 a second when a zone's caches come back empty | `design_docs/url-shortener/rfc.md:67`, `:238` | observed |
| url-shortener considered a sharded, replicated Redis cache and noted that one flooded key limits a shard | `design_docs/url-shortener/rfc.md:229` | observed |
| yelp caches a page for 5 seconds to survive 1,000 views a second of one business | `design_docs/yelp/rfc.md:246` | observed |
| No concept note covers caching, consistent hashing or cache replication; database-types only lists Redis and Memcached as mostly caches | `concepts/database-types.md:63` | observed |

## Open questions

The rows owned by the persona are its decisions, made at the user's request, with what the other choice would have meant. The most consequential come first. The user owns one row, on Rust.

| Question | Owner | Default |
| --- | --- | --- |
| When a machine is lost, may the values it held be lost too (1.9)? | persona | Decided: yes, it is a cache. No would have meant an in-memory database that waits for a second zone on every store and refuses stores when full |
| May a reader see an old value after a confirmed change (1.10), and may a failure bring one back (2.10, 2.11)? | persona | Decided: for up to 1 second, and never after that. A strict "never" would have let one unreachable copy stall every change to its keys; allowing it after failures would have let deleted data show again for up to a day |
| Is an empty cache covered, on the first day or after a failure of everything (2.12)? | persona | Decided: no, and it is the highest risk (SO1): the origins get up to 20 times their reads, and only their own limits help. Yes would have meant the cache limiting reads for each origin, with settings that can cause an outage themselves |
| What size is it designed for (F5, 2.1)? | persona | Decided: 10 million calls a second, 10 TB and 95% hits, all assumed. The usual 100,000 and 1 TB [6] would have made a hot key harmless and one server enough for the traffic |
| Must the cache survive the loss of a zone (2.9)? | persona | Decided: yes, within 10 seconds, at close to twice the memory. No would have meant an origin flood, or about 2 hours of failures, when a zone goes |
| Who reads the origin when a key is missing, and what do the others get (1.2, 1.3, 1.11)? | persona | Decided: one caller at a time, while the others wait for the value or "unavailable", which sends nobody to the origin. Nothing enforces that on callers. Giving the others the old value would have let deleted data show while an origin is slow |
| May Redis or Memcached run inside it (1.6)? | persona | Decided: no, because the goal is learning. Yes would have meant an RFC about routing, copies and recovery around a bought store |
| Should the cache's core be built in Rust later (1.8)? | user | Yes: one core mechanism, after the design is approved |
| Are the guessed numbers right: 2 ms, 100 ms, 1 second for freshness and for the next caller, twice the normal reads, 2% of calls, 10 seconds, 99.99%, 1 in 10,000 for planned work, 24 hours, 10 minutes between losses, the 10 KB hot value and 1 in 1,000 (F3, 2.3, 2.7, 3.1, 3.7)? | persona | As the doc says, each covered by an `(assumed)` tag |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| distributed-cache | all | design | none | `/new-design distributed-cache` |

## Reader test

**12/30/26, phase 5.** A fresh reader with only the doc was asked ten builder's questions: a missing key with 10,000 waiting readers, what "unavailable" allows, a lost zone, a slow machine, a delete just before a crash, two huge machines, the hot key, full memory, an upgrade of every machine, and an empty first day. It reported that its session had also loaded the repository's CLAUDE.md and a memory index, neither of which says anything about this cache.

- **Right:** all ten, each from the row meant to answer it. It worked out by itself that a delete has to be on a second machine before it is confirmed, that nearly every value needs a copy in another zone, and that NFR4's 2% rules out two huge machines.
- **Contradictions:** five, put to the persona in the sweep as C20 to C24.
- **Fixed as wording:** FR2, the cache drops a value sooner "only" for two reasons, but a caller can always delete it.
- **Left to the design:** how the cache knows an origin's normal reads; the window for EC2's 1 in 1,000, and that "full" means one machine's memory; the tolerance on lifetimes when clocks differ; keeping two services from using the same key; more than one hot key at a time.
- **Already there:** what "unavailable" means for a store or a delete, the largest value, what callers agree to, and who fills an empty cache.

**12/30/26, final check 1.** A second fresh reader, given only the doc's path, read the humanized text and would have built a sound cache from it: copies in two zones, changes confirmed on both, cut-off machines that stop themselves, a token with each miss.

- **Contradictions:** two went to the persona as C25 and C26. Two needed no change: whether freshness must survive a second loss is answered by the out of scope line, and a returning machine's old copy is not what NFR3's exception for a later fetch is about.
- **Left to the design:** which keys may get a second caller after a loss (only those whose machine was lost, once); storing a key without a miss first is allowed, and the later store to arrive wins (1.1); a cut-off machine or zone counts as a loss; planned work waits while a zone is out or a machine is being replaced; an existing coordination service may be used, since LLD1 rules out cache products only; values are kept in memory, with local flash as an alternative to weigh.
- **No change:** both readers noted that rebuilding a lost machine's copies within 10 minutes shows only in the out of scope line, and both derived it. Both asked what `(assumed)` means: it is this repository's tag for a claim nobody has verified.

**12/30/26, final check 2.** A third fresh reader, given only the doc's path, found no contradiction that needs a decision, and would have built the same cache as the one before.

- **Fixed as wording:** FR4 says "the work itself", so that a loss during planned work isn't counted against its 1 in 10,000 (S2); EC1's `(assumed)` moved to the end, so that it covers the 10 seconds too.
- **No change:** FR3 names NFR5 as a rule it relaxes, and NFR5 keeps the 100 ms for the waiting readers in its own words; FR4 against the out of scope line, since planned work is not a loss (S6); FR2 against EC3, since a cut-off counts as a loss.
- **New for the design:** NFR2 holds for each origin, so an origin at 99% hits doubles its reads when 1% of its cached reads are lost. The persona's 15.8% holds only at 95%. Added to the evidence and to the list above.
- **Left to the design:** NFR4 sets no share of calls for a lost zone, only the 10 seconds; 10 TB is the live data to hold; whether a longer lifetime is refused or cut to 24 hours (refused).
- The two readers have used up the final checks. These last edits changed wording, not a requirement, and the persona read the final text before signing.

## Conflicts

The decisions here are the persona's, at the user's request.

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | F1, the sources | "More data and traffic than one machine can" is false: one rented machine holds 13.2 TB and carries 100 Gbit a second, against 10 TB and 73 | claim the size; or claim what losing the one machine does (F7) | The Problem Statement rests on the loss | 12/29/26 |
| C2 | The dump's "or get the old value", FR2, NFR3 | Readers waiting on a popular key would get expired or deleted values | wait; get the old value; or let each caller choose (1.11) | They wait, then get the value or "unavailable" | 12/29/26 |
| C3 | 1.2 as first asked, FR3 | If "unavailable" lets a caller read the origin, 10,000 waiting callers do, and that is the stampede again | the caller decides; or only "not found" sends a caller (round 1) | Only "not found" sends a caller to the origin | 12/29/26 |
| C4 | The dump's accepted late store, NFR3 | A slow caller can put an old value back for up to 24 hours | refuse it; or accept it until the lifetime ends (1.12) | Refused, as EC4 | 12/29/26 |
| C5 | The dump's accepted lost deletes, NFR3 | A machine that dies just after confirming a delete brings the old value back for up to 24 hours | accept; confirm only what a loss can't undo; or shorten lifetimes (2.10) | Confirm only what a loss can't undo, for overwrites and deletes, not refills | 12/30/26 |
| C6 | The dump's "answering over refusing", NFR3 | A machine cut off from the rest can't know what changed | stop within 1 second; or go on answering (2.11) | It stops, as EC3 | 12/30/26 |
| C7 | NFR2, "unavailable" | Refusing a third of the keys for hours after a zone loss protects the origins and passes | none open: a recovery time was missing (2.4) | NFR4: 10 seconds | 12/30/26 |
| C8 | NFR2 as first drafted | "Normal" had no number and "the origin" hid that there are many | none open (round 2) | 455,000 a second is named, and the limit holds for each origin | 12/30/26 |
| C9 | EC2, sound designs | "Less likely to be read" can't be failed; "never while one unread for an hour remains" fails any design that drops per machine | the first; the second; or a rate over the values dropped (2.7) | Fewer than 1 in 1,000 dropped values read in the last minute | 12/30/26 |
| C10 | F7, NFR4 | Two huge machines pass every row, against the purpose that no single failure takes much away | at most 2% of calls; a 100 KB hot value; or leave it (3.1) | At most 2% of calls in any second | 12/30/26 |
| C11 | EC1's last clause, FR3 | Losing the hot key's machine sends one caller to the origin, so "stays within NFR2" tests nothing | point at NFR4; a larger value; or leave it (3.1) | EC1 points at NFR4 | 12/30/26 |
| C12 | NFR5, FR3 | Waiting readers fail when an origin is slow or a fetcher crashes, and the cache can't tell which | count neither; count both; or drop the figure (3.2) | Count neither | 12/30/26 |
| C13 | EC3, NFR4 and NFR5 | Callers who reach only a cut-off zone don't recover in 10 seconds, and a cut of over 13 minutes breaks the month | none open: 2.11 had settled it (3.4) | EC3 names both rows as exceptions | 12/30/26 |
| C14 | NFR3, FR4 | While keys move, a delete can reach the new machine and a read the old one | hold through planned work; or exempt it (3.3) | NFR3 holds through it | 12/30/26 |
| C15 | NFR4, NFR1 | One dead machine is 0.5% of reads, so NFR1 is never broken and NFR4 promises its keys nothing; a slow machine passes for ever | none open (3.7) | NFR4 speaks of the lost machine's own keys, dead or slow | 12/30/26 |
| C16 | FR2, NFR2 | "May disappear sooner" lets a design drop everything after 5 minutes | none open (3.7) | Sooner only to make room, or through a loss or planned work | 12/30/26 |
| C17 | EC2 | Dropping each new value as it is stored passes, and a full cache freezes | none open (3.7) | "Stored or read in the last minute" | 12/30/26 |
| C18 | The out of scope line, NFR4 | A second loss before the first is repaired is out, with no time limit on the repair | none open (3.7) | A second loss within 10 minutes of the first, or while a zone is out | 12/30/26 |
| C19 | FR4, 2.5 | Planned work may blank its machine's keys | none open: 2.5 gave it no grace (3.7) | At most 1 call in 10,000 "unavailable" meanwhile | 12/30/26 |
| G1 | 1.2, NFR2 | That "unavailable" sends nobody to the origin had reached no row, and NFR2 rests on it | none open: round 1 had settled it | Added to FR1 | 12/30/26 |
| C20 | FR3 | "One caller at a time" and "the next after 1 second" can't both hold when an origin takes 3 seconds (reader test) | none open: 1.3 had settled it (S1) | The next is sent after 1 second or when the key changes, so three callers fetch from a 3 second origin, as intended | 12/30/26 |
| C21 | FR4, FR3 | FR3's waiting readers would use up FR4's 1 in 10,000 (reader test) | none open: 3.2 had settled it (S2) | FR4 counts only what the planned work causes, in any minute | 12/30/26 |
| C22 | NFR1, NFR4 and EC1 | A minute that holds 10 bad seconds breaks NFR1 even when recovery is on time, and NFR1 over all keys can't judge one machine's (reader test) | none open (S3) | NFR4 and EC1 name NFR1 as the rule they relax, and NFR1 holds for any one machine's keys too | 12/30/26 |
| C23 | EC2, EC4 | "A store still succeeds", but EC4 refuses some, and EC4 could refuse every refill of a deleted key (reader test) | none open: 1.12 had settled it (S4) | No store fails because memory is full, and EC4 counts changes since the "not found" | 12/30/26 |
| C24 | EC3, NFR1 | A cut-off zone breaks NFR1 for its callers too, and whether it takes stores is open (reader test) | none open: 2.11 had settled it (S5) | "Unavailable" to every call, with all three rows named, only for callers who reach nothing else | 12/30/26 |
| G2 | FR4, the out of scope line | A machine lost during a restart could be read as a second loss, and an upgrade takes up to 48 hours | the promises hold; or out of scope (S6) | The promises hold, for a lost zone too: a clause in FR4 | 12/30/26 |
| G3 | NFR1, EC1 | The number of zones, whether 10 TB counts copies, and whether the hot key is inside the load were nowhere | none open (S7) | NFR1 says "before copies", NFR4 "one of three zones", EC1 "500,000 of NFR1's reads" | 12/30/26 |
| C25 | EC1, NFR4 | A hot key may be "unavailable" for 10 seconds, which is 5% of calls, while losing its machine allows 2% (final check) | none open (S8) | The 2% holds once the 10 seconds are over | 12/30/26 |
| C26 | FR3, NFR4 and FR4 | Only NFR5 leaves out FR3's waiting readers, so an origin that takes over 100 ms can break FR4's limit, and one over about 500 ms NFR4's (final check) | none open: 3.2 had settled it (S9) | FR3 names the four rows it relaxes; the 100 ms still covers the waiting readers | 12/30/26 |

## Humanizer

**12/30/26.** The Problem Statement and every table were read with the `humanizer` skill, keeping the house style. Changed: the Problem Statement ("empty the cache", for an unclear "it"), NFR4 and EC1, for two clumsy clauses. Every ID, number, tag and bounding word was compared before and after. No line had to go back to its original wording. FR3 and EC1 were read again after the first final check changed them.
