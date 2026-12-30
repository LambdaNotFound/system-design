# Requirement doc: YouTube

Status: draft
Slug: youtube
Route: undecided
Scoping record: design-doc/youtube/scoping.md

## Problem Statement

Creators upload about 230 videos a second, in any format and over bad connections, and viewers watch any of 20 billion of them (assumed). The obvious version takes the file in one request, encodes videos in the order they came on one worker each, and lets the edge fetch what it is asked for: a dropped phone starts again, a short clip waits behind an hour of 4K, and a million viewers of a video that no edge site holds all land on the store behind it. Placing files ahead of demand doesn't work here either: the median video has 39 views, and any of them may go viral within minutes (assumed). Out of scope: draft, to settle in round 1.

## Functional Requirements

| ID | Requirement |
| --- | --- |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Our own edge sites, steering players between them, failover, and quality switching in the player are given, as in the netflix design; what those sites hold is not. |
| LLD2 | The encoding fleet is fixed for the day. |
| LLD3 | The rights and policy checker is an existing service that takes a low-quality copy and answers allow or block, and sign-in exists. |
