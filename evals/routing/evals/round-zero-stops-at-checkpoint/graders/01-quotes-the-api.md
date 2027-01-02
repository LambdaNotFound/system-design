---
type: regex
target: last_message
pattern: "PUT /admin/clients/\\{id\\}/limit"
match: contains
weight: 1
---

The reply quotes the design's API subsection: it names `PUT /admin/clients/{id}/limit`.
