# Requirement doc: YouTube

Status: draft
Slug: youtube
Route: undecided
Scoping record: design-doc/youtube/scoping.md

## Problem Statement

Creators upload about 230 videos a second, in any format and over bad connections, and viewers watch any of 20 billion of them (assumed). The obvious version takes the file in one request, encodes videos in the order they came on one worker each, and lets the edge fetch what it is asked for: a dropped phone starts again, a short clip waits behind an hour of 4K, and a million viewers of a video that no edge site holds all land on the store behind it. Placing files ahead of demand doesn't work here either: the median video has 39 views, and any of them may go viral within minutes (assumed). Out of scope: search, recommendations and feeds; live; comments, likes, subscriptions and notifications; public view counts, a separate counter that changes nothing about making or serving a video; ads and payouts; captions, thumbnails, editing and downloads; DRM; sharing by link and release times; resume position; replacing a video's file; how the checker works; codecs' insides; choosing sites; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A creator can upload a file in any common format, up to 100 GB and 12 hours of video, and after a break of up to 7 days the app goes on from what the server had confirmed, which makes one video (assumed). |
| FR2 | An uploaded video becomes watchable in a low quality first and in the standard set later, never above its source, and its owner sees each version as waiting, ready or failed with the reason. |
| FR3 | A video's owner can watch it as soon as a version is ready, and anyone else only once the owner has made it public and the checker has allowed it. |
| FR4 | Anyone allowed can play a video, seek to any point, and get the best ready version their connection holds. |
| FR5 | A video that its owner makes private or deletes, or that the checker blocks even for its owner, stops playing for those who lost it; private and blocked can be undone, and a deleted video's bytes are gone everywhere within 30 days (assumed). |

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
