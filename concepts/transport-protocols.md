# Transport protocols

## What it is
A transport protocol carries data between two programs over a network that only promises to try. TCP gives an ordered stream of bytes in which nothing is missing. UDP gives single packets that may be lost, repeated or swapped. QUIC, the newest, builds many reliable streams on top of UDP, with encryption included, and is what HTTP/3 runs on.

## Why it matters
A video call sends 50 small voice packets a second, and one is lost. TCP holds back the packets behind it until the lost one has been sent again, which takes at least a round trip. On a 150 ms path the listener hears a gap of 150 ms and then old sound. Nobody wants the lost 20 ms of voice a moment later: skipping it is inaudible. For a bank transfer the same behavior is exactly right. The choice also sets how long a phone waits before the first byte of anything, because each protocol spends a different number of round trips saying hello.

Used in: [netflix](../design_docs/netflix/), [whatsapp](../design_docs/whatsapp/), [google-docs](../design_docs/google-docs/) (HTTP and WebSockets, both over TCP or QUIC; no design here uses raw UDP)

## How it works
A request passes through layers. Three matter in design talks: **layer 3** (IP) finds a route between addresses, **layer 4** (TCP, UDP, QUIC) connects programs by port, and **layer 7** (HTTP, DNS, WebSocket) gives the bytes a meaning.

- **TCP** opens with a three-way handshake, numbers every byte, sends again what isn't confirmed, and slows down when the network drops packets [1].
- **UDP** adds ports and a checksum to IP, and nothing more. No connection, no order, no protection against duplicates [2].
- **QUIC** opens its connection and its encryption in one exchange. Each stream recovers from loss by itself. A connection has its own ID, so it survives a phone's move from Wi-Fi to mobile [3].

**Worked example: the first byte from Tokyo.** A phone there asks a server in Virginia, 162 ms away for a round trip [4]. DNS is already known.

| | TCP + TLS 1.3 | QUIC, new server | QUIC, seen before |
|---|---|---|---|
| Connect | 1 round trip | 1, with encryption | 0 |
| Encrypt | 1 round trip | | |
| Ask and get the first byte | 1 round trip | 1 | 1 |
| Total | 486 ms | 324 ms | 162 ms |

Nothing in the server's code changes these numbers. A connection kept open brings all three down to 162 ms, and a [server nearby](content-delivery-networks.md) brings down the round trip itself. The zero-round-trip start has a catch: an attacker who recorded the first packet can send it again, so only [idempotent](idempotency.md) requests belong in it [5].

**Head-of-line blocking.** HTTP/1.1 answers one request at a time on a connection, so browsers open six. HTTP/2 mixes many on one TCP connection, but TCP knows only one stream of bytes, and one lost packet stalls them all [6]. With QUIC, a lost packet stalls only the stream it belonged to. On a clean office line the difference is invisible, and on a mobile network with 2% loss it isn't.

## Trade-offs and variants

| | TCP | UDP | QUIC |
|---|---|---|---|
| Lost data | sent again | gone | sent again, per stream |
| Order | over the whole connection | none | within a stream |
| Round trips before data, encrypted | 2 | the application decides | 1, or 0 |
| Cost | in the kernel and network cards, cheap | cheap | more processor time per byte |
| Passes company firewalls | nearly always | sometimes blocked | sometimes blocked, so a fallback to TCP is needed |
| Pick it when | the default | late data is worthless: voice, games, telemetry | many mobile users |

**The default is TCP**, by way of HTTP. Choosing UDP means writing the missing half: what to do about loss, order, congestion and encryption. That makes sense when the answer to loss is "do nothing".

**Audio and video between people** use WebRTC, which runs over UDP. Two browsers first exchange their details through an ordinary server, called signaling. Most devices sit behind address translation, so each asks a STUN server how it looks from outside. Where a direct path fails, a TURN server relays all the traffic, and that bandwidth is the service's to pay for [7]. Hello Interview's advice is to keep WebRTC for calls and use simpler channels elsewhere [8]. [Real-time updates](realtime-updates.md) compares those.

**Direct or through a server.** In a call with n people, a direct mesh makes each phone send n - 1 copies of its video. At 1.5 Mbps and 8 people that is 10.5 Mbps up, more than many home lines carry. A forwarding server takes one copy and sends out the rest.

At ten times the users, the number of open connections matters more than bytes. An idle TCP connection costs a server some tens of kilobytes, so a million of them fit in one large machine's memory. What hurts is all of them coming back at once after a restart, each with its handshakes, which calls for [jitter](retries-and-circuit-breakers.md).

## In real systems
- **Facebook** moved more than 75% of its traffic to QUIC by 2020, and measured 6% fewer request errors, and 20% less delay for the slowest requests, than with HTTP/2 [9].
- **Discord** sends voice over UDP through its own forwarding servers, which also hides users' addresses from each other. It skips parts of standard WebRTC in its native apps to send less at the start of a call [10].
- **DNS** uses one UDP packet each way for most lookups, since a handshake would cost more than the question. Its original standard limits UDP answers to 512 bytes and allows TCP for longer ones [11].

## Check your understanding
1. A page needs 30 small files from a server 100 ms away. Estimate the time with HTTP/1.1 over six connections, with HTTP/2 and with HTTP/3, on a clean line, and say which gets worst when 2% of packets are lost.
2. A game sends player positions 30 times a second and chat now and then. Choose a transport for each, and say what a lost packet does in both.
3. A company's users complain that an app works at home and hangs at the office. The app uses QUIC. Name the likely cause and the fix in the app.

## My notes
<!-- yours -->

## Sources
1. [RFC 9293: Transmission Control Protocol](https://www.rfc-editor.org/rfc/rfc9293), IETF, 2022. Read 12/31/26.
2. [RFC 768: User Datagram Protocol](https://www.rfc-editor.org/rfc/rfc768), IETF, 1980. Read 12/31/26.
3. [RFC 9000: QUIC](https://www.rfc-editor.org/rfc/rfc9000), IETF, 2021. Read 12/31/26.
4. [Azure network round-trip latency statistics](https://learn.microsoft.com/en-us/azure/networking/azure-network-latency), Microsoft, undated. Read 12/31/26.
5. [RFC 8446: TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446), IETF, 2018. Read 12/31/26.
6. [RFC 9113: HTTP/2](https://www.rfc-editor.org/rfc/rfc9113) and [RFC 9114: HTTP/3](https://www.rfc-editor.org/rfc/rfc9114), IETF, 2022. Read 12/31/26.
7. [RFC 8825: Overview of Real-Time Protocols for Browser-Based Applications](https://www.rfc-editor.org/rfc/rfc8825), IETF, 2021. Read 12/31/26.
8. [Networking Essentials](https://www.hellointerview.com/learn/system-design/core-concepts/networking-essentials), Hello Interview, undated. Read 12/31/26.
9. [How Facebook is bringing QUIC to billions](https://engineering.fb.com/2020/10/21/networking-traffic/how-facebook-is-bringing-quic-to-billions/), Facebook, 2020. Read 12/31/26.
10. [How Discord Handles Two and Half Million Concurrent Voice Users using WebRTC](https://discord.com/blog/how-discord-handles-two-and-half-million-concurrent-voice-users-using-webrtc), Discord, 2018. Read 12/31/26.
11. [RFC 1035: Domain Names, Implementation and Specification](https://www.rfc-editor.org/rfc/rfc1035), IETF, 1987. Read 12/31/26.
