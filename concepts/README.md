# Concepts

Notes on building blocks and theory: consistent hashing, replication, CAP, LSM trees, and so on. Design docs link here instead of re-explaining them.

Start one in Claude Code with `/write-concept <concept>`. Claude reads the primary sources, writes `concepts/<slug>.md` to this [spec](../.claude/skills/write-concept/note-spec.md), and adds its line to the index below. Every source in a note says whether Claude read it or cites it from memory. Annotate freely under **My notes**: Claude never edits that section, also when it revises the note.

A concept can have a crate too: `/implement-design <slug>` builds it in `src/<slug>/`, adds a `**Code:**` line under the note's title, and keeps its plan and review ledger in a folder beside the note, `concepts/<slug>/`.

## Index

- [CAP theorem](cap-theorem.md): when the network splits a replicated store, each operation is refused or may be answered with old data; without a split the choice is between latency and consistency
- [Consistency models](consistency-models.md): what a read may return when data has several copies, from strong and causal to read-your-own-writes, bounded staleness and eventual
- [Consistent hashing](consistent-hashing.md): spreading keys over servers so that adding or removing one moves only its share of the keys, with virtual nodes, fixed partitions and the other variants
- [Database types](database-types.md): the ten main categories of database, the most popular products in each, and what each gives up for what it does well
- [Deadlock handling](deadlock-handling.md): break or prevent cycles of transactions waiting on each other's locks, by lock ordering, wait-die or wound-wait, delayed detection, or timeouts
- [Follower reads](follower-reads.md): a read served by a non-leader replica at a timestamp it can prove complete, trading a few seconds of staleness for a local answer
- [Inverted index](inverted-index.md): a map from each word to the documents that hold it, which makes text search read a few lists, at the cost of many writes per document
- [Optimistic concurrency control](optimistic-concurrency-control.md): work without locks, check before the writes take effect, and retry on conflict, which wastes work on hot keys
- [Phantom reads](phantom-reads.md): rows that enter or leave a query's result because of a concurrent write, which row locks miss; stopped by range locks, a materialized row, a unique constraint or serializable snapshot isolation
- [Real-time updates](realtime-updates.md): getting new data to a client soon after it appears, by polling, long polling, server-sent events or WebSockets, and catching it up after a disconnect
- [Replication](replication.md): keeping copies of the data on several machines: who may accept a write, how many copies must have it before it counts, and what a failover can lose
- [Sagas](sagas.md): one operation done as a series of separate commits, each early step paired with an undo, for work that spans services or shards without a shared transaction
- [Sharding](sharding.md): splitting one dataset over several database machines by a shard key, which raises the limits on writes and storage and makes work across shards expensive
- [Snapshot isolation](snapshot-isolation.md): each transaction reads one consistent snapshot without blocking writers and aborts on a write-write conflict, which still allows write skew
- [Two-phase commit](two-phase-commit.md): commit on every participant or on none, by a vote and then a logged decision, at the cost of blocking when the coordinator fails
- [Two-phase locking](two-phase-locking.md): take locks as a transaction runs and release none until it takes no more, usually holding them to commit, which makes concurrent transactions serializable at the cost of waits
