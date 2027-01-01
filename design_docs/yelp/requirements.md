# Requirement doc: Yelp

Status: signed-off 12/29/26
Slug: yelp
Route: design
Scoping record: design_docs/yelp/scoping-record.md

## Problem Statement

Someone deciding where to go, usually on a phone and soon, needs the businesses near them that are worth going to, best first, and other people's reviews to choose by. With 100 million people a day in one country (assumed), ranking a dense city's matches at mealtimes is more work than one machine can do (inferred), and search has to stay up when review writing alone goes down, which rules out one database server for both (inferred). Out of scope: personal recommendations; searching the text of reviews; detecting fake reviews, which an outside review-checking service does; turning place names into coordinates; accounts, sign-in and proof of ownership; maps, photos, ads, bookings and messaging; owners' replies, votes on reviews, saved lists and check-ins; suggestions while typing; merging duplicate listings, so a business listed twice has its reviews split; legal requests to erase a person's data; the loss of the whole region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can search around a point, optionally filtering by category or category group, by open now, and by words that must all (except filler such as "best") appear somewhere in the name, category or description, and gets the matches within 2 km (assumed), best first, in an order that doesn't depend on who asks. |
| FR2 | A person can open a business and read its details, its rating (the plain average of the reviews everyone can see), the number of those reviews, and the reviews themselves, newest first. |
| FR3 | A person can save one review of a business, 1 to 5 stars with optional text, which counts without waiting for approval, is replaced if they save again, and can be deleted. |
| FR4 | A verified owner can add their business, change its details, close it and reopen it, and a closed business keeps its page but leaves search and takes no new reviews, as an exception to FR3. |
| FR5 | Every saved review is sent to the review-checking service, which, like a moderator, can hide it from everyone but its author or show it again, and the last decision made counts. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Speed at scale.** At a peak of 17,400 searches, 10,400 business pages and 35 review saves a second (assumed), over 10 million businesses and 2 billion reviews, 99% of searches return within 500 ms at the server, and so do 99% of those with 20,000 matches in range and 99% of those that EC3 widens (assumed). |
| NFR2 | **Ranking.** A 4.6 from 2,000 reviews at 500 m ranks above a 5.0 from one review at 500 m, a 3.0 from 2,000 at 100 m and, where EC3 reaches that far, a 4.7 from 2,000 at 20 km, and with all else equal a name that is exactly the words searched ranks higher (assumed). |
| NFR3 | **Freshness.** Search and business pages show everything as it stood at some moment in the last minute, except that authors see their own review at once, and each rating and review count equals a recount at that moment. |
| NFR4 | **Durability.** Once the system confirms a change to a review or a business, that change survives the loss of any one machine or zone. |
| NFR5 | **Availability.** If a zone is lost at peak, every call works again within 1 minute, with search back inside NFR1, and after that, or whenever saves or updates stop, search and business pages go on with old data until updates catch up, as an exception to NFR3 (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A retried request arrives late: it never undoes a newer change, and never creates a second review or a second business. |
| EC2 | One business draws 1,000 page views a second and then has 5,000 of its reviews hidden at once: its page still opens, and its rating still meets NFR3 (assumed). |
| EC3 | Fewer than 100 matches lie within 2 km: the search takes in the nearest 100, up to 40 km away, as an exception to FR1 (assumed). |
| EC4 | An author replaces a hidden review, or deletes it and posts again: it stays hidden until the review-checking service or a moderator shows it again, as an exception to FR3. |

## Amendment 12/29/26

Made on the user's instruction during the design loop, before any approval.

FR5 now reads:

| ID | Requirement |
| --- | --- |
| FR5 | Every saved review is sent to the review-checking service, which, like a moderator, can hide it from everyone but its author or show it again, and the last decision made counts, except that a decision about an older version of the text never overrides one about a newer version. |

The Problem Statement's second sentence now reads: "With 100 million people a day in one country (assumed), search has to survive losing a machine or a zone, and stay up when review writing alone goes down, which rules out one database server for both (inferred)."

Why: FR5, because the slow check of an old text could show a newer text that had already been hidden. The Problem Statement, because the ranking probe put the peak at about 8 cores on synthetic data. The load itself stays, as the user confirmed.

## Amendment 12/29/26, second

Made on the user's instruction during the design loop, before any approval.

NFR3 now reads:

| ID | Requirement |
| --- | --- |
| NFR3 | **Freshness.** Search and business pages show everything as it stood at some moment in the last minute, except that authors see their own review at once, or are told that it may be out of date, and each rating and review count equals a recount at that moment. |

Why: when the review database is slow but still saving, a business page opens with an older copy of the author's review and says so, instead of waiting for the database.

The first amendment's "about 8 cores" is about 10.2 with the corrected index, still within one 16-core machine, so its conclusion stands.
