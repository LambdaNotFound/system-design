# Scoping interview: ChatGPT

Scoping record: design_docs/chatgpt/scoping-record.md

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

## Round 2 of 3: Scale, failure and correctness

> I read the draft. Three objections:
> - FR1 loses the explicit retry of a failed reply, and that an accepted message is always kept.
> - FR5 loses telling the person when their limit lifts.
> - FR5's "or causing a refusal" is impossible on a full fleet. Say "or, while the remaining servers can carry the load, causing a refusal".

### 2.1
Question: Which scale numbers are requirements, which does the design derive, and is there growth to hold?
Default: 12,000 messages a second at peak, prompts of 2,000 tokens and replies of 400 on average, 100 million people a day.
Asked: 12/30/26
Answer: "Requirements: 12,000 messages a second, averages of 2,000 and 400 tokens, maxima of 32,000 and 4,000, 100M people a day. The design derives the rest, node count included. State the fleet as a capability: it just carries that peak, with no spare. No GPU growth. Conversations are kept until deleted: plan for 3 years, about 1.1 PB before replicas (guess)." (12/30/26)

### 2.2
Question: How fast is the first word, and the words after it, and for which prompts?
Default: 99% of accepted messages show a first word within 2 seconds, and 99% of the gaps between words are under 200 ms.
Asked: 12/30/26
Answer: "2 seconds for 99% of messages where the model reads at most 8,000 tokens, 10 seconds above that (guesses). The clock runs from send, and includes waiting and checking. Gaps: 200 ms, yes." (12/30/26)

### 2.3
Question: Overload: what still holds at twice the load the GPUs can serve, and how fast is a refusal?
Default: accepted replies keep 2.2, the rest are refused within 1 second, free before paid.
Asked: 12/30/26
Answer: "The wait is inside the 1 second: by then, accepted or refused, for 99%. Add a floor, or a system that refuses everybody passes: at twice the load, still accept at least 90% of 12,000 a second (guess)." (12/30/26)

### 2.4
Question: What does "paid before free" promise, and may free people be refused altogether?
Default: no paid message is refused while a free one is accepted.
Asked: 12/30/26
Answer: "Not strict message by message; that needs global agreement on every send. Instead: while paid messages alone would fit, 99.9% of those within their limit are accepted, whatever free demand is. At 5% paid, that's 1,200 a second at double load, so it nearly always holds. Free people may be refused altogether, for an hour or longer. That's the cost." (12/30/26)

### 2.5
Question: A model server dies in the middle of a reply: what does the person see, and for how long?
Default: the text shown stays, and the reply goes on within a few seconds.
Asked: 12/30/26
Answer: "10 seconds for 99% (guess), mostly spent deciding the server is dead. No room held: 592 replies over about 324 writing nodes is two each. They go ahead of new messages, free ones included." (12/30/26)

### 2.6
Question: A zone is lost: what must still work, how soon, and what may be lost for good?
Default: no accepted message and no shown text is lost; sending works again within 1 minute, with refusals.
Asked: 12/30/26
Answer: "They go on elsewhere within 1 minute, ahead of new messages, as an exception to 2.2 through 2.5. The sums: 64,000 replies need places, and the other 128,000 finish at about 8,000 a second, so places take about 8 seconds if nothing new is admitted. Rereading 64,000 × 2,200 tokens at 32k a second per node, on 217 surviving prompt nodes, takes about 20. A minute is honest, 10 seconds isn't. Afterwards don't promise two thirds at once: with a third of conversations uncached I get about 6,600 a second, rising to 8,000." (12/30/26)

### 2.7
Question: Every model server is down: what still works?
Default: listing, opening and deleting conversations.
Asked: 12/30/26
Answer: "Yes, and sends are refused within 1 second. A reply that can't go on within 2 minutes ends as failed (guess): its text stays, and the person can retry." (12/30/26)

### 2.8
Question: Text is kept before it is shown, or just after?
Default: before, so nothing shown is ever lost.
Asked: 12/30/26
Answer: "A requirement: text shown is never lost or changed, through the loss of a machine or zone, except by the safety checker. It costs less than I feared. Saving every 100 ms per reply is 1.9M writes a second, but grouped per server it's about 3,240, carrying some 19 MB a second. The real cost is a round trip to another zone before each piece shows." (12/30/26)

### 2.9
Question: How soon does Stop end the GPU work, and what if the server doesn't answer?
Default: within 1 second.
Asked: 12/30/26
Answer: "Two promises. No new text on any device within 1 second, always. GPU work ends within 1 second for 99%. If the server doesn't answer, the reply still ends: late text is discarded and the server is treated as dead. The waste is bounded by the 160-second longest reply." (12/30/26)

### 2.10
Question: Nobody sees another person's text: what makes that a row that can be tested, prompt caches included?
Asked: 12/30/26
Answer: "Two tests. Put a unique marker in every conversation, run at peak while killing servers, and look for a marker in the wrong place; also try every call with another account's IDs. For the cache: yes, it's covered. Reusing one person's cached text for another leaks through speed, since a fast first word says "someone wrote this". So a person's text is reused only for that person; our own standard instructions may be shared. LLD1 must then say the server keeps caches apart by a key we give, and can continue from a partly written reply. Without the second, 2.5 is impossible." (12/30/26)

### 2.11
Question: The safety checker is slow or down: what happens to new and running replies?
Options: (a) no new replies, running ones pause; (b) go on unchecked for a while.
Asked: 12/30/26
Answer: "(a), adjusted. "Down" is more than 2 seconds behind what's being shown (guess). New sends are refused. Running replies go on being written and kept, but stay hidden until checked, so no GPU sits idle. Cost: a checker outage is a chat outage, as an exception to 2.2." (12/30/26)

### 2.12
Question: The service that counts messages is down: what happens to limits?
Options: (a) let everyone send; (b) refuse everyone.
Asked: 12/30/26
Answer: "(a). Overload refusal still protects the GPUs, and the plan comes from sign-in, not the counter. Cost: some people exceed their limit during the outage; we don't bill it back." (12/30/26)

> **Least sure:** the traffic mix, meaning the 400-token reply and the borrowed 56.3% cache hit rate. If replies average 1,600 tokens, writing takes about 1,300 nodes against 326 for prompts, and cache-aware routing stops deserving a deep dive; places to write become everything. If hits are near zero, the fleet that "just carries" 12,000 a second doesn't, and everyone is refused sooner. The promises survive either way; the second deep dive might not. So the design should show its answer at both ends, not only at my guess.

## Round 3 of 3: Trade-offs and walk-back

> I read the whole doc. Two decisions got lost: FR3 has no 1 second, and NFR4 protects shown text but not accepted messages, stops or deletes. Fixed in 3.8.

### 3.1
Question: The fleet just carries the peak with no spare, and also needs room for replies moved from a dead server and for a drain: does something give?
Asked: 12/30/26
Answer: "The doc must say it. As written, no row says anything about refusals at the ordinary peak. New NFR3 floor: up to 90% of what the working servers can carry, nobody is refused as busy. The last 10% pays for moved replies, drains and uneven servers. Cost: near the peak, some free people are refused." (12/30/26)

### 3.2
Question: Text is kept in another zone before it is shown, and a zone may be lost: what happens to showing text while a zone is gone?
Asked: 12/30/26
Answer: "Neither. Losing one of three zones leaves two, so text is still kept in two. Showing pauses while the system switches, inside NFR4's minute. Losing a second zone is out." (12/30/26)

### 3.3
Question: A person deletes a conversation, or the checker cuts a reply: what exception does "shown text is never lost" need?
Asked: 12/30/26
Answer: "Not needed: NFR4 is about losing machines, not about a person's own act. The reverse matters more: a returning zone must not bring a deleted conversation back. By the same reasoning, EC2 needs only its FR2 exception." (12/30/26)

### 3.4
Question: 99.9% for paid people against a lost zone, when even paid demand may not fit for a minute.
Asked: 12/30/26
Answer: "One minute. The floor is now relative to the working servers, so afterwards it means 90% of about 6,600 a second, and paid sends are safe while they alone fit that. Cost: we promise less than two thirds of normal." (12/30/26)

### 3.5
Question: The safety check of the person's message sits inside the 1 second to accept or refuse: does the bar still hold?
Asked: 12/30/26
Answer: "Ours, as the person sees it: at 1 second we refuse as busy. Assume the checker answers 99.9% of messages within 300 ms (guess) and write that in LLD3. Slower than that in bulk is EC3. Cost: good messages refused for someone else's slowness." (12/30/26)

### 3.6
Question: A reply that failed can be retried: what happens to the text already shown?
Options: (a) it stays and the new attempt replaces it; (b) the new attempt goes on from it.
Asked: 12/30/26
Answer: "(b). It keeps shown text unchanged, and it's the same mechanism as moving a reply. Cost: a reply that went wrong can't be restarted; the person sends a new message." (12/30/26)

### 3.7
Question: Which five edge cases earn a row?
Asked: 12/30/26
Answer: "The slow server deserves a row most: it's the one that corrupts a reply. It replaces EC5, whose rule moves into FR1. Counter down: the design's, with my preference logged (let people send). The other two are covered by FR3 and FR4." (12/30/26)

### 3.8
Question: Every row: keep, reword or cut.
Asked: 12/30/26
Answer: "Keep FR2, FR4, NFR2, NFR5, EC4. Cut the old EC5. Reword:" (12/30/26)

> | ID | Wording |
> | --- | --- |
> | FR1 | A person can send a text message of up to 32,000 characters in a new or existing conversation where no reply is being written, and gets one reply however often it is sent, or a refusal that says why and keeps nothing; an accepted message is kept, and a failed reply can be retried, going on from its text (assumed). |
> | FR3 | Any of the person's devices can stop a reply: within 1 second no device shows new text and, 99% of the time, its GPU work has ended; it ends once, as stopped or complete, with the text shown so far kept (assumed). |
> | FR5 | Operators can set each plan's message limit over a window, with a person who reaches it told when it lifts, and can drain model servers without breaking a reply or, while the rest can carry the load under NFR3, causing a refusal. |
> | NFR1 | Add "and three years of conversations kept" after "at most". |
> | NFR3 | At up to twice the peak, 99% of sends are accepted or refused within 1 second, and refused before any GPU work; nobody is refused as busy until 90% of what the working servers can carry is accepted, and 99.9% of paid sends are accepted while they alone would fit in that (assumed). |
> | NFR4 | Losing any one machine or zone never loses or changes an accepted message, shown text, a stop or a delete, and 99% of the replies it was writing go on within 10 seconds, or 1 minute for a zone, as an exception to NFR2 and NFR3 (assumed). |
> | EC1 | Add "as an exception to NFR3 and NFR4". |
> | EC2 | Drop "and NFR4". |
> | EC3 | Exception to FR2, NFR2 and NFR3. |
> | EC5 | A model server taken for dead is only slow, and writes on after its replies have moved: nothing it writes from then on is shown or kept. |

### 3.9
Question: The deciding trade-offs, stated back.
Asked: 12/30/26
Answer: "" (12/30/26)

> - A reply belongs to the conversation, not to a connection. We pay for some text nobody reads.
> - Keep text in two zones, then show it. We pay a round trip per piece.
> - Refuse early, free first, rather than slow everyone. Free people may get nothing at the worst hour.
> - Prefer the server holding the conversation's cache, but never wait for it.
> - At my guesses the cache saves 419 nodes on a fleet of 650, or 64%. I'd drop routing as a deep dive below 20% (my judgment): replies averaging over about 2,200 tokens, or a hit rate under about 24%. That corrects round 2: at 1,600 tokens it's still 26%, so it stays.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/30/26
Answer: "One thing, for the design rather than a row: refused people press Send again, so refusals raise the load. The refusal path must stay cheap well past twice the peak, and should tell the app when to try again." (12/30/26)

> With these edits I confirm the doc. I'll read the final text before signing it.

## Conflict sweep

### C5 to C12
Question: Eight clashes a fresh reader found, each with a recommendation, and six wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All eight agreed, C8 with two numbers and C11 dropping hidden text; signed with these twelve rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C5** Yes, in EC2.
> **C6** Yes: the exception lasts as long as the move may take.
> **C7** Yes, the model reads it. In FR3.
> **C8** Yes, with a clash I found: a checker that misses 300 ms on 0.1% of messages could use up that whole 0.1%. LLD3 gets a second number, and NFR3's "nobody" becomes the same 0.1%.
> **C9** FR3 now covers only a stop. EC2 names FR1 and FR3, since a cut can arrive just after a stop or a failure.
> **C10** Yes.
> **C11** Yes, the same 2 minutes. I'm changing my mind from 2.11: hidden text is dropped then, not shown hours later. Cost: some finished writing is thrown away.
> **C12** Yes, one rule, in FR1, so EC1 stops carrying it.
>
> **Wordings**
> - FR1, same send: confirmed. A repeat during the reply gets that reply, not a refusal.
> - FR1, retry: confirmed, with one correction. A message counts once if its reply ends complete or stopped, retried or not, and never while failed.
> - FR3, FR4, NFR1, NFR2: confirmed. A device that was offline catches up when it reconnects.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A person can send a text message of up to 32,000 characters in a new or existing conversation where no reply is being written, and gets one reply however often the app repeats that send, or a refusal that says why and keeps nothing; an accepted message is kept, and a reply that shows nothing new for 2 minutes fails, keeps its shown text, and can be retried from there while it is the last in the conversation (assumed). |
> | FR3 | Any of the person's devices can stop a reply: within 1 second no connected device shows new text, and 99% of the time its GPU work has ended by then; it ends once, as stopped, or as complete if it finished first, and the text shown so far is kept and read by the model from then on (assumed). |
> | FR4 | A person can list their own conversations by latest activity, open one, and delete one, which removes it from every connected device within 1 second, cancels a reply being written in it, and erases it everywhere within 30 days (assumed). |
> | FR5 | Operators can set each plan's message limit over a window, not counting failed replies, with a person who reaches it told when it lifts, and can drain model servers without breaking a reply or, while the rest can carry the load under NFR3, causing a refusal. |
> | NFR1 | **Scale.** All rows hold at 12,000 messages a second from 100 million people a day, with 2,000 tokens read and 400 written per reply on average and 32,000 and 4,000 at most, with room for three years of conversations, none deleted for age, on a fleet that just carries that peak (assumed). |
> | NFR2 | **Speed.** 99% of accepted messages show a first word within 2 seconds of the send when the model reads at most 8,000 tokens, cached or not, and within 10 seconds above that, and 99% of the gaps between words are under 200 ms (assumed). |
> | NFR3 | **Overload.** At up to twice the peak, 99% of sends are accepted or refused within 1 second, and refused before any GPU work; at least 90% of what the working servers can carry is accepted when that much is sent, and at most 0.1% of sends, or of paid sends alone, are refused as busy while they would fit in that 90% (assumed). |
> | NFR4 | **Surviving a failure.** Losing any one machine or zone never loses or changes an accepted message, shown text, a stop or a delete, and 99% of the replies it interrupts go on within 10 seconds, or 1 minute for a zone, as an exception to NFR2 and NFR3 for that long (assumed). |
> | EC1 | Every model server is down: conversations still list, open and delete, sends are refused within 1 second, and replies being written wait, then fail as in FR1, as an exception to NFR2, NFR3 and NFR4 (assumed). |
> | EC2 | Text is shown without waiting for the safety checker: when it cuts a reply, the reply ends, a notice replaces its text on every device, and the model never reads that text again, as an exception to FR1, FR2 and FR3. |
> | EC3 | The safety checker is more than 2 seconds behind or down: sends are refused, and new text of running replies stays hidden until checked, or is dropped if the reply fails as in FR1, as an exception to FR2, NFR2 and NFR3 (assumed). |
> | LLD3 | Sign-in, billing and the safety checker are existing services, and the checker answers 99.9% of messages within 300 ms and 99.99% within 600 ms (assumed). |
>
> I've reread the rest. With these rows pasted unchanged, I sign it, as the staff engineer the user delegated signing to; the user hasn't read it. What I'd still doubt: the traffic mix, and 2 seconds to first word, which no source supports.

### C13 to C17
Question: Five points the first final check found, each with a recommendation, and two wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All five decided, C13 with a larger fleet; signed with these seven rows and the new sentence unchanged." (12/30/26, summed up by the lead; in full below)

> **C13** (b), and it needs a bigger fleet. With exactly enough places, chance alone refuses about 0.18% (Erlang's formula at 192,000 places, perfectly shared), so 0.1% can't hold. I'm dropping "no spare": the peak is now 90% of what the fleet carries, about 13,300 a second. Cost: 722 nodes instead of 650, about 580 more GPUs.
> **C14** Accepted: we can't tell who will return, and a reply wastes at most 160 seconds. FR2 says so; the Problem Statement drops it.
> **C15** Agreed on all four. When the person taps stop, hidden text is dropped. A finished reply isn't complete until its text is checked.
> **C16** Refused, before any GPU work. In FR1.
> **C17** Yes, paid first, measured by the 0.1%, not send by send.
> **Wordings** Both confirmed, now in FR1 and NFR2.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A person can send a text message of up to 32,000 characters in a new or existing conversation where no reply is being written, and gets one reply however often the app repeats that send, or a refusal that says why, such as busy, over the limit or unsafe by the safety checker, and keeps nothing; an accepted message is kept, and a reply that shows nothing new for 2 minutes fails, keeps its shown text for the model to read from then on, and can be retried from there while it is the last in the conversation (assumed). |
> | FR2 | Any of the person's devices can open a conversation at any time, during a reply or after it, and shows exactly the reply's text so far and then the rest as it is written, with no gap or repeat, and a reply goes on being written when no device is connected. |
> | NFR1 | **Scale.** All rows hold at a peak of 12,000 messages a second from 100 million people a day, with 2,000 tokens read and 400 written per reply on average and 32,000 and 4,000 at most, with room for three years of conversations, none deleted for age, on a fleet for which that peak is 90% of what it can carry (assumed). |
> | NFR2 | **Speed.** At up to twice the peak, 99% of accepted messages show a first word within 2 seconds of the send when the model reads at most 8,000 tokens, cached or not, and within 10 seconds above that, and 99% of the gaps between words are under 200 ms (assumed). |
> | NFR3 | **Overload.** At up to twice the peak, 99% of sends are accepted or refused within 1 second, and refused before any GPU work; at most 0.1% are refused as busy while all sends fit in 90% of what the working servers can carry, and beyond that at least that 90% is accepted, paid sends first, with at most 0.1% of paid sends refused as busy while they alone fit in it (assumed). |
> | NFR4 | **Surviving a failure.** Losing any one machine or zone never itself loses or changes an accepted message, shown text, a stop or a delete, and 99% of the replies it interrupts go on within 10 seconds, or 1 minute for a zone, as an exception to FR3, FR4, NFR2 and NFR3 for that long (assumed). |
> | EC3 | The safety checker is more than 2 seconds behind or down: sends are refused, and new text of running replies stays hidden until checked, with no reply complete before then, and is dropped if the person stops the reply or it fails as in FR1, as an exception to FR2, NFR2, NFR3 and NFR4 (assumed). |
>
> Problem Statement, replacing the sentence that starts "When more is asked": "When more is asked than the GPUs can write, the queue grows, everyone's first word is late, and people who give up and send again make it longer."
>
> I reread the whole file. With these pasted unchanged, I sign, as the staff engineer the user delegated signing to; the user hasn't read it. My doubts stay the traffic mix and the 2 seconds.

### C18 to C21
Question: Four gaps the second final check found, each with a recommendation (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All four decided; signed with these four rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C18** Yes: 8,000 tokens, which also keeps new messages in every script under one limit. The app needs a way to count.
> **C19** (a). A stopped reply is stopped at once, but the next send waits for its check, and a late cut may still replace its text.
> **C20** Named. Opening may be slow for that long, never wrong. New sends may be refused.
> **C21** Per reply, as you recommend. "In general" is 1% of running replies (guess).
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A person can send a text message of up to 8,000 tokens, as the model counts them, in a new or existing conversation where no reply is being written, and gets one reply however often the app repeats that send, or a refusal that says why, such as busy, too long, over the limit or unsafe by the safety checker, and keeps nothing; an accepted message is kept, and a reply that shows nothing new for 2 minutes fails, keeps its shown text for the model to read from then on, and can be retried from there while it is the last in the conversation (assumed). |
> | NFR4 | **Surviving a failure.** Losing any one machine or zone never itself loses or changes an accepted message, shown text, a stop or a delete, and 99% of the replies it interrupts go on within 10 seconds, or 1 minute for a zone; for that long the service may be slow or refuse sends, as an exception to FR1 to FR5, NFR2 and NFR3 (assumed). |
> | EC2 | Text is shown without waiting for the safety checker, but until all of a reply's shown text is checked the reply isn't complete and the conversation takes no new send or retry; a cut, even after a stop or a failure, ends the reply, replaces its text with a notice on every device, and keeps that text from the model for good, as an exception to FR1, FR2 and FR3. |
> | EC3 | A reply's check is more than 2 seconds behind: its new text stays hidden until checked, and is dropped if the person stops the reply or it fails as in FR1; while more than 1% of running replies are that far behind, or the checker is down, all sends are refused, as an exception to EC2, FR2, NFR2, NFR3 and NFR4 (assumed). |
>
> I reread the file and checked these four against every other row. With them pasted unchanged, I sign, as the staff engineer the user delegated signing to; the user hasn't read it. My doubts are unchanged: the traffic mix and the 2 seconds.
