# Requirement doc: Google Docs

Status: draft
Slug: google-docs
Route: design
Scoping record: design-doc/google-docs/scoping.md

## Problem Statement

People writing one document together in a browser or a phone want to type at the same time, see their own keystrokes at once, and end with the same text, also after a lost reply, a dead server or days offline. Saving the whole document loses one person's paragraph, a lock outlives the laptop that took it, and sending "insert at position 120" leaves copies that differ for good with no error, because two people's edits move each other's positions. History is the larger store: at 5 million batches of edits a second at peak (assumed) it outgrows the text within about two months, and replaying it makes an old document slow to open. Out of scope: comments and suggested edits; search; import and export; the file list, folders and copying a document; creating a document offline; the sharing screens; tables and storing images; spreadsheets and slides; mail; end-to-end encryption; AI writing; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own while the app stays open; all copies end the same, with every character saved and not deleted there once. |
| FR2 | A person sees "Saved" only when every edit they made so far is stored safely, and others see an edit only once it is; until then it stays on the device, lost only if the device's storage is, and a refused one is taken off the page and kept for copying, with the reason. |
| FR3 | A person can create a document, or open one and get the latest text with every edit saved before, then live edits without a gap if they are an editor holding one of its 100 places, or else text at most 10 seconds old. |
| FR4 | A person can edit offline any document that device synced in the last 30 days, and on return within those 30 days the edits merge without a question or a need for one of the 100 places, as one change dated when it merged and marked with when it was typed, with the text from just before kept in history. |
| FR5 | An editor can see the text at any minute since the document was created, and named versions, with who changed what, and restore any as a new edit, until the owner deletes the document. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 25 million open sessions, 20 million open documents, 5 million batches of edits and 50,000 opens a second, and 50 billion documents, and at four times that by adding machines without stopping, though a document's 100 places stay 100 (assumed). |
| NFR2 | **Speed.** Measured at the server, 99% of edits are saved, confirmed and on their way to the other editors within 200 ms, and 99% of opens are answered within 1 second, of past versions within 3, and of offline stretches merged within 5, or a minute if over two days long, whatever the document's age (assumed). |
| NFR3 | **Surviving a failure.** Losing or pausing any machine or zone loses no saved edit, applies none twice and leaves one order; after each failure, 99% of documents edited in the last minute can be opened and edited together within 10 seconds, or 30 for a zone, and the rest within 5 minutes, and a planned move pauses a document for at most 2 seconds, as an exception to FR1, FR3, NFR2 and EC5 (assumed). |
| NFR4 | **Keeping and erasing.** Every saved edit is kept as long as its document, and a version once shown always shows the same text and authors; a deleted document is closed to everyone within 10 seconds, can be brought back by its owner for 14 days, and is erased everywhere, backups included, within 30 (assumed). |
| NFR5 | **Access.** We send no text to a person, and take no edit from them, later than 10 seconds after the access service says they may not have it or make it, or 5 minutes after its last answer if it is silent, as an exception to FR1, FR3, FR5 and NFR2 (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | People change the same text at once, live, after being offline or by a restore: what each types in one go at one spot stays whole, one after the other, text typed inside a range someone else deletes stays where that was, and for each style property the last change to reach the server wins. |
| EC2 | A copy differs from the server's: it is found within a minute of being connected, and before any offline edits merge, and is replaced by the server's text, while its unsaved edits are kept for copying, not merged, and the person is told, as an exception to FR1 and FR4 (assumed). |
| EC3 | Someone loses access, or may only view, with edits unsaved: those edits are refused and kept for copying, and the rest of the document leaves the device when it next connects, unless they may still view it, as an exception to FR4. |
| EC4 | A third of all sessions reconnect within a minute, each with unsaved edits: none is lost, people who stayed connected notice nothing, and everyone is back within 5 minutes, recently edited documents first, as an exception to FR3 and NFR2 (assumed). |
| EC5 | 100,000 people open one document: its 100 live editors notice nothing, everyone else gets text at most 10 seconds old, a waiting editor gets a place when one frees, and beyond 100,000 the text may be older, as an exception to FR3 (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with three zones. |
| LLD2 | Sign-in and an access service that says who may view or edit a document already exist, and the access service reports a change within 5 seconds (assumed). |
| LLD3 | Every edit goes through the server, which can read the text: no peer-to-peer editing. |
| LLD4 | A document holds text, character and paragraph styles and lists, an image is a reference that takes one character's place, and a document that has reached 1 million characters takes only edits that don't lengthen it. |
| LLD5 | After the edit format changes, edits from apps still on the old one are converted on arrival for 30 days, and an older app can read but not type until it is updated. |
