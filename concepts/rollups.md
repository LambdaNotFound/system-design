# Rollups

## What it is
A rollup is a table of ready-made totals: one row for each stretch of time and each combination of labels, in place of every single event. A query then adds up a few rows where it would have read millions. The price is that questions about anything not kept in the row can't be answered any more.

## Why it matters
Cloudflare counted 6 million web requests a second for its customers' dashboards in 2018. Keeping each request for a year, at 1,630 bytes, would have taken 274 PiB, and 18.5 PiB even in a compact column store with three copies. Totals for each customer and minute made a year of history affordable [1]. Any system that shows charts over events arrives at the same point: metrics, ad clicks, views, sales.

Used in: [youtube-top-k](../design_docs/youtube-top-k/) (a count for each video and minute, and for each video and hour)

## How it works
1. **Cut time into buckets.** An event at 12:07:41 belongs to the minute 12:07, by the time in the event and not by the time it arrived.
2. **Choose the labels to keep,** for example `metric` and `region`. Bucket and labels together are the row's key.
3. **Add each event into its row.** A stream processor such as [Flink](flink.md) does it before the write, or the database does it while merging rows, as ClickHouse and Druid can [2][3].
4. **Build coarse rows from fine ones.** 60 minute rows make an hour row. Fine rows are dropped after days, coarse ones are kept for years.

**Worked example: labels decide, and time hardly does.** 10,000 servers each report 100 metrics every 10 seconds. A chart shows one metric over all servers for 30 days:

| Stored | Rows read for the chart |
|---|---|
| raw points | 2,592,000,000 |
| one row a minute for each server | 432,000,000 |
| one row an hour for each server | 7,200,000 |
| one row a minute, without the server | 43,200 |
| one row an hour, without the server | 720 |

Going from 10 seconds to a minute saves a factor of 6. Dropping the `server` label saves 10,000. The chart for one server then needs a second table that keeps the label, usually for a shorter time.

**Only some numbers can be added up later.** This is where most designs go wrong:

| Wanted | Store in the row | To combine rows |
|---|---|---|
| count, sum | the number | add |
| smallest, largest | the number | take the smaller or larger |
| average | sum and count | add both, divide at the end |
| 99th percentile | a histogram or a quantile sketch | add bucket by bucket |
| different users | a HyperLogLog sketch | merge the sketches |

An average of averages is wrong as soon as traffic is uneven. One request of 1,000 ms in the first minute and 99 of 10 ms in the second give (1,000 + 10) / 2 = 505 ms, and the true average is 19.9 ms. Percentiles are worse, because no formula repairs them: Prometheus's manual calls averaged ones "statistically nonsensical" [4]. A histogram counts how many requests fell into each range, and ranges can be added. DDSketch is built the same way, with a guaranteed relative error [5]. Users can't be added either, since someone seen in two hours is one person. A HyperLogLog in Redis estimates them within about 0.81% in at most 12 KB, and two can be merged [6].

## Trade-offs and variants
**A label with many values undoes the work.** With `user_id` or an IP address in the key, nearly every event gets its own row, and the table is as large as the raw data. Druid's manual advises few labels with few values, and a sketch in place of a label with many [3].

**How exact must it be?** The same pipeline (a [log](kafka.md), a step that adds up, a [column store](database-types.md)) serves two products with opposite needs [8]:

| | Server metrics | Ad clicks |
|---|---|---|
| A lost or doubled event | a dent in a chart | a wrong invoice |
| Needed within | seconds, for alerts | minutes, for reports |
| Percentiles and users | sketches are fine | sketches for reports, never for the bill |
| The truth | the rollup | the raw events, added up again in a batch |
| Extra step | alert rules | removing fraud, often found days later |

For money, the live rollup is a preview. The raw events stay in cheap storage, a batch job counts them again, and its result replaces the rows.

**Adding twice.** A worker adds 500 to a row, dies before it saves its position, and adds 500 again. There are two cures: save the position in the same transaction, or write finished totals that *replace* a row, one for each bucket, label and input partition, so that a repeat changes nothing ([idempotency](idempotency.md)).

**Late events** reach a minute that is already published. Either the row can still change and charts move a little, or events past a limit go to the batch job. Coarse rows must follow: an hour row built at 13:00 misses what reached 12:07 at 13:02, unless it's built again.

**Several stores by age.** A common layout keeps the last hour in [Redis](redis.md), a month in a column store, and the rest as files in object storage. A query over two days then reads two stores. The cut between them has to fall on a bucket's edge, with every minute taken from exactly one store, or the minute at the seam is counted twice or not at all.

**When not to.** A column store adds up raw rows quickly. Up to some hundreds of millions of rows, raw data with no rollup answers every question, also the ones nobody thought of. Rollups come when the same few charts are read all day, or when raw data costs too much to keep.

At ten times the events, rows grow only with buckets and labels, so storage barely moves. The work of adding grows, and is split by key, with [a layer that adds up first](scaling-writes.md) for hot keys.

## In real systems
- **Amazon CloudWatch** keeps one-minute points for 15 days, five-minute points for 63 days and hourly ones for 455 days. It gives percentiles only for metrics sent as raw values, and not for ready-made sums [7].
- **Cloudflare** first built minute, hour, day and month rows in PostgreSQL with scheduled jobs. It replaced them with ClickHouse, which takes in the raw events and builds the rollups itself. Flink was tried and couldn't keep up with one partition's share of the traffic [1].
- **Druid** rolls up as it loads, by default. Some ways of loading leave several rows for one key, so queries still have to add up [3].

## Check your understanding
1. A chart of 99th percentiles by minute is stored as one number for each minute. Someone wants the same by day. What can be done with the stored rows, and what should have been stored?
2. In the worked example, a `customer` label with 50,000 values is added to the table without servers. Estimate the rows for 30 days of minutes, and say when the label is still worth it.
3. An ad platform finds on Friday that 2% of Monday's clicks were fraud. Which tables change, and how does each change stay correct if its job runs twice?

## My notes
<!-- yours -->

## Sources
1. [HTTP Analytics for 6M requests per second using ClickHouse](https://blog.cloudflare.com/http-analytics-for-6m-requests-per-second-using-clickhouse/), Alex Bocharov, Cloudflare, 2018. Read 12/31/26.
2. [AggregatingMergeTree](https://clickhouse.com/docs/engines/table-engines/mergetree-family/aggregatingmergetree), ClickHouse, undated. Read 12/31/26.
3. [Data rollup](https://druid.apache.org/docs/latest/ingestion/rollup/), Apache Druid, undated. Read 12/31/26.
4. [Histograms and summaries](https://prometheus.io/docs/practices/histograms/), Prometheus Authors, undated. Read 12/31/26.
5. [DDSketch: A fast and fully-mergeable quantile sketch with relative-error guarantees](https://arxiv.org/abs/1908.10693), Masson, Rim and Lee, 2019, the abstract. Read 12/31/26.
6. [HyperLogLog](https://redis.io/docs/latest/develop/data-types/probabilistic/hyperloglogs/), Redis, undated. Read 12/31/26.
7. [Metrics concepts](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/cloudwatch_concepts.html), Amazon Web Services, undated. Read 12/31/26.
8. *System Design Interview*, vol. 2, ch. 5, "Metrics Monitoring and Alerting System", and ch. 6, "Ad Click Event Aggregation", for the two products. From memory.
