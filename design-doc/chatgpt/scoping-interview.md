# Scoping interview: ChatGPT

Scoping record: design-doc/chatgpt/scoping.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/30/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. [1] to [6] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/30/26
Answer: "A chat service: a person sends a message in a conversation, a large language model writes the reply, and the reply appears as it is written and is kept. The model and its engine are given. We build everything around them: conversations, the stream, and deciding which requests get scarce GPU time and on which machine." (12/30/26)

> Basis: my narrowing; "ChatGPT" is a hundred systems and training is a different interview. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/30/26
Answer: "People typing on a phone or in a browser, often on bad networks, free and paid. Also affected: the operators who own a fixed GPU fleet, and the safety team, whose outside checking service can cut a reply off." (12/30/26)

> Basis: product knowledge, not a source. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/30/26
Answer: "Six checks:" (12/30/26)

> - Drop the network mid-reply and come back on any device: the text so far is there, with no gap or repeat, and continues.
> - Kill a model server mid-reply: the reply finishes, and text already shown doesn't change.
> - Send the same message twice: one reply, one generation.
> - Press Stop: the GPU work ends within about a second.
> - Offer twice the load the fleet can serve: admitted people still get normal speed, the rest are told "busy" quickly, paid before free.
> - Nobody ever sees another person's text.
>
> Basis: the failures I'd be paged for. Confidence: high on the list, medium on "a second".

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/30/26
Answer: "No deadline and no vendor. Three things are fixed:" (12/30/26)

> - The model server is a given box: it takes a prompt, returns tokens, can be cancelled, and keeps a prefix cache in its own memory. Batching inside a GPU is not ours.
> - The GPU fleet is fixed for the day. "Autoscale" is not an answer to a peak.
> - One region, surviving the loss of a machine or a zone.
>
> Sign-in, billing and the safety checker are existing services.
>
> Basis: my decision, to keep two deep dives: the reply that survives failures, and admission and routing over scarce GPUs. Confidence: high.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/30/26
Answer: "Read [1] for fleet arithmetic, [2] for overload and cache-aware scheduling, and [3] for the resume-by-cursor shape. Ticketmaster in this repo already covers a waiting line with places. Don't redo it: here the wait is seconds and the answer is "yes, now" or "no, now". Most hosts were blocked, so several numbers below rest on excerpts." (12/30/26)

> Basis: sources below. Confidence: medium.

The dump that came with it, in the persona's words:

> Real scale, from an excerpt: 18 billion messages a week from 700 million users in July 2025 [4]. That is 2.57B a day, about 29,800 a second on average. Too big for one region, so I'd take a slice of roughly a fifth: 100M people a day × 5 messages = 500M a day (guess) = 5,800/s average, × 2 for peak (guess) = 12,000 messages a second.
>
> A reply is 400 tokens (guess) at 25 tokens a second (guess; [1] reports 20 to 22), so 16 seconds. 12,000 × 16 = 192,000 replies being written at once, 4.8M tokens a second. Average prompt 2,000 tokens with history (guess) = 24M input tokens a second.
>
> GPUs, using [1]'s node of 8 H800s: about 73.7k input tokens/s including cache hits, or 14.8k output tokens/s.
> - Reading prompts: 24M / 73.7k = 326 nodes.
> - Writing replies: 4.8M / 14.8k = 324 nodes.
> - About 650 nodes, 5,200 GPUs. Their model, their hardware, their mix: right to a factor of 2 or 3, no better.
>
> The number that matters: their input rate leans on a 56.3% cache hit rate. If hits were free, the real work is 73.7k × 0.437 = 32k tokens/s, so with no hits we'd need about 745 nodes for prompts instead of 326. Sending a conversation back to where its history is cached is worth about 420 nodes. It also means losing the caches in a deploy or zone loss is itself an overload. That is the trap I'd ask a candidate about.
>
> Everything else is small. 24,000 message rows a second at peak. About 2 KB a turn, so 1 TB a day, 365 TB a year before replicas. It's a big store but a dull one: keyed by conversation, read by one owner. The unfinished text of all 192,000 live replies is about 300 MB.
>
> The obvious version: the browser opens a request, the web server calls the model, pipes tokens through, and saves the reply at the end. Why it fails:
> - Reply's life is tied to one connection and one web server. A phone in a lift loses it, and so does a deploy.
> - The user retries, so we pay for the generation twice. If 2% retry (guess), that's 13 nodes for nothing.
> - Closed tab: does the GPU stop or not? Nobody decided.
> - Saving per token instead is 4.8M writes a second against 24,000.
> - Random load balancing throws the cache away.
> - Under overload the queue grows, everyone's first word is late, people hit retry, and GPUs write for people who left. That collapse doesn't recover on its own.
>
> Decisions I've already made:
> - Disconnecting is not stopping. A dropped connection lets the reply finish and be saved. Only Stop, or deleting the conversation, cancels it. Costs: some tokens nobody reads. Worth it, because the server can't tell a tunnel from a closed tab.
> - Shown text never changes. If a model server dies, another continues from the text already kept, not from scratch, because sampling would give a different answer. A node carries about 600 replies (14.8k / 25), so this is a routine event, not a disaster. A pause of a few seconds is fine.
> - So text must be kept somewhere that survives a machine before, or almost as, it's shown. That pulls against speed: batching a few times a second is the likely compromise. The design should argue it.
> - One reply at a time per conversation. A second send meanwhile is refused, not queued.
> - Refuse before the prompt is read, not after. [2] makes this point: work spent reading a prompt is wasted if there's no room to write.
> - Paid beats free for admission, but an admitted reply is never evicted to make room. Free may be refused entirely at the worst moment. I accept that and would say it out loud.
> - Per-person limits exist, counted in messages over a window. Counting slightly wrong is fine; blocking chat because the counter is down is not.
> - Cache affinity is a preference, not a rule. A hot server loses the conversation, and we pay to reread it.
>
> Speed I'd start from: 99% of admitted messages show a first word within 2 s (guess), gaps between words under 200 ms for 99% (guess), refusals within 1 s (guess). Very long prompts need their own allowance; don't let one 100k-token paste set or break the target.
>
> Availability: old conversations must open when the whole GPU fleet is down. Reading and writing fail separately. On losing a zone of three, a third of the GPUs go with it, so we don't keep full service: we shed, free first. Don't write a requirement that pretends otherwise.
>
> Fatal: one person's text reaching another; an accepted message or finished reply lost; overload collapse; Stop that lies while the GPU runs on.
>
> Annoying only: a stall of seconds, a rate-limit count off by one, a list of conversations a few seconds stale, a lost cache for one conversation, an answer cut at the length limit.
>
> I'd leave out: training and model choice; tools, web search, code running; images, voice, files; memory across conversations; long "thinking" replies that take minutes; searching history; sharing and team workspaces; custom assistants; the public API; editing an earlier message, because it turns a conversation into a tree and adds nothing to the two hard parts; a "try again" button for a finished reply, same reason; answer quality; how the safety checker decides; a second region; legal data requests.
>
> Edge cases I smell:
> - Same message sent twice, the retry arriving while the first is still running, or after it finished.
> - Stop racing the last token: the reply is either stopped or complete, once, and every device agrees.
> - Phone and laptop both open: both watch the same reply; both send at once, one wins.
> - Safety checker cuts a reply halfway: the one exception to "shown text never changes". And if the checker is down? I'd stop new replies rather than run unchecked, but I want that asked.
> - Conversation longer than the model can read: drop the oldest turns from the prompt, keep them on screen, tell the user.
> - Conversation deleted while a reply is being written: cancel, and nothing reappears.
> - The model server isn't dead, just slow. Two servers must never both write to one reply. That is the split-brain case, and the one I'd push hardest in review.
> - Someone reconnects hours later: no stream, just the finished reply.
> - A reply fails for good: the user's message stays, marked failed, can be resent, and doesn't count against their limit.
>
> What I don't know: the real reply length, prompt length and share of paid users. I'd run with 400, 2,000 and 5% (all guesses).

## Round 1 of 3: Problem and core behavior

> Restatement accepted, with one word added: refuse quickly, fairly **and before any GPU work**. The collapsed themes are fine.

### 1.1
Question: The boundary: what is out, and is there anything to add or bring back?
Default: out are training and model choice; tools, web search and code running; images, voice and files; memory across conversations; long "thinking" replies; searching history; sharing and teams; custom assistants; the public API; editing an earlier message; "try again"; answer quality; how the safety checker decides; a second region; legal data requests.
Asked: 12/30/26
Answer: "Agreed. Add to the out list: sign-in, billing, notifications, chatting without an account, and picking between models. One model, one fleet. Bring nothing back." (12/30/26)

### 1.2
Question: What does a send take and return, what limits does a message have, and is a refused message kept?
Default: a text message in a new or existing conversation gets a reply that starts, or a refusal that says why.
Asked: 12/30/26
Answer: "Yes. Text only, at most 32,000 characters, roughly 8,000 tokens at 4 characters a token (guess). I'm changing my mind here: my dump worried about a 100k-token paste, and now we refuse it. Two more caps: the model reads at most 32,000 tokens per reply, and a reply runs to at most 4,000 tokens, or 160 seconds at 25 a second (guesses). A refused message is not kept: the app leaves it in the text box. An accepted message is kept whatever happens to its reply. If the reply fails for good, it is marked failed, can be retried, and doesn't count against the limit." (12/30/26)

### 1.3
Question: What does a device see when it opens a conversation while a reply is being written, and for how long after?
Default: all of it so far, then the rest as it comes, with no gap or repeat.
Asked: 12/30/26
Answer: "Yes to the default. No to the window: I don't want one as a requirement. Whenever a device comes back, in 2 seconds or 2 days, it gets the same text from where it left off. How long the live path lasts before the kept copy takes over is the design's business, and the handover must not be visible." (12/30/26)

### 1.4
Question: What does Stop do, and to what was already written?
Default: any device can stop a reply; what was written is kept, marked stopped, and stays in the conversation.
Asked: 12/30/26
Answer: "Yes. It ends as stopped or complete, once, and every device agrees. Stopping still counts against the limit, or Stop becomes a free-use trick." (12/30/26)

### 1.5
Question: What can a person do with their conversations?
Default: list them newest first, open one, delete one.
Asked: 12/30/26
Answer: "List, open, delete: in. The list is ordered by latest activity. Renaming and generated titles: out. Show the start of the first message. A generated title is another model call per conversation, for no design insight." (12/30/26)

### 1.6
Question: The same message is sent twice: what happens, and for how long is a repeat recognized?
Default: the app names each message, and a repeat gets the first one's reply.
Asked: 12/30/26
Answer: "For as long as the conversation exists. The message is stored under its name anyway, so expiry saves nothing. The app names a new conversation too, or a retried first message creates two. Two exceptions: a repeat of a refused message is a fresh try, and an explicit retry of a failed reply starts a new attempt on the same message. A late repeat must not bring back a deleted conversation." (12/30/26)

### 1.7
Question: A conversation is longer than the model can read: a requirement, or the design's?
Default: the oldest turns are left out of what the model reads, stay on screen, and the person is told.
Asked: 12/30/26
Answer: "A requirement, as an edge case, because the person sees it. The default is right. Which turns to drop and how far at a time is the design's: trimming one turn every time changes the start of the prompt and defeats the cache." (12/30/26)

### 1.8
Question: What plans and limits are there, who sets them, and does the person see what is left?
Default: free and paid; paid is admitted first; each has a message limit over a window.
Asked: 12/30/26
Answer: "Two plans, yes. Operators set the limits. I'd start at 20 messages per 3 hours free and 200 paid (guesses). The person is told when they hit the limit and when it lifts. No running counter: it would make an approximate count look exact." (12/30/26)

### 1.9
Question: Is there an operator action the design would change for, such as draining model servers for a new version?
Asked: 12/30/26
Answer: "Yes, one: drain a set of model servers. They take no new replies, the ones being written finish or move, and nobody sees a break. The trap is pace: emptying many caches at once pushes prompt work from 326 nodes towards 745. So a drain must not cause refusals that wouldn't have happened otherwise. The design owns the pace." (12/30/26)

### 1.10
Question: Is there a better null option to beat than the obvious version, such as renting a hosted model?
Default: the obvious version, already in the Problem Statement.
Asked: 12/30/26
Answer: "Renting a hosted model is the honest null option, and for a small product I'd take it. It loses here for two reasons. It replaces only the fleet: resume, Stop, repeats and keeping the text all remain ours. And a provider's rate limit is still a fixed capacity, so we'd still choose whom to refuse, but without control over where a conversation's cache is. I have no price comparison, so I don't claim it costs more." (12/30/26)

### 1.11
Question: Which functions stay, at most five, and what check proves each?
Asked: 12/30/26
Answer: "" (12/30/26)

> - Send: send one message twice, at once and again later; one message, one reply. Send a refused one; it isn't in the conversation.
> - Watch: cut a device off at random points, reopen on another; both texts equal the kept reply exactly.
> - Stop: stop from a second device; the model server reports the work cancelled, and every device shows the same final text.
> - Conversations: list, open, delete; a deleted one is gone on every device, including after a late write or repeat. Another account can open none of them.
> - Plans and operators: with one free slot and a paid and a free message waiting, paid gets it. Over the limit, the refusal names the time it lifts. Drain a server; its replies all finish.

### 1.12
Question: When does the safety checker see a reply?
Options: (a) while it is shown, and it may cut it off, so some is seen first; (b) before each piece is shown, costs a slower first word and a stop when the checker is down.
Asked: 12/30/26
Answer: "(a), with one addition: the person's message is checked before any reply text is shown. When the checker cuts a reply, the text is replaced by a notice on every device and the model never reads it again. Cost: some people see unsafe text for a moment, and it is the one exception to "shown text never changes"." (12/30/26)

### 1.13
Question: What happens to a second send while a reply is being written?
Options: (a) refused; (b) it stops the running reply; (c) queued behind it.
Asked: 12/30/26
Answer: "(a). Cost: someone who changes their mind must press Stop first. (b) makes an accidental double send destroy a reply, and (c) spends GPU time on questions the first answer may settle." (12/30/26)

### 1.14
Question: A conversation is deleted while its reply is being written, and how soon is deleted text gone for good?
Options: (a) the reply is cancelled and everything goes; (b) the delete waits for the reply.
Asked: 12/30/26
Answer: "(a). It disappears from every device at once and is erased everywhere, backups included, within 30 days (guess). Cost: no undo." (12/30/26)
