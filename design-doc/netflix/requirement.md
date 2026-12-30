# Requirement doc: Netflix

Status: draft
Slug: netflix
Route: undecided
Scoping record: design-doc/netflix/scoping.md

## Problem Statement

Members press Play on TVs, phones and browsers, and in the evening peak about 50 million streams run at once (assumed), 250 Tbps in all (inferred). A cache that fetches a video when it is first asked for sends its misses across the links between networks in the busiest hour, and a failure in the system that starts plays stops every new one. Renting a CDN is rejected as a premise: at about 1.2 billion GB a day, every tenth of a cent per GB costs about $440 million a year, and the vendor would decide which files sit where (assumed). Out of scope: browsing, search and recommendations; encoding; live; ads; downloads; billing and profiles; the limit on streams per household; the insides of entitlement and DRM; choosing where to build sites; how popularity is forecast; viewing analytics.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A member can play a title that their plan, their country and its release time allow, in a version their device supports; any other Play is refused with its reason, and no key is given. |
| FR2 | While a title plays, the player lowers or raises quality as the connection changes, and moves to another server when its own fails, without the viewer doing anything. |
| FR3 | Any device on a profile can resume a title where the viewing that started last had reached, by the system's clock. |
| FR4 | The content team can submit a finished title with a release time and countries, see for each country whether it is ready, change both until release, and pull it afterwards everywhere or by country, which refuses new plays. |
| FR5 | An operator can drain a server or a site, which moves its viewers elsewhere without stopping them and sends no new ones, and return it. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | We run our own edge servers, in internet providers' networks and at internet exchanges, rather than rent a CDN. |
| LLD2 | Sign-in, entitlement (plan and country) and DRM licences are existing services the system calls. |
| LLD3 | Encoded files arrive finished in a durable store that is far from viewers and not sized to serve them, and never change once published. |
