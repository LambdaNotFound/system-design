# Summed windows vs running totals for YouTube Top K

Design: [youtube-top-k](../design_docs/youtube-top-k/rfc.md) · Compared with: Hello Interview's [YouTube Top K](https://www.hellointerview.com/learn/system-design/problem-breakdowns/top-k) · Reviewed in: rounds 1 and 2 ([ledger](../design_docs/youtube-top-k/review-ledger.md)) · Decided: 12/31/26, summed windows, by the staff engineer on the user's delegation

## The question

"The most viewed videos of the last hour" changes every minute, because new views come in and old ones drop out. Is the hour's count kept up to date, or added up again each time?

## First, which window

| | Clock hours (tumbling) | The last 60 minutes (sliding) |
| --- | --- | --- |
| At 10:06 it covers | 9:00 to 10:00 | 9:06 to 10:06 |
| Changes | Once an hour | Once a minute |
| Old views leave | All at once, with the old table | One minute at a time |

Hello Interview proposes clock hours and waits for an objection, which is a good move: most of the difficulty vanishes. Sliding windows come last, as a harder version. FR1 here asks for sliding ones, so this design starts where the article ends.

## The two answers, for a sliding window

**Running totals, Hello Interview.** One database table for each window holds a total for each video, with an index by total. Every minute, each total goes up by the newest minute's views and down by the views of the minute that leaves. The top 1,000 are read from the index, and a timer puts them into a cache.

**Summed windows, this design.** Each video has a count for every minute. Every list adds up its 60 or 1,440 counts from the start. Nothing is ever subtracted.

## Where they part

A running total is right only if each view is added once and subtracted once. Late views break that quietly. Take one view that started at 10:05 and arrives at 11:10:

| Time | Event | Running total for the last hour | Summed |
| --- | --- | --- | --- |
| 11:05 | Minute 10:05 leaves | Subtracts what 10:05 has: nothing yet | Stops reading 10:05 |
| 11:10 | The late view arrives | If added as new: one too many, for good | Adds to the 10:05 count, which this list no longer reads |

The repair is to check whether the view's minute is still inside each window before adding. Every correction then needs the same care, in every table. In this design, views may come 24 hours late (FR2), and a judge can take back views from any minute of the last 31 days (FR3). Both change one count, and every later list is right without further rules.

Hello Interview avoids the case instead. It waits 30 seconds for late views, and later ones don't count. For a chart that is a sensible rule.

## What summing costs

| | Size | Time |
| --- | --- | --- |
| The day, by minute | 192 GB, 5.3 GB of memory on each of 72 machines with two copies | 0.23 s for one of 256 parts, on one core |
| 30 days, by hour | 1.3 TB, 36 GB on each machine | 36 s from disk, estimated |
| Ever | 912 GB | Too much each minute, so this one is a running total |

The last row matters. Even here one list keeps a total, because views never leave "ever". The rule is to sum where things leave and to keep totals where they don't.

Running totals need far less: a handful of databases, and work only for videos that had views in one of the two minutes.

## When running totals are better

- Windows follow the clock. Then nothing is subtracted, and a total is a plain sum.
- Late views may be dropped, and views are never taken back.
- A nightly recount is acceptable as a cure for small errors. This design runs one as well, as an alarm (FR5).
- The team wants PostgreSQL and a timer, and not a counting system of its own.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Load | 70 billion views a day, 700,000/s | 12 billion a day, 280,000/s at peak |
| Counting | [Flink](../concepts/flink.md), a stream processor, adds up each hour or minute before writing | Purpose-built programs, two copies in different zones |
| One very popular video | Views split by video, so one machine gets all of them, adding in memory | Split by view, so that a video with 30% of all views spreads out |
| The same view twice | Flink's checkpoints protect against its own restarts | Each view's ID is remembered, so a sender may repeat (FR2) |
| A missing source | Not covered | A list says what share of senders was late or silent, and is skipped beyond a limit (NFR3) |
| Reading | A cache filled ahead of time, old lists kept for hours | The same idea: every read server holds the finished lists |
| Approximate counting | Ruled out by the requirement | Ruled out: 1.2 GB against 2.4 GB exact |

One doubt the review left open is about Flink (R1-6). The design rejects it because lists would wait while a lost machine's data is restored, 6 minutes at a guessed 100 MB/s. At 250 MB/s, a fifth of a 10 Gbit/s network card, that argument is gone. Flink may well be the better answer here too.

## In an interview

Offer clock hours first. Then follow Hello Interview: a log of views split by video, adding up in batches, a table for each window, the finished list in a cache, and "the top K of each part, merged, holds the overall top K". If asked for a sliding hour, give the plus-and-minus version and name its weakness with the view from 10:05.

## Check your understanding

1. Why does merging the best 1,000 of each part give the right answer when videos are split by ID, and the wrong one when views of a video are spread over parts?
2. In the running version, the job runs the 11:05 update twice after a crash. What does the list show, and what would make the update safe to repeat?
3. A list of the last 7 days is requested. Which of the two kinds of count would this design use, and how large is it?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/youtube-top-k/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own example:** the view from 10:05. The article doesn't discuss late views in the sliding version.
