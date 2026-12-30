# RFC: ChatGPT

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People chat with a language model that writes each reply over 16 seconds. Nothing runs today.

## Problem Statement

The forcing question is how to keep replies exact while connections and machines fail, on fixed GPUs, and refuse early what they can't write.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can send a text message of up to 8,000 tokens, as the model counts them, in a new or existing conversation where no reply is being written, and gets one reply however often the app repeats that send, or a refusal that says why, such as busy, too long, over the limit or unsafe by the safety checker, and keeps nothing; an accepted message is kept, and a reply that shows nothing new for 2 minutes fails, keeps its shown text for the model to read from then on, and can be retried from there while it is the last in the conversation (assumed). |
| FR2 | Any of the person's devices can open a conversation at any time, during a reply or after it, and shows exactly the reply's text so far and then the rest as it is written, with no gap or repeat, and a reply goes on being written when no device is connected. |
| FR3 | Any of the person's devices can stop a reply: within 1 second no connected device shows new text, and 99% of the time its GPU work has ended by then; it ends once, as stopped, or as complete if it finished first, and the text shown so far is kept and read by the model from then on (assumed). |
| FR4 | A person can list their own conversations by latest activity, open one, and delete one, which removes it from every connected device within 1 second, cancels a reply being written in it, and erases it everywhere within 30 days (assumed). |
| FR5 | Operators can set each plan's message limit over a window, not counting failed replies, with a person who reaches it told when it lifts, and can drain model servers without breaking a reply or, while the rest can carry the load under NFR3, causing a refusal. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold at a peak of 12,000 messages a second from 100 million people a day, with 2,000 tokens read and 400 written per reply on average and 32,000 and 4,000 at most, with room for three years of conversations, none deleted for age, on a fleet for which that peak is 90% of what it can carry (assumed). |
| NFR2 | **Speed.** At up to twice the peak, 99% of accepted messages show a first word within 2 seconds of the send when the model reads at most 8,000 tokens, cached or not, and within 10 seconds above that, and 99% of the gaps between words are under 200 ms (assumed). |
| NFR3 | **Overload.** At up to twice the peak, 99% of sends are accepted or refused within 1 second, and refused before any GPU work; at most 0.1% are refused as busy while all sends fit in 90% of what the working servers can carry, and beyond that at least that 90% is accepted, paid sends first, with at most 0.1% of paid sends refused as busy while they alone fit in it (assumed). |
| NFR4 | **Surviving a failure.** Losing any one machine or zone never itself loses or changes an accepted message, shown text, a stop or a delete, and 99% of the replies it interrupts go on within 10 seconds, or 1 minute for a zone; for that long the service may be slow or refuse sends, as an exception to FR1 to FR5, NFR2 and NFR3 (assumed). |
| NFR5 | **Privacy.** Nobody can read, or infer from its speed, another person's text: conversations open only to their owner, and a person's cached text is reused only for that person. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Every model server is down: conversations still list, open and delete, sends are refused within 1 second, and replies being written wait, then fail as in FR1, as an exception to NFR2, NFR3 and NFR4 (assumed). |
| EC2 | Text is shown without waiting for the safety checker, but until all of a reply's shown text is checked the reply isn't complete and the conversation takes no new send or retry; a cut, even after a stop or a failure, ends the reply, replaces its text with a notice on every device, and keeps that text from the model for good, as an exception to FR1, FR2 and FR3. |
| EC3 | A reply's check is more than 2 seconds behind: its new text stays hidden until checked, and is dropped if the person stops the reply or it fails as in FR1; while more than 1% of running replies are that far behind, or the checker is down, all sends are refused, as an exception to EC2, FR2, NFR2, NFR3 and NFR4 (assumed). |
| EC4 | A conversation is longer than the model can read: the oldest turns are left out of what it reads, stay on screen, and the person is told. |
| EC5 | A model server taken for dead is only slow, and writes on after its replies have moved: nothing it writes from then on is shown or kept. |

### Out of Scope

- Given: models, training, answer quality, insides of sign-in, billing, checker (LLD1, LLD3).
- Later: tools, web search, running code, images, voice, files, long "thinking" replies, memory across conversations, searching history, sharing, teams, custom assistants, public API, chat without an account, notifications, renaming, titles, editing messages, "try again", legal requests, a second region (LLD2).

## Estimates

Speeds are DeepSeek's, per 8 GPUs; all assumed.

- **Fleet.** 12,000/0.9=13,333 messages/s, each 2,000×43.7%/32,200 (uncached reading) + 400/14,800 (writing) = 0.054 server-seconds: 722 servers. Uncached, 1,190: routing follows the cache.
- **Saving.** 13,333×400/25=213,333 running replies, ×10 batches/s×26 B=55 MB/s. One journal takes 1 MB/s: 256 suffice.
- **Connections.** At twice the peak, 24,000 messages/s×300 s open=7.2 million `/events`: 108 API servers of 100,000, a zone spare.
- **History.** 500 million messages/day×2 KB×1,095 days=1.1 PB: a partitioned store.

## Proposed Solution

### Overview

This RFC defines a chat service: each person's owner process shows only journaled text; one dispatcher picks which messages get a GPU server. It assumes server speeds, cache hits, commit times and checker capacity (Open Questions).

*Diagram: devices, API servers, reply servers owning 256 shards, DynamoDB, dispatcher with standbys, 722 model servers, safety checker, operators, three zones.*

Deep dives: the Reply Owner (exact text through failures) and the Dispatcher (overload).

### API

API servers hold connections and pass requests to the person's owner. Apps pick IDs; unknown and other people's get `404`, deleted ones `410`.

- `POST /conversations/{id}/messages`: `message_id`, `turn` (its position), `text` (FR1). `202`; a repeat finds its ID at that turn: same reply. Refusals: `409` reply running, unchecked, or turn taken; `413` too long; `422` unsafe; `429` with `lifts_at`; `503` busy, with jittered `Retry-After`.
- `POST …/{turn}/retry`: the failed `attempt` (FR1). Same refusals except `429`; a repeat starts nothing.
- `POST …/{turn}/stop` (FR3): returns the ending, repeatable.
- `GET …/{turn}/live?offset` (FR2): text from `offset`, then the ending.
- `GET /conversations?cursor`, `GET /conversations/{id}?before`, `DELETE /conversations/{id}` (FR4): 50 a page, newest first, naming the oldest turn read (EC4).
- `GET /events`: streams new turns, cuts and deletions.
- `PUT /admin/plans/{plan}`, `POST /admin/drains` (FR5).

### Data model and storage

Access patterns: append unless someone else has; read a conversation in order; list a person's by activity. DynamoDB, a managed key-value store copied across zones, has the conditional writes and consistent reads (NFR4). Keys (columns: Appendix):

```text
journal        shard, index                 kept a day
shards         shard, or "dispatcher"
people         person
conversations  person, conversation         index: last_activity
turns          person+conversation, turn
```

Keys start from the signed-in person, so nobody can name another's row (NFR5). Owners copy the journal to the tables, never older over newer.

### Reply Owner

People hash to 256 shards. One reply server owns each, taking its requests in turn, and alone reads its replies.

```text
commit: every 100ms, put pending changes at index n if empty.
        Taken by my epoch: it landed. By another: give up the shard.
show:   then answer requests, push text up to shown_to.
claim:  no entry for 4s: raise epoch, replay from a 10s-old checkpoint,
        put a claim at the next index.
hand over: once a follower is caught up, put "handed over", stop;
        it claims at once.
```

Each index is written once, so a deposed owner's next commit fails; what it held was never shown. An owner 1 s past its last commit answers nothing, so nobody reads stale text.

```mermaid
sequenceDiagram
    participant D as Device
    participant O as Reply owner
    participant C as Safety checker
    participant P as Dispatcher
    participant J as Journal
    participant M as Model server
    D->>O: send (message_id, turn, text)
    O->>O: repeat? reply running? too long? over the limit?
    O->>P: any room for this plan?
    P-->>O: yes
    par check
        O->>C: check the message
        C-->>O: safe
    and read history
        O->>O: load the turns the model reads
    end
    O->>P: place it (tokens, last server)
    P-->>O: server 17
    O->>J: accepted, attempt 1, server 17
    J-->>O: committed
    O-->>D: 202
    O->>M: prompt, person's cache key
    par every 100 ms
        M-->>O: tokens
        O->>J: text, shown_to
        J-->>O: committed
        O-->>D: text
    and every second
        O->>C: text not yet checked
        C-->>O: safe up to here
    end
    M-->>O: end
    O->>J: finished, then complete once all is checked
    O-->>D: complete
```

**Resuming.** In one step the owner sends text from the device's offset and adds it as a watcher: no gap or repeat. Replies need no watcher (FR2).

**Ending.** Of stopped, failed and finished, the first journaled wins (FR3). A stop or failure drops hidden text; after `Finished`, with none hidden, it changes nothing and the reply completes once checked (EC3). A cut overrides any ending, leaving a notice, in later prompts too (EC2). Any ending cancels GPU work. Two minutes showing nothing new is a failure (FR1, EC1).

**Checking.** Until `checked_to` reaches `shown_to`, sends are refused (EC2). Once unchecked text is 2 s old, `shown_to` waits for it (EC3).

**Moving.** When tokens are 3 s overdue, the owner starts a new attempt elsewhere from the text so far and closes the old stream, so its words reach nobody (EC5).

```mermaid
sequenceDiagram
    participant D as Device
    participant O as Reply owner
    participant N as New owner
    participant J as Journal
    participant P as Dispatcher
    participant A as Model server A
    participant B as Model server B
    Note over A: hangs
    O->>O: tokens 3 s overdue
    O->>P: move this reply
    P-->>O: server B
    O->>J: attempt 2, server B
    J-->>O: committed
    O->>B: prompt and text so far
    A--xO: late tokens, stream closed
    B-->>O: tokens
    Note over O: freezes
    N->>J: no entry for 4 s, so raise epoch, replay, claim index n
    O--xJ: wakes, put at index n fails, gives up the shard
    D->>N: reconnect, offset 812
    N-->>D: text from 812
    N->>B: cancel attempt 2, start attempt 3 with text so far
    B-->>N: tokens
    N->>J: text
    J-->>N: committed
    N-->>D: text
```

**Deploys** hand over a shard a second while load is under 0.1 s, never at the peak: simulated uncached, 99% of replies restart within 1 s, 0.01% of sends refused (NFR3).

**Pros:** no consensus code. **Cons:** text shows in 100 ms batches plus a commit, inside NFR2's 200; a dead owner pauses its people 6 s.

### Dispatcher

One leader tracks running replies and unread prompt tokens on the fixed fleet (LLD2). Owners report changes at once.

```text
speed: 32,200×(1-running/592)    tokens/s read
wait:  unread/speed
pool:  servers answering a one-token probe every second
       within wait+1s
load:  pool's unread/speed, counting moved replies not yet placed

1. Moved replies take free room first.
2. How many: free sends while load ≤0.2s, paid while ≤0.5s,
   none while >1% of replies are 2s unchecked or no checker answers (EC3).
3. Where, in the pool: the conversation's last server if its wait ≤0.6s,
   else the least wait; none above 562 replies.
```

**Pool.** With no server left, sends are refused and moved replies wait (EC1).

**Takeover** takes 7 s (NFR4), none in a deploy. By then the new leader grants with whatever has been reported, counting each silent shard as the average of those heard, spread evenly over the pool, until its real state arrives:

```mermaid
sequenceDiagram
    participant A as Leader
    participant D as DynamoDB, dispatcher row
    participant S as Standby
    participant O as Every reply owner
    loop every second
        A->>D: renew epoch 5, if still mine
        S->>D: read
    end
    Note over A: freezes
    Note over O: undecided at 0.8 s, so sends are refused as busy
    Note over A: 3 s after its last renewal it may grant nothing
    S->>D: no renewal for 4 s, so epoch 6, if still 5
    D-->>S: written
    S->>O: epoch 6, send your full state
    O-->>S: replies, unread tokens, moves waiting
    Note over O: having answered, ignores epoch 5
    Note over S: 7 s, so shards still silent count at the average
    S->>O: grants, epoch 6
    O-->>S: a late shard's state, replacing its estimate
    Note over A: wakes
    A--xO: late grant, epoch 5, ignored
    A--xD: renewal fails, so it becomes a standby
```

**Any mix.** Simulated, nothing is refused at 90% of capacity; at twice that, over 90% is accepted, no paid send refused (NFR3).

**First word in 1.7 s** (Appendix). The owner asks before and after the safety check (LLD3); undecided at 0.8 s, it refuses as busy (NFR2).

**Draining.** A drained server empties in 4,000/25=160 s; the next waits for load under 0.1 s (FR5).

**Pros:** one view. **Cons:** its failure stops sends.

### Prompts, limits, deletion

Past 32,000 tokens, `reads_from` jumps until 24,000 remain, so later prompts keep a cached start (EC4). The cache key is the person (NFR5, LLD1). Owners count accepted messages, and uncount failures until a retry completes or is stopped, even past the limit (FR5). A delete tells every device and cancels the reply; only IDs stay. Backups last 14 days; model servers restart within 21, clearing caches (FR4).

## Alternatives Considered

### Reply Owner and store

**Chosen:** One owner per shard, committing to DynamoDB with write-if-empty.

- **Redis Streams, an in-memory log per reply.** Pro: resuming by ID built in. Con: asynchronous replication: a failover can lose shown text (NFR4).
- **Each reply's writer appends to its own row.** Pro: a dead writer pauses only its replies. Con: 2.1 million writes a second, at 38 times the cost; slower batches break NFR2's 200 ms.
- **Our own Raft group per shard.** Pro: faster commits and takeovers. Con: a second store to run, whose speed batching hides.

### Dispatcher

**Chosen:** One dispatcher: how many by load, where by cache.

- **Reply servers route from shared load reports.** Pro: no leader to lose. Con: simulated with reports 250 ms old, 2.8% of paid refused (NFR3).
- **A queue instead of refusals.** Pro: short bursts wait. Con: at twice the peak it passes NFR2's 2 s in 3 s.

## Failure Modes and Observability

Three modes matter:

- **A model server dies or slows.** It leaves the pool in 3 s; its 300 replies move in 4.
- **A zone is lost.** After the dispatcher's 7 s takeover, 92,000 replies restart: simulated, 99% within 25 s, when sends return (NFR4).
- **DynamoDB slows or stops.** Text pauses; sends are refused within 1 s.

Metrics that track:

- First-word, gap and commit p99; check lag; unconfirmed stops; load; pool size; refusals by plan; cache hits; claims; moves.

## Open Questions

1. **Do model servers reach DeepSeek's speeds, reading while writing, and 56.3% cache hits?** Current design: assumed. If not, the fleet grows.
2. **Do 99% of commits take under 50 ms, and zone losses pause them under 20 s?** Current design: assumed. If not, Raft wins.
3. **Can the checker take 213,000 partial replies a second, and erase them within 30 days?** Current design: assumed, beyond LLD3. If not, EC2 or FR4 fails.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Owner | Journal, claims, handovers, endings, moves (FR2, FR3, NFR4, EC1, EC5). | none |
| 2 | Dispatcher | Placement, pool, takeover, drains (FR5, NFR1, NFR2, NFR3, NFR4, EC1). | **model server** (external, speeds) |
| 3 | Checks | Hiding, cuts (EC2, EC3). | Task 1, **safety checker** (external, capacity) |
| 4 | Conversations | API, prompts, limits, erasure (FR1, FR4, FR5, EC4, NFR5). | Task 1 |

## Appendix

**Columns.**

```text
journal        epoch, changes
shards         owner, epoch, checkpoint or renewal count
people         window_start, count
conversations  last_activity, first_words, last_turn, server, reads_from, deleted
turns          message_id, message, and the reply state below
```

**Reply state.**

```rust
struct Reply {
    attempt: u32,       // a move or retry adds one
    text: String,       // all committed
    shown_to: usize,    // devices see this much
    checked_to: usize,  // passed by the checker
    state: State,
}
enum State {
    Running,
    Finished,  // written, not all checked
    Complete,  // from Finished, once checked
    Stopped, Failed, // from Running, or Finished with hidden text
    Cut,       // from any state
}
```

**Dispatcher simulation.** 722 servers, 120 s after warm-up, lognormal lengths; 75% of messages return to a server holding 75% of their prompt.

| Case | Sent/s | Accepted/s | Paid refused | Read p99, up to 8,000 tokens |
| --- | --- | --- | --- | --- |
| Peak | 12,000 | 12,000 | 0 | 0.54 s |
| Twice, 5% or 50% paid | 24,000 | 12,800 | 0 | 0.56 s |
| 1,600-token replies, 90% | 4,800 | 4,800 | 0 | 0.64 s |
| 1,600-token replies, twice | 10,700 | 5,000 | 0 | 0.70 s |
| No cache, 90% | 7,300 | 7,300 | 0 | 0.31 s |
| No cache, twice | 16,200 | 8,000 | 0 | 0.39 s |
| 30 s after losing a zone | 12,000 | 8,600 | 0 | 0.55 s |

**First word.** Decide 0.8 s, commit 0.1, read 0.7 (3 above 8,000 tokens), show 0.1.

**Minor rivals.** Limiting each server's wait, not fleet load: caches are lost, and 8,000/s accepted at twice the peak. Self-run Cassandra, for any cloud: a replica down too long revives deleted text (FR4).

## References

- [DeepSeek-V3/R1 inference system overview](https://github.com/deepseek-ai/open-infra-index/blob/56d86855fcf6e08fdfd45ce6280bd24322c93351/202502OpenSourceWeek/day_6_one_more_thing_deepseekV3R1_inference_system_overview.md), the server speeds and cache hit rate.
- [DynamoDB: Condition expressions](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/bfe8e5ee42f3cae9f0b58580f8d3816d21781d6a/doc_source/Expressions.ConditionExpressions.md), write-if-empty.
- [DynamoDB: Read consistency](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/bfe8e5ee42f3cae9f0b58580f8d3816d21781d6a/doc_source/HowItWorks.ReadConsistency.md), consistent reads and copies across zones.
- [DynamoDB: Partition key design](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/bfe8e5ee42f3cae9f0b58580f8d3816d21781d6a/doc_source/bp-partition-key-design.md), the 1 MB a second behind the journal count.
- [DynamoDB: Local secondary indexes](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/bfe8e5ee42f3cae9f0b58580f8d3816d21781d6a/doc_source/LSI.md), the consistent index on `last_activity`.
- [DynamoDB's API model, in the AWS SDK for Python](https://github.com/boto/botocore/blob/f753cbc437dba6cc5bfb798ba9b3a56248f7253d/botocore/data/dynamodb/2012-08-10/service-2.json), a backup window of 1 to 35 days.
- [DynamoDB lock client](https://github.com/awslabs/amazon-dynamodb-lock-client/blob/f75e3a292dfce79cd07ac6727382bde1f4ea96df/README.md), judging a lease stale without comparing clocks.
- [Redis: Replication](https://github.com/redis/docs/blob/4233ea4cfc4b81081243da27aac04a8ac6070e7b/content/operate/oss_and_stack/management/replication.md), acknowledged writes lost in a failover.
- [Cassandra: Tombstones](https://github.com/apache/cassandra/blob/afbf83d68d22b5106082adc076b26606aa33b58d/doc/modules/cassandra/pages/managing/operating/compaction/tombstones.adoc), deleted data returning after the grace period.
- [vLLM: Automatic prefix caching](https://github.com/vllm-project/vllm/blob/4fe34243e1a58d74dfa06100300859996dff04f1/docs/design/prefix_caching.md), a cache kept apart by a key against timing attacks.
- *Designing Data-Intensive Applications*, chapters 8 and 9, fencing a deposed leader.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| A node of 8 GPUs reads 73,700 tokens/s with 56.3% cache hits, or writes 14,800; replies run at 20 to 22 tokens/s | DeepSeek overview, github.com/deepseek-ai/open-infra-index at 56d8685, extract read 12/30/26 | observed for their fleet; assumed for ours |
| 32,200 uncached tokens/s, 592 replies a server at full writing | 73,700 × (1 - 0.563) = 32,207, if a hit costs nothing; 14,800 ÷ 25 | assumed |
| 722 servers, or 1,190 with no cache, which 722 meets only to 8,100/s; 5,340/s at 1,600-token replies | NFR1: 12,000 ÷ 0.9 = 13,333; 874 ÷ 32,207 + 400 ÷ 14,800 = 0.0542; uncached 2,000 ÷ 32,207 + 0.0270 = 0.0891, × 13,333 = 1,188; 722 ÷ 0.0891 = 8,100; 722 ÷ (0.0271 + 0.1081) = 5,340 | assumed |
| 25 tokens/s, 500 million messages a day, 2 KB a turn | `scoping.md` Evidence, the staff engineer's guesses | assumed |
| 26 B a reply per batch | 2.5 tokens × 4 B + 16 B of IDs and offsets | assumed |
| 7.2 million open `/events`, 108 API servers | NFR2 and NFR3 hold to twice the peak: 24,000 messages/s × 300 s open for each message; ÷ 100,000 a server = 72, × 3/2 so two zones hold all. Both the 300 s and the 100,000 are guesses with no source; Task 4 measures the second. About 28,000 a shard, so an owner pushes to API servers, not to devices | assumed |
| A row for each reply costs 2.1 million writes a second, 38 times the journal's write units | 213,333 × 10 = 2.13 million, 1 unit each; the journal: 256 × 10 = 2,560 writes of 21.7 KB, 22 units each, 56,320 units. One write a second for each reply still costs 4 times as much, and shows text in 1 s lumps. A unit is 1 KB, rounded up: `ProvisionedThroughput.md` at bfe8e5e, read 12/30/26 | inferred, from an assumed batch size |
| One key takes 1,000 write units a second of 1 KB | awsdocs/amazon-dynamodb-developer-guide at bfe8e5e, `bp-partition-key-design.md`, read 12/30/26 | observed |
| Conditional puts on an absent key; consistent reads, and on a local secondary index; copies in several zones; a 200 means durable | same repository, `Expressions.ConditionExpressions.md`, `HowItWorks.ReadConsistency.md`, `LSI.md`, `Introduction.md`, read 12/30/26 | observed |
| A write is confirmed by a quorum of replicas across zones | DynamoDB, USENIX ATC 2022, https://www.usenix.org/conference/atc22/presentation/elhemali; search excerpts of summaries only, 12/30/26 | assumed |
| 400 KB an item bounds a batch: 55 MB/s ÷ 256 ÷ 10 = 21 KB | `Limits.md`, same repository and commit; arithmetic | observed limit, assumed size |
| Expired rows go "typically within 48 hours", so journal 3 days + backups 14 = 17 days, under FR4's 30 | `howitworks-ttl.md`, as above; arithmetic | inferred |
| A backup window of 1 to 35 days | boto/botocore at f753cbc, `service-2.json` for DynamoDB, `RecoveryPeriodInDays`: min 1, max 35, read 12/30/26. The guide archived at bfe8e5e predates it and says a fixed 35 | observed |
| Write-if-empty keeps shown text a prefix of the journal through freezes, claims and lost answers | own random-interleaving model of commit, show and claim: 0 of 20,000 runs lost or changed shown text; with plain puts, 19,600 did | observed on the model |
| A lease judged stale by a local timer needs no shared clock | awslabs/amazon-dynamodb-lock-client at f75e3a2, `README.md`, read 12/30/26 | observed |
| A new owner is up in about 6 s | 4 s silence + 1 s polling + 1 s load (10 s × 215 KB/s of journal, and about 833 replies); none yet, Task 1 measures it | assumed |
| Dispatcher results: every simulation number in the body and Appendix | own simulation, 5 ms steps, 722 servers; prompts lognormal (sigma 1.0, capped 32,000), replies lognormal (sigma 0.8, capped 4,000), arrivals Poisson; a server reads its queue in order at `speed` and writes 25 tokens/s a reply; 100 s warm-up, then 120 s | observed on the model, whose inputs are assumed |
| Limiting each server's wait (free 0.3 s, paid 0.7 s, spill at 0.15 s) accepted 8,050/s at twice the peak, half paid, with 1.6% cache hits and 33% of paid refused | the same simulation; other thresholds gave 7,900 to 8,050 | observed on the model |
| Shared reports: 48 routers, each with its own grants added to a 250 ms old view, last server first, else the better of two random: 2.8% of paid refused at twice the peak, half paid; at 1 s, 36% | the same simulation | observed on the model |
| Zone loss: 92,463 replies restart, 64,592 whose model server died and 27,871 on surviving servers whose owner died. Dispatcher leader lost too, every shard reporting by 7 s, so nothing is placed until then: 99% by 23.8 s, sends back in the 24th second, then 8,590/s; at twice the peak, half paid, 25.3 s. Leader alive and dead servers still in the pool for 3 s: 3,000 sends and moves go to them and move again, 99% by 22.0 s, 24.2 s at twice the peak | the same simulation, rerun for round 1 with dead servers staying in the pool until their probes are late, which earlier runs left out; NFR1: 192,000 ÷ 3 = 64,000, and 128,000 ÷ 3 = 42,700 less those that end within 6 s | observed on the model |
| Zone and leader lost together, with some shards silent when the new leader grants at 7 s: the dead owners' 85 shards reporting at 8, 12 or 17 s, or spread over 7 to 17 s, give 99% by 22.5 to 23.5 s, 23.7 to 24.7 s at twice the peak; all at 6 s, the same model gives 24.1 and 25.4 s, moving 93,335 and 99,228 replies; all at 27 s, 33.0 and 33.5 s. One shard that never reports moves it by 0.1 s at most. Sends start as early as 15 s when shards are late, stop again while the late shards' replies are placed, and are back for good in the 23rd to 26th second, or the 33rd to 34th if shards report at 27 s | the same simulation with 256 shards tracked by name (12/30/26). A silent shard gets no grants, so its people's sends are refused: 1 in 256 for one shard. The estimate counts running replies, unread tokens and waiting moves, and is recomputed as reports and grants arrive | observed on the model |
| The average rule changes little against ignoring silent shards: read p99 over the run is the same within 0.02 s, and recovery within 0.2 s. What keeps NFR4's minute is granting at 7 s, not waiting for the last shard | the same runs, with each silent shard counted as holding nothing. A server's wait limit of 0.6 s and the reports' arrival bound the harm | observed on the model |
| A zone's recovery stays inside NFR4's minute | 25.4 s + a commit pause under 20 s (Open Question 2) = 45.4 s; 53.5 s if the dead owners' shards also report only at 27 s | inferred from assumed inputs |
| Losing 1 server refuses nothing at the peak, and 2 messages reach it before it leaves the pool, 23 at twice the peak; losing 10 at once refuses 4,900 sends, nearly all in the one second their 2,600 replies need the room | the same simulation, dead servers in the pool for 3 s | observed on the model |
| A dead server leaves the pool in 3 s | a probe each second + 1 s allowed + a wait of at most 0.6 s = 2.6 s. A slow server's wait is wrong by at most 1 s, or it leaves | inferred |
| A new dispatcher leader grants within 7 s | 4 s silence + 1 s polling + 2 s for its first probes and whatever owners report by then, so no owner's silence delays it; none yet, Task 2 measures it. The old leader stops at 3 s by its own clock, before the 4 s, and one frozen in mid-grant is refused by its epoch | assumed |
| Handing over 1 shard a second, nothing cached: at 10,000/s, where load is under 0.1 s, 0.01% of sends refused, no paid one, 99% of replies restarted within 0.91 s, 0.97 s at most; none refused at 8,000/s; 3.6% refused at 12,000/s, where the load rule stops it. 4 shards every 5 s, uncached, still refuse 3.4% at 10,000/s and 1.7% at 8,000/s, so the load rule alone is not enough | the same simulation, with 0.25 s assumed for the two commits, the follower's read and the cancel, and 2,200 tokens reread; 256 shards take 256 s | observed on the model, whose inputs are assumed |
| Shown text stays a prefix of the journal through handovers mixed with freezes, wrong takeovers and lost answers | own random-interleaving model with the "handed over" entry: 0 of 20,000 runs bad over 39,000 handovers; with plain puts, 19,695 | observed on the model |
| A retry can take a person past the limit by as many messages as failed and were then retried, not only by one | FR5 uncounts each failure, so each frees a send | inferred |
| Mean load 0.139 s at 12,000/s and 0.092 at 10,000/s, so drains proceed below about 10,000/s | the same simulation | observed on the model |
| First word in 1.7 s | 0.8 + 0.1 + 0.7 + 0.1; 0.70 s is the worst p99 read over the mixes, and 3.0 s above 8,000 tokens | inferred from assumed inputs |
| The check leaves room before 0.8 s | LLD3: 99.99% within 600 ms | assumed |
| The queue rival grows by 10,700/s and passes 2 s within 3 s | 24,000 - 13,333 = 10,667/s; 2 s of work is 26,667 messages, 2.5 s of growth | inferred |
| 213,000 checker calls a second | 213,333 running replies, one call each second; LLD3 says nothing of partial replies | assumed |
| Redis replicates asynchronously, and acknowledged writes can be lost in a failover even with `WAIT` | redis/docs at 4233ea4, `replication.md`, read 12/30/26 | observed |
| Cassandra data returns when a replica is down past `gc_grace_seconds` | apache/cassandra at afbf83d, `tombstones.adoc`, read 12/30/26 | observed |
| A cache can be kept apart by a key given per request, against timing attacks | LLD1; vllm-project/vllm at 4fe3424, `prefix_caching.md`, read 12/30/26 | observed |

## Revision log

- R0: first draft.
- C1: corrected as the staff engineer asked. (1) Endings: a cut overrides any; a stop or failure after `Finished` counts only with text still hidden (Ending, Checking, the `State` comments). (2) Planned handover: a "handed over" entry and a caught-up follower, 4 shards every 5 s, and a dispatcher standby warmed before a deploy (Reply Owner, Dispatcher, Metrics, Open Question 1, Work Breakdown). (3) Moved replies take free room first and load counts those waiting; the zone loss was rerun, now with lost owners: 99% and sends back at 25 s, not 18 and 20 (Dispatcher, Failure Modes, Appendix table). (4) A retry is never refused `429`, and recounts when it completes or is stopped (API, Prompts, limits, deletion). The two replaced rules went to Alternatives Considered; for room, the first-word sum and the per-server limit went to the Appendix, the PostgreSQL rival was cut and other sentences were shortened. No conflict with a requirement.
- R1: all six accepted. Dispatcher: the pool rule and an empty pool (R1-1), the takeover and its sequence diagram (R1-2), LLD2 and LLD3 cited. Data model: the `shards` table holds a `dispatcher` row for the leader's lease (R1-2). Alternatives: a row for each reply's writer (R1-3); Cassandra moved into the Reply Owner group; two rivals from checkpoint 1, a takeover at every deploy and no sends while a moved reply waits, cut for words. References and Evidence: DynamoDB links repinned to bfe8e5e, the backup window read from botocore (R1-4). Open Question 1 names the 56.3% hit rate, and Deploys hand over 1 shard a second under 0.1 s of load, the suggestion in D2; the simulation shows the load rule alone, with 4 shards every 5 s, still refuses 3.4% uncached, so the batch shrank too (R1-5). Estimates: open connections (R1-6). Zone loss rerun with dead servers in the pool. changes confirmed: R1-2
- C3: corrected as the staff engineer asked. Takeover: by 7 s the new leader grants with whatever has been reported; a silent shard counts as the average of those heard, spread evenly over the pool, until its real state arrives (Dispatcher, prose and sequence diagram). Rerun with the zone and the leader lost and the dead owners' shards reporting late: 99% within 25.4 s, or 33.5 s with reports at 27 s (Evidence), so the body's 25 s stands. Wording: Failure Modes names the dispatcher's 7 s takeover; **Moving** says "from the text so far" again. For words: Cassandra went from Alternatives Considered to the Appendix's minor rivals, two equal rows of the Appendix table were merged, the `pool` definition was shortened, "one exact view" became "one view", Open Question 1 lost "limits change", and a few words went from Reply Owner, Any mix, Pool and the Raft rival. No conflict with a requirement.

## Objection responses

- R1-1: accepted. Each second the leader sends every server a one-token prompt. A server not answering within 1 s of its predicted wait is out of the pool, within 3 s of dying, and back once a probe is on time. Load and "last server" count only the pool, so a lost zone's speed is gone with it. With none in the pool, sends are refused at once and moved replies wait, then fail at 2 minutes (EC1). Any on-time probe readmits, so a leader that stalls and sees every probe late loses about a second of sends, not its fleet. Simulated with dead servers taking work until they leave: 99% of a zone's replies restart within 25.3 s at worst.
- R1-2: accepted. The leader renews a row every second and stops granting 3 s after its last renewal; after 4 s a standby raises the epoch with a conditional write, collects every owner's state and grants by 7 s. An owner ignores epochs below the highest it has answered, so a leader frozen in mid-grant grants nothing. Replies being written don't depend on it.
- R1-3: accepted. Added, with its real gain (no shard takeover) and its kill reason: 2.1 million writes a second, 38 times the write units, and slower batches break NFR2's 200 ms.
- R1-4: accepted. The links point at bfe8e5e, and each page was opened there; `ServiceQuotas.md` is `Limits.md` at that commit. That guide says the backup window is a fixed 35 days, so the 1 to 35 now rests on the current API model. LLD2 is cited in Dispatcher, LLD3 at the safety check.
- R1-5: accepted. Open Question 1 asks about the hit rate, and Estimates gives the fleet with none, 1,190. Deploys no longer count on the cache: see the R1 entry.
- R1-6: accepted. 7.2 million at twice the peak sizes the API servers at 108. The 300 s an app stays open and the 100,000 a server holds are guesses, marked so in Evidence.
