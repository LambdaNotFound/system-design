# Scoping interview: Facebook Post Search

Scoping record: design-doc/fb-post-search/scoping.md

## Frame

### F1
Question: What are we trying to build, in one or two sentences?
Asked: 12/31/26
Answer: "for the Post Search gaps, just align with hellointerview's requirements." (12/31/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 12/31/26
Answer: as F1: the article's users, who create, like and search posts. (12/31/26)

### F3
Question: What does done look like: what would you check?
Asked: 12/31/26
Answer: as F1: the article's functional and non-functional requirements. (12/31/26)

### F4
Question: Is there anything that must or must not be used: a deadline, a tool, an existing system, an earlier decision?
Asked: 12/31/26
Answer: as F1, and earlier the same day: "if applicable i would like to use the design solution written in this website". The article rules out a ready-made search engine. (12/31/26)

### F5
Question: Besides that article, is there any page, book chapter, file or repo I should read first, or anything else I should know?
Asked: 12/31/26
Answer: "for the post, just limit to 10k posts findable". (12/31/26)

## Round 1 of 1: What the article leaves open

The user asked to align with the article, so the rounds that would have asked what it already answers are cut.

### 1.1
Question: A search finds at most 10,000 posts for a word. Which 10,000, when a person can sort by newest or by most liked?
Options: 10,000 newest and, separately, 10,000 most liked, costs a second list for every word; the 10,000 newest only, also when sorted by likes, costs old popular posts, because a common word fills its list in minutes.
Asked: 12/31/26
Answer: 10,000 newest and, separately, 10,000 most liked. (12/31/26)

### 1.2
Question: The article never mentions deleting a post. What happens in search when its author deletes one?
Options: gone from results within 1 minute, costs a check that each post still exists before it is shown; left out of scope, as in the article, costs a deleted post that can still be found.
Asked: 12/31/26
Answer: gone from results within 1 minute. (12/31/26)

## Sweep

### S1
Question: C2: may the 10,000 most liked be slightly wrong, as the article's counts that are written only on doubling make them?
Options: approximate, costs a post with 1,900 likes its place to one with 1,100; exact, costs about 20 million index writes a second.
Asked: 12/31/26
Answer: approximate is fine. (12/31/26)

### S2
Question: C3: what do searches do when a machine that holds part of the index is lost?
Options: keep working in full, costs a second copy of the index in another zone; miss results for a while, costs those words' results for up to an hour.
Asked: 12/31/26
Answer: keep working in full. (12/31/26)

### S3
Question: G1: do deleted posts still disappear within 1 minute while the index isn't being fed?
Options: yes, costs a lookup per result, which search needs anyway; no, costs up to about two hours of a deleted post still showing.
Asked: 12/31/26
Answer: yes, still within 1 minute. (12/31/26)
