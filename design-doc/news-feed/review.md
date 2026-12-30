# Review ledger: News Feed

## Round 1

12/30/26 · design-doc/news-feed/design.md

Summary: Every feed waits for all 64 change buckets, so one machine's failure can show deleted posts past NFR3's 10 seconds. A returning zone's empty text cache overloads the database that every page needs. Gathering at read, EC4's bound and most paging rules hold in a model rerun.

Derivation (before opening the design, since shortened):

- Posts and author lists are the truth, committed across zones (NFR4); feeds are rebuildable.
- Removals and EC4 need a current check every page.
- Copying the largest Pages' posts fails EC1; gathering 11,000 authors is the opposite cost.
- Paging needs a fixed bound and total order (EC2).
- Request IDs commit with their effect (EC5).

Objections:

- R1-1 | blocking | One leaderless bucket freezes every feed. The cited source allows 20 s for a one-machine partition; past about 6 s, deletes break NFR3. Open Question 2's 7 s omits polling lag. | Bound removal delay through such failovers, or stop serving those pages; correct the threshold.
- R1-2 | blocking | Cache misses go to the database. A zone returning with empty caches adds 6.2 million reads/s to 1.04 million: 246% of capacity, so every feed fails (NFR1, NFR5). | Keep a cold cache's misses off the database; add the failure mode.
- R1-3 | should-fix | Step 4 shows own posts past 30 days (FR2). A deleted text dropped after the merge ends the feed early or skips unseen posts (EC2). | Limit step 4; set the cursor from the merge.
- R1-4 | should-fix | A page server that stops hearing `applied` keeps an old bound yet passes its health check, so its readers miss new posts (NFR2). | Say how it notices and recovers.
- R1-5 | should-fix | The stored-feed rival is charged 10.2 million copies/s, the cost of copying everything. Merging all Pages at read leaves 3.1 million. | Price that hybrid; name what still kills it.
- R1-6 | should-fix | Post Index says `page` skips most lists, citing 3.8 ms, but that figure's deep pages read 6,973 of 11,000. Its sketch sits in the Appendix. | Explain deep pages; move the sketch up.

Spot-checks:

- Rules leak, repeat and miss nothing; the floor is needed | model rerun, 20 seeds | held
- Stuck bucket | same rerun | held, but 194 missed posts go unreported (EC2)
- Failover and partition times | CockroachDB Replication Layer | held
- Stored `at` can't be pushed | `txn.go` | held
- 625 reads/s per vCPU | vendor's benchmark | held
- 150 nodes | recomputed | held
- High-priority past reads | Task 2 | unchecked

Verdict: revise
