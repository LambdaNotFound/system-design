# Scoping interview: URL Shortener

Scoping record: design-doc/url-shortener/scoping.md

## Frame

### F1
Question: What are we trying to change or build?
Asked: 11/26/26
Answer: A distributed URL-shortener service: a user sends a URL and gets a short URL back; anyone who opens the short URL is redirected to the original URL. The same URL must always shorten to the same short URL, for every user who submits it. (11/26/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 11/26/26
Answer: A web application for any user, with no login and no auth. People who use a short URL just open it in a browser and land on the original website. (11/26/26)

### F3
Question: What does done look like, and what would you check?
Asked: 11/26/26
Answer: An RFC defensible in a 45-minute system-design interview, plus a Rust crate that supports FR3. (11/26/26)

### F4
Question: Anything that must or must not be used?
Asked: 11/26/26
Answer: The core logic engine must be implemented in Rust: long URL to short URL, and the dedup check of whether the long URL was shortened before. (11/26/26)

### F5
Question: Anything to read first, and do the v1 docs at tag `url-shortener-v1` count as prior art?
Asked: 11/26/26
Answer: Alex Xu vol. 1 ch. 8 at first, then skipped: no book is read. v1 stays out until the rounds are done; don't reference v1 for the initial design. (11/26/26)

### F6
Question: What counts as "the same URL" for FR3: byte-identical, or equal after normalization?
Asked: 11/26/26
Answer: Two URLs are the same when they are byte-identical after trimming whitespace. (11/26/26)
Revised by: F7

### F7
Question: HTTP://Example.com/a, http://example.com/a and …/a/ should be one URL. Ignore a trailing slash (RFC 3986 treats /a and /a/ as different paths)? Drop a default port? Keep the fragment? Normalize the query?
Options: trailing slash: ignore it, costs a wrong redirect where a site serves different pages for /a and /a/; or merge only the empty path. Port: drop the default, no cost; or keep it, two codes for one page. Fragment: keep it, more codes; or strip it, loses the anchor. Query: leave as is, reordered parameters get separate codes; decode unreserved characters; or sort parameters, unsafe where order matters.
Asked: 11/26/26
Answer: Ignore the trailing slash; drop the default port; keep the fragment; leave the query as is. Landed in FR4. (11/26/26)

## Round 1 of 6: Goal and core behavior

### 1.1
Question: The Problem Statement must say why doing nothing loses. Is it that users would otherwise paste the long URL, which breaks where length is limited or links don't work: SMS, print, social posts, QR codes?
Default: yes, that is the reason.
Asked: 11/26/26
Answer: Agreed: a short URL is easy to put in a QR code and to type. (11/26/26)

### 1.2
Question: The short URL is this service's domain plus a code; only its visible length is a requirement, not the alphabet or encoding. What is the longest the code may be?
Default: at most 8 characters.
Asked: 11/26/26
Answer: Agreed: the code is at most 8 characters. (11/26/26)

### 1.3
Question: Which long URLs does FR1 accept?
Default: absolute http and https URLs up to 2,048 bytes, excluding URLs on this service's own domain; anything else gets an error with a reason.
Asked: 11/26/26
Answer: 2,048 bytes seemed too large, so lower the cap; settled by 1.7. (11/26/26)
Revised by: 1.7

### 1.4
Question: What does a short URL that was never created return?
Default: 404 Not Found, never a redirect.
Asked: 11/26/26
Answer: 404 Not Found, never a redirect. (11/26/26)

### 1.5
Question: With no accounts nobody owns a link, so nobody can edit or delete one. How long does a link live?
Default: permanent: no expiry and no deletion (operator takedown is round 4).
Asked: 11/26/26
Answer: Permanent: no expiry and no deletion. (11/26/26)

### 1.6
Question: Custom aliases (a user picking their own code) clash with FR3: when a URL already has a code, which does a new submission get? Are they in scope?
Default: out of scope.
Asked: 11/26/26
Answer: Out of scope. (11/26/26)

### 1.7
Question: What is the longest long URL FR1 accepts, given that long URLs are mostly the tracking-parameter links people most want shortened?
Options: 1,024 bytes, rejects long tracking and signed links; 2,048 bytes, larger keys and more room for abuse payloads; 512 bytes, rejects a noticeable share of real marketing and search URLs.
Asked: 11/26/26
Answer: 2,048 bytes (keep). (11/26/26)

### 1.8
Question: Which HTTP redirect does opening a short URL return?
Options: 302 or 307 temporary, every click reaches the service and costs a read, but takedown and click counts stay possible; 301 or 308 permanent, browsers cache it, so a cached link can't be taken down and clicks can't be counted.
Asked: 11/26/26
Answer: 302 or 307 temporary. (11/26/26)
Revised by: 4.6

### 1.9
Question: Short URLs are typed by users (1.1). Should the 8-character code avoid look-alike characters (0/O, 1/l/I) and be case-insensitive?
Options: avoid look-alikes and ignore case, about 31 symbols so 8 characters give about 8.5e11 codes; full case-sensitive alphabet, 62 symbols and about 2.2e14 codes, but typed codes fail on O vs 0 and on case.
Asked: 11/26/26
Answer: Full case-sensitive alphabet. (11/26/26)

## Round 2 of 6: Scale and performance

### 2.1
Question: How many new long URLs are shortened per day, and at what peak over the average?
Default: 100 million a day (about 1,160 a second on average), with peak at 5 times the average.
Asked: 11/26/26
Answer: 1 million a day; peak settled by 2.9. (11/26/26)

### 2.2
Question: How many redirects per new URL? This sets the read rate.
Default: 10 reads per write: about 11,600 redirects a second on average, 58,000 at peak.
Asked: 11/26/26
Answer: Reads are not evenly spread: some URLs get far more reads than others. The service is read-heavy: 100 reads per write. (11/26/26)

### 2.3
Question: Links are permanent (FR8), so storage only grows. Over how many years must the service hold its links without a redesign?
Default: 10 years: about 365 billion links, about 180 TB at 500 bytes a row (inferred). FR6's 62^8, about 2.2e14 codes, holds them 600 times over.
Asked: 11/26/26
Answer: Retention of 1 year; withdrawn by 2.7, which keeps FR8. (11/26/26)
Revised by: 2.7

### 2.4
Question: How fast must a redirect be, measured at the service (excluding the client's network)?
Default: p99 at most 50 ms.
Asked: 11/26/26
Answer: A note on this question read "permanent: no expiry and no deletion", pasted from 1.5; settled by 2.8. (11/26/26)
Revised by: 2.8

### 2.5
Question: How fast must creating a short URL be, measured the same way?
Default: p99 at most 200 ms.
Asked: 11/26/26
Answer: p99 at most 200 ms. (11/26/26)

### 2.6
Question: Where are the users: one region, or worldwide?
Default: worldwide, with the latency bars above holding for a user in any region the service runs in.
Asked: 11/26/26
Answer: One region, to simplify the design. Also asked how the design would adapt to several regions (answered in the conversation, not a requirement). (11/26/26)

### 2.7
Question: A 1-year data retention (2.3) clashes with FR8, under which a short URL never expires and can't be deleted. Plan capacity for 1 year, expire links 1 year after creation, or expire them after 1 year unused?
Options: capacity for 1 year, FR8 holds and growth past year 1 is deferred; expire after creation, printed QR codes die and FR3 must handle an expired URL; expire after a year unused, every redirect writes last use on the hot path.
Asked: 11/26/26
Answer: 1 year was wrong: stay consistent with FR8, a short URL never expires and can't be deleted. (11/26/26)

### 2.8
Question: How fast must a redirect be, measured at the service?
Options: p99 at most 50 ms, hot links served from memory; at most 100 ms, a store read per click fits; at most 20 ms, effectively every redirect from cache.
Asked: 11/26/26
Answer: p99 at most 50 ms. (11/26/26)

### 2.9
Question: At 1 million new URLs a day and 100 reads per write, what is the peak over the average?
Options: 5 times, about 58 creates and 5,800 redirects a second; 10 times, about 116 creates and 11,600 redirects a second.
Asked: 11/26/26
Answer: 5 times the average. (11/26/26)


## Round 3 of 6: Failure and correctness

### 3.1
Question: FR3 promises one short URL per URL. Must that hold when two submissions of the same new URL reach different nodes at the same moment, and when a node crashes partway through a create?
Default: yes: no URL is ever given two codes, under concurrency or any single node failure.
Asked: 11/26/26
Answer: Yes: no URL is ever given two codes, under concurrency or any single node failure. (11/26/26)

### 3.2
Question: Once a create returns a short URL, may that link ever be lost?
Default: never: an acknowledged link survives the loss of any single node or disk.
Asked: 11/26/26
Answer: An acknowledged link survives the loss of any single node or disk. (11/26/26)

### 3.3
Question: How soon must a new short URL work? A replica that lags the write would answer 404 to the first clicks.
Default: from the moment the create returns: no 404 window, even when the redirect hits another node.
Asked: 11/26/26
Answer: From the moment the create returns: no 404 window. (11/26/26)

### 3.4
Question: How available must each path be, and which one gives way first?
Default: redirects 99.99% a month, creates 99.9%; when the write path is down, redirects keep working.
Asked: 11/26/26
Answer: Redirects 99.99% a month, creates 99.9%; when the write path is down, redirects keep working. (11/26/26)

### 3.5
Question: May a code ever point at a different long URL than the one it was issued for?
Default: never: a code is bound to one long URL for the life of the service.
Asked: 11/26/26
Answer: Never: a code is bound to one long URL for the life of the service. (11/26/26)

### 3.6
Question: A redirect reaches a node whose copy lacks the code (a link not yet replicated, or a code never issued), and the authoritative store can't be reached. What does the node answer, given 3.3 and 3.4?
Options: 503, retry later, never a wrong 404 but counts against the 99.99%; 404 from the local copy, always fast but a link created seconds before the outage 404s.
Asked: 11/26/26
Answer: 503, retry later. (11/26/26)
Revised by: 4.6

### 3.7
Question: Under 3.3 every request for a code that doesn't exist (typos, scanners guessing codes) reaches the authoritative store. Bound that load now, or leave it to round 4?
Options: leave to round 4, no bound until then; bound it now, a number before abuse is discussed.
Asked: 11/26/26
Answer: Bound it now; the number is asked as 4.1. (11/26/26)


## Round 4 of 6: Abuse, security, operations and the boundary

### 4.1
Question: How many requests a second for never-issued codes (typos, scanners) must the service absorb while existing links stay within NFR4?
Default: 580 a second, a tenth of NFR3's peak.
Asked: 11/26/26
Answer: 100 a second. (11/26/26)

### 4.2
Question: Links are permanent and no user can delete one (FR8). May an operator disable a link that points at phishing or malware, and what does it answer then?
Default: yes: an operator can disable a link, which then answers 410 Gone; its code is never reissued (NFR11).
Asked: 11/26/26
Answer: Yes, an operator can disable a link, which then answers 410 Gone. (11/26/26)
Revised by: 4.7

### 4.3
Question: With no accounts, what stops one client from creating links in bulk?
Default: at most 100 creates an hour per client IP address; beyond that, 429 Too Many Requests.
Asked: 11/26/26
Answer: Out of scope: for the MVP, no abuse controls or throttling. (11/26/26)

### 4.4
Question: Must the service itself be reached only over HTTPS?
Default: yes: create and redirect are served over HTTPS, and a plain-http request is redirected to https.
Asked: 11/26/26
Answer: Yes, HTTPS, and better to expose gRPC endpoints for create and resolve. (11/26/26)
Revised by: 4.6

### 4.5
Question: What must operators be able to see?
Default: request rate, error rate and p99 latency for creates and redirects, with an alert whenever NFR4, NFR5 or NFR10 is breached.
Asked: 11/26/26
Answer: Out of scope: no operator or admin experience. (11/26/26)

### 4.6
Question: FR2 needs a browser to get an HTTP 302/307 redirect, and browsers can't speak gRPC. How are the two paths exposed?
Options: gRPC create and HTTPS redirect, two protocols; both over HTTPS/REST, drops gRPC; gRPC for both behind an HTTP gateway, an extra hop on every redirect.
Asked: 11/26/26
Answer: gRPC only: endpoints to create a short URL and to get the original URL for a short URL. The HTTPS GET redirect and any web UI are out of scope. (11/26/26)

### 4.7
Question: Operator and admin experiences are out of scope (4.5), but an operator may disable a phishing link (4.2). Which holds?
Options: keep a minimal takedown, one admin path; drop takedown, a phishing link can never be stopped.
Asked: 11/26/26
Answer: Drop takedown too. (11/26/26)

### 4.8
Question: Must codes be hard to guess, so links to private documents can't be found by walking sequential codes?
Options: not guessable, random codes need a collision check or a hash on create; guessable is fine, every link is discoverable by counting.
Asked: 11/26/26
Answer: Not guessable. (11/26/26)

## Round 5 of 6: Trade-offs

### 5.1
Question: NFR14 (unguessable codes) clashes with FR6's 8-character cap at NFR6's volume: about 1 random guess in 60,000 hits a real link, so a scanner at NFR13's 100 misses a second finds one about every 10 minutes. What gives?
Options: allow up to 10 characters, about one hit every 27 days, a longer code; keep 8 and weaken NFR14 to non-sequential, private links findable by brute force; keep both, a promise the numbers can't meet.
Asked: 11/26/26
Answer: Keep 8 characters and weaken NFR14: codes are not sequential. (11/26/26)

### 5.2
Question: Equal URLs were created in different forms (http://Example.com/a, then http://example.com/a/). Which long URL does resolve return?
Options: the first submitted form, later callers get back a slightly different string; the normalized form, the trailing-slash removal can point at a different page on some sites.
Asked: 11/26/26
Answer: The normalized form. (11/26/26)

### 5.3
Question: For how many years must the service hold its links without a redesign (replaces the default of 10)?
Options: 10 years, about 3.65 billion links; 5 years, about 1.8 billion; 20 years, about 7.3 billion.
Asked: 11/26/26
Answer: 5 years. (11/26/26)

### 5.4
Question: Which whitespace does FR4 trim before comparing?
Options: ASCII only, a pasted non-breaking space fails FR5; all Unicode whitespace, a larger rule to specify and test.
Asked: 11/26/26
Answer: ASCII only. (11/26/26)


## Round 6 of 6: Walk-back

### 6.1
Question: Do the walk-back's edge cases and trade-offs (stated in the conversation) match what you want, and is there anything else, any constraint not yet said?
Asked: 11/26/26
Answer: Don't worry about edge cases for the MVP; focus on the core requirements now. Nothing else to add. The open point on whether create returns the full short URL or only the code was left to its default: the full short URL. (11/26/26)

### 6.2
Question: Scale the load up by 100× before sign-off, so the design has to be distributed rather than one primary with replicas?
Options: keep 1 million creates a day; scale NFR2, NFR3 and NFR6 by 100×.
Asked: 11/26/26
Answer: Scale by 100×: NFR2 100 million creates a day (about 1,160 a second, 5,800 at peak), NFR3 about 116,000 resolves a second and 580,000 at peak, NFR6 182.5 billion links. (11/26/26)

### 6.3
Question: C7: at 182.5 billion links, 8-character codes are about 1 in 1,200 full, so a scan at 100 guesses a second hits a real link about every 12 seconds. What gives?
Options: allow 9 characters, about 1 in 74,000; keep 8; allow 10, about 1 in 4.6 million.
Asked: 11/26/26
Answer: Allow 9 characters. (11/26/26)

### 6.4
Question: C8: should NFR13's 100 misses a second scale with reads, now 0.02% of peak?
Options: scale to 10,000 a second, 1.7% of peak as before; keep 100.
Asked: 11/26/26
Answer: Scale to 10,000 a second. (11/26/26)
