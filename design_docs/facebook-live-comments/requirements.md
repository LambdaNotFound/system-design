# Requirement doc: Facebook Live Comments

Status: signed-off 12/31/26
Slug: facebook-live-comments
Route: design
Scoping record: design_docs/facebook-live-comments/scoping-record.md

## Problem Statement

People comment while they watch a live video, and everyone watching sees the comments move by within seconds. On a small broadcast that means every comment; on one with 8 million viewers and 10,000 comments a second (assumed), a person can read about 3 a second (assumed), so somebody has to choose which few each viewer gets. The obvious version, which sends everyone everything, makes 80 billion deliveries a second there, and a removed comment is still on the screens it reached. Out of scope: comments under ordinary posts, and new comments after the broadcast ends; reactions and viewer counts; replies, mentions, pinning and editing; pictures and stickers; choosing by language, and translation; lining comments up with a viewer's video delay or with the replay; notifications; paid comments; co-hosts; searching or exporting comments; showing who is watching; turning comments off or limiting them to followers; private audiences; comments for signed-out viewers; the ranking model and the abuse classifier; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A signed-in viewer can post a comment of up to 500 characters on a live broadcast, at most one every 2 seconds per person across their devices; they see it at once and, unless it is removed, for as long as they watch on that device, marked failed if refused, and a resend stays one comment. |
| FR2 | A signed-in viewer sees every comment, in FR4's order, while at most 30 arrive in any 10 seconds; beyond that, a label says some are left out, and they see 30 per 10 seconds that everyone shares (picked the broadcaster's first, then by a given score among those of the same few seconds, and shown in one sequence as picked), plus up to 10 more per 10 seconds of their friends', each added at the end as it comes; from 10 seconds after either of two people blocks the other, neither is shown or loads the other's comments, which aren't replaced, though those already on screen stay until comments are next loaded, by a reconnect too, and the broadcaster and moderation still see everyone's. |
| FR3 | A viewer who joins or returns sees the last 100 comments of the shared selection, in FR4's order, and then live ones added at the end, with no repeat and no hole where live begins, and a mark where earlier ones can be loaded. |
| FR4 | A viewer can page back through every comment that isn't removed, or hidden from them by FR2's blocks, in one unchanging order, from now or from any moment of the broadcast, while it is live and for as long as its video is kept. |
| FR5 | A comment's author, the broadcaster or moderation can remove it, and the latter two can remove every comment of one person's confirmed so far on the broadcast, bar them from commenting on it again, which they are told, or both; what is removed is gone from every screen for good, its author's included, except that a page open when something is removed after the broadcast keeps it until comments are next loaded. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold with 20 million viewers on 200,000 broadcasts, 8 million of them and 10,000 comments a second on one, 30,000 a second on the others together and at most 2 million viewers and 2,500 a second on any of those, and no broadcast, busy or failing, slows another, except those on the same lost machine or zone as in NFR4 (assumed). |
| NFR2 | **Speed.** 99% of comments are confirmed within 500 ms and 99% of first screens answered within 1 second at 100,000 joins a second, both measured at the server, and 99% of the comments FR2 shows are on screens with a working connection within 2 seconds of being confirmed, or 5 for the shared ones when some are left out (assumed). |
| NFR3 | **Taking back.** A removal confirmed during the broadcast leaves 99% of connected screens within 2 seconds and every screen within 10, older pages included, through any failure, if need be by EC2's hiding; pages read after any removal never hold what it removed, whose text is kept 90 days for moderators only (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses no confirmed comment, removal or bar, and 99% of the viewers connected through it, or watching a broadcast it handled, see live comments, and can post and remove, within 10 seconds, or 30 for a zone, as an exception to the speeds in NFR2 and NFR5 and to NFR3's 2 seconds (assumed). |
| NFR5 | **Paging back.** 99% of pages of 50 are answered within 500 ms at 50,000 a second, and paging slows before anything live does (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Comments on any one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's for that broadcast once the 30 seconds end, may be refused, at once (assumed). |
| EC2 | A phone can't be sure it knows every removal confirmed over 10 seconds ago, because it or its server is cut off: during the broadcast it hides every comment, the viewer's own included, until it can, as an exception to FR1, FR2, FR3 and FR4. |
| EC3 | The friend and block graph is down: people who need no block list, or whose list the system still holds, see comments but no friends' beyond the shared ones, and everyone else sees none but their own until their list loads, but can post, as an exception to FR2, FR3, FR4, NFR2 and NFR4. |
| EC4 | Some must be left out and a comment competing by score has none: it waits 3 seconds for one, then until the 4th may only fill a place that scored ones leave empty, and after that is no longer picked, so the selection goes on when scores stop (assumed). |
| EC5 | The broadcast ends with comments on their way: those received are kept, later ones are refused, and a resend of a kept one is still confirmed. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with several zones. |
| LLD2 | Video delivery, sign-in, the friend and block graph and the abuse classifier are existing services: each second the graph answers 100,000 block lists, both directions, and 40,000 friend lists, and it reports a new block within 5 seconds, while the classifier keeps up with NFR1, scores comments and can call this system's removal (assumed). |
| LLD3 | Comments are text only, and ranking is a simple given score. |

## Amendment 12/31/26

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**EC1.** It now reads:

| ID | Edge case |
| --- | --- |
| EC1 | Comments on any one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's for that broadcast once the 30 seconds end, may be refused, at once, and losing a machine or a zone during the burst may hold up its shared comments and confirmations for up to 15 seconds, or 30 for a zone, as an exception to NFR4 and to those 2 seconds (assumed). |

Why: by the design's own sum, on store speeds nobody has measured, a flood's shared comments are back 10.3 to 10.8 seconds after a store machine is lost at the longest stall, past NFR4's 10, and confirmations stall with them, past this row's 2; 15 seconds leaves room for the measurement. The cost: a rare outage in a burst may hold that broadcast's comments 5 seconds longer.

## Amendment 12/31/26, second

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**EC1.** It now reads, in place of the first amendment's row:

| ID | Edge case |
| --- | --- |
| EC1 | Comments on any one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's for that broadcast once the 30 seconds end, may be refused, at once, and losing a machine or a zone during the burst may hold up its shared comments and confirmations for up to 20 seconds, or 45 for a zone, as an exception to NFR4 and to those 2 seconds (assumed). |

Why: at the capacity the store is sized for, 384,000 rows a second with a zone gone, the design's own model gives 39 seconds for a zone, past the 30 of the first amendment, and 14.6 for a machine, which left almost nothing of the 15 on store speeds nobody has measured. Holding 30 would take about 108 store machines instead of 72, for one broadcast in a double fault. The cost: that one broadcast may stay frozen longer.
