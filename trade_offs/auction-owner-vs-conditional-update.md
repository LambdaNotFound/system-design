# One owner per auction vs a conditional update for Whatnot

Design: [whatnot](../design_docs/whatnot/rfc.md) · Compared with: Hello Interview's [Online Auction](https://www.hellointerview.com/learn/system-design/problem-breakdowns/online-auction) · Reviewed in: rounds 1 to 4 ([ledger](../design_docs/whatnot/review-ledger.md)) · Decided: 12/30/26, one owner per show, by the staff-engineer persona in the user's place

## These are two problems

| | Hello Interview: an eBay | This design: a live show |
| --- | --- | --- |
| Auctions at once | 10 million | 5,000 |
| Length | About a week | Seconds, extended by late bids |
| Bids on one item | About 100 in its life, one every 2 hours | 5,000 a second, 500 of which change the price |
| Bids in all | 1,400/s on average, 15,000/s at peak | 6,000/s |
| People watching one item | A few | 500,000 |
| What a bidder hears | "Received", then the price as it changes | Leading or outbid, within 200 ms |

The totals are alike. The load on one item differs by a factor of millions, and that alone picks the design.

## The two answers

**A conditional update.** The auction's row holds the highest bid. A bid reads it, and writes only if nobody changed it meanwhile, or tries again ([optimistic concurrency control](../concepts/optimistic-concurrency-control.md)):

```sql
UPDATE auctions SET max_bid = 120 WHERE id = 7 AND max_bid = 110;
```

**One owner.** One server holds the show in memory and judges its bids in order. It writes all changes judged since the last commit together, and answers once they're stored.

## Where they part

A commit that reaches two zones takes about 5 ms, and changes to one row happen one after another. So one row takes 200 changes a second.

| Changes to one item | Conditional update | One owner |
| --- | --- | --- |
| One every 2 hours | Waits for nothing | A server process for nothing |
| 100/s | Works, with some retries | Works |
| 200/s | At its limit | 1 change a commit |
| 500/s | Falls behind by 300 each second. After 10 seconds 3,000 bids wait, the last for 15 more seconds | 2.5 changes a commit |

On a 10-second countdown, a queue of 15 seconds means that the auction ends before its bids are judged.

**What the owner costs** is its replacement. When it dies mid-countdown, another has to take over, and the old one may only be slow:

```mermaid
sequenceDiagram
    participant A as Old owner
    participant S as Store
    participant B as New owner
    A->>S: change, if the version is 41
    S-->>A: stored, now 42
    Note over A: freezes
    B->>S: take over, if the version is 42
    S-->>B: stored, now 43
    Note over A: wakes, its clock has run out
    A->>S: close, sold to Ana, if the version is 42
    S-->>A: refused
    Note over A: announces nothing
```

The version is the same idea as Hello Interview's `max_bid` check. There, it guards each bid. Here, it guards each batch and the change of owner.

## Kafka in the middle

Hello Interview puts [Kafka](../concepts/kafka.md), a replicated log, in front of the bid service, so that no bid is lost in a crash or a rush. Split by auction, it also gives one consumer all of an auction's bids in order. That consumer could commit in batches, and would then be an owner under another name. Two things would still be missing for a live show. The bidder hears only "received", since judging comes later. And something must decide that the clock has run out and that no earlier bid is still in the log. The RFC rejected it on a smaller point as well: sales and history need a database anyway.

## When the conditional update is better

- Almost always. One item under about 200 changes a second, which covers every ordinary auction site. The RFC says so itself: "If far fewer or faster, the row wins."
- There's no takeover to build, test and explain.
- Any server can handle any bid.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Showing the price | [Server-sent events](../concepts/realtime-updates.md), and publish-subscribe between servers | WebSockets, since bids go up the same connection; owners send straight to every gateway |
| Ending | A periodic job, or a delayed task checked against the latest bid | The owner's clock, set back to 10 seconds by late bids |
| Posting items, search | Posting is core, search is named | Out of scope |
| Payment | Not covered | Charged once, 10 minutes to fix a declined card |

## In an interview

Ask how many bids a second the busiest item gets. For a classic auction site, give the conditional update with Kafka and server-sent events, and don't mention owners. If the answer is "a live stream with half a million viewers", compute 1 ÷ 5 ms = 200 on the board and let that number introduce the owner.

## Check your understanding

1. Commits become five times faster. At how many changes a second does the row now fail, and does the live show still need an owner?
2. In the Kafka version, a bid of $120 is in the log when the clock runs out. Describe two rules for what happens to it, and how each is explained to the bidder.
3. Hello Interview's design gets one celebrity auction with 2,000 bids a second in its last minute. What is the smallest change that saves it?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/whatnot/rfc.md) and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** a bid every 2 hours (10 million auctions ÷ 1,400 bids/s), and the queue at 500 a second (300/s × 10 s, then 3,000 ÷ 200/s).
