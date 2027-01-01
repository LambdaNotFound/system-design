# Review ledger: News Feed

## Round 1

12/30/26 · design_docs/news-feed/rfc-draft.md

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

## Round 2

12/30/26 · design_docs/news-feed/rfc-draft.md

Summary: All six round 1 objections are resolved. Marking deleted posts in the caches keeps NFR3 through a 20-second database failover, and a returning zone's empty cache no longer reaches the database. Nothing blocks. Two gaps remain in the new delete path: what an unfinished delete of a very popular post does to one database row, and whether deletes still work while a cache is down.

Derivation (standing, unchanged from round 1):

- Posts and author lists are the truth, committed across zones (NFR4); feeds are rebuildable.
- Removals and EC4 need a current check every page, however the feed is gathered.
- Copying the largest Pages' posts fails EC1; gathering 11,000 authors is the opposite cost.
- Paging needs a fixed bound and total order (EC2); request IDs commit with their effect (EC5).

Objections:

- R2-1 | should-fix | An unfinished delete leaves "deleting" for days. The largest Page's post is on 62,000 pages/s, three nodes' worth on one row. The RFC doesn't say answers are held, or what an unanswered check does. | Bound the reads per post and the mark's life; say what the page does.
- R2-2 | should-fix | "Every cache is marked before a delete is confirmed" reads as deletes failing while a cache or zone is down (NFR5). Only the Evidence table says a silent cache is skipped. | State the skip, and its cover, in the body.
- R2-3 | nit | The 7 seconds counts a page server's 5 from the answer's arrival; a slow answer adds up to 2, so 9. NFR3 still holds. | Count from the request, or say 9.

Closed: R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, all resolved.

Spot-checks:

- Rules leak, repeat, miss and show late nothing | model rerun, 40 new seeds each, polls working and stuck: 600,089 pages | held
- Marks are needed | investigator's saved runs: 1,440 late without them | held
- Unfinished delete | own arithmetic: 3.1 nodes' reads unheld, 12 reads/s if held 5 s; the model holds them | R2-1
- Higher priority pushes an open write | `queue.go` | held; with a past read, untested (Open Question 2)
- Fills can't replace a mark | memcached protocol, `add` | held
- Balancers keep all servers when all fail | AWS health checks | held
- 600,000 texts/s per cache machine | memcached blog | held as assumed; the source calls 500,000 a worst case, not "normal"
- 150 nodes, 26 caches, 60% busy with one cold | recomputed | held
- Requirement rows verbatim; both scripts, no errors; 1,479 words | run | held

Verdict: revise

## Round 3

12/30/26 · design_docs/news-feed/rfc-draft.md

Summary: All three round 2 objections are resolved. An unfinished delete now costs the database about 12 reads a second even for the most popular post, and deletes work while a cache is down. Nothing blocks. One gap remains, which rounds 1 and 2 missed: someone who deletes a post for a Page they run can still see it in their own feed for up to 7 seconds, and the requirements say at once.

Derivation (standing, unchanged from round 1):

- Posts and author lists are the truth, committed across zones (NFR4); feeds are rebuildable.
- Removals and EC4 need a current check every page, however the feed is gathered.
- Copying the largest Pages' posts fails EC1; gathering 11,000 authors is the opposite cost.
- Paging needs a fixed bound and total order (EC2); request IDs commit with their effect (EC5).

Objections:

- R3-1 | should-fix | Missed in rounds 1 and 2. Whoever deletes a Page's post can load a page still showing it for 7 seconds: step 4 rereads only the person's own posts, and page servers keep texts 5. NFR3 says at once. | Cover the person who deletes for a Page, on any device, or put that reading to the user.
- R3-2 | nit | "About 8" for an unmarked delete leaves out a page server's one-second-old knowledge and half a second of clock difference: up to 9.5. NFR3 still holds. | Say under 10, and correct the Evidence row's sum.

Closed: R2-1, R2-2, R2-3, all resolved. Round 1's stay closed.

Spot-checks:

- Unfinished deletes, held answers, skipped caches: no leak, repeat, miss or late delete | fifth model rerun, 40 new seeds each: polls working, polls stuck, a tenth of marks skipped, text reads unanswered; 1,172,604 pages | held
- R3-1 | same rerun, counting pages opened after a Page's post was deleted that still show it: 214 with polls working, 396 with polls stuck | failed
- 62,000 pages/s, 3.1 nodes, 12 reads/s, 1.3 s of 259 s | recomputed | held
- 150 nodes, 246%, 79%, 60%, 3.1 million copies/s | recomputed | held
- `add` can't replace a mark; an expired entry can't be read | memcached protocol | held
- 500,000 requests/s, "most workloads fit comfortably" | memcached blog | held; 600,000 stays an assumption
- A delete never outlives its one-minute mark | Evidence, no source | unchecked; the index covers it
- Requirement rows verbatim; both scripts, no errors; 1,486 words, Appendix 299 | run | held

Verdict: revise

## Round 4

12/31/26 · design_docs/news-feed/rfc-draft.md

Summary: Both round 3 objections are resolved. Whoever deletes a post for a Page now stops seeing it at once on any device. A model rerun found no leak, repeat, miss or late delete, even when two people delete the same post or the new check goes unanswered. Nothing blocks. Two nits remain. The database's speed and commit times are still untested.

Derivation (standing, unchanged from round 1):

- Posts and author lists are the truth, committed across zones (NFR4); feeds are rebuildable.
- Removals and EC4 need a current check every page, however the feed is gathered.
- Copying the largest Pages' posts fails EC1; gathering 11,000 authors is the opposite cost.
- Paging needs a fixed bound and total order (EC2); request IDs commit with their effect (EC5).

Objections:

- R4-1 | nit | Only the Evidence table says a delete stamps the caller's row even when someone else already deleted the post. Skipping that write shows the second deleter the post (NFR3). | Say it in Deletes.
- R4-2 | nit | Step 6 says what no answer does (503); step 4's new check doesn't. Unfinished deletes has the rule, but seems to cover marked posts only. | Say it at step 4.

Closed: R3-1, R3-2, both resolved. Rounds 1 and 2 stay closed.

Spot-checks:

- Page deletes gone at once for the deleter | sixth model extended, 120 new runs, polls working and stuck: 866,201 pages | held
- Without the rule, 599 such pages; without R4-1's write, 105 | same rerun, polls stuck | held
- Missed marks with polls stuck | same rerun: 164 late in 282,165 | held, as the RFC admits
- 9.5 s, 7.5 s, 28 s; 228,000 reads/s; 150 nodes, 246%, 79%, 26 caches | recomputed | held
- 10 TiB a node; 500 ms clocks; 20 index servers | CockroachDB docs; Facebook Multifeed | held
- 800 entries; large accounts merged at read | High Scalability | held; the source calls the merging planned
- Requirement rows verbatim; both scripts, no errors; diagrams viewed; 1,485 words | run | held

Residual risks:

- Database speed on real author lists | Task 2 measures under 300 reads/s per vCPU
- Commit times and high-priority past reads (EC4) | Task 2 shows either assumption false
- 500 ms at p99 (NFR1) | Task 5's load test misses it
- Late deletes | a missed mark and a stuck bucket together
- A post made for a Page isn't at once in its writer's own feed | the user reads NFR2 more widely than the persona

Unaddressed: R4-1, R4-2.

Verdict: approve-with-risks

## Editorial check 1

12/31/26 · design_docs/news-feed/rfc-draft.md

Summary: Both nits left at approval are resolved, and Page Load still means what round 4 approved. The text now says that deleting a post someone else already deleted still updates the second person's row, so they too stop seeing it at once. Step 4 now says a page fails when its delete check gets no answer. The sentence cut from Unfinished deletes loses nothing.

Objections: none.

Closed: R4-1, R4-2, both resolved.

Spot-checks:

- R4-1: the stamp on an already deleted post | Deletes, against Publishing's diagram and the Evidence table | held
- "Even a Page's" keeps the sense of "for a Page too" | own posts stamp `own_changed_at`, a Page's `page_deleted_at` | held
- R4-2: no answer at step 4 is `503` | Page Load's first diagram, rendered and viewed | held
- The cut rule survives for marked posts | step 6, "missing or deleting", ends in `503` | held
- Only the three named edits differ from the audited rewrite above the marker | diff | held
- Requirement rows verbatim; both scripts, no errors; 1,485 words, Appendix 299 | run | held

Verdict: approve
