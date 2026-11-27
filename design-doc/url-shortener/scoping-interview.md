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
Answer: open

### 2.2
Question: How many redirects per new URL? This sets the read rate.
Default: 10 reads per write: about 11,600 redirects a second on average, 58,000 at peak.
Asked: 11/26/26
Answer: open

### 2.3
Question: Links are permanent (FR8), so storage only grows. Over how many years must the service hold its links without a redesign?
Default: 10 years: about 365 billion links, about 180 TB at 500 bytes a row (inferred). FR6's 62^8, about 2.2e14 codes, holds them 600 times over.
Asked: 11/26/26
Answer: open

### 2.4
Question: How fast must a redirect be, measured at the service (excluding the client's network)?
Default: p99 at most 50 ms.
Asked: 11/26/26
Answer: open

### 2.5
Question: How fast must creating a short URL be, measured the same way?
Default: p99 at most 200 ms.
Asked: 11/26/26
Answer: open

### 2.6
Question: Where are the users: one region, or worldwide?
Default: worldwide, with the latency bars above holding for a user in any region the service runs in.
Asked: 11/26/26
Answer: open
