# Matching rounds vs the nearest driver for Uber

Design: [uber](../design_docs/uber/rfc.md) · Compared with: Hello Interview's [Uber](https://www.hellointerview.com/learn/system-design/problem-breakdowns/uber) · Reviewed in: rounds 1 to 3 ([ledger](../design_docs/uber/review-ledger.md)) · Decided: 12/30/26, matching rounds, by the staff-engineer persona in the user's place

## The question

Riders ask for cars, and free drivers are spread over the city. Each request can take the best driver at that moment, or requests can wait a moment and be paired together.

## The two answers

| | Hello Interview: one request at a time | This design: rounds |
| --- | --- | --- |
| Unit of work | A ride, taken from a queue | All waiting rides of a city, every 2 seconds |
| Choice | Nearby drivers in ranked order, asked one after the other, 10 seconds each | The pairing with the least total drive, longest-waiting riders first |
| Positions | Redis, with its commands for places | The memory of the city's one dispatcher |
| Promise to a driver | A Redis lock that expires after 10 seconds | A database row, written before the offer is sent |
| Next driver after a silence | A durable workflow such as [Temporal](../concepts/temporal.md) | The next round |
| Time to an offer | At once | Up to 2 seconds of waiting, 5 in all at the 99th percentile |

## Where they part

Two riders, two cars, minutes of driving:

| | Car A | Car B |
| --- | --- | --- |
| Rider 1, first by a second | 2 | 3 |
| Rider 2 | 3 | 9 |

Taken in turn, rider 1 gets A and rider 2 gets B: 11 minutes of driving. Together, rider 1 gets B and rider 2 gets A: 6. Rider 1 loses a minute, and rider 2 gains six.

How often that matters depends on how scarce cars are. A simulation of 60 riders in a 10 km square:

| Free cars for each rider | Average drive, in turn | Average drive, together | Longest drive, in turn | Longest drive, together |
| --- | --- | --- | --- | --- |
| 20 | 0.8 min | 0.8 min | 1.3 min | 1.3 min |
| 4 | 1.3 | 1.2 | 2.7 | 2.4 |
| 1.5 | 2.2 | 2.0 | 6.4 | 5.0 |
| 1 | 3.9 | 3.1 | 17.3 | 9.0 |

With plenty of cars, rounds gain nothing and cost 2 seconds. At one car for each rider, pairing in turn drives a quarter more, and its unluckiest rider waits twice as long.

FR2 is what decides here. It asks for a total drive within 5% of the least possible, and no way of taking requests in turn can promise that.

**The price** is the travel-time service. A round has to know the drive time of many pairs it won't use: about 170 lookups for each pair in the biggest city, 243,000 a second in all. One request at a time needs the handful of nearest drivers.

## The second difference: the lock

Hello Interview locks a driver in Redis for the 10 seconds of an offer, and argues that so short a lock is a fair risk. NFR3 says that a driver is promised to at most one ride "whatever fails". Redis can forget a lock in a failover, and a second rider would be offered the same driver. So each promise is a row with a unique index on the driver, committed in two zones before the phone hears of it. It costs a few milliseconds and a database that takes 8,000 transactions a second. [Seat rows vs expiring locks](seat-rows-vs-expiring-locks.md) follows that failure step by step.

## When one at a time is better

- Cars are plentiful nearly always, or the product promises an offer in under 2 seconds.
- No requirement speaks about total driving. Hello Interview's asks for a match within a minute, and for one ride per driver.
- Travel times are bought by the call, and 170 a pair is too dear.
- The team has no wish to run one stateful dispatcher for each city. Workers on a queue are simpler to replace.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Fare estimate | A core requirement | An input from another service |
| Positions | 10 million drivers every 5 seconds, 2 million writes/s, and phones that report less often when slow or parked | 2 million drivers every 4 seconds, 500,000/s, at a fixed pace |
| A crowd in one place | A queue, split by region, with more workers as it grows | Work follows the free drivers, so 3,000 waiting riders cost little more than 200 |
| Cities | Data split by area, asking both sides near a border | One dispatcher for each city, and no offers across the line (EC4) |

Adaptive reporting is worth borrowing. A parked car that reports every 20 seconds instead of 4 would cut most of the 500,000 a second, though NFR4 treats 10 seconds of silence as "gone", so the phone would have to announce its pace.

## In an interview

Start with Hello Interview's answer: positions in Redis, a queue, one driver at a time, a lock with a time limit. Then offer the next step with the two-by-two example, which fits on a whiteboard, and say when it pays: "With four cars for each rider it makes no difference. In a shortage it saves a quarter of the driving." Mention the lock's failover only after that, since the interviewer may be satisfied with the lock.

## Check your understanding

1. Rounds are lengthened from 2 to 10 seconds. What improves, what gets worse, and which signed row breaks?
2. Cars are short, with one for every two riders. In what order does each answer serve riders, and can anyone starve?
3. The travel-time service slows to 2 seconds a call. What does each design do, and which one degrades less?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/uber/rfc.md) and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own simulation:** 60 riders and 60 to 1,200 cars placed at random, 0.5 minutes plus straight-line distance at 30 km/h, averages of 40 runs. "In turn" gives each rider the nearest car still free. Real streets and repeated refusals are left out.
