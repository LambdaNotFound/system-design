# Scoping interview: Rate limiter for the public API

Scoping record: design_docs/rate-limiter/scoping-record.md

## Frame

### F1
Question: What are we trying to change or build?
Asked: 11/09/26
Answer: A per-client rate limiter in front of the public API. (11/09/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 11/09/26
Answer: API clients; the on-call operators. (11/09/26)

### F3
Question: What does done look like?
Asked: 11/09/26
Answer: A client over its limit gets 429s and nobody else slows down. (11/09/26)

### F4
Question: Anything that must or must not be used?
Asked: 11/09/26
Answer: No new datastore beyond Redis, which we already run. (11/09/26)

### F5
Question: Anything I should read first?
Asked: 11/09/26
Answer: Nothing. (11/09/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: Has one client actually exhausted the database pool, and how did operators find out?
Default: it has happened, and operators saw only latency alerts.
Asked: 11/09/26
Answer: 1: yes, twice; latency alerts only (11/09/26)

### 1.2
Question: What does a client over its limit get back?
Default: HTTP 429 with a `Retry-After` header.
Asked: 11/09/26
Answer: 2: yes (11/09/26)

### 1.3
Question: Who changes a client's limit, and may that need a deploy?
Default: an operator, with no deploy.
Asked: 11/09/26
Answer: 3: yes (11/09/26)

### 1.4
Question: Out of scope: billing by usage, and limits on internal service-to-service calls?
Default: both out.
Asked: 11/09/26
Answer: 4: yes (11/09/26)

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: If the store is down, fail open or fail closed?
Default: open.
Asked: 11/09/26
Answer: 1: open (11/09/26)

### 2.2
Question: How much latency may the limiter add to a request?
Default: at most 2 ms at p99.
Asked: 11/09/26
Answer: 2: yes (11/09/26)

### 2.3
Question: How much traffic, across how many clients?
Default: 20,000 requests per second across 5,000 clients.
Asked: 11/09/26
Answer: 3: skip it, assume something plausible (11/09/26)

### 2.4
Question: How far over its limit may a client get in any minute?
Default: 5%.
Asked: 11/09/26
Answer: 4: yes (11/09/26)

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: Failing open (2.1) means an over-limit client is not rejected while the store is down (FR1). Fail open and alert, or fail closed?
Options: fail open and alert, costs over-limit traffic during the outage; fail closed, costs every client's requests.
Asked: 11/09/26
Answer: fail open and alert. (11/09/26)

### 3.2
Question: The doc as stated back: a per-client limit with 429 and `Retry-After`, operator-set limits, fail open with an alert. Is that right, and is there anything else?
Asked: 11/09/26
Answer: Right. Nothing else. (11/09/26)
