# Requirement doc: Google Docs

Status: draft
Slug: google-docs
Route: undecided
Scoping record: design-doc/google-docs/scoping.md

## Problem Statement

People writing one document together in a browser or a phone want to type at the same time, see their own keystrokes at once, and end with the same text, also after a lost reply, a dead server or days offline. Saving the whole document loses one person's paragraph, a lock outlives the laptop that took it, and sending "insert at position 120" leaves copies that differ for good with no error, because two people's edits move each other's positions. History is the larger store: at 5 million batches of edits a second at peak (assumed) it outgrows the text within about two months, and replaying it makes an old document slow to open. Out of scope: comments and suggested edits; search; import and export; the file list, folders and copying a document; the sharing screens; tables and storing images; spreadsheets and slides; mail; end-to-end encryption; AI writing; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own; all copies end the same, with every character typed and not deleted there once. |
| FR2 | A person sees "Saved" only when every edit they made so far is stored safely; until then edits stay on the device, and a refused one is taken off the page and kept for copying, with the reason. |
| FR3 | A person can create a document, or open one and get the latest text with every edit saved before, then live edits without a gap if they hold one of the 100 places, or else text at most 10 seconds old. |
| FR4 | A person can edit offline any document opened on that device in the last 30 days, and on return within 30 days of its last sync the edits merge without a question, as one change, with the text from just before kept in history. |
| FR5 | An editor can see the text at any minute of the last 30 days, one version per editing session before that, and named versions, with who changed what, and restore any as a new edit, until the owner deletes the document and its history. |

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
