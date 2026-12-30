# Requirement doc: ChatGPT

Status: draft
Slug: chatgpt
Route: undecided
Scoping record: design-doc/chatgpt/scoping.md

## Problem Statement

People send about 12,000 messages a second at peak, and a language model writes each reply over about 16 seconds, so 192,000 replies are being written at once on a fixed set of GPUs (assumed). The obvious version ties a reply to the one connection and the one web server that asked for it, so a phone in a lift or a deploy loses the reply, and the retry pays for it twice. When more is asked than the GPUs can write, the queue grows, everyone's first word is late, and the GPUs write for people who have left. Renting a hosted model replaces only the GPUs: the provider's rate limit is still a fixed capacity, and we would no longer choose where a conversation's cache is. Out of scope: training and choosing models; tools, web search and code running; images, voice and files; memory across conversations; long "thinking" replies; searching history; sharing and teams; custom assistants; the public API; chat without an account; editing an earlier message; "try again"; renaming and titles; notifications; answer quality; the insides of sign-in, billing and the safety checker; a second region; legal data requests.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can send a text message of up to 32,000 characters in a new or existing conversation, and gets one reply however often the same message is sent, or a refusal that says why and keeps nothing; an accepted message is always kept, and a reply that fails can be retried (assumed). |
| FR2 | Any of the person's devices can open a conversation at any time, during a reply or after it, and shows exactly the reply's text so far and then the rest as it is written, with no gap or repeat. |
| FR3 | Any of the person's devices can stop a reply, which ends its GPU work, keeps what was written, and ends it once as stopped or complete on every device. |
| FR4 | A person can list their own conversations by latest activity, open one, and delete one, which removes it from every device at once, cancels a reply being written in it, and erases it everywhere within 30 days (assumed). |
| FR5 | Operators can set how many messages a free and a paid person may send over a window, with a person over it told when it lifts, and drain a set of model servers without breaking a reply or, while the remaining servers can carry the load, causing a refusal. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold at 12,000 messages a second from 100 million people a day, with 2,000 tokens read and 400 written per reply on average and 32,000 and 4,000 at most, on a fleet that just carries that peak (assumed). |
| NFR2 | **Speed.** 99% of accepted messages show a first word within 2 seconds of the send when the model reads at most 8,000 tokens and within 10 seconds above that, and 99% of the gaps between words are under 200 ms (assumed). |
| NFR3 | **Overload.** At twice the peak, 99% of sends are accepted or refused within 1 second and before any GPU work, at least 90% of the peak rate is still accepted, and 99.9% of paid sends are accepted while paid sends alone would fit (assumed). |
| NFR4 | **Surviving a failure.** Text once shown is never lost or changed by losing a machine or a zone; after losing a model server, 99% of its replies go on within 10 seconds, and after losing a zone, all within 1 minute, as an exception to NFR2 and NFR3 (assumed). |
| NFR5 | **Privacy.** Nobody can read, or infer from its speed, another person's text: conversations open only to their owner, and a person's cached text is reused only for that person. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Every model server is down: conversations still list, open and delete, sends are refused within 1 second, and a reply that can't go on within 2 minutes ends as failed with its text kept (assumed). |
| EC2 | The safety checker cuts a reply: a notice replaces its text on every device and the model never reads it again, as an exception to FR2 and NFR4. |
| EC3 | The safety checker is more than 2 seconds behind or down: sends are refused, and running replies are written but stay hidden until checked, as an exception to NFR2 (assumed). |
| EC4 | A conversation is longer than the model can read: the oldest turns are left out of what it reads, stay on screen, and the person is told. |
| EC5 | A send arrives while a reply is being written in the same conversation: it is refused. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The model server is given: it takes a prompt, returns tokens, can be cancelled, can go on from a partly written reply, and keeps a prefix cache in its own memory, apart for each key we give. |
| LLD2 | The GPU fleet is fixed for the day, in one region of three zones. |
| LLD3 | Sign-in, billing and the safety checker are existing services. |
