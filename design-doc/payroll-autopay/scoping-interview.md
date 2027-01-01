# Scoping interview: Payroll Autopay

Scoping record: design-doc/payroll-autopay/scoping.md

## Frame

F1 and F4 carry what the user's earlier notes say, which the user hasn't confirmed here.

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/31/26
Answer: open. The notes say: a system that pays people automatically on a monthly, two-weekly or one-time schedule, takes off tax by country, and keeps a history.

### F2
Question: Who is it for, and who else is affected? Is it one company's payroll, or a product that many companies use?
Asked: 12/31/26
Answer: open

### F3
Question: What does done look like: what would you check?
Asked: 12/31/26
Answer: open

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/31/26
Answer: open. The notes choose PostgreSQL, an outbox, Kafka, and outside services for tax and for the bank. Is that fixed, or only a start?

### F5
Question: Any page, book chapter, file or repo to read first, and anything else to know before the sources are read? Hello Interview's Payment System and Job Scheduler are the closest problems.
Asked: 12/31/26
Answer: open
