# Hashed codes vs a counter for URL Shortener

Design: [url-shortener](../design_docs/url-shortener/rfc.md) · Compared with: Hello Interview's [Bitly](https://www.hellointerview.com/learn/system-design/problem-breakdowns/bitly) · Reviewed in: rounds 1 to 4 ([ledger](../design_docs/url-shortener/review-ledger.md)) · Decided: 12/29/26, hashed codes, confirmed by the user at the first checkpoint

## The question

A long URL comes in and needs a short code that no other URL has. Where does the code come from?

## The two answers

| | A counter | A hash of the URL |
| --- | --- | --- |
| Code | The next number, written in letters and digits | The start of a hash of the URL |
| Shared by all servers | The counter, in Redis, taken 1,000 numbers at a time | A secret key that never changes |
| Two URLs, one code | Can't happen | Rare, and has to be resolved |
| Same URL again | A new code | The same code |
| Guessing other codes | Easy: add one | Not possible without the key |
| Length for a billion links | 6 characters | 8 in the article |

Hello Interview rates both as great and takes the counter into its final design. This design takes the hash. One row of the requirements explains it.

## Where they part

**Does the same URL get the same code?** Hello Interview makes that optional and notes that most shorteners hand out several codes, so that each user can have their own expiry date, alias and statistics. Here FR3 demands exactly one code for each URL, forever.

- **With a counter,** that takes a second table from URL to code. Two inserts for each link have to succeed together, and the table adds 26 TB at this scale.
- **With a hash,** the code is the lookup. One insert, "if this code is free", either creates the link or finds it.

The hash has one trap. Two URLs can share a code, and the loser needs another. Hello Interview's advice is to add a random salt and try again. That is fine when a URL may have several codes, and breaks the promise when it may not:

| | Random salt | Numbered attempts, as here |
| --- | --- | --- |
| First submission of URL B | `hash(B)` is held by A, so a salt gives `x7` | `hash(0, B)` is held by A, so `hash(1, B)` gives `p2` |
| Second submission of B | `hash(B)` is held by A, so a new salt gives `k9` | `hash(0, B)` is held by A, and `hash(1, B)` is B's own row |
| Codes for B | Two | One |

Every server walks the same list of candidates and stops at the same row, whoever comes first and whatever crashed before.

**The price of the hash is length.** The chance that a new code is taken is the number of links divided by the number of codes. With 182.5 billion links, 9 characters keep it at 1 in 74,000. A counter would need 7 characters for the same links.

**The key is a burden too.** Whoever learns it can test which URLs have been shortened, and replacing it means checking the old code of every URL first.

## When the counter is better

- Links carry their own alias, expiry or statistics, so one code for each URL is wrong to begin with. That is most real products, and Hello Interview's requirements.
- The shortest possible code matters, for print or for reading aloud.
- Codes may be guessed. Where they may not, Hello Interview scrambles the number with a secret before writing it out.

One detail to know about the counter: Redis confirms before copying, so a failover can set it back, and numbers already used come round again. The unique constraint on the code catches them, which makes that constraint part of the design and not a spare.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Alias and expiry date | Two of four core requirements | Out of scope, and links never expire (FR4) |
| Redirect | 302, so browsers ask again and links can change | 301, since a link never changes |
| Scale | A billion links, about one new link a second, 100 million users a day | 182.5 billion links, 5,800 submissions/s, 580,000 opens/s |
| Database | PostgreSQL on one server, 500 GB | DynamoDB, 57 TB before copies |
| Cache | Redis, then a CDN at the edge | In the open servers' own memory, reached through proxies that send each code to one server |
| Code not found | Not discussed | Never answered from a cache, so a new link can't read as missing (EC4) |

The user was offered a shared Redis cache at the third checkpoint and kept the proxies. A CDN was rejected for about $300,000 a month in request fees and a promise of 99.9%, below NFR4's 99.99%. At Hello Interview's scale, or with a cheaper contract, both are the easier answers.

## In an interview

Include alias and expiry. Name both ways to make codes, choose the counter, and explain batches and the unique constraint. Then ask: "Should the same URL always return the same code?" If yes, switch to the hash and show the salt trap. Use 302 unless links are permanent.

## Check your understanding

1. A third URL's first two candidates are both taken. How many reads and writes does its submission make, and its next one?
2. Links may now be deleted. Which step of the numbered attempts breaks, and what has to stay in the table?
3. The counter's batches are 1,000 numbers, and a server dies with 400 left. What is lost, and does it matter?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/url-shortener/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article with its folded sections open.
- **This note's own arithmetic:** 7 characters for a counter (62^6 is 56.8 billion, 62^7 is 3.5 trillion).
