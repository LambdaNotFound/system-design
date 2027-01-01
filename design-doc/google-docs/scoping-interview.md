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
