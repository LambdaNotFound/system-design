# Requirement doc: Facebook Live Comments

Status: draft
Slug: facebook-live-comments
Route: undecided
Scoping record: design-doc/facebook-live-comments/scoping.md

## Problem Statement

People comment while they watch a live video, and everyone watching sees the comments move by within a couple of seconds. On a small broadcast that means every comment; on one with 8 million viewers and 10,000 comments a second (assumed), a person can read about 3 a second (assumed), so somebody has to choose which few each viewer gets. The obvious version, which sends everyone everything, makes 80 billion deliveries a second there, and a removed comment is still on the screens it reached. Out of scope: draft, to settle in round 1.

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
| LLD1 | One region with several zones. |
| LLD2 | Video delivery, sign-in, the friend and block graph and the abuse classifier are existing services; the classifier calls this system's removal. |
| LLD3 | Comments are text only, and ranking is a simple given score. |
