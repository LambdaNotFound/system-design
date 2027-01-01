# Scoping interview: Payroll Autopay

Scoping record: design_docs/payroll-autopay/scoping-record.md

## Frame

F1 and F4 carry what the user's earlier notes say, which the user hasn't confirmed here. From 01/01/27 a staff engineer persona answers and decides for the user, who asked for it: "in the main session, you use these two skills, and you interact with the sub-agents running the staff engineer, and another agent running the system design coach, getting the feedbacks". The coach's challenges are marked as its own. The user has not read these answers.

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/31/26
Answer: A system that, on each pay date, turns every due schedule into one payment, takes off tax, and gets the bank to accept it once. Afterwards it can say who was paid, who wasn't, and why. (01/01/27)

### F2
Question: Who is it for, and who else is affected? Is it one company's payroll, or a product that many companies use?
Asked: 12/31/26
Answer: One company, 1 million people. Giving up fairness between companies leaves the depth for not paying twice. Also affected: the people paid, and the payroll team who clear stuck payments. (01/01/27)

### F3
Question: What does done look like: what would you check?
Asked: 12/31/26
Answer: Kill a worker right after the bank says yes: one transfer, shown as paid. Start the same run twice at once: one payment per schedule and pay date. Take the bank down for an hour mid-run: nothing is lost, and waiting payments are visible. After a run, due schedules equal payments created, and our paid list matches the bank's. 1 million finish in 5 hours. (01/01/27)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/31/26
Answer: LLD1 is a start, not a rule. PostgreSQL alone could probably be the queue at 56 a second (a guess), but no row forces Kafka out, so it stays. (01/01/27)

### F5
Question: Any page, book chapter, file or repo to read first, and anything else to know before the sources are read? Hello Interview's Payment System and Job Scheduler are the closest problems.
Asked: 12/31/26
Answer: Job Scheduler in this repository, and its notes on idempotency, Kafka and message queues, idempotency first. (01/01/27)

### F6
Question: What makes this hard, what would you drop, and what does the draft get wrong?
Asked: 01/01/27
Answer: Our database and the bank share no transaction, so after a timeout nobody knows if money moved: send a stable payment key, ask for the payment's state if the bank forgets keys, and hold the payment for a person if it can't say. Late over twice, so FR2 needs that exception. The draft doesn't define "paid" (the bank accepted it), doesn't say tax is saved before the bank call, has too few payments in flight for NFR1, doesn't commit the payment, its outbox row and the next pay date together, and NFR2 mostly repeats FR2. Drop approvals, currency conversion, later bank returns and dashboards. Assumed: the bank takes a key, a status lookup and 100 payments a second. (01/01/27)

## Round 1 of 4: Problem and core behavior

### 1.1
Question: What is a schedule: one person, one gross amount in one currency, one bank account, one rhythm? Can a person have several?
Default: all single, and a person may have several schedules, each paid apart.
Asked: 01/01/27
Answer: Default. One-time schedules cover bonuses. Each payment is taxed apart, and I assume the tax service handles year-to-date effects. (01/01/27)

### 1.2
Question: (from the coach) You define "paid" as "the bank accepted it", and you leave out later returns. What does the pay date promise the person: the payment is sent that day, or the money is in their account? What does your answer do to when a run must start?
Default: none; this one is yours.
Asked: 01/01/27
Answer: Money in the account on the pay date, since that's what wages mean to the person. So the run starts earlier: we send the bank the pay date, and it must accept the payment before its cutoff. Default lead is two working days (guess), set per country. We control acceptance, not arrival, so "paid" still means "the bank accepted it". The cost: schedule changes made after the run starts wait for the next pay date. (01/01/27)

### 1.3
Question: Which day is a pay date: whose time zone, and what happens on a weekend, a holiday, or the 31st of a short month?
Default: the country of the person paid; the last working day before; the last day of the month.
Asked: 01/01/27
Answer: Default, using the bank holidays of the person's country. Two additions: a monthly schedule on the 31st returns to the 31st after a short month, and a payment keeps its original pay date as its identity when the day moves, so moving it can't create a second one. (01/01/27)

### 1.4
Question: (from the coach) The bank refuses a payment for good because the account is closed, and the payroll team gets the right details a day later. FR2 and NFR2 allow one payment per schedule and pay date. How does this person get this month's wages, and what stops them being paid twice?
Default: none; this one is yours.
Asked: 01/01/27
Answer: One payment, several attempts. The payment is the wage owed and stays unique per schedule and pay date. Once the details are corrected, the team retries that same payment with the same gross, tax and net. A new attempt is allowed only when the bank has definitely refused the last one, so two can never be live. A timeout is not a refusal. (01/01/27)

### 1.5
Question: A payment is held because nobody can tell if the bank paid it. Who settles it, and what can they say: it was paid, or send it again? What stops a wrong answer from paying twice?
Default: the payroll team, either answer, with their name recorded.
Asked: 01/01/27
Answer: The payroll team, either answer, name recorded, but a name alone stops nothing. "Send again" is blocked until the bank's list covering that attempt has arrived without the payment, and a second person confirms. "It was paid" needs the bank's reference. If the bank's list is wrong, we can still pay twice; I accept that. (01/01/27)

### 1.6
Question: Walk an admin's pay day: what do they start, watch and check afterwards? Is the match with the bank's list something they do, or the system does daily?
Default: runs start by themselves; an admin may start one by hand; the system compares with the bank each day and lists the differences.
Asked: 01/01/27
Answer: Default. Runs start by themselves. The admin watches counts of paid, waiting, held and failed, then works through held and failed. The system does the daily comparison; people only handle differences. A manual start pays only what is due and unpaid. (01/01/27)

### 1.7
Question: What happens to the tax that is taken off: recorded only, or also paid to someone?
Default: recorded only; paying and filing it is out of scope.
Asked: 01/01/27
Answer: Default. (01/01/27)

### 1.8
Question: Why now, and why does doing nothing, a script run by hand, lose?
Default: a script that is run again after a crash can't say who was paid.
Asked: 01/01/27
Answer: Default, and the script forces a bad choice after a crash: rerun and risk paying twice, or stop and leave people unpaid. At 1 million payments nobody can check by hand. (01/01/27)

### 1.9
Question: (from the coach) You say PostgreSQL could probably be the queue, yet keep Kafka because "no row forces Kafka out". Which requirement needs it? If none does, how firm should LLD1 be?
Default: LLD1 says "starting point", so the design may drop a part that no row needs.
Asked: 01/01/27
Answer: None needs it. Keeping it was deference to the earlier answer, not an argument, so I change my mind: the design may drop Kafka. I'd hold firm on three parts of LLD1: the unique key, payment and work record written in one transaction, and whole-number amounts. (01/01/27)

### 1.10
Question: Out of scope as I have it: tax rules, filing and paying tax, pay from hours worked, collecting and checking bank details, currency conversion, approvals, bank returns days later, dashboards. Anything to bring back?
Default: none.
Asked: 01/01/27
Answer: One thing back, in small form. A closed account may show up as a return days after acceptance, and I was wrong to drop that entirely: we'd show "paid" to someone with no wages. The team can mark a payment returned, with the bank's reference, and retry it as in 1.4. Automatic handling of returns stays out. The rest: default. (01/01/27)

### 1.11
Question: (from the coach: stop, scope) You now have schedules, runs, tax, history, retry after a refusal, settling held payments, marking returns, a daily comparison and live counts. That is too much to design in 45 minutes, and the doc allows five functional requirements. Which are the core, and which become an edge case or go out? You dropped approvals, so does the second person in 1.5 stay?
Default: none; this one is yours.
Asked: 01/01/27
Answer: Keep: - FR1: create, change, deactivate a schedule. - FR2: pay each due payment once; late beats twice. - FR3: take off tax and store gross, tax and net. - FR4: list a person's payments, and find a run's unpaid ones by status. - FR5: retry a refused payment after correction, or settle a held one. Edge cases: - EC1: run started twice. - EC2: bank's answer lost. - EC3: bank or tax service down. - EC4: bank refuses for good. - EC5: schedule changed mid-run. Out: marking returns, live counts, the second person. The bank comparison stays as a daily check, not a feature. I'm reversing 1.10: a returned payment is repaid outside the system, and ours still says "paid". That's the cost. (01/01/27)

### 1.12
Question: A schedule is stopped, or its amount corrected, after its run began and up to two working days before the pay date, for example because the person has left. What happens to that payment? Options: it goes out as it was, which overpays people who left; it is stopped while it hasn't been sent, which needs one rule for who wins when the stop and the sending meet; or the bank is asked to recall it, which depends on the bank.
Default: stopped or changed while it hasn't been sent, and out as it was after that.
Asked: 01/01/27
Answer: Default. The payment is marked "sending" before the bank call, and a stop works only if it's recorded first. This replaces my 1.2 rule that changes wait for the next pay date. Cost: most payments go out in the first hours, so a later leaver is overpaid and the money recovered outside. (01/01/27)

## Round 2 of 4: Scale, failure and correctness

### 2.1
Question: With a lead of two working days, what does "1 million within 5 hours" still protect? 1 million in 5 hours is 56 a second, and 100 a second takes 2.8 hours. Is 5 hours a bar, or is the bar "accepted before the bank's cutoff"?
Default: none; this one is yours.
Asked: 01/01/27
Answer: The bar is the cutoff. Five hours is the normal-day target and protects the slack. Assume a start at 08:00 two working days before, and a cutoff at 17:00 one working day before (guess): 33 hours, so 28 spare. (01/01/27)

### 2.2
Question: (from the coach) You promise money in the account on the pay date, and you choose late over twice. Neither has a number. What share of payments may miss the pay date, and how long may one stay held? Does your wait for the bank's list fit inside the two-day lead?
Default: none; this one is yours.
Asked: 01/01/27
Answer: With the bank and tax service working, 99.9% are accepted before the cutoff: at most 1,000 of 1 million late, excluding definite refusals (guess). A payment still unclear after an hour is held and the team told; target, settled in one working day. It never releases itself. Under 2.4, nothing waits for the bank's list, so the lead holds. (01/01/27)

### 2.3
Question: How big does it get: payments in the largest run, schedules, years of history kept?
Default: 1 million in one run, when everyone has the same pay date; 12 million payments a year if all are monthly, 26 million if all are every two weeks; 7 years of history, so at most about 182 million payments.
Asked: 01/01/27
Answer: Default; the sums are right. If everyone also gets a bonus that day, 2 million at 100 a second takes 5.6 hours: over target, well inside the cutoff. (01/01/27)

### 2.4
Question: (from the coach) In 1.5, "send again" opens once the bank's list arrives without the payment. What if the bank takes the first request late, and it appears on the next day's list? Does "send again" use the same key or a new one, and how does that change the risk of paying twice that you accept?
Default: none; this one is yours.
Asked: 01/01/27
Answer: My 1.5 gate was wrong: absence from one day's list doesn't prove refusal. "Send again" uses the same key, so a late first request and the resend count as one. A new key is allowed only after a definite refusal. I assume the bank remembers keys for at least 7 days (guess). After that, no resend until the bank confirms the old request is dead. Remaining risk: the bank breaks its key promise or wrongly reports a refusal. The daily comparison finds that but can't prevent it. (01/01/27)

### 2.5
Question: What may be lost when a machine or a whole zone dies in the middle of a run, and how soon must the run go on?
Default: nothing recorded is lost; the run goes on by itself within minutes.
Asked: 01/01/27
Answer: Default: no recorded loss when a zone dies, and the run resumes within 5 minutes (guess). Cost: each write waits for a second zone. Losing a whole region is out. (01/01/27)

### 2.6
Question: The bank is down for an hour, then for two days. The tax service is down for the same. What does the team see, and what happens to the pay date?
Default: payments wait and go out when it is back; the team sees how many wait and is told when the pay date is at risk.
Asked: 01/01/27
Answer: Default. One hour: about 6 hours in all, fine. Two days: 48 exceeds 33, so the pay date is missed; the team is told as soon as the forecast passes the cutoff, and payments go out late. The tax service is the same: we never guess tax, so wages wait for it. (01/01/27)

### 2.7
Question: The bank answers slowly or takes only 20 payments a second that day. Who goes first, and who is told?
Default: earliest cutoff first; the team is told when the run will miss it.
Asked: 01/01/27
Answer: Default. At 20 a second, 1 million takes 13.9 hours and fits. Below about 8.4 a second (1 million / 33 hours), we miss. Within one cutoff nobody has priority. (01/01/27)

### 2.8
Question: How stale may the history, the counts and the comparison be? Is anything here allowed to be wrong?
Default: a few minutes for counts and history; amounts never.
Asked: 01/01/27
Answer: History and status: 5 minutes. Comparison: a day. Stop, retry and settle act on current state, never a stale copy. Amounts are never wrong, and an unclear payment never shows as paid. (01/01/27)

## Round 3 of 4: Security and operations

### 3.1
Question: (from the coach) Approvals and the second person are both out. One payroll admin can now create a schedule, raise an amount and settle a held payment. What limits the damage from a dishonest admin or a stolen login, and who would notice?
Default: none; this one is yours.
Asked: 01/01/27
Answer: A second admin returns, narrowly, which partly reverses 1.11. A new schedule, or a raise above 20% (guess), takes effect only once a second admin confirms it. Nobody can change or confirm their own pay. Bank details live outside, so an admin can't redirect wages. The payroll owner, who isn't an admin, gets a daily list of changes and settlements. Small raises under the limit can still get through, noticed within a day at best. Cost: a forgotten confirmation delays a raise or a first wage. Joins FR1. (01/01/27)

### 3.2
Question: (from the coach) The run never starts for one country, or skips 500 schedules. No payment exists, so nothing is waiting, held or late. Who finds out, and how long before the cutoff?
Default: none; this one is yours.
Asked: 01/01/27
Answer: A check separate from the run works out from each schedule's rhythm who is owed a payment, not from the run's records or a stored next date. It compares that with the payments created, one hour after the start and hourly until the cutoff. The on-call engineer and payroll team are told by about 09:00, 32 hours before the cutoff. The missing payments can then be created safely. If the check itself doesn't report, that alarms too. Joins NFR2. (01/01/27)

### 3.3
Question: (from the coach) An admin creates a one-time schedule today with tomorrow as its pay date. That is inside your two-day lead. What happens, and what is the admin told?
Default: none; this one is yours.
Asked: 01/01/27
Answer: Accepted if it is confirmed at least an hour (guess) before the cutoff; it's then sent at once. Otherwise it's refused, and the admin is told the earliest possible pay date. We never accept a date we can't meet. Joins FR1. (01/01/27)

### 3.4
Question: If sending again under the same key is safe, the system can do it by itself for as long as the bank remembers the key. What is then left for a person to settle under FR5, and why hold a payment after an hour instead of going on by itself?
Default: none; this one is yours.
Asked: 01/01/27
Answer: You're right: the one-hour hold was wrong. The system keeps asking and resending under the same key by itself. After an hour the team is told, but needn't act. After six days, one before the key expires (guess), it stops and holds the payment. A person is left with that case and contradictory bank answers. They record "paid" with the bank's reference, or the bank's confirmation that the old request is dead, which allows a new key and needs a second admin. Rewrites NFR3; changes FR5. (01/01/27)

### 3.5
Question: The daily comparison with the bank's list finds a payment that we show as paid and the bank doesn't have, or the reverse. Who acts, and what does the system do by itself?
Default: the payroll team is told and decides; the system changes nothing by itself.
Asked: 01/01/27
Answer: Default, with two exceptions. An unclear payment on the bank's list becomes paid automatically. A refused payment found there is locked against sending again. The team is told within a day. Joins NFR5. (01/01/27)

### 3.6
Question: A payment is refused for good, and then its schedule is deactivated or its amount changed. Can it still be sent again, and with which amounts?
Default: yes, with the amounts it has: the wage was owed for that pay date. 1.4 kept the amounts the same.
Asked: 01/01/27
Answer: Default. Sending again is always a person's choice, so for someone who wasn't owed the wage, they don't. If the amount was wrong, they use a one-time schedule instead. Cost: someone could later resend the refused one too, and the system wouldn't know both were for the same wage. (01/01/27)

### 3.7
Question: Who may see pay amounts and bank details, and what has to be recorded?
Default: only the payroll team; every view of one person's payments and every change is recorded with who and when.
Asked: 01/01/27
Answer: Default, plus: bank details are masked, amounts stay out of logs, and admins can't edit the record. The payroll owner can read it. Joins FR4. (01/01/27)

### 3.8
Question: Which of your guesses changes the design if it's wrong: the 17:00 cutoff one working day before, the start two working days before, 99.9%, seven days of key memory, or a status lookup at the bank?
Default: the bank's key and lookup: without both, no unclear payment can be resolved without a person.
Asked: 01/01/27
Answer: The key, and the default needs correcting: the key alone is enough, because resending gets the original answer. A lookup alone isn't, since "not found" may mean "not yet". Without a key, every unclear payment needs a person. A shorter memory only brings the hold forward. The cutoff and start are settings, unless the window drops near 2.8 hours; then we need more throughput. 99.9% changes no design. I'd get the key promise in the bank's contract first. (01/01/27)

## Round 4 of 4: Trade-offs and walk-back

### 4.1
Question: (from the coach: the guess to attack first) One bank, with one key promise, serves many countries. Suppose one country's bank remembers no key and 1 in 1,000 calls gives no clear answer. How many payments go to people, and does your promise still hold there? Options: one bank partner that gives the key promise everywhere, so a country without it is out; or a bank per country, each with its own promise, where one without a key is asked only once and its unclear payments wait for a person.
Default: none; this one is yours.
Asked: 01/01/27
Answer: One bank partner that gives the key promise everywhere. Without a key, 1 in 1,000 unclear means 10 held payments for 10,000 people, and 1,000 for 1 million. That alone uses the whole 0.1%, so the promise has no margin there. Cost: countries without the promise are out, and we depend on one bank. (01/01/27)

### 4.2
Question: (from the coach) The company's account is short of money, so the bank refuses a whole run. EC4 and FR5 then ask a person to send payments again one by one, after correcting bank details that were never wrong. What should happen? Options: treat it like a bank that is down, so the run pauses, the team is told and payments go on when there is money; or keep it a refusal, and let the team send a whole group again.
Default: pause, as in EC3.
Asked: 01/01/27
Answer: Pause, when the bank's reason is lack of money. That is a definite refusal, so the system can safely try one payment every few minutes (guess) and resume when one is accepted. Cost: if money comes late, wages do too. (01/01/27)

### 4.3
Question: A payment was refused, the amount was wrong, and the team paid that wage with a one-time schedule instead (3.6). Later someone sends the refused one again, and the person is paid twice for one wage. Options: accept it, and rely on the daily list of changes; let the team close a refused payment, which is final; or make sending again impossible once a one-time schedule exists for that person and date, which also blocks real bonuses.
Default: let the team close it.
Asked: 01/01/27
Answer: Default: closing is final. Cost: someone must remember to close it. If they forget, the daily list shows the second payment only after it's sent. (01/01/27)

### 4.4
Question: The second admin hasn't confirmed a new schedule or a big raise by the cutoff. Options: nothing is paid for a new one and the old amount for a raise, and both admins are told a day before; or the raise goes through unconfirmed, which empties the rule.
Default: nothing and the old amount, with the warning.
Asked: 01/01/27
Answer: Default. A new schedule confirmed too late needs a later pay date. Cost: a new joiner may be paid late. (01/01/27)

### 4.5
Question: Do two raises of 19% need confirming? Options: count raises against the last confirmed amount; or look at each raise alone, which lets many small ones add up.
Default: against the last confirmed amount.
Asked: 01/01/27
Answer: Default. Cost: several honest small raises eventually need a confirmation. (01/01/27)

### 4.6
Question: EC1 warns an hour after the start of every schedule that is owed a payment and has none. That means all 1 million payments must exist within that hour, 278 a second, before most are sent at 100 a second. Is that what you want?
Default: yes: a payment is created first and sent later, and a batch of rows is cheap to write.
Asked: 01/01/27
Answer: Yes. Cost: payments exist before they're sent, so sending must check for the changes EC5 allows. (01/01/27)

### 4.7
Question: The draft says 30 million payments a year, which is my number: 26 million if everyone is paid every two weeks, plus a few million one-time payments. Right?
Default: yes.
Asked: 01/01/27
Answer: Yes, as a guess: 210 million payments over 7 years. (01/01/27)

### 4.8
Question: (from the coach) You have five minutes to open the interview. Which three features, three qualities and two deep dives do you say aloud? Which rules in the draft would you cut first? It meets the caps by packing several rules into one row, FR1 and NFR5 most of all.
Default: none; this one is yours.
Asked: 01/01/27
Answer: - Features: manage schedules; pay each due wage once, after tax; find and fix what wasn't paid. - Qualities: late over twice; 99.9% before the cutoff; 1 million in 5 hours, surviving a crash. - Deep dives: the bank's lost answer, and a run that crashes or skips people. - Cut first: the 20% confirmation, then masking and view records, then closing refused payments. They matter in production but don't shape the design. (01/01/27)

### 4.9
Question: The walk-back: the draft as it stands says what we're building. What is wrong in it, what would you not sign, and is there anything else?
Default: none.
Asked: 01/01/27
Answer: I wouldn't sign it yet. Changes: - Problem Statement: add to out of scope "countries where the bank can't give LLD3's promise". - FR1: "a raise of more than 20% over the last confirmed amount". - FR5: add "or close it for good". - NFR2: the start is missing, and 20 a second means nothing without it. Add "in a run that starts at 08:00 two working days before the money is due", and make the cutoff "17:00 one working day before the money is due". Both are in the person's country. - NFR3: the exception covers "FR2 and NFR2". - NFR5: "payroll team" and "payroll admins" are used as if different. Say "the payroll team, who are the payroll admins". Change "never their own" to "can't change or confirm their own", and the daily list to "changes and settlements". - EC1: schedules added after the start are missed. Say "within an hour of the planned start, and hourly until the cutoff". - EC3: start with "The bank or the tax service is down or slow, or the company's account is short of money". - EC4: "refuses a payment for good, for a reason other than EC3's". - EC5: "recorded, and confirmed where FR1 asks for it, before". - LLD2: strike "an outbox": LLD1 already keeps it as the work record. Replace "a part leaves when no row needs it" with "any part no row needs may be dropped". - LLD3: "One bank serves every country and takes a key...". The other rows match what I said. My main doubt is LLD3: if the bank won't put it in a contract, NFR2 and NFR3 need rethinking. (01/01/27)

## Sweep

### S1
Question: K1, the cut (a round that only removes, which the coach asked for). In 4.8 you would cut first the 20% confirmation, then masking and view records, then closing refused payments, yet all are in the draft. FR1, FR5 and NFR5 carry most of it. Options: (a) take the confirmations out, with masking and view records, name approvals as out of scope, and keep that nobody changes their own pay and that every change is recorded; the cost is that one stolen login can raise a wage until the owner reads the daily list; (b) take out only masking and view records; (c) keep all.
Default: (a), and keep closing (4.3), which prevents a second payment for one wage.
Asked: 01/01/27
Answer: (a): none of it shapes the design. FR5 also loses its second admin: a new key needs only "the bank's reference that the old request is dead". EC5 loses "and confirmed where FR1 asks for it". Worse than you state: a stolen login can have a late one-time schedule paid before the owner reads any list. I accept that, and the RFC should say it. (01/01/27)

### S2
Question: C10, NFR1 against NFR2. Is a run worldwide, or one per country? NFR2 starts it at 08:00 in the person's country, so 1 million payments in many countries start at many hours, and the 5 hours have no start. Options: (a) one run per country and pay date, and NFR1 is the worst case, all 1 million in one run, counted from its start; (b) one run for everyone, started early enough for the earliest cutoff.
Default: (a).
Asked: 01/01/27
Answer: (a): per-country runs follow the cutoffs, but overlapping runs share the same 100 a second. NFR1: "1 million payments, even if all are in one country's run, are accepted within 5 hours of its start". (01/01/27)

### S3
Question: C11, NFR2 against NFR3. Do unclear payments count against the 99.9%? 2.2 and 4.1 say yes; NFR3 and 4.9 make them an exception. Options: (a) they count, so NFR3 excepts only FR2; (b) they don't.
Default: (a): it keeps the promise honest, and 4.1's sum assumed it.
Asked: 01/01/27
Answer: (a): excusing them would hide our riskiest failure. NFR3 excepts only FR2. (01/01/27)

### S4
Question: C12, LLD1's key. An admin moves a pay day from the 28th to the 30th after the 28th was paid, or while its payment waits. That is a new pay date, so the key allows a second wage that month. Options: (a) a schedule owes one payment for each of its periods (a month, two weeks, or the one time), whatever its pay day becomes, and the key is schedule and period; (b) a change of pay day counts only from the next period; (c) refuse the change while a payment of that period exists.
Default: (a), which changes LLD1's "pay date" to "period".
Asked: 01/01/27
Answer: (a), but it breaks in two places: - Changing monthly to two-weekly makes periods overlap. FR1: "its rhythm can't change; a new rhythm needs a new schedule". - On the 10th, moving the 28th to the 5th would skip this month. FR2: "a new pay day that can't be met in the current period counts from the next one". LLD1's key becomes schedule and period, with two-week periods counted from the first pay date. Cost: an admin who replaces a schedule mid-month can still overlap the two. (01/01/27)

### S5
Question: C13, EC3 against LLD3. A payment refused because the company's account is empty gets the same refusal for 7 days if it is sent again under its key. Options: (a) say in EC3 that such a payment goes out under a new key, which NFR3 allows after a refusal; (b) leave it to the design.
Default: (a), in a few words.
Asked: 01/01/27
Answer: (a): otherwise the key replays the old refusal. EC3: "a payment refused for lack of money goes out again under a new key". (01/01/27)

### S6
Question: C14, EC2. The bank lists a payment as accepted that we show as refused. Options: (a) it becomes paid by itself, unless it was sent again meanwhile, and the team is told either way; (b) it is only blocked, and the team decides (3.5).
Default: (a): the bank's list is the better witness, and the block alone leaves a paid person shown as unpaid.
Asked: 01/01/27
Answer: (a): the bank's list is the better witness. It also applies to a closed payment. Marking it paid and sending it again must exclude each other; if the resend came first, the team is told of a possible double. This needs something LLD3 doesn't promise. Add: "and gives a daily list of accepted payments with their keys". (01/01/27)

### S7
Question: G1, FR5. Nobody says where corrected bank details come from, and collecting them is out of scope. Options: (a) another system holds them, and a payment reads them when a new try starts, while a repeat under the same key keeps the old ones; (b) the team types them here, which brings fraud with it.
Default: (a).
Asked: 01/01/27
Answer: (a): typing details here brings back the fraud we scoped out. FR5: "bank details come from another system, are read when a new try starts, and are kept with that try". A repeat after a crash must send identical content. (01/01/27)

### S8
Question: G2, NFR5. "Their own schedule" could mean the one that pays them or the one they made, and nothing stops an admin from sending, settling or closing their own payment. Options: (a) no admin can change a schedule that pays them, or act on a payment to them; (b) leave it.
Default: (a).
Asked: 01/01/27
Answer: (a): NFR5: "no admin can change a schedule that pays them, or send, settle or close a payment to them". (01/01/27)

### S9
Question: G3, EC5. When has a payment "started to be sent"? Options: (a) when it is marked for its first request to the bank, which locks its amounts and bank details; a payment that waits under EC3 before any request can still change, and a refused one keeps its amounts; (b) leave it to the design.
Default: (a).
Asked: 01/01/27
Answer: (a): EC5: "before it is marked for its first request to the bank, which locks its amounts". The mark must fail if the schedule changed after the tax was worked out, or we send tax on an old gross. Cost: when money runs short, the few payments already requested, about 20 in flight (100 a second x 0.2 s), stay locked even if the person leaves. (01/01/27)

### S10
Question: G4, FR1. When can a pay date "no longer be met"? You said an hour before the cutoff (3.3). And a schedule made after its run began is paid by whom?
Default: an hour before the cutoff, and its payment is made at once.
Asked: 01/01/27
Answer: Take both. FR1: "a pay date is refused from one hour before its cutoff", and "a schedule added after its run began gets its payment at once". I tried to break it with a bulk load: at 20 a second, one hour clears 72,000 payments, so a larger late batch misses. NFR2 covers payments in a run from its start, not late additions, so that's acceptable. (01/01/27)

### S11
Question: C20, EC2 against FR2 and NFR3. A payment goes out under a new key once the bank has refused the old request, but EC2 says the bank's list can turn a refused payment into a paid one. So a refusal can be wrong, and a payment sent again before the list arrives is made twice. Options: (a) LLD3 assumes that the bank never accepts a request it has refused or called dead, and EC2's list only finds our own errors and a broken promise; (b) a resend waits for the next daily list, which costs a day for each refused payment and, by 2.4, proves nothing for certain.
Default: (a).
Asked: 01/01/27
Answer: (a): a resend is only ever as safe as the bank's refusal, and waiting a day proves nothing. If the bank breaks this promise, we can pay twice and only find out afterwards. (01/01/27)

### S12
Question: C21, NFR1 against FR3. Every payment needs the tax service first, and NFR1 names no speed for it. Options: (a) NFR1 holds while both take 100 a second; (b) tax is worked out before the run starts, which an amount changed later makes wrong.
Default: (a), and the design may still fetch tax early.
Asked: 01/01/27
Answer: (a): but NFR2 has the same hole. "While the tax service works" allows one that answers 5 a second. Fix below. (01/01/27)

### S13
Question: G5, FR1 and FR2. Three things were open: a schedule that is switched on again, a first pay day already past this period, and the 31st, which fell out of the last draft. I wrote: deactivated for good; a first or changed pay day that can't be met counts from the next period; a day a month doesn't have means its last.
Default: as written.
Asked: 01/01/27
Answer: As written, except for one clash: FR1 refuses a pay date that is too late, while FR2 moves it to the next period. A one-time schedule has no next period, so only that one should be refused. Fix below. (01/01/27)

### S14
Question: G6, FR3, EC5 and NFR5. I wrote: bank details are read from the other system for each new request and locked with the amounts; a change of pay day reaches an unsent payment; no admin can create a schedule that pays them; and an admin can start a run by hand.
Default: as written.
Asked: 01/01/27
Answer: As written. Locking the bank details with the amounts keeps a repeated request identical. (01/01/27)

## Sign-off

### SO1
Question: Does the doc as it stands, requirements.md, say what you want built, and do you sign that exact text? The three risks that matter most if wrong: the bank's promise in LLD3; the cutoff and the 33 hours before it; tax that can be worked out for each payment alone.
Default: none; this one is yours.
Asked: 01/01/27
Answer: It says what I want built, but I don't sign this text yet. Two changes: 1. FR1: replace "where a pay date is refused from one hour before its cutoff, and a schedule added" with "where a pay date can be met until one hour before its cutoff, a one-time schedule whose pay date can't be met is refused, and a schedule added". 2. NFR2: replace "while the tax service works and the bank takes at least 20 payments a second" with "while the tax service and the bank each take at least 20 payments a second". With exactly those two and nothing else changed, I'd sign. I agree with your three risks, in that order. LLD3 is the one I'd still doubt: it now carries four promises from a bank we haven't asked. If it can't keep the key promise, NFR3 goes back to people settling every unclear payment. Tax per payment fails if one person's two schedules must be taxed together. (01/01/27)

### SO2
Question: C23 to C26, from the last fresh reader. I wrote six changes into the draft: a run is started by hand only from its planned start on; a changed pay day doesn't move the bounds of a period; a refused payment goes out with new bank details as an exception to EC5, and can be closed while it waits for money; nobody on the payroll team can act on their own pay; the bank's list corrects a payment that we wrongly show as refused; and a person whom the tax service refuses, or who has no bank details, is treated as refused (EC4). Options for each: take it, or give other words. Do you sign the exact text?
Default: take all six.
Asked: 01/01/27
Answer: Take the six, with two replacements: NFR2 counts those refused under EC4, whoever refused them, and FR5 sends the same amounts only where EC5 has locked them, since a payment the tax service refused has none. "With exactly these two replacements and nothing else changed, I sign the text." (01/01/27)
