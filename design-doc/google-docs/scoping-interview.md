# Scoping interview: Google Docs

Scoping record: design-doc/google-docs/scoping.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 01/01/27. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. Numbers in brackets are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 01/01/27
Answer: "Build the editing core of Google Docs: up to 100 people type in one rich-text document at once, see their own keystrokes immediately, and always end with the same text. That holds through lost replies, server crashes and days offline. A document also opens fast however long its history is, and an editor can go back to an earlier version. So of your list I take **concurrent editing, storing and opening, offline, and version history**." (01/01/27)

> - **Kept thin:** cursors (positions must shift with the text; the fan-out is routine) and permissions (an existing service decides who may do what; we enforce it on open sessions).
> - **Out:** comments and suggestions, search, import and export, the file list and folders, the sharing screens, tables, image storage, Sheets and Slides, mail notifications, end-to-end encryption, AI writing, losing the region.
>
> Basis: whatsapp and facebook-live-comments already cover connections and fan-out. Neither has two people changing the same object. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 01/01/27
Answer: "For people writing together in a browser or phone app. Also affected:" (01/01/27)

> - view-only readers, sometimes a crowd on one link
> - someone returning from a flight with two days of edits
> - the owner who removes someone's access mid-session
> - whoever is on call when a machine holding thousands of open documents dies
>
> Most documents have one editor at a time (guess), so the design must be cheap for one and correct for 100.
>
> Basis: product knowledge; no usage split found. Confidence: high on who, low on the split.

### F3
Question: What does done look like: what would you check?
Asked: 01/01/27
Answer: "I would check:" (01/01/27)

> 1. **Convergence.** Run 100 simulated editors with random delays, drops, duplicates, reconnects and server kills. When typing stops, every copy is identical and every acknowledged edit was applied exactly once.
> 2. **"Saved" is true.** Kill any machine or zone after "Saved" shows: nothing is lost. Close the laptop before it shows: the edit is still on that device and goes up at the next open there.
> 3. **Speed.** A person's own keystroke never waits for the network. 99% of edits leave for the other editors within 200 ms of reaching the server (guess).
> 4. **Opening.** 99% of opens are answered within 1 second at the server (guess), and a document with 5 years of edits opens like a new one of the same length.
> 5. **Offline.** Up to 30 days of edits (guess) merge without a conflict dialog, and the text from just before the merge is one click away in history.
> 6. **Failure.** Shared editing is back in 10 seconds after losing a machine, 30 after a zone (guess). People keep typing meanwhile.
>
> Basis: my decisions; targets are guesses in line with earlier docs here. Confidence: high on 1 and 2, medium on the numbers.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 01/01/27
Answer: "No deadline, no imposed vendor. I impose:" (01/01/27)

> - One region, three zones.
> - Sign-in and the access service exist. The access service reports a change within 5 seconds (guess).
> - The server is always in the path: no peer-to-peer editing, and the server can read the text.
> - At most 1 million characters per document, and 100 live editors.
> - Text, paragraph and character styles, and lists. An image is an opaque one-character reference.
>
> I don't impose the merge algorithm. Operational transformation (OT: the server orders edits and shifts positions) versus CRDT (every character has a permanent ID) is the decision an interviewer most wants defended. I lean to OT with one server ordering each document, because we have a server anyway and it keeps per-character metadata out of the stored text.
>
> Basis: Google's help page gives 1.02 million characters [6]; a Google page says up to 100 editors, naming Slides and "other Workspace apps" [7]. Confidence: high on limits, medium on OT.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 01/01/27
Answer: "In this order:" (01/01/27)

> - The Eg-walker paper [1], for what OT and CRDTs each cost.
> - ot.js client and server [2][3]: the whole protocol in two short files.
> - Google's three 2010 posts on Docs collaboration [5], if you can reach them; I couldn't.
> - In this repo, job-scheduler's NFR3 and its design. "One machine at a time extends a history" is the same problem; cite it, don't re-derive it.
> - *Designing Data-Intensive Applications* on multi-leader replication, from memory. Alex Xu's Google Drive chapter is file sync, a different problem.
>
> Basis: what I read this session, listed below. Confidence: high.

The dump that came with it, in the persona's words:

> **Load, all guesses with the sums**
> - 300M people a day. Third-party sites claim 1B a month; no Google source found.
> - 4 opens each is 1.2B a day, 14k/s average, 50k/s peak.
> - 30 min open a day: 300M × 30 / 1,440 = 6.25M sessions on average, 25M at peak. About 1/38 of whatsapp's 950M, so connections aren't the story.
> - 10% of open sessions typing at any second, 2 batches a second each: 2.5M × 2 = 5M batches/s at peak.
> - Daily: 5M / 4 × 86,400 = 108B batches. At 150 bytes that is 16 TB/day, 5.9 PB/year before replicas.
> - 50B documents × 20 KB = 1 PB of text. So **history outgrows the text within about two months**. Storage is a history problem.
>
> **One document is small**
> - 100 editors × 2 = 200 batches/s in, × 99 = about 20k messages/s out.
> - With 200 ms in flight, each batch is shifted past about 40 others: 8,000 transforms a second. One machine does it.
> - So one home per document, and never split a document. Scale comes from having many documents.
>
> **Why the obvious versions fail**
> - *Save the whole document, last write wins:* one person's paragraph vanishes.
> - *Lock a paragraph:* locks outlive dead laptops, and people do edit the same sentence.
> - *Send "insert at position 120" and apply as received:* A inserts at 10 while B deletes at 50. Both apply their own first, B's position is now off by one, and the copies differ forever with no error.
> - *Keep every edit and replay on open:* one real trace of writing a paper has 259,778 edits for 104,852 final characters [4], 2.5 edits per surviving character. One 150-byte entry per edit gives 39 MB to read for 105 KB of text.
>
> **Fatal**
> - Two machines both believing they order the same document. Two histories, both acknowledged, and no honest merge.
> - "Saved" before it is durable.
> - A resend after a lost reply applied twice. The edit's ID must be stored with the edit, survive a change of home, and survive log trimming.
> - Silent divergence: a transform bug, or an old client against a new server. Compare a checksum at a known revision; on mismatch reload, keeping unsent edits.
> - Snapshotting wrongly, then trimming the log behind it. Verify before deleting.
>
> **Only annoying**
> - Cursor lag, or a lost cursor message.
> - Two people typing at one spot: either order will do, if all copies agree and words don't interleave letter by letter.
> - A 10-second pause in others' edits during failover.
>
> **Offline is where OT gets hurt.** The paper reports one asynchronous trace taking 1 hour to merge with OT and 24 ms with theirs, because OT compares every edit on one side with every edit on the other [1]. My way out: squash the offline person's edits into one change, squash what they missed into one change, and transform once. The cost is keystroke-level detail in that stretch. This is my reasoning, not something I read, so the design must prove it. It also needs the missed edits to still exist, or a snapshot at the revision they left from: **that ties log trimming to the 30-day offline promise**. Past 30 days, offer the edits as a separate copy.
>
> **One batch in flight per client,** the rest composed in a buffer, as ot.js does. It makes the server simple and caps the send rate by itself.
>
> **Failover**
> - 25M sessions over 20M open documents (guess). A zone is a third: 6.7M. Reloading all in 30 s is 222k/s.
> - Reload only those being typed in: about 2.5M / 3 = 830k, or 28k/s. Idle ones wait for their next edit.
>
> **History**
> - Restore is a new edit on top, never a rewind, because others are still typing.
> - Fine-grained for 30 days, then thinned to about one version per editing session; named versions stay (guess).
> - Only editors see history, since it holds deleted text. Deleting a document must delete its history too.
>
> **Undo** reverses my last edit, not yours. One clause in the editing requirement.
>
> **Edge cases I smell**
> - A reply is lost, the home dies, and the client resends to the new home.
> - A person offline for two days edited a paragraph someone deleted. Keep their words at the spot where it was.
> - Access removed while someone has unsent edits. Refuse them, keep them on the device, offer a copy.
> - A link goes viral: 100,000 open one document. Readers past the live limit get a read-only page up to 10 seconds old, and editors feel nothing.
> - Someone pastes 1M characters, or two edits together pass the cap.
> - The same person in two tabs: two clients, not one.
>
> **Keep side features off the edit path.** Google said its September 2011 Docs outage came from a change to real-time collaboration in the document *list*, which exposed a memory bug in the machines that look up who needs each update [8].
>
> **Deep dives I'd pick:** (1) the edit protocol: ordering, transform, resend, offline merge; (2) log, snapshots and history: fast open, safe trimming, moving a document's home.
>
> **Most dangerous guesses:** 5M batches/s, 30 days offline, and how few documents have several editors.

## Round 1 of 3: Problem and core behavior

> No objection to what you collapsed.

### 1.1
Question: The boundary: is everything on your out list out for good, and are creating and deleting a document in?
Default: all out, plus live cursors as a requirement row (a clause in typing together at most) and copying a document; creating is a trivial clause, deleting is in because it must take the history with it.
Asked: 01/01/27
Answer: "Take. Deleting: nobody can open it from that moment, and the text and history are erased within 30 days (guess)." (01/01/27)

### 1.2
Question: Typing together: "the same text" is met by copies that all lose a paragraph. Which merges are right, as rules a test can check?
Default: every character typed and not deleted by someone is there once; text typed at one spot by two people stays whole, one after the other; text typed inside a range someone else deletes at the same time stays; two styles on the same characters, the one that reached the server last wins.
Asked: 01/01/27
Answer: "Take, with two changes." (01/01/27)

> - "Stays whole" covers a run typed forward without moving the cursor. If you jump back into your own word, I promise only that all copies agree.
> - Add: a deletion removes only characters the deleter's copy showed, and two people deleting the same text delete it once.

### 1.3
Question: "Saved": what does it promise, and what does the person see before it, and when the server refuses an edit?
Default: Saved means every edit made so far survives the loss of any one zone; until then it says Saving, or Offline with the edits kept on the device.
Asked: 01/01/27
Answer: "Take. A refused edit leaves the page, along with that person's unsaved ones after it. They go to a "Not saved" panel on the device, kept 30 days, with the reason and a Copy button. The page never shows text the server doesn't have as if it were safe. Reasons: access gone, document deleted, size cap, offline too long. Deletions are never refused for size." (01/01/27)

### 1.4
Question: Undo.
Default: reverses this person's own last edits, also when others have changed the text since, within the open session only, and is itself an edit that others see.
Asked: 01/01/27
Answer: "Take, plus redo. Undo reverses only what that edit really changed: if we both delete a sentence, only the deletion that took effect can bring it back. Otherwise two undos give two copies." (01/01/27)

### 1.5
Question: Opening: what does the person get?
Default: the latest text with every edit saved before the open, then live edits with no gap; typing works as soon as the text shows.
Asked: 01/01/27
Answer: "Take. The device's own unsaved edits show too." (01/01/27)

### 1.6
Question: Offline: which documents, which actions, for how long?
Default: documents already open on that device, or opened there in the last 30 days, edits only; no creating or sharing. On return the edits merge without a question, and history shows the text from just before and who did the merge.
Asked: 01/01/27
Answer: "Take, with the 30 days counted from the device's last sync. Past that, nothing merges; the edits go to the "Not saved" panel. Merging asks nothing but shows a notice linking to the version before. Signing out removes the copies, after a warning if edits are unsaved." (01/01/27)

### 1.7
Question: History: what is a version, who sees it, what does it show and how long does it last?
Default: editors only; the text at any minute of the last 30 days and about one version for each editing session before that, kept as long as the document; each version says who changed what; named versions are kept as named.
Asked: 01/01/27
Answer: "Take. A session ends after 30 minutes without edits, or after 24 hours (guess), or a busy document would never get a second version. In thinned versions, "who" is whoever last changed each piece since the version before." (01/01/27)

### 1.8
Question: Restoring a version while others type.
Default: a new edit that makes the text what it was, on top of the history; edits that arrive at the same moment merge with it by the rules of 1.2. What happens then to text typed in a paragraph the restore removes?
Asked: 01/01/27
Answer: "Take. The restore deletes only what the server had when it took the restore. Words saved before that go, but stay in history. Words arriving after it stay, where the paragraph was. To reverse a restore, restore the version before it." (01/01/27)

### 1.9
Question: Access: someone is removed, or turned from editor to viewer, while the document is open or while they are offline.
Default: within 10 seconds of the access service saying so they get no more of the text, and no edit is taken; edits not yet saved stay on the device and can be copied out.
Asked: 01/01/27
Answer: "Take. With the access service's own 5 seconds, that is up to 15 end to end." (01/01/27)

> - An editor turned viewer keeps reading.
> - An offline device keeps its text until it reconnects, then loses it.
> - I'm narrowing my frame's "offer a copy": only the words they typed can be copied out, not the document.
> - Edits typed before the removal but arriving after it are refused.

### 1.10
Question: The 101st editor, and the crowd on a link.
Default: the first 100 edit live; anyone after them opens it read-only, and so do viewers, with text at most 10 seconds old. Does a viewer among the first few get live text?
Asked: 01/01/27
Answer: "Take, and no: a viewer in a small document also gets text up to 10 seconds old. One reader path means no crowd can touch the editors. The cost: a viewer on a call sees typing late. A place lasts while the tab is connected. Two additions: a waiting editor gets a place when one frees, and offline edits merge without needing one." (01/01/27)

### 1.11
Question: For each function, the check that proves it.
Default: one line each, without load or outage, which are round 2.
Asked: 01/01/27
Answer: "" (01/01/27)

> - Type together: 100 scripted editors with random delays; all copies are identical and 1.2's rules hold.
> - Saved: when it shows, the server's copy holds every edit made so far.
> - Undo: A types, B edits around it, A undoes; only A's text goes.
> - Open: open during typing; no edit is missing or doubled.
> - Offline: two devices edit offline and return in either order; 1.2 holds, and the version before is in history.
> - History: compare 20 random minutes with a recorded run.
> - Restore: with nobody typing, the text equals the old version exactly; with typing, 1.8 holds.
> - Access: remove an editor mid-word; after 10 seconds, no text out and no edit in.
> - Crowd: the 101st editor can't type, and reads text at most 10 seconds old.

### 1.12
Question: Five functional rows. I would take: type together (with undo and cursors), saved, open, offline, history and restore, and put access in the edge cases. Agree?
Default: as stated.
Asked: 01/01/27
Answer: "Agree. Creating goes in the open row, deleting in history." (01/01/27)

### 1.13
Question: Someone offline edited a paragraph that was deleted meanwhile.
Options: keep their words where the paragraph was, costs stray fragments nobody asked for; drop them with the paragraph, costs typed words that said Saved on the device; keep the whole paragraph, undoes someone's deletion.
Asked: 01/01/27
Answer: "(a). A stray fragment takes seconds to delete; lost words can't be retyped from memory. The cost is sentences without context. (c) overrules a decision someone made on purpose." (01/01/27)

### 1.14
Question: How much of an offline stretch survives in history?
Options: every batch, costs merging thousands of edits against thousands; one change for the whole stretch, costs the detail of who typed what when in it, and a coarse undo; drop to one change only past a limit, two paths to build.
Asked: 01/01/27
Answer: "(b), with a correction: "who" isn't lost, since a stretch is one person's. What goes is when each part was typed. It's also one path: an online batch is just a very short stretch." (01/01/27)

### 1.15
Question: Styles that two people change at once.
Options: last to reach the server wins for each property, so bold and red both hold; last wins for the whole style, simpler and loses one person's change; both are kept and shown as a conflict, a dialog.
Asked: 01/01/27
Answer: "(a). The costs: red against blue silently loses one, and someone back from two days offline beats today's colour, because arrival decides. Styles are cheap to redo, so I accept that." (01/01/27)

> **Least sure:** 1.10. Ten-second-old text for the only viewer of a two-person document is worse than people expect. I'd run with it; if round 3 has room, live viewers within the 100 places is the first thing I'd give back.
>
> | ID | Requirement |
> | --- | --- |
> | FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own; all copies end the same, with every character typed and not deleted there once. |
> | FR2 | A person sees "Saved" only when every edit they made so far is stored safely; until then edits stay on the device, and a refused one is taken off the page and kept for copying, with the reason. |
> | FR3 | A person can create a document, or open one and get the latest text with every edit saved before, then live edits without a gap if they hold one of the 100 places, or else text at most 10 seconds old. |
> | FR4 | A person can edit offline any document opened on that device in the last 30 days, and on return within 30 days of its last sync the edits merge without a question, as one change, with the text from just before kept in history. |
> | FR5 | An editor can see the text at any minute of the last 30 days, one version per editing session before that, and named versions, with who changed what, and restore any as a new edit, until the owner deletes the document and its history. |
