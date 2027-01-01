# Loop log: URL Shortener

D1 | 12/29/26 | checkpoint 1 | confirm | API, data model, request flows and both deep dives confirmed as shown
D2 | 12/29/26 | checkpoint 2 | confirm | R1 changes confirmed as quoted: codes hashed to one open server per zone with overflow at 25% over the mean, 24 servers; the 400-read cap removed, the 40 ms deadline bounds reads
D3 | 12/29/26 | checkpoint 3 | confirm | R2 changes confirmed: a managed balancer in front of eight proxies a zone, which pass on only opens over their eighth of 45,000/s a server; the user was offered a sharded Redis cache instead and kept the proxies
