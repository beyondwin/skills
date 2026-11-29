# Lenses by material type

Each entry says where the facts live, what to check before you explain, and the usual
trap. Use the entry for each material in front of you; several can apply at once.
Adapted in part from the `formats/` files of jha0313/skills_repo `into` (MIT).

## PR or commit
- Facts: the diff. The title and body are the author's claims; if they differ from the
  diff, say so and go with the diff.
- Check: one concrete situation before and after; what did not change but looks like it
  did; which tests were added and what they do not cover; files touched and why.
- Trap: describing code around the diff that you did not read as if you had.

## Repository
- Facts: entry points, the call path of one real request traced end to end
  (`file:line` per hop), the module that owns each responsibility, invariants the code keeps.
- Check: versions and defaults in code, not in the README; configuration, error handling
  and process or network boundaries.
- Trap: listing folders instead of following a path; in a large repo, cover one path well
  and say which parts you did not read.

## Design doc (RFC, ADR, PEP)
- Facts: status (draft, accepted, rejected) and date; the problem; the chosen design;
  rejected alternatives with the reasons the document gives; compatibility; open issues.
- Check: what the document decides versus what it only proposes or leaves open.
- Trap: filling gaps with guesses; an empty section stays empty.

## Paper
- Facts: the main claim and the table or figure behind it; who or what was measured,
  against which baseline; the method as one participant or sample goes through it; the
  authors' stated limitations; preprint or peer-reviewed.
- Check: numbers copied from tables with what they are counts or rates of; correlation
  versus causation; sample size and selection.
- Trap: repeating the abstract's framing; turning an observed sample into a general law.

## Official docs, articles, blog posts
- Facts: documented behavior versus examples versus recommendations; the version and date.
- Check: for an article or post, the evidence type of each claim: measured (by whom, how
  much), cited, experience, or bare assertion.
- Trap: stating your older knowledge of the product where the page says otherwise.

## Agent skill or prompt
- Facts: when it activates; what the agent decides versus what scripts do; every command
  it runs, file it writes, and network call it makes (read the scripts).
- Check: install verdict with conditions; prompt-injection and data-exfiltration surfaces;
  permissions it needs.
- Trap: judging from SKILL.md alone.

## Code or config file
- Facts: what goes in, what comes out or changes; the environment and prerequisites it
  depends on (secrets, runners, other files).
- Check: defaults, what breaks silently when copied elsewhere.
- Trap: reading the file top to bottom line by line instead of following one input.

## Earlier agent answer
- Facts: the answer's claims, checked against the source it was about when that source
  is available.
- Check: keep its hedges (`아마`, `확인 안 됨`) unless you verified the point; mark each
  correction and its evidence.
- Trap: polishing a wrong claim into a confident one.

## Several sources
- Facts: each source's position on the same criteria; where they disagree.
- Check: the user's context (their project, constraints) decides; say which criterion
  drove the recommendation.

## Community thread, social post, video
- Facts: positions and their evidence type; for threads, how many comments you read; for
  video, timestamps.
- Trap: treating upvotes or likes as evidence.
