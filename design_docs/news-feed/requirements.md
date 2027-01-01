# Requirement doc: News Feed

Status: signed-off 12/30/26
Slug: news-feed
Route: design
Scoping record: design_docs/news-feed/scoping-record.md

## Problem Statement

People open the app to see what their friends and the Pages they follow have posted; without a feed they would visit 388 authors in turn on average, for 144 new posts a day (assumed). With 2 billion people a day, 3 billion a month (assumed), and [205 million followers](https://en.wikipedia.org/wiki/List_of_most-followed_Facebook_pages) for the largest Page, copying posts into feeds costs most for the largest authors, and gathering them when a feed opens costs most for readers with the most authors (inferred). Out of scope: ranking, ads, suggested posts; Stories, Reels, Groups; likes, comments, sharing; photo and video upload; notifications, live updates; search, profile pages; editing; audience settings, blocking, muting; friend requests; accounts and sign-in; moderation, legal erasure; serving from more than one region, and surviving the region's loss.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person or a Page can publish a text post, which appears in the feeds of that person's friends or that Page's followers. |
| FR2 | A person can open their feed and page back, newest first, through the last 30 days of posts by themselves, their friends and the Pages they follow, though it may end after the 500 that were newest when it opened (assumed). |
| FR3 | Two people who have agreed elsewhere can become friends and either can end it, and a person can follow or unfollow a Page: the authors' posts, older ones included, come into or leave the feeds. |
| FR4 | An author can delete their post, which removes it from every feed. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** At peak, 930,000 pages of 20 posts and 15,000 new posts a second (assumed), 99% of pages load within 500 ms at the server, also counted separately for readers at both limits (6,000 friends, 5,000 Pages, assumed) and first pages after 30 days away. |
| NFR2 | **Freshness.** Once a post, a new friendship or a follow is confirmed, any feed opened or refreshed more than 1 minute later shows what it adds (assumed), and a person's own post is there at once. |
| NFR3 | **Removal.** Once confirmed, a delete, an unfriending or an unfollow takes effect at once in the pages loaded by the person who made it, and within 10 seconds in everyone else's (assumed). |
| NFR4 | **Durability.** Once confirmed, a post, a delete, or a change to a friendship or a follow survives the loss of any one machine or zone. |
| NFR5 | **Availability.** 99.99% of a month's feed pages load and meet NFR2, so 0.01% may not, and 99.99% of other calls succeed (assumed); if a zone is lost or cut off, calls may fail and NFR1 to NFR3 and EC2 lapse for up to 1 minute. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The fifty largest Pages, with 4.8 billion follows between them, post in the same minute at NFR1's peak, with every zone up: NFR1 to NFR3 still hold, for their posts and everyone else's. |
| EC2 | Posts arrive while someone pages back: for an hour after opening the feed (assumed), they see no post twice and miss none of FR2's posts that had reached it when it opened, except those NFR3 removes. |
| EC3 | Storing works, but a fault keeps changes from reaching the feeds in two or more zones: pages keep loading with what feeds have, as an exception to NFR2, NFR3, EC2 and NFR5's count, publishing still works, and people see their own posts and removals. |
| EC4 | A person unfriends someone and, once that is confirmed, posts: the ex-friend never sees that post, even within NFR3's 10 seconds or during EC3, unless they become friends again. |
| EC5 | A client resends a request within a day (assumed): it never takes effect twice, so no second post appears and nothing removed since comes back, and it isn't refused because an earlier try failed; the same text in a new request is a new post. |
