# Requirement doc: Netflix

Status: signed-off 12/30/26
Slug: netflix
Route: design
Scoping record: design_docs/netflix/scoping-record.md

## Problem Statement

Members press Play on TVs, phones and browsers, and in the evening peak about 50 million streams run at once (assumed), 250 Tbps in all (inferred). A cache that fetches a video when it is first asked for sends its misses across the links between networks in the busiest hour, and a failure in the system that starts plays stops every new one. Renting a CDN is rejected as a premise: at about 1.2 billion GB a day, every tenth of a cent per GB costs about $440 million a year, and the vendor would decide which files sit where (assumed). Out of scope: browsing, search and recommendations; encoding; live; ads; downloads; billing and profiles; the limit on streams per household; the insides of entitlement and DRM; choosing where to build sites; how popularity is forecast; viewing analytics.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A member can play a title that their plan, their country and its release time allow, in a version their device supports; any other Play is refused with its reason, and no key is given; every start of a title or episode on a device is a Play, also after reopening the app or changing device, but an un-pause within 12 hours of the last Play is not (assumed). |
| FR2 | While a title plays, the player lowers or raises quality as the connection changes, and moves to another server when its own fails, without the viewer doing anything. |
| FR3 | Any device on a profile can resume a title from the position, at most 1 minute out of date, of the viewing that last started or un-paused, by the system's clock. |
| FR4 | The content team can submit a finished title with a release time for each country, see for each whether checked copies cover 95% of its first evening's forecast demand, change a country or its time until that release, and pull the title afterwards everywhere or by country, for good, since a title submitted again is a new title; a release goes ahead with fewer copies, as an exception to NFR2's 2 seconds and NFR3, with any shortage handled as in EC1, but waits for one full copy at a site serving the country, as an exception to NFR5. |
| FR5 | An operator can drain a server or a site, which sends it no new viewers and moves the rest within 5 minutes without stopping them, and return it; a drain is refused, and the operator told, if its load wouldn't fit elsewhere at the lowest quality (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 50 million streams at once at 5 Mbps on average, 30,000 Play calls a second (about twice the usual peak, retries included), 30,000 hours of titles (540 TB) and 3,000 given sites, where one title can be half of a site's streams (assumed). |
| NFR2 | **Speed.** 99% of Play calls are answered within 300 ms at the server, 99% of plays show a picture within 2 seconds on a current device with a steady 10 Mbps line, and 99% of viewing hours have no stall on a line that holds twice the lowest quality (assumed). |
| NFR3 | **Locality.** Across all viewers together, at least 95% of the bytes sent to players at peak come from a site inside the viewer's provider or one whose network links directly to it (assumed). |
| NFR4 | **Surviving a failure.** Losing any one server or site at peak moves its viewers within 10 seconds, without a stall for anyone holding 10 seconds of video; losing one control region leaves running streams alone, and everything else works again within 1 minute, with held-back plays cleared within another at the usual peak and positions up to 2 minutes out of date, as an exception to FR1, FR3 to FR5, NFR2 and NFR5's 1 minute; with more regions lost, only running streams, EC2 and NFR5's "never before" are promised. |
| NFR5 | **Release and pull.** A title is playable in each of its countries within 1 minute of its release time and never before, and new plays are refused within 1 minute of a pull. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Sites run out of room, for one title or for all, as when a provider's only site is down at peak: running streams keep NFR4, and quality drops first for the viewers of the sites that are down or full, then at the sites taking over; a new Play is refused only when no site the viewer can use has room for it at the lowest quality; no other site fails under the load; all as an exception to FR1, NFR2's 2 seconds and stalls, and NFR3. |
| EC2 | A control region can't reach most of all the regions, itself counted: for up to 24 hours it starts titles that were open in the viewer's country when the cut began, going by the positions, pulls and drains it knew then, and it sends every other Play to another region, or refuses it if it can reach none, as an exception to FR1, FR3 to FR5, NFR2, NFR5's 1 minute and EC5; the regions that can reach most carry on as if it were lost (assumed). |
| EC3 | The entitlement service is down: if its last answer about a member's plan was "yes" and is at most 24 hours old, a play still starts, as an exception to FR1 (assumed). |
| EC4 | A title is far more popular than forecast: EC1 may apply to it for up to 1 hour after demand passes the forecast (assumed). |
| EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, but stops 12 hours after its Play, and any new Play is refused as in NFR5 (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | We run our own edge servers, in providers' networks and at internet exchanges, rather than rent a CDN; providers with 98% of viewing link directly to a site able to hold every file, and any one site's running streams fit elsewhere at the lowest quality (assumed). |
| LLD2 | Sign-in, entitlement (the member's plan) and DRM licences are existing services, DRM is as available as Play, and a member's country is where they connect from (assumed). |
| LLD3 | Encoded files arrive finished in a durable store that is far from viewers and not sized to serve them, and never change once published. |

## Amendment 12/30/26

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**FR4.** It now reads:

| ID | Requirement |
| --- | --- |
| FR4 | The content team can submit a finished title with a release time for each country, see for each whether checked copies cover 95% of its first evening's forecast demand, change a country or its time until that release, and pull the title afterwards everywhere or by country, for good, since a title submitted again is a new title; a release goes ahead with fewer copies, as an exception to NFR2's 2 seconds and NFR3, with any shortage handled as in EC1, but waits for one full copy at a site serving the country, as an exception to NFR5, and until a second such site holds one, that title's viewers may stop if the server or site they use fails, as an exception to FR2 and NFR4. |

Why: a release may go ahead with one full copy, so a failure of that server or site leaves the title's viewers nowhere to move, which NFR4 and FR2 forbade. Waiting for a second copy would make every such release late.
