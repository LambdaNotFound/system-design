# Loop log: Delivery Service

D1 | 12/12/26 | checkpoint 1 | confirm | API, data model and request flows confirmed as quoted from R0, including REFUSED on a third failed plan or the 900 ms deadline, 504 IN_DOUBT, and strict synchronous mode
D2 | 12/12/26 | checkpoint 2 | confirm | R1 changes confirmed as quoted: quorum standbys (ANY 1 of B and C) with Patroni ttl 20, loop_wait 5, retry_timeout 5; a sent COMMIT never canceled; durable answers only, 504 IN_DOUBT on every write; slot limits with 422 DC_LIMIT and ITEM_LIMIT; step 3 as one pipelined batch
D3 | 12/12/26 | checkpoint 3 | confirm | R2 changes confirmed as quoted: a same-key retry at the deadline answers IN_DOUBT, REFUSED only when the attempt rolls back its own key row; the repeated-key rule covers every keyed write, so restocks gain KEY_REUSED; slots drawn only on a lookup miss, gaps counting against the limits
