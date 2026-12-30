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
| FR1 | A person can send a text message of up to 32,000 characters in a new or existing conversation, and gets one reply however often the same message is sent, or a refusal that says why and keeps nothing (assumed). |
| FR2 | Any of the person's devices can open a conversation at any time, during a reply or after it, and shows exactly the reply's text so far and then the rest as it is written, with no gap or repeat. |
| FR3 | Any of the person's devices can stop a reply, which ends its GPU work, keeps what was written, and ends it once as stopped or complete on every device. |
| FR4 | A person can list their own conversations by latest activity, open one, and delete one, which removes it from every device at once, cancels a reply being written in it, and erases it everywhere within 30 days (assumed). |
| FR5 | Operators can set how many messages a free and a paid person may send over a window, and drain a set of model servers without breaking a reply or causing a refusal. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The model server is given: it takes a prompt, returns tokens, can be cancelled, and keeps a prefix cache in its own memory. |
| LLD2 | The GPU fleet is fixed for the day, in one region of three zones. |
| LLD3 | Sign-in, billing and the safety checker are existing services. |
