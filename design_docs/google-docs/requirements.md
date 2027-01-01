# Requirement doc: Google Docs

Status: signed-off 01/01/27
Slug: google-docs
Route: design
Scoping record: design_docs/google-docs/scoping-record.md

## Problem Statement

People writing one document together in a browser or a phone want to type at the same time, see their own keystrokes at once, and end with the same text, also after a lost reply, a dead server or days offline. Saving the whole document loses one person's paragraph, a lock outlives the laptop that took it, and sending "insert at position 120" leaves copies that differ for good with no error, because two people's edits move each other's positions. History is the larger store: at 5 million batches of edits a second at peak (assumed) it outgrows the text within about two months, and replaying it makes an old document slow to open. Out of scope: comments and suggested edits; search; import and export; the file list, folders and copying a document; creating a document offline; the sharing screens; tables and storing images; spreadsheets and slides; mail; end-to-end encryption; AI writing; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own while the app stays open, which reverses only what that edit itself changed and nobody else has changed since; all copies end the same, with every character saved and not deleted there once. |
| FR2 | A person sees "Saved" only when every edit they made so far, refused ones aside, is stored safely, and others see an edit only once it is; until then it stays on the device, lost only if the device's storage is, and a refused one is taken off the page, together with every later unsaved one on that device to the same document, and kept for copying, with the reason. |
| FR3 | A person can create a document, or open one: an editor who gets one of its 100 places, one for each open tab or app, freed when it is closed or 5 minutes after its connection is lost, gets the latest text with every edit saved before and then live edits without a gap, and everyone else gets text at most 10 seconds old, from the first screen on (assumed). |
| FR4 | A person can edit offline any document that device synced in the last 30 days, after which the app, having warned them, stops taking edits, and on return within those 30 days the edits merge without a question or a need for one of the 100 places, as one change dated when it merged and marked with when it was typed, with the text from just before kept in history, while edits that return later are refused. |
| FR5 | An editor can see the text as it was at the end of any past minute since the document was created, and named versions, with who changed each piece of it, and restore any as a new edit, until the owner deletes the document, and again if the owner brings it back, while a viewer is sent only FR3's text, never history. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 25 million open sessions, 20 million open documents, 5 million batches of edits and 50,000 opens a second, and 50 billion documents, and at four times that by adding machines without stopping, though a document's 100 places stay 100 (assumed). |
| NFR2 | **Speed.** Measured at the server, 99% of edits are saved, confirmed and on their way to the other editors within 200 ms, and 99% of opens are answered within 1 second, of past versions within 3, and of offline stretches merged within 5, or a minute if over two days long, whatever the document's age (assumed). |
| NFR3 | **Surviving a failure.** Losing or pausing any machine or zone loses no saved edit, applies none twice and leaves one order; after each failure, 99% of documents edited in the last minute can be opened and edited together within 10 seconds, or 30 for a zone, and all others, those only being read included, within 5 minutes, and a planned move pauses a document for at most 2 seconds, as an exception to FR1, FR3, FR5, NFR2, EC2, EC4 and EC5 (assumed). |
| NFR4 | **Keeping and erasing.** Every saved edit is kept as long as its document, and a version once shown always shows the same text and authors, through every change of format; a document can be deleted even while it can't be edited, and is then closed to everyone within 10 seconds of our confirming it, through any failure, can be brought back by its owner for 14 days, and is erased everywhere we store it, backups included, within 30 (assumed). |
| NFR5 | **Access.** We send no text to a person, and save no edit of theirs, later than 10 seconds after the access service reports that they may not have it or make it, or while the service hasn't confirmed for 5 minutes that its reports are complete, when edits wait on the device as if offline, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, EC2, EC4 and EC5 (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | People change the same text at once, live, after being offline or by a restore: what each types in one go at one spot stays whole, one after the other, a deletion or a restore removes only what its author's copy showed, so text typed meanwhile inside the removed range stays where that was, and for each style property the last change to reach the server wins, even one made earlier offline. |
| EC2 | A copy differs from the server's: it is found within a minute at any time while connected, and on return before any offline edits merge, and is replaced by the server's text, while its unsaved edits are kept for copying, not merged, and the person is told, as an exception to FR1 and FR4 (assumed). |
| EC3 | Someone loses access, or may only view, or the document is deleted, with edits unsaved: edits the server hasn't saved are refused and kept for copying, those it has saved stay, the app learns which is which when it next connects, and the rest of the document then leaves the device, except that someone who may still view it keeps the current text, without history, as an exception to FR4. |
| EC4 | The network between us and a third of all sessions fails and returns while our machines stay up, and they reconnect within a minute, each with unsaved edits: none is lost, people who stayed connected notice nothing, and everyone is back within 5 minutes, recently edited documents first, as an exception to FR3 and NFR2 (assumed). |
| EC5 | 100,000 people open one document: its 100 live editors notice nothing, everyone else gets text at most 10 seconds old, a waiting editor gets a place when one frees, and beyond 100,000 the text may be older, as an exception to FR3 (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One region with three zones. |
| LLD2 | Sign-in and an access service that says who owns a document and who may view or edit it already exist, and the access service reports every change within 5 seconds and keeps confirming that its reports are complete, while deleting a document and bringing it back are asked of us (assumed). |
| LLD3 | Every edit goes through the server, which can read the text: no peer-to-peer editing. |
| LLD4 | A document holds text, character and paragraph styles and lists, an image is a reference that takes one character's place, and once an edit, taken whole, has brought a document to 1 million characters, it takes only edits that leave it no longer, and undos and restores, and nothing takes it past 2 million, as an exception to FR1, FR4 and FR5 (assumed). |
| LLD5 | After the edit format changes, an app still on the old one works as before for 30 days, and then, offline too, can read but not type until it is updated, while what it typed in those 30 days is still converted when it arrives within FR4's 30 days, as an exception to FR1, FR4 and FR5 (assumed). |

## Amendment 01/01/27

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**NFR5.** It now reads:

| ID | Requirement |
| --- | --- |
| NFR5 | **Access.** We send no text to a person, and save no edit of theirs, later than 10 seconds after the access service reports that they may not have it or make it, or while the service hasn't confirmed for 5 minutes that its reports are complete, when edits wait on the device as if offline, and while it doesn't answer, nobody can create a document, or open one that device hasn't had open in the last hour, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, EC2, EC4 and EC5 (assumed). |

Why: only the access service can say what a newcomer may do, so while it doesn't answer, a first open or a new document has to wait, and the signed row promised both for the first 5 minutes. People who had the document open within the last hour come back on a signed role, checked against the reports since. The cost: new opens fail while the service is down.

## Amendment 01/01/27, second

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**NFR5.** It now reads, in place of the first amendment's row:

| ID | Requirement |
| --- | --- |
| NFR5 | **Access.** We send a person no text, and save no edit of theirs, later than 10 seconds after the access service says they may not have it or make it, nor while it hasn't confirmed for 5 minutes that its reports are complete, when edits wait as if offline and no document can be deleted or brought back, and while it doesn't answer, no document can be created, nor opened, deleted or brought back from a device that hasn't had it open in the last hour, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, NFR4, EC2, EC4 and EC5 (assumed). |

Why: only the access service knows who owns a document, and a record of owners kept by us could let a former owner delete one. So deleting and bringing back need its answer, or a role it vouched for within the hour, which NFR4 didn't say. The cost: during a silence, an owner who hasn't had the document open in the last hour has to wait to delete it.
