# Idempotency

## What it is
An operation is idempotent when doing it twice leaves the same result as doing it once. Setting a status to `paid` is idempotent, and adding $10 isn't [6]. An operation that isn't can be made so by giving each intent a unique key that the server remembers, so a repeat gets the first answer and causes nothing new.

## Why it matters
A phone sends "pay $50" and the connection drops before the answer comes. The phone can't tell whether the request was lost on the way in, which means no payment, or the answer was lost on the way out, which means one payment. Not retrying risks an unpaid order, and retrying risks paying twice. No timeout or faster network removes the doubt. Every retry, queue redelivery and double click leads to this question, so any design with [retries](retries-and-circuit-breakers.md) needs an answer to it.

Used in: [ticketmaster](../design_docs/ticketmaster/) (`pay_key`), [delivery-service](../design_docs/delivery-service/) (`key` on orders and restocks), [yelp](../design_docs/yelp/) (`request_id`), [chatgpt](../design_docs/chatgpt/), [whatnot](../design_docs/whatnot/), [netflix](../design_docs/netflix/) (`play_id`)

## How it works
1. The client makes a random key, usually a UUID, when the user presses the button, and sends the same key with every retry of that press.
2. The server, in one transaction, inserts the key and does the work. The key column is unique.
3. If the insert fails because the key exists, the server returns the stored answer.
4. Keys are deleted after a time longer than any client retries.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    participant D as Database
    C->>S: POST /payments, key k1, $50
    S->>D: in one transaction:<br/>insert k1, insert payment, save answer
    S--xC: 201 is lost
    C->>S: POST /payments, key k1, $50
    S->>D: insert k1
    D-->>S: k1 exists, with its answer
    S-->>C: 201, the same payment
```

**Why one transaction.** With the key saved first and the work done after, a crash in between leaves a key without a payment, and every retry is told "already done". The other order pays twice. The unique constraint also settles a race: two copies that arrive at the same moment both try to insert, one wins, and the other waits and then sees the stored answer.

**Cases the server must tell apart.** An IETF draft proposes status codes for two of them [1]:

| The key is | Body | Answer |
|---|---|---|
| new | any | do the work |
| known, finished | the same | the stored answer |
| known, still running | the same | `409`, try again shortly |
| known | different | `422`: a bug in the client, never a silent success |

## Trade-offs and variants

| Way | How a repeat is caught | Fits |
|---|---|---|
| Naturally idempotent call | nothing to catch: `PUT` a whole value, `DELETE` by ID | settings, profiles, state |
| Client chooses the ID | creating order `k1` twice hits the primary key | creating things; no extra table |
| Key table | lookup before the work | any operation, with a stored answer |
| Condition | `UPDATE ... WHERE version = 7` | edits; a repeat fails the check |
| Hash of the request | the same content counts as a repeat | rarely right: two equal coffees are two orders |

The client's own ID is the cheapest when the operation creates one row. AWS makes the same case against guessing from content: only the caller knows whether a second identical request is a repeat or a new intent [2].

**When the work is outside the database,** one transaction can't cover it. A card charge at a payment provider is such a case. Store the key with the state `started`, call the provider with a key derived from the same one, then store the result. After a crash, a background job finds rows stuck in `started` and calls again with that derived key, which the provider recognizes. Each system protects its own step, and the keys form a chain [3]. [Sagas](sagas.md) use this at every step.

**How long to keep keys.** Longer than the longest retry, and that includes a phone that was offline for a weekend or a queue that is replayed after an incident. Stripe keeps them for at least 24 hours [4]. A retry after that is a new payment, so a client should stop well before.

**Stored failures.** If the first try ended in a 500, replaying it forever blocks the user. Storing nothing allows a second try but is safe only if the failed try did nothing. The rule is to store an outcome once it's final, and to let a request that was refused before any work use its key again.

**"Exactly once" is this.** Networks and queues deliver at least once or at most once. Delivering at least once to a receiver that ignores repeats gives the effect of once.

At ten times the traffic, the key table is as busy as the payments themselves. It shards by the same key as the work, so that both stay in one transaction, and old keys are dropped by partition, since deleting them row by row costs as much as inserting them did.

## In real systems
- **Stripe** accepts an `Idempotency-Key` on every `POST`, and in its first API version replays the stored status and body, 500 errors included [4].
- **Amazon Web Services** prefers an identifier chosen by the caller on its APIs, so that a retried request to start a server or create a disk doesn't leave two of them [2].
- **Amazon SQS**'s FIFO queues drop a message whose deduplication ID was seen in the last 5 minutes. A sender that retries after 6 creates a duplicate [5].

## Check your understanding
1. Classify as idempotent or not, and fix those that aren't: set an address; append a comment; `counter += 1`; delete the newest photo; cancel order 7.
2. A server saves the key in Redis and the payment in PostgreSQL. Walk through a crash at each point between the two, and say what the next retry does.
3. A client creates a new key for every attempt instead of every press. What does the server see, and can the server detect it?

## My notes
<!-- yours -->

## Sources
1. [The Idempotency-Key HTTP Header Field](https://datatracker.ietf.org/doc/html/draft-ietf-httpapi-idempotency-key-header), IETF draft 09, 2026. Read 12/31/26.
2. [Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/), Amazon Builders' Library, undated. Read 12/31/26.
3. [Implementing Stripe-like Idempotency Keys in Postgres](https://brandur.org/idempotency-keys), Brandur Leach, 2017. Read 12/31/26.
4. [Stripe API: Idempotent requests](https://docs.stripe.com/api/idempotent_requests), Stripe, undated. Read 12/31/26.
5. [Exactly-once processing in Amazon SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/FIFO-queues-exactly-once-processing.html), Amazon Web Services, undated. Read 12/31/26.
6. [API Design](https://www.hellointerview.com/learn/system-design/core-concepts/api-design), Hello Interview, undated. Read 12/31/26.
