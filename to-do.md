# To do

## Interview coach: one trial, then the skill

A coach for practising system design interviews through mock interviews. Try it once before writing it as a skill, to see whether it interrupts too much or too little.

**Next step:** a 10 to 15 minute trial on the requirements section of [Ad Click Aggregator](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ad-click-aggregator). Don't read the solution or run `/new-design` on it first. Claude reads the solution beforehand in the signed-in Chrome, to judge the answers against it.

Decided on 12/31/26:

- **Level:** every mock gets two verdicts, senior and staff.
- **Style:** the coach stops a mistake when it happens, explains it, and allows a retry.
- **Format:** answers are dictated, diagrams are sketched in Excalidraw and shared as screenshots.
- **Sessions:** one full 45-minute mock a week, plus two or three sessions of 10 to 15 minutes that redo the weakest part.

Proposed, to settle in the trial:

- The first answer is the one that's scored, and the clock pauses while the coach explains.
- The coach stops only for what would cost the interview: a vague requirement, a component with no reason behind it, complexity before the basic design works, or running over time. Smaller things wait for the debrief.
- One retry, then the mock moves on.
- A full mock runs through requirements, main entities, API, basic design and deep dives. It ends with both verdicts and their reasons, the three most costly mistakes, and one 10-minute redo.
- A separate agent does the grading, from the transcript and the reference answer only.
- It's a skill, `/mock`, since a subagent can't talk with the user. Its records stay out of git, and nothing from the paid solutions is copied into this repository.
- A problem is mocked before its solution is read or its design is written. The ones left are in [problem-breakdowns.md](design-doc/problem-breakdowns.md).
