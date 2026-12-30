# Review ledger: Whatnot

## Round 1

12/30/26 · design-doc/whatnot/design.md

Summary: One recorded winner holds: the version guard keeps each show one chain, and nothing is announced before it commits.
But an owner that reaches the store and not the gateways sells an item nobody can bid on.
And the overload rule accepts bids it then answers late.

Derivation:

- One owner per auction judges in arrival order, commits in batches, answers after.
- The store refuses a replaced owner; stops outlive the machine.
- Gateways push the latest versioned state, without the secret maximum.
- Bounded queues refuse the newest; shows are isolated.

Objections:

R1-1 | blocking | An owner reaching the store but no gateway keeps beating, so nobody claims its shows. Its clock runs while viewers get `PAUSED`, then it sells (EC1, NFR4). Failure Modes says another server claims them. | Losing the gateways stops the clock and hands over the shows.
R1-2 | blocking | `BUSY` tests the oldest bid's wait, not the newcomer's. In a burst at twice the judging rate, accepted bids wait up to 300 ms; at ten times, 1.5 s (simulated, EC3). | Admission bounds the new bid's own wait, commit included.
R1-3 | should-fix | Takeover trusts beats unmoved for 3 s, but a dead store node stalls ranges 2 to 7 s. If it led `servers`, all look dead, and the first to recover claims healthy servers' shows. | Takeover tells a stalled store from a dead server.
R1-4 | should-fix | When a commit lands but its reply is lost, the repeat is refused. The diagram reads refusal as a takeover and drops the show, which nobody claims: its server still beats. | Say how an owner recognizes its own commit.
R1-5 | should-fix | "Delays no other show" rests on separate loops, but the big show shares a machine with 832 others, and refusing a flood costs CPU. Placement is unstated (NFR1). | Name the limit or placement that isolates it.
R1-6 | should-fix | Kafka loses to "two writes a crash can split", but a consumer can derive each sale from the logged Close, keyed by show and auction. | Answer that version, with its real cost.

Held back: where the saved card is checked, and bidding while the payment provider is down (EC4).

Spot-checks:

- 2 to 7 s stall | `config.go` | held
- Patroni's 20 s | its docs | held
- p99 answers | own simulation | held
- Messages, CPU, storage | recomputed | held
- 150 ms rule | own simulation | failed, R1-2
- Cut-off server claimed | Fan-out | failed, R1-1
- Requirement rows, scripts | run | held

Verdict: revise
