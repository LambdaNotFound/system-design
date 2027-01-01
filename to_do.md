# To do

## Interview coach: one trial

The coach is written and not yet tried: [.claude/agents/system-design-coach.md](.claude/agents/system-design-coach.md). It runs mock system design interviews. Start it from this folder with `claude --agent system-design-coach`.

**Next step:** a 10 to 15 minute trial on the requirements section of [Ad Click Aggregator](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ad-click-aggregator). Don't read the solution or run `/new-design` on it first: the coach reads the solution beforehand in the signed-in Chrome, to judge the answers against it.

Settle in the trial, then change the persona to match:

- Does it stop too often or too rarely? It stops only for what would cost the interview, allows one retry, and keeps the rest for the debrief.
- Is it right that only the first answer is scored, and that the clock counts only the time spent answering?
- Do the pattern questions work without giving the pattern away? The requirements section doesn't reach them, so this needs a redo of the deep dives.
- Do dictation and a screenshot of the Excalidraw sketch work well enough?
- Is the persona enough, or is a `/mock` skill with eval cases worth building?
