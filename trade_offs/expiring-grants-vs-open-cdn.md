# Expiring grants vs an open CDN for YouTube

Design: [youtube](../design_docs/youtube/rfc.md) · Compared with: Hello Interview's [YouTube](https://www.hellointerview.com/learn/system-design/problem-breakdowns/youtube) · Reviewed in: rounds 1 to 3 ([ledger](../design_docs/youtube/review-ledger.md)) · Decided: 12/30/26, expiring grants, by the staff engineer on the user's delegation

## What the two share

A video is cut into pieces of a few seconds. Each piece is encoded in several qualities, and the player picks the next piece's quality by the speed of its connection. Uploads come in parts and resume after a break. Pieces are served from many sites near the viewers, a [CDN](../concepts/content-delivery-networks.md). That is the core of any answer, and Hello Interview explains it better than the RFC, which takes it as known.

## The question

Copies of a video sit at many of 3,000 sites all over the world. Its owner makes it private, or a checker blocks it. How do the copies stop playing?

Hello Interview doesn't ask this. It lists uploading and watching as its two requirements and leaves the rest out. Here FR5 and NFR5 ask for it: a minute after a withdrawal no new play starts, and after five the running ones stop, "also at an edge site that is cut off".

## The answers

| | Open CDN | Links that expire | Grants, as here |
| --- | --- | --- | --- |
| A site serves | Any piece it has, to anyone who asks | Any piece whose link carries a valid signature | Only videos for which it holds a fresh permission |
| After a withdrawal | The origin asks every site to delete its copies | Links already handed out work until they expire | Sites ask again every 2 minutes, and permission ends after 4 |
| A site that can't be reached | Goes on serving until its copy runs out | Stops when the link expires | Stops within 4 minutes |
| Cost | None | Signing, and new links during long plays | Every play depends on the region that grants |

The RFC considered signed links held by the player and turned them down, because someone who keeps the key could still read leftover pieces after a deletion.

## Where they part

**Telling every site to forget can fail silently.** A purge is a message, and a site that is cut off never gets it. A permission that runs out needs no message: silence means stop. It is the same idea as the lease in [confirmed copies vs asynchronous replication](confirmed-copies-vs-async-replication.md).

The price is the other failure. With an open CDN, sites go on serving when the central system is down. With grants they'd stop after 4 minutes, which is why EC4 exists: if the deciding service itself is down, videos last known to be public keep playing for an hour. So the design needs its own copies of every decision, one in each zone, to tell "not allowed" from "can't say".

## When the open CDN is better

- Everything is public, and a withdrawal within an hour is fine. Most video on most sites.
- The CDN is bought. Expiring links are a standard feature there, and a five-minute link gives most of what grants give.
- The interviewer asks about playing and uploading, as Hello Interview does.

## The second difference: who runs the encoding

| | Hello Interview | Here |
| --- | --- | --- |
| Uploads | 1 million a day | About 20 million a day, 460/s at peak |
| Machines | Enough, added as the queue grows | 500,000 cores, against 662,000 needed at peak |
| Steps are run by | A workflow engine such as [Temporal](../concepts/temporal.md), as a graph of steps | One leader that hands out tasks by due time |
| First to finish | Not discussed | A low quality within a minute, the rest within 3 hours (NFR2) |

Once machines are short, the order of work becomes the design. Low quality goes first because it needs an eighth of the cores and makes the video watchable. Everything else waits for quieter hours. A workflow engine answers a different worry, which step follows which, and would still need such an order on top.

"Low quality first" is the cheapest idea in this design to borrow. It fits Hello Interview's graph without any change: publish as soon as the first quality is done.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Upload path | Straight to object storage with signed links, and the app reports each part | Through the API servers, which confirm a part once it is stored safely |
| Same file again | Parts are recognized by their fingerprint to resume | The same, and a second upload of a file makes a second video (FR1) |
| Video details | [Cassandra](../concepts/cassandra.md), split by video, with a cache for popular ones | CockroachDB, since settings and decisions must not be lost or reordered |
| A viral video | Copies of its details, and the CDN | Requests for the same missing piece are merged, so a million viewers cost the store three reads a piece (EC1) |
| One channel with 50,000 uploads | Not covered | Only that channel waits (EC2) |

## In an interview

Follow Hello Interview: pieces, qualities, the list of pieces that the player downloads, signed uploads, the graph of steps, the CDN. Then add two sentences. "I'd publish the lowest quality first." And, if the interviewer cares about takedowns: "A purge can miss a site, so I'd use links that expire after five minutes."

## Check your understanding

1. A site is cut off from the region but not from its viewers. Follow one running play in each of the three answers after the video is blocked.
2. Grants last 4 minutes and are renewed after 2. What happens at 30 seconds and 15? And at an hour and half an hour?
3. Low quality needs an eighth of the cores. What goes wrong if all versions of a video are encoded together while machines are short?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/youtube/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** 20 million uploads a day (half the peak of 460/s, over a day), and an eighth of the cores (82,800 of 662,000). How purges and expiring links behave is described from general knowledge of CDNs.
