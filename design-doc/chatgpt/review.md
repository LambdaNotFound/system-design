# Review ledger: ChatGPT

## Round 1

12/30/26 · design-doc/chatgpt/design.md

Summary: The Reply Owner holds: text is journaled before it is shown, and a deposed owner's next write fails. The Dispatcher has a gap: nothing takes a dead model server out of its pool, so a lost zone keeps receiving people. The arithmetic and the overload table hold.

Derivation:

- A reply outlives connections and model servers; devices read from an offset.
- Text is in two zones before anyone sees it (NFR4).
- One authority per conversation orders changes, fencing stale writers (EC5, FR3).
- Admission reserves token work, paid first, on working servers only (NFR3).
- Written, checked, shown are separate offsets (EC2, EC3).
- Caches are per person; first word holds without them (NFR2, NFR5).

Objections:

- R1-1 | blocking | No rule removes a dead or slow model server: `load` still counts its speed, and "last server" returns a quarter of sends to a lost zone, first word past 3 s (NFR2, NFR3, EC1). | How a server leaves and rejoins the pool, and the refusal when none remain.
- R1-2 | should-fix | The Dispatcher never says how a standby learns the leader is dead, or how the old one is deposed; two would each grant the whole fleet. | The takeover rule, its time, and how owners ignore a deposed dispatcher.
- R1-3 | should-fix | The simplest rival is missing: no shard owners, each reply's writer appending to its own row conditionally. | Its kill reason; 2.1 million writes a second against 2,560 looks like it.
- R1-4 | should-fix | Five DynamoDB links are dead: `db4b6c8` holds only an archive notice. LLD2 and LLD3 aren't cited in Proposed Solution. | A commit that has the pages (`bfe8e5e` does), and both citations.
- R1-5 | should-fix | No Open Question names the borrowed 56.3% cache hit rate, and "limits change" doesn't answer uncached deploys refusing 5% at the peak (NFR3). | A question on the hit rate, and a deploy fallback.
- R1-6 | should-fix | Connected devices are never counted, though each open app holds `/events` (FR3, FR4). | An estimate of open connections and what it sizes.

Spot-checks:

- Estimates | recomputed | held
- Overload table, four rows | my simulation | held
- Zone-loss recovery | my simulation | held, with dead servers removed by hand
- DeepSeek figures | pinned page | held
- DynamoDB claims | pinned pages | failed (404); text held at `bfe8e5e`
- Redis, Cassandra, vLLM | same | held
- Requirement rows, both scripts | run | held
- Backup window, commit quorum | blocked | unchecked

Verdict: revise
