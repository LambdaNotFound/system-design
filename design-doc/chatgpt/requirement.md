# Requirement doc: ChatGPT

Status: draft
Slug: chatgpt
Route: undecided
Scoping record: design-doc/chatgpt/scoping.md

## Problem Statement

People send about 12,000 messages a second at peak, and a language model writes each reply over about 16 seconds, so 192,000 replies are being written at once on a fixed set of GPUs (assumed). The obvious version ties a reply to the one connection and the one web server that asked for it, so a phone in a lift or a deploy loses the reply, and the retry pays for it twice. When more is asked than the GPUs can write, the queue grows, everyone's first word is late, and the GPUs write for people who have left. Out of scope: draft, to settle in round 1.

## Functional Requirements

| ID | Requirement |
| --- | --- |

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
