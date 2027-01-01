# Requirement doc: ChatGPT

Status: signed-off 12/30/26
Slug: chatgpt
Route: design
Scoping record: design_docs/chatgpt/scoping-record.md

## Problem Statement

People send about 12,000 messages a second at peak, and a language model writes each reply over about 16 seconds, so 192,000 replies are being written at once on a fixed set of GPUs (assumed). The obvious version ties a reply to the one connection and the one web server that asked for it, so a phone in a lift or a deploy loses the reply, and the retry pays for it twice. When more is asked than the GPUs can write, the queue grows, everyone's first word is late, and people who give up and send again make it longer. Renting a hosted model replaces only the GPUs: the provider's rate limit is still a fixed capacity, and we would no longer choose where a conversation's cache is. Out of scope: training and choosing models; tools, web search and code running; images, voice and files; memory across conversations; long "thinking" replies; searching history; sharing and teams; custom assistants; the public API; chat without an account; editing an earlier message; "try again"; renaming and titles; notifications; answer quality; the insides of sign-in, billing and the safety checker; a second region; legal data requests.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can send a text message of up to 8,000 tokens, as the model counts them, in a new or existing conversation where no reply is being written, and gets one reply however often the app repeats that send, or a refusal that says why, such as busy, too long, over the limit or unsafe by the safety checker, and keeps nothing; an accepted message is kept, and a reply that shows nothing new for 2 minutes fails, keeps its shown text for the model to read from then on, and can be retried from there while it is the last in the conversation (assumed). |
| FR2 | Any of the person's devices can open a conversation at any time, during a reply or after it, and shows exactly the reply's text so far and then the rest as it is written, with no gap or repeat, and a reply goes on being written when no device is connected. |
| FR3 | Any of the person's devices can stop a reply: within 1 second no connected device shows new text, and 99% of the time its GPU work has ended by then; it ends once, as stopped, or as complete if it finished first, and the text shown so far is kept and read by the model from then on (assumed). |
| FR4 | A person can list their own conversations by latest activity, open one, and delete one, which removes it from every connected device within 1 second, cancels a reply being written in it, and erases it everywhere within 30 days (assumed). |
| FR5 | Operators can set each plan's message limit over a window, not counting failed replies, with a person who reaches it told when it lifts, and can drain model servers without breaking a reply or, while the rest can carry the load under NFR3, causing a refusal. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold at a peak of 12,000 messages a second from 100 million people a day, with 2,000 tokens read and 400 written per reply on average and 32,000 and 4,000 at most, with room for three years of conversations, none deleted for age, on a fleet for which that peak is 90% of what it can carry (assumed). |
| NFR2 | **Speed.** At up to twice the peak, 99% of accepted messages show a first word within 2 seconds of the send when the model reads at most 8,000 tokens, cached or not, and within 10 seconds above that, and 99% of the gaps between words are under 200 ms (assumed). |
| NFR3 | **Overload.** At up to twice the peak, 99% of sends are accepted or refused within 1 second, and refused before any GPU work; at most 0.1% are refused as busy while all sends fit in 90% of what the working servers can carry, and beyond that at least that 90% is accepted, paid sends first, with at most 0.1% of paid sends refused as busy while they alone fit in it (assumed). |
| NFR4 | **Surviving a failure.** Losing any one machine or zone never itself loses or changes an accepted message, shown text, a stop or a delete, and 99% of the replies it interrupts go on within 10 seconds, or 1 minute for a zone; for that long the service may be slow or refuse sends, as an exception to FR1 to FR5, NFR2 and NFR3 (assumed). |
| NFR5 | **Privacy.** Nobody can read, or infer from its speed, another person's text: conversations open only to their owner, and a person's cached text is reused only for that person. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Every model server is down: conversations still list, open and delete, sends are refused within 1 second, and replies being written wait, then fail as in FR1, as an exception to NFR2, NFR3 and NFR4 (assumed). |
| EC2 | Text is shown without waiting for the safety checker, but until all of a reply's shown text is checked the reply isn't complete and the conversation takes no new send or retry; a cut, even after a stop or a failure, ends the reply, replaces its text with a notice on every device, and keeps that text from the model for good, as an exception to FR1, FR2 and FR3. |
| EC3 | A reply's check is more than 2 seconds behind: its new text stays hidden until checked, and is dropped if the person stops the reply or it fails as in FR1; while more than 1% of running replies are that far behind, or the checker is down, all sends are refused, as an exception to EC2, FR2, NFR2, NFR3 and NFR4 (assumed). |
| EC4 | A conversation is longer than the model can read: the oldest turns are left out of what it reads, stay on screen, and the person is told. |
| EC5 | A model server taken for dead is only slow, and writes on after its replies have moved: nothing it writes from then on is shown or kept. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The model server is given: it takes a prompt, returns tokens, can be cancelled, can go on from a partly written reply, and keeps a prefix cache in its own memory, apart for each key we give. |
| LLD2 | The GPU fleet is fixed for the day, in one region of three zones. |
| LLD3 | Sign-in, billing and the safety checker are existing services, and the checker answers 99.9% of messages within 300 ms and 99.99% within 600 ms (assumed). |
