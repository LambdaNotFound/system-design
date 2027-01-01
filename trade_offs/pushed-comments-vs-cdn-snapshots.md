# Pushed comments vs CDN snapshots for Facebook Live Comments

Design: [facebook-live-comments](../design_docs/facebook-live-comments/rfc.md) · Compared with: Hello Interview's [FB Live Comments](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-live-comments) · Reviewed in: rounds 1 to 5 ([ledger](../design_docs/facebook-live-comments/review-ledger.md)) · Decided: 12/31/26, pushed comments, by the staff engineer on the user's delegation

Neither the design nor its reviews weigh the CDN answer. This note does it after the fact.

## The question

One broadcast has 8 million viewers and 10,000 comments a second. Nobody can read that, so both answers show a small selection. How does the selection reach 8 million phones?

## The two answers

| | Hello Interview, for very large streams | This design, for every stream |
| --- | --- | --- |
| Path | Once a second the last 100 to 200 comments are written to a file, which a [CDN](../concepts/content-delivery-networks.md) copies to sites near the viewers | Each phone holds a connection to one of 600 gateways, which push |
| Phones | Ask for the file every second | Wait |
| Delay | 1 to 2 seconds | 2 seconds, 5 for the shared selection (NFR2) |
| Ordinary streams | [Server-sent events](../concepts/realtime-updates.md) and publish-subscribe; the switch comes at about 100,000 viewers or 500 comments a second | The same path as large ones |
| Personal content | None, beyond the viewer's own comment | Up to 10 comments from friends every 10 seconds, and nothing from blocked people (FR2) |

## Where they part

**Is it the load?** No. One selection for everybody is one message a second for each viewer. 8 million sends a second take about 63 processor cores, spread over the gateways. Pushing looks impossible only when each viewer gets each comment, 80 billion sends a second. Both answers avoid that by choosing first.

**Is it taking comments back?** That is what drives this design, and the CDN does better here than it seems. NFR3 wants a removed comment gone from every screen within 10 seconds, even on a phone that is cut off. The design proves this with constant echoes between phones, gateways and owners: a phone without a recent proof hides everything. A file that carries the time it was made is such a proof by itself. A phone whose newest file is over 10 seconds old hides its comments, and the next file no longer holds the removed one. The age has to come from a clock the phone can trust, such as the time the CDN sends with each answer.

**Is it what differs between viewers?** Yes. A file that everyone shares can't hold:

- comments from a viewer's friends,
- the absence of people who blocked them (the phone could filter, but it would first receive the text),
- older pages that the viewer has loaded, which also need to learn of removals. The file would have to list recent removals as well.

**Price decides the rest.** At $0.01 for 10,000 requests, the list price the [url-shortener](../design_docs/url-shortener/rfc.md) design used, 8 million requests a second cost $28,800 an hour before any data. The pushed version needs 160 gateways at 50,000 viewers each. A company with its own CDN, as Facebook has, doesn't pay that price.

## When the CDN is better

- Everyone sees the same comments. Then it is the simpler design by a wide margin: no connections, no gateways, no reconnect storm when one dies.
- Crowds come suddenly. A CDN absorbs 8 million viewers who arrive in a minute, where gateways have to be running already.
- The company owns a CDN.

A mixed answer fits this design's own requirements: the shared selection from a file, and a connection for friends' comments and removals only. It would send less over connections but still need one for each viewer, so the gateways stay. That is why it gains little here.

## The second difference: one order

Hello Interview stores comments by time, and any server accepts them. Here one owner for each broadcast numbers the comments, which gives one order that never changes (FR4), and a dead owner has to be replaced within 10 seconds (NFR4). [One owner per auction vs a conditional update](auction-owner-vs-conditional-update.md) covers what an owner costs.

For live comments, time order is good enough in most products. Two comments in the same hundredth of a second may swap places when a viewer pages back, and nobody will mind.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Connection | Server-sent events: most viewers only listen | WebSocket, since phones post and send echoes |
| Which server | Viewers of one video gathered on the same servers, or a dispatcher that knows who is where | Any gateway, which subscribes to what its viewers watch |
| Choosing comments | A sample, with a rate that falls as comments rise | The broadcaster's first, then by score, 30 every 10 seconds |
| After a break | The app names the last comment it saw and gets what it missed | The last 100 of the selection, and a mark where more can be loaded (FR3) |
| Removing | Not covered; keeping comments decent is out of scope | Core (FR5) |

## In an interview

Give Hello Interview's answer in its order: push, publish-subscribe split by video, then the turn for very large streams. The CDN file is the step that its author marks as staff level, and it is worth knowing by heart. Then add the question this design starts from: "How does a removed comment leave the screens?" A file with a timestamp answers that as well, which makes a strong close.

## Check your understanding

1. The process that writes the file stops. What do viewers see after 1, 5 and 15 seconds, with and without the timestamp rule?
2. Why does a mix of file and connection still need as many gateways?
3. A stream's audience hovers around 100,000. What goes wrong at the switch between the two paths, and what calms it?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/facebook-live-comments/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** $28,800 an hour (8 million ÷ 10,000 × $0.01 × 3,600), and 160 gateways (8 million ÷ 50,000), without spares.
- **This note's own reasoning:** the timestamp in the file as proof that it is recent. The article doesn't claim it.
