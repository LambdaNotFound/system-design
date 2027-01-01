# Requirement doc: URL Shortener

Status: signed-off 12/29/26
Slug: url-shortener
Route: design
Scoping record: design_docs/url-shortener/scoping-record.md

## Problem Statement

Anyone, with no account, needs a short form of a long URL wherever text must be short or typed by hand: an SMS, a printed page, a QR code. Without one, people paste the long URL, which doesn't fit there or is hard to type. Out of scope: user accounts, login and authentication; custom aliases; editing, expiring, deleting or disabling a link; click analytics; any web UI; abuse controls such as rate limiting or checking for harmful pages; keeping a link private from someone who guesses its code; operator tooling, dashboards and alerts; serving from more than one region; surviving the loss of that region, as an exception to every row below.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Anyone can submit a long URL through an API, with no login, and get back its short URL, which opens from the moment it is returned, wherever it is opened. |
| FR2 | Opening a short URL in a browser redirects it to the long URL it was created for. |
| FR3 | Submitting the same long URL again, by anyone, returns the same short URL, where two URLs are the same only if they match after ignoring surrounding whitespace, the case of the scheme and host, a default port, and a missing `/` right after the host. |
| FR4 | A short URL leads to the same long URL forever, also past NFR1's first 5 years: it never expires, and nobody can edit, delete or disable it. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** The service takes 100 million submitted URLs a day (5,800 a second at peak) of at most 2,048 bytes, 200 on average (assumed), serves 100 opens for each (580,000 a second at peak, most for a small share of links), and is sized for its first 5 years, up to 182.5 billion links. |
| NFR2 | **Latency.** At p99, measured at the service, an open is answered within 50 ms and a submission within 200 ms. |
| NFR3 | **Durability.** A short URL that has been returned survives the loss of any one node, disk or zone. |
| NFR4 | **Availability.** Opens are available 99.99% of each month and submissions 99.9%, and opens keep working while a zone is lost or submissions are down. |
| NFR5 | **Codes.** The code that ends a short URL has at most 9 case-sensitive letters and digits, and knowing some codes never helps anyone outside the service to find another. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Two people submit the same new long URL at the same moment: both get the same short URL, and the long URL never has two. |
| EC2 | A node fails partway through a submission: submitting the URL again returns one short URL, and the long URL never has two. |
| EC3 | Codes that were never issued are opened 10,000 times a second on top of the normal opens: each gets "not found", and real links still open within NFR2. |
| EC4 | The service can't look a code up: the reader gets "try again later", never "not found", as an exception to FR1, FR2, FR4 and EC3 that counts against NFR4. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The core logic, which maps a long URL to its short URL and checks whether that long URL was shortened before, is implemented in Rust. |
