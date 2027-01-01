# API authentication

## What it is
Authentication establishes who is calling, and authorization decides what that caller may do [8]. An API does the first once, at sign-in, and then recognizes the caller on every request by something they carry: a session ID that the server looks up, a signed token that the server can check by itself, or a key given to a program.

## Why it matters
An endpoint `GET /orders/1001` checks that the caller is signed in and returns the order. A user changes the number to 1002 and reads a stranger's address. Authentication worked, and the authorization check for that one order was never written. The choice of credential has its own trap. A company that signs tokens valid for 30 days finds out on the day of a theft that it has no way to cancel one.

Used in: [netflix](../design_docs/netflix/) (a signed 12-hour grant that edge servers check without asking anyone), [ticketmaster](../design_docs/ticketmaster/) (a signed pass for a place in line), [chatgpt](../design_docs/chatgpt/) (every storage key starts with the signed-in person)

## How it works
**Session.** At sign-in the server makes a random ID of at least 64 bits, stores `id -> user, expiry`, and sends the ID in a cookie [1]. Each request looks it up. Deleting the row signs the user out at once.

**Signed token (JWT).** At sign-in an auth server writes a few facts, signs them and hands them over [7]. Any server that has the public key can check the signature without a lookup:

```json
{"iss": "auth.example.com", "sub": "user_42", "aud": "orders-api",
 "role": "customer", "exp": 1798790400}
```

The content is encoded and not encrypted, so anyone who holds the token can read it. A checker must fix the algorithm itself, and verify the signature, the expiry, the issuer and the audience. RFC 8725 lists real attacks on those who trusted the token's own header, such as one that says the algorithm is `none` [2].

**Worked example: a stolen token.** An API serves 100,000 requests a second.

| Scheme | Lookups | A stolen credential works for |
|---|---|---|
| Session, looked up each time | 100,000/s, from a cache | until it's revoked: seconds |
| Token valid for 30 days | none | up to 30 days |
| Token valid for 10 minutes, renewed with a refresh token | only renewals: about 1 per user per 10 minutes | up to 10 minutes after the refresh token is revoked |

The third is the usual compromise. The refresh token is long-lived, sent only to the auth server, and stored there so that it can be revoked. For apps that can't keep a secret, OAuth's security guide requires replacing it at every use: if an old one shows up again, somebody has a copy, and the whole chain is cancelled [3].

**Authorization** comes next, on every request and close to the data. A role check answers "may customers cancel orders?". An ownership check answers "is this order theirs?" and belongs in the query itself: `WHERE id = 1001 AND customer_id = 42`. The user ID comes from the verified credential and never from the request body.

## Trade-offs and variants

| Credential | Checked by | Revoked | Pick it when |
|---|---|---|---|
| Session cookie | a lookup in a shared store | at once | one website or app with its own backend |
| Short token and refresh token | signature, locally | within its lifetime | many services, several apps |
| API key | a lookup by its hash | at once | another company's server calls in |
| Mutual TLS | certificates on both sides | when the certificate expires, in hours | service to service |
| Signed link | signature, locally | when it expires | one object for one person: a file, a video |

**Sessions are underrated.** One lookup in a cache costs under a millisecond, and a system that already reads a cache on every request gains little by dropping this one. Signed tokens earn their place when the checker can't reach the store cheaply: in another region, in another company, or at a server inside an internet provider.

**Revoking tokens early** brings the lookup back. A short list of cancelled token IDs, pushed to all servers and kept only until they'd have expired anyway, is small enough to hold in memory.

**Where a browser keeps it.** A cookie marked `HttpOnly` can't be read by scripts, so an injected script can't steal it. Cookies are sent automatically, which allows forged requests from other sites. `SameSite` and a check of the request's origin stop those [1]. Local storage has the opposite profile, and a stolen token can be used elsewhere.

**Where to check.** An [API gateway](api-gateway.md) can verify the credential once for all services and pass on the user ID. It can't know who owns order 1001, so ownership stays in the service. Services also shouldn't trust an incoming user ID header unless only the gateway can reach them.

**Roles and beyond.** Roles cover most products. When access depends on relations ("editors of this folder may edit the files in it"), the check is a search through a graph, and needs a store of its own.

At ten times the services, the signing key is the risk: whoever has it is everyone. Keys need a name in the token (`kid`) so that old and new ones can overlap, and a change of keys should be routine before it's urgent.

## In real systems
- **GitHub**'s tokens start with a prefix such as `ghp_` and end with a checksum. Scanners can recognize a leaked one in public code, and a checksum exposes fakes without asking the database [4].
- **AWS's API Gateway** checks JWTs for its HTTP APIs and rejects bad ones before they reach a service [5].
- **Netflix's design in this repository** signs a 12-hour grant that an edge server verifies alone, so running films go on while the control region is away [6].

## Check your understanding
1. A company wants "sign out everywhere" to work within 30 seconds, with 200 servers that verify tokens locally. Give two designs, and the load of each at 100,000 requests a second.
2. A service receives `X-User-Id: 42` from its gateway and trusts it. Describe the attack, and two independent ways to stop it.
3. A support agent needs to see any customer's orders. Show how the ownership check changes without weakening it for customers.

## My notes
<!-- yours -->

## Sources
1. [Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), OWASP, undated. Read 12/31/26.
2. [RFC 8725: JSON Web Token Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725), IETF, 2020. Read 12/31/26.
3. [RFC 9700: Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700), IETF, 2025. Read 12/31/26.
4. [Behind GitHub's new authentication token formats](https://github.blog/engineering/platform-security/behind-githubs-new-authentication-token-formats/), GitHub, 2021. Read 12/31/26.
5. [JWT authorizers for HTTP APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html), Amazon Web Services, undated. Read 12/31/26.
6. [Netflix RFC](../design_docs/netflix/rfc.md), this repository. Read 12/31/26.
7. [RFC 7519: JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519), IETF, 2015. Read 12/31/26.
8. [API Design](https://www.hellointerview.com/learn/system-design/core-concepts/api-design), Hello Interview, undated. Read 12/31/26.
