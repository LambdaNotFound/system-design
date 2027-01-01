# Scoping record: WhatsApp

Mode: interview
Origin: scope-problem 12/29/26
Frame: 12/29/26
Grounded: 12/29/26
Exit check: 12/29/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, at the user's request on 12/29/26, and are not the user's approval. Guesses are marked. On the same day the user left the choices that shape the system to the persona as well: "let the staff engineer persona to make a call for these design questions". Those choices are recorded as the persona's call, not as the user's answers. Later that day the user handed over signing as well: "let the persona sign the requierments too". The persona signed on 12/30/26 (SO1). The user has not read or approved the doc, and can overrule any row.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: encryption, devices per person, group size, what the ticks promise, the boundary | done |
| 2 | Scale, failure and correctness: the load, the spike, what one tick survives, lost connections, retries | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases that make the cut, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system (F7) | |
| The null option | settled: a polling phone is late and mostly asks for nothing, and one server holds about 1M connections (F5) | Problem Statement |
| Who it serves | settled: senders, recipients who may be away for days, group members; no businesses or moderators (F2) | Problem Statement; FR1 to FR5 |
| Done means | settled: F3's five checks, each with a row, then each row tested against a bad design that would pass it (2.14, 3.8) | FR2, FR3, NFR1, NFR2, EC1, EC4 |
| Scale | settled: WhatsApp's own scale (2.1), 1.5M connects or disconnects a second (F5), the one-minute spike (2.2) | NFR2, EC5; the group limit in FR2 |
| Correctness bar | settled: a message with one tick is never lost, each shows once, a tick is never wrong, a removed member gets nothing more (2.5, 2.7, 2.9, 2.10) | FR5, NFR1, NFR3, EC1, EC3, EC4 |
| Failure behavior | settled: a lost datacenter costs its devices up to 5 minutes, a spike delays delivery but not the tick, a side that is cut off stops accepting (2.2, 2.4, 2.6, 2.9) | NFR5, EC2, EC5 |
| The boundary | settled (F5, 1.5, 1.8, 1.11); a lost region is out, its waiting messages included (2.5) | `Out of scope:` line |
| Imposed constraints | settled: end-to-end encryption (F4, 1.1) is the only one; no required product, cloud or deadline (F4) | NFR4 |
| Operations | collapsed: left to the RFC's Failure Modes; default metrics are test messages sent end to end, and the age of the oldest undelivered message for a connected device (F5, F7) | |
| Existing state | collapsed: greenfield, nothing to migrate (F7) | |
| Blast radius | collapsed: greenfield; the callers are the service's own apps, which people are slow to update, so a message's identity and the send call are hard to change later (F7) | |

Left to the design, by the answer that says so:

- how many ciphertexts one message takes, and how a device's keys are stored and handed out (1.1)
- the largest message; 64 KB is the persona's guess (1.5)
- whether the encrypted message travels inside the push notification, as long as Apple and Google can't read it (1.9)
- who remembers a message's identity for EC1, the service (about 5 TB a day, 150 TB for 30 days) or the recipients' devices, and in both cases dropping it after the 30 days (2.7, 2.8)
- a day of delivered messages may still sit on the service under NFR4: 100 TB stored once, 310 TB stored per copy (2.8)
- delivery capacity: about 5 million messages a second clears EC5's spike in 9 minutes, and is 11% more than the 4.5 million that a lost datacenter already calls for (2.2, 2.6)
- a spike while a datacenter is lost isn't covered by any row (2.2)
- the check that a connection is alive: every 10 seconds for every device would be 95 million a second, ten times the copies, and drains phones (2.4)
- how a datacenter that is cut off lets go of its devices, whose connections look healthy, and how fast devices are let back in (2.6, 2.9)
- counting who has a message in a busy full group: 102 messages a second × 1,023 members is about 105,000 updates a second for one chat, and as many again for read (2.12)
- a server that is slow but not dead: NFR2's 30 seconds on every working connection must catch it (2.12)
- a phone back after 29 days asks for about 3,500 messages, 3.5 MB (2.12)
- what is remembered for EC1, and a confirmed change to a group's members, must survive a lost datacenter as messages do: neither row names an exception (3.8)
- EC2's wait starts when a copy is written to the connection, not when the message was accepted; otherwise EC5's backlog sets off 1.5 billion pushes and resends (3.8)
- "once" in EC1 and NFR3 is per device: a message encrypted again under EC3 has the same identity as a retry, and dropping it as a repeat would starve the new phone (3.8)
- EC3's 30 days are longer than WhatsApp's "short duration" for a missed linked device ([2], page 20). The sender's app checks that device's signature first, so the service can't slip in a stranger; a device linked after the message was accepted is owed nothing (3.4)
- every release restarts about 950 servers: over an hour that adds 264,000 connects a second, 18% on top of the usual, and NFR2 must hold meanwhile (3.9)
- if today's 3 billion people each write as much as in 2020, the evening peak is about 3.5 million messages a second, 17% above NFR2's (3.9)
- the two deep dives the persona would pick: one message from its tick to a device that keeps dropping and moving (NFR1, EC1, EC2, NFR5), and a full group with its copies, order, a removal and its ticks (FR2, FR5, NFR3, EC4) (3.7)
- who counts, in a group, whether everyone has read a message, which can take months: the service shouldn't keep that count, and the sender's app can (S1)
- an app that comes back online takes in its waiting ticks before it encrypts anything again under EC3, or it could send a delivered message to whoever took over the number (S1)
- ticks survive a lost datacenter as messages do (S1)
- a retry is checked against known messages before the sender's membership is checked: a member removed after their message was delivered is still owed its ticks under EC1 (S7)
- what the app says when a removed member's own message is refused (S7)
- how long a pushed phone takes to come back, which no row measures; and pushes that show the person nothing, such as one for a message the phone already has, may get the app's pushes slowed ([19]) (SO1)
- the burst of key messages after a member leaves a full group: each remaining member's next post first sends a key to about 5,100 devices, up to 5.2M small messages if all of them post (1.4)

Agreed, with no row of its own: "everyone" in a group means the members when the message was accepted, so one member away for a month holds it at one tick, for good after 30 days (1.6); the sender sees the same ticks on all their devices (1.6); a message written offline goes to the bottom of the chat when it's sent (1.7); an unlinked device gets nothing more, and copies waiting for it are dropped (1.10); a message with two ticks is never encrypted again for a new phone, which also stops a dishonest server from asking for old conversations (1.3, [16]); the side that can't see a majority of the datacenters stops accepting messages, and the sender's phone keeps trying (2.9); a removed member still gets what was accepted before the removal (1.8); a file can already travel as an ordinary message that holds a pointer to it (1.5); the resend to a new phone is automatic, so someone who takes over a phone number gets the waiting messages (1.3).

How to read the rows, for the design and its reviewers. The persona signed the rows with these meanings, so whoever writes or reviews the design reads them first (SO1):

- Rows that cite NFR2's times (FR3, EC2, EC4) loosen whenever NFR5 or EC5 loosens NFR2. That is meant (3.8).
- NFR2's times run at the service, from receiving a message to writing the tick or the copy to a connection (2.3). They count per copy, for each size of chat (3.8).
- A "working connection" means the device's network can reach the service. A slow or crashed server doesn't make a connection "not working" (3.8). One server dying is EC2 about a million times over (3.6).
- NFR2's 9 million copies are 3.1 a message: 84% of messages to one person, 16% to groups of 9, and 1.3 devices a person (1.2).
- NFR5 and EC5 relax speeds, never the 30 days in FR1 and FR5 (S3, S6). NFR4's "speed" is how soon a copy is deleted, the 24 hours and the 31 days: a datacenter cut off for longer deletes when it's back (SO1).
- A copy exists once the service has received it, encrypted for that device. FR3's and NFR2's times start there for a message that EC3 encrypts again, and it takes its first place in the chat (1.3, S9).
- A retry later than EC1's 30 days is a new message, so NFR3 doesn't ask for identities to be kept forever (2.7).
- EC5's 30 million a second is all the traffic of that minute, and its 10 minutes start when the minute ends (S5).
- "Cut off" in NFR5 means a datacenter still runs, and may hold its devices, but the others can't reach it (3.8).
- Reading on one device counts as read (1.6).
- NFR2's 99% holds for first ticks and for copies separately (S5).
- "On screen" on a computer means the app is running (S5).
- A tick's 30 days start at the delivery or the read it reports. A tick that never comes after that isn't a wrong tick (S1).
- Who a message is for is fixed when the service accepts it: the chat's members and the devices they have then. Later changes neither add nor take away, and joining, like leaving, takes a place in the chat's order (S7). The 30 days for messages run from that moment too, also for a message encrypted again (S8).
- Whether a message reached "any of their devices" (EC3) is about one person. In a group, one tick doesn't answer it, so the sender's app must know who has the message (S8).
- A push reaches phones. A closed laptop catches up when it's next opened (3.9).

## Evidence

Pages were read on 12/29/26, in the parts the claims below need: [1] to [3] and [6] to [15] in the page's own text, [4], [5] and [16] to [19] through a tool that quotes the page.

- [1] [WhatsApp problem breakdown](https://www.hellointerview.com/learn/system-design/problem-breakdowns/whatsapp), Hello Interview
- [2] [WhatsApp Encryption Overview, version 10](https://www.whatsapp.com/security/WhatsApp-Security-Whitepaper.pdf), WhatsApp, October 30, 2026. Pages 5, 13 to 20 and 35
- [3] [How WhatsApp Grew to Nearly 500 Million Users](https://highscalability.com/how-whatsapp-grew-to-nearly-500-million-users-11000-cores-an/), High Scalability, 2014
- [4] [About check marks](https://faq.whatsapp.com/665923838265756/?cms_platform=android), WhatsApp Help Center
- [5] [Privacy Policy](https://www.whatsapp.com/legal/privacy-policy), WhatsApp
- [6] [Q2 2026 earnings call transcript](https://s21.q4cdn.com/399680738/files/doc_financials/2026/q2/META-Q2-2026-Earnings-Call-Transcript.pdf), Meta
- [7] [Q4 2025 earnings call transcript](https://gloom.sh/stocks/meta/transcripts/q4-2025), a third-party copy
- [8] [WhatsApp is now delivering roughly 100 billion messages a day](https://techcrunch.com/2020/10/29/whatsapp-is-now-delivering-roughly-100-billion-messages-a-day), TechCrunch, 2020
- [9] [Building Mobile-First Infrastructure for Messenger](https://engineering.fb.com/2014/10/09/production-engineering/building-mobile-first-infrastructure-for-messenger/), Meta, 2014
- [10] [How WhatsApp enables multi-device capability](https://engineering.fb.com/2021/07/14/security/whatsapp-multi-device/), Meta, 2021
- [11] [Group-based Communication in WhatsApp](https://dl.ifip.org/db/conf/networking/networking2016iop/IoP-9.pdf), University of Würzburg, 2016
- [12] [Analysis of Group-based Communication in WhatsApp](https://irp-cdn.multiscreensite.com/d3de1972/files/uploaded/Conference_21_Michael_Seufert.pdf), University of Würzburg
- [13] [More details about the October 4 outage](https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/), Meta, 2021
- [14] [Design a chat system](https://bytebytego.com/courses/system-design-interview/design-a-chat-system), Alex Xu's chapter on ByteByteGo
- [15] [WhatsApp Raises Group Chat Limit to 1,500 Members](https://www.macrumors.com/2026/11/20/whatsapp-raises-group-chat-limit-to-1500-members/), MacRumors, 2026
- [16] [There is no WhatsApp 'backdoor'](https://signal.org/blog/there-is-no-whatsapp-backdoor/), Signal, 2017
- [17] [Waiting for this message](https://faq.whatsapp.com/3398056720476987), WhatsApp Help Center
- [18] [About account deletion for inactivity](https://faq.whatsapp.com/828406668498455/), WhatsApp Help Center
- [19] [Set and manage message priority](https://firebase.google.com/docs/cloud-messaging/android/message-priority), Firebase, read on 12/30/26
- [20] [Sending notification requests to APNs](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns), Apple. Not read: the page didn't load for the persona

| Claim | Source | Label |
| --- | --- | --- |
| [1]'s core is group chats of up to 100, sending and receiving, messages missed while offline for up to 30 days, and media; under 500 ms to available users, guaranteed delivery, billions of users, stored no longer than necessary | [1] | observed |
| [1] sizes 200M users at about 20 messages a day, 4B a day; it suggests 3 clients an account, and heartbeats every 10 to 30 seconds that also carry a sequence number, so a device learns of a missed message within one interval | [1] | observed |
| [1] orders a chat by the time the server received each message, so a late one can appear above a newer one | [1] | observed |
| [14] assumes 50M daily users, groups of up to 100, several devices, an online indicator, text only, and history kept forever, without end-to-end encryption at first | [14] | observed |
| Delivered messages "are deleted from our servers"; an undelivered one is kept "in encrypted form on our servers for up to 30 days", then deleted | [5] | observed |
| The second tick in a group appears when everyone has received the message, the blue ones when everyone has read it; a message that reached any linked device can show two ticks with the phone off | [4] | observed |
| A linked device's key is signed by the person's phone, and the sender's app checks it before encrypting for it | [2], pages 5, 14 and 20 | observed |
| A person can use a phone and up to four other devices, which work with the phone's battery dead | [10] | observed |
| In a one-to-one chat the sending app encrypts the message separately for each device of the recipient and each other device of the sender | [2], page 13 | observed |
| In a group the app sends one ciphertext and the server copies it to every member, after the sender's key went to each member device one by one | [2], page 18 | observed |
| When a member leaves, all members drop their keys and start over, so the next message from each one first sends a key to every device | [2], page 18 | observed |
| The server compares the sender's list of devices with its own, and tells the sender to encrypt again for the ones it missed, only for a short time after sending | [2], page 20 | observed |
| A device not listed at sending time can't read the message | [2], page 20 | observed |
| When a recipient changes phone, the sender's app encrypts a message that has one tick again and delivers it, without asking the sender first; a message with two ticks can't be asked for again | [16] | observed |
| Replacing the phone leaves a "waiting for this message" placeholder, and the advice is for both people to be online; linked devices need a login on the phone every 14 days | [17] | observed |
| Reinstalling on the phone revokes all linked devices | [2], page 35 | observed |
| Messages can arrive late or out of order, or be lost, without breaking the encryption | [2], page 16 | observed |
| Media goes to a blob store, and an ordinary message carries the pointer and the key | [2], page 17 | observed |
| In 2014: 19B messages in and 40B out a day, 147M connections at peak, 230K logins a second ("connecting and disconnecting"), 342K messages in and 712K out a second at peak, about 1M phones a server, 465M monthly users | [3] | observed |
| In 2014, about half of messages were read within 60 seconds, and a write-back cache in front of offline storage had a 98% hit rate | [3] | observed |
| The February 2014 outage lasted 210 minutes, began with a router fault, not load, and became a mass disconnect and reconnect | [3] | observed |
| Turning everything back on at once "could potentially cause a new round of crashes due to a surge in traffic" | [13] | observed |
| A record "30 million messages sent per second during the World Cup Final" (2026). How a group message is counted isn't said | [6] | observed |
| More than 2B people use WhatsApp daily | [7] | observed |
| "Roughly 100 billion messages a day" in 2020, which the page says are "delivered" in one place and "exchanged" in another, so sends or deliveries | [8] | observed |
| Text messages averaged 317 bytes, groups 9 members, 59 chats a person, 6.53% of group posts were media; 209 people, average age 21, at one university | [11] | observed |
| An average user received about 21% more messages than they sent | [11] | observed |
| The group limit is 1,024 in the Help Center; WABetaInfo reports 1,500, not announced by WhatsApp | [15] | observed |
| Messenger's delivery queue keeps every update in one order for each user, with a pointer for each reader | [9] | observed |
| 100B a day is 1.16M a second on average; twice that at the evening peak is 2.3M | arithmetic on [8]; the factor of 2 is the persona's, between 1.6 in [3] and 1.9 in [12] | inferred |
| [12] gives 11,936 messages sent and 17,753 received on average, 49% more, where [11] says 21% for the same survey. Neither matches [3]'s 2.1 deliveries a message, which the persona keeps because it covers the whole service | [3], [11], [12] | observed |
| 1.3 devices a person | the persona (1.2) | assumed |
| About 3.1 copies a message: 84% one-to-one at 1.6 copies, 16% in groups of 9 at 10.7. The 16% follows from [3]'s 2.1 | arithmetic (1.2) | inferred |
| A full group with five devices each takes 1,023 × 5 + 4 = 5,119 copies a message | arithmetic (F5) | inferred |
| About 1.5M connects or disconnects a second at peak: 230K × 950M / 147M | arithmetic on [3] | assumed |
| At a peak of 3M messages a second and 3.1 copies each, 9.3M copies a second | arithmetic (2.1) | inferred |
| A phone that asks every 10 seconds hears a message 5 seconds late on average, and 950M of them make 95M requests a second for about 3.6M copies | arithmetic (F5, 1.2) | inferred |
| A one-minute spike at 30M a second is 1.8 billion messages. With 5M a second of delivery capacity, the last one waits 5 minutes and the backlog is gone after 9.3; with 3M, 9 and 39 minutes | arithmetic (2.2) | inferred |
| If 40% of spike messages went to groups, not 16%, that would be 5.2 copies a message: a wait of 9 minutes, and 17 to clear, which misses EC5's 10 | arithmetic (2.2) | inferred |
| The spike lasts one minute | no source (2.2) | assumed |
| A phone's app is suspended about 30 seconds after it leaves the screen, so an unsent message waits until the app is opened | the persona, from search results only (2.2) | assumed |
| Losing one of three datacenters drops 317M connections. Back within 5 minutes is 1.06M connections a second on top of 1.5M, or 1.28M for each of the two left, 2.6 times its normal load | arithmetic (2.6) | inferred |
| If every drop went unnoticed for 15 seconds, devices would spend 1.2% to 2.3% of their time on a dead connection, more than NFR2's 1%, so NFR2 counts working connections only | arithmetic on [1] and [3] (2.4) | inferred |
| Two legs across half the globe take about 200 ms of NFR2's 500 | arithmetic: 20,000 km at 200,000 km a second (2.3) | inferred |
| A one-to-one message is uploaded once per device, so a message is about 1.5 ciphertexts, and the spike brings in 45 GB a second at 1 KB each, 135 GB with three copies | arithmetic (3.5) | inferred |
| If [6]'s 30 million counts recipients, it is about 14 million sends a second; if it counts devices, about 10 million | arithmetic (3.5) | inferred |
| Google attempts a high-priority push "immediately", which can wake a sleeping device, and may deprioritize an app's messages, judged on the last 7 days | [19] | observed |
| An app whose high-priority pushes "don't result in user-facing notifications" is what gets deprioritized | [19] | observed |
| Apple calls its push service best effort | [20], from a search result: the page didn't load | assumed |
| Pushes wake a phone in a pocket soon enough for FR3 and EC2. Neither company guarantees it, as far as the persona found | [19], [20] (3.10, SO1) | assumed |
| 5% of copies go to devices that never come back: about 465 TB over 30 days, against about 15 TB for devices away for a while | arithmetic; the 5% is the persona's (F5, 2.11) | assumed |
| "WhatsApp accounts are generally deleted after 365 days of inactivity" | [18] | observed |
| 3 billion monthly users | the persona, from search results only | assumed |
| About 950M devices connected at peak: 32% of 3B, the share of 2014 | arithmetic on [3] | assumed |
| At about 1M a server that is about 950 servers, so two random devices share one about once in 950 | arithmetic on [3] | inferred |
| A connection lasted 11 to 21 minutes: 147M / 230K = 640 s, or twice that if the count includes disconnects | arithmetic on [3] | inferred |
| This repo has no note or design on messaging. `concepts/database-types.md` places messages in wide-column stores, and says Discord's busy channels can still overload one partition | `concepts/database-types.md:56`, `:73` | observed |
| Alex Xu's chapter [14] and [1] both cap a group at 100, and [1] notes that one DynamoDB transaction holds 100 items | [1], [14]; `concepts/database-types.md:41` | observed |

## Open questions

No question is open. The persona accepted every default when it signed (SO1). The rows marked "Decided" are the choices that change the system most, each with what the other choice would have meant; the user can overrule any of them.

| Question | Owner | Default |
| --- | --- | --- |
| Decided: messages are end-to-end encrypted, and the service hands out device lists and public keys (1.1). A service that can read messages could store each one once, search it, filter spam and give a new phone its messages back, so EC3 would disappear, and a breach would expose every waiting message | persona | Stands |
| Decided: the service is a relay, not an archive: it deletes after delivery, and history is out (F1, 2.8). Keeping every chat, as [14] does, is about 100 TB a day, 37 PB a year, and the system becomes a store of chat history that devices read from | persona | Stands |
| Decided: one person uses a phone and up to four linked devices (1.2). With one phone, delivered would mean deletable, a message would make 2.1 copies, not 3.1, and FR4 and half of EC3 would go | persona | Stands |
| Decided: a group holds up to 1,024 members (1.4). At 100, a message makes at most 499 copies, not 5,119, so the service could make them all before the tick | persona | Stands |
| Decided: a lost region is out of scope, with the messages waiting there (2.5). Surviving it means storing every message in a second region before its tick, for about 30 to 80 ms of the 500 | persona | Stands |
| Decided: in a spike the tick stays fast and delivery runs late (2.2). A late tick needs about 5 million accepts a second, not 30 million, but the last sender waits 5 minutes for it, and a phone put away doesn't send | persona | Stands |
| When someone replaces their phone, does the sender's app send the waiting messages again by itself (1.3)? | persona | Yes, without asking the sender first |
| Is it text only, with storing photos and files out (1.5)? [1] has media in its core list | persona | Yes |
| Do online status, last seen and typing stay out (1.11)? [14] has the online indicator in its core list | persona | Yes |
| Does a message written offline go to the bottom of the chat when it's sent, not to where it was typed (1.7)? | persona | Yes |
| Is there no time limit for a phone in a pocket whose connection is dead (2.4)? | persona | Yes: a push tries to wake it |
| Is the load WhatsApp's own, 100 billion messages a day read as sent, rather than the 4 billion of [1] (2.1)? | persona | Yes |
| May a delivered message stay on the service for up to 24 hours, backups included (2.8)? The number is a guess | persona | Yes |
| Is a linked device dropped after 30 days without connecting (2.11)? | persona | Yes |
| May a tick be lost once its sender has been offline for 30 days (S1)? | persona | Yes, as for messages |
| When a datacenter is lost, may its devices be silent for up to 5 minutes (2.6)? One minute would need 6.8 times the usual login capacity in the two left, not 2.6 | persona | Yes |

The three assumptions that matter most if they're wrong, as the persona ranked them when it signed (SO1):

1. **9 million copies a second at peak** (NFR2) is a product of three guesses. At 5.2 copies a message it's 15.6 million, and with a datacenter lost the other two deliver 10.3 million, a third too little; everything after the first tick is the wrong size.
2. **A push wakes a phone in a pocket** (FR3, EC2). If it doesn't, that phone stays silent until someone opens the app, and no row would show it.
3. **1.5 million connection changes a second** (NFR2) is scaled up from 2014. At three times that, where a device is changes more often than messages arrive, and the login path and the record of where each device is are too small.

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| whatsapp | all | design | none | `/new-design whatsapp` |

## Reader test

**12/30/26, phase 5.** A fresh reader with only the doc was asked ten builder's questions: the three ticks, a phone away for 29 and 32 days, a retry two weeks later, a replaced phone, a laptop the sender doesn't know, a dead connection in a pocket, a removal from a full group, a lost datacenter, the spike, and load and encryption.

- **Right:** nine of the ten, each from the rows meant to answer it. On load it asked for a message size and the share of devices offline, which stay in this record.
- **Contradictions:** FR5's "none ever lost" against a sender who never comes back (C21). FR3 and EC2 against the longer times in NFR5 and EC5, which only this record settled (C22). NFR3's "every device shows a message once" against EC3, FR2 and FR3, fixed as wording: no device shows a message twice. NFR4's "people in the chat" against a removed member who still gets earlier messages, fixed as wording: the message's sender and recipients.
- **Fixed as wording:** FR1, a group's current members; FR4, the 30 days are the linked device's own; NFR2, for each size of chat, and a copy is one per device; EC3, devices already linked; EC4, from the moment the removal is confirmed; EC5, 3 copies a message; "on screen" for "open".
- **Left to the design:** when EC2's 30 seconds start, whether the last 1% of EC5's ticks are late or refused (the app keeps trying either way), the cost of checking connections, confirmation traffic of up to 9 million more events a second, and that message identities, order and ticks may outlive the message's text.
- **For the sweep:** the servers' part of the encryption is in no row (G1), and who counts as a recipient when a group changes (G2).

**12/30/26, final check 1.** A second fresh reader, given only the doc, read the text after the sweep and the humanize pass.

- **Contradictions:** FR4 against FR1, FR3 and NFR1 (C24); FR2 against EC4 on when a removal takes effect, and EC3 against EC4 for a member removed in the meantime (C25). It also asked whether NFR4's "keeps device lists and public keys" is a complete list; it isn't, and nothing in the row says "only", so nothing changed.
- **Ambiguities that changed a row:** where the 30 days start, what "then" meant in FR1, and whether EC3's exception covers the wait for the sender (C26).
- **Already in this record:** how NFR2 is measured, "cut off", who counts for the ticks, and whether an ordinary message may point to a file.
- **Left to the design:** the number of datacenters, message size, tick traffic, and how a full group handles additions that arrive together.

**12/30/26, final check 2.** A third fresh reader, given only the doc, read the text with C24 to C27 in it. It reported that no two core rows exclude each other, and five places that clash as written.

- **Fixed as wording:** NFR4, "hands out" for "keeps", since two readers took the list as complete; NFR5 and EC5, "speeds" for "times", so that nobody reads the 30 days into them.
- **Settled by this record, no row changed:** whether EC3's late copy breaks FR3 and NFR2 (C28), a retry on day 31, where NFR2's clock starts and stops, and when EC5's 10 minutes start. A replacement phone that FR1 doesn't name is owed what EC3 gives it.
- **Left to the design:** whether a send with an old device list is refused or accepted and repaired, whether later messages wait for a stuck one, tick and connection-check traffic, and what else must survive a lost datacenter.
- No third check was sent: two is the limit. The persona read the changed rows at sign-off.

## Conflicts

The decisions here are the persona's, made at the user's request. The user has not reviewed them.

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | F5's "one payload in, server copies it", F4's unreadable content | A device the sender didn't list can't read a copied payload, yet the sender would see two ticks ([2], pages 13 and 20) | servers keep device lists and keys; or keys are out and the gap stays; or the servers can read (1.1) | The servers' part is in scope, the protocol is out, and two ticks mean a device could read it | 12/29/26 |
| C2 | NFR1, 1.1 | A replaced phone can't read what one tick promised, and the service can't encrypt it again | lose it; or the sender's app sends it again; or leave it out (1.3) | The sender's app sends it again, and the case where it never comes online is an exception to NFR1 (EC3) | 12/29/26 |
| C3 | 1.7 as asked, 1.7's answer | A message written offline and placed where it was typed sits above hours of read messages, where nobody sees it | the place it was typed; or the place it was accepted | The place it was accepted (NFR3) | 12/29/26 |
| C4 | FR4, NFR4 | Two ticks show at the first device, but deleting then would starve the other devices | one condition; or two | Two: the tick is about people, deletion is about devices (1.6, NFR4) | 12/29/26 |
| C5 | EC1 (F3), NFR4 | A retry comes after the message was delivered and deleted, so the service has no trace of it | once, however late; once within a day; or no promise (2.7) | Once, for 30 days, in its first place, and the sender gets the right ticks | 12/29/26 |
| C6 | F5's "at 30M a second lose nothing we accepted" | A service that refuses nine sends out of ten passes | capacity of 3M, 5M or 30M a second; a fast or a late tick (2.2) | Ticks within 5 seconds, delivery back to normal 10 minutes later (EC5) | 12/29/26 |
| C7 | NFR2's 99%, NFR2's 30 seconds | Devices on a dead connection nobody has noticed yet are more than 1% of the time | count every device; or working connections only (2.4) | The 500 ms counts working connections; a dead one gets EC2 | 12/29/26 |
| C8 | NFR5, NFR2 | "Everyone else stays inside the bar" can't hold in the first seconds after a datacenter is lost, and "every device" can't come back | as proposed; or 30 seconds, and 99% of devices (2.6) | 30 seconds for everyone else, 5 minutes for 99% of the devices it held | 12/29/26 |
| C9 | FR3, NFR4 | A message is owed until day 30 and must be gone at day 30 | give deletion its own day | Gone by day 31 (NFR4) | 12/29/26 |
| C10 | FR3, 2.11 | A laptop back on day 31 is owed 30 days of messages, and gets none if it was unlinked at day 30 | no unlinking; or say it in FR4 | FR4 says it | 12/29/26 |
| C11 | FR1 as first worded, FR5 | "Gets it" let the service hand a device something it can't read while two ticks show for another device (2.13) | none open: 1.1 had settled it | FR1 says "can read it" | 12/29/26 |
| C12 | FR5 as first worded | "May be late, never wrong" passes a service that never shows a second tick (2.10) | 5 minutes; or 5 seconds at 99% | 99% within 5 seconds, none ever wrong | 12/29/26 |
| C13 | NFR5, EC2 | "99% of the devices it held within 5 minutes" fails whatever the design, since EC2 gives a phone in a pocket only a push (3.8) | none open: 2.4 had settled it | NFR5 counts devices with the app open | 12/30/26 |
| C14 | NFR5 and EC5, FR5 | As exceptions to all of FR5, they allowed false ticks during a failure (3.8) | none open: a tick is never wrong (F5) | They are exceptions to times only | 12/30/26 |
| C15 | FR5, 2.14 | Without a limit, 1% of later ticks, up to 2 billion a day, could never arrive (3.8) | all within 5 minutes; or none ever lost | None ever lost | 12/30/26 |
| C16 | EC3, FR1 | "Encrypts it again, or that device never gets it" is passed by an app that never encrypts anything again (3.4) | none open | The loss needs 30 days without the sender online, and names FR1, FR3 and NFR1 | 12/30/26 |
| C17 | NFR5, NFR4 | A datacenter that is cut off can't delete within 24 hours (3.8) | none open | NFR5 names NFR4's times | 12/30/26 |
| C18 | EC2 as first worded, FR3 | A service that pushes into a dead connection never wakes the phone, and passes (3.2) | none open | Both rows give the push the same 30 seconds | 12/30/26 |
| C19 | EC3, [2] page 20 | WhatsApp allows encrypting again for a missed linked device only for a short time; the row allows 30 days | a short window for that case; or one window for both (3.4) | One window, because a laptop that misses a message for good breaks FR1 | 12/30/26 |
| C20 | EC5, the counting in [6] | 30 million may count recipients, and accepting that many costs ten times NFR2's peak | 30 million; 10 million; or a late tick (3.5) | 30 million, marked (assumed) | 12/30/26 |
| C21 | FR5, EC3 | "None ever lost" binds the service to ticks for a sender who never returns; and a lost tick would let EC3 encrypt a delivered message again (reader test, S1) | 30 days; forever; or lost whenever the sender is offline | 30 days, as for messages | 12/30/26 |
| C22 | NFR5 and EC5, FR3, EC2, EC4 | Those rows cite NFR2's times, and only this record said that they loosen with it (reader test, S3) | none open: 3.8 had settled it | NFR5 and EC5 name every row whose time they relax | 12/30/26 |
| C23 | NFR5, EC2 | Naming EC2 left the phones in pockets of a lost datacenter with a push that has no time at all (S3) | none open | NFR5's 5 minutes cover both halves of EC2 | 12/30/26 |
| G1 | 1.1, NFR4 | "End-to-end encrypted" and the servers' part in it, device lists and public keys, stood in no row (S2) | none open: 1.1 had settled it | NFR4 opens with both | 12/30/26 |
| G2 | 1.6, 1.8, 1.10, 3.4, FR1, EC3 | Nothing said who counts as a recipient when a group or a person's devices change (reader test, S4) | none open: the interview had settled it | FR1: the members and devices at the time of sending. EC3: devices they already had, a new member's phone included | 12/30/26 |
| C24 | FR4, FR1 and NFR1 | A laptop unlinked at day 30 is still owed the messages accepted while it was away (final check, S6) | none open: 2.11 had settled it | FR4 names the exception, and FR3 leaves the 30 days to FR1 and NFR1 | 12/30/26 |
| C25 | FR2, EC4, EC3 | A message accepted between a removal and its confirmation was both barred and allowed, and one encrypted again could count as later (final check, S7) | none open: "after" means the chat's order (F5) | EC4: the change joins the chat's order. It covers leaving too | 12/30/26 |
| C26 | FR1, EC3 | The 30 days, the members and the devices had no common moment (final check, S8) | none open: 1.6 and 3.4 had settled it | The moment the service accepts the message | 12/30/26 |
| C27 | EC3, FR1 | In a group, "before the message reached any device" let one member's phone cancel what another is owed, and "a recipient" left out the sender's own laptop (S8) | none open | "A member", and "any of their devices" | 12/30/26 |
| C28 | EC3, FR3 and NFR2 | A message encrypted again days later is long past 30 seconds, and EC3 doesn't name those rows (final check, S9) | name NFR2 in EC3; or read a copy as existing once it's encrypted | A line in this record. Named as an exception, EC3 would also excuse a copy that is slow after it was encrypted again | 12/30/26 |

## Humanizer

**12/30/26.** The Problem Statement and every table were read with the `humanizer` skill, keeping the house style. Changed for clarity after the persona's last wording: the Problem Statement's second sentence, FR1, NFR2 and EC5. Every ID, number, tag and bounding word was compared before and after. No line had to go back to its original wording.
