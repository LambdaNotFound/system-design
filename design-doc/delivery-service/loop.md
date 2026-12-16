# Loop log: Delivery Service

D1 | 12/16/26 | checkpoint 1 | confirm | API, data model and request flows confirmed as quoted from R0: CockroachDB across three zones, guarded decrements with REFUSED on a third miss or the 900 ms deadline, 504 IN_DOUBT, copies failing STALE at 29 s; deep dives on the Order Transaction and the Copy
D2 | 12/16/26 | checkpoint 2 | confirm | R1 changes confirmed as quoted: one guarded take statement per attempt with the order insert, a miss or a 40001 deadlock restarting the transaction (no savepoint), at most three attempts; 5 ms hold and 200 orders/s per cell; three query nodes, one per zone; dcs table moved to the Appendix
