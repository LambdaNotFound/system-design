# Requirement doc: YouTube Top K

Status: draft
Slug: youtube-top-k
Route: undecided
Scoping record: design-doc/youtube-top-k/scoping.md

## Problem Statement

People and the teams that build YouTube's pages want to know which videos were viewed most in the last hour, day, 30 days or ever, and creators dispute a rank that is wrong. At 280,000 views a second (assumed) over 20 billion videos, a counter for each video sorted on demand has a hot row and scans billions, and it answers only "ever"; a running list of the top videos breaks as soon as old views leave the window, because the video that should move up was thrown away. Out of scope: a trending page or any score besides views; lists by country, category, language or person; windows a caller names, and past charts; charts of channels or playlists; live viewers now; how a rank changed; titles and thumbnails; the counter on the watch page; unique viewers and watch time; judging which views are fake, and reinstating them; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can ask for the K most viewed public videos, K up to 1,000, of the last 60 full minutes, the last 1,440 full minutes, the last 720 full hours or ever, and gets their IDs in order with exact counts, ties by lower video ID, and the window's start and end. |
| FR2 | Every view that the judge accepted, at most 24 hours after its play started, counts once however often it is sent, in the minute it started: it is in every list, published after it arrived, whose window covers that minute, published lists are not rewritten, and later views are dropped and their number reported. |
| FR3 | The judge can take back, up to 30 days after they were counted, a number of views of one video in each of some minutes, in one ruling that applies whole and once however often it is sent, leaves every later list that covers those minutes, and is refused and reported if a count would fall below zero. |
| FR4 | A video that becomes private, blocked or deleted leaves every list and the next one moves up; made public again, it returns at the rank of its count, which went on growing, while a deleted one never returns and its counts are erased within 30 days. |
| FR5 | An operator can have one video's count in a list published in the last 5 days worked out again from the stored views and rulings and see it beside the published one, for "ever" from the given or a saved total onward; nothing is changed by it. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with three zones. |
| LLD2 | Views come from the YouTube design's play starts, each with a unique ID, a video ID and the server's start time; an existing judge accepts them and may later take some back by video and minute, and another service says which videos are public. |
| LLD3 | A published list is never made from approximate counts. |
