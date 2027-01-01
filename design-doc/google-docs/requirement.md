# Requirement doc: Google Docs

Status: draft
Slug: google-docs
Route: undecided
Scoping record: design-doc/google-docs/scoping.md

## Problem Statement

People writing one document together in a browser or a phone want to type at the same time, see their own keystrokes at once, and end with the same text, also after a lost reply, a dead server or days offline. Saving the whole document loses one person's paragraph, a lock outlives the laptop that took it, and sending "insert at position 120" leaves copies that differ for good with no error, because two people's edits move each other's positions. History is the larger store: at 5 million batches of edits a second at peak (assumed) it outgrows the text within about two months, and replaying it makes an old document slow to open. Out of scope: draft, to settle in round 1.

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
| LLD2 | Sign-in and an access service that says who may view or edit a document already exist, and the access service reports a change within 5 seconds (assumed). |
| LLD3 | Every edit goes through the server, which can read the text: no peer-to-peer editing. |
| LLD4 | A document holds text, character and paragraph styles and lists, and an image is a reference that takes one character's place. |
