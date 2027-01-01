# Requirement doc: YouTube Top K

Status: signed-off 12/31/26
Slug: youtube-top-k
Route: design
Scoping record: design_docs/youtube-top-k/scoping-record.md

## Problem Statement

People and the teams that build YouTube's pages want to know which videos were viewed most in the last hour, day, 30 days or ever, and creators dispute a rank that is wrong. At 280,000 views a second (assumed) over 20 billion videos, a counter for each video sorted on demand has a hot row and scans billions, and it answers only "ever"; a running list of the top videos breaks as soon as old views leave the window, because the video that should move up was thrown away. Out of scope: a trending page or any score besides views; lists by country, category, language or person; windows a caller names, and past charts; charts of channels or playlists; live viewers now; how a rank changed; titles and thumbnails; the counter on the watch page; unique viewers and watch time; judging which views are fake, and reinstating them; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can ask for the K most viewed public videos, K up to 1,000, in the latest list of the last 60 full minutes, the last 1,440 full minutes or ever, each made every minute, or of the last 720 full hours, made every hour, and gets their IDs in order with exact counts of the views and rulings saved here by the list's cutoff, ties by lower video ID, and the window's start and end. |
| FR2 | Every view that the judge approved, except those EC3 and LLD4 refuse, counts once however often it is sent, in the minute its play started: it is in every list whose window covers that minute and whose cutoff came after it was saved here, published lists are not rewritten, and a view or repeat that reaches us more than 24 hours after its start is dropped and its number reported (assumed). |
| FR3 | The judge can take back a number of views of one video in each of some minutes, in one ruling that applies whole, and once however often it is sent, to every list with a later cutoff that covers those minutes, and is refused whole if any of them is more than 31 days old (assumed). |
| FR4 | A video that becomes private, blocked or deleted leaves every list, published ones included, as an exception to FR2, and the next one moves up; made public again, it returns with the next list at the rank of its count, which went on growing, while a deleted one never returns and everything held about it but its ID is erased within 40 days (assumed). |
| FR5 | An operator can have one video's count in a list published in the last 5 days worked out again from stored views and rulings up to that list's cutoff, "ever" starting from the given or a saved total, and can correct the minutes or hours that were wrong, and "ever" with them, or "ever" alone, from the next list on, and once a day one list per window is worked out again over all videos, with an alarm on any difference (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 280,000 views a second at peak and 12 billion a day, 150 million different videos in an hour, up to 30% of all views on one, 1,000 rulings a minute with 1 million minutes in all, 100,000 reads a second, a catalog growing from 20 to 57 billion videos, and twice the views by adding machines without stopping, while lists stay exact but may be 15 minutes late, as an exception to NFR2 (assumed). |
| NFR2 | **Freshness.** In a month, 99% of the hour's, day's and "ever" lists are out within 1 minute of their window's end, with a cutoff 10 seconds after it, and of the 30 days' within 5, with the first minute's cutoff after it that passes NFR3, where a skipped list is a miss, but misses under a row that is an exception to this one don't count (assumed). |
| NFR3 | **Never silently incomplete.** As an exception to FR1, a list is skipped if, at its cutoff, silent senders carry more than 40% of all recent views, or late ones, who are not silent but had not said that all their views started up to the last full minute were saved here, more than 1%, though the 30 days' list tries again at each minute's cutoff until the next hour. A sender is silent once it has said nothing for 2 minutes while views could be saved, and stays so, at the share it had when last heard, until it has caught up or an operator has retired it. Any other list comes out once everything saved before its cutoff is counted, unless a newer one is out, and says what share the late and the silent carry (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses no saved view, ruling or total and counts none twice, new lists are out within 5 minutes and on time within 15, unless NFR3 skips them, and after up to an hour without counting or saving views they are on time within another hour, as an exception to NFR2 (assumed). |
| NFR5 | **Reading.** 99.99% of reads in a month are answered, 99% within 100 ms at our servers, from the last published list, with its age, and a hidden video is gone from all lists within 1 minute of the other service saying so, and that service's last word holds while it is down (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Views come at three times the peak for 10 minutes: all are saved, lists may be late, and are on time again within 30 minutes of its end, as an exception to NFR2 (assumed). |
| EC2 | The place where views are saved is down: they are not saved, and their senders keep them and send them again for up to FR2's 24 hours, and lists are skipped until NFR3 allows one, as an exception to NFR2. |
| EC3 | A view comes from a server whose clock is more than a minute ahead: it is refused for good and counted as dropped, with an alarm, and its sender counts as silent under NFR3 until the clock is right (assumed). |
| EC4 | A list has fewer than K videos to show, because its window began a short while ago, because too few have a count above zero, or because more than 1,000 of its videos and their replacements were hidden since it was made: it is shorter and says so, as an exception to FR1 (assumed). |
| EC5 | A ruling comes before the views it takes back: it applies at once, one video's count in a minute or hour may be below zero until they come, a video whose count in a window is zero or less isn't listed there, and a minute's or hour's count still below zero 24 hours after the ruling is reported and left as it is (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with three zones. |
| LLD2 | Views come from the YouTube design's play starts, each with its own ID, a video ID and the server's start time, and only once an existing judge has approved them, which it does within 5 seconds of the start or lets them pass; the senders are the servers that pass them on, each keeps a view until we answer, for up to 24 hours, and says every few seconds, also when it has nothing to send, up to what start time every view it will ever pass on has been saved here, and no zone's senders carry more than 40% of views; the judge may later take views back by video and minute, and another service says which videos are public (assumed). |
| LLD3 | A published list is never made from approximate counts. |
| LLD4 | "Ever" starts from given totals as of a start moment, which its lists give as their window's start, views that started before it are refused and a ruling on them changes only "ever", and a window that isn't full yet says since when it counts. |
