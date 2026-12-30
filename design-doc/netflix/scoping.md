# Scoping record: Netflix

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: playing, adapting, resuming, publishing, draining, the boundary | done |
| 2 | Scale, failure and correctness: the peak, what may be stale or lost, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

No page could be opened on 12/30/26: this environment's network blocks every host below, for the persona and for the lead. [1] to [8] were seen only as search excerpts, so every claim that rests on them is assumed. The repo has no design or concept note on video delivery, CDNs or consistent hashing.

- [1] [Open Connect Overview](https://openconnect.netflix.com/Open-Connect-Overview.pdf)
- [2] [Distributing Content to Open Connect](https://netflixtechblog.com/distributing-content-to-open-connect-3e3e391d4dc9) and [How Data Science Helps Power Worldwide Delivery of Netflix Content](https://netflixtechblog.com/how-data-science-helps-power-worldwide-delivery-of-netflix-content-bac55800f9a7), merged in the excerpt
- [3] [Fill patterns](https://openconnect.zendesk.com/hc/en-us/articles/360035618071-Fill-patterns)
- [4] [Open Connect Appliances](https://openconnect.netflix.com/en/appliances/)
- [5] [Network configuration](https://openconnect.zendesk.com/hc/en-us/articles/360035533071-Network-configuration)
- [6] [What We Watched, first half of 2026](https://about.netflix.com/en/news/what-we-watched-the-first-half-of-2026)
- [7] [Q4 2025 Shareholder Letter](https://s22.q4cdn.com/959853165/files/doc_financials/2025/q4/FINAL-Q4-25-Shareholder-Letter.pdf)
- [8] [Netflix-recommended internet speeds](https://help.netflix.com/en/node/306)

| Claim | Source | Label |
| --- | --- | --- |
| Members watched over 97 billion hours in the first half of 2026, so about 22 million streams run on average | [6]; arithmetic: 97B / 181 days / 24 | assumed |
| Over 325 million paid memberships in January 2026 | [7] | assumed |
| At least 5 Mbps is recommended for 1080p | [8] | assumed |
| A server holds up to 120 TB, and serves 200 to 800 Gbps by model | [4] | assumed |
| Internet providers host servers, and their route announcements shape which servers a client is sent to | [1], [5] | assumed |
| Files are pushed off-peak, chosen by predicted popularity per file, hot ones on every server of a site by weighted consistent hashing | [2] | assumed |
| Flash servers fill at up to 300 Mbps in their window; excerpts disagree on the window's hours | [3] | assumed |
| The player gets about three or more ranked servers | [5] | assumed |
| Peak is 2.2 times the average, so 50 million streams | the persona's guess (dump) | assumed |
| 5 Mbps average, so 250 Tbps at peak and about 1,800 servers at 200 Gbps, 70% busy | the persona's guess on 5 Mbps; arithmetic | assumed |
| 540 TB of files: 30,000 hours at 18 GB an hour; 3,000 sites | the persona's guesses (dump) | assumed |
| Renting delivery would cost about $2.2 billion a year | the persona's guess of $0.005 a GB; arithmetic | assumed |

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
