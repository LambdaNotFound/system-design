# Requirement doc: WhatsApp

Status: signed-off 12/30/26
Signed by: a persona, at the user's request; the user has not reviewed this doc
Slug: whatsapp
Route: design
Scoping record: design_docs/whatsapp/scoping-record.md

## Problem Statement

People who message friends and family from phones on bad networks need to trust that a sent message will arrive, even if the other phone is off for days. A phone that asks for news every 10 seconds hears it 5 seconds late on average; one that waits to be told misses whatever is sent over a dead connection. With 950 million devices connected at peak (assumed) and about a million to a server, two people chatting are rarely on the same one (inferred). Out of scope: calls; online status and typing; storing photos and files; sign-up and contacts; the encryption protocol; status, channels and communities; editing, deleting, reactions; history, search and backups; spam and blocking; businesses; group roles; the loss of a whole region, with the messages waiting there.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can send a text message to one person or a group they are in, and every device the chat's members have when the service accepts it can read it on connecting within 30 days. |
| FR2 | A person can create a group of up to 1,024 members; any member can add or remove others, or leave; new members get nothing accepted before joining. |
| FR3 | Within NFR2's 30 seconds of reconnecting, a device gets every waiting message, if its network can carry them; until then, a push notification without readable text tries to wake it just as fast. |
| FR4 | A person can use a phone and up to four linked devices; each linked one works without the phone until unlinked or itself offline for 30 days, as an exception to FR1 and NFR1. |
| FR5 | A sender sees one tick when the service has the message, two when a device of every recipient saved it readable, blue when all read it; 99% of later ticks reach a connected sender within 5 seconds, none ever wrong, none lost within 30 days. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Durability.** A message with one tick survives the loss of any one machine or datacenter until every device it is for has it, or 30 days pass. |
| NFR2 | **Peak speed.** With 950 million devices connected, 1.5 million connection changes and 3 million messages (9 million device copies) a second (assumed), 99% of first ticks and copies for working connections leave the service within 500 ms for each chat size, all within 30 seconds. |
| NFR3 | **Order.** No device shows a message twice, and all show a chat in one order, set as the service accepts messages, with each device's own messages in the order typed. |
| NFR4 | **Privacy.** Messages are end-to-end encrypted, readable only on the sender's and recipients' devices: the service hands out device lists and public keys, and keeps no copy of a message beyond 24 hours after every device it is for has it, or beyond 31 days. |
| NFR5 | **Availability.** When a datacenter is lost or cut off, everyone elsewhere is back within NFR2 in 30 seconds, and 99% of its devices get what EC2 promises within 5 minutes, as an exception to the speeds in FR3, FR5, NFR2, NFR4, EC2 and EC4. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A sender's app retries, up to 30 days later, a message already delivered and deleted: every device shows it once, in its first place, and the sender gets the right ticks. |
| EC2 | A device's connection dies unnoticed, or moves, with messages on the way: within NFR2's 30 seconds it has them if its app is on screen with a working network, otherwise a push tries to wake it. |
| EC3 | A member replaced their phone before any of their devices got the message, or the sender's app didn't know one they already had: the app encrypts it again when next online or, once 30 days pass, never, as an exception to FR1 and NFR1. |
| EC4 | A member leaves or is removed while others send: the change joins the chat's order, confirmed as fast as NFR2's first tick, and no later message reaches them. |
| EC5 | At 30 million messages a second for one minute, 3 copies each (assumed), 99% get one tick within 5 seconds, no ticked message is lost, and no backlog remains 10 minutes later, as an exception to the speeds in FR3, FR5, NFR2, EC2 and EC4. |

## Amendment 12/30/26

Made by the persona, at the user's request, during the design loop and before any approval. The user has not reviewed it.

No row's words change. This is how NFR2 reads:

NFR2's "all within 30 seconds" holds through any one fault, whether a connection dies or something fails inside the service, however long that lasts. A separate, later fault on the same copy, tick or push restarts the 30 seconds. FR3, EC2 and EC4 inherit this. Only the 30 seconds loosen; a lost datacenter stays under NFR5.

Why: a copy lost, handed over again after a reconnect and lost once more takes up to about 51 s. No timer meets "all within 30 seconds" through any number of losses in a row, and a shorter one would cut off phones on slow networks.

## Amendment 12/31/26, second

Made by the persona, at the user's request, during the design loop and before any approval. The user has not reviewed it.

No row's words change. This is how NFR5 reads:

NFR5's "lost or cut off" also covers a datacenter whose devices can no longer reach it over the internet, while the other datacenters still can. The devices it held then have NFR5's 5 minutes; everyone else keeps the 30 seconds. NFR4's deadlines stay: that datacenter can still delete.

Why: its devices lose the same thing as in a lost datacenter, and moving 317 million of them in 30 seconds needs about 10.6 million logins a second, when the two left can spare 1.5 million.

## Amendment 12/31/26, third

Made by the persona, at the user's request, during the design loop and before any approval. The user has not reviewed it.

No row's words change. This is how NFR2 and EC3 read:

NFR2: When one fault cuts off more than 45 million devices, but no whole datacenter, each further 2 million may add a second to NFR2's 30 seconds, up to 5 minutes in all. This covers those devices and anyone connecting meanwhile. FR3, EC2 and EC4 inherit it; working connections lose nothing.

EC3: EC3 also covers a copy that the service delivered unchanged but a device can't decrypt, even one the sender's app knew: the app encrypts it again when next online or, once 30 days pass, never. Until that device can read it, no tick counts that device.

Why: NFR2, because no login capacity covers every such fault, and twice as much would stand idle for this one. EC3, because a service that can't read messages (NFR4) can't encrypt one again; only an app of the sender's can.

## Amendment 12/31/26, fourth

Made by the persona, at the user's request, during the design loop and before any approval. The user has not reviewed it.

No row's words change. This is how EC3 reads:

EC3: An app restored from a backup counts as never coming online for the messages in that backup, unless it can verify that the member still has the phone they had when the message was accepted. The sender's other devices still answer. Otherwise that member may never get it.

Why: a restored app may have lost the tick that says the message was delivered. If it stays silent, a message is missing and the sender can send it again. If it answers wrongly, a delivered message goes to whoever holds the number now.
