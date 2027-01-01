# Requirement doc: YouTube

Status: signed-off 12/30/26
Slug: youtube
Route: design
Scoping record: design_docs/youtube/scoping-record.md

## Problem Statement

Creators upload about 230 videos a second, in any format and over bad connections, and viewers watch any of 20 billion of them (assumed). The obvious version takes the file in one request, encodes videos in the order they came on one worker each, and lets the edge fetch what it is asked for: a dropped phone starts again, a short clip waits behind an hour of 4K, and a million viewers of a video that no edge site holds all land on the store behind it. Placing files ahead of demand doesn't work here either: the median video has 39 views, and any of them may go viral within minutes (assumed). Out of scope: search, recommendations and feeds; live; comments, likes, subscriptions and notifications; public view counts, a separate counter that changes nothing about making or serving a video; ads and payouts; captions, thumbnails, editing and downloads; DRM; sharing by link and release times; resume position; replacing a video's file; how the checker works; codecs' insides; choosing sites; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A creator can upload a file in any common format, up to 100 GB and 12 hours, and after a break of up to 7 days the app goes on from what the server had confirmed; each upload a creator starts makes one video, even if the same file was uploaded before (assumed). |
| FR2 | An uploaded video becomes watchable in a low quality first and in the standard set, up to 1080p, later, never above its source, and its owner sees each version as waiting, ready or failed, with the reason. |
| FR3 | A video starts private: its owner can watch it once a version is ready, and anyone else only while the owner has it public and the checker allows it; the owner sees which is missing. |
| FR4 | Anyone allowed, without signing in if the video is public, can play a video, seek to any point, and get the best ready version their connection holds. |
| FR5 | A video stops playing for everyone else when its owner makes it private, and for everyone when its owner deletes it or the checker blocks it, as an exception to FR3; only a delete can't be undone, and within 30 days of it every copy is beyond recovery (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold while uploads, 3 minutes and 225 MB on average, follow a smooth daily wave (a sine) that peaks at 460 a second, twice its average, with 280,000 plays started a second, 83 million streams at 2.5 Mbps, and a catalog that grows from 20 to 57 billion videos in five years (assumed). |
| NFR2 | **Ready soon.** From the last byte, 99% of readable videos are watchable by their owner in a low quality within 1 minute or a tenth of their length, whichever is longer, and in the standard set within 3 hours; a video is open to everyone within 1 minute of its low quality being ready, the checker allowing it and its owner making it public, whichever comes last, and the checker's own time counts toward no limit (assumed). |
| NFR3 | **Speed and locality.** On a current device with a steady 10 Mbps line, 99% of plays and seeks show a picture within 2 seconds when the edge has the video and 4 when it doesn't, and at least 90% of the bytes at peak come from edge sites (assumed). |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses no confirmed upload byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working within 1 minute, which NFR2 and NFR3 don't count, though the standard set may miss NFR2 until a day after a lost zone returns; a version shown as ready is whole and never changes, a better one being added beside it, and the low quality and the standard set, once ready, stay until the video is deleted. |
| NFR5 | **Withdrawal.** Within 1 minute of a video being confirmed as private, deleted or blocked, no new play starts for those who lost it, and within 5 minutes their running ones stop, also at an edge site that is cut off, which stops every play whose permission it can't see renewed, as an exception to FR3, FR4, NFR2 and NFR4 (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A million people, spread over the sites like other viewers, open a video within 5 minutes that nobody has watched in a year: 99% start within NFR3's 4 seconds, and nobody watching anything else notices (assumed). |
| EC2 | One channel uploads 50,000 videos at once: only its own versions wait, low quality included, and an upload that would take it past 20 TB a day is refused before sending, as an exception to FR1 and NFR2 (assumed). |
| EC3 | Uploads run above NFR1's daily wave, up to twice its peak for up to 3 hours in any 2 days: low-quality versions keep their time, and the standard set may miss its 3 hours until a day after the surge ends, as an exception to NFR2 (assumed). |
| EC4 | The service that decides who may play is down, and not because one machine or zone was lost, which NFR4 covers: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, other plays are refused, after the hour every play is refused or stopped until the service is back, and a withdrawal made meanwhile shows as pending until then, as an exception to FR3, FR4, FR5, NFR2 and NFR5 (assumed). |
| EC5 | A file can't be read, or crashes the workers that try it: after 3 tries that failed because of the file, not because a machine or zone was lost, the versions that can't be made show as failed, the whole video fails if the low quality is one of them, any ready version otherwise still plays, and no other video misses NFR2 because of it. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Our own edge sites, steering players between them, failover, and quality switching in the player are given, as in the netflix design; what those sites hold is not. There are 3,000 sites of 500 TB each (assumed). |
| LLD2 | The encoding fleet is fixed at 500,000 cores over three zones of one region; an hour of video takes 8 core-hours for the standard set, 1 of them for the low quality (assumed). |
| LLD3 | The rights and policy checker is an existing service that takes a low-quality copy and answers allow or block, and sign-in exists. |
| LLD4 | The original is kept until the video is deleted. |
| LLD5 | At an average site, 93% of the bytes played are of pieces, in the same version, that the site also played in the ten days before (assumed). |

## Amendment 12/30/26

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**EC4.** It now reads:

| ID | Edge case |
| --- | --- |
| EC4 | The service that decides who may play is down, and not because one machine or zone was lost, which NFR4 covers: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, other plays are refused, after the hour every play is refused or stopped until the service is back, uploads started at least a minute before still take bytes while newer ones, starting or finishing one, publishing and seeing a video's state wait until then, a withdrawal made meanwhile shows as pending until then, and after an outage of up to 1 hour NFR2 may be missed for a day, as an exception to FR1, FR2, FR3, FR4, FR5, NFR2 and NFR5 (assumed). |

Why: uploads start in the same store that says who may play, so while it is down nobody can start or finish one, which FR1 forbade, and owners cannot see version states, which FR2 forbade. Letting uploads start elsewhere would need a second place for video IDs and daily totals, merged afterwards, for a rare outage. An hour of lost encoding at the peak can also push the standard set past NFR2 for up to a day. An upload started less than a minute before the outage may not yet show in two decision copies, so it waits too; waiting for the copies before answering would slow the start of every upload.
