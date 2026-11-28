# Requirement doc: URL Shortener

Status: signed-off 11/26/26
Slug: url-shortener
Route: design
Scoping record: design-doc/url-shortener/scoping.md

## Problem Statement

Any user, with no account, needs a short form of a long URL wherever text must be short or typed by hand: an SMS, a printed page, a QR code. Pasting the long URL, the null option, breaks in those places. This project builds the core of a shortener: a distributed gRPC service in one region that creates a short URL for a long one and resolves a short URL back to its long URL. Out of scope: the browser-facing HTTP redirect and any web UI; serving from more than one region; user accounts, login and authentication; custom aliases; editing, expiring, deleting or disabling a link, by users or operators; abuse controls such as rate limiting; operator and admin tooling, dashboards and alerts.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A gRPC create call takes a long URL, with no login, and returns its short URL. |
| FR2 | A gRPC resolve call takes a short URL and returns the normalized form (FR4) of the long URL it was created for. |
| FR3 | Every create of equal long URLs (FR9), from any caller, returns the same short URL. |
| FR4 | A long URL's normalized form is the URL with leading and trailing ASCII whitespace (space, tab, CR and LF) trimmed, the scheme and host lowercased, a default port (80 for http, 443 for https) dropped and a trailing slash removed from the path, with the path's case, the query and the fragment left as given. |
| FR5 | Create accepts a long URL only when its normalized form (FR4) is an absolute http or https URL of at most 2,048 bytes that is not on the service's own domain, and rejects every other input with an INVALID_ARGUMENT error that says why. |
| FR6 | A short URL is the service's domain followed by a case-sensitive code of at most 9 letters and digits. |
| FR7 | Resolving a short URL whose code the service confirms was never issued returns NOT_FOUND. |
| FR8 | A short URL never expires, and nobody can edit, delete or disable it. |
| FR9 | Two long URLs are equal when their normalized forms (FR4) match byte for byte. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Distribution.** The service runs on more than one node, all in a single region. |
| NFR2 | **Write load.** The service creates 100 million short URLs a day, about 1,160 a second on average, and sustains 5 times that, about 5,800 a second, at peak. |
| NFR3 | **Read load.** The service serves 100 resolves per short URL created, about 116,000 a second on average and 580,000 at peak, when a small share of links draws most of the resolves. |
| NFR4 | **Resolve latency.** A resolve takes at most 50 ms at p99, measured at the service and excluding the client's network. |
| NFR5 | **Create latency.** A create takes at most 200 ms at p99, measured the same way. |
| NFR6 | **Capacity.** The service stores at least 182.5 billion links, 5 years of NFR2's creates, with every other NFR still holding. |
| NFR7 | **One code per URL.** No long URL is ever given two codes, also when equal URLs are submitted to different nodes at once or a node fails during a create. |
| NFR8 | **Durability.** A short URL whose create has returned survives the loss of any single node or disk. |
| NFR9 | **Read after create.** A short URL resolves from the moment its create returns, on every node, with no window in which it returns NOT_FOUND. |
| NFR10 | **Availability.** Resolves are available 99.99% of each month and creates 99.9%, every UNAVAILABLE answer (NFR12) counts as unavailable, and resolves for existing links keep working while creates are down. |
| NFR11 | **Stable codes.** A code is bound to the one long URL it was issued for, for the life of the service. |
| NFR12 | **Unknown-code answer.** A node that cannot confirm whether a code exists returns UNAVAILABLE with a retry hint, never NOT_FOUND. |
| NFR13 | **Miss load.** The service answers up to 10,000 resolves a second for short URLs whose codes were never issued, on top of NFR3's resolves, while NFR4 still holds for existing links. |
| NFR14 | **Unpredictable codes.** Without calling the service, nobody can compute a code from other issued codes or from its long URL, though random guessing may find one. |
| NFR15 | **Transport.** Both gRPC calls are served only over TLS. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The core logic engine, which maps a long URL to its short URL and checks whether that long URL was shortened before, is implemented in Rust. |
| LLD2 | The service exposes create and resolve as gRPC endpoints. |

## Amendment 11/27/26 (after approval)

**Scope.** Out of scope also: provisioning, configuring, deploying, load-testing and operating the storage cluster; its license; wiring the service to a live cluster; and deploying the service tier (its nodes, balancer and liveness settings). In scope for the store: the schema (DDL) and the `LinkStore` read and write implementation against it, with integration tests that run only when a database URL is supplied and are skipped otherwise.

**NFR2.** NFR2's 100 million creates a day count every create call, including a repeat create of an already-shortened URL (FR3). NFR6's 182.5 billion links stays the capacity floor.

**Decisions on the RFC's open questions.** These keep the RFC's current design and change no requirement: average normalized URL size stays an assumed 200 bytes (Q1); the cache hit rate and per-node rate stay assumed and unmeasured (Q2); the store keeps growing past NFR6 (Q4); NFR9 may rest on the store's clock offset bound, with clock mitigations (Q5); C6 also rules out a keyed hash, so codes stay random (Q6); FR4 stays as written, with no further edge-case rules (Q7); NFR4 is measured at the service node (Q8).

## Amendment 11/27/26 (after approval), A2

**FR4.** For http and https, the authority ends at the first `/`, `?`, `#` or `\`, so a backslash after the host starts the path and the path keeps its case, as browsers read such a URL.

**FR5.** A long URL whose normalized form holds an ASCII control byte (0x00 to 0x1F, or 0x7F) is not an absolute http or https URL, and create rejects it with INVALID_ARGUMENT.

## Amendment 11/27/26 (after approval), A3

**Scope.** The core engine (LLD1) also implements the resolve path (Work Breakdown Task 5): parsing the short URL, the per-node cache of hits, the strong read under its deadline, and the per-node strong-read limit, over the same `LinkStore` boundary as create. It is built and tested in-process, against no live store (Amendment A1).
