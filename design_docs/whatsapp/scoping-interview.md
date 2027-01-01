# Scoping interview: WhatsApp

Scoping record: design_docs/whatsapp/scoping-record.md

The answers here come from a persona, at the user's request on 12/29/26, and are not the user's approval. On the same day the user left the choices that shape the system to the persona too ("let the staff engineer persona to make a call for these design questions"), so those stand as the persona's call. Later that day the user handed over signing as well ("let the persona sign the requierments too"): the persona signed on 12/30/26 (SO1), and the user has not read or approved the doc. `(guess)` marks an answer the persona gave from judgment, with no source behind it; `[read]`, `[arith]` and `[memory]` are its own marks for a page it opened, its arithmetic, and what it remembered; "RU" marks what it wants the real user to confirm. [1] to [20] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> A phone messaging service. A person sends a text message to one person or to a group, and every device of every recipient gets it: in well under a second if the device is connected, otherwise when it next connects, up to 30 days later. The server is a relay and not an archive: it holds a message until it is delivered, then deletes it.
>
> Basis: WhatsApp's own behavior. The privacy policy says delivered messages "are deleted from our servers" and undelivered ones are kept "in encrypted form on our servers for up to 30 days" [read] [5]. Limiting v1 to text is my cut (guess).
> Confidence: high on relay and 30 days, medium on text only. RU: text only.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> For people who use it in place of SMS and calls to friends and family, mostly on phones with bad networks. Three roles matter: the sender, who reads the ticks as a promise; the recipient, who may be offline for days; and a group member, who may be added or removed mid-conversation. Also affected: the on-call engineer when a million phones reconnect at once, and Apple's and Google's push services, which we depend on to wake a sleeping phone and don't control. Businesses, advertisers and moderators are not users of this version.
>
> Basis: judgment (guess).
> Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> For the system, five checks I would run:
>
> 1. Kill a connection server mid-delivery. Every message that showed one tick still arrives.
> 2. Keep a phone off for 29 days, then turn it on. It gets everything, each message shown once, in chat order. At 31 days the old ones are gone and the sender still sees one tick.
> 3. Send, lose the network before the tick, let the app retry. The recipient sees one message.
> 4. Post to a full 1,024-member group. Connected members get it inside the latency target.
> 5. Remove a member while others are typing. Nothing accepted after the removal reaches them.
>
> For the document: someone can present it in 45 to 60 minutes, redo every number by hand, and answer "what exactly does one tick promise, and what breaks that promise?" without notes.
>
> Basis: judgment (guess); 30 days as in F1; 1,024 from [15], which says the Help Center "still lists the maximum group size as 1,024 members" [read].
> Confidence: medium. RU: whether these five are the checks they care about.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> - Must: the size caps you gave me (5 FR, 5 NFR, 5 EC, 550 words, 45 a row, 130 for the Problem Statement), and an RFC that fits a 45 to 60 minute interview.
> - Must: the server treats message content as bytes it cannot read. I impose this one. It rules out server-side search, content filtering and dedupe by content. Key exchange itself is out.
> - Must not: keep message history on the server after delivery.
> - No deadline, no existing system to integrate with, no required product or cloud, and no earlier version that I know of (guess). I looked only at `scoping-interview.md`, so check that last point.
>
> Basis: caps from your brief; the rest judgment (guess).
> Confidence: high on the caps, medium on the rest. RU: opaque content as a hard constraint, and that no product is required.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> Read these four first:
>
> 1. [1] : the interview version of this problem, with its requirements, load estimate and six deep dives.
> 2. [2] : version 10, October 30, 2026. Pages 13 to 20 only: sending to several devices, group fan-out, stale device lists. The rest is cryptography we don't need.
> 3. [3] : a write-up of a 2014 WhatsApp talk. Old, but the only page I found with connections, logins, messages in and messages out for the same system. Also a real outage.
> 4. [4] : what each tick means, groups and linked devices included.
>
> Then, for single facts:
>
> - [5] : 30 days, delete on delivery.
> - [6] : page 1, the 30 million messages a second record.
> - [7] : "more than 2 billion daily actives each on Facebook and WhatsApp". A third-party transcript.
> - [8] : 100 billion a day, from 2020.
> - [9] : Messenger's move from pull to push, with an ordered queue and separate pointers into it. The closest published design to our hard part.
> - [10] : phone plus "up to four other nonphone devices".
> - [11] : group sizes, message sizes, media share. Its sample is 209 people, average age 21, one German campus, 2014. Shape only, not scale.
> - [13] : what turning everything back on at once risks.
> - [14] : Alex Xu's chat chapter.
>
> From DDIA, the parts on unreliable networks and on message brokers with acknowledgements and redelivery apply [memory]. I didn't open it, so don't cite it from me.
>
> Know before you read: the sources describe different systems.
>
> | | Hello Interview | Alex Xu | WhatsApp itself |
> |---|---|---|---|
> | Group limit | 100 | 100 | 1,024 (1,500 reported by WABetaInfo in November 2026, not confirmed by WhatsApp) |
> | Server keeps messages | until delivered, 30 days at most | forever | until delivered, 30 days at most |
> | Load | 200M users, 4B messages a day | 50M daily users | 2B+ daily users, 100B messages a day (2020) |
> | Encryption | exhaustive security out | out at first | end-to-end |
>
> I follow the last column. Alex Xu's "forever" makes it a different design: a history store with a chat on top. Don't mix the two.
>
> Basis: the pages above [read].
> Confidence: high.

The dump that came with F5, in the persona's words:

> "A WhatsApp" isn't a scope. It's at least four systems: message delivery, media storage, calls, and identity with keys. The interesting one is delivery. I'd spend everything there.
>
> The one sentence I'd defend in the review: one tick means we have it and won't lose it. Everything hard follows from making that true while phones come and go.
>
> What makes it hard, two things. First, delivery across a connection that lies. The server thinks the phone is on machine A; it dropped a minute ago and is now on machine B. Second, the number of open connections and how fast they churn. Message volume by itself is just a lot of small independent writes, which split cleanly.
>
> Load. 2B daily users [read, gloom.sh]. 100B messages a day [read, TechCrunch 2020]; Meta hasn't published a newer daily total that I could find, so take it as a floor. That's 50 per daily user. 100B / 86,400 = 1.16M sends a second on average [arith].
>
> Peak. In 2014: 19B messages in a day, 342K a second in at peak [read, High Scalability]. 19B / 86,400 = 220K, so peak was 1.6 times average [arith]. The Würzburg logs put 7.72% of posts in the busiest hour against an even 4.17%, 1.9 times, in one time zone [read + arith] [12]. Call it 2x: about 2.3M a second on a normal evening; I'd round up to 3M (guess).
>
> Then the awkward number: "peaking at 30 million messages sent per second during the World Cup Final" [read, Meta Q2 2026 transcript, page 1]. That's 26 times the 2020 average and 13 times my normal peak [arith]. I can't tell whether Meta counts a group message once or once per recipient, or whether the 100B counts the same way. So don't divide one by the other and call it a fact. What it does show is that spikes are synchronized: a goal is scored and everyone types. My lean: meet the latency target at 3M a second, and at 30M a second still lose nothing we accepted, but let delivery run late (guess). RU.
>
> Fan-out. 2014: 40B out for 19B in, 2.1 deliveries per message [read + arith]. On 100B that's 210B deliveries a day, 2.4M a second on average [arith]. If the mean group has 9 people, so 8 recipients, a ratio of 2.1 means about 16% of messages go to groups: 1 + 7g = 2.1 [arith on two unrelated sources, so rough]. I saw 41% in a search snippet, could not find it in the paper I opened, and am not using it.
>
> Average fan-out is small and the worst case isn't. A full group with everyone on five devices: 1,023 x 5 + the sender's other 4 = 5,119 copies from one send [arith]. Most groups are tiny: mean 9, median 6 [read, Würzburg]. Design for the small ones, survive the big one.
>
> Connections. 2014: 147M connected at peak on 465M monthly users, 32% [read + arith]. On 3B monthly users that's about 950M open connections [arith]. The 3B is from search results quoting Zuckerberg in 2025; I didn't open a primary page. In 2014 they ran about 1M connections a server, down from 2M because the servers were busier [read]. So around 1,000 connection servers, and one crash drops a million phones.
>
> The number I find most useful: 230K logins a second at peak against 147M connections [read]. 147M / 230K = 640 seconds, so a connection lasted about 11 minutes [arith], or about 21 if that count includes disconnects, which the wording allows. Scaled to 950M that's up to 1.5M connection changes a second, as many as there are messages sent. "Where is this phone?" gets written as often as messages do. Going offline is the normal case, not the exception.
>
> Size. Average text message 317 bytes on the wire [read, Würzburg 2016]. I'd allow 1 KB with metadata and encryption (guess). Keeping every message forever would be 100B x 1 KB x 365 = 36.5 PB a year before replication [arith]. As a relay, if 10% of deliveries wait 12 hours on average (guess), that's 2.4M x 10% x 43,200 s = 10.5B copies, about 10 TB [arith]. The dead phones cost more: if 5% of copies go to devices that never come back (guess), 210B x 5% x 30 days = 315B copies, 315 TB [arith]. So the 30-day expiry sets the storage size, more than traffic does.
>
> Media is the bytes: 6.53% of group posts, 225 KB each, 86% of traffic [read, Würzburg; 2014 sizes, larger now]. 100B x 6.53% x 225 KB = 1.5 PB a day against 32 TB of text [arith]. And yet it wouldn't change the delivery design: upload to blob storage, send a pointer as an ordinary message, which is what the whitepaper describes on page 17 [read]. Known pattern, separate path. I'd leave it out and make sure a pointer fits in a message. Hello Interview has it in its core list, so this is a real choice. RU.
>
> Why the simple version fails. Polling: 950M phones every 10 seconds is 95M requests a second to find 2.4M messages, so about 1 in 40 finds anything [arith], and it's still 5 seconds late on average. Hold a socket and push: the phone goes into a tunnel, the server's TCP connection looks fine for minutes, the push "succeeds" and the message is gone. So: store first, push second, delete only when the phone says it has it.
>
> Even that has a hole, and it's the one I'd want in a deep dive. The phone reconnects to B and collects its waiting messages. At the same moment a new message is stored and pushed to A, the old address. The phone already did its collection, A's push goes nowhere, and the message sits safely stored with nobody telling the phone. Not lost, but stuck until the next reconnect, maybe 11 minutes. The user calls that broken. I'd want a bound on it: a connected phone never waits more than some seconds for a stored message. 10 to 30 seconds (guess).
>
> More of the same family. The phone stores the message, its acknowledgement is lost, we send it again: the phone must recognize it. The sender never sees the tick and retries: same message, not a second one, so the message's identity has to come from the sender's phone. That's hard to change later. The phone acknowledges before saving and then dies: we've deleted the only copy. So acknowledge means saved.
>
> Several devices. Phone plus up to four [read, Meta 2021]. I want this in v1, because it decides whether waiting messages belong to a user or to a device, and changing that afterwards means migrating everything. There's a trap in the ticks: the Help Center says a message delivered to a linked device can show two ticks "even when the recipient's primary phone is off" [read]. So "delivered" is true at the first device, but the server can't delete until every device has it or 30 days pass. Two different conditions. Copying old history to a newly linked device: out, the phone does that itself [read, whitepaper page 20].
>
> Also from the whitepaper: in a one-to-one chat the sending phone encrypts once per device, so the sender must know the recipient's device list, and it can be out of date; the server compares and asks for a resend to the missed ones (page 20) [read]. In a group the phone sends one ciphertext and the server copies it to everyone (page 18) [read]. If content is only opaque bytes to us, I'd simplify: one payload in, server copies it to the devices, in both cases (guess). Say it's a simplification in the review, because someone will ask.
>
> Ordering. The encryption doesn't need it: messages "can arrive delayed, out of order, or can be lost entirely without any problems" (page 16) [read]. So it's a product decision. I want everyone in a chat to end up with the same order, and one person's messages never swapped (guess). A late message slots into its place; we never hold back newer ones to wait for it. No order across chats. Sender clocks can't decide it, phones are wrong by minutes [memory].
>
> Ticks. Sent, delivered, read. In a group the second tick appears when everyone has received it, the blue ones when everyone has read it [read, FAQ]. Volume isn't small: up to two receipts per delivery, 420B a day, 4.9M a second, four times the sends [arith]. One post in a full group returns up to 2,046 receipts to one phone [arith]. Receipts can be late, merged or dropped if a later one covers them. Messages can't. I'd say that explicitly, since it's where load gets shed first.
>
> Groups and membership. Removed member: nothing accepted after the removal, on any device. New member: nothing from before. "After" has to mean the chat's order, not a clock. Admin roles, invites, group names: out, except that someone can add and remove.
>
> What goes wrong in production. Mass reconnect. WhatsApp, February 22, 2014: a router dropped a VLAN, a mass disconnect and reconnect followed, 210 minutes down, internal queues went "from zero to 4 million within seconds", and load wasn't the cause [read, High Scalability]. Meta, October 2021: restoring everything at once "could potentially cause a new round of crashes due to a surge in traffic" [read]. If a fifth of the phones, 190M, drop together, that's 128 seconds' worth of all normal logins arriving at once [arith], and each one also asks for its waiting messages. That's the second deep dive for me.
>
> Also: one server slow rather than dead, so it keeps its million phones and delivers nothing. A huge group during a match. A phone that's been off 29 days and wants thousands of messages at once while new ones arrive. A bug that acknowledges what it didn't store, which deletes real messages and looks healthy on every graph. For that last one I'd want a measurement: test messages end to end, and the age of the oldest undelivered message for a connected phone.
>
> Fatal: losing a message after one tick. Delivering to someone who shouldn't have it, a removed member above all. Showing two ticks when no device has it, since we delete on the same signal. Being down for hours: for many people this is the phone.
>
> Annoying: a duplicate the app hides. A few seconds late. A receipt that arrives late. A missed push notification, as long as the message is there on opening the app. Two messages from different people swapped for a moment before settling. Being unable to send for a minute, because the phone keeps the message and retries.
>
> So when parts of the system can't reach each other: no tick rather than a false tick. Sending can wait on the phone. Prefer late over lost.
>
> Targets I'd propose, all (guess) until the numbers round. Both online: 500 ms at p99 from the server receiving a message to writing it to the recipient's connection; Hello Interview uses 500 ms too [read]. Measure at our edge, because we don't own the mobile network. Availability 99.99%, 53 minutes a year [arith]; that 210-minute outage alone would have cost four years of it. One tick survives losing a whole datacenter. I'd not promise it survives losing a whole region, because then every tick waits for another continent. RU on that one.
>
> Presence, last seen, typing: out, and this is the cut most likely to be argued with. The naive version is expensive: 1.5M connection changes a second pushed to 59 chats each is 88M updates a second, 36 times the message deliveries [arith; 59 is the Würzburg student average]. Nobody is harmed if it's missing. If the user wants it, it should replace something, and only be fetched when a chat is open. RU.
>
> Push notifications to a sleeping phone: in, as a best-effort wake-up through Apple and Google, never counted as delivery (guess).
>
> Out, and why. Media upload: known pattern, separate path. Calls: a different system. Key exchange and device verification: a security design of its own, and we only carry bytes. Registration, phone number checks, contact lookup: assume an authenticated user ID and device ID. Status, channels, communities: broadcast, closer to a news feed. Edit, delete, reactions, replies: more messages that point at a message, nothing new in the design. Disappearing messages, search, backups: the phone's job once we don't keep history. Spam and blocking: real, but would eat the hour. Businesses, payments, assistants: out.
>
> Rough shape of the five and five, so you can argue with it. FR: send one-to-one; send to a group of up to 1,024; get what you missed, up to 30 days; all your devices; sent, delivered, read. NFR: nothing lost after one tick; latency; scale and spike; availability; server can't read and doesn't keep. EC: reconnect during delivery; sender retry; offline past 30 days; removed during a send; mass reconnect. Past 30 days is an exception to the no-loss row and should name it.
>
> What the real user should confirm:
>
> 1. Text only, with media out. Medium confidence, and Hello Interview disagrees.
> 2. Presence and last seen out. Medium.
> 3. Several devices per user in. High that it changes the design, medium that they want to spend a row on it.
> 4. WhatsApp's own scale (2B daily users, 100B messages a day) over Hello Interview's 4B a day. Medium.
> 5. The 30M a second spike: nothing lost, delivery may run late. Low, since it's unclear what Meta counts.
> 6. Groups of 1,024 over the 100 in both study sources. High.
> 7. Content opaque to the server, encryption protocol out. High.
> 8. One tick survives losing a datacenter but not a region. Low, a taste question about latency against durability.

### F6
Question: Is this restatement right? People message friends and family, one to one or in groups, from phones that keep dropping off bad networks. What they need is a promise: one tick means the service has the message and will get it to every device it was meant for, within 30 days, even if servers fail on the way. The service is a relay: it can't read a message, and it deletes each copy once it's delivered. Message volume isn't the hard part, since messages are small and independent. The hard parts are knowing which server a device is connected to when that changes every 11 to 21 minutes, telling a dead connection from a live one, and taking the load when a large share of devices reconnects at once.
Default: yes.
Asked: 12/29/26
Answer: Restatement. In the persona's words: (12/29/26)

> Mostly yes, with three fixes.
>
> - "Will get it to every device within 30 days" promises delivery by a date. The promise is: every device that connects within 30 days gets it.
> - "Knowing which server a device is connected to" is already a design. Say "knowing how to reach a device".
> - "Changes every 11 to 21 minutes" is arithmetic on one 2014 figure. Say "every 10 to 20 minutes, on 2014 figures", or leave the number out of the Problem Statement.
>
> If you take my 1.3, the person is who we promise to, and devices are how we keep it.
>
> Basis: judgment (guess); [3] for the interval. Confidence: high.

### F7
Question: Four coverage rows get no round and a default each: why now, a design exercise with no live system; existing state, greenfield with nothing to migrate; blast radius, the only callers are the service's own phone and desktop apps; operations, left to the RFC's Failure Modes, with your two measures (test messages sent end to end, and the age of the oldest undelivered message for a connected device). Any of them wrong?
Default: none is wrong.
Asked: 12/29/26
Answer: Rows with no round. In the persona's words: (12/29/26)

> None is wrong. One addition to blast radius: the callers are our own apps, but people don't update them, so message identity and the send call are hard to change once shipped.
>
> Basis: judgment (guess). Confidence: high.

## Round 1 of 3: Problem and core behavior

### 1.1
Question: Are messages end-to-end encrypted, and what do the servers then have to do about it? Your F4 says the server carries bytes it can't read, and your dump simplifies to "one payload in, server copies it to the devices, in both cases". Page 13 of [2] says a one-to-one message is encrypted separately for each device, and page 20 says a device missing from the sender's list can't read it at all. So a server that copies one payload to a laptop linked a minute ago delivers something the laptop can't open, while the sender sees two ticks.
Options: (a) end-to-end encrypted, with the servers' part of it in scope: they keep each device's public keys, hand them out, know every person's current devices, and tell a sender whose list is out of date which devices it missed. Costs: no server-side search, spam filter or restored history; words in the RFC for the keys and the stale list; and a replaced phone can't read what was waiting (1.3). (b) End-to-end encrypted, with everything about keys declared out: the server copies opaque bytes. Costs: the design is silent on how a newly linked device reads anything, which an interviewer will ask, and "delivered" can mean "arrived unreadable". (c) Encrypted only between the app and the servers. Costs: a breach or a court order exposes every waiting message, and it's a different product, the one in [14]; it buys search, spam filtering, history on a new phone, and one copy per message.
Recommendation: (a), with the cryptography itself out: the RFC names the Signal protocol and moves on. How many ciphertexts a message takes stays with the design, since your one-payload idea works too if the app shares its key with each device first, as groups do.
Asked: 12/29/26
Answer: Encryption: (a). In the persona's words: (12/29/26)

> You read page 13 and page 20 correctly, and my one-payload simplification was wrong for one-to-one chats. No ciphertext exists for a device the sender didn't list, so copying bytes to it delivers noise and then shows two ticks. I withdraw it. Leaving the number of ciphertexts to the design is right.
>
> Two things to add. "Delivered" should mean a device could read the message and has saved it, not that bytes arrived. And groups have the same problem: the server copies one ciphertext, but a new member or a newly linked device can't read it until the sender's app has sent it the key (page 18).
>
> Out by name: the Signal protocol itself, one-time keys, and checking a contact's keys.
>
> Basis: [2] pages 13, 17, 18, 20 [read]. Confidence: high. RU: top of the list.

### 1.2
Question: Does one person use several devices at once?
Options: (a) yes, a phone and up to four others, each connected on its own and each with its own copy of what's waiting. Costs: up to five times the copies, "delivered" and "may be deleted" become two different conditions, and the servers must know who has which devices. (b) One phone. Costs: no laptop, and adding it later moves every waiting message from a person to a device; it buys the simplest design, where delivered means deletable. (c) Several, all going through the phone, as WhatsApp did before 2021 [10]. Costs: nothing works when the phone is off; the servers see one device.
Recommendation: (a). It decides who a waiting message belongs to, and [1] raises it as a follow-up anyway.
Asked: 12/29/26
Answer: Several devices: (a). In the persona's words: (12/29/26)

> Yes, a phone and up to four others. It decides who a waiting message belongs to, and with 1.1(a) the messages are per device anyway, so (b) would save less than it looks.
>
> This changes my load figure for round 2. The 2.1 deliveries per message is from 2014, before linked devices. If a person averages 1.3 devices (guess), a one-to-one message makes 1.3 copies for the recipient and 0.3 for the sender's own, 1.6 in all. A group of 9 makes 8 x 1.3 + 0.3 = 10.7. With 16% of messages in groups: 0.84 x 1.6 + 0.16 x 10.7 = 3.1 copies per message, or about 3.5M a second on average [arith].
>
> Basis: [10], arithmetic, 1.3 is a guess. Confidence: high on (a), low on 1.3 devices. RU.

### 1.3
Question: Encryption and the tick clash when a phone is replaced. Messages with one tick are waiting for the old phone, encrypted to its keys. The new phone can't read them (page 20 of [2]: a device not listed when the message was sent can't read it), and the service can't encrypt them again. What does one tick then promise?
Options: (a) the promise is to devices, not to people: removing or replacing a device drops what was waiting for it, as a named exception, and the sender keeps one tick unless another device got it. Costs: real loss after one tick, for the person who lost a phone. (b) The sender's app keeps the message and sends it again, encrypted for the new device, when the server says the device changed. Costs: it needs the sender to come online again, a rule for how long, and a row. (c) Leave replacing a phone out. Costs: an interviewer who knows encryption finds the hole.
Recommendation: (b) if it fits in an edge case, because it keeps the promise as people understand it, and it's the same resend that page 20 describes for a missed device. Otherwise (a).
Asked: 12/29/26
Answer: Replaced phone: (b), but it isn't the resend on page 20. In the persona's words: (12/29/26)

> Page 20 covers linked devices only, "within a short duration after the initial message sending", and it leaves out the companion devices of a recipient who registered on a new phone. So don't cite it for this case.
>
> The source you want is [16]. For a message with one tick, the sender's app shows that the safety number changed, "re-encrypts the message, and delivers it". Once two ticks show, "it can no longer be asked to re-send that message". [17] describes the same thing from the user's side: a placeholder after replacing the phone, and advice for both people to be online at the same time.
>
> Why not (a): a person receives about 105 messages a day (210B / 2B) [arith]. Lose a phone, replace it two days later, and about 210 messages with one tick are gone. That's when people need them most, and the sender's phone still holds every one.
>
> The rule I'd write:
>
> - Resend only if none of the person's devices had the message. That's also what stops a server from asking for old conversations again.
> - Automatic, up to 30 days after the message was first accepted, with the same identity and the same place in the chat.
> - If the sender never comes back online, the message is lost. Name that as an exception to the no-loss row.
>
> The cost your option (b) leaves out: someone who takes over a phone number receives the waiting messages too. That was the public argument in 2017, and WhatsApp chose delivery over asking the sender first [16]. I'd choose the same and say so in the review.
>
> It fits in one edge case together with the stale device list, since in both the sender's app encrypts again. A draft, 45 words:
>
> > A recipient replaces a phone before a message reached any device, or links one the sender's app didn't list. The sender's app encrypts the message again when next online, within 30 days. If it never is, the message is lost, as an exception to NFR1.
>
> A new phone also revokes every linked device (page 35), so they need linking again. Out of scope, but it means the new phone is the only target of the resend.
>
> Basis: [2] pages 20 and 35, [16], [17] [read]; the 30-day limit is mine (guess). Confidence: medium. RU: automatic resend over asking the sender first.

### 1.4
Question: How large can a group be?
Options: (a) 100, as in [1] and [14]. Costs: it isn't WhatsApp; the copies can be made while the sender waits. (b) 1,024, as in the Help Center [15]. Costs: one message becomes up to 5,119 copies, so copying has to go on after the tick, and one busy group is a load problem of its own. (c) 1,500, reported in November 2026 and not announced [15]. Costs: a source nobody can check, for the same design as (b).
Recommendation: (b).
Asked: 12/29/26
Answer: Group size: (b), 1,024. In the persona's words: (12/29/26)

> Yes. One cost to add: when a member leaves, everyone's key is thrown away (page 18). In a full group with everyone on five devices, the next post by each member first sends a key to about 5,100 devices. If all of them post, that's about 5.2M small messages after one removal [arith: 1,023 x 5,114]. A worst case, but it belongs in round 2, and it's a better argument against 1,500 than the missing announcement.
>
> Don't write "copying goes on after the tick" as a requirement. The requirement is that the tick doesn't get slower as the group grows.
>
> Basis: [15], [2] page 18, arithmetic. Confidence: high. RU: top of the list.

### 1.5
Question: Text only, or photos and files too? [1] has media in its core list; you cut it.
Options: (a) text only, with media named out. Costs: a study partner following [1] misses a piece. (b) Text, plus a message that can carry a pointer to an encrypted file the app has already uploaded. Costs: half a row and a paragraph in the RFC; the file store's own 30-day cleanup comes with it. (c) Media in full. Costs: a row, and one of the two deep dives' worth of attention goes to a known pattern.
Recommendation: (a).
Asked: 12/29/26
Answer: Media: (a). In the persona's words: (12/29/26)

> Text only. With 1.1(a) the server can't tell a text from a pointer to a file, so (b) needs no requirement: the app can already send one. Put it in the out-of-scope line: uploading and storing files is out; the app uploads the encrypted file elsewhere and sends the pointer as an ordinary message (page 17). A message needs a maximum size for the storage arithmetic; I'd use 64 KB (guess) and leave it to the design.
>
> Basis: [2] page 17, judgment. Confidence: medium. RU.

### 1.6
Question: What do the ticks promise? I assume: one tick, the service has it safely; two, at least one device of the recipient has saved it; blue, the recipient opened the chat. In a group, two and blue mean everyone, so one member who is away for a month holds the whole group at one tick. Two things to settle: whether "read" is worth its place, since it takes the same path back as "delivered" and doubles the receipts; and whether ticks may be late, and by how much, since you'd shed them first.
Default: all three ticks stay, as one row; a receipt may be late but is never wrong, so two ticks never show for a message no device has.
Asked: 12/29/26
Answer: Ticks: default, with four edges. In the persona's words: (12/29/26)

> All three stay, one row. Read adds volume but no new path, and it's what people know the product by.
>
> - Two ticks: at least one device of the recipient could read it and has saved it.
> - Everyone, in a group, means the members when the message was accepted. One member away for a month does hold it at one tick; after 30 days it stays there for good.
> - Late: normally as fast as a message; under overload up to a few minutes (guess). Never wrong. And never lost for good: once the sender's device is connected, the ticks end up true. So a receipt for an offline sender has to wait somewhere too, though only the latest state matters.
> - The sender sees the same ticks on all their devices.
>
> Basis: [4]; the timing is judgment (guess). Confidence: high on the meaning, low on the minutes.

### 1.7
Question: What order do people see? I assume a chat has one order, the same on every device, and each device's own messages appear in the order they were typed. Two consequences to confirm. A message typed first whose send was lost and retried still goes above the one typed after it. And a late one slots in above messages people have already read, rather than going to the bottom.
Default: yes to all of it.
Asked: 12/29/26
Answer: Order: yes to three parts, no to one. In the persona's words: (12/29/26)

> One order per chat, the same on every device: yes. Each device's own messages in the order typed, a lost and retried one included: yes. The app has to help, by not letting the second message be accepted before the first.
>
> The last part mixes two kinds of late:
>
> - **Late in delivery.** Accepted at 10:00, reaches your device at 10:01 after newer ones. It slots into its place, above messages already read. Yes.
> - **Late in sending.** Written on a plane at 10:00, sent on landing at 14:00. It goes at the bottom, at 14:00, on every device, the sender's own included. If it went where it was typed, it would sit above four hours of read messages and nobody would see it.
>
> So a message gets its place when the service accepts it, not when it's typed. [1] orders by server receipt too, so this agrees with it.
>
> Basis: judgment (guess), [1]. Confidence: high. RU: the plane case, since it's a matter of taste.

### 1.8
Question: Who can do what in a group? I assume: anyone can create one, any member can add or remove members and leave, and there are no admin roles. A new member sees nothing sent before they joined. A removed member still gets what was accepted before the removal and hasn't reached them yet, and nothing accepted after it.
Default: yes.
Asked: 12/29/26
Answer: Groups: yes. In the persona's words: (12/29/26)

> Any member can remove any other, which is odd in a group of 1,024, but roles add one permission check and nothing to the design. Name it as a simplification under out of scope, so nobody reads it as an oversight.
>
> A member who joins has the same gap as a new device: a sender who doesn't know about them yet encrypts without them. "Nothing from before they joined" is the rule; everything accepted after must reach them readable.
>
> Basis: judgment (guess), [2] page 18. Confidence: high.

### 1.9
Question: "Connected" needs a meaning, because the latency bar hangs on it. A phone with the app in the background usually has no open connection: Apple and Google wake it. I assume "connected" means a device with a working connection to us; a phone without one gets a push notification that says there's something new, without the text, since we can't read it; and that push is best effort and never counts as delivery. Is waking a phone worth a clause in the offline row, or is it the design's?
Default: a clause in the offline row, since a messenger that stays silent until it's opened fails its users.
Asked: 12/29/26
Answer: Connected, and waking a phone: default. In the persona's words: (12/29/26)

> Yes, a clause in the offline row. One correction: write "the push carries no readable text", not "no text because we can't read it". Whether the encrypted message travels inside the push is the design's business; the requirement is that Apple and Google can't read it.
>
> The latency target covers connected devices only. For the rest there is no target, because Apple and Google decide when the phone wakes.
>
> Basis: judgment (guess). Confidence: high.

### 1.10
Question: A device can be linked and unlinked. I assume the act of linking (the code scan and the key exchange) is out, a linked device gets messages from then on and no history from us, and an unlinked one gets nothing accepted after it was unlinked, like a removed member.
Default: yes.
Asked: 12/29/26
Answer: Linking and unlinking: yes, except what's waiting. In the persona's words: (12/29/26)

> An unlinked device is not like a removed member. People unlink a laptop because it was lost or sold, so it gets nothing more from that moment, and copies already waiting for it are dropped. That loses nothing for the person, because their phone has or gets its own copy.
>
> A removed member still gets what was accepted before, as in 1.8.
>
> Basis: judgment (guess). Confidence: high.

### 1.11
Question: The boundary. Out: calls; online status, last seen and typing; sign-up, phone numbers and contacts; the cryptography and checking a contact's keys; status, channels and communities; editing, deleting, reactions, replies and disappearing messages; search and backups; spam, blocking and reporting; businesses, payments and assistants; group admin roles, names and invite links; the loss of a whole region. Online status is the cut most likely to be challenged: [14] has it in its core list, and [1] raises it as a deep dive. Keep it out?
Default: all of it stays out.
Asked: 12/29/26
Answer: Boundary: yes, with three changes. In the persona's words: (12/29/26)

> - **Region loss comes off this list.** It isn't a feature we skip. If a region goes down, users see something, and the doc must say what: messages wait, or messages with one tick are lost. Take it in round 2 with what one tick survives.
> - **Add** uploading and storing files, from 1.5.
> - **Add** one-time keys next to the cryptography, from 1.1.
>
> Online status stays out. My reason is the budget: it's a second system of short-lived state with its own fan-out, and it would take a row and a deep dive from the two things that are hard here. If the user wants it, it should be fetched when a chat is opened, never pushed to all contacts, and it should replace the read tick.
>
> Basis: judgment (guess). Confidence: medium on online status, high on the rest. RU: online status.

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: Which load does the doc state? Yours is WhatsApp's own: 100 billion messages a day, 1.16M a second on average, 3M at peak, 950M connected devices, about 3.1 copies a message, so 9.3M copies a second at peak. [8] says "delivering roughly 100 billion messages a day" and never says whether a group message counts once.
Options: (a) WhatsApp's scale, reading the 100 billion as messages sent, marked (assumed). Costs: every number rests on a 2020 remark and 2014 ratios. (b) [1]'s practice scale: 4 billion a day, 46,000 a second on average, 200M connected. Costs: it isn't WhatsApp, though the design still needs hundreds of connection servers.
Recommendation: (a). Reading it as sent is also the cautious side: if it means delivered, the design is about three times too big, not too small.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> (a), WhatsApp's scale, with 100 billion read as sent and marked (assumed).
>
> Your multiplication holds: 3M x 3.1 = 9.3M copies a second. "Cautious" is true only of that reading. The figure is six years old and today's could be higher, so write "assumed", not "conservative".
>
> Basis: [8], arithmetic. Confidence: medium. RU: this scale over the 4 billion a day in [1].

### 2.2
Question: What does the service owe during a spike? You proposed "at 30M a second lose nothing we accepted, but let delivery run late". As worded, a service that refuses nine sends out of ten passes. The row needs how long the spike lasts, by when everything has its tick, and by when everything is delivered. No source gives the length; I assume one minute. That's 1.8 billion messages, 26 minutes of average traffic. The backlog drains with whatever capacity is left above the normal 2.3M a second.
Options: (a) capacity stays at 3M a second. The backlog of 1.62 billion drains at 0.7M a second: 39 minutes late. Costs: "messages are late" for most of the second half. (b) 5M a second, about double a normal evening. 1.5 billion drain at 2.7M a second: 9 to 10 minutes. Costs: about two thirds more capacity, idle all year. (c) 30M a second, no delay. Costs: ten times the capacity for one minute a year.
Recommendation: (b), worded by what people see: after one minute at 30M a second, every message is delivered to connected devices within 10 minutes, none with a tick is lost, and a message without a tick stays on the sender's phone, which keeps trying. Does the tick have to stay fast during the spike, or may it also wait those 10 minutes? A fast tick needs 30M safe writes a second; a late one needs only patience.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> (b), but the numbers behind the options need fixing, and I want the tick to stay fast.
>
> **39 minutes and 9 to 10 minutes are how long the backlog takes to clear, not how late a message is.** In a first-come queue, a message waits for what is ahead of it divided by the full delivery rate [arith]:
>
> | Delivery capacity | Backlog after the minute | Worst wait | Backlog gone after |
> |---|---|---|---|
> | 3M a second | 1.62B | 1.62B / 3M = 9 min | 1.62B / 0.7M = 39 min |
> | 5M a second | 1.5B | 1.5B / 5M = 5 min | 1.5B / 2.7M = 9 min |
>
> So "delivered within 10 minutes" would pass option (a). The bar that forces (b) is "delivery is back to normal within 10 minutes".
>
> **5M is not two thirds extra, idle all year.** If two datacenters of three must carry the 3M peak (2.6), we already own 4.5M. Going to 5M adds 11%. Name the catch: a spike and a lost datacenter at the same moment is not covered.
>
> **The mix matters.** This assumes 3.1 copies a message. If 40% of goal messages go to groups instead of 16%, it's 5.2 copies: the worst wait is 9 minutes and the backlog takes 17 to clear. Mark the mix (assumed) in the evidence.
>
> **The tick stays fast.** Waiting needs more than patience, for two reasons:
>
> - Someone types "GOAL" and pockets the phone. iOS suspends an app about 30 seconds after it leaves the screen, by search results quoting Apple's developer forum; the pages wouldn't open for me. After that nothing retries, and the message stays unsent until the app is opened again.
> - 1.5 billion unaccepted messages retrying every 10 seconds is 150M attempts a second, five times the spike.
>
> Accepting is the cheap half: one safe write each, against 3.1 copies plus receipts. 30M x 1 KB is 30 GB a second, 90 GB with three replicas, for one minute. So: accept fast, deliver late. I'd set 5 seconds for the tick, about as long as someone keeps looking (guess).
>
> Basis: arithmetic; the minute, the 5 seconds and the 10 minutes are guesses. Confidence: high on the queue arithmetic, medium on the fast tick. RU: the fast tick, since it is what costs money here.

### 2.3
Question: The latency bar. I propose: 99% of messages reach each connected device within 500 ms, from the moment the service receives the message to the moment it writes it to that device's connection. Three things to settle. (1) A p99 over everything hides slow full groups, since most groups are tiny, so should messages to a full group meet the same 99% on their own? (2) Does the tick get a bar, such as 99% within 500 ms for any group size? Without one, a design that copies to 5,119 devices before it ticks passes. (3) Are the two people anywhere in the world? Light between far continents takes about 100 ms one way, so 500 ms allows it.
Default: yes to all three.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> Yes to all three, with two details.
>
> 1. Count it per copy, separately for chats of each size. Per copy, 99% still allows about 51 late ones on each message to a full group, and that's fine.
> 2. The tick gets the same bar, 99% within 500 ms at any group size, measured from receiving the message to writing the tick on the sender's connection. One number for both keeps the row short.
> 3. Anywhere in the world, yes. Your 100 ms is right for half the globe in fibre (20,000 km at 200,000 km a second). A message may take two such legs, through wherever the chat's order is set, so about 200 ms is gone before any work. It fits without much to spare.
>
> Basis: arithmetic, judgment (guess). Confidence: medium.

### 2.4
Question: Your bound on a stuck message: a connected device never waits more than 10 to 30 seconds for a message the service has. [1] checks each connection every 10 seconds with a 5 second timeout, so it finds a dead one within 15, and sends a counter along so that a live device learns it missed something. I'd write 30 seconds, which covers finding the dead connection, connecting again and catching up. It can't hold in two cases, which the row would name: the spike of 2.2 and the lost datacenter of 2.6. And who counts as connected? A device whose connection died without either side noticing thinks it's connected. I'd include it as long as its network works.
Default: 30 seconds, with those two exceptions, and a silently dead connection counts.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> 30 seconds and both exceptions: yes. "A silently dead connection counts": only with the app open.
>
> **It contradicts the 99%.** Connections last 11 to 21 minutes and a dead one takes up to 15 seconds to notice. If every drop were silent, devices would spend 1.2% to 2.3% of their time in that state [arith: 15 / 1,280 and 15 / 640], more than the 1% allowed. So the 500 ms covers working connections, and dead ones get only the 30 seconds.
>
> **It costs a check from every phone.** 950M devices every 10 seconds is 95M checks a second, ten times the copies, and it's the same figure that makes polling look foolish in the Problem Statement. It also wakes the radio of phones in pockets, which drains batteries [memory].
>
> The bound I'd write:
>
> - A working connection: never more than 30 seconds, app open or not. If it isn't told about a stored message, that's our bug.
> - A dead connection with the app open and a working network: 30 seconds. Someone is looking at the screen.
> - A dead connection in the background: no bound. A push tries to wake it.
>
> This goes in EC2, together with a connection that moves to another server while a message is on its way.
>
> Basis: [1], [3], arithmetic. Confidence: high on the clash, medium on the split. RU: no bound for a phone in a pocket.

### 2.5
Question: What does one tick survive? You said one datacenter, not a whole region, and in 1.11 you want the doc to say what a lost region means.
Options: (a) one datacenter; when a region is lost, messages waiting there wait until it's back, and its people can't send or receive meanwhile. Costs: hours of silence for them in an outage like the one of 2014 [3], and a region that is destroyed takes its messages along. (b) One datacenter, plus a copy to a second region that runs seconds behind, so people move over within minutes. Costs: the last seconds of ticks are lost, so the core promise gets an exception; and a second home for everyone. (c) The tick waits for the second region. Costs: every tick carries the round trip, about 30 to 80 ms inside a continent, and every waiting copy is stored in both; it buys a promise with no exception.
Recommendation: (a), as one clause: "losing a whole region is out of scope: its messages wait until it is back". It's the interview-sized cut, and the round trip in (c) is a good question to answer aloud.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> (a). One tick survives a datacenter, and a lost region is out of scope.
>
> "Its messages wait until it is back" is only true if it comes back. Your own option says a destroyed region takes its messages along, so the clause should too. NFR1 already promises only "any one machine or datacenter", so no exception is needed.
>
> Two consequences to have ready in the review: people elsewhere writing to someone in that region also get no tick, and (c) would be affordable. A 30 to 80 ms round trip fits in 500 ms. What (c) really costs is a second copy of everything waiting, and ticks that stop when the second region does.
>
> I also withdraw the 99.99% from my dump. With a region out of scope we can't honestly promise it: one 210-minute outage spends four years of it.
>
> Basis: judgment (guess). Confidence: medium. RU: yes, this is taste.

### 2.6
Question: What happens when a datacenter is lost at peak? With three of them, a third of all connections drop: 317M devices, more than the 190M in your dump, and they all come back at once and ask for what they missed. That makes it one row: the lost datacenter is the mass reconnect.
Options, for the time until every one of them is connected and caught up: (a) 1 minute, 5.3M connections a second, about 3.5 times the 1.5M changes of a normal peak. Costs: that much login capacity standing idle. (b) 5 minutes, 1.1M a second on top of the normal 1.5M. Costs: some people are silent for 5 minutes; about 70% more login capacity. (c) 15 minutes, 0.35M a second. Costs: people notice and call it an outage.
In all three, the two datacenters left must hold everyone, so half as many connection servers again.
Recommendation: (b), with everyone else staying inside the latency bar. That last clause is what forces a limit on how fast devices are let back in.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> (b), 5 minutes, one row for the lost datacenter and the mass reconnect.
>
> 317M, 5.3M, 1.1M and 0.35M a second are right, and so is half as many connection servers again. The login capacity is not 70% more. The lost datacenter took a third of it along: each survivor goes from 0.5M to (1.5M + 1.06M) / 2 = 1.28M a second, 2.6 times its normal load [arith]. By the same sum, 1 minute needs 6.8 times and 15 minutes 1.9. I'd still take 5.
>
> Three holes in the wording:
>
> - **"Everyone else stays inside the latency bar" can't hold in the first seconds.** Chats whose order was being set in the lost datacenter need a new place to do it. Give everyone else 30 seconds to be back inside the bar.
> - **"Every one of them" can't be met**, because some phones lost their network or were switched off. Say 99% of the devices it held.
> - **"Lost" must include "cut off"**: a datacenter still running, holding its phones, that nobody can reach (2.9).
>
> Catching up is small: about 3 messages a device over 5 minutes [arith: 3.1M copies a second over 317M devices]. The logins are the problem, not the messages.
>
> Basis: arithmetic, judgment. Confidence: high on the arithmetic, medium on 5 minutes.

### 2.7
Question: Retry against deletion, a clash between your F3 check 3 and "delete on delivery". The sender's phone sends a message; it's stored, delivered and deleted; the tick is lost on the way back, and the phone goes offline for two days. Then it retries, and the service has no trace of the message. What must hold?
Options: (a) every device still shows it once, in its first place, however late the retry, up to the 30 days. Costs: something has to remember message identities: the service (about 50 bytes each, so 150 TB for 30 days of 100 billion a day) or the recipients' devices, which already have the message. (b) Once if the retry comes within a day; later it may show twice. Costs: a duplicate now and then; 5 TB. (c) No promise about duplicates. Costs: F3's third check.
Recommendation: (a), with who remembers left to the design. The row should name the deletion, because that's what makes it hard.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> (a), with who remembers left to the design. 5 TB a day and 150 TB for 30 days are right, and 150 TB is a third of what dead phones cost us in 2.11, so either answer is affordable.
>
> A bad design passes "every device still shows it once" by silently dropping the retry. The sender then sits without a tick forever, and FR5 allows it, since a tick "may be late". Add: and the sender gets the right ticks.
>
> The same duplicate can come from our side. A device saves a message, its confirmation is lost, and we send it again. EC1 covers only the sender's retry, so put "each message once" in NFR3 and keep EC1 for the hard case.
>
> After 30 days a retry is a new message.
>
> Basis: arithmetic, judgment. Confidence: high.

### 2.8
Question: How soon is "deletes it once delivered"? A log that keeps a week of messages and moves a pointer would read as deleted to the user and still hold a week of everyone's messages. I propose: once every device it's for has saved a message, no copy is left on the service within 24 hours, backups included, and never beyond 30 days after it was accepted. What may be kept is the message's identity, never its content.
Default: yes, 24 hours (guess).
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> Yes, 24 hours, backups included, content never kept longer. Three additions:
>
> - **30 days and 30 days collide.** FR3 promises a message up to day 30, and NFR4 wants it gone at day 30. Give NFR4 the same 24 hours: gone by day 31. That matches my F3 check.
> - **Identities expire too.** Who wrote to whom and when is private as well. Keep them no longer than the retry window of 2.7.
> - **24 hours isn't free.** 100B messages x 1 KB is 100 TB held for that day if a message is stored once, 310 TB if each copy is stored. The design should know.
>
> Basis: judgment (guess), arithmetic. Confidence: medium. RU: 24 hours.

### 2.9
Question: When parts of the service can't reach each other, some chats can't be sure who is a member or which message comes next. You said "no tick rather than a false tick".
Options: (a) those chats stop accepting messages until the parts agree again: no tick, and the sender's phone keeps trying. Costs: some chats are stuck while the rest work. (b) They go on, and the order and the member list are repaired afterwards. Costs: a removed member can get messages accepted after the removal, which you called fatal, and the order on people's screens changes later.
Recommendation: (a). The two datacenters that can still see each other decide, so in practice only the one that is cut off stops, and 2.6 covers its devices.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> (a). The side that can't see the majority stops accepting: no tick, and the phone keeps trying.
>
> It's safe as a requirement only next to a time limit, because a design that stops everywhere also gives no false ticks. The 30 seconds in 2.6 is that limit. Phones held by a cut-off datacenter have connections that look healthy, so it must let go of them; they count among the devices with 5 minutes.
>
> Between regions the same rule has no such limit. If a chat's order is set in Europe and the link breaks, members in Asia can't send to it until it's back. That belongs with the lost region, out of scope.
>
> Basis: judgment (guess). Confidence: high.

### 2.10
Question: A receipt is a promise too: "two ticks never show for a message no device has" and "ticks end up true". So a receipt needs to survive a lost datacenter only in the sense that the sender's app can ask again. I'd leave a number for late receipts to the design (your guess was a few minutes under overload), and state only "may be late, never wrong". But then a design that never shows two ticks passes. Is a bar needed, such as: they show within 5 minutes of the sender's device being connected?
Default: "may be up to 5 minutes late, never wrong" (guess).
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> A bar is needed, and 5 minutes alone is too weak: a design that sends receipts in batches every 5 minutes passes, and a live chat feels broken.
>
> Two numbers: 99% within 5 seconds, all within 5 minutes, none wrong (guess). Both count from when a device saved or showed the message and the sender is connected. Five seconds still lets receipts be merged, and 5 minutes is the room to shed load.
>
> FR5 must say this is about the second and blue ticks. The first tick has its own bar in 2.3, and as drafted, "a tick may be late" loosens that one too.
>
> Basis: judgment (guess). Confidence: medium.

### 2.11
Question: Dead phones set the storage: your 5% of copies for devices that never return comes, at 3.1 copies a message, to about 465 TB (100B × 3.1 × 5% × 30 days × 1 KB), against about 15 TB for devices that are only offline for a while. WhatsApp logs linked devices out when the phone hasn't been used for 14 days [17]. May the service unlink a linked device that hasn't connected for 30 days, and keep a rolling 30 days for a phone?
Default: yes, as a rule for the design, with no row.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> 465 TB and about 15 TB are right [arith]. Yes to both rules, but the first needs a clause in a row.
>
> Unlinking at day 30 breaks FR3 as written. A laptop that comes back on day 31 is owed 30 days of messages and gets none. The person loses nothing, since their phone has them and copies recent chats to a newly linked device ([2], page 20). FR4 should say it: "until it is unlinked, or hasn't connected for 30 days".
>
> A phone can't be unlinked, so a dead one holds a rolling 30 days until the account goes. WhatsApp deletes accounts "generally" after 365 days without connecting [read, 18]. Closing accounts is out of scope with sign-up.
>
> Basis: arithmetic, [18], [2]. Confidence: high on the clash, low on the 5%.

### 2.12
Question: I tested a busy full group as an edge case and it seems too weak to earn a row. If all 1,024 members post within 10 seconds of a goal, that's 102 messages a second and about 520,000 copies a second, 6% of the peak's 9.3M; and one chat handing out 102 places in its order is nothing. Agree that it's not a row, and is anything else about failure missing?
Default: agree.
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> Agree, not a row. 102 a second and about 520,000 copies are right, and 6%.
>
> The hot spot in that group isn't its order, it's the ticks. "Everyone has it" means counting 1,023 people for each message: 102 x 1,023 = about 105,000 updates a second for one chat, and as many again for read [arith]. Pass that to the design as a note.
>
> Is anything about failure missing?
>
> - **A server that is slow but not dead.** It answers checks and delivers nothing. The 30 seconds on every working connection covers it, which is another reason to keep that bound.
> - **A phone back after 29 days.** About 119 copies a device a day x 29 = 3,500 messages, 3.5 MB [arith]. No row.
> - **A removal that never gets confirmed.** EC4 says "once the removal is confirmed", so a design that never confirms passes. A removal should be confirmed as fast as a message gets its tick.
>
> Basis: arithmetic, judgment. Confidence: high.

### 2.13
Question: EC3 in the draft leaves out a device the sender's app missed, on the reading that FR5's "saved it readable" covers it. Does that lose something?
Asked: 12/29/26
Answer: in the persona's words: (12/29/26)

> Yes, it loses something. FR5 doesn't cover it: two ticks need only one device per recipient, so the phone saves the message, two ticks show, and the laptop the sender's app missed gets nothing readable while FR5 passes.
>
> The fix is one word's worth in FR1: every device "can read it" instead of "gets it". EC3 can then stay as you wrote it.

### 2.14
Question: Which rows can a bad design pass, and how would you word them?
Asked: 12/29/26
Answer: in the persona's words, as drafts to argue with: (12/29/26)

> Drafts to argue with, all at or under 45 words by my count.
>
> | ID | Text |
> |---|---|
> | FR1 | A person can send a text message to one person or to a group they are in, and every device of every recipient, and the sender's other devices, can read it. |
> | FR4 | A person can use a phone and up to four other devices, each working on its own from the moment it is linked until it is unlinked, or hasn't connected for 30 days. |
> | FR5 | A sender sees one tick when the service has the message, two when a device of every recipient has saved it readable, blue when every recipient has read it; 99% of later ticks reach a connected sender within 5 seconds, all within 5 minutes. |
> | NFR2 | **Speed at scale.** At a peak of 3 million messages a second and 950 million connected devices (assumed), 99% of messages to chats of any size get a tick, and reach each working connection, within 500 ms, and none takes more than 30 seconds. |
> | NFR3 | **Order.** Every device shows a chat's messages once each, in one order set when the service accepts them, and each device's own messages stay in the order they were typed. |
> | NFR4 | **Privacy.** Only the devices of the people in a chat can read its messages, and no copy stays on the service more than 24 hours after every device it is for has it, or more than 31 days. |
> | NFR5 | **Availability.** When a datacenter is lost or cut off at peak, everyone still connected is back within NFR2 in 30 seconds, and 99% of the devices it held are connected and caught up within 5 minutes, as an exception to NFR2. |
> | EC1 | A sender's app retries, up to 30 days later, a message that was already delivered and deleted: every device still shows it once, in its first place, and the sender gets the right ticks. |
> | EC2 | A device's connection dies unnoticed, or moves, while messages are sent to it: with the app open and a working network it has them within 30 seconds; otherwise a push tries to wake it. |
> | EC5 | Messages reach 30 million a second for one minute (assumed): 99% still get a tick within 5 seconds, none with a tick is lost, and delivery is back within NFR2 10 minutes later, as an exception to NFR2. |
>
> FR5 lost "never wrong" to the word limit. If you have to choose, keep "never wrong" and drop "all within 5 minutes".
>
> By my count the Problem Statement is at about 128 of 130 words with its out-of-scope list, so the lost region needs something else to go. I'd shorten "group roles, so any member can add or remove anyone", since FR2 already says it.

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: NFR2 now also states how often devices connect or disconnect, 1.5 million a second, because you called it the most useful number and no row had it: a design sized for connections that never change would pass. To make room, the bar for later ticks moved to FR5, without "all within 5 minutes", as you offered. The 1.5 million is 2014's 230,000 scaled up by connected devices, and [3] says "phones connecting and disconnecting", so it counts both.
Options: (a) keep it in NFR2. Costs: six words, and one more assumed number that binds the design. (b) Leave it to the RFC's estimates. Costs: nothing binding says where a device is changes as often as messages arrive.
Recommendation: (a).
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> (a), keep it in NFR2. Every connect or disconnect changes where a device is, and 1.5M a second is half the rate at which messages arrive, so a design that treats it as rare is a different design.
>
> Fix the wording. "1.5 million coming or going and 3 million messages a second" can be read as 1.5 million on the move at one moment. Say "1.5 million connects or disconnects".
>
> Basis: [3], arithmetic (230K x 950M / 147M = 1.49M). Confidence: high that it belongs in the row, medium on the number.

### 3.2
Question: A hole I found while checking your draft of EC2 against FR3. FR3's push goes to a device that is offline. When a connection has died unnoticed, the service still thinks the device is there, so a design can push into the dead connection, get no answer, and never wake the phone in the pocket: FR3 and your EC2 both pass, since your EC2 gave the push no time. EC2 now gives both halves the same 30 seconds: the device has the message if its app is open on a working network, and otherwise a push goes out.
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Yes. The hole is real, and your fix closes it.
>
> It costs little: FR5 already needs every device to confirm what it saved, so "no confirmation" is the signal. One warning for the design is in 3.8, under EC2 with EC5.
>
> FR3 has the same hole. Its push has no time either, so a push an hour later passes. Fixed in 3.8.
>
> Basis: judgment. Confidence: high.

### 3.3
Question: FR3 had no bar for catching up. A device that comes back after a week and gets its messages an hour later would pass. The draft says within NFR2's 30 seconds of connecting. That's 3.5 MB for your phone that was off for 29 days, so about 1 megabit a second, which a bad network may not give. Is the bar on the service's side only, as in NFR2 (written to the connection), or should FR3 say "starts getting"?
Options: (a) 30 seconds, measured at the service, as NFR2 is. Costs: a slow phone sets the pace anyway, so the bar needs the words "a working connection" to be fair. (b) No bar, with the order newest or oldest first left to the design. Costs: the hour-late design passes.
Recommendation: (a). NFR2's bar is already about working connections.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> (a), 30 seconds, but add the condition in words: "if its network can carry them". "Working connection" means not dead; it doesn't mean fast.
>
> Your arithmetic holds: 3.5 MB x 8 / 30 s = 0.93 megabits a second. "Starts getting" is worse than both options, because a design that sends one message and then dribbles passes it.
>
> The usual case is tiny: a night away is about 40 messages, 40 KB [arith: 119 a day x 8 / 24].
>
> Basis: arithmetic, judgment. Confidence: high.

### 3.4
Question: EC3 now holds both cases where the sender's app must encrypt again: a phone replaced before the message reached any device, and a linked device the app didn't know. They differ in one point: for the second, another device already has the message, so two ticks show, and your rule says that a message with two ticks can't be asked for again. I read that rule as covering a replaced phone only, and [2] page 20 as allowing the second for a short time after sending. "Within 30 days" is then too generous for the second. Say so in the row, or leave the shorter window to the design?
Default: leave it to the design, as a note.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Not a note. A note can't relax a row, and as worded the row promises 30 days for both cases. My call: keep 30 days for both, with no shorter window.
>
> - **Your reading of the two-tick rule is right.** It covers a replaced phone only. A new phone has a new key that the sender's app can't check, so whoever took over the number could ask for old messages.
> - **A linked device is different.** The recipient's phone signs its key, and the sender's app checks that signature before encrypting for it ([2], pages 5, 14 and 20) [read]. So the service can't slip in a stranger.
> - **WhatsApp is stricter.** Page 20 allows the resend only "within a short duration", "to ensure the confidentiality of the message" [read]. Record that we differ, and why: a laptop that misses a message for good because the sender's phone lost its network at the wrong moment breaks FR1, and all we save is a marker kept for 30 days.
> - **Limit it to devices linked when the message was accepted.** One linked later is owed nothing; that's history, and out of scope.
>
> The row has a worse problem. "The app encrypts it again [...], or that device never gets it" is passed by an app that never encrypts anything again. The loss needs a condition. It also misses a new group member whose devices the sender's app didn't know yet. New wording in 3.8.
>
> Basis: [2], judgment. Confidence: high on the loophole, medium on one window for both.

### 3.5
Question: The cost of the fast tick in EC5. 99% of ticks within 5 seconds at 30 million a second means the service must accept, place in order and store in more than one datacenter nearly all of them as they come: ten times NFR2's peak, for one minute. And [6] doesn't say what it counts: if a message to a group counts once per recipient, the real number of sends is about 10 million. You chose this over a late tick because a phone put away stops retrying. Do you still stand by it with that cost in the open?
Options: (a) keep 30 million. It forces the design to separate accepting from delivering, which is a good thing to defend. (b) 10 million a second, your 3.1 copies taken out. Costs: a number nobody published. (c) Let the tick be late too.
Recommendation: (a), marked (assumed), as now.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> (a), I stand by it, with two numbers corrected.
>
> - **10 million isn't "once per recipient".** Per recipient it's 30M / 2.1 = 14M; 10M would be once per device [arith]. Either way it's 3 to 5 times NFR2's peak, so accepting still has to be separate from delivering. The number sets how many machines we buy, not the shape.
> - **My 30 GB a second in 2.2 was low.** A one-to-one message is uploaded once per device: 0.84 x 1.6 + 0.16 = 1.5 ciphertexts a message. That's 45 GB a second, 135 with three copies, and 8 TB for the minute. Spread over about 950 servers it's 47 MB a second each. Large, but ordinary.
>
> A late tick (c) saves less than it seems. Allowing a full extra minute halves the accepting rate to 15M a second [arith: 1.8B / 120 s], and it loses the phones that were put away.
>
> Basis: arithmetic; the minute and the 1 KB a message are guesses. Confidence: high on the choice, low on the 30 million as a count of sends.

### 3.6
Question: The five edge cases: a retry after deletion (EC1), a connection that dies unnoticed or moves (EC2), a device the message wasn't encrypted for (EC3), a removal during sends (EC4), the spike (EC5). The lost datacenter and the mass reconnect are NFR5, and the 30-day limit is in FR3 and NFR1. Left out, in the record: a busy full group, a slow server, a phone back after 29 days, a spike during a lost datacenter. Would you swap any?
Default: no.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> No swap. Each of the five breaks a design that looks fine without it.
>
> One more is already covered, so write it down: a single server dying drops about a million connections at once, and that is EC2 a million times over. It needs no row.
>
> Basis: judgment. Confidence: high.

### 3.7
Question: One piece or several? I propose one design piece, `whatsapp`, handed to `/new-design whatsapp`. Delivery, groups, devices and ticks share the same waiting copies and the same order, so none can be reviewed without the others.
Default: one piece, route design.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Yes: one piece, `whatsapp`, route design.
>
> For the 45 to 60 minutes, I'd spend the two deep dives on these; the design may choose otherwise:
>
> 1. One message, from the tick to a device that keeps dropping and moving (NFR1, EC1, EC2, NFR5).
> 2. A full group: copies, one order, a removal in the middle, and counting ticks (FR2, FR5, NFR3, EC4).
>
> Basis: judgment. Confidence: high.

### 3.8
Question: The walk-back. Read `design_docs/whatsapp/requirements.md` from top to bottom as the person who will be held to it. For each row: is it what you meant, can you mark it pass or fail, and can you name a bad design that passes it? Read each pair where one promises something while another's failure is going on, above all EC1 to EC4 during NFR5 and EC5, and the exceptions each row names. Check that the Problem Statement's claims hold.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> I wouldn't sign the draft as it stands. Four faults would let me down in the review, and the rest are small.
>
> ### The four that matter
>
> 1. **NFR5 can't be met.** Many of the 317M devices have the app in the background. Their connection dies unnoticed, or still looks healthy when the datacenter is only cut off, and EC2 deliberately gives them nothing but a push. So "99% of the devices it held within 5 minutes" fails however good the design is. It has to say "with the app open".
> 2. **The exceptions are too wide.** NFR5 and EC5 are exceptions to all of FR5, which includes "none ever wrong" and what one tick means. As written, a service may show false ticks while a datacenter is down. Both should be exceptions to the times only.
> 3. **FR5 lets 1% of the later ticks never arrive.** That's up to 2 billion a day [arith: 100B x 2 x 1%]. This is my doing: in 2.14 I told you to drop "all within 5 minutes". "None ever lost" repairs it without a second number. It also lost "connected sender", so a sender who is offline breaks the 5 seconds.
> 4. **EC3 is passed by doing nothing** (3.4).
>
> ### Each row
>
> | Row | What I meant? | A bad design that passes it, or the fault |
> |---|---|---|
> | FR1 | Yes | None, but it clashes with FR3 and NFR1: a device away for 31 days can't read the message, and no exception is named |
> | FR2 | Yes | None. I shortened it to pay for the others |
> | FR3 | Not quite | The push has no time, and the 30 seconds ignores a slow network |
> | FR4 | Not quite | "Each" includes the phone. A phone that was off for 31 days isn't unlinked, and FR3 owes it 30 days of messages |
> | FR5 | No | Faults 2 and 3 |
> | NFR1 | Yes | None |
> | NFR2 | Not quite | "99% of messages [...] reach each working connection" reads as every copy of a message being on time. For a full group each copy would then need 99.9998% [arith: 0.99^(1/5,119)]. I meant 99% of copies, for each size of chat |
> | NFR3 | Yes | None |
> | NFR4 | Yes | None, but a datacenter that is cut off or switched off can't delete within 24 hours |
> | NFR5 | No | Faults 1 and 2 |
> | EC1 | Yes | None |
> | EC2 | Yes | None |
> | EC3 | No | Fault 4. It breaks FR3 too, and doesn't say so |
> | EC4 | Yes | None |
> | EC5 | Not quite | Fault 2, and the 10 minutes can't be judged without a mix of chats: the same design passes at 3.1 copies a message and takes 17 minutes at 5.2 |
>
> ### Pairs, while something is failing
>
> | Pair | What happens | Settled by |
> |---|---|---|
> | NFR5, EC2 | Phones in pockets can't be back in 5 minutes | NFR5's new wording. They get EC2's push |
> | NFR5, NFR4 | Copies in a cut-off datacenter outlive the 24 hours | NFR5 names NFR4's times. It deletes as soon as it's back, and nobody can read those copies |
> | NFR5, EC1 | A lost datacenter is exactly when phones retry, because ticks were lost on the way | EC1 names no exception, so it binds. What we remember for EC1 must survive a datacenter, as messages do. Note for the design |
> | NFR5, EC4 and FR2 | A removal or an addition confirmed just before the loss is forgotten | Neither row names an exception, so a confirmed change must survive. The confirmation may be slow, through NFR2. Note for the design |
> | EC5, EC2 | In the spike copies are minutes late. A design that reads 30 seconds without a confirmation as a dead connection sends pushes and resends for a backlog of 1.5B messages, and feeds the spike | The wait has to start when a copy is written to the connection, not when the message was accepted. Note for the design |
> | EC1, EC3 | The message encrypted again has the same identity as a retry, so a service that drops repeats throws away the copy the new phone needs | "Once" is per device, not per message. Note for the design |
> | EC3, NFR3 | A message encrypted again days later lands above newer ones | Fine. A new phone gets the whole batch in order, and for a missed laptop the phone already showed it |
> | EC5, NFR5 | Both at once | Not covered, as already recorded |
>
> Rows that cite "NFR2's 30 seconds" or "NFR2's first tick" (FR3, EC2, EC4) loosen when NFR5 or EC5 loosens NFR2. That's what I want. Say it once in the record, so nobody reads it as a gap.
>
> Also for the record: "working connection" means the device's network can reach us. A slow or crashed server of ours doesn't make a connection "not working".
>
> ### Wording
>
> Eleven rows change. NFR1, EC4 and nothing else in the substance of FR2, NFR3, NFR4, EC1 and EC2 does; those five only lose words to pay for the rest. NFR1 and EC4 stay as they are and are listed for the count.
>
> | ID | Text |
> |---|---|
> | FR1 | A person can send a text message to a person or a group they are in, and every device of every recipient and the sender's other devices can read it within FR3's 30 days. |
> | FR2 | A person can create a group of up to 1,024 members, and any member can add or remove members: new members get nothing accepted before they joined, removed ones nothing accepted after. |
> | FR3 | A device back online gets every message it missed in the last 30 days within NFR2's 30 seconds, if its network can carry them; until then, a push notification without readable text tries to wake it just as fast. |
> | FR4 | A person can use a phone and up to four linked devices; each linked one works without the phone until it is unlinked or offline for 30 days. |
> | FR5 | A sender sees one tick when the service has the message, two when a device of every recipient has saved it readable, blue when every recipient has read it; 99% of later ticks reach a connected sender within 5 seconds, none ever lost or wrong. |
> | NFR1 | **Durability.** A message with one tick survives the loss of any one machine or datacenter until every device it is for has it, or 30 days have passed. |
> | NFR2 | **Speed at scale.** At peak, with 950 million devices connected, 1.5 million connects or disconnects and 3 million messages a second (assumed), 99% of first ticks and of copies for working connections arrive within 500 ms in chats of any size, all within 30 seconds. |
> | NFR3 | **Order.** Every device shows a chat's messages once each, in one order set when the service accepts them, and each device's own messages stay in the order typed. |
> | NFR4 | **Privacy.** Only the devices of the people in a chat can read its messages, and no copy stays on the service beyond 24 hours after every device it is for has it, or beyond 31 days. |
> | NFR5 | **Availability.** When a datacenter is lost or cut off, everyone connected elsewhere is back within NFR2 in 30 seconds, and 99% of its devices with the app open are connected and caught up within 5 minutes, as an exception to FR5's, NFR2's and NFR4's times. |
> | EC1 | A sender's app retries, up to 30 days later, a message already delivered and deleted: every device still shows it once, in its first place, and the sender gets the right ticks. |
> | EC2 | A device's connection dies unnoticed, or moves, while messages are sent to it: within NFR2's 30 seconds it has them if its app is open on a working network, otherwise a push tries to wake it. |
> | EC3 | A recipient replaced their phone before the message reached any device, or the sender's app didn't know one of their devices: the app encrypts it again when next online. After 30 days that device never gets it, as an exception to FR1, FR3 and NFR1. |
> | EC4 | A member is removed while others are sending: the removal is confirmed as fast as NFR2's first tick, and nothing accepted after it reaches them. |
> | EC5 | Messages reach 30 million a second for one minute in the usual mix of chats (assumed): 99% get one tick within 5 seconds, none with a tick is lost, and all is normal 10 minutes later, as an exception to FR5's and NFR2's times. |
>
> If your counter puts this over 550, cut "in the usual mix of chats" from EC5 first and put the 3.1 copies a message in the record.
>
> ### The Problem Statement
>
> Its claims hold, and I'd leave it. "Rarely on the same one" is 1 in 950 for two random devices. People who chat often live near each other, which raises the odds, but it stays rare.
>
> Basis: arithmetic, judgment, the draft read against your record. Confidence: high on the four faults, medium on the exact wording.

### 3.9
Question: Is there anything else: something nobody asked, or an answer you would now change?
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Three things, none of them a row.
>
> 1. **NFR2 mixes two years.** The 950M devices come from today's 3 billion users, and the 100 billion messages from 2020, when there were about 2 billion [memory]. At the same messages per person, the evening peak would be 2.3M x 1.5 = 3.5M a second, above our 3M. That's 17% more machines and the same design, so I'd keep 3M and write this beside it.
> 2. **We cause a mass disconnect ourselves at every release.** Restarting 950 servers over an hour adds 264K reconnects a second, 18% on top of the 1.5M [arith: 950M / 3,600]. NFR2 must hold during it. It belongs under Failure Modes.
> 3. **A push reaches phones, not a closed laptop.** FR3 and EC2 say "a device". For a linked computer, catching up when it's next opened is all there is. Record it.
>
> Answers I'd change: 2.14 on FR5, and 2.6, where I wrote "99% of the devices it held" and forgot the phones in pockets I had just excused in 2.4.
>
> Basis: arithmetic, judgment; the 2 billion is from memory. Confidence: medium.

### 3.10
Question: Which three assumptions or guesses in this doc do the most damage if they're wrong, in order, and what would be built wrong?
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> 1. **9.3 million copies a second at peak.** It's a product of guesses: 100B messages read as sends, 16% of them to groups, and 1.3 devices a person. If 40% go to groups it's 15.6M a second. The 5M messages a second of delivery capacity is 15.5M copies, or 10.3M with a datacenter lost. So delivery would run flat out every evening, and be a third short in the failure NFR5 is about. Built wrong: the size of everything after the tick, and of the store of waiting copies.
> 2. **A push wakes a phone in a pocket.** FR3, EC2 and now NFR5 lean on it, no row calls it an assumption, and neither of us has read what Apple and Google promise. If pushes are dropped or held back, a third of the connected devices go quiet after a datacenter loss until someone opens the app, and we wouldn't know. Built wrong: we'd have skipped checking background connections and trusted somebody else's system with the promise in our Problem Statement.
> 3. **1.5 million connects or disconnects a second.** It assumes today's phones behave like those of 2014. At three times the rate it's 4.5M a second, more than the messages, and it becomes the busiest write in the system. Built wrong: whatever records where each device is, and the login path that must also absorb a lost datacenter.
>
> Next in line is the one-minute spike, which has no source at all. At five minutes, the last message waits 25 minutes and the backlog takes 46 to clear [arith: 7.5B / 5M and 7.5B / 2.7M]. It's fourth because it happens a few times a year and makes messages late, not lost.
>
> Basis: arithmetic, judgment. Confidence: high on the first, medium on the order of the other two.

## Sweep

A fresh reader who saw only the doc answered nine of ten builder's questions as meant, and listed contradictions and double meanings. The wording fixes are in the draft; these need a decision.

### S1
Question: C21. FR5 says no tick is ever lost, with no end. A sender's phone can be off for 40 days, and a recipient can read a message on day 60. Must a tick wait for the sender forever?
Options: (a) a tick waits for an offline sender for 30 days, as a message does, and may then be lost. Costs: someone away longer never sees some ticks turn blue. (b) Forever. Costs: who read what, and when, stays on the service without end, against the idea of NFR4 and your 2.8. (c) Ticks may be lost whenever the sender is offline. Costs: a phone in a tunnel misses them, which you ruled out in 1.6.
Recommendation: (a), worded "none wrong, or lost within 30 days". A read on day 60 still sends its tick, which then waits its own 30 days.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> (a). A tick waits 30 days for an offline sender, counted from the delivery or the read it reports.
>
> There's a stronger reason than privacy or tunnels. **EC3 depends on it.** The sender's app encrypts again only for messages it believes reached no device. If the second tick could be lost while the message is still inside its 30 days, the app would encrypt a delivered message again for whoever took over the number. With (a) that can't happen, since the tick starts its 30 days after the message starts its own. So (c) is unsafe, not just annoying.
>
> For the record:
>
> - A missing tick isn't a wrong tick. A sender back after 40 days may see one tick on a message that was read, and that passes.
> - An app that comes back online must take in its waiting ticks before it encrypts anything again.
> - Ticks must survive a lost datacenter. FR5 says none is lost, and NFR5 relaxes only the times.
> - In a group, "all read it" can take months, or never happen. The service shouldn't keep a count that long, so the design has to say who does the counting. The sender's app can.
>
> Your short wording "none wrong, or lost within 30 days" can be read as "none wrong within 30 days". I'd keep "none ever wrong, none lost within 30 days" and save the word elsewhere in the row.
>
> Basis: judgment, the two-tick rule of 1.3. Confidence: high.

### S2
Question: G1. Your 1.1 put the servers' part of the encryption in scope: keeping device lists and public keys. No row said so, and the words "end-to-end encrypted" appeared nowhere, though it's the first of the choices that shape the system. A builder could leave it all out as "the encryption protocol". NFR4 now opens with it. Is the wording right?
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Yes to opening NFR4 with it, with one correction: "keeps device lists and public keys", as 1.1 said. The list is the half that FR1 and EC3 stand on. Without it, the service can't tell that the sender's app missed a device.
>
> Basis: 1.1; [2] page 20, where the server compares the sender's list of devices with its own. Confidence: high.

### S3
Question: C22. The rows that cite NFR2's 30 seconds loosen when NFR2 does, as you want, but the reader took FR3, EC2 and NFR5 as contradicting each other, because only the record says so. NFR5 and EC5 now name every row whose time they relax. That's FR3, FR5, NFR2, EC2 and EC4, and NFR4 for NFR5 only. Right rows, and none missing?
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> The rows are right and none is missing. EC1, EC3, FR1 and NFR1 name no time that a failure stretches, and EC5 doesn't need NFR4, because a 10-minute backlog fits inside 24 hours.
>
> But naming EC2 uncovers a hole, which my own wording had too. NFR5 now lifts EC2's 30 seconds and gives a new time only to apps on screen. The phones in pockets of a lost datacenter are left with a push that has no time at all, so a push a day later passes. They need the same 5 minutes. A push to all of them within 30 seconds would be wrong too: it brings up to 317M devices back at once, and that is why the 5 minutes exist.
>
> Fix, at the same length: "99% of its devices get what EC2 promises within 5 minutes". EC2 already says messages if on screen, a push if not.
>
> One line for the record: "the times" means how fast something happens, never the 30 days in FR3 and FR5. Otherwise a lost datacenter would excuse lost ticks.
>
> Basis: judgment, arithmetic from 2.6. Confidence: high.

### S4
Question: G2. Nothing visible said who counts as a recipient when a group changes, or what a phone replaced after the laptop had the message is owed. FR1 now says "a group's current members", so someone who leaves later still counts for the ticks and still gets what was accepted before, as 1.6 and 1.8 decided. EC3 now covers devices "already linked", so a phone set up afterwards is owed nothing that another device already has, by your two-tick rule. Do both say what you meant?
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Half yes. "Current members" says what I meant. The devices don't, in two places:
>
> - **FR1 fixes the time for members, but not for devices.** "All the recipients' devices can read it on connecting within 30 days" also covers a laptop linked on day 3, and a phone replaced after the laptop had the message. Both are owed nothing. It should say the devices they have at that time.
> - **EC3's "one already linked" leaves out a new member's phone.** By FR4 a phone isn't a linked device. Someone joins, a sender's app hasn't heard yet, and its next message can't be read on the new member's phone. FR1 owes them that message, and no row says how they get it. "One they already had" covers both.
>
> Basis: FR4's own terms, 1.10, 3.4. Confidence: high.

### S5
Question: The other wording fixes, for you to check against the draft: "app on screen" instead of "app open", since a suspended app is still open; FR4, the 30 days are the linked device's own; NFR2, the 99% holds for each size of chat, and a copy is one for each device; NFR3, no device shows a message twice, instead of every device showing every message, which EC3 breaks; EC4, from the moment the removal is confirmed; EC5, 3 copies a message, so that the 10 minutes can be judged. Does any of them change what you decided?
Default: no.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> No, with two exceptions.
>
> - **"On screen" is right for phones and wrong for computers.** A computer gets no push, and its app is often behind another window. Read strictly, EC2 then gives it nothing. Record: on a computer, "on screen" means the app is running.
> - **EC5 lost "later".** "Clears within 10 minutes" can be counted from the start of the spike. I meant 10 minutes after the minute ends. With 3 copies each and 15.5M copies a second, the backlog is gone 8.7 minutes after the end [arith: 60 x (90 - 15.5)M = 4.5B, over 15.5 - 6.9 = 8.6M a second].
>
> The others are as I decided: FR4, NFR3, EC4, the sizes of chat in NFR2, and 3 copies a message. "Leave within 500 ms" matches 2.3, which measures at the service. One line for the record: the 99% holds for ticks and for copies separately. Pooled, the 1% is 120,000 a second, and if all of those were ticks, 4% of ticks would be late [arith: 1% of 12M; 120K / 3M].
>
> One line in the record is out of date: "how long after sending the app may still encrypt for a device it missed" is still listed as left to the design. 3.4 settled it at 30 days, as a later line there says. Delete it.

The wording that came with S5, in the persona's words; FR1, NFR2, EC5 and the Problem Statement were edited once more afterwards, for wording only:

> Ten rows change. FR2, FR3, NFR1 and EC2 only lose words, to pay for the rest. FR4, NFR2, NFR3, EC1 and EC4 stay as drafted.
>
> | ID | Words | Text |
> |---|---|---|
> | FR1 | 34 | A person can send a text message to a person or a group's current members, and every device the recipients and sender have at that time can read it on connecting within 30 days. |
> | FR2 | 31 | A person can create a group of up to 1,024 members, and any member can add or remove members: new members get nothing accepted before they joined, removed ones nothing after. |
> | FR3 | 38 | Within NFR2's 30 seconds of reconnecting, a device gets every message missed in the last 30 days, if its network can carry them; until then, a push notification without readable text tries to wake it just as fast. |
> | FR5 | 45 | A sender sees one tick when the service has the message, two when a device of every recipient saved it readable, blue when all read it; 99% of later ticks reach a connected sender within 5 seconds, none ever wrong, none lost within 30 days. |
> | NFR1 | 27 | **Durability.** A message with one tick survives the loss of any one machine or datacenter until every device it is for has it, or 30 days pass. |
> | NFR4 | 45 | **Privacy.** Messages are end-to-end encrypted: the service keeps device lists and public keys, only the sender's and recipients' devices can read a message, and no copy stays on the service beyond 24 hours after every device it is for has it, or beyond 31 days. |
> | NFR5 | 44 | **Availability.** When a datacenter is lost or cut off, everyone elsewhere is back within NFR2 in 30 seconds, and 99% of its devices get what EC2 promises within 5 minutes, as an exception to the times in FR3, FR5, NFR2, NFR4, EC2 and EC4. |
> | EC2 | 36 | A device's connection dies unnoticed, or moves, with messages on the way: within NFR2's 30 seconds it has them if its app is on screen with a working network, otherwise a push tries to wake it. |
> | EC3 | 45 | A recipient replaced their phone before the message reached any device, or the sender's app didn't know one they already had: the app encrypts it again when next online; after 30 days that device never gets it, as an exception to FR1, FR3 and NFR1. |
> | EC5 | 45 | Messages arrive at 30 million a second for one minute, 3 copies each (assumed): 99% get one tick within 5 seconds, none ticked is lost, with the backlog gone 10 minutes later, as an exception to the times in FR3, FR5, NFR2, EC2 and EC4. |
>
> These ten are 390 words and the five unchanged rows 159, so 549.
>
> Basis: arithmetic, judgment. Confidence: high on the two exceptions, medium on the exact wording.

A second fresh reader checked the text after the sweep and found three contradictions. All three go back to answers already given, but the rows change, so they are put here.

### S6
Question: C24. FR4 drops a linked device after 30 days offline, while FR1 and NFR1 give every message its own 30 days. A message accepted on day 29 of a laptop's absence is owed until day 59, and the laptop is unlinked on day 30. You settled this in 2.11, but FR4 didn't say it breaks a rule. FR4 now ends "as an exception to FR1 and NFR1". FR3 no longer repeats the 30 days: it speaks of the messages waiting for a device, and FR1 and NFR1 say how long they wait. Is that right?
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Yes, all of it. The clash is real: a message accepted on day 29 of the laptop's absence is owed until day 59, and the laptop is gone on day 30.
>
> FR3 can speak of waiting messages without losing anything. A service that drops a message and then says nothing was waiting passes FR3, but breaks FR1 and NFR1.
>
> One line in the record is now out of date: "never the 30 days in FR3 and FR5" should say FR1 and FR5.
>
> Basis: 2.11, the rows read against each other. Confidence: high.

### S7
Question: C25. FR2 barred a removed member from anything accepted after the removal, and EC4 only from what was accepted after its confirmation: a message in between was both barred and allowed. The reader also asked whether a message encrypted again under EC3, for someone removed in the meantime, counts as accepted before or after. Your dump said "after" must mean the chat's order. EC4 now says so: the removal takes a place in the order, and no later message reaches the member. A message encrypted again keeps its first place (1.3), so it's still owed. FR2 no longer repeats the removal, and now says that a member can leave, which 1.8 decided and no row had. Right?
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Yes to the place in the order, and yes to the message encrypted again: it keeps its first place, so it's still owed.
>
> EC4 has to cover leaving too. FR2 now says a member can leave, and no row says what happens to a message sent at that moment. Same rule, one more word (wording below).
>
> FR2 can drop the removal. A removed member isn't a recipient of later messages under FR1, and NFR4 lets only the sender's and recipients' devices read them.
>
> Three lines for the record, all from one rule: **who a message is for is fixed when it's accepted, and later changes to the group neither add nor take away.**
>
> - An addition takes a place in the order as well, so "before joining" has one meaning.
> - A removed member's own message that arrives after the removal isn't accepted. The app has to say so, or it sits there without a tick.
> - **EC1 with EC4:** someone sends a message, it's delivered, they are removed, and their app retries because the tick got lost. A service that checks membership first refuses the retry, and the sender never learns it arrived. EC1 owes them the right ticks, so the check for a known message comes before the check for membership.
>
> Basis: 1.8, judgment. Confidence: high.

### S8
Question: C26. The 30 days had no start, and "then" in FR1 could mean the moment of typing or of accepting, which are days apart for a phone that was offline. FR1 now says "every device the chat's members have when the service accepts it", and both the devices and the 30 days hang on that moment. The same definition covers a new member, a laptop linked later and a phone replaced after the laptop had the message. EC3's exception now also covers the wait for the sender, not only the final loss. Right?
Default: yes.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> Yes. One moment for the devices, the members and the 30 days is the right repair, and EC3's exception should cover the wait.
>
> A consequence for the record: a message encrypted again keeps its first 30 days as well as its first place. One encrypted again on day 29 has a day left.
>
> But reading EC3 against FR1 shows two more holes, both older than this change:
>
> - **"Before the message reached any device" is wrong for a group.** Carol replaces her phone before she got the message, but Bob already has it. Read literally, it reached a device, so Carol is owed nothing. It has to be any of *her* devices. The tick can't decide it either: a group message stays at one tick until everyone has it, so the sender's app must know who has it, person by person.
> - **"A recipient" leaves out the sender's own devices.** FR1 owes the message to every member's devices, the sender's laptop included. If the sender's phone doesn't know that laptop yet, no row says what happens. [2] page 20 has the sender's app update the list "for itself and all the recipient accounts" [read]. "A member" covers both.
>
> Basis: [2], FR1, 1.6. Confidence: high.

The wording that came with S8, in the persona's words, all of it adopted. The draft it read had 551 words, not the 549 it was told:

> EC3 and EC4 change in substance. FR2, FR3 and NFR3 only lose words, to pay for them.
>
> | ID | Words | Text |
> |---|---|---|
> | FR2 | 27 | A person can create a group of up to 1,024 members; any member can add or remove others, or leave; new members get nothing accepted before joining. |
> | FR3 | 33 | Within NFR2's 30 seconds of reconnecting, a device gets every waiting message, if its network can carry them; until then, a push notification without readable text tries to wake it just as fast. |
> | NFR3 | 30 | **Order.** No device shows a message twice, and all show a chat in one order, set as the service accepts messages, with each device's own messages in the order typed. |
> | EC3 | 44 | A member replaced their phone before any of their devices got the message, or the sender's app didn't know one they already had: the app encrypts it again when next online or, once 30 days pass, never, as an exception to FR1 and NFR1. |
> | EC4 | 28 | A member leaves or is removed while others send: the change joins the chat's order, confirmed as fast as NFR2's first tick, and no later message reaches them. |
>
> **The count.** I get 551 for the draft, where you have 549. Counting the two "(assumed)" tags or not may be the difference. With the rows above I get 550, so you should get 548.
>
> The six changed rows against the other nine
>
> | Row | Result |
> |---|---|
> | FR1 | Holds. FR4 and EC3 name it where they break it |
> | FR2 | Holds, with EC4 covering a member who leaves |
> | FR3 | Holds. NFR5 and EC5 name it |
> | FR4 | Holds. The phone is no longer caught by the 30 days |
> | EC3 | The two holes above. No clash with FR5, NFR4 or EC1 beyond what the record already says |
> | EC4 | Holds against NFR3, NFR5 and EC5. The pair with EC1 needs its line in the record |
>
> The nine others need no change in substance.
>
> Basis: arithmetic, judgment. Confidence: high on the two holes, medium that nothing else is left.

A third fresh reader checked the text with S6 to S8 in it, and found no two core rows that exclude each other. One item needs a decision.

### S9
Question: C28. Under EC3 a copy can arrive days late, and EC3 is an exception to FR1 and NFR1 only, not to the 30 seconds in FR3 and NFR2. I read those rows as being about copies that exist, and a copy exists once the sender's app has encrypted it for that device. Is a line in the record enough, or should EC3 name NFR2 too, for one word more, with the rows at 550?
Default: a line in the record.
Asked: 12/30/26
Answer: in the persona's words: (12/30/26)

> A line in the record is enough. EC3 should not name NFR2, and the word limit isn't the reason. As an exception to NFR2, EC3 would also excuse a copy that is slow after it has been encrypted again. That copy should be as fast as any other.
>
> One correction to the line you wrote. It says a copy exists "once the sender's app has encrypted it for that device". NFR2's clock starts when the service receives a message, by the line four above it. So: "A copy exists once the service has received it, encrypted for that device." Otherwise our 30 seconds run while the sender's phone is in a tunnel.
>
> Basis: 2.3, 1.3, judgment. Confidence: high.

## Sign-off

### SO1
Question: The user asked on 12/29/26: "let the persona sign the requierments too". Read `design_docs/whatsapp/requirements.md` as it stands on disk, every row, as the person who will be held to it. Do you sign it in the user's place, or what stops you? A yes by default is worth nothing.
What signing commits to, with the three risks ranked highest: (1) 9 million copies a second at peak, a product of three guesses; if it's wrong, everything after the first tick has the wrong size. (2) A push wakes a phone in a pocket, soon; if it doesn't, those phones stay silent until someone opens the app, and no row notices. (3) 1.5 million connection changes a second, scaled up from 2014; if it's three times that, recording where each device is becomes the busiest write in the system.
The choices that would change the system most: end-to-end encryption, a phone plus four devices, groups of 1,024, a fast tick in a spike, and a lost region out of scope.
Asked: 12/30/26
Answer: signed, by the persona at the user's request, not by the user. In the persona's words, with links turned into source numbers and its own label shortened to "the persona": (12/30/26)

> **Signed, as the persona.** I would present these rows in a design review and be held to them.
>
> **What this signature is.** It's the persona's verdict. The user has not read or approved this text, and I have their request only through you. The doc should say so where a reader looks first, because it's published:
>
> > Signed 12/30/26 by the persona, at the user's request; not reviewed by the user
>
> If the Status field takes only fixed words, put this on the line below it. Two lines in `scoping-record.md` are now out of date and need the same fact: "Signing stays with the user" and "The decisions here are the persona's, until the user signs". The user can overrule any row at any time, and that beats my signature.
>
> ### Why I sign
>
> I looked for a reason not to, in three ways:
>
> - **Can one design meet all rows at once?** Yes. The tightest place is a lost datacenter at peak. The two left must take 1.28M connects a second each, have everyone else back inside 500 ms after 30 seconds, and deliver 9.3M copies a second with 10.3M of capacity. Hard, but possible.
> - **Can a bad design still pass?** I found none that passes every row and that I'd be ashamed of. One row is weak on purpose: EC2 passes if the push is sent and never arrives.
> - **Do two rows exclude each other?** I found no pair that does.
>
> The three edits I hadn't confirmed are fine: NFR2 ("leave the service", "for each chat size") says what 2.3 and 3.8 decided, EC5's opening means the same as before, and so does the Problem Statement's second sentence. By my count too, no row is over 45 words. I get 549 in total.
>
> ### Three notes for the record, none of them a condition
>
> 1. **NFR4 has no obvious "speed".** NFR5 relaxes one, so say which: how soon a copy is deleted, meaning the 24 hours and the 31 days. A datacenter cut off for longer deletes when it's back.
> 2. **"How to read the rows" is part of what I sign.** Sixteen meanings live there and not in the rows. The author and the bar-raiser of `/new-design` both have to read it, or they'll reopen settled questions.
> 3. **The push assumption is no longer "nobody checked".** I looked:
>    - Google says it attempts high-priority messages immediately and can wake a sleeping device. It may deprioritize an app's messages if they "don't result in user-facing notifications" ([19]) [read through the quoting tool].
>    - Apple calls its service best effort, by a search result for its own page ([20]). The page itself wouldn't load, so this is not read.
>    - For the design: a push for a message the phone already has shows nothing, and enough of those could get our real pushes slowed. So extra pushes aren't free, and EC2's wait should be long enough to avoid most of them.
>
> ### The three risks
>
> Your order stands. Two of the descriptions change.
>
> 1. **9 million copies a second at peak.** As you have it. At 5.2 copies a message it's 15.6M, and with a datacenter lost we'd be a third short.
> 2. **A push wakes a phone in a pocket.** Google's page makes this less likely to be wrong than it looked yesterday. I found no guarantee from either company, and no row measures it. The design should measure how long a pushed phone takes to come back.
> 3. **1.5 million connection changes a second.** At three times that, where a device is changes more often than messages arrive. I wouldn't write "the busiest write in the system": if each of the 9 million copies is stored, those are busier.
>
> ### The choices that change the system most
>
> Your five, plus one that is missing. I'd put it second.
>
> | Choice | What the other one would have meant |
> |---|---|
> | End-to-end encryption | Servers that can read messages could store each one once, search it, filter spam and give a new phone its messages back, so EC3 would disappear, and a breach would expose every waiting message. |
> | **Missing: a relay, not an archive** (delete after delivery; history is out) | Keeping every chat for good, as [14] does, is 100 TB a day or about 37 PB a year before any copies [arith], and the heart of the system becomes a store of chat history that devices read from, instead of copies waiting for each device. |
> | A phone plus four devices | With one phone, delivered would mean deletable, a message would make 2.1 copies instead of 3.1 [arith: 0.84 + 0.16 x 8], and FR4 and half of EC3 would go. |
> | Groups of 1,024 | At 100 members a message makes at most 499 copies instead of 5,119 [arith: 99 x 5 + 4], so the service could make them all before the tick, and counting ticks in one busy group would stop being a hot spot. |
> | A lost region is out of scope | Surviving it means storing every message in a second region before its tick, which spends about 30 to 80 of the 500 ms and stops ticks whenever that second region can't be reached. |
> | A fast tick in a spike | A late tick needs about 5M accepts a second instead of 30M, but the last sender waits 5 minutes for it [arith: 1.5B / 5M], and a message typed just before the phone goes into a pocket stays unsent. |
>
> I accept the defaults under "Open questions" as they stand.
>
> Basis: the doc and the record as read today, arithmetic, the two pages above. Confidence: high that the rows hold together, medium on the numbers marked (assumed), which I sign as assumptions and not as facts.
