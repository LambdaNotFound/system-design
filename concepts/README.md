# Concepts

Notes on building blocks and theory: consistent hashing, replication, CAP, LSM trees, and so on. Design docs link here instead of re-explaining them.

Start one in Claude Code with `/write-concept <concept>`. Claude reads the primary sources, writes `concepts/<slug>.md` to this [spec](../.claude/skills/write-concept/note-spec.md), and adds its line to the index below. Every source in a note says whether Claude read it or cites it from memory. Annotate freely under **My notes**: Claude never edits that section, also when it revises the note.

A concept can have a crate too: `/implement-design <slug>` builds it in `src/<slug>/`, adds a `**Code:**` line under the note's title, and keeps its plan and review ledger in a folder beside the note, `concepts/<slug>/`.

## Index

- [Database types](database-types.md): the ten main categories of database, the most popular products in each, and what each gives up for what it does well
- [Deadlock handling](deadlock-handling.md): break or prevent cycles of transactions waiting on each other's locks, by lock ordering, wait-die or wound-wait, delayed detection, or timeouts
- [Follower reads](follower-reads.md): a read served by a non-leader replica at a timestamp it can prove complete, trading a few seconds of staleness for a local answer
- [Optimistic concurrency control](optimistic-concurrency-control.md): work without locks, check before the writes take effect, and retry on conflict, which wastes work on hot keys
- [Phantom reads](phantom-reads.md): rows that enter or leave a query's result because of a concurrent write, which row locks miss; stopped by range locks, a materialized row, a unique constraint or serializable snapshot isolation
- [Real-time updates](realtime-updates.md): getting new data to a client soon after it appears, by polling, long polling, server-sent events or WebSockets, and catching it up after a disconnect
- [Snapshot isolation](snapshot-isolation.md): each transaction reads one consistent snapshot without blocking writers and aborts on a write-write conflict, which still allows write skew
- [Two-phase commit](two-phase-commit.md): commit on every participant or on none, by a vote and then a logged decision, at the cost of blocking when the coordinator fails
- [Two-phase locking](two-phase-locking.md): take locks as a transaction runs and release none until it takes no more, usually holding them to commit, which makes concurrent transactions serializable at the cost of waits
