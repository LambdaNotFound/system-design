# Load balancing

## What it is
A load balancer spreads requests over several servers that can all do the same work, and stops sending to those that fail [10]. It may be a machine in the middle or a small piece of code in the client. It gives a service one address, more capacity than one server has, and the freedom to replace servers while it runs.

## Why it matters
Ten servers each take 1,000 requests a second. One develops a fault and answers every request in 1 ms with an error. A balancer that sends each request to the server with the fewest open requests sees one that is always free, and sends it nearly everything. A fault in 10% of the fleet becomes an outage for most users, and the balancer did what it was told. How a balancer decides, and what it takes for "healthy", matters more than which product it is.

Used in: [url-shortener](../design_docs/url-shortener/) (proxies that send each code to one server), [rate-limiter](../design_docs/rate-limiter/), [ticketmaster](../design_docs/ticketmaster/) (one per cell and zone), [news-feed](../design_docs/news-feed/), [yelp](../design_docs/yelp/)

## How it works
**Where it reads.** A **layer 4** balancer sees addresses and ports. It picks a server when a connection opens and passes bytes along, so it's fast and understands nothing. A **layer 7** balancer ends the connection, reads the HTTP request, and picks a server for each request, by path, header or cookie. It can retry, and it costs more work per request.

**How it picks:**

| Rule | Good for | Goes wrong when |
|---|---|---|
| Round robin, or random | short, similar requests | some requests take 100 times longer |
| Least open requests | long or uneven requests, WebSockets | a server fails fast and looks free |
| Two random choices | large fleets, many balancers | |
| Hash of a key | caches, state kept in a server | one key is very hot |

**Two random choices** means picking two servers at random and sending to the less busy one. In a simulation with 1,000 requests over 100 servers, an average of 10 each, the busiest server had 19 under plain random choice and 12 with two choices [1]. Envoy uses it by default for least-request balancing, since looking at two is nearly as good as scanning all [2]. It has a second virtue. When 50 balancers all know that server 7 is the least busy, all 50 send to it at once. Random pairs keep them from agreeing.

**Health checks.** The balancer asks each server for `/health` every few seconds and drops one after several failures in a row. With a check every 5 seconds and a limit of 3, a dead server still gets traffic for up to 15 seconds. Watching real responses (passive checks) finds trouble sooner, including the server that answers `/health` and fails everything else.

**Removing a server on purpose** has an order: mark it as leaving, stop new requests, let running ones finish, then stop it. Without that, every deploy drops requests.

## Trade-offs and variants

| Where | Example | Pick it when |
|---|---|---|
| DNS | several addresses for one name | choosing a region; too slow for failures, because clients keep old answers |
| Layer 4 | AWS Network Load Balancer | huge traffic, protocols other than HTTP |
| Layer 7 | AWS Application Load Balancer, nginx, Envoy | web traffic: routing, encryption, retries |
| In the client | gRPC, Redis Cluster | calls inside a company: no extra hop, nothing in the middle to fail |

Large sites use several: DNS to a region, layer 4 to one of many layer 7 proxies, and the proxies to services [3].

**In the client, or in the middle.** A client that picks servers itself saves a hop, about half a millisecond, and a fleet of proxies. It needs the current list of servers, and the logic in each language used. Google's gRPC guide recommends it for high traffic between trusted services, and a proxy where clients can't be trusted or updated [4].

**Long connections defeat balancing.** With gRPC or WebSockets through a layer 4 balancer, a choice made once lasts for hours. Add ten servers to a busy fleet and they sit idle, since nobody reconnects. Layer 7 balancing per request solves it for gRPC. For WebSockets, least connections helps, as does closing connections after an hour or so, at random times. Layer 7 balancers do carry WebSockets, contrary to a common claim, and AWS's supports them [5].

**Sticky sessions** tie a user to one server, so it can keep the user's state in memory. They make load uneven and lose the state when that server dies. Keeping state in a shared store lets any server answer. Hashing a key to a server is the same idea used on purpose, for [caches](consistent-hashing.md).

**When everything looks sick.** If a shared database slows down, all servers may fail their checks together, and dropping them all turns slow into down. AWS's balancer then "fails open": it sends to all of them anyway [6]. For the same reason a health check shouldn't test the database.

**The balancer itself** must not be the one machine that everything depends on. Managed ones run several per zone. Self-run ones share an address, and the others take over when one dies.

At ten times the traffic, add proxies behind a layer 4 balancer. At ten times the servers, each client holding a connection to every server is the problem: 1,000 clients times 1,000 servers is a million connections. Google has each client use a subset of 20 to 100 [7].

## In real systems
- **Google** saw the busiest server use up to twice the processor time of the least busy under round robin. Weighting servers by the load they report narrowed the gap sharply [7].
- **Google Maglev** spreads packets over many layer 4 balancers on ordinary servers, and a [consistent hash](consistent-hashing.md) lets any of them handle any packet of a connection [8].
- **AWS's Network Load Balancer** hashes addresses, ports and protocol to pick a server, and keeps it for the life of the TCP connection [9].

## Check your understanding
1. Design a rule that would have saved the service in "Why it matters" within a second, and say what it does when every server returns errors.
2. Fifty servers hold 2 million WebSocket connections, and 50 more are added. Describe the load on old and new servers an hour later, and plan the move without a storm of reconnects.
3. A deploy replaces servers one by one, and 0.5% of requests fail each time. Health checks run every 10 seconds. Where do the failures come from, and what order of steps removes them?

## My notes
<!-- yours -->

## Sources
1. A simulation run for this note: 50 rounds of 1,000 requests over 100 servers, average of the busiest server's count. Read 12/31/26.
2. [Supported load balancers](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers), Envoy project, undated. Read 12/31/26.
3. [Load Balancing at the Frontend](https://sre.google/sre-book/load-balancing-frontend/), Google SRE Book, 2016. Read 12/31/26.
4. [gRPC Load Balancing](https://grpc.io/blog/grpc-load-balancing/), gRPC project, 2017. Read 12/31/26.
5. [Listeners for your Application Load Balancers](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-listeners.html), Amazon Web Services, undated. Read 12/31/26.
6. [Health checks for Application Load Balancer target groups](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html), Amazon Web Services, undated. Read 12/31/26.
7. [Load Balancing in the Datacenter](https://sre.google/sre-book/load-balancing-datacenter/), Google SRE Book, 2016. Read 12/31/26.
8. [Maglev: A Fast and Reliable Software Network Load Balancer](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/44824.pdf), Eisenbud et al., Google, 2016. Read 12/31/26.
9. [What is a Network Load Balancer?](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/introduction.html), Amazon Web Services, undated. Read 12/31/26.
10. [Networking Essentials](https://www.hellointerview.com/learn/system-design/core-concepts/networking-essentials), Hello Interview, undated. Read 12/31/26.
