# Loop log: Delivery Service

D1 | 12/16/26 | checkpoint 1 | confirm | API, data model and request flows confirmed as quoted from R0: CockroachDB across three zones, guarded decrements with REFUSED on a third miss or the 900 ms deadline, 504 IN_DOUBT, copies failing STALE at 29 s; deep dives on the Order Transaction and the Copy
D2 | 12/16/26 | checkpoint 2 | confirm | R1 changes confirmed as quoted: one guarded take statement per attempt with the order insert, a miss or a 40001 deadlock restarting the transaction (no savepoint), at most three attempts; 5 ms hold and 200 orders/s per cell; three query nodes, one per zone; dcs table moved to the Appendix
D3 | 12/16/26 | review V1 pass 1 | confirm | V1.1 change to the order flow confirmed as quoted: step 3 takes one guarded statement per planned DC in dc_id order, the last with the order rows; hold 5 ms plus 0.5 ms per later DC, 59 to 200 orders/s; V1-3 and V1-4 left open
D4 | 12/16/26 | review V1 check 2 | fix | V1.2-1, V1.2-2, V1-3 and V1-4 to be fixed in pass 3, with the Store rival bullet reshaped so check_rfc.py passes; commit once it passes
D5 | 12/25/26 | review V2 pass 1 | confirm | both changes confirmed as quoted: orders kept 30 days and keys 24 hours, older orders read 404 (V2-3); an order server re-reads the DC directory at 20 s old and refuses orders at 29 s (V2-5)
