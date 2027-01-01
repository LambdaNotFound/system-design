# Scoping record: ChatGPT

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: sending, streaming, coming back, stopping, conversations, the boundary | done |
| 2 | Scale, failure and correctness: the peak, speed, overload, what may be lost, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: free and paid people, operators (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.11) | FR1 to FR5 |
| Scale | settled: 12,000 messages a second, 2,000 and 400 tokens (2.1) | NFR1 |
| Failure behavior | settled: a model server, a zone, every model server, the checker (2.5 to 2.7, 2.11, 3.7) | NFR4, EC1, EC3, EC5 |
| Correctness bar | settled: shown text never changes; one reply for a message (1.6, 2.8) | FR1, FR2, NFR4 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the web and phone apps, and operators | |
| Operations | collapsed: left to the RFC: time to first word, share refused by plan, cache hit rate, replies moved | |
| Imposed constraints | settled: the model server, the fixed fleet, sign-in, billing and the checker (F4, 2.10, 3.5) | LLD1 to LLD3 |
| The boundary | settled (1.1) | `Out of scope:` line |
| The null option | settled: one connection per reply, or a rented model (1.10) | Problem Statement |

Left to the design, by the answer that says so:

- the counter of messages is down: let people send (2.12, 3.7)
- a zone that returns must not bring a deleted conversation back (3.3)
- refusals stay cheap well past twice the peak, and tell the app when to try again (3.10)
- which old turns are dropped, and how many at a time, since trimming one each turn defeats the cache (1.7)
- the pace of a drain (1.9)
- its answer at both ends of the traffic mix: long replies, and few cache hits (2.12, 3.9)

## Evidence

This environment's network blocks most hosts. The persona fetched the pages at raw.githubusercontent.com and saw the rest as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `design_docs/ticketmaster/requirements.md` covers a waiting line with places. No concept note covers model serving.

- [1] DeepSeek, "DeepSeek-V3/R1 Inference System Overview", https://raw.githubusercontent.com/deepseek-ai/open-infra-index/main/202502OpenSourceWeek/day_6_one_more_thing_deepseekV3R1_inference_system_overview.md. Page fetched, figures taken from the fetch tool's extract of it.
- [2] "Mooncake: A KVCache-centric Disaggregated Architecture for LLM Serving", https://arxiv.org/abs/2407.00079. Search excerpt only; arxiv.org is blocked. The project README (https://github.com/kvcache-ai/Mooncake) was fetched, and says nothing on overload.
- [3] OpenAI Python SDK example, https://raw.githubusercontent.com/openai/openai-python/main/examples/responses/background_streaming.py. Fetched: a stream is resumed by response ID and last sequence number. The guide itself (https://developers.openai.com/api/docs/guides/background) is an excerpt only.
- [4] "How People Use ChatGPT", NBER working paper 34255, https://www.nber.org/papers/w34255. Search excerpt only; blocked.
- [5] vLLM production stack README, https://raw.githubusercontent.com/vllm-project/production-stack/main/README.md. Fetched: its router can route by session ID to reuse the cache.
- [6] OpenAI, "Scaling PostgreSQL", https://openai.com/index/scaling-postgresql/. Search excerpt only: 800 million users on a single primary with nearly 50 read replicas. Not used in a number above; it supports calling the conversation store the dull part.

| Claim | Source | Label |
| --- | --- | --- |
| 18 billion messages a week from 700 million users in July 2025, so 29,800 a second on average | [4]; arithmetic | assumed |
| The slice designed for: 100 million people a day, 5 messages each, 5,800 a second on average and 12,000 at peak | the persona's guesses; arithmetic | assumed |
| A reply is 400 tokens at 25 tokens a second, so 16 seconds, and 192,000 are written at once | the persona's guesses ([1] reports 20 to 22 tokens a second); arithmetic | assumed |
| A prompt averages 2,000 tokens with its history | the persona's guess | assumed |
| A node of 8 H800 GPUs reads about 73,700 input tokens a second, cache hits included, or writes 14,800, with a 56.3% cache hit rate | [1], the persona's fetch, not opened by the lead | assumed |
| About 326 nodes for prompts and 324 for replies; with no cache hits, about 745 for prompts | arithmetic on the rows above, if a hit costs nothing | inferred |
| A stream can be resumed by a response ID and the last sequence number | [3], the persona's fetch | assumed |
| A router can send a session to the server that holds its cache | [5], the persona's fetch | assumed |
| Work spent reading a prompt is wasted if there is no room to write, so refuse first | [2], an excerpt | assumed |
| 24,000 message rows a second at peak, and about 1 TB a day at 2 KB a turn | arithmetic; the 2 KB is a guess | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| How long is a reply, and how often is the cache hit (2.12)? | the staff engineer | 400 tokens and 56.3%, assumed; routing by cache stops earning a deep dive above about 2,200 tokens or below about 24% (3.9) |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| chatgpt | all | design | none | `/new-design chatgpt` |

## Reader test

12/30/26, a fresh reader with eight questions. It would build the right system. What it found:

- For the sweep, as C5 to C12: whether text is shown before it is checked; how long a zone's exception lasts; what the model reads after a stop; the paid promise against the plan's limit; exceptions that EC1 and EC2 didn't name; an end for EC3 and for replies that can't go on.
- Wording: what makes two sends the same, a different message during a reply, what a retry is subject to, what FR3's 99% covers, "at once" in FR4, and whether three years is a size or a rule.
- Left to the design: servers and places; what a unit of load is; how a drain moves replies; how text already shown differs between devices.

12/30/26, first final check. It would build the right system. To the staff engineer as C13 to C17: refusals at the usual peak, replies nobody is watching, exceptions that EC2, EC3 and NFR4 didn't name, what the checker does with the person's own message, and paid before free said plainly. Left to the design: the unit of load, how a drain moves replies, how long a repeat is recognized, a shared system prompt.

12/30/26, second final check, the last the skill allows. It would build the right system and found no two rows that forbid each other. To the staff engineer as C18 to C21, with no reader after that: a message too long for the model on its own, a cut that comes after the reply has ended, what a failure does to opening a conversation, and whether the checker is behind for one reply or for all. Left to the design: the unit of load, what "shown" is measured by, how a retry is made, fixed or rolling windows, where times are measured.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | NFR1, NFR3, FR5 | A fleet with no spare also needs room for drains and moved replies | | nobody is refused as busy up to 90% of what the working servers carry (3.1) | 12/30/26 |
| C2 | NFR3, NFR4 | After a lost zone, two thirds of the GPUs can't take 90% of the peak | | the floor is counted on the working servers; the exception lasts 1 minute (3.4) | 12/30/26 |
| C3 | NFR3, LLD3 | The 1 second includes an outside check of the message | ours; or the checker's | ours: refused as busy at 1 second, and the checker's speed is assumed in LLD3 (3.5) | 12/30/26 |
| C4 | FR1, FR2 | Retrying a failed reply could change shown text | replaced; or continued | it goes on from its text (3.6) | 12/30/26 |
| C5 | EC2, EC3 | Whether text is checked before or after it is shown | | shown without waiting, and cut after, in EC2 | 12/30/26 |
| C6 | NFR4, NFR2, NFR3 | The exception after a lost zone had no end | | as long as the move may take | 12/30/26 |
| C7 | FR3 | What the model reads after a stop | | the kept text | 12/30/26 |
| C8 | NFR3, LLD3 | 99.9% of paid sends counted those refused for other reasons, and a slow checker could use it up | | at most 0.1% refused as busy, and a second number for the checker | 12/30/26 |
| C9 | FR3, FR1, EC2, FR4 | A reply has more endings than stopped or complete | | FR3 covers a stop; EC2 names FR1 to FR3 | 12/30/26 |
| C10 | EC1, NFR2 | A message accepted just before misses its first word | | named in EC1 | 12/30/26 |
| C11 | EC3 | Hidden text could wait for hours | | dropped after 2 minutes, which reverses part of 2.11 | 12/30/26 |
| C12 | NFR4, EC1, FR1 | A reply that can't go on had no rule outside EC1 | | one rule, in FR1: 2 minutes with nothing new, and it fails | 12/30/26 |
| C13 | NFR1, NFR3 | A fleet that just carries the peak may refuse a tenth of it | accept that; or refuse at most 0.1% up to the peak | at most 0.1%, on a fleet for which the peak is 90%: 722 nodes, not 650, since chance alone refuses 0.18% on a fleet with no spare | 12/30/26 |
| C14 | FR2, Problem Statement | Writing for people who left was called a waste and is required | | accepted, in FR2, and dropped from the Problem Statement | 12/30/26 |
| C15 | EC2, EC3, NFR4, FR3, FR4 | Exceptions unnamed, and hidden text at a stop or a finish | | NFR4 covers what a failure does; EC3 and NFR4 name the rows; hidden text is dropped on a stop | 12/30/26 |
| C16 | FR1, LLD3 | What the checker does with the person's own message | refuse; or accept and cut | refused before any GPU work, in FR1 | 12/30/26 |
| C17 | NFR3 | Whether paid people go first | | they do | 12/30/26 |
| C18 | FR1, NFR1, EC4 | 32,000 characters can be more than the model reads | | 8,000 tokens a message, as the model counts them | 12/30/26 |
| C19 | EC2, FR1, FR3 | A cut can come after the reply ended and the next message was sent | the next send waits for the check; or the cut follows it | the next send waits | 12/30/26 |
| C20 | NFR4, FR1, FR2, FR5 | A failure also slows opening and sending | | FR1 to FR5 named, for as long as the move may take | 12/30/26 |
| C21 | EC3 | One slow check could refuse everybody's sends | | for one reply its own text hides; above 1% of replies, sends are refused | 12/30/26 |

## Humanizer

12/30/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
