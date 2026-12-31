# Requirement doc: Facebook Live Comments

Status: draft
Slug: facebook-live-comments
Route: undecided
Scoping record: design-doc/facebook-live-comments/scoping.md

## Problem Statement

People comment while they watch a live video, and everyone watching sees the comments move by within a couple of seconds. On a small broadcast that means every comment; on one with 8 million viewers and 10,000 comments a second (assumed), a person can read about 3 a second (assumed), so somebody has to choose which few each viewer gets. The obvious version, which sends everyone everything, makes 80 billion deliveries a second there, and a removed comment is still on the screens it reached. Out of scope: comments under ordinary posts, and new comments after the broadcast ends; reactions and viewer counts; replies, mentions, pinning and editing; pictures and stickers; choosing by language, and translation; lining comments up with a viewer's video delay or with the replay; notifications; paid comments; co-hosts; searching or exporting comments; showing who is watching; turning comments off or limiting them to followers; private audiences; the ranking model and the abuse classifier; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A signed-in viewer can post a comment of up to 500 characters on a live broadcast, at most one every 2 seconds, sees their own at once, marked failed if it is refused, and a resend of it stays one comment. |
| FR2 | A viewer sees every comment, in one order, as long as at most 30 arrive in any 10 seconds; beyond that, they see a selection of 30 in 10 seconds that everyone shares, the broadcaster's first, then those with a score by that score, then the rest, plus up to 10 of their friends', under a label that says some are left out, and never a comment by someone who blocked them or whom they blocked. |
| FR3 | A viewer who joins or returns sees the last 100 comments of the shared selection and then live ones, with no repeat and no hole where live begins, and a mark where earlier ones can be loaded. |
| FR4 | A viewer can page back through every comment that isn't removed or blocked, in one unchanging order, from now or from any moment of the broadcast, while it is live and for as long as its video is kept. |
| FR5 | A comment's author, the broadcaster or moderation can remove it, and the broadcaster or moderation can remove everything one person wrote on the broadcast in one step, or bar them, and they are told so, from commenting on it again; what is removed is gone from every screen for good, its author's included. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold with 20 million viewers on 200,000 broadcasts, 8 million of them on one, 10,000 comments a second there and 30,000 on all the others together, and no broadcast, busy or failing, slows another, except those on the same lost machine or zone as in NFR4 (assumed). |
| NFR2 | **Speed.** 99% of comments are confirmed within 500 ms, 99% of those FR2 shows are on connected screens within 2 seconds of being confirmed, and 99% of first screens are answered within 1 second at 100,000 joins a second, measured at the server (assumed). |
| NFR3 | **Taking back.** A removal leaves 99% of connected screens within 2 seconds of being confirmed, and every live screen within 10, through any failure, and pages read after it never hold what it removed (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses no confirmed comment, removal or bar, and 99% of its viewers see live comments, and can post and remove, within 10 seconds, or 30 for a zone (assumed). |
| NFR5 | **Paging back.** 99% of pages of 50 are answered within 500 ms at 50,000 a second, and paging slows before anything live does (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Comments on one broadcast jump to 80,000 a second for 30 seconds: all are confirmed, as an exception to NFR2 within 2 seconds, friends' comments may be left out, the selection stays on time, and past that load or time comments are refused at once while other broadcasts notice nothing (assumed). |
| EC2 | A phone, or the server it talks to, has gone 10 seconds without word that it knows of every removal: it hides the comments until it has caught up (assumed). |
| EC3 | The friend and block graph is down: people already watching keep the lists they have and see no new friends' comments, and people arriving see no comments until their block list loads, but can post. |
| EC4 | Scores stop coming: the shared selection goes on with unscored comments. |
| EC5 | The broadcast ends while comments are on their way: those that were received are kept, and later ones are refused. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with several zones. |
| LLD2 | Video delivery, sign-in, the friend and block graph and the abuse classifier are existing services; the classifier scores comments and can call this system's removal. |
| LLD3 | Comments are text only, and ranking is a simple given score. |
