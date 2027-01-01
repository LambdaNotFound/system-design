# Retries and circuit breakers

## What it is
Calls between machines fail, often briefly. A timeout decides how long to wait, a retry tries again, backoff with jitter decides when, and a circuit breaker stops trying for a while when the other side is clearly down [7]. Used together they hide small faults. Used carelessly, the same tools turn a small fault into an outage.

## Why it matters
A web page calls service A, which calls B, which calls C, which reads a database. Each layer tries up to 4 times. One day the database is overloaded and refuses some queries. Each user's click may now become 4 × 4 × 4 = 64 queries, sent exactly when the database can't serve even one [1]. Users reload the page and multiply it again. The database was short of 10% and is now short by a factor of many, and it stays down after the original cause is gone, because the retries alone are enough to hold it there.

Used in: [chatgpt](../design_docs/chatgpt/), [delivery-service](../design_docs/delivery-service/) (a jittered `Retry-After` on its 503s), [netflix](../design_docs/netflix/) (players try regions in turn, then back off with jitter), [whatnot](../design_docs/whatnot/)

## How it works
1. **Timeout.** Without one, a slow dependency takes every thread that calls it. Amazon starts from the delay that only 0.1% of calls exceed, and adds some room where delays are tightly grouped [2].
2. **Retry only what may succeed**: a timeout, a dropped connection, `503`, `429`. A `400` fails the same way each time. Anything that changes data must be [idempotent](idempotency.md), since a call that timed out may have worked.
3. **Back off.** Wait twice as long after each failure, up to a limit: 1, 2, 4, 8 seconds.
4. **Add jitter.** Wait a random time between zero and that value, so that clients don't return together [3].
5. **Give up** after 2 or 3 tries, and hand the error to someone who can decide.

**Worked example.** 1,000 clients fail at the same moment. The server can serve 100 a second, refuses the rest, and every client keeps trying, with waits capped at 32 seconds [4]:

| | Calls sent | Largest burst in 0.1 s, after the first | All served after |
|---|---|---|---|
| Backoff, no jitter | 5,500 | 900 | 159 s |
| Backoff, random from 0 to the limit | 4,100 | 71 | 29 s |

Without jitter the clients stay in step. They all return at second 1, 3, 7 and so on: 100 get through each time, the others double their wait, and the server is idle for 150 of the 159 seconds.

**Circuit breaker.** The caller counts recent results of one dependency.

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: over half of recent calls fail
    Open --> HalfOpen: after some seconds
    HalfOpen --> Closed: a trial call succeeds
    HalfOpen --> Open: it fails
    Closed: Closed, calls pass
    Open: Open, calls fail at once
    HalfOpen: Half open, one trial call passes
```

While open, callers get an error in microseconds, or a fallback such as yesterday's recommendations. They don't tie up threads, and the dependency gets quiet in which to recover [5].

## Trade-offs and variants
**Retry at one layer.** With three services in a chain, two should pass errors up and one should retry, usually the one closest to the failure or the user's own device. Then 64 becomes 4.

**Cap retries as a share of traffic.** A count per request doesn't protect anyone when all requests fail. A **retry budget** does: retries may add at most 10% to normal calls. During a small fault nothing changes. In an outage the extra load is 10% and not 300%. gRPC does it with tokens: a failure costs one, a success earns back a tenth, and below half the maximum, retries stop [6]. Amazon's SDK has had a similar limit since 2016 [2].

| Tool | Protects | Against | Its own risk |
|---|---|---|---|
| Timeout | the caller | slowness | too short, and it turns slow calls into failed ones |
| Retry with jitter | the user | brief, rare faults | extra load at the worst time |
| Retry budget | the dependency | retry storms | |
| Circuit breaker | both | long outages | opens for everyone when one shard is down |
| Refusing early (load shedding) | the server itself | too much work | must refuse cheaply, before doing any work |

**Breaker or budget.** A breaker adds a state that's hard to test: it opens rarely, and when it does, all traffic stops at once. Keyed too widely, one bad shard of ten closes off the nine healthy ones. Many teams start with timeouts and a retry budget, and add breakers for optional dependencies that have a real fallback.

**Deadlines beat timeouts in a chain.** If the user's page gives up after 2 seconds, work that C starts at 2.1 seconds is waste. Passing the remaining time along lets each service refuse work that can't finish in time [1].

**A second request before the first fails.** For reads, sending a copy to another server after the 95th-percentile delay, and taking whichever answers first, cuts the slowest answers for about 5% more load. It needs the same budget.

**Telling the client when.** A server knows its state better than its callers. `Retry-After` with a random spread puts the jitter under the server's control, which matters when the callers are old phone apps that nobody can update.

At ten times the clients, the same settings bring ten times the burst, and recovery becomes the hard part. A service that restarts with cold [caches](cache-stampedes.md) may need its traffic let back in over several minutes.

## In real systems
- **Google's SRE book** recommends a limit for each process, such as 60 retries a minute, retries at one level only, and a separate answer for "overloaded, don't retry" [1].
- **Hystrix**, Netflix's library for Java, made circuit breakers common. It opens when enough calls were made and the share of errors passes a limit, and after a pause lets a single request through as a test [5].
- **Most AWS SDKs** back off with jitter in their standard retry mode. In Amazon's simulation with 100 competing clients, adding jitter cut the number of calls by more than half [3].

## Check your understanding
1. A chain of four services each makes up to 3 attempts. Compute the worst load on the last, and redesign it with one retrying layer and a 10% budget.
2. Repeat the worked example's reasoning for a server that can take 1,000 a second. Is jitter still useful, and for whom?
3. A circuit breaker guards calls to a store with 20 shards, and one shard is down. Describe what users see with one breaker for the store and with one for each shard.

## My notes
<!-- yours -->

## Sources
1. [Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/), Google SRE Book, 2016. Read 12/31/26.
2. [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/), Amazon Builders' Library, undated. Read 12/31/26.
3. [Exponential Backoff and Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/), Amazon Web Services, 2015. Read 12/31/26.
4. A simulation run for this note: first wait 1 second, doubled each time, capped at 32. Read 12/31/26.
5. [Hystrix: How it Works](https://github.com/Netflix/Hystrix/wiki/How-it-Works), Netflix, undated. Read 12/31/26.
6. [gRPC Retry Design](https://github.com/grpc/proposal/blob/master/A6-client-retries.md), gRPC project, undated. Read 12/31/26.
7. [Networking Essentials](https://www.hellointerview.com/learn/system-design/core-concepts/networking-essentials), Hello Interview, undated. Read 12/31/26.
