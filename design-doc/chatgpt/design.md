# RFC: ChatGPT

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People chat with a language model that writes each reply over 16 seconds. Nothing runs today.

## Problem Statement

A reply must outlive every connection and machine carrying it, on fixed GPUs. The forcing question is how to keep replies exact while machines fail, and refuse early what the GPUs can't write.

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

- Given: models, training, answer quality, insides of sign-in, billing and checker (LLD1, LLD3).
- Later: tools, web search, running code, images, voice, files, long "thinking" replies, memory across conversations, searching history, sharing, teams, custom assistants, public API, chat without an account, notifications, renaming, titles, editing messages, "try again", legal requests, a second region (LLD2).

## Estimates

Speeds are DeepSeek's, per 8 GPUs; all assumed.

- **Fleet.** 12,000/0.9=13,333 messages/s, each 2,000×43.7%/32,200 (uncached reading) + 400/14,800 (writing) = 0.054 server-seconds: 722 servers. Uncached, they carry 8,100/s, so routing follows the cache.
- **Saving.** 13,333×400/25=213,333 running replies, ×10 batches/s×26 B=55 MB/s. One journal takes 1 MB/s: 256 suffice.
- **History.** 500 million messages/day×2 KB×1,095 days=1.1 PB: a partitioned store.

## Proposed Solution

### Overview

This RFC defines a chat service: an owner process orders each person's changes in a replicated journal and shows only journaled text; one dispatcher picks which messages get a GPU server. It assumes server speeds, commit times and checker capacity (Open Questions).

*Diagram: devices, API servers, reply servers owning 256 shards, DynamoDB, dispatcher with standbys, 722 model servers, safety checker, operators, three zones. Tokens reach devices only through reply servers.*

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
shards         shard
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

Each index is written once, so a deposed owner's next commit fails, and what it held was never shown. An owner 1 s past its last commit answers nothing, so nobody reads stale text.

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

**Deploys** hand over four shards every 5 s. Replies restart on the same servers, cached: simulated, 99% within 0.8 s, refusing no send (NFR3).

**Pros:** no consensus code. **Cons:** text shows in 100 ms batches plus a commit, inside NFR2's 200; a dead owner pauses its people 6 s; deploys need warm followers.

### Dispatcher

One process tracks each model server's running replies and unread prompt tokens. Owners report changes at once and full state every second, so a standby rebuilds in 2 s (NFR4), or beforehand in a deploy.

```text
speed: 32,200×(1-running/592)    tokens/s for reading
wait:  unread/speed
load:  total unread/total speed  counting moved replies not yet placed

1. Moved replies take free room first.
2. How many: free sends while load ≤0.2s, paid while ≤0.5s,
   none while >1% of replies are 2s unchecked or no checker answers (EC3).
3. Where: the conversation's last server if its wait ≤0.6s,
   else the least wait; none above 562 replies.
```

**Self-adjusting.** Simulated with long replies or cold caches (Appendix), nothing is refused at 90% of capacity; at twice that, over 90% is accepted and no paid send refused (NFR3).

**First word in 1.7 s** (Appendix). The owner asks before and after the safety check; undecided at 0.8 s, it refuses as busy (NFR2).

**Draining.** A drained server empties in 4,000/25=160 s; the next waits for load under 0.1 s (FR5).

**Pros:** one exact view. **Cons:** its failure stops sends.

### Prompts, limits, deletion

Past 32,000 tokens, `reads_from` jumps until 24,000 remain, so later prompts keep a cached start (EC4). The cache key is the person (NFR5, LLD1). Owners count accepted messages, and uncount failures until a retry completes or is stopped, even past the limit (FR5). A delete tells every device and cancels the reply; only IDs stay. Backups last 14 days; model servers restart within 21, clearing caches (FR4).

## Alternatives Considered

### Reply Owner

**Chosen:** One owner per shard, committing to a DynamoDB journal with write-if-empty.

- **Redis Streams, an in-memory log per reply.** Pro: resuming by ID built in. Con: asynchronous replication: a failover can lose shown text (NFR4).
- **Our own Raft group per shard.** Pro: faster commits and takeovers. Con: a second replicated store to run, whose speed batching hides.
- **A takeover at every deploy.** Pro: one path. Con: 6 s pauses with nothing failed (NFR3).

### Dispatcher

**Chosen:** One dispatcher: how many by load, where by cache.

- **Reply servers route from shared load reports.** Pro: no leader to lose. Con: simulated with reports 250 ms old, 2.8% of paid refused (NFR3).
- **A queue instead of refusals.** Pro: short bursts wait. Con: at twice the peak it passes NFR2's 2 s in 3 s.
- **No sends while a moved reply waits.** Pro: nothing to estimate. Con: one waiting reply refuses everybody (NFR3).

### Store

**Chosen:** DynamoDB for journal and history.

- **Cassandra, a self-run store.** Pro: runs on any cloud. Con: a replica down past the deletion grace period brings deleted text back (FR4).

## Failure Modes and Observability

Four modes matter:

- **A model server dies or slows.** Its 300 replies move in 4 s.
- **A zone is lost.** After 6 s of claims, 92,000 replies restart, 28,000 for their dead owners: simulated, 99% within 25 s, when sends return (NFR4).
- **Caches go cold.** Free sends are refused.
- **DynamoDB slows or stops.** Text pauses; sends are refused within 1 s.

Metrics that track:

- First-word, gap and commit p99; check lag; stops unconfirmed.
- Load, refusals by plan, cache hits, claims, handovers, moves.

## Open Questions

1. **Do model servers reach these speeds, reading without slowing replies, and restart replies from cache?** Current design: assumed. If not, limits change.
2. **Do 99% of commits take under 50 ms, and zone losses pause them under 20 s?** Current design: assumed. If not, Raft wins.
3. **Can the checker take 213,000 partial replies a second, and erase them within 30 days?** Current design: assumed, beyond LLD3. If not, EC2 or FR4 fails.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Owner | Journal, claims, handovers, endings, moves (FR2, FR3, NFR4, EC1, EC5). | none |
| 2 | Dispatcher | Placement, drains (FR5, NFR1, NFR2, NFR3). | **model server** (external, speeds) |
| 3 | Checks | Hiding, cuts (EC2, EC3). | Task 1, **safety checker** (external, capacity) |
| 4 | Conversations | API, prompts, limits, erasure (FR1, FR4, FR5, EC4, NFR5). | Task 1 |

## Appendix

**Columns.**

```text
journal        epoch, changes
shards         owner, epoch, checkpoint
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
| Twice, 5% paid | 24,000 | 12,800 | 0 | 0.56 s |
| Twice, 50% paid | 24,000 | 12,800 | 0 | 0.56 s |
| 1,600-token replies, 90% | 4,800 | 4,800 | 0 | 0.64 s |
| 1,600-token replies, twice | 10,700 | 5,000 | 0 | 0.70 s |
| No cache, 90% | 7,300 | 7,300 | 0 | 0.31 s |
| No cache, twice | 16,200 | 8,000 | 0 | 0.39 s |
| 30 s after losing a zone | 12,000 | 8,600 | 0 | 0.55 s |

**First word.** Decide 0.8 s, commit 0.1, read 0.7 (3 above 8,000 tokens), show 0.1.

**Minor rival.** Limiting each server's wait, not fleet load: caches are lost, and 8,000/s accepted at twice the peak.

## References

- [DeepSeek-V3/R1 inference system overview](https://github.com/deepseek-ai/open-infra-index/blob/56d86855fcf6e08fdfd45ce6280bd24322c93351/202502OpenSourceWeek/day_6_one_more_thing_deepseekV3R1_inference_system_overview.md), the server speeds and cache hit rate.
- [DynamoDB: Condition expressions](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/db4b6c89506d63a122635cfa86f24bf6a2c81715/doc_source/Expressions.ConditionExpressions.md), write-if-empty.
- [DynamoDB: Read consistency](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/db4b6c89506d63a122635cfa86f24bf6a2c81715/doc_source/HowItWorks.ReadConsistency.md), consistent reads and copies across zones.
- [DynamoDB: Partition key design](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/db4b6c89506d63a122635cfa86f24bf6a2c81715/doc_source/bp-partition-key-design.md), the 1 MB a second behind the journal count.
- [DynamoDB: Local secondary indexes](https://github.com/awsdocs/amazon-dynamodb-developer-guide/blob/db4b6c89506d63a122635cfa86f24bf6a2c81715/doc_source/LSI.md), the consistent index on `last_activity`.
- [DynamoDB: Point-in-time recovery](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/PointInTimeRecovery_Howitworks.html), a backup window of 1 to 35 days.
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
| 722 servers; 8,100/s with no cache; 5,340/s at 1,600-token replies | NFR1: 12,000 ÷ 0.9 = 13,333; 874 ÷ 32,207 + 400 ÷ 14,800 = 0.0542; 722 ÷ (2,000 ÷ 32,207 + 0.0270) = 8,100; 722 ÷ (0.0271 + 0.1081) = 5,340 | assumed |
| 25 tokens/s, 500 million messages a day, 2 KB a turn | `scoping.md` Evidence, the staff engineer's guesses | assumed |
| 26 B a reply per batch | 2.5 tokens × 4 B + 16 B of IDs and offsets | assumed |
| One key takes 1,000 write units a second of 1 KB | awsdocs/amazon-dynamodb-developer-guide at db4b6c8, `bp-partition-key-design.md` and `ServiceQuotas.md`, read 12/30/26 | observed |
| Conditional puts on an absent key; consistent reads, and on a local secondary index; copies in several zones; a 200 means durable | same repository, `Expressions.ConditionExpressions.md`, `HowItWorks.ReadConsistency.md`, `LSI.md`, `Introduction.md`, read 12/30/26 | observed |
| A write is confirmed by a quorum of replicas across zones | DynamoDB, USENIX ATC 2022, https://www.usenix.org/conference/atc22/presentation/elhemali; search excerpts of summaries only, 12/30/26 | assumed |
| 400 KB an item bounds a batch: 55 MB/s ÷ 256 ÷ 10 = 21 KB | `ServiceQuotas.md`, as above; arithmetic | observed limit, assumed size |
| Expired rows go "typically within 48 hours", so journal 3 days + backups 14 = 17 days, under FR4's 30 | `howitworks-ttl.md`, as above; arithmetic | inferred |
| A backup window of 1 to 35 days | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/PointInTimeRecovery_Howitworks.html, search excerpt, 12/30/26; the page is blocked here | assumed |
| Write-if-empty keeps shown text a prefix of the journal through freezes, claims and lost answers | own random-interleaving model of commit, show and claim: 0 of 20,000 runs lost or changed shown text; with plain puts, 19,600 did | observed on the model |
| A lease judged stale by a local timer needs no shared clock | awslabs/amazon-dynamodb-lock-client at f75e3a2, `README.md`, read 12/30/26 | observed |
| A new owner is up in about 6 s | 4 s silence + 1 s polling + 1 s load (10 s × 215 KB/s of journal, and about 833 replies); none yet, Task 1 measures it | assumed |
| Dispatcher results: every simulation number in the body and Appendix | own simulation, 5 ms steps, 722 servers; prompts lognormal (sigma 1.0, capped 32,000), replies lognormal (sigma 0.8, capped 4,000), arrivals Poisson; a server reads its queue in order at `speed` and writes 25 tokens/s a reply; 100 s warm-up, then 120 s | observed on the model, whose inputs are assumed |
| Limiting each server's wait (free 0.3 s, paid 0.7 s, spill at 0.15 s) accepted 8,050/s at twice the peak, half paid, with 1.6% cache hits and 33% of paid refused | the same simulation; other thresholds gave 7,900 to 8,050 | observed on the model |
| Shared reports: 48 routers, each with its own grants added to a 250 ms old view, last server first, else the better of two random: 2.8% of paid refused at twice the peak, half paid; at 1 s, 36% | the same simulation | observed on the model |
| Zone loss: 92,463 replies restart, 64,592 whose model server died and 27,871 on surviving servers whose owner died, all from 6 s after the loss; 99% by 24.7 s; sends come back in the 25th second, then 8,640/s with a read p99 of 0.55 s from 30 s on; 26.3 s at twice the peak, half paid; with 1,600-token replies, past what NFR1 asks, 51 s | the same simulation, rerun 12/30/26 with load counting the replies still waiting and with owner loss, which round 0's run (99% in 17.4 s, sends back at 20 s) left out; NFR1: 192,000 ÷ 3 = 64,000, and 128,000 ÷ 3 = 42,700 less those that end within 6 s | observed on the model |
| A zone's recovery stays inside NFR4's minute | 25 s + a commit pause under 20 s (Open Question 2) = 45 s | inferred from assumed inputs |
| Refusing every send while a moved reply waits gives the same recovery second by second | the same simulation, both rules: a reply waits only while every server's wait is over 0.6 s, when load is already past paid's 0.5 s. They differ when one reply waits and the fleet has room, which the model never produces | observed on the model |
| Losing 1 server refuses nothing at the peak; losing 10 at once refuses 5,400 sends, all in the one second their 2,900 replies need the room | the same simulation | observed on the model |
| Handing over 4 shards every 5 s: 48,000 replies restarted in 80 s, 99% within 0.79 s, 0.84 s at most, nothing refused at the peak and no paid send at twice it; 8 shards refuse 0.3%; with nothing cached 0.95 s and 5% refused | the same simulation, with 0.25 s assumed for the two commits, the follower's read and the cancel, and 5% of the 2,200 tokens reread; 256 shards take 320 s | observed on the model, whose inputs are assumed |
| A server's cache holds the text it is writing, so a restart there rereads little | vllm-project/vllm at 4fe3424, `prefix_caching.md`, "Running request" step 3: a full block is cached as it fills, read 12/30/26; for the given server, LLD1 says only that it keeps a prefix cache | observed for vLLM, assumed for ours |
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

## Objection responses
