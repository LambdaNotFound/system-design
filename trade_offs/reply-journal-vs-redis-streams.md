# A reply journal vs Redis Streams for ChatGPT

Design: [chatgpt](../design_docs/chatgpt/rfc.md) · Compared with: Hello Interview's [ChatGPT](https://www.hellointerview.com/learn/system-design/problem-breakdowns/chatgpt) · Reviewed in: rounds 1 to 3 ([ledger](../design_docs/chatgpt/review-ledger.md)) · Decided: 12/30/26, a reply journal, by the staff engineer on the user's delegation

## The question

A reply takes about 16 seconds to write. In that time a phone may change networks, a server may restart, or the machine that runs the model may die. Where does the half-written reply live?

## The two answers

| | Hello Interview: Redis Streams | This design: a journal in the database |
| --- | --- | --- |
| Each new piece of text | Is added to an in-memory list for that reply | Waits up to 100 ms, then is stored with others in DynamoDB |
| Shown to the user | At once | Once the database, which copies across zones, has confirmed it |
| After a broken connection | The app names the last piece it saw, and the rest is sent again | The same |
| The lasting copy | The whole reply, written to PostgreSQL at the end | The journal, copied to tables as it goes |
| Writing it | Any model server, each to its own list | One owner process for each group of people |

Both solve the common failure, a lost connection, in the same way: the text sits between the model and the phone, and the phone says how far it got. Hello Interview builds up to it well. Plain publish-subscribe comes first, and its flaw is that whatever is sent while nobody listens is gone.

## Where they part

**May text that was shown change?** Redis confirms before it has copied ([redis](../concepts/redis.md)). If it fails over, the last pieces are missing from the new primary. Usually that heals, because the model server still has the whole reply and stores it at the end. It doesn't heal when the model server dies as well, or when a zone takes both:

```mermaid
sequenceDiagram
    participant M as Model server
    participant R as Redis
    participant P as Phone
    M->>R: "The answer is 42,"
    R->>P: "The answer is 42,"
    Note over M,R: a zone is lost,<br/>before Redis copied the last piece
    Note over R: the new primary has<br/>"The answer"
    participant N as New model server
    N->>R: " depends on the question."
    R->>P: the phone reads "42,"<br/>and the store "depends"
```

A model rarely writes the same sentence twice. So the new server can only go on from what is stored, and the phone shows something else. NFR4 forbids it: losing one machine or zone never changes shown text. Hello Interview puts "durability of every streamed token" below the line, and accepts this on purpose.

**What the journal costs.** Text arrives in steps of 100 ms plus a commit, which still meets the 200 ms that NFR2 allows between words. It works only because writes are shared: 213,000 running replies go through 256 journals. If each reply wrote its own row, the same promise would cost 38 times as much. The sharing needs an owner for each journal, and when one dies, its people wait about 6 seconds.

## When Redis Streams are better

- A reply that changes its last words once in a great while is acceptable. It is for most products.
- The team is small. A stream for each reply needs no owners, no takeover and no journal to replay.
- The first word has to come within 500 ms, Hello Interview's target. This design allows 2 seconds.

There's a step in between. The worker waits for one Redis copy to confirm before it shows a piece. That shrinks the gap to rare cases and leaves the rest of the design as it is.

## The second difference: when to say no

Graphics processors are the scarce part in both, and both turn people away at some point.

| | Hello Interview | Here |
| --- | --- | --- |
| Who waits | Requests stand in a queue of limited length, and workers take the next one when they have room | Nobody: one dispatcher accepts or refuses within a second (NFR3) |
| Paying users | Served first, with a part kept free for others | Accepted until the fleet is fuller |
| Limits for each person | By tokens: the prompt's size plus the longest reply allowed, with the rest given back at the end | By messages in a window (FR5) |
| Which machine | One that has this conversation cached, where possible | The same, if its wait is at most 0.6 s |

**Limits by token are the better answer.** One long prompt can cost as much as hundreds of short ones, and a count of messages can't see that. The design got message limits from its requirements. An interviewer will expect tokens.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Long conversations | Recent turns word for word, older ones as a summary | The oldest turns are left out, and the person is told (EC4) |
| Safety checks | Out of scope | Text is shown and can be withdrawn (EC2, EC3) |
| Stopping a reply | A cancel signal to the worker | Recorded, and no device shows new text after a second (FR3) |
| Chats stored in | PostgreSQL | DynamoDB, 1.1 PB over three years |

The rolling summary is worth adding to any answer. Dropping the oldest turns is simple and honest, and it makes the assistant forget.

## In an interview

Give Hello Interview's design: server-sent events, a stream for each reply, a queue with a limit, batches on the graphics processors, token budgets by plan, a cached prefix and a summary. When asked what happens if Redis fails, say what is lost and why it usually heals, then offer the confirmed copy. The journal is an answer for an interviewer who insists that shown text never changes.

## Check your understanding

1. The phone asks for everything after piece 120, and the new primary knows only 115. What can the server do, and what does the user see in each case?
2. Why does one row for each reply cost so much more than one journal for hundreds of replies?
3. A person sends ten prompts of 30,000 tokens in a minute. What does each design's limit do, and who else feels it?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/chatgpt/rfc.md), its `decisions.md` and its review ledger, for every figure, and Hello Interview's article.
- **This note's own reasoning:** the loss of both Redis and the model server. The article says that the stream isn't the lasting copy and stops there.
