# Real-time updates

## What it is
Real-time updates are the ways a server gets new data to a client soon after it appears, even though in HTTP only the client can start an exchange. The client asks repeatedly (polling), leaves a request waiting (long polling), or keeps a connection open that the server writes to (server-sent events and WebSockets).

## Why it matters
Asking often enough to look live is mostly wasted work. In the whatnot design, 3 million people watch auctions and a new price must reach them within 500 ms. Polling every 300 ms would take 10 million requests a second, and most answers would say that nothing changed [1]. Polling every 10 seconds cuts that to 300,000 and shows stale prices. An open connection costs memory while nothing happens, and sends only when there is news.

Used in: [whatnot](../design_docs/whatnot/), [facebook-live-comments](../design_docs/facebook-live-comments/), [chatgpt](../design_docs/chatgpt/), [whatsapp](../design_docs/whatsapp/), [google-docs](../design_docs/google-docs/), [uber](../design_docs/uber/), [ticketmaster](../design_docs/ticketmaster/) (polling)

## How it works
Four mechanisms carry an update; [14] compares all but SSE for a chat system:

1. **Short polling.** The client sends an ordinary request on a timer.
2. **Long polling.** The server holds the request until it has something to send or a timeout passes, and the client then asks again at once. A message takes about one network transit on average. One that arrives just after a response waits for the next request, so the worst case is over three [2].
3. **Server-sent events (SSE).** The server answers one request with the type `text/event-stream` and never finishes the response. Each event is a few lines of UTF-8 text with an optional `id`. Browsers have a client for it, `EventSource`, which reconnects by itself and reports the last `id` it saw in a `Last-Event-ID` header [3].
4. **WebSocket.** The client asks to upgrade an HTTP/1.1 request, the server answers `101`, and both sides then send text or binary messages whenever they like [4]. A later standard runs the same protocol inside one HTTP/2 stream [5].

Neither open connection stores what happens while a client is away. To close that gap, the server keeps a log of recent events with rising numbers, and the client says where it stopped.

**Worked example.** The server keeps the last 100 events. A phone has shown event 42 when its network drops for 8 seconds.

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Connection server
    participant L as Event log
    G->>P: id 42
    Note over P,G: connection lost for 8 s
    L->>L: events 43, 44
    P->>G: reconnect, Last-Event-ID: 42
    G->>L: subscribe to new events
    L-->>G: 45, held back
    G->>L: read everything after 42
    L-->>G: 43, 44, 45
    G->>P: 43, 44, 45 (the second 45 is dropped)
```

A server that reads the log first and subscribes second misses an event that lands in between. Subscribing first can only produce a duplicate, which the number exposes. A phone that returns after 300 events is past the end of the log, so it gets the current state in full and continues from there.

## Trade-offs and variants

| | Short polling | Long polling | SSE | WebSocket |
|---|---|---|---|---|
| Direction | client asks | client asks | server to client | both |
| Delay | up to the interval | one to three transits | one transit | one transit |
| Cost when nothing happens | every request | a held request, renewed at each timeout | an open connection | an open connection |
| After a disconnect | the next request gets the state | the next request names the last event | reconnect and last ID built in | the application does both |
| Picks it | seconds of delay are fine | streams are blocked on the way | one-way: prices, tokens, notices | the client also sends often, or data is binary |

For one-way data, SSE is simpler, and uploads can stay ordinary requests. WebSocket is worth the extra work when messages flow both ways in order, as in chat and shared editing.

Open connections bring costs that polling doesn't have:

- **Idle and dead connections look alike.** An AWS load balancer closes a connection that is idle for 60 seconds by default [6], so the SSE standard suggests sending a comment line about every 15 seconds [3]. A dead connection may also go unnoticed at both ends, so each side expects a heartbeat by a deadline.
- **Reconnects arrive together.** When a server holding 100,000 connections dies, its clients all return at once. The WebSocket standard suggests a random first delay of 0 to 5 seconds, then growing ones [4], which spreads them to about 20,000 a second.
- **Slow clients fill memory.** The browser WebSocket interface can't tell the sender to slow down [7]. If only the newest value matters, as with a price, the server keeps one waiting message per client and overwrites it. Chat can't drop messages, so the server disconnects the client and lets it catch up from the log.
- **Browser limits.** Over HTTP/1.1 a browser opens at most six SSE connections to a domain, counted across tabs. HTTP/2 raises that to about 100 streams [8].

WebRTC is a fifth way: two clients send to each other directly, which suits calls and shared cursors. They still need a server to introduce them, and a relay where a network blocks the direct path [15].

With more than one server, the client's connection is on one machine and the change happens on another. Three arrangements connect them:

- **Publish-subscribe broker.** Each connection server subscribes to the topics its clients watch. It is the least to build, but Redis Pub/Sub, for one, forgets what a disconnected subscriber missed [9], so the log is still needed.
- **An owner per topic.** Consistent hashing or a lease gives each topic one server, which numbers its events and sends them to every connection server that has viewers. Ordering is easy, and the owner's failure needs a takeover.
- **A directory of connections.** A table says which server holds each person's connection. It fits messages with one recipient.

At ten times the viewers, the sending dominates. A topic with 1 million viewers on 20 servers costs its owner 20 messages per event, but each server writes 50,000. When everyone sees the same thing and a second or two of delay is acceptable, the server can publish a snapshot every second and let clients poll a content delivery network (CDN) for it. Load on the origin then stops growing with the audience [10].

## In real systems
- **Slack** keeps a WebSocket per client on gateway servers and gives each channel one owner by consistent hashing. An owner sends a message to every gateway subscribed to the channel. Replacing a failed owner takes under 20 seconds, during which its channels are slow [11].
- **LinkedIn messaging** launched on SSE, because it works over plain HTTP on members' varied networks, and planned a move to WebSockets. One server held 100,000 connections after raising limits on open files and memory, at about 20 KB for each encrypted connection [12].
- **The Claude API** streams replies as SSE with named events and `ping` events. It departs from the textbook on recovery: the basic way to continue a broken stream is a new request that carries the partial text, instead of `Last-Event-ID` [13].

## Check your understanding
1. A dashboard with 2 million viewers polls every 5 seconds, and the product now asks for updates within 500 ms. Viewers never send anything. Work out the request rate if polling stays, then pick a mechanism and name the two new problems it brings.
2. A connection server subscribes a returning client only after it has read the log. Describe the event the client never sees, and why no error appears anywhere.
3. A price ticker and a group chat share one connection server, and a phone on a slow network watches both. What should the server do with each queue as it grows, and what does the phone need when it reconnects?

## My notes
<!-- yours -->

## Sources
1. [Whatnot RFC](../design_docs/whatnot/rfc.md), this repository. Read 12/31/26.
2. [RFC 6202: Known Issues and Best Practices for the Use of Long Polling and Streaming in Bidirectional HTTP](https://www.rfc-editor.org/rfc/rfc6202), IETF, 2011. Read 12/31/26.
3. [HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html), WHATWG, living standard. Read 12/31/26.
4. [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455), IETF, 2011. Read 12/31/26.
5. [RFC 8441: Bootstrapping WebSockets with HTTP/2](https://www.rfc-editor.org/rfc/rfc8441), IETF, 2018. Read 12/31/26.
6. [Edit attributes for your Application Load Balancer](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-load-balancer-attributes.html), Amazon Web Services, undated. Read 12/31/26.
7. [WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API), MDN, undated. Read 12/31/26.
8. [Using server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events), MDN, undated. Read 12/31/26.
9. [Redis Pub/Sub](https://redis.io/docs/latest/develop/pubsub/), Redis, undated. Read 12/31/26.
10. [FB Live Comments](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-live-comments), Hello Interview, undated. Read 12/31/26.
11. [Real-time Messaging](https://slack.engineering/real-time-messaging/), Slack, 2023. Read 12/31/26.
12. [Instant Messaging at LinkedIn](https://engineering.linkedin.com/blog/2016/10/instant-messaging-at-linkedin--scaling-to-hundreds-of-thousands-), LinkedIn, 2016. Read 12/31/26.
13. [Streaming messages](https://platform.claude.com/docs/en/build-with-claude/streaming), Anthropic, undated. Read 12/31/26.
14. *System Design Interview* vol. 1, ch. 12, "Design a Chat System". From memory.
15. [Real-time Updates](https://www.hellointerview.com/learn/system-design/patterns/realtime-updates), Hello Interview, 2026. Read 12/31/26.
