# Content delivery networks

## What it is
A content delivery network (CDN) is a fleet of caching servers in many cities, close to users, that answers requests in place of the site's own servers (the origin). It shortens the distance data travels and absorbs most of the traffic. Each site fills itself from the origin the first time somebody asks.

## Why it matters
Distance costs time that no faster server can buy back. New York and London are about 5,600 km apart, and light in fiber needs at least 56 ms for the round trip [1]. A new encrypted connection takes two or three round trips before the first byte. An image served from across an ocean therefore starts after 200 ms or more, and from a site 20 km away after about 10. Volume matters as much: a video watched by 1 million people at 5 Mbps is 5 Tbps, which no single data center should send.

Used in: [netflix](../design_docs/netflix/) (its own servers inside internet providers), [youtube](../design_docs/youtube/), [ticketmaster](../design_docs/ticketmaster/) (static pages), [url-shortener](../design_docs/url-shortener/) (considered and rejected: open servers still answer the misses, for $300,000 a month in fees)

## How it works
1. **Getting to a near site.** DNS returns the address of a close site, or all sites announce the same address and internet routing picks the closest (anycast).
2. **Looking up the key.** The key is normally the host, the path and chosen query parameters. Anything extra in it splits one object into many: a tracking parameter per user means that nothing is ever a hit.
3. **Hit or miss.** On a hit the site answers. On a miss it asks the next level, usually a regional site, and only that one asks the origin. This middle tier is what protects the origin: with 200 sites and no tier, one new object costs 200 origin requests, and with a tier it costs a few [2].
4. **Staying fresh.** The origin's `Cache-Control` header decides. `max-age` sets how long any cache may use the copy, `s-maxage` overrides it for shared caches, `private` forbids shared caches, and `no-store` forbids all. After that time the cache asks "has it changed since this `ETag`?", and a `304` answer renews the copy without resending it [3].

**Worked example.** An online shop serves three kinds of response:

| Response | Header | Why |
|---|---|---|
| `/app.3f9c.js`, the hash of its content in its name | `max-age=31536000` (a year) | the name changes with the content, so it never goes stale |
| `/products/42`, the same for everyone | `s-maxage=60, stale-while-revalidate=30` | prices may be a minute old, and no reader waits for the refresh [4] |
| `/cart` | `private, no-store` | one user's data must never reach another |

With 10,000 requests a second for product 42, a 60-second lifetime and one regional tier, the origin gets about one request a minute for it from each region.

## Trade-offs and variants
**Two ways to change something already cached.** Giving the new version a new name is instant and can't fail. Purging asks the CDN to drop an object everywhere, which is needed when the address can't change, such as a news page or a deleted photo. A purge is a message to hundreds of sites, and one that is cut off may miss it. Content that must disappear for legal or privacy reasons therefore needs a short lifetime, or a signed link that expires, beneath the purge. [Cache invalidation](cache-invalidation.md) follows one change through every cache.

| Variant | How content gets there | Pick it when |
|---|---|---|
| Pull | on the first miss | web pages and images: most sites, and the default |
| Push | uploaded before anyone asks | large files with predictable demand: a game release, tonight's film |
| Own servers inside providers | pushed overnight into the networks of internet providers | traffic is so large that the network bill and its capacity decide the design |

**Dynamic content gains too, without caching.** The user's connection ends at the near site, so its setup round trips are short, and the long stretch to the origin runs on connections that are already open.

**What goes wrong:**

- **One user's page served to others.** A response with personal data and no `private` marking gets cached. This is the worst CDN failure, so private should be the default and public the exception.
- **A mass miss.** A purge of everything, or a deploy that renames all files, sends all traffic to the origin at once. Purging by group and serving the old copy while refreshing prevent it ([cache stampedes](cache-stampedes.md)).
- **The CDN itself is down.** It is a single supplier in front of everything. Large sites keep a second one or a way past it, and check that the origin survives the extra load.

At ten times the traffic, a CDN is the easiest part to grow: popular objects hit more often, so the origin sees barely more. The long tail doesn't improve. Objects read once a day per site miss every time, and those belong in a regional tier only.

## In real systems
- **Cloudflare** caches by file extension. By default it doesn't cache HTML or JSON, so an API gains nothing until a rule says otherwise, and its tiered cache lets only upper-tier sites contact the origin [2][5].
- **Amazon CloudFront** sells the single middle layer as Origin Shield: all of its regional caches ask it, and it can fetch each object from the origin once [6].
- **Netflix's design in this repository** follows the third variant: files move overnight, popular titles go to many sites, and a player gets a list of servers to try [7].

## Check your understanding
1. A marketing team adds `?user=<id>` to every link of a campaign. Predict the hit rate and the origin load, and give two fixes at different layers.
2. A user deletes a photo that is cached for a day at 200 sites, and the privacy policy promises removal within 5 minutes. Design it without trusting the purge alone.
3. An API returns the same JSON to everyone for 2 seconds at 50,000 requests a second. Is a CDN worth it with so short a lifetime? Compute the origin's load with 100 sites and a tier of 5.

## My notes
<!-- yours -->

## Sources
1. [Networking Essentials](https://www.hellointerview.com/learn/system-design/core-concepts/networking-essentials) and [Caching](https://www.hellointerview.com/learn/system-design/core-concepts/caching), Hello Interview, undated. Read 12/31/26.
2. [Tiered Cache](https://developers.cloudflare.com/cache/how-to/tiered-cache/), Cloudflare, undated. Read 12/31/26.
3. [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111), IETF, 2022. Read 12/31/26.
4. [RFC 5861: HTTP Cache-Control Extensions for Stale Content](https://www.rfc-editor.org/rfc/rfc5861), IETF, 2010. Read 12/31/26.
5. [Default cache behavior](https://developers.cloudflare.com/cache/concepts/default-cache-behavior/), Cloudflare, undated. Read 12/31/26.
6. [Use Amazon CloudFront Origin Shield](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/origin-shield.html), Amazon Web Services, undated. Read 12/31/26.
7. [Netflix RFC](../design_docs/netflix/rfc.md), this repository. Read 12/31/26.
