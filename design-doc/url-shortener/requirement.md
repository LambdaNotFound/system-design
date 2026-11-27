# Requirement doc: URL Shortener

Status: draft
Slug: url-shortener
Route: undecided
Scoping record: design-doc/url-shortener/scoping.md

## Problem Statement

Any web user, without an account, needs a short form of a long URL, because a long URL breaks where text must be short or typed by hand: an SMS, a printed page, a QR code. Pasting the long URL, the null option, fails in exactly those places. The service is distributed, and anyone who opens a short URL in a browser lands on the original website. The scale is not yet settled. Out of scope: user accounts, login and authentication; custom aliases; editing, expiring or deleting a link.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A user submits a long URL, without logging in, and the service returns a short URL for it. |
| FR2 | Opening a short URL in a browser returns a temporary redirect (302 or 307) to the long URL the short URL was created for. |
| FR3 | Every submission of equal long URLs, from any user, returns the same short URL. |
| FR4 | Two long URLs are equal when they match byte for byte after trimming leading and trailing whitespace, lowercasing the scheme and host, dropping a default port (80 for http, 443 for https) and removing a trailing slash from the path, with the path's case, the query and the fragment compared as given. |
| FR5 | The service accepts only absolute http and https URLs of at most 2,048 bytes that are not on its own domain, and rejects every other submission with an error that says why. |
| FR6 | A short URL is the service's domain followed by a case-sensitive code of at most 8 letters and digits. |
| FR7 | A request for a code that was never issued returns 404 Not Found and never redirects. |
| FR8 | A short URL never expires, and no user can edit or delete it. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Distribution.** The service runs on more than one node (assumed: the user said "distributed"; the reason and scale are not yet settled). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The core logic engine, which maps a long URL to its short URL and checks whether that long URL was shortened before, is implemented in Rust. |
