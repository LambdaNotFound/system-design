# Scoping record: ChatGPT

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: sending, streaming, coming back, stopping, conversations, the boundary | done |
| 2 | Scale, failure and correctness: the peak, speed, overload, what may be lost, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

This environment's network blocks most hosts. The persona fetched the pages at raw.githubusercontent.com and saw the rest as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `design-doc/ticketmaster/requirement.md` covers a waiting line with places. No concept note covers model serving.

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

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
