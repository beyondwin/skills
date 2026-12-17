---
name: kws-api-guide
description: Use when explicitly invoked and the user wants a shareable guide that tells web, app, or server developers how to call APIs that were added or changed, checked against the server code and delivered as a Claude artifact or a local HTML file when publishing is unavailable. Do not use for writing or fixing OpenAPI files, generating a reference site from a spec, code review, implementing the client, or explaining how one mechanism works (how-it-works).
disable-model-invocation: true
license: Apache-2.0
compatibility: Requires Claude Code and read access to the server source. Publishing or updating a page requires the Artifact tool.
metadata:
  version: "1.0.2"
  updated_at: "2026-12-18"
---

# kws-api-guide

Activate only on explicit invocation: `/kws-api-guide`. Matching task text alone does not activate it.

The result is one page that lets a developer on another team call the APIs without
reading the server code. Server facts on the page must be exact. Advice
about the calling side stays at the level of behavior.

## Inputs

Fill these before writing. If one is missing and would change the page, ask one question for
the first such slot; otherwise use the default and say which default you used.

| Slot | Default |
| --- | --- |
| scope: endpoints, a feature, or a diff `base..head` | the current branch against its merge base with the default branch |
| reader: web, app, or server developers | ask; it sets the type notation (TypeScript, Dart, Kotlin, Swift, or Java) |
| consumer repository (optional) | none; without it the page has no to-do section |
| existing artifact URL (optional) | none; with it, read the page and update the same URL |
| language | the language of the invocation text, for the page, progress updates, and the report |

## Steps

1. Pin the sources. Fetch, record the server commit (and the consumer commit, from the
   consumer's latest default branch), and read files at those commits, not a dirty tree.
2. Collect facts from code for every endpoint in scope. Read `references/facts.md`.
   A contract file (OpenAPI, protobuf) is a map of where to look, not the answer.
3. Tag each endpoint and field new, changed, or unchanged from the diff against the base,
   not from memory. A removed field goes on the changed card with what replaced it.
4. Only with a consumer repository: read `references/consumer.md` and write the to-do section.
5. Write the page from `references/page.html`. Keep its components and section order. Write
   every sentence by `references/writing.md`. Follow the host's artifact design skill for the
   page contract; for a flow diagram, its diagramming skill.
6. Run the checks in Verify. Fix the page, then check again.
7. With the Artifact tool, publish a private page. For revisions, publish the same file to
   the same URL. Tell the user how to share it from the page's Share menu.
   Without the Artifact tool, save the page as an HTML file, give its absolute path,
   and say it was not published. Do not offer other hosting.
8. Report, per Report.

## Page skeleton

Fixed order. Leave out a section only where marked optional.

1. Header: title of two to four words, one lede paragraph (what the page covers, that every
   card has the same order, whether examples were captured or composed), and chips for each
   base path and for `as of {date}, server {short sha}`.
2. To-do (optional, needs a consumer repository).
3. Common rules, in two tables. Handle in code: authentication, the response envelope and
   what to branch on, which 2xx codes mean success, bodies that are not the envelope (a
   proxy's 502 or 504), errors any endpoint can return, and unknown enum values. Formats:
   type notation and nullability, ID and date formats with time zone, and headers (which
   endpoints send `Retry-After`, cache headers).
4. API cards, grouped by service or base path. Every card in this order: head (method, full
   path, new or changed tag), when to call it, Request, Response (type, field table, a table
   of which fields come with which status when that varies, an example in a collapsed block),
   Errors (HTTP, code, when, what the caller does), Handling (numbered steps).
5. Flows (optional): a multi-step operation such as an upload, a job, or polling, with a
   diagram and a table keyed by the status the caller sees.
6. Shared caller rules (optional): rules several cards rely on, such as drawing a list row.
7. Appendix (optional): client models in the reader's language, and the server files the
   page was checked against.

## Verify

Check every item before publishing or saving the page.

- Every path, field, enum value, code, header, and limit has a code location you read at the
  recorded commit.
- Before writing all, every, only, never, or same as, search for a counterexample.
- A field name used in two responses follows the same rule in both, or each card defines it.
- Appendix models and examples agree with the field tables on names and nullability.
- Each card's error table covers the throw sites reachable from that handler, request
  validation, the auth layer, and body size limits. A code defined in a shared auth or error
  library is listed only after tracing that it can fire for this endpoint's actual inputs.
- A limit read from configuration names its default; deployed values are checked or the page
  says they were not.
- An example is called captured only if a running server returned it; otherwise it is labeled
  composed from the response type. No real personal data, tokens, or keys appear.
- After the fact checks, reread the page once against `references/writing.md`. Rewording
  must not change a fact.
- For a large scope, split fact checks across subagents by service, and reopen every finding
  that would change the page before you use it.

## Report

In the language of the invocation text, give the artifact link or the absolute path to the
unpublished HTML file. Briefly list what you checked and at which commits, what you did
not check (deployed values, live calls), gaps in contract files, and one next step.
Report gaps without fixing them unless asked.

## Gotchas

Each of these has happened on a real guide or run.

- An OpenAPI file can list fewer error codes than the handlers throw, and a guide written from
  it misses them too (a body size limit, a rejected extra query parameter). Read the throw
  sites.
- A claim about every endpoint can be false: a cache header that only one service sets, or
  which endpoints return 429 with `Retry-After`. Check each endpoint.
- "Same errors as another endpoint" can hide a difference, such as a range of years that one
  endpoint rejects and the other accepts. Compare the throw sites of both.
- A boolean with the same name can mean different things in two responses: one counts an item
  still being processed, the other does not. Define it on each card.
- An appendix model can declare a field non-null that the field table allows to be null. Compare
  the two field by field.
- A to-do column that lists consumer file paths and line numbers is more consumer code detail
  than the reader wants. Keep to-do rows at behavior level and spend the effort on exact server
  facts.
- Telling callers to request a fresh upload URL after a timeout makes a caller that already
  finished the upload send the whole file again. The server cannot see whether the upload
  finished. Say what the server can and cannot observe at each step.
- A shared auth library can define a code that never fires for this endpoint, such as a 403 for
  accounts without a selected role when a token without one also satisfies the required role.
  Trace it before listing it.
- Without the Artifact tool, a session can save the page and then suggest publishing it to an
  unrelated host. Give the file's path, say it was not published, and offer no other host.
- On a Korean prompt, progress updates and the final report can come out in English while the
  page is Korean. Keep all three in the language of the invocation text.
