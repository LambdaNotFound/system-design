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
| FR2 | An uploaded video becomes watchable in a low quality first and in the standard set, up to 1080p, later, never above its source, and its owner sees each version as waiting, ready or failed with the reason. |
| FR3 | A video's owner can watch it as soon as a version is ready, and anyone else only once the owner has made it public and the checker has allowed it. |
| FR4 | Anyone allowed can play a video, seek to any point, and get the best ready version their connection holds. |
| FR5 | A video that its owner makes private or deletes, or that the checker blocks even for its owner, as an exception to FR3, stops playing for those who lost it; private and blocked can be undone, and a deleted video's bytes are gone everywhere within 30 days (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold at 460 uploads a second of 3 minutes on average, about twice the daily average, 280,000 plays started a second, 83 million streams at 2.5 Mbps, and a catalog that grows from 20 to 57 billion videos in five years (assumed). |
| NFR2 | **Ready soon.** From the last byte, 99% of videos are watchable by their owner in a low quality within 1 minute or a tenth of their length, whichever is longer, and in the standard set within 3 hours; one that is allowed and made public is open to everyone within 1 minute (assumed). |
| NFR3 | **Speed and locality.** On a current device with a steady 10 Mbps line, 99% of plays and seeks show a picture within 2 seconds when the edge has the video and 4 when it doesn't, and at least 90% of the bytes at peak come from edge sites (assumed). |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses no confirmed byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working again within 1 minute, though the standard set may miss NFR2 until a lost zone is back; a version shown as ready is whole and never changes. |
| NFR5 | **Withdrawal.** Within 1 minute of the owner or the checker being told it is done, no new play of the video starts, and within 5 minutes running ones stop, also at an edge site that is cut off (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A million people open a video within 5 minutes that nobody has watched in a year: every play starts within NFR3's 4 seconds, and nobody watching anything else notices (assumed). |
| EC2 | One channel uploads 50,000 videos at once: only its own wait, and past 20 TB a day it is refused before sending, as an exception to FR1 and NFR2 (assumed). |
| EC3 | The encoding fleet falls behind: low-quality versions keep their time, and the standard set waits past its 3 hours, as an exception to NFR2. |
| EC4 | The service that decides who may play is down: videos last known to be public and allowed go on starting for up to 1 hour, as an exception to NFR5, and every other play is refused (assumed). |
| EC5 | The checker is down: new videos stay with their owner, who is told why, and videos already allowed go on playing. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Our own edge sites, steering players between them, failover, and quality switching in the player are given, as in the netflix design; what those sites hold is not; there are 3,000, with 500 TB each (assumed). |
| LLD2 | The encoding fleet is fixed at 500,000 cores (assumed). |
| LLD3 | The rights and policy checker is an existing service that takes a low-quality copy and answers allow or block, and sign-in exists. |
