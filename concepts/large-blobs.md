# Large blobs

## What it is
A large blob is a file, such as a photo, a video or a backup, that is too big to pass through an application server. The client sends it straight to object storage and reads it from a content delivery network (CDN). The application hands out permission and keeps the record of the file, and never touches the bytes.

## Why it matters
A 2 GB video sent through an application server crosses its network twice, in and out again. Over a creator's line of 20 Mbit/s it holds a connection for 13 minutes. A thousand such uploads are 20 Gbit/s in and 20 out, on servers that add nothing to the bytes. A deployment that restarts a server ends every upload on it, and each starts again from zero.

Used in: [youtube](../design_docs/youtube/) (uploads in parts that resume after a break, playback from a CDN), [netflix](../design_docs/netflix/) (playback only)

## How it works
1. The client asks to upload and names the file, its size and its type. The application checks them, writes a row with state `pending` and a storage key that it chose itself, and returns a **presigned URL**. That is a link to one object, signed with the application's credentials, which allows one kind of request until it expires [1].
2. The client sends the bytes to storage.
3. Storage announces the new object. A worker checks that it exists and is what was promised, and sets the row to `ready`.
4. To read, the client asks the application, which checks permission and returns a signed CDN link.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Application
    participant S as Object storage
    participant W as Worker
    C->>A: upload cat.mp4, 2 GB
    A->>A: row 91: pending, key v/91
    A-->>C: signed links for 125 parts
    C->>S: parts 1 to 75
    Note over C,S: connection lost, then back
    C->>A: which parts arrived?
    A-->>C: 1 to 75, and fresh links for the rest
    C->>S: parts 76 to 125
    C->>A: all parts sent
    A->>S: complete, with the list of parts
    S->>W: object v/91 created
    W->>A: checked, row 91: ready
```

**Large files go in parts.** Storage gives the upload an ID. The client sends parts in any order and several at once, and a part that fails is sent again alone. A last call lists the parts, and storage joins them into one object [2]. Alex Xu's YouTube and Google Drive designs use the same idea [10].

**Worked example.** The 2 GB video goes up in 125 parts of 16 MB, each taking 6.4 seconds at 20 Mbit/s. The connection drops at 60%. With parts, the client asks which ones arrived and continues from part 76, so it loses at most the few seconds of a part under way. As one request, it would lose 8 minutes of sending. Amazon S3 allows 10,000 parts of 5 MiB to 5 GiB [3], so 16 MB parts reach 160 GB, and a larger file needs larger parts.

## Trade-offs and variants

| Way in | Pick it when | What it costs |
|---|---|---|
| Through the application | files are small, or must be inspected before anything stores them | server bandwidth and connections |
| One signed request | files up to about 100 MB, on good connections | a failure starts again from zero |
| Signed parts | files over 100 MB, where AWS advises it [2], or mobile networks | bookkeeping of parts, and cleaning up abandoned ones |

Hello Interview puts the line for leaving the application server at about 10 MB [4].

**The row and the object can disagree.** They live in two systems with no transaction across them, so each gap needs an owner:

- The object arrived and nobody noticed. S3 delivers its events at least once, usually within seconds and sometimes after a minute or more [5], so the handler must accept repeats. A periodic sweep compares rows that have been `pending` for an hour with what storage holds.
- The client says it finished. That is a hint to check early and no proof, since the client may be wrong or lying.
- The upload was abandoned. S3 keeps the parts, and charges for them, until someone completes or stops the upload [2]. A bucket rule can stop uploads that are unfinished after a set number of days [6].

**A signed link is a key for whoever holds it.** It works any number of times until it expires, and a second upload to the same key replaces the object [1]. Links are therefore short-lived, and each upload gets a new key that the client can't choose. S3 checks the expiry when a request starts: a long transfer runs on past it, and a retry after it fails [1]. Limiting the size needs care. AWS documents a size range, such as 1 to 10 MiB, for browser form uploads [7]. Its page on presigned URLs mentions none [1], so there the size is checked on arrival.

**Nobody has looked inside the file.** Uploads land in a separate bucket that no reader can reach. A [long-running task](long-running-tasks.md) checks the real type, scans for malware and makes the smaller versions, and only its output is published.

**Taking a file back is slow.** Once copies sit at hundreds of CDN sites, a signed link works until it expires. Short links take effect sooner and must be renewed more often. [Expiring grants vs an open CDN](../trade_offs/expiring-grants-vs-open-cdn.md) works through that choice for YouTube.

At ten times the traffic, the application barely notices, since its work is per file. The bill for bytes sent out grows in step, and so do the sweep and the queue of files to check.

## In real systems
- **Google Cloud Storage** gives an upload one session link instead of a link per part. The client asks how many bytes were saved and goes on from there, for up to a week. The session stays in the region where it was opened, so a client in Asia may be uploading to another continent [8].
- **Dropbox** cuts files into 4 MB blocks named by their SHA-256 hash. The client first sends the list of hashes, and the metadata server answers with the ones it lacks. Only those go to the block server, which keeps blocks and knows nothing of files or users [9].

## Check your understanding
1. Uploads average 400 MB and the connection drops about once in 10 minutes. On a line of 8 Mbit/s, compare the expected loss of one request with that of 16 MB parts.
2. A row has been `pending` for a day. List the three states that storage can be in, and what the sweep should do for each.
3. A profile photo is always stored under `avatars/<user>`, and its upload link lasts a day. Describe two things that go wrong, and the change that prevents both.

## My notes
<!-- yours -->

## Sources
1. [Download and upload objects with presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html), Amazon S3 User Guide, 2026. Read 12/31/26.
2. [Uploading and copying objects using multipart upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html), Amazon S3 User Guide, 2026. Read 12/31/26.
3. [Amazon S3 multipart upload limits](https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html), Amazon S3 User Guide, 2026. Read 12/31/26.
4. [Handling Large Blobs](https://www.hellointerview.com/learn/system-design/patterns/large-blobs), Hello Interview, 2025. Read 12/31/26.
5. [Amazon S3 Event Notifications](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html), Amazon S3 User Guide, 2026. Read 12/31/26.
6. [Deleting incomplete multipart uploads](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpu-abort-incomplete-mpu-lifecycle-config.html), Amazon S3 User Guide, 2026. Read 12/31/26.
7. [Creating a POST policy](https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sigv4-HTTPPOSTConstructPolicy.html), Amazon S3 documentation, 2026. Read 12/31/26.
8. [Resumable uploads](https://cloud.google.com/storage/docs/resumable-uploads), Google Cloud Storage documentation, 2026. Read 12/31/26.
9. [Streaming File Synchronization](https://dropbox.tech/infrastructure/streaming-file-synchronization), Dropbox, 2014. Read 12/31/26.
10. *System Design Interview*, vol. 1, ch. 14, "Design YouTube", and ch. 15, "Design Google Drive". From memory.
