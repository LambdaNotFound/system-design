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
| FR2 | A viewer sees every comment, in one order, as long as at most 30 arrive in any 10 seconds; beyond that, they see a selection of 30 in 10 seconds that everyone shares, the broadcaster's first and then by a given score, plus up to 10 of their friends', under a label that says some are left out, and never a comment by someone who blocked them or whom they blocked. |
| FR3 | A viewer who joins or returns sees the last 100 comments of the shared selection and then live ones, with no repeat and no hole where live begins, and a mark where earlier ones can be loaded. |
| FR4 | A viewer can page back through every comment that isn't removed or blocked, in one unchanging order, from now or from any moment of the broadcast, while it is live and for as long as its video is kept. |
| FR5 | A comment's author, the broadcaster or moderation can remove it, and the broadcaster or moderation can remove everything one person wrote on the broadcast in one step, or bar them from commenting on it again; what is removed is gone from every screen for good, its author's included. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with several zones. |
| LLD2 | Video delivery, sign-in, the friend and block graph and the abuse classifier are existing services; the classifier scores comments and can call this system's removal. |
| LLD3 | Comments are text only, and ranking is a simple given score. |
