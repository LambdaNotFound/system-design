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

Speeds: DeepSeek's, per 8 GPUs; all assumed.

- **Fleet.** 12,000/0.9=13,333 messages/s×(2,000/32,200 reading+400/14,800 writing)=1,190 servers, none cached: DeepSeek's 56.3% hits, needing 722, came from disk; ours must outlast turn gaps in one server's memory (LLD1), unmeasured.
- **Saving.** 13,333×400/25=213,333 running replies, ×10 batches/s×26 B=55 MB/s. One journal takes 1 MB/s: 256 suffice.
- **Connections.** Twice the peak, 24,000/s×300 s open=7.2 million `/events`: 108 API servers of 100,000, a zone spare.
- **History.** 500 million messages/day×2 KB×1,095 days=1.1 PB: a partitioned store.

## Proposed Solution

### Overview

This RFC defines a chat service: a person's owner process shows only journaled text; one dispatcher picks which messages get a GPU server. Server speeds, commit times and checker capacity are assumed (Open Questions).

One box per kind of server:

```mermaid
flowchart TB
  devices(["Devices"]):::external
  operators(["Operators"]):::external
  checker["Safety checker"]:::external

  subgraph region [Region, three zones]
    api("API servers ×108")
    owners("Reply servers<br/>own 256 shards of people")
    dispatcher("Dispatcher<br/>one leader, standbys")
    db[("DynamoDB<br/>journal, tables")]:::store
    models("Model servers ×1,190<br/>8 GPUs each")
  end

  devices <==>|messages in, text out| api
  operators -->|plan limits, drains| api
  api <==>|by person's shard| owners
  owners <-->|text to check, verdicts| checker
  owners <-->|load reports, grants| dispatcher
  owners ==>|text, before it is shown| db
  dispatcher -.->|probes| models
  owners <==>|prompts in, tokens out| models
  dispatcher -.->|renews its epoch| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** ours; **green:** store; **gray:** outside.
- **Thick:** messages, replies; **thin:** control; **dashed:** housekeeping.

Deep dives: Reply Owner (exact text through failures) and Dispatcher (overload).

### API

API servers pass requests to the person's owner. Apps pick IDs; unknown and other people's get `404`, deleted `410`.

- `POST /conversations/{id}/messages`: `message_id`, `turn` (its position), `text` (FR1). `202`; a repeat finds its ID at that turn: same reply. `409` reply running, unchecked, or turn taken; `413` too long; `422` unsafe; `429` with `lifts_at`; `503` busy, jittered `Retry-After`.
- `POST …/{turn}/retry`: the failed `attempt` (FR1). Same refusals except `429`; a repeat starts nothing.
- `POST …/{turn}/stop` (FR3): the ending, repeatable.
- `GET …/{turn}/live?offset` (FR2): text from `offset`, then the ending.
- `GET /conversations?cursor`, `GET /conversations/{id}?before`, `DELETE /conversations/{id}` (FR4): 50 a page, newest first, naming the oldest turn read (EC4).
- `GET /events`: new turns, cuts, deletions. Apps connect with jitter, then reload the list and what they show; cuts and deletions are final.
- `PUT /admin/plans/{plan}`, `POST /admin/drains` (FR5).

### Data model and storage

Access patterns: append unless someone has; read a conversation in order; list a person's by activity. DynamoDB, a managed key-value store copied across zones, has conditional writes and consistent reads (NFR4). Keys (columns: Appendix):

```text
journal        shard, index                 kept a day
shards         shard, or "dispatcher"
people         person
conversations  person, conversation         index: last_activity
turns          person+conversation, turn
```

Keys start from the signed-in person, so nobody names another's row (NFR5). Owners copy the journal to the tables, never older over newer.

### Reply Owner

People hash to 256 shards. One reply server owns each and alone reads its replies, taking requests in turn.

```text
commit: every 100ms, put changes, even none, at index n if empty.
        Taken by my epoch: it landed. By another: give up the shard.
show:   then answer requests, push text up to shown_to.
claim:  4s of good reads, no entry: raise epoch, replay from a
        10s-old checkpoint. 1s later, still none: claim the next index.
        Entry or error: start over.
hand over: with a follower caught up, put "handed over", stop;
        it claims at once.
```

A deposed owner's next commit fails; what it held was never shown. An owner 1 s past its last commit answers nothing: no stale reads.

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

**Resuming.** In one step the owner sends text from the device's offset and adds a watcher: no gap or repeat. Replies need no watcher (FR2). API servers follow shards by journal index; new owners repeat missed cuts and deletions (EC2, FR4).

**Ending.** Of stopped, failed and finished, the first journaled wins (FR3). A stop or failure drops hidden text; after `Finished`, with none hidden, it changes nothing (EC3). A cut overrides any ending, leaving a notice, in later prompts too (EC2). Any ending cancels GPU work. Two minutes showing nothing new is a failure (FR1, EC1).

**Checking.** Until `checked_to` reaches `shown_to`, sends are refused (EC2). Once unchecked text is 2 s old, `shown_to` waits for it (EC3).

**Moving.** Tokens 3 s overdue start a new attempt elsewhere, from the text so far; the old stream is closed, its words unseen (EC5).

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
    N->>J: 4 s of good reads, no entry, so raise epoch, replay, look again, claim index n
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

**Pros:** no consensus code. **Cons:** 100 ms batches plus a commit, inside NFR2's 200; a dead owner pauses its people 6 s.

### Dispatcher

One leader tracks the fixed fleet's (LLD2) running replies and unread prompt tokens, which owners report at once.

```text
speed: 32,200×(1-running/592)    tokens/s read
wait:  unread/speed
pool:  servers answering a one-token probe every second
       within wait+1s
load:  pool's unread/speed, counting waiting moves

1. Moved replies take free room first.
2. How many: free sends while load ≤0.2s, paid while ≤0.5s,
   none while >1% of replies are 2s unchecked or no checker answers (EC3).
3. Where, in the pool: the conversation's last server if its wait ≤0.6s,
   else the least wait; none above 562 replies.
```

**Pool.** With none left, sends are refused; moved replies wait (EC1).

**Takeover**, judged like a claim, takes 7 s (NFR4). By then the new leader grants with whatever was reported, counting each still-silent shard as the reporting shards' average, spread evenly over the pool:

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
    S->>D: 4 s of good reads, no renewal, so epoch 6, if still 5 and not renewed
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

In a deploy, owners report to the standby too, then the leader writes it the next epoch: no pause.

**Any mix.** Simulated, none refused at 90% of capacity; at twice that, over 90% of capacity accepted, no paid refused (NFR3).

**First word in 1.7 s** (Appendix). Undecided at 0.8 s, safety check included (LLD3), the owner refuses as busy (NFR2).

**Draining.** A drained server empties in 4,000/25=160 s; the next waits for load under 0.1 s (FR5).

**Pros:** one view. **Cons:** its failure stops sends.

### Prompts, limits, deletion

Past 32,000 tokens, `reads_from` jumps until 24,000 remain, keeping a cached start (EC4). The cache key is the person (NFR5, LLD1). Owners count accepted messages; failures only once a retry completes or is stopped, even past the limit (FR5). A delete tells every device and cancels the reply; only IDs stay. Backups last 14 days; model servers restart within 21, clearing caches (FR4).

## Alternatives Considered

### Reply Owner and store

**Chosen:** One owner per shard, committing to DynamoDB with write-if-empty.

- **Redis Streams, an in-memory log per reply.** Pro: resuming by ID built in. Con: replicates asynchronously; a failover can lose shown text (NFR4).
- **Each reply's writer appends to its own row.** Pro: a dead writer pauses only its replies. Con: 2.1 million writes a second, 38 times the cost; slower batches break NFR2.
- **Our own Raft group per shard.** Pro: faster commits and takeovers. Con: a second store to run; batching hides its speed.

### Dispatcher

**Chosen:** One dispatcher: how many by load, where by cache.

- **Reply servers route from shared load reports.** Pro: no leader to lose. Con: simulated with reports 250 ms old, 2.8% of paid refused (NFR3).
- **A queue, not refusals.** Pro: short bursts wait. Con: at twice the peak, waits pass NFR2's 2 s in 3 s.

## Failure Modes and Observability

Three modes matter:

- **A model server dies or slows.** It leaves the pool in 3 s; its 180 replies move in 4.
- **A zone is lost.** After the dispatcher's 7 s takeover, 109,000 replies restart: simulated, 99% within 29 s, when sends return (NFR4).
- **DynamoDB slows or stops.** Text pauses; sends are refused within 1 s; live owners keep their shards, unless only journal writes fail.

Metrics that track:

- First-word, gap and commit p99; check lag; unconfirmed stops; load; pool size; refusals by plan; cache hits; claims; moves.

## Open Questions

1. **Do model servers reach DeepSeek's speeds, reading while writing?** Current design: assumed. If not, the fleet grows.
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

**Dispatcher simulation.** 722 servers, as much as 1,190 carry uncached; 75% of messages return to a server holding 75% of their prompt.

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

**Minor rivals.** Limiting each server's wait, not fleet load: it keeps 1.6% cache hits, so accepts only uncached capacity. Self-run Cassandra, for any cloud: a replica down too long revives deleted text (FR4).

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

