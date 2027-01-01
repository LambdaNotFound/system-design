# Message queues

## What it is
A message queue stores work or news between the program that produces it and the one that handles it, so that they don't have to run at the same time or speed. A task queue hands each message to one worker and deletes it when done. A log, such as Kafka, keeps messages in order for days and lets every reader keep its own place.

## Why it matters
A user uploads a video, and encoding it takes 10 minutes. If the web server does it during the request, the browser times out, and a deploy in the ninth minute throws the work away. With a queue, the server stores one message, answers "processing", and any encoder picks the message up. If that encoder dies, another gets it. The same buffer hides danger. When work arrives faster than it's done, a queue doesn't fail, it only gets longer. Users wait for hours while every server reports that it's healthy.

Used in: [job-scheduler](../design_docs/job-scheduler/) (queues as rows in the same transaction as the history), [yelp](../design_docs/yelp/) (an outbox table), [whatnot](../design_docs/whatnot/) (an in-memory queue per auction); [facebook-live-comments](../design_docs/facebook-live-comments/) and [youtube](../design_docs/youtube/) considered a broker and rejected it

## How it works
1. The producer sends a message, and waits until the queue confirms that it's stored on several machines.
2. A consumer receives it. The queue hides it from others for a time, the visibility timeout (30 seconds by default in Amazon SQS [1]).
3. The consumer does the work and then acknowledges. The queue deletes the message.
4. Without an acknowledgment in time, the message becomes visible again and someone else gets it.
5. After several failed tries, it moves to a **dead-letter queue**, where a person can look at it [2].

```mermaid
sequenceDiagram
    participant P as Producer
    participant Q as Queue
    participant W1 as Worker 1
    participant W2 as Worker 2
    P->>Q: encode video 7
    Q-->>P: stored
    Q->>W1: encode video 7, hidden for 15 min
    Note over W1: finishes the work,<br/>dies before the acknowledgment
    Note over Q: 15 minutes pass
    Q->>W2: encode video 7 again
    W2->>Q: done, delete it
```

The work on video 7 was done twice. Acknowledging first would avoid that and lose the message whenever a worker dies at work. So the choice is **at most once** or **at least once**, and nearly everyone takes the second with [idempotent](idempotency.md) consumers: here, one that writes its output under the video's ID.

**Worked example: a backlog.** 100 jobs a second arrive, and 20 workers finish 6 a second each, 120 in all. A database problem stops them for 1 hour. 360,000 jobs wait. Afterwards the spare capacity is 20 a second, so catching up takes 360,000 ÷ 20 = 5 hours. A one-hour outage became six hours of lateness. With 40 workers it's 140 a second spare, and 43 minutes. The spare capacity, and not the average, sets how fast a system recovers.

## Trade-offs and variants

| | Task queue (SQS, RabbitMQ) | Log ([Kafka](kafka.md), Kinesis) |
|---|---|---|
| After reading | deleted | kept for days, readable again |
| Several independent readers | a copy of the queue for each | the same data, one position each |
| Order | loose, or within a group | strict within a partition |
| More consumers than | no limit | partitions: the rest sit idle |
| One slow message | others go around it | blocks the ones behind it in its partition |
| Pick it when | jobs: emails, encoding, webhooks | events: clicks, changes, feeds for several systems |

**Is one needed?** A queue buys time to wait, retries that survive a crash, and independence of two systems. It costs another system to run, answers that arrive later than the request, and a class of bugs around duplicates and order. Hello Interview warns against adding one only because of a few thousand writes a second, which a database takes directly [3]. And when the caller needs the result now, a queue only hides the wait.

**Order costs parallelism.** Two edits of one document must be applied in order, and edits of different documents needn't. Ordering by a key (document, account) gives both, as long as no single key is too busy for one consumer.

**Writing to a database and a queue.** These are two systems, and a crash between them leaves an order without its email, or the reverse. In the **outbox** pattern, the message is a row written in the same transaction as the order. A separate process reads new rows, sends them and marks them as sent. Duplicates are possible, and losses aren't.

**When the queue is long:**

- Alarm on the **age** of the oldest message. Length says little without the rate.
- Give urgent work its own queue, so that a million newsletter emails can't delay one password reset.
- Drop what has lost its value: a "your driver is arriving" message from 20 minutes ago.
- Process new messages first and the old ones on the side. Amazon uses this for workloads where fresh data matters most [4].
- Refuse new work at a limit. An endless queue turns overload into delay that nobody agreed to.

At ten times the rate, a task queue needs ten times the workers, and the system they write to is usually the next limit. A log needs more partitions, chosen early, because adding them later changes which partition a key belongs to.

## In real systems
- **Slack** ran 1.4 billion jobs a day on Redis, at up to 33,000 a second. A slow database once filled Redis until nothing could be added or even removed. Slack put Kafka in front as a durable buffer, with a limited rate into Redis [5].
- **Amazon SQS** standard queues deliver at least once and in roughly the right order. Its FIFO queues keep order within a group and drop duplicates sent within 5 minutes [6].
- **RabbitMQ** treats the two ends apart: consumers acknowledge messages, and brokers confirm to publishers. Automatic acknowledgment counts a message as done once it's sent, and can lose it [7].

## Check your understanding
1. In the worked example, how many workers are needed to recover from a 1-hour stop within 30 minutes, and what might prevent that from working?
2. A job takes 20 to 50 seconds, and the visibility timeout is 30. Describe what happens to the slow half, and give two fixes.
3. An order service writes the order and then sends a message. List what can be lost or doubled with that order of steps, with the reverse, and with an outbox.

## My notes
<!-- yours -->

## Sources
1. [Amazon SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html), Amazon Web Services, undated. Read 12/31/26.
2. [Using dead-letter queues in Amazon SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html), Amazon Web Services, undated. Read 12/31/26.
3. [Numbers to Know](https://www.hellointerview.com/learn/system-design/core-concepts/numbers-to-know), Hello Interview, 2026 figures. Read 12/31/26.
4. [Avoiding insurmountable queue backlogs](https://aws.amazon.com/builders-library/avoiding-insurmountable-queue-backlogs/), Amazon Builders' Library, undated. Read 12/31/26.
5. [Scaling Slack's Job Queue](https://slack.engineering/scaling-slacks-job-queue/), Slack, 2017. Read 12/31/26.
6. [Exactly-once processing in Amazon SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/FIFO-queues-exactly-once-processing.html) and [Standard queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/standard-queues.html), Amazon Web Services, undated. Read 12/31/26.
7. [Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms), RabbitMQ, undated. Read 12/31/26.
