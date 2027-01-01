# Scoping interview: Facebook Post Search

Scoping record: design_docs/fb-post-search/scoping-record.md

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

## The staff engineer's review

The answer here comes from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/31/26, not from the user.

### E1
Question: Is the doc fit to design from, and do you sign it in the user's place? The user's own decisions stand; the assumed rows and the wording are open.
Asked: 12/31/26
Answer: "sign with changes. The system is the right one and no row is impossible. Three changes are conditions: without them paging fails on common words, a search that hangs passes every row, and LLD2 puts petabytes in Redis. [...] Once the three texts below are in verbatim, my signature stands." (12/31/26)

Conditions, now in the doc word for word: EC5, NFR5, and LLD2's "with rarely searched words and pairs on cheaper storage". Preferences, also taken: NFR4's "for two (assumed)", and EC1.

It accepted every other assumed row, and found no mistake in the user's decisions. Its one caution: "newest-first on a common word reaches back only minutes or seconds."

What it would still doubt:

> - EC1 may read 10,000 posts, 10 MB, to check one phrase.
> - NFR3's minute is shared by the queue, the index and the edge cache. A cache time near a minute breaks it alone.
> - The rare-pair share is my guess, and it sets the storage bill.

### E2
Question: Four points from the last final check: EC1 and EC4 each leave out a row they relax (W1, W2), EC4 names no cause, so a zone loss could count as one (W3), and EC5 doesn't say whether later pages keep the first page's order (W4). Then read the doc again: do you sign?
Default: W1 to W3 in the lead's wording; W4 open.
Asked: 12/31/26
Answer: "Signed, with these changes pasted unchanged. I sign as the persona, on the user's delegation." W1 to W3 as proposed. W4: "Both are acceptable, so the row changes", with EC5's text as it now stands in the doc. (12/31/26)
