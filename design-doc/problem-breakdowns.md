# Problem breakdowns to cover

The goal is a design in this repository for every problem in Hello Interview's [problem breakdowns](https://www.hellointerview.com/learn/system-design/problem-breakdowns/overview): 32 on 12/31/26. The [Designs table](../README.md#designs) has each design's status; this list only says which problems have one.

**Progress:** 14 covered, 2 covered by a different problem, 1 with signed requirements, 15 to do.

## Covered

| Problem | Level | Our design | In their version, left out of ours |
|---|---|---|---|
| [Bitly](https://www.hellointerview.com/learn/system-design/problem-breakdowns/bitly) | Easy | [url-shortener](url-shortener/) | custom aliases and expiring links |
| [Yelp](https://www.hellointerview.com/learn/system-design/problem-breakdowns/yelp) | Easy | [yelp](yelp/) | searching by place name |
| [Local Delivery Service](https://www.hellointerview.com/learn/system-design/problem-breakdowns/gopuff) | Easy | [delivery-service](delivery-service/) | |
| [Ticketmaster](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster) | Medium | [ticketmaster](ticketmaster/) | searching for events, and the event page |
| [FB News Feed](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-news-feed) | Medium | [news-feed](news-feed/) | nothing, but the answer differs: see the [trade-off note](../trade-offs/gather-at-read-vs-precomputed-feeds.md) |
| [WhatsApp](https://www.hellointerview.com/learn/system-design/problem-breakdowns/whatsapp) | Medium | [whatsapp](whatsapp/) | sending media, and last seen |
| [Distributed Cache](https://www.hellointerview.com/learn/system-design/problem-breakdowns/distributed-cache) | Medium | [distributed-cache](distributed-cache/) | |
| [Rate Limiter](https://www.hellointerview.com/learn/system-design/problem-breakdowns/distributed-rate-limiter) | Medium | [rate-limiter](rate-limiter/) | |
| [YouTube](https://www.hellointerview.com/learn/system-design/problem-breakdowns/youtube) | Medium | [youtube](youtube/) | |
| [FB Live Comments](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-live-comments) | Medium | [facebook-live-comments](facebook-live-comments/) | |
| [YouTube Top K](https://www.hellointerview.com/learn/system-design/problem-breakdowns/top-k) | Hard | [youtube-top-k](youtube-top-k/) | |
| [Uber](https://www.hellointerview.com/learn/system-design/problem-breakdowns/uber) | Hard | [uber](uber/) | estimating the fare |
| [Google Docs](https://www.hellointerview.com/learn/system-design/problem-breakdowns/google-docs) | Hard | [google-docs](google-docs/) | |
| [ChatGPT](https://www.hellointerview.com/learn/system-design/problem-breakdowns/chatgpt) | Hard | [chatgpt](chatgpt/) | |

## Covered by a different problem

| Problem | Level | Our design | How the problem differs |
|---|---|---|---|
| [Online Auction](https://www.hellointerview.com/learn/system-design/problem-breakdowns/online-auction) | Medium | [whatnot](whatnot/) | theirs has millions of auctions that run for days, as on eBay; ours has live shows with seconds of bidding on one item |
| [Job Scheduler](https://www.hellointerview.com/learn/system-design/problem-breakdowns/job-scheduler) | Medium | [job-scheduler](job-scheduler/) | theirs runs short jobs at a set time or on a repeating schedule; ours runs long programs of many steps that survive crashes |

## To do

The order puts first what the designs here don't practise yet. The last column is a guess from the problem's name until its page is read for scoping.

| # | Problem | Level | What it should add |
|---|---|---|---|
| 1 | [FB Post Search](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-post-search), requirements signed in [fb-post-search](fb-post-search/) | Hard | a hand-built search index, and far more writes than reads |
| 2 | [Ad Click Aggregator](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ad-click-aggregator) | Hard | stream processing, and [totals](../concepts/rollups.md) that an invoice depends on |
| 3 | [Web Crawler](https://www.hellointerview.com/learn/system-design/problem-breakdowns/web-crawler) | Hard | a large pipeline built on queues |
| 4 | [Payment System](https://www.hellointerview.com/learn/system-design/problem-breakdowns/payment-system) | Hard | moving money once, and checking it against an outside provider |
| 5 | [Metrics Monitoring](https://www.hellointerview.com/learn/system-design/problem-breakdowns/metrics-monitoring) | Hard | time-series storage, [totals](../concepts/rollups.md) where a small error is fine, and alerts |
| 6 | [Dropbox](https://www.hellointerview.com/learn/system-design/problem-breakdowns/dropbox) | Easy | large files, and keeping devices in sync |
| 7 | [Notification System](https://www.hellointerview.com/learn/system-design/problem-breakdowns/notification-system) | Medium | sending through several outside channels |
| 8 | [Robinhood](https://www.hellointerview.com/learn/system-design/problem-breakdowns/robinhood) | Hard | live prices, and orders settled by an outside exchange |
| 9 | [LeetCode](https://www.hellointerview.com/learn/system-design/problem-breakdowns/leetcode) | Medium | running code nobody trusts |
| 10 | [Online Chess](https://www.hellointerview.com/learn/system-design/problem-breakdowns/online-chess) | Hard | pairing players, and a clock both sides accept |
| 11 | [Tinder](https://www.hellointerview.com/learn/system-design/problem-breakdowns/tinder) | Medium | two people choosing each other at the same moment |
| 12 | [Strava](https://www.hellointerview.com/learn/system-design/problem-breakdowns/strava) | Medium | recording on the phone while offline |
| 13 | [Price Tracking Service](https://www.hellointerview.com/learn/system-design/problem-breakdowns/camelcamelcamel) | Medium | watching a site that limits how often it is read; close to 3 and 7 |
| 14 | [News Aggregator](https://www.hellointerview.com/learn/system-design/problem-breakdowns/google-news) | Medium | collecting from many publishers and grouping by topic, not by who follows whom; close to 3 and the news feed |
| 15 | [Flash Sale](https://www.hellointerview.com/learn/system-design/problem-breakdowns/flash-sale) | Hard | one item and a crowd; close to Ticketmaster |
| 16 | [Instagram](https://www.hellointerview.com/learn/system-design/problem-breakdowns/instagram) | Medium | media in a feed; close to the news feed and YouTube |

The site also lists four practice questions without a breakdown, which don't count here: Food Review App, Game Leaderboard, Donations Website and GitHub Actions.

Netflix is the one finished design here that the site has no breakdown for.

## Other interview questions

Questions met in interviews, which don't count toward the 32.

| Question | Status | What it asks |
|---|---|---|
| URL shortener | covered by [url-shortener](url-shortener/) | the same URL always gets the same code, as in our FR3. It also lets links expire and filters harmful ones, which ours leaves out. [Cache invalidation](../concepts/cache-invalidation.md) works through taking a link down |
| Payroll autopay | draft requirements in [payroll-autopay](payroll-autopay/), not signed | paying 1 million people within 5 hours, each exactly once, with tax by country |
| Hotel booking | to do, known only by its title | the last room sold once, close to Ticketmaster; *System Design Interview*, vol. 2, has a chapter on it |
