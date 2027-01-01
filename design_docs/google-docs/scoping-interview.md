# Scoping interview: Google Docs

Scoping record: design_docs/google-docs/scoping-record.md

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

## Round 2 of 3: Scale, failure and correctness

> I read the FR rows. Nothing I decided is missing, but 2.9 and 2.15 to 2.17 change four of them. New texts are at the end.

### 2.1
Question: Scale, one row: which numbers are requirements, and what growth must hold?
Default: 25 million open sessions, 20 million open documents, 5 million batches of edits a second at peak, 108 billion a day, 50,000 opens a second, 50 billion documents, 1 million characters each.
Asked: 01/01/27
Answer: "Take. Batches per day is a consequence, not a requirement. Growth: four times everything by adding machines, without stopping. The 100 places per document don't grow." (01/01/27)

### 2.2
Question: Speed.
Default: own keystroke never waits for the network; 99% of edits are on their way to the other live editors within 200 ms of reaching us; 99% of opens answered within 1 second, whatever the document's age. From an edit's arrival to "Saved": also 200 ms?
Asked: 01/01/27
Answer: "Take, and yes: arrival to "Saved" is the same 200 ms, because of 2.13. Add: 99% of past versions open within 3 seconds (guess)." (01/01/27)

### 2.3
Question: Losing a machine or a zone.
Default: no edit that showed "Saved" is lost or applied twice; shared editing is back within 10 seconds for a machine, 30 for a zone; typing goes on meanwhile. Is opening allowed to fail in those seconds?
Asked: 01/01/27
Answer: "Take, with a limit. Losing a zone drops a third of sessions: 8.3M in 30 s is 278k reconnects a second. So 10 and 30 seconds cover documents edited in the last minute; if those hold 30% of sessions (guess), that's 83k/s. The rest get 5 minutes. The app knows which kind it has open. Opens may wait that long too, without an error page." (01/01/27)

### 2.4
Question: One order: a requirement as in job-scheduler's NFR3, or the design's way of meeting 2.3?
Default: one machine at a time orders a document's edits, and one that was replaced while paused or cut off saves nothing and confirms nothing.
Asked: 01/01/27
Answer: "The design's way. The requirement is what people can see: no two orders, nothing lost or applied twice, also when a paused machine wakes up. "One machine at a time" in a row would settle OT versus CRDT before the design argues it." (01/01/27)

### 2.5
Question: Copies that differ.
Default: a copy that differs from the server's is found within a minute and replaced by the server's text, the person's unsaved edits kept. What if they no longer fit, and who is told?
Asked: 01/01/27
Answer: "Take the minute and the replacement. But unsaved edits from a wrong copy are never merged, because their positions can't be trusted: they go to "Not saved". On reconnect, the copy is checked before its offline edits merge. The person gets a notice linking to history, since edits saved from the wrong copy in that minute may sit in the wrong place. On-call is alerted on every case, by document ID, without text." (01/01/27)

### 2.6
Question: Many return at once: 8 million sessions reconnect within a minute, each with unsaved edits.
Default: nothing is lost, live editing for the others stays within 2.2, everyone is back within 5 minutes.
Asked: 01/01/27
Answer: "Take. 8.3M over 5 minutes is 28k/s, recently edited documents first." (01/01/27)

### 2.7
Question: One long offline stretch: two days of one person against two days of 20 others.
Default: merged within 5 seconds of reconnecting, the others notice nothing.
Asked: 01/01/27
Answer: "Take, counted from when the stretch has reached us. At 4 hours of typing a day each (guess), 20 people leave 20 × 2 × 14,400 s × 2 = 1.15M batches, 173 MB. Reading those one by one won't make 5 seconds, so the design must squash as it goes. A stretch near 30 days may take a minute." (01/01/27)

### 2.8
Question: The crowd on one document.
Default: 100,000 readers, text at most 10 seconds old, editors unaffected. How many more should hold?
Asked: 01/01/27
Answer: "Take. None beyond 100,000 on one document. Past that, readers may get older text, but editors still feel nothing. All crowds together fit in the 25M sessions." (01/01/27)

### 2.9
Question: History size: 486 TB for 30 days of every edit, and about 6 TB a day afterwards if each of 300 million editing sessions left a whole text, only 2.7 times less than keeping every edit. Is thinning worth a requirement, or is everything kept?
Asked: 01/01/27
Answer: "You're right, and I change my mind: **keep everything, drop thinning**." (01/01/27)

> - Keeping all: 16.2 TB × 365 = 5.9 PB a year, 17.7 PB in three copies. At $10 per TB-month (guess), each year of history adds $177k a month, for 300M daily users.
> - Thinning to 20 KB texts: 2.2 PB a year before copies. It saves 3.7 PB, and needs a job that irreversibly deletes from millions of documents a day.
>
> That job is the most dangerous code in the system, and I won't buy it for that saving. The cost is a bill that grows forever. Packing old edits smaller is the design's choice.

### 2.10
Question: History that can be trusted: a row of its own?
Default: no edit is trimmed until the versions that replace it were checked against it; a version, once shown, always shows the same text.
Asked: 01/01/27
Answer: "Still needed: edits will move from fast to cheap storage, and new code will replay old edits. It gets its own row with 2.9." (01/01/27)

### 2.11
Question: Access: how long may we go on with the access service's last answer when it doesn't answer?
Default: a caller without access gets no text, old or new, from any path.
Asked: 01/01/27
Answer: "Take. We go on with the last answer for up to 5 minutes. After that no text goes out and no edit is taken, and people type on as if offline. An open without an answer that fresh is refused. The cost: someone removed during such an outage may keep access for 5 minutes." (01/01/27)

### 2.12
Question: Deleting: can the owner undo it?
Default: gone at once for everyone, erased within 30 days from everything, backups included.
Asked: 01/01/27
Answer: "Take. Yes, the owner can undo it for 14 days, which leaves 16 to clear backups." (01/01/27)

### 2.13
Question: An edit can't be saved, but the document's home is up.
Options: editors keep seeing each other's edits unsaved, which can vanish from others' screens if the home dies; nothing leaves for others until it's saved, so a slow store makes everyone slow; live but marked.
Asked: 01/01/27
Answer: "(b). In (a), others build on edits that may vanish, so their copies rest on an order that never existed. The cost: a slow store slows everyone's view of each other, though never their own typing." (01/01/27)

### 2.14
Question: An old app meets a new server after a change to the edit format.
Options: the app must reload before typing, its unsaved edits converted; the server speaks both for 30 days, two formats to test; refused, and the edits go to "Not saved".
Asked: 01/01/27
Answer: "(b): phones can't be reloaded at will. Edits are converted on arrival, so there's one format inside. Older apps can read but not type until updated, and their unsaved edits convert then. The cost: every format change is tested in both directions, and an old app must carry styles it can't show, or 2.5 will call its copy wrong." (01/01/27)

### 2.15
Question: The device's storage is wiped or full while edits are unsaved.
Options: warn and accept the loss, named in FR2; stop typing when edits can't be kept on the device.
Asked: 01/01/27
Answer: "(b), softened. If the device can't keep edits, typing goes on online under a warning, and stops when offline or when saving falls 10 seconds behind. Wiped storage is a loss nobody can prevent, so FR2 names it." (01/01/27)

### 2.16
Question: Clash: FR1's "every character typed is there once" against FR2's refused edits, FR4's 30 days and FR5's restore.
Default: FR1 says "every character saved".
Asked: 01/01/27
Answer: "Take." (01/01/27)

### 2.17
Question: FR4's two limits, opened within 30 days and last synced within 30 days: one?
Default: "any document that device synced in the last 30 days", and the same 30 days to return.
Asked: 01/01/27
Answer: "Take." (01/01/27)

### 2.18
Question: After a merged offline stretch, does undo on that device still step back edit by edit, or reverse the whole stretch?
Asked: 01/01/27
Answer: "Edit by edit, while the app stays open. Each undo is a new edit. Once it's closed, only history helps." (01/01/27)

> **Edge cases for round 3:** 2.5, 2.6, 2.7 with the deleted paragraph, 2.8, and access removed with unsaved edits. 2.14 fits as an LLD row.
>
> **Least sure:** the typing rate, 10% of sessions at 2 batches a second. At three times that, history is 17.7 PB a year before copies, and 2.9 flips: apps would send once a second, or thinning returns.
>
> | ID | Requirement |
> | --- | --- |
> | NFR1 | **Scale.** All rows hold with 25 million open sessions, 20 million open documents, 5 million batches of edits and 50,000 opens a second, and 50 billion documents of up to 1 million characters, and at four times that by adding machines without stopping (assumed). |
> | NFR2 | **Speed.** Measured at the server, 99% of edits are saved, confirmed and on their way to the other editors within 200 ms, 99% of opens are answered within 1 second and 99% of past versions within 3, whatever the document's age (assumed). |
> | NFR3 | **Surviving a failure.** Losing or pausing any machine or zone never loses an edit that showed "Saved", applies any edit twice or leaves two orders, and 99% of documents edited in the last minute can be opened and edited together again within 10 seconds, or 30 for a zone, and all others within 5 minutes, as an exception to FR3 and NFR2 (assumed). |
> | NFR4 | **History.** Every saved edit is kept as long as its document, leaves one store only after its copy in the next was checked, and a version once shown always shows the same text and authors. |
> | NFR5 | **Access.** Nobody gets text or has an edit taken later than 10 seconds after the access service says they may not, or 5 minutes after its last answer if it is silent, and a deleted document is closed to all at once, can be brought back by its owner for 14 days, and is erased everywhere, backups included, within 30 (assumed). |
>
> Changed FR rows:
>
> | ID | Requirement |
> | --- | --- |
> | FR1 | As now, but ending "with every character saved and not deleted there once". |
> | FR2 | A person sees "Saved" only when every edit they made so far is stored safely; until then edits stay on the device, lost only if its storage is, and a refused one is taken off the page and kept for copying, with the reason. |
> | FR4 | A person can edit offline any document that device synced in the last 30 days, and on return within those 30 days the edits merge without a question, as one change, with the text from just before kept in history. |
> | FR5 | An editor can see the text at any minute since the document was created, and named versions, with who changed what, and restore any as a new edit, until the owner deletes the document and its history. |

## Round 3 of 3: Trade-offs and walk-back

> I read the doc whole. It says what I decided, with the corrections in 3.9. Paste those and I expect to sign, after reading the pasted text.

### 3.1
Question: With every edit kept (2.9), nothing is trimmed, so the log no longer forces FR4's 30 days. Is the limit still needed?
Options: keep it, for LLD5's old formats and for the size of a merge; longer, say a year, and old formats with it; no limit, with a slower merge past 30 days.
Asked: 01/01/27
Answer: "(a). The log no longer forces the limit, but a limit still bounds how long we support old formats and how big a merge gets. The cost: someone back on day 31 copies their edits over by hand." (01/01/27)

### 3.2
Question: NFR5 says nobody gets text after they lose access, but an offline device keeps its copy until it reconnects (1.9), and the last words typed stay copyable.
Default: NFR5 covers what we send; EC on removal names the copy on the device.
Asked: 01/01/27
Answer: "Take. EC3 names the copy on the device." (01/01/27)

### 3.3
Question: The access service is silent for more than 5 minutes: NFR5 stops opens and edits, against FR3 and NFR2.
Default: NFR5 names both as its exceptions.
Asked: 01/01/27
Answer: "Take, but the exceptions are FR1, FR3, FR5 and NFR2: live edits and history stop too." (01/01/27)

### 3.4
Question: The document is full: an edit, or a whole offline stretch, would pass 1 million characters.
Options: refuse the whole stretch, two days of work in a panel; take it over the cap once, and refuse growth afterwards; cut it at the cap, half a merge.
Asked: 01/01/27
Answer: "(b), as one rule for every edit, online or offline: if the document is under 1 million characters when the edit arrives, the edit is taken whole. Once the document is full, only edits that don't lengthen it are taken. An edit adds at most 1 million, so a text stays under 2 million, and the design must cope with that. The cost: a second long stretch arriving at a full document goes to "Not saved"." (01/01/27)

### 3.5
Question: Where does an offline stretch appear in FR5's minutes, and who sees that it was typed earlier?
Default: at the minute it was merged, marked as typed offline between two times.
Asked: 01/01/27
Answer: "Take." (01/01/27)

### 3.6
Question: "99% of documents" in NFR3: what of the last 1%, and is the promise per failure?
Default: per failure; the rest within 5 minutes, and nothing saved is ever lost for any.
Asked: 01/01/27
Answer: "Take." (01/01/27)

### 3.7
Question: Growing fourfold moves documents to new machines. What may people notice?
Default: at most a 10-second pause in others' edits for each moved document.
Asked: 01/01/27
Answer: "Too loose. In a planned move the new machine can load the document before the old one lets go, and every release causes such moves. At most 2 seconds (guess)." (01/01/27)

### 3.8
Question: Edge cases, five places: which make the cut?
Default: two people change the same text at once (1.2, 1.13, 1.15); a copy that differs (2.5); access removed with unsaved edits (1.9); many return at once, with one long stretch named in it (2.6, 2.7); the crowd (2.8). Left out: an old app (LLD5), a slow store, a full device, the size cap, a restore while others type.
Asked: 01/01/27
Answer: "Your five, with (4) as the mass return only. The long stretch is a speed, so it goes in NFR2. None of the left-out ones deserves a place more:" (01/01/27)

> - 2.13's rule goes in FR2.
> - The size cap goes in LLD4.
> - A restore is covered by EC1.

### 3.9
Question: Every row: keep, reword or cut, with a shorter wording for anything longer than a breath.
Asked: 01/01/27
Answer: "Keep LLD1, LLD2, LLD3 and LLD5. Reword the rest. Three corrections beyond yours:" (01/01/27)

> - "Closed at once" for a deleted document clashed with readers' 10-second-old text, so it's now within 10 seconds.
> - Deletion moves from NFR5 to NFR4.
> - "Leaves one store only after its copy was checked" is a mechanism, so I cut it. The RFC must still show it.
>
> Add "creating a document offline" to the out-of-scope list.
>
> | ID | Requirement |
> | --- | --- |
> | FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own while the app stays open; all copies end the same, with every character saved and not deleted there once. |
> | FR2 | A person sees "Saved" only when every edit they made so far is stored safely, and others see an edit only once it is; until then it stays on the device, lost only if the device's storage is, and a refused one is taken off the page and kept for copying, with the reason. |
> | FR3 | A person can create a document, or open one and get the latest text with every edit saved before, then live edits without a gap if they are an editor holding one of its 100 places, or else text at most 10 seconds old. |
> | FR4 | A person can edit offline any document that device synced in the last 30 days, and on return within those 30 days the edits merge without a question or a need for one of the 100 places, as one change dated when it merged and marked with when it was typed, with the text from just before kept in history. |
> | FR5 | An editor can see the text at any minute since the document was created, and named versions, with who changed what, and restore any as a new edit, until the owner deletes the document. |
>
> | ID | Requirement |
> | --- | --- |
> | NFR1 | **Scale.** All rows hold with 25 million open sessions, 20 million open documents, 5 million batches of edits and 50,000 opens a second, and 50 billion documents, and at four times that by adding machines without stopping, though a document's 100 places stay 100 (assumed). |
> | NFR2 | **Speed.** Measured at the server, 99% of edits are saved, confirmed and on their way to the other editors within 200 ms, and 99% of opens are answered within 1 second, of past versions within 3, and of offline stretches merged within 5, or a minute if over two days long, whatever the document's age (assumed). |
> | NFR3 | **Surviving a failure.** Losing or pausing any machine or zone loses no saved edit, applies none twice and leaves one order; after each failure, 99% of documents edited in the last minute can be opened and edited together within 10 seconds, or 30 for a zone, and the rest within 5 minutes, and a planned move pauses a document for at most 2 seconds, as an exception to FR1, FR3, NFR2 and EC5 (assumed). |
> | NFR4 | **Keeping and erasing.** Every saved edit is kept as long as its document, and a version once shown always shows the same text and authors; a deleted document is closed to everyone within 10 seconds, can be brought back by its owner for 14 days, and is erased everywhere, backups included, within 30 (assumed). |
> | NFR5 | **Access.** We send no text to a person, and take no edit from them, later than 10 seconds after the access service says they may not have it or make it, or 5 minutes after its last answer if it is silent, as an exception to FR1, FR3, FR5 and NFR2 (assumed). |
>
> | ID | Edge case |
> | --- | --- |
> | EC1 | People change the same text at once, live, after being offline or by a restore: what each types in one go at one spot stays whole, one after the other, text typed inside a range someone else deletes stays where that was, and for each style property the last change to reach the server wins. |
> | EC2 | A copy differs from the server's: it is found within a minute of being connected, and before any offline edits merge, and is replaced by the server's text, while its unsaved edits are kept for copying, not merged, and the person is told, as an exception to FR1 and FR4 (assumed). |
> | EC3 | Someone loses access, or may only view, with edits unsaved: those edits are refused and kept for copying, and the rest of the document leaves the device when it next connects, unless they may still view it, as an exception to FR4. |
> | EC4 | A third of all sessions reconnect within a minute, each with unsaved edits: none is lost, people who stayed connected notice nothing, and everyone is back within 5 minutes, recently edited documents first, as an exception to FR3 and NFR2 (assumed). |
> | EC5 | 100,000 people open one document: its 100 live editors notice nothing, everyone else gets text at most 10 seconds old, a waiting editor gets a place when one frees, and beyond 100,000 the text may be older, as an exception to FR3 (assumed). |
>
> | ID | Preference |
> | --- | --- |
> | LLD4 | A document holds text, character and paragraph styles and lists, an image is a reference that takes one character's place, and a document that has reached 1 million characters takes only edits that don't lengthen it. |

### 3.10
Question: The deciding trade-offs, stated back in the staff engineer's words.
Asked: 01/01/27
Answer: "" (01/01/27)

> 1. Nothing reaches others before it's saved: a slow store slows everyone, but nobody builds on an edit that vanishes.
> 2. Every edit is kept: a growing bill instead of a job that deletes history.
> 3. An offline stretch merges as one change: fast, but its keystroke detail is gone.
> 4. Typed words always survive: stray fragments instead of lost work.
> 5. Viewers read text up to 10 seconds old: a crowd can't touch the editors, but a lone viewer sees typing late.

### 3.11
Question: Is there anything else, that nobody asked?
Asked: 01/01/27
Answer: "One thing. A bad release is likelier to damage documents than a lost zone, and it damages them in every zone at once. I add no row, but the RFC must say how EC2's alert stops a rollout, and how a damaged document is rebuilt from its kept edits." (01/01/27)

## Sweep

### C9 to C16
Question: Eight clashes from the reader test and the sweep: the size cap against undo, restore and offline merges; a silent access service; whose last answer counts; a lost zone against a mass return; deleted documents; how fresh a reader's open is; what a place is; what counts as unsaved. And nine wordings to confirm.
Asked: 01/01/27
Answer: in the staff engineer's words, below. (01/01/27)

> **C9** (b), with a ceiling. Undo and restore are always taken. But A can delete half, B fill it again, and A undo, and that could repeat without end. So nothing takes a text past 2 million characters, and my "stays under 2 million" from 3.4 becomes a rule. "Lengthen" is the net result of the whole edit, and the edit that crosses the cap is taken whole. The cost: an undo that would pass 2 million is refused.
>
> **C10** Held on the device, as if offline. The list also needs FR4, NFR3, EC4 and EC5.
>
> **C11** The service as a whole: one sign of life, not 83,000 checks a second. A bare "I'm up" isn't enough, though. It must confirm that its reports are complete, or a lost report would go unnoticed, so LLD2 now says so. The cost: we trust that confirmation.
>
> **C12** EC4 is the network outage, with our machines up. NFR3 governs a lost zone.
>
> **C13** Take. We promise erasure only from what we store. A device drops its copy when it next connects. If the owner brings the document back, refused edits don't merge; they're copied in by hand.
>
> **C14** The second: possibly 10 seconds old from the start, so readers can be served from a cache. The cost: "I just fixed it, open it" may show a viewer the old text for a few seconds.
>
> **C15** Take, with one change: a place is kept for a minute after a lost connection (guess), or one Wi-Fi blink in a full document costs you your place. The offline way round is accepted.
>
> **C16** Take. What the server has saved stays saved. The app learns which of its own edits those are, without getting any text.
>
> **Wordings:** all nine confirmed.
> - LLD5 is an exception to FR4 too.
> - A restore removes everything the server had saved before it, so EC1 now says so.
>
> **Left to the design:** no objection to any. One limit: a wrong device clock may spoil the "typed when" mark, but never the order of edits.
>
> | ID | Requirement |
> | --- | --- |
> | FR3 | A person can create a document, or open one: an editor who gets one of its 100 places, one for each open tab or app and kept for a minute after a lost connection, gets the latest text with every edit saved before and then live edits without a gap, and everyone else gets text at most 10 seconds old, from the first screen on (assumed). |
> | FR5 | An editor, but not a viewer, can see the text at any minute since the document was created, and named versions, with who changed each piece of it, and restore any as a new edit, until the owner deletes the document, and again if the owner brings it back. |
>
> | ID | Requirement |
> | --- | --- |
> | NFR3 | **Surviving a failure.** Losing or pausing any machine or zone loses no saved edit, applies none twice and leaves one order; after each failure, 99% of documents edited in the last minute can be opened and edited together within 10 seconds, or 30 for a zone, and all others, those only being read included, within 5 minutes, and a planned move pauses a document for at most 2 seconds, as an exception to FR1, FR3, FR5, NFR2 and EC5 (assumed). |
> | NFR4 | **Keeping and erasing.** Every saved edit is kept as long as its document, and a version once shown always shows the same text and authors, through every change of format; a deleted document is closed to everyone within 10 seconds, can be brought back by its owner for 14 days, and is erased everywhere we store it, backups included, within 30 (assumed). |
> | NFR5 | **Access.** We send no text to a person, and save no edit of theirs, later than 10 seconds after the access service reports that they may not have it or make it, or while the service hasn't confirmed for 5 minutes that its reports are complete, when edits wait on the device as if offline, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, EC4 and EC5 (assumed). |
>
> | ID | Edge case |
> | --- | --- |
> | EC1 | People change the same text at once, live, after being offline or by a restore: what each types in one go at one spot stays whole, one after the other, text typed inside a range someone else deletes stays where that was, a restore removes only what was saved before it, and for each style property the last change to reach the server wins, even one made earlier offline. |
> | EC2 | A copy differs from the server's: it is found within a minute at any time while connected, and on return before any offline edits merge, and is replaced by the server's text, while its unsaved edits are kept for copying, not merged, and the person is told, as an exception to FR1 and FR4 (assumed). |
> | EC3 | Someone loses access, or may only view, or the document is deleted, with edits unsaved: edits the server hasn't saved are refused and kept for copying, those it has saved stay, the app learns which is which when it next connects, and the rest of the document then leaves the device, unless they may still view it, as an exception to FR4. |
> | EC4 | The network between us and a third of all sessions fails and returns while our machines stay up, and they reconnect within a minute, each with unsaved edits: none is lost, people who stayed connected notice nothing, and everyone is back within 5 minutes, recently edited documents first, as an exception to FR3 and NFR2 (assumed). |
>
> | ID | Preference |
> | --- | --- |
> | LLD2 | Sign-in and an access service that says who may view or edit a document already exist, and the access service reports every change within 5 seconds and keeps confirming that its reports are complete (assumed). |
> | LLD4 | A document holds text, character and paragraph styles and lists, an image is a reference that takes one character's place, and once an edit, taken whole, has brought a document to 1 million characters, it takes only edits that leave it no longer, and undos and restores, and nothing takes it past 2 million, as an exception to FR1, FR4 and FR5 (assumed). |
> | LLD5 | After the edit format changes, edits from apps still on the old one are converted on arrival for 30 days, and an older app can read but not type until it is updated, as an exception to FR1 and FR4. |
>
> **Signing.** I read the doc once more. With these rows pasted unchanged, I'd sign it, as the persona on the user's delegation; the user has not read it. What I'd still doubt:
> - the typing rate, which sets the size of history
> - 30 seconds after losing a zone, which rests on recently edited documents holding only 30% of sessions
> - whether people accept text up to 10 seconds old for the only viewer of a small document

### Final check, C17 to C24
Question: Eight findings of the first final check: owners and deleting, the running minute, edits that never merge, undo against others, what a restore removes, what a viewer's app may hold, places in a mass return, missing exceptions. And nine wordings to confirm.
Asked: 01/01/27
Answer: in the staff engineer's words, below. (01/01/27)

> **C17** Take. Deleting and bringing back both come to us. After 5 minutes of silence we accept neither, since ownership is an old answer by then; a delete already accepted still closes within 10 seconds.
>
> **C18** Take. A named version is the exact moment it was named.
>
> **C19** Take both. "Later unsaved ones" means those made in the same open copy, not on the person's other devices.
>
> **C20** Take. Undoing my typing still removes my characters if someone made them bold, because nobody else changed that they exist. Undoing my bold leaves your later style alone. If we both deleted a sentence and the one whose deletion took effect undoes it, the sentence returns for both.
>
> **C21** I change my mind: limit it to what the restorer's copy showed. Then one rule covers every deletion, restores included, and nobody's words vanish unseen. The cost: words saved in the moment before a restore may stay behind as fragments. With nobody typing, the result is still exactly the old version.
>
> **C22** Take. Viewers are sent only the text FR3 gives them: no edit stream, no deleted text. EC3 stays.
>
> **C23** Neither: keep every place for 5 minutes after any lost connection. It's one rule, and the server needn't guess whether an outage was ours. Closing the tab frees the place at once. Two costs: a dead laptop can block a place in a full document for 5 minutes, and an outage longer than that can still lose you yours.
>
> **C24** Take.
>
> **Wordings:** all confirmed but one.
> - **LLD5: corrected.** Locking every phone on the day of a format change is what I meant to avoid, and my row said it badly. An old app goes on typing for 30 days after the change, then only reads until it's updated, offline too. What it typed by then may arrive up to 30 days later under FR4, so conversion has to last 60 days. The cost: each old format is supported for twice as long.
> - On LLD4, yes, a stretch that adds one character to a full document is refused whole. It's harsh, but rare, and the work can be copied out.
>
> **Known limits:** I accept all four.
>
> **Left to the design:** no objection.
>
> | ID | Requirement |
> | --- | --- |
> | FR1 | Up to 100 people can type and style text in one document at once, seeing their own changes immediately and each other's cursors, and can undo their own while the app stays open, which reverses only what that edit itself changed and nobody else has changed since; all copies end the same, with every character saved and not deleted there once. |
> | FR2 | A person sees "Saved" only when every edit they made so far is stored safely, and others see an edit only once it is; until then it stays on the device, lost only if the device's storage is, and a refused one is taken off the page, together with the later unsaved ones made in the same open copy, and kept for copying, with the reason. |
> | FR3 | A person can create a document, or open one: an editor who gets one of its 100 places, one for each open tab or app, freed when it is closed or 5 minutes after its connection is lost, gets the latest text with every edit saved before and then live edits without a gap, and everyone else gets text at most 10 seconds old, from the first screen on (assumed). |
> | FR4 | A person can edit offline any document that device synced in the last 30 days, and on return within those 30 days the edits merge without a question or a need for one of the 100 places, as one change dated when it merged and marked with when it was typed, with the text from just before kept in history, while edits that return later are refused. |
> | FR5 | An editor can see the text as it was at the end of any past minute since the document was created, and named versions, with who changed each piece of it, and restore any as a new edit, until the owner deletes the document, and again if the owner brings it back, while a viewer is sent only FR3's text, never history or deleted text. |
>
> | ID | Requirement |
> | --- | --- |
> | NFR3 | **Surviving a failure.** Losing or pausing any machine or zone loses no saved edit, applies none twice and leaves one order; after each failure, 99% of documents edited in the last minute can be opened and edited together within 10 seconds, or 30 for a zone, and all others, those only being read included, within 5 minutes, and a planned move pauses a document for at most 2 seconds, as an exception to FR1, FR3, FR5, NFR2, EC2, EC4 and EC5 (assumed). |
>
> | ID | Edge case |
> | --- | --- |
> | EC1 | People change the same text at once, live, after being offline or by a restore: what each types in one go at one spot stays whole, one after the other, a deletion or a restore removes only what its author's copy showed, so text typed meanwhile inside the removed range stays where that was, and for each style property the last change to reach the server wins, even one made earlier offline. |
>
> | ID | Preference |
> | --- | --- |
> | LLD2 | Sign-in and an access service that says who owns a document and who may view or edit it already exist, and the access service reports every change within 5 seconds and keeps confirming that its reports are complete, while deleting a document and bringing it back are asked of us (assumed). |
> | LLD5 | After the edit format changes, an app still on the old one works as before for 30 days, and then, offline too, can read but not type until it is updated, while what it typed in those 30 days is still converted when it arrives within FR4's 30 days, as an exception to FR1, FR4 and FR5 (assumed). |
>
> **Signing.** With these rows pasted unchanged, I sign, as the persona on the user's delegation; the user has not read the doc. My three doubts stand: the typing rate, 30 seconds after a lost zone, and 10-second-old text for a lone viewer. If the last reader's findings change a row, show me that row before recording my signature on it.

### Last points and sign-off, C25 to C30
Question: Six findings of the last final check: how far a refusal reaches, deleting during a failure, what an editor turned viewer keeps, what a viewer is sent, an exception missing from NFR5, returning after day 30. Seven readings to confirm, and the signature.
Asked: 01/01/27
Answer: in the staff engineer's words, below. (01/01/27)

> I read the doc whole again before answering.
>
> **C25** Take. Unrelated edits in a second tab on that device may leave the page too. I accept that: nothing is lost, and the rule needs no guess about which edit rests on which. Refused edits stop counting towards "Saved"; the panel shows them instead.
>
> **C26** Take: 10 seconds, through any failure. A delete asked for while the document's home is down is accepted, so it must not need that home. The 10 seconds run from our confirming it. If we can't store the delete, we don't confirm it, and the owner sees that it failed.
>
> **C27** Take.
>
> **C28** Take.
>
> **C29** Take.
>
> **C30** Both confirmed, and the app stops typing at day 30, after warning beforehand. How early it warns is the design's choice. What counts is when the device first reaches us again, so a silent access service at that moment doesn't make it late.
>
> **Confirmations**
> - Undo of a shared deletion: confirmed.
> - Every edit kept as saved: confirmed.
> - "Just before" as its own version: confirmed.
> - Authors: each piece keeps its first author. The restore or undo is listed as a change by whoever made it.
> - LLD4's lock lifts below 1 million: confirmed.
> - "From the first screen on" is for readers only: confirmed.
> - Short lost connection: confirmed, up to the 5 minutes a place is kept. Longer than that is an offline stretch.
>
> **Left to the design:** no objection.
>
> | ID | Requirement |
> | --- | --- |
> | FR2 | A person sees "Saved" only when every edit they made so far, refused ones aside, is stored safely, and others see an edit only once it is; until then it stays on the device, lost only if the device's storage is, and a refused one is taken off the page, together with every later unsaved one on that device to the same document, and kept for copying, with the reason. |
> | FR4 | A person can edit offline any document that device synced in the last 30 days, after which the app, having warned them, stops taking edits, and on return within those 30 days the edits merge without a question or a need for one of the 100 places, as one change dated when it merged and marked with when it was typed, with the text from just before kept in history, while edits that return later are refused. |
> | FR5 | An editor can see the text as it was at the end of any past minute since the document was created, and named versions, with who changed each piece of it, and restore any as a new edit, until the owner deletes the document, and again if the owner brings it back, while a viewer is sent only FR3's text, never history. |
>
> | ID | Requirement |
> | --- | --- |
> | NFR4 | **Keeping and erasing.** Every saved edit is kept as long as its document, and a version once shown always shows the same text and authors, through every change of format; a document can be deleted even while it can't be edited, and is then closed to everyone within 10 seconds of our confirming it, through any failure, can be brought back by its owner for 14 days, and is erased everywhere we store it, backups included, within 30 (assumed). |
> | NFR5 | **Access.** We send no text to a person, and save no edit of theirs, later than 10 seconds after the access service reports that they may not have it or make it, or while the service hasn't confirmed for 5 minutes that its reports are complete, when edits wait on the device as if offline, as an exception to FR1, FR3, FR4, FR5, NFR2, NFR3, EC2, EC4 and EC5 (assumed). |
>
> | ID | Edge case |
> | --- | --- |
> | EC3 | Someone loses access, or may only view, or the document is deleted, with edits unsaved: edits the server hasn't saved are refused and kept for copying, those it has saved stay, the app learns which is which when it next connects, and the rest of the document then leaves the device, except that someone who may still view it keeps the current text, without history, as an exception to FR4. |
>
> **Assumptions that matter most if wrong**
> 1. **10% of open sessions typing, 2 batches a second each.** At three times that, the store must take 15 million batches a second, history costs 53 PB a year in three copies, and keeping every edit has to be reopened.
> 2. **Documents edited in the last minute hold about 30% of sessions.** If it's nearer all of them, losing a zone means 278,000 reconnects a second instead of 83,000, and NFR3's 30 seconds fails.
> 3. **People accept 10-second-old text for a lone viewer.** If not, viewers need live text, and the separation that protects editors from a crowd has to be designed again.
>
> **Signed**, as the staff engineer on the user's delegation, for the doc with these six rows pasted unchanged. The user has not read it.
