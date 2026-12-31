# Requirement doc: YouTube Top K

Status: draft
Slug: youtube-top-k
Route: undecided
Scoping record: design-doc/youtube-top-k/scoping.md

## Problem Statement

People and the teams that build YouTube's pages want to know which videos were viewed most in the last hour, day, 30 days or ever, and creators dispute a rank that is wrong. At 280,000 views a second (assumed) over 20 billion videos, a counter for each video sorted on demand has a hot row and scans billions, and it answers only "ever"; a running list of the top videos breaks as soon as old views leave the window, because the video that should move up was thrown away. Out of scope: draft, to settle in round 1.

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
| LLD1 | One region with three zones. |
| LLD2 | Views come from the YouTube design's play starts, each with a unique ID, a video ID and the server's start time; an existing judge accepts them and may take some back, and another service says which videos are public. |
| LLD3 | A published list is never made from approximate counts. |
