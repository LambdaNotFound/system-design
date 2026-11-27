# Scoping interview: Rate limiter for the public API

Scoping record: design-doc/rate-limiter/scoping.md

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

## Round 2 of 5: Failure behavior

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
