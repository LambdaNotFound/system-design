# Requirement doc: Netflix

Status: draft
Slug: netflix
Route: design
Scoping record: design-doc/netflix/scoping.md

## Problem Statement

Members press Play on TVs, phones and browsers, and in the evening peak about 50 million streams run at once (assumed), 250 Tbps in all (inferred). A cache that fetches a video when it is first asked for sends its misses across the links between networks in the busiest hour, and a failure in the system that starts plays stops every new one. Renting a CDN is rejected as a premise: at about 1.2 billion GB a day, every tenth of a cent per GB costs about $440 million a year, and the vendor would decide which files sit where (assumed). Out of scope: browsing, search and recommendations; encoding; live; ads; downloads; billing and profiles; the limit on streams per household; the insides of entitlement and DRM; choosing where to build sites; how popularity is forecast; viewing analytics.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A member can play a title that their plan, their country and its release time allow, in a version their device supports; any other Play is refused with its reason, and no key is given. |
| FR2 | While a title plays, the player lowers or raises quality as the connection changes, and moves to another server when its own fails, without the viewer doing anything. |
| FR3 | Any device on a profile can resume a title within 1 minute of where the viewing last started or un-paused, by the system's clock, had reached. |
| FR4 | The content team can submit a finished title with a release time and countries, see for each country whether checked copies cover 95% of its first evening's forecast demand, change both until release, and pull it afterwards everywhere or by country; a release goes ahead with fewer copies, as an exception to NFR3, but waits for one full copy at a site serving the country, as an exception to NFR5. |
| FR5 | An operator can drain a server or a site, which sends it no new viewers and moves the rest within 5 minutes without stopping them, and return it (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 50 million streams at once at 5 Mbps on average, 30,000 Play calls a second, retries included, 30,000 hours of titles (540 TB) and 3,000 given sites, where one title can be half of a site's streams (assumed). |
| NFR2 | **Speed.** 99% of Play calls are answered within 300 ms at the server, 99% of plays show a picture within 2 seconds on a current device with a steady 10 Mbps line, and 99% of viewing hours have no stall on a line that holds twice the lowest quality (assumed). |
| NFR3 | **Locality.** At least 95% of all bytes at peak come from a site inside the viewer's provider or one whose network links directly to it (assumed). |
| NFR4 | **Surviving a failure.** Losing any one server or site at peak moves its viewers within 10 seconds, without a stall for anyone holding 10 seconds of video; losing control regions, even all, leaves running streams alone; and after losing one, new plays start again within 1 minute, the backlog clears within another, and up to 2 minutes of position may be lost, as an exception to FR3. |
| NFR5 | **Release and pull.** A title is playable in each of its countries within 1 minute of its release time and never before, and new plays are refused within 1 minute of a pull. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A provider's only site dies at peak: quality drops for its viewers first, then at the sites taking over; once the lowest quality no longer fits, new plays are refused, as an exception to FR1; no other site fails under the load. |
| EC2 | A control region is cut off from the others: it resumes from the positions it has and keeps starting titles already open, even if pulled since, as an exception to FR3 and NFR5, and sends players to another region for a title it can't confirm is open. |
| EC3 | The entitlement service is down: a plan's last "yes", up to 24 hours old, still starts a play, as an exception to FR1 (assumed). |
| EC4 | A title is far more popular than forecast: it may miss NFR3 for up to 1 hour, at lower quality. |
| EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, until 12 hours after its Play, and the next Play is refused (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | We run our own edge servers, in providers' networks and at internet exchanges, rather than rent a CDN; providers with 98% of viewing link directly to a site able to hold every file, and any one site's running streams fit elsewhere at the lowest quality (assumed). |
| LLD2 | Sign-in, entitlement (the member's plan) and DRM licences are existing services, DRM is as available as Play, and a member's country is where they connect from (assumed). |
| LLD3 | Encoded files arrive finished in a durable store that is far from viewers and not sized to serve them, and never change once published. |
