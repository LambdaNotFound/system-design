# Requirement doc: YouTube Top K

Status: draft
Slug: youtube-top-k
Route: design
Scoping record: design-doc/youtube-top-k/scoping.md

## Problem Statement

People and the teams that build YouTube's pages want to know which videos were viewed most in the last hour, day, 30 days or ever, and creators dispute a rank that is wrong. At 280,000 views a second (assumed) over 20 billion videos, a counter for each video sorted on demand has a hot row and scans billions, and it answers only "ever"; a running list of the top videos breaks as soon as old views leave the window, because the video that should move up was thrown away. Out of scope: a trending page or any score besides views; lists by country, category, language or person; windows a caller names, and past charts; charts of channels or playlists; live viewers now; how a rank changed; titles and thumbnails; the counter on the watch page; unique viewers and watch time; judging which views are fake, and reinstating them; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can ask for the K most viewed public videos, K up to 1,000, of the last 60 full minutes, the last 1,440 full minutes, the last 720 full hours or ever, and gets their IDs in order with exact counts of the views and rulings accepted here by the list's cutoff, ties by lower video ID, and the window's start and end. |
| FR2 | Every view that the judge accepted counts once however often it is sent, in the minute its play started: it is in every list whose window covers that minute and whose cutoff came after it was accepted here, published lists are not rewritten, and a view that reaches us more than 24 hours after its start is dropped and its number reported. |
| FR3 | The judge can take back a number of views of one video in each of some minutes, up to 30 days after they started, in one ruling that applies whole, and once however often it is sent, to every list with a later cutoff that covers those minutes (assumed). |
| FR4 | A video that becomes private, blocked or deleted leaves every list, published ones included, as an exception to FR2, and the next one moves up; made public again, it returns with the next list at the rank of its count, which went on growing, while a deleted one never returns and everything held about it is erased within 40 days (assumed). |
| FR5 | An operator can have one video's count in a list of the last 5 days worked out again from stored views and rulings, and once a day one list per window is worked out again over all videos, with an alarm on any difference; "ever" starts from the given or a saved total, and a recount changes nothing (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 280,000 views a second at peak and 12 billion a day, 150 million different videos in an hour, up to 30% of all views on one, 1,000 rulings a minute with 1 million minutes in all, 100,000 reads a second, a catalog growing from 20 to 57 billion videos, and twice the views by adding machines without stopping, while lists stay exact but may be 15 minutes late, as an exception to NFR2 (assumed). |
| NFR2 | **Freshness.** In a month, 99% of the hour's, day's and "ever" lists are out within 1 minute of their window's end and of the 30 days' within 5, a skipped list counting as a miss, each with everything accepted up to 10 seconds after that end (assumed). |
| NFR3 | **Never silently incomplete.** A list is skipped, not published, while any part of the counting has not handled everything accepted before its cutoff, or while senders of more than 1% of views, leaving out those silent for 2 minutes while views could be saved, have not said that they sent everything up to its end (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses no accepted view, ruling or total and counts none twice, new lists are out within 5 minutes and on time within 15, and after an hour without counting or saving views they are on time within another hour, as an exception to NFR2 (assumed). |
| NFR5 | **Reading.** 99.99% of reads in a month are answered, 99% within 100 ms at our servers, from the last complete list with its age when there is no newer one, and a hidden video is gone from all of them within 1 minute of the other service saying so, and that service's last word holds while it is down (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Views come at three times the peak for 10 minutes: all are accepted, lists may be late, and are on time again within 30 minutes, as an exception to NFR2 (assumed). |
| EC2 | The place where views are saved is down: they are not accepted, and their senders keep them and send them again for up to FR2's 24 hours, and lists are skipped until NFR3 allows one, as an exception to NFR2. |
| EC3 | A view comes from a server whose clock is more than a minute ahead: it is refused for good and counted as dropped, with an alarm (assumed). |
| EC4 | More than 1,000 listed videos are hidden before the next list is made: a list may be shorter than K, and says so, as an exception to FR1 (assumed). |
| EC5 | A ruling comes before the views it takes back: it applies at once, a count may be below zero until they come, and one still below zero 24 hours later is reported and left as it is (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with three zones. |
| LLD2 | Views come from the YouTube design's play starts, each with its own ID, a video ID and the server's start time; an existing judge accepts them and may later take some back by video and minute, each sender keeps a view until we answer, for up to 24 hours, and says up to what time it has sent everything; and another service says which videos are public. |
| LLD3 | A published list is never made from approximate counts. |
| LLD4 | "Ever" starts from given totals as of a start moment, views that started before it are refused and a ruling on them changes only "ever", and a window that isn't full yet says since when it counts. |
