# Requirement doc: Facebook Post Search

Status: signed-off 12/31/26
Slug: fb-post-search
Route: design
Scoping record: design_docs/fb-post-search/scoping-record.md

## Problem Statement

People on Facebook want to find posts by the words in them, and a scan can't do it: ten years of posts is 3.6 trillion posts and 3.6 PB (assumed), and a database's ordinary index finds a value by its beginning, not by a word inside it. Without search, a post that has left a person's feed is as good as lost. Out of scope: matching a typo or a word with a similar meaning; results that depend on who searches; privacy rules, so every post is public; ranking by anything but time or likes; pictures and video; editing a post and taking back a like; results that update while they are on screen; a second region, or losing the only one.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can create a post of text, and delete their own. |
| FR2 | A person can like a post, which counts once however often they do it (assumed). |
| FR3 | A person can search for a word, in any letter case, and page through the posts that contain it. |
| FR4 | A person can search for several words, in any letter case, and page through the posts that contain them next to each other and in that order. |
| FR5 | A person can have results newest first, by the time a post was created, or most liked first, where a post may come before one with more likes only if that one has less than twice as many, by counts at most NFR3's minute old. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 1 billion people, 3.6 trillion posts of 100 words and 1 KB on average, and, on average, 10,000 new posts, 100,000 likes and 10,000 searches a second, with searches peaking at 100,000 (assumed). |
| NFR2 | **Speed.** Half of all searches are answered within 500 ms. |
| NFR3 | **Freshness.** Within 1 minute a new post is found, a deleted post is gone from results, and a like counts toward FR5's order. |
| NFR4 | **Reach.** As an exception to FR3, FR4 and NFR3, a search for one word, or for two (assumed), finds, out of all posts ever made, only the 10,000 newest that match when sorted by time and only the 10,000 most liked that match when sorted by likes, where a post may be left out for one with more than half its likes, and the place of a deleted post may stay empty. |
| NFR5 | **Availability.** 99.99% of searches in a month get, within 5 seconds, every result the other rows promise (assumed), with the time in which a machine or a zone is lost counted in, and that loss undoes no confirmed post, like or delete. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A search has three or more words: every result contains them as FR4 says, and it finds at least the matches among the 10,000 posts that NFR4 gives for the pair of neighboring words that fewest posts contain, but may miss others, as an exception to FR4 and NFR3 (assumed). |
| EC2 | Everyone searches for the same words at once, up to all 100,000 searches a second: half of those searches are still answered within 500 ms (assumed). |
| EC3 | One post gets 10,000 likes a second: every like is counted, and NFR3's minute holds for that post's likes and for everyone else's (assumed). |
| EC4 | New posts and likes stop reaching the index for up to an hour, for any reason but the loss of a machine or a zone: searches go on with what it has, deleted posts still disappear within NFR3's minute, and every post and like that was held up counts within an hour of the repair, as an exception to FR5, NFR3, NFR4, NFR5 and EC3 (assumed). |
| EC5 | New posts and likes arrive while someone pages through results: for 10 minutes after the first page, it and the later ones, which count as searches too, together show each post that NFR4 or EC1 gave at that moment exactly once, in the order of that moment or FR5's, except that one deleted since is gone within NFR3's minute and one liked since may be missing, as an exception to FR3, FR4, FR5, NFR4 and, except for deletes, NFR3 (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | No ready-made search engine, such as Elasticsearch, and no database's built-in text index. |
| LLD2 | [Hello Interview's solution](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-post-search) is the starting point, and the design leaves it only where a row here can't be met: two inverted indexes in Redis, one by time and one by likes, split by word, with rarely searched words and pairs on cheaper storage; writes through Kafka; indexed word pairs for phrases; like counts written to the index only when they double; results cached at the edge. |

## Amendment 01/01/27

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**EC1.** It now reads:

| ID | Edge case |
| --- | --- |
| EC1 | A search has three or more words: every result contains them as FR4 says, and it finds at least the matches among the 10,000 posts that NFR4 gives for the pair of neighboring words that fewest posts contain, but may miss others, and a search of more than 10 words may be refused, as an exception to FR4 and NFR3 (assumed). |

Why: each extra word adds a list to read, so without a limit no worst-case time can be given for NFR5's 5 seconds. The cost: a long quoted sentence is refused.
