# API styles

## What it is
An API style is the shape of the contract between a program that asks and one that answers. REST exposes things (orders, users) that a few standard methods act on, RPC exposes functions to call, and GraphQL exposes a graph of data from which the caller picks fields. All three usually run over HTTP.

## Why it matters
A mobile home screen needs the user's name, five orders and one product picture for each. With strict REST that is one request for the user, one for the orders and five for the products. On a phone with an 80 ms round trip, the chain of three dependent steps takes at least 240 ms before anything is complete, and most of each response is fields nobody shows. One purpose-built endpoint fixes this screen, and the next screen needs another. Inside a data center a round trip takes half a millisecond and the same chain hardly matters, which is why the best style outside isn't always the best inside.

Used in: [ticketmaster](../design_docs/ticketmaster/), [delivery-service](../design_docs/delivery-service/), [news-feed](../design_docs/news-feed/), [yelp](../design_docs/yelp/) and most other designs here (REST at the edge)

## How it works
The same question, "order 7 with its customer's name", in each style:

```text
REST     GET /v1/orders/7            -> {"id": 7, "customer_id": 42, "total": 3150, ...}
         GET /v1/customers/42        -> {"id": 42, "name": "Ana", ...}
GraphQL  POST /graphql  { order(id: 7) { total customer { name } } }
                                     -> {"order": {"total": 3150, "customer": {"name": "Ana"}}}
gRPC     OrderService.GetOrder(GetOrderRequest{id: 7})   -> Order, in binary
```

**REST.** Names are plural nouns, and the method is the verb. Parts that identify go in the path, options go in the query, and new data goes in the body. The methods carry promises that every proxy and library knows: `GET` changes nothing, and repeating `PUT` or `DELETE` has the same effect as sending it once. `POST` makes no such promise, and needs an [idempotency key](idempotency.md) where a repeat would hurt [1]. Each request carries all it needs, so any server can answer it, and responses say whether they may be [cached](caching.md) [2].

**gRPC.** A `.proto` file defines messages with numbered fields and the functions that use them. A compiler generates the client and server code. Messages are compact binary, and calls share one HTTP/2 connection. Calls may also stream in either direction and carry a deadline that passes from service to service [3].

**GraphQL.** A typed schema lists what can be asked. The server runs one small function, a resolver, per field. That causes its known trap, N+1: for 20 orders, the customer resolver runs 20 times and makes 20 queries. Batching collects the 20 IDs and makes one [4].

## Trade-offs and variants

| | REST | gRPC | GraphQL |
|---|---|---|---|
| Best for | public APIs, browsers, anything cacheable | calls between a company's own services | many client apps with different screens |
| Caching by proxies and CDNs | built in | none | needs extra work, since most requests are `POST` |
| From a browser | yes | through a translating proxy [5] | yes |
| Contract | by convention, or an OpenAPI file | the `.proto` file, checked by the compiler | the schema |
| Risk | many round trips, unused fields | harder to inspect by hand | one query can ask for a million rows |

The common answer for an interview and for most companies is REST outside and gRPC inside [6]. GraphQL earns its cost when dozens of client teams would otherwise queue for endpoints. Its server must limit depth, page sizes and total cost, because the caller writes the query [4].

**Errors.** A status code says who should act: 400s mean the caller must change something, 429 and 503 mean try later, and 500 means the server failed. The body adds a stable, machine-readable code, since clients shouldn't parse sentences. RFC 9457 gives such bodies a standard form with `type`, `title`, `status` and `detail` [7].

**Change without breaking.** Adding an optional field or a new endpoint is safe. Renaming a field, changing its meaning or making it required isn't. A version in the path (`/v1/`) is simple and visible. A version in a header keeps addresses stable. In Protocol Buffers the field number is the identity, so names may change but a number must never be reused [8].

**Resources that don't fit.** "Cancel an order" isn't a plain update: it has rules and side effects. A sub-resource such as `POST /orders/7/cancellation` states the intent, where a `PATCH` of `status` leaves the server guessing.

At ten times the traffic, chatty calls dominate the cost, and the remedies are the same in all styles: batch endpoints, [cursor pagination](pagination.md) with a hard limit, and caching of what's public. At ten times the teams, the contract matters more than the bytes, and the generated, checked schema of gRPC or GraphQL starts to pay.

## In real systems
- **GitHub** added GraphQL in 2016 because its REST API made over 60% of the requests to its database tier, partly from clients calling again and again to assemble one view [9].
- **Stripe** pins each account to the API version of its first call and converts new responses back step by step for older versions. It had made almost a hundred breaking upgrades this way by 2017 [10].
- **Google's guidelines** use resources and standard methods even for gRPC, so the two styles mix [11].

## Check your understanding
1. Design the calls for "follow a user" and "unfollow a user" in REST so that repeating either is harmless. Which methods carry that promise, and which wouldn't?
2. A partner API returns `200` with `{"error": "try again"}` under load. List what goes wrong in proxies, client libraries and dashboards.
3. A GraphQL query for 50 posts, each with 10 comments and each comment's author, makes 551 database calls. Show where the number comes from, and what it is with batching.

## My notes
<!-- yours -->

## Sources
1. [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110), IETF, 2022. Read 12/31/26.
2. [Representational State Transfer (REST)](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm), chapter 5 of Roy Fielding's dissertation, 2000. Read 12/31/26.
3. [gRPC: Core concepts](https://grpc.io/docs/what-is-grpc/core-concepts/), gRPC project, undated. Read 12/31/26.
4. [GraphQL: Performance](https://graphql.org/learn/performance/), GraphQL Foundation, undated. Read 12/31/26.
5. [gRPC-Web basics tutorial](https://grpc.io/docs/platforms/web/basics/), gRPC project, undated. Read 12/31/26.
6. [API Design](https://www.hellointerview.com/learn/system-design/core-concepts/api-design), Hello Interview, undated. Read 12/31/26.
7. [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457), IETF, 2023. Read 12/31/26.
8. [Protocol Buffers language guide](https://protobuf.dev/programming-guides/proto3/), Google, undated. Read 12/31/26.
9. [The GitHub GraphQL API](https://github.blog/developer-skills/github/the-github-graphql-api/), GitHub, 2016. Read 12/31/26.
10. [APIs as infrastructure: future-proofing Stripe with versioning](https://stripe.com/blog/api-versioning), Stripe, 2017. Read 12/31/26.
11. [AIP-121: Resource-oriented design](https://google.aip.dev/121), Google, undated. Read 12/31/26.
