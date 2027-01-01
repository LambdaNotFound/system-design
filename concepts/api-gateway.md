# API gateway

## What it is
An API gateway is a server that stands between clients and a company's services and is the one address that clients know. Its main job is routing: `/orders/*` goes to the order service and `/users/*` to the user service. Because every request passes through it, it also takes over work that each service would otherwise repeat, such as checking credentials and limiting rates.

## Why it matters
A mobile app talks directly to 12 services. Each has its own address, its own sign-in code and its own rate limit, and two have a small bug in the token check. When a team splits the order service in two, the app needs a new release, and old versions on users' phones keep calling the old address for a year. With a gateway, the app knows one address, the check exists once, and the split is a change of a routing table. The price is one more hop on every request, and one more thing whose failure stops everything.

Used in: [rate-limiter](../design_docs/rate-limiter/) (gateways ask the limiter before passing a request on), [facebook-live-comments](../design_docs/facebook-live-comments/), [google-docs](../design_docs/google-docs/) and [whatnot](../design_docs/whatnot/) (gateways that hold the open connections)

## How it works
One request, `GET /orders/7`, step by step, with typical times:

| Step | What happens | Takes |
|---|---|---|
| 1 | End the encrypted connection | part of connecting |
| 2 | Match the path, here to `order-service`; otherwise `404` | microseconds |
| 3 | Check the [token](api-authentication.md)'s signature with a cached public key; otherwise `401` | 0.1 ms |
| 4 | Ask the rate limiter about user 42; otherwise `429` | 1 ms |
| 5 | Forward to a healthy server, with a user ID header and a request ID | 0.5 ms and the service's time |
| 6 | Write a log line and a timing, and return the answer | microseconds |

About 2 ms on top of a service that takes 20. Requests refused in steps 2 to 4 never reach a service, which is the point during an attack.

The gateway keeps no state of its own. Its routes and keys are configuration that every copy loads, and counts for rate limits live in a shared store or approximately in each copy. So it scales by adding copies behind a [load balancer](load-balancing.md).

**Worked example: sizing.** A peak of 50,000 requests a second, 5 KB in and out together, is 250 MB/s, or 2 Gbps. If one gateway server handles 10,000 a second, five carry the load. With three zones and one of them lost, the other two must still hold five, so it takes three in each, nine in total.

## Trade-offs and variants
**What belongs in it.** Work that is the same for every service and needs no business knowledge: encryption, routing, identity, rate limits, request size limits, logging. "May this user cancel this order?" stays in the service, which has the data. A gateway that grows business rules becomes a program that all teams must change and nobody owns.

| | Load balancer (layer 7) | API gateway | Service mesh |
|---|---|---|---|
| Stands between | clients and copies of one service | clients and all services | services and each other |
| Knows | paths and server health | users, keys, quotas, versions | service identities |
| Example | AWS ALB, nginx | AWS API Gateway, Kong, Apigee | Istio with Envoy |

The line between the first two is thin, since a layer 7 balancer also routes by path. With a few services and sign-in handled in a shared library, a load balancer is enough.

**Combining calls.** A gateway can answer one request from a phone by calling three services. Microsoft's guide lists this as one of its three uses, next to routing and taking over shared work [1]. It saves the phone round trips and pulls knowledge of screens into the gateway. **Backends for frontends** is the cleaner form: one small service for mobile, one for the web, each owned by the team that builds the screens [2].

**Managed or self-run.** AWS API Gateway needs no servers, charges by request, and limits accounts to a default rate with a token bucket, past which callers get `429` [3]. Its HTTP APIs allow bodies of up to 10 MB [4]. At a few thousand requests a second the bill usually beats an engineer's time, and at 50,000 it usually doesn't. Large files should go around any gateway, straight to object storage with a signed link.

**Failure.** It's in front of everything, so it needs copies in every zone, and its configuration is the likelier danger: one wrong route takes down all services at once. Roll out changes to one copy first. It should also keep working on its last good configuration when the system that distributes it is down. If the rate limiter doesn't answer, letting requests through is the normal choice, and if the credential check can't run, refusing is.

**In an interview,** Hello Interview's advice is to draw it, say "routing, authentication, rate limiting", and move on, because it's rarely where the problem is [5].

At ten times the traffic, adding copies works until per-request calls to shared stores (the limiter, a session store) become the limit. Local checks replace them: signed tokens, and rate limits counted in each copy.

## In real systems
- **Netflix's Zuul** is a gateway built as a chain of filters that can be changed while it runs, used for authentication, routing, load shedding and more [6].
- **AWS API Gateway** checks signed tokens itself, and keeps the issuer's public key for up to two hours, so a key change needs an overlap [7].
- **The rate limiter in this repository** is called by gateways, and has 24 machines of its own so that the counts are shared [8].

## Check your understanding
1. A gateway adds a user ID header after checking the token. An attacker sends a request that already has that header. What must the gateway do, and what must the services do?
2. The store behind the rate limiter slows from 1 ms to 500 ms. Trace what happens to all traffic, and name two settings that contain it.
3. A company has three services and one web app. Argue for and against a gateway, and name the event that would change the answer.

## My notes
<!-- yours -->

## Sources
1. [Use API gateways in microservices](https://learn.microsoft.com/en-us/azure/architecture/microservices/design/gateway), Microsoft, undated. Read 12/31/26.
2. [Backends for Frontends pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/backends-for-frontends), Microsoft, undated. Read 12/31/26.
3. [Throttle requests to REST APIs in API Gateway](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-request-throttling.html), Amazon Web Services, undated. Read 12/31/26.
4. [Quotas for HTTP APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-quotas.html), Amazon Web Services, undated. Read 12/31/26.
5. [API Gateway](https://www.hellointerview.com/learn/system-design/deep-dives/api-gateway), Hello Interview, undated. Read 12/31/26.
6. [Zuul wiki](https://github.com/Netflix/zuul/wiki), Netflix, undated. Read 12/31/26.
7. [JWT authorizers for HTTP APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html), Amazon Web Services, undated. Read 12/31/26.
8. [Rate limiter RFC](../design_docs/rate-limiter/rfc.md), this repository. Read 12/31/26.
