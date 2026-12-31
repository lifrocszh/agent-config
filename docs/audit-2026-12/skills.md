# Skills, one by one

Paths are relative to `home/.claude/skills/` unless they start with another folder. Line numbers are from commit 2b31a69. No skill was changed.

**How far the evidence goes.** Only `implement`, `tdd`, `ponytail`, `code-review`, `correct`, `blast-radius` and `diagnosing-bugs` have saved results: 2 to 4 runs per arm, small tasks, skills named in the prompt. Several were run with an older text of the skill. For the other 20 there are no results, so a sentence such as "current models do this unprompted" is a judgement, and is marked as one.

## Findings that cross skills

**C1. `implement` asks for a review before there is anything to review.** `implement/SKILL.md:23` runs `/code-review` and then commits. `code-review/SKILL.md:25` compares `<fixed-point>...HEAD`, which only sees commits. In a scratch repo the diff was empty for uncommitted work. `code-review` then stops, because line 27 treats an empty diff as an error. So the step fails loudly, or the agent works around it.

**C2. The scope check in `implement` goes blind after a commit.** `implement/SKILL.md:14` uses `git diff --name-only` with no base, which prints nothing once the work is committed (reproduced). `task-orchestrator/SKILL.md:66` has the right form: `git diff --name-only <base>`.

**C3. Tickets state scope in one language, the checks read another.** `to-tickets/SKILL.md:63` wants "domain names, not file paths". `implement` and `task-orchestrator` compare file names. Nobody is told to translate.

**C4. `tdd` waits for a user, the others say never wait.** `tdd/SKILL.md:22`: "No test is written at an unconfirmed seam." There is no rule for a run where nobody is there, which is every worker run and every eval.

**C5. `tdd` and `ponytail` disagree on how much to test.** One test per slice plus mutation testing, against "ONE runnable check". The base prompt turns `ponytail` on for all interactive coding, so they meet every time. Neither says which wins.

**C6. Publishing is not defined.** `CLAUDE.md:5` says never to post or publish. `to-spec`, `to-tickets`, `implement`, `pr` and `prototype` open PRs, create issues or leave comments.

**C7. Seven hand-only skills are not hand-only in Codex.** `agent-setup-review`, `blast-radius`, `correct`, `read-only-audit`, `report`, `sync-machines` and `task-orchestrator` set `disable-model-invocation: true`. Codex ignores that and wants `allow_implicit_invocation: false` in `agents/openai.yaml`, which these seven lack. Two agents checked this separately with `codex debug prompt-input` (0.177.4 and 0.180.0, no login): the seven are offered to the model. `agent-setup-review` matters most, because it can delete chat history.

**C8. Leftovers of archived skills.** `setup-matt-pocock-skills/domain.md:11` names two archived skills, and setup copies that file into other repos. `to-spec` and `to-tickets` apply a `ready-for-agent` label that nothing explains any more. `codebase-design` and `diagnosing-bugs` refer to steps of the archived `improve-codebase-architecture`. `scripts/check-skills.py` misses these: it reads only `SKILL.md`, does not match `/name`, and uses a typed list of names.

**C9. Codex hides skill descriptions from the model.** Its feature `omit_skill_descriptions` is on by default (same check as C7), so there a skill triggers on its name alone. Rewording a description changes nothing in Codex, and the `trig` eval tests names. Not checked with a logged-in session.

**C10. The evals compare a skill with nothing, not with the base prompt.** For `draft-only-messages` the question is what it adds to `CLAUDE.md:5`. An arm that holds only the base `CLAUDE.md` would answer it.

**C11. The same evidence rule stands in three skills.** "Verified, inferred or unknown" is in `report`, `research` and `read-only-audit`. Each has to work alone, so leave it.

**C12. `research` ends in a skill it cannot open.** `research/SKILL.md:13` says to follow `report`, but `report/SKILL.md:4` allows only the user to start it in Claude Code.

## implement

Recommendation: rewrite (small). Confidence: high.

**Reason.** It is short and it is the entry point that joins the others, but its two most important steps do not work as written (C1 and C2).

**Coupling.** Names `/tdd`, `/code-review` and `/setup-matt-pocock-skills`. No circular calls. It degrades badly without `docs/agents/check.md`: line 11 says work is done "only when both hold", line 13 says to report a missing file, and nothing says whether work can then be finished. `code-review:19` handles the same case with "and continue".

**Overlap.** Line 19 (task graph, a worktree per worker, subagents) covers the same ground as `task-orchestrator:28-34`, with fewer safeguards. Lines 21 and 23 both order a `/code-review` for multi-ticket work.

**Evidence.** All arms pass, with and without skills. No arm removes only `implement`, so its own effect has never been measured. The "Done means" section is newer than every result.

**Lost if removed.** The check-command and scope gates, and the link from ticket to review.

**Smallest change.** Record the base commit at the start. Compare `git diff --name-only <base>` plus untracked files. Commit first, then run `/code-review <base>`, then commit the fixes. Say "if the check file is missing, run what the repo has and report the gap". Delete the duplicate review sentence. Optionally send multi-ticket specs to `task-orchestrator`.

## tdd

Recommendation: keep, with two line edits. Confidence: high.

**Reason.** It has the clearest effect of any skill in this group. On the strong model, tests ran before the first source edit in 3 of 3 skill runs against 0 of 3 without. In the chain ablation, removing `tdd` took it from 2 of 2 to 0 of 2. Final correctness did not change. On the cheap model the baseline often did it unprompted (3 of 6 in s1).

**Overlap.** `tdd/mocking.md:20-35` and `codebase-design/SKILL.md:85-95` give the same dependency-injection advice with the same Stripe example. `tests.md` repeats `SKILL.md:30-31` with code. Judgement: current models know both, so the two side files are the first thing to shorten.

**Contradictions.** `tdd:20` defines a seam as "the public boundary you test at". `codebase-design/SKILL.md:22` defines it as "a place where you can alter behaviour without editing in that place" and says to avoid the word "boundary". Yet `tdd:26` calls that skill "the shared source" of the term. `tdd:55` sends refactoring to `code-review`, which reports smells but has no refactoring step.

**Coupling.** It calls `codebase-design` through "the Skill tool", which is Claude's name for it. It works without that skill, because the call is conditional.

**Description.** Good. "Wants integration tests" is a slightly loose trigger.

**Smallest change.** Line 22: "If the user is not available, choose the highest existing seam and state it." Add one line: "When this skill is active, its test rules win over `ponytail`'s one-check rule." Use the `codebase-design` definition of seam.

## code-review

Recommendation: rewrite (small). Confidence: high on the diff and name problems, medium on the smell list.

**Reason.** It is the only skill here with a gain in outcomes: recall 0.83 against 0.50 on the strong model, 1.00 against 0.83 on the cheap one. The gain is scope creep and vocabulary, both found in 3 of 3 strong-model runs against 0 of 3. That supports the core, comparing the diff with the ticket and the documented standards. It does not support everything around it.

**Caution.** The grader that gave these numbers credited almost any remark in the right file. Pull request 36 tightens it, and the saved runs cannot be regraded here because their folders are on your laptop. Rerun s5 before you rely on the size of the gain.

**Problems.**
- It cannot see uncommitted work (C1).
- It replaces Claude Code's bundled `/code-review`. The [Claude Code docs](https://code.claude.com/docs/en/skills.md) say a personal skill with the same name runs instead. The bundled one looks for bugs. This one has no pass for bugs unrelated to the spec, and no pass for test quality. All three strong-model skill runs missed the tautological test, as did the baseline.
- Line 40 names only `CODING_STANDARDS.md` and `CONTRIBUTING.md` as examples of standards. `CONTEXT.md`, ADRs and `AGENTS.md` are not named, though `tdd` and `diagnosing-bugs` read the first two.
- Lines 13 and 19 both tell the user to run the setup skill, for two different files.
- Step 0 stops the whole review on a red check. That is right for your own branch. It is wrong when the check fails only because of the machine.

**Not needed by current models (judgement).** The twelve-smell list (lines 49-60) is textbook material pasted into every sub-agent prompt. No seeded defect in s5 is one of these smells, so the pilot says nothing about its value.

**Smallest change.** Review `git diff <merge-base>`, which includes the working tree, plus untracked files. Add to the Spec brief: "(d) bugs regardless of the spec; (e) tests that would still pass if the behaviour broke". Name `CONTEXT.md`, ADRs and `AGENTS.md` in step 3. Cut the smell list to one line of names, and test the shorter version on h5. **User decision:** rename it (for example `spec-review`) if the bundled command is wanted too.

**Lost if removed.** The only measured gain in outcomes.

## ponytail

Recommendation: rewrite (shorten to about 40%). Confidence: medium.

**Reason.** The core is useful: the ladder, the root-cause rule and the list of things never to cut. The rest repeats itself, and the base prompt loads all 957 words for every coding session.

**Evidence.** On the strong model, runs with it added less code. The one clean comparison is the chain ablation: 13 lines with it, 18.5 without (2 runs each). On the cheap model the result is mixed (23 against 24.7, 42.3 against 31.7, 48 against 34.5, 46.5 against 49, baseline first), and those arms also contain `tdd` and `implement`. Two cautions. `loc_added` counts test lines, and the skill arms wrote fewer tests (7 against 9 in s1 prose). In s1 bounded, the mutation score fell from 0.92 to 0.67, driven by one run at 0.2. Some of the saving may be missing tests.

**Internal issues.** "Understand first" is said three times (37-41, 54, 90-94). Persistence is said twice (19-23, 105-107). "ACTIVE EVERY RESPONSE" is wider than the base rule, which limits it to interactive coding. The levels `lite` and `ultra` (70-81) are never used by the base prompt, and `caveman` already lost its levels in commit cde19d8. Lines 61-66 cap the reply at three short lines, which clashes with `implement` and `correct`, whose replies are reports.

**Coupling.** Mentions `caveman` only. Works alone. `task-orchestrator:56` agrees with the base rule that workers do not get it. The eval chains do give it to workers, so those arms test a setup the user does not run.

**Description.** "Use on coding tasks (writing, fixing, ... reviewing ...)" matches almost everything. That duplicates `CLAUDE.md:4`; one of the two is enough.

**Smallest change.** Delete the Intensity section, the second persistence paragraph and two of the three "understand first" passages. Say that `tdd` wins on tests when active.

**Lost.** The `ultra` mode, if the user types it.

## correct

Recommendation: keep, but do not extend it until s4 and h4 have run. Confidence: medium.

**Reason.** The idea is sound, and nothing else here turns a repeated mistake into a check that fails. It is also the only skill with a measured loss: 0.80 detection against 1.00 without it on the strong model. On the cheap model it was 0.87 against 0.80, for 1.8 times the output tokens. All the misses were the same variant (`y2.py`). PR #27 added the near-variant rule for exactly this, and it has not been run.

**Overlap.** Step zero (15-21) restates `setup-matt-pocock-skills/SKILL.md:51-57` with different permissions: setup says "do not create it without the user's yes", and `correct` says being invoked is the yes. It says so openly, so this is not a contradiction, but the same convention now has two homes. `retro` also proposes moving rules into automated checks. It only suggests, so the two can stay apart.

**Other issues.** "Repeat this each time the operator corrects you" (line 3) cannot happen by itself, because the skill is user-only. C7 matters most here. Step zero is about a third of the text and is dense. Judgement: most models would still follow it.

**Smallest change.** Add `agents/openai.yaml` with `allow_implicit_invocation: false`. Change the description to "run it again after repeated corrections". Move the definition of a check command into one place and link to it.

**If s4 still shows a loss after a rerun,** cut it to the four levels plus "prove it fails, then try two variants".

## blast-radius

Recommendation: keep, trimmed. Confidence: medium.

**Reason.** The pilot shows no gain (recall 1.00 in every arm, both models) at 1.4 to 1.5 times the wall time. That task was too easy to separate anything, and h3 was built for this and has not run. The skill is user-only, so in Claude it costs nothing until called. Removing it now would be deciding on a saturated test.

**Overlap.** Little. `pr:163` uses "blast radius" as a section to fill in, without a method. `code-review` stays inside the diff and this looks outside it.

**Issues.** Line 9 repeats the description. There are two numbered lists, and "say which step you got it to" (line 41) means the confidence ladder, not the Steps, which is easy to misread. "Solid versus React" (line 33) belongs to someone else's stack. The focus on one fact (line 32) could narrow the search too early when a change breaks several consumers. That is what h3 measures, so read its misses.

**Smallest change.** Delete line 9 and the Solid/React example. Call the first list "levels" and refer to it as "level". Add the `openai.yaml`.

**Remove it if** h3 shows no gain over 5 runs.

## diagnosing-bugs

Recommendation: rewrite (shorten to about half). Confidence: medium.

**Reason.** It is the longest file here (1419 words), it loads by itself, and it has shown no gain. Both arms fixed the bug and caught it with a regression test in 3 of 3 runs, on both models. With the skill, runs took 1.6 times (strong) and 2.2 times (cheap) as long, with about twice the output tokens. The task was saturated and h2 has not run, so this supports shortening, not removal.

**What earns its place.** One command, already run, that goes red on the user's own symptom. Rerunning the original case after the fix (line 128), which is what h2 tests. Tagged debug logs. The raise-the-rate advice for flaky bugs. The redaction rule.

**What current models do unprompted (judgement).** The ten ways to build a loop, the debugger-over-logs preference, and pep talk such as "Be aggressive. Be creative. Refuse to give up." (line 22).

**Issues.** Hard gates suit every bug poorly: "Do not proceed until you have reproduced **and** minimised" (86) and "3–5 ranked hypotheses" (90) apply even when the red command already points at the cause. Line 66 forbids reading code to build a theory before the loop exists, but building the loop needs reading. Line 120 points to a next phase that has no such step (C8).

**Script.** `hitl-loop.template.sh` works. It prints the captured values, treats `$(...)` in an answer as text, and exits 1 when input ends early.

**Description.** "Debug this" also fires on small bugs. "Skip obvious one-line fixes" helps.

**Smallest change.** Make minimising and the hypothesis list conditional on the cause still being unclear. Cut the ten ways to one paragraph. Point line 120 at the final report.

## codebase-design

Recommendation: rewrite (cut to one file). Confidence: medium.

**Reason.** Its main caller, `improve-codebase-architecture`, is archived. The only live caller is `tdd:26`, for vocabulary. `DEEPENING.md` and `DESIGN-IT-TWICE.md` (809 words together) assume a "deepening candidate" that nothing now produces. Merging it into `tdd` would be wrong, because it also serves the user directly, and `to-spec` and `to-tickets` use its word "seam" without defining it.

**Contradictions.** `SKILL.md:79` says "One adapter means a hypothetical seam. Two adapters means a real one." `DEEPENING.md:29` repeats that, calls a single-adapter seam "just indirection", and then allows one for "isolation, testing, change locality, or AI navigability". `ponytail:51` bans an "interface with one implementation"; `DEEPENING.md:19` asks for a port with a production and a test adapter. The description says "Use only when the user is explicitly designing"; line 8 says to use it "wherever code is being designed or restructured".

**Repetition.** The glossary, the Relationships list (111-117) and the Rejected framings (119-123) say much the same thing three times. The two box drawings add nothing for a model.

**Evidence.** None, and it is on the exclusion list. `trig/c12` will show only whether the description loads it.

**Smallest change.** Keep the glossary, the principles and the navigability list. Fold two things into them: the four dependency categories (one line each) and "sketch two or three very different interfaces before choosing". Delete the two side files.

**Lost.** The scripted parallel-designer process. Judgement: the user can ask for that in one sentence.

## prototype

Recommendation: rewrite (shorten the side files). Confidence: low, because there is no evidence of any kind.

**Reason.** The idea of throwaway code that answers one question is good, and models do not do it by default: asked for a prototype, they tend to build the start of the product. That is judgement. The two side files (1025 and 1118 words) go into detail that a model would choose well alone, such as arrow-key handling and page layout.

**Contradictions.** Rule 4 (`SKILL.md:24`) says "Skip the polish"; `LOGIC.md:50` says "Keep it beautiful but restrained". Rule 1 says "Throwaway from day one"; `LOGIC.md:24` says of the logic "this module isn't". `UI.md:92` puts the switcher "wherever shared UI lives", although it is throwaway.

**Base rule.** `SKILL.md:26` leaves a pointer on the implementation issue, which is posting for the user (C6). It also commits to a throwaway branch without asking.

**Fit.** `LOGIC.md` is written for handing a demo to "a designer, a PM, a domain expert". If the user works alone, the domain-language and guided-walkthrough rules are optional.

**Coupling.** None. `to-spec:57` and `to-tickets:118` can use a prototype's output but do not call it.

**Smallest change.** Keep `SKILL.md`. Cut each side file to its shape, its must-haves and its anti-patterns, about 300 words each. Change rule 6 to "draft the pointer for the user".

**Lost.** Some consistency between prototypes.

## grilling

Recommendation: keep. Confidence: high.

It is short (315 words) and describes an interview protocol a model would not pick by itself: ask everything that is ready in one round, hold back questions that depend on open ones, give a recommended answer to each, and stop only when nothing is assumed. It names no other skill and needs no setup.

Two small faults. First, it sends every fact lookup to a sub-agent: "dispatch a sub-agent to find it" (`grilling/SKILL.md:26`). For one grep that costs more than looking, and a harness without sub-agents cannot follow it. Second, the description's trigger is vague: "or uses any 'grill' trigger phrases" (`:3`) names no phrase. Trigger case `trig/c05` ("Poke holes in that before I commit to it") will show whether that matters.

A gap since the archive: `grill-with-docs` was the skill that joined grilling to `domain-modeling`. With it gone, grilling leaves no written record unless the user asks. The skill does not say so.

Smallest change: replace "dispatch a sub-agent to find it" with "look it up, and use a sub-agent only when the search is long". Add one closing line: offer to write the decisions down, using `domain-modeling` for terms and ADRs. Lost if removed: the round structure and the rule not to act before the user confirms.

## to-spec

Recommendation: keep, with small fixes. Confidence: high on the faults, medium on the value.

The behaviours section is the useful part. It ties each behaviour to a named test, and `code-review` and `to-tickets` can work from it.

- **Dead label.** "Apply the `ready-for-agent` label - no need for additional triage" (`to-spec/SKILL.md:19`). The triage skill is archived, and PR #18 removed the setup section that defined this label. No active skill reads or creates it. This repo has no such label either (checked through the API). `gh issue create --label` is expected to refuse a label that does not exist; that was not tested, because it would create an issue.
- **Publishes unseen.** The user is asked only about seams (`:17`), then the spec is published (`:19`). The base rule is "Never send, post or publish a message for me. Draft it and I send it." (`CLAUDE.md:5`). Whether an issue counts as a message is the user's decision. `to-tickets` at least shows a breakdown first.
- **Mixed instruction.** "Do NOT interview the user" (`:7`) is followed by "Check with the user that these seams match their expectations" (`:17`). The intent is clear, but the first line should allow for the second.

It depends on `setup-matt-pocock-skills` for `docs/agents/issue-tracker.md` and handles its absence by telling the user (`:9`). It uses "seam" without defining it; the definition is in `codebase-design`, which it does not name.

Smallest change: drop the label sentence, show the draft before publishing, and reword line 7 to "Ask only about the seams". Lost if removed: the link from behaviour to test, which `to-tickets` relies on.

## to-tickets

Recommendation: keep, with small fixes. Confidence: high.

Vertical slices, blocking edges, runnable acceptance and the expand-then-contract order for wide refactors are specific and useful. At 1,072 words it is long, partly because it carries two near-identical ticket templates.

- **Wrong order.** "If the spec names no seam, ask which one before drafting" (`to-tickets/SKILL.md:62`) sits in step 4. Drafting is step 3.
- **Scope mismatch.** Line 63 says the Scope line names modules or seams, "not file paths", and that this is "what the scope check in `implement` and `task-orchestrator` compares against". Those checks compare file names: `implement/SKILL.md:14` uses `git diff --name-only`, and `task-orchestrator/SKILL.md:66` compares changed files with "the owned files in its brief". Someone has to translate names to paths, and no skill says who.
- **Native links without a command.** Line 70 asks for the platform's "native blocking / sub-issue relationship". The GitHub template written by setup gives no command for it, and `gh issue create` in version 2.89 has no flag for it (tested). An agent has to guess the API call or fall back to text.
- **Same dead label** at lines 70 and 86. In the local template it is harmless.
- **Stray instruction.** "Work the **frontier**" (`:72`) reads as an order to start building, inside a skill that only publishes. That belongs to `implement`, which already has it (`implement/SKILL.md:19`).
- **Copied passage.** The prototype-snippet exception at line 118 is almost word for word `to-spec/SKILL.md:57`. The two copies can drift, but neither skill can load the other, so this is acceptable.

Smallest change: move the seam question to the start of step 3, delete line 72, drop the label, and add to line 63 that whoever starts a ticket lists the matching files as owned files. Do not merge it with `to-spec`: a spec can be useful without tickets, and tickets can be cut from a conversation. Lost if removed: edges, slices, and the acceptance rule that issue #10 asked for.

## domain-modeling

Recommendation: rewrite lightly (remove the internal copies). Confidence: medium.

The behaviour is good: challenge terms against the glossary, check claims against the code, write a term down when it is settled, and be sparing with ADRs. The text says the same things more than once.

- The three ADR conditions appear in `domain-modeling/SKILL.md:70-72` and again in `ADR-FORMAT.md:33-35`, nearly word for word.
- The single-context and multi-context file trees are in `SKILL.md:12-38`. The same layouts are in `setup-matt-pocock-skills/domain.md:15-39`, and `CONTEXT-FORMAT.md:32-52` describes them a third time.

No active skill calls it. Its two callers, `grill-with-docs` and `improve-codebase-architecture`, are archived, so it now runs only from its description. That description is specific, and `trig/c04` tests it. `tdd/SKILL.md:10` and `diagnosing-bugs/SKILL.md:10` only read `CONTEXT.md`, and the skill rightly separates that from its own job (`SKILL.md:8`).

Smallest change: keep the ADR conditions in `SKILL.md` and delete them from `ADR-FORMAT.md`, keeping "What qualifies" there. Cut the file trees in `SKILL.md` to one sentence that points to `CONTEXT-FORMAT.md`. Lost if removed: the ADR restraint and the check of claims against code, which are the parts the `domain` scenario tests.

## research

Recommendation: rewrite (two lines). Confidence: high on the broken call, medium on the rest.

- **Broken call.** Step 4 says "finish by following the `report` skill" (`research/SKILL.md:13`). `report` is user-only (`report/SKILL.md:4`, `disable-model-invocation: true`), so in Claude Code an agent cannot load it. This repo's own guide says so: "only the human typing its name can invoke it, and no other skill can" (`writing-for-agents/SKILL-MECHANICS.md:10`). `report` in turn advertises itself as "The output format other skills such as research call" (`report/SKILL.md:3`). Both sides expect a link that does not work.
- **Unconditional delegation.** "Spin up a **background agent**" (`research/SKILL.md:6`) applies even to one lookup and assumes the harness has background agents. Otherwise the skill is silent about what to do.

The primary-source rule and the verified, inferred or unknown marking are worth keeping. Models often cite secondary write-ups; that is judgement.

Smallest change: make `report` model-invocable, or put its few needed rules into step 4. Change line 6 to "Use a background agent when the reading is long and the harness has one; otherwise do it here." Merging `research` and `report` is possible because both are short, but they have different triggers, so fixing the link is better. Lost if removed: the source rule, the saved file and the certainty marks.

## setup-matt-pocock-skills

Recommendation: rewrite (fix the templates; consider a new name). Confidence: high.

`to-spec`, `to-tickets`, `implement`, `code-review`, `correct` and `task-orchestrator` read files this skill writes, so it is needed. Its templates are copied into other repos, so a fault here spreads.

- **Archived skills in a template.** `domain.md:11` says `/domain-modeling` is "reached via `/grill-with-docs` and `/improve-codebase-architecture`". Both are archived. Issue #2 was meant to remove these. Its grep looked only at `SKILL.md` files and only at names without a leading slash. `scripts/check-skills.py` has the same two blind spots, so CI passes.
- **Wrong GitLab flag.** `issue-tracker-gitlab.md:9` gives `glab issue list -F json`. The current GitLab CLI docs say `-F` there means `--output-format` with the options details, ids and urls; JSON is `-O json` (checked at the source). `glab issue view -F json` on line 8 is right.
- **The block may be in the other file.** Setup edits `CLAUDE.md` when it exists and never creates `AGENTS.md` beside it (`SKILL.md:76-80`). `implement/SKILL.md:13` and `code-review/SKILL.md:19` then say the block is in `AGENTS.md`. In a repo with only `CLAUDE.md`, that pointer is wrong, and Codex, which reads `AGENTS.md`, does not see the block. This repo avoids it with a symlink.
- **Two answers on creating a check.** Setup says of a wrapper script "do not create it without the user's yes" (`SKILL.md:55`). `correct/SKILL.md:15` treats being invoked as that yes. This is deliberate in `correct`, but it means setup can record "none yet" and `correct` later builds one.
- **Copied reference.** `domain.md` repeats `domain-modeling` (see above), and its reading rule repeats `tdd/SKILL.md:10` and `diagnosing-bugs/SKILL.md:10`.

The name refers to the origin of the skills, not to what this one does. Renaming touches at least five other skills, so it is only worth doing together with other edits.

Smallest change: fix `domain.md:11` and the GitLab flag, and have setup link `AGENTS.md` to `CLAUDE.md`, as this repo does. Lost if removed: the tracker and check files that six skills depend on.

## wizard

Recommendation: keep, and fix the template. Confidence: high.

The template does work a model would otherwise rewrite each time: hidden entry, a re-run that keeps saved values, and secrets passed to `gh` on standard input. It has clear completion criteria and no dependency on other skills. The description separates human steps from agent steps, and `trig/c10` tests it.

The template was run with a stub browser and a stub `gh`. The normal path works, including a re-run where Enter keeps the values and a fallback when `gh` is not ready. These faults were found by running it, unless noted:

- **Silent browser failure.** With no browser command installed, `open_url` prints "opening" and then nothing. The warning at `template.sh:73` is inside a group whose output goes to `/dev/null` (`:74`), and it succeeds, so the second warning does not run either.
- **A linked `.env` is replaced.** `write_env` moves a temp file over the target (`:136`). If `.env` is a symlink, the link becomes a plain file and the real file keeps its old content.
- **Empty answers are saved.** Pressing Enter with no earlier value writes `KEY=` and lists it as written. `set_secret` has no check for an empty value either (read, not run).
- **No check that `.env` is ignored by git.** Neither the skill nor the template mentions it, although the script writes secrets there.
- From memory and not tested: `explorer.exe` returns a non-zero code even when it works, so on WSL without `wslview` the script would warn wrongly.

Each wizard copies these faults, because the skill says to never hand-edit the library (`SKILL.md:10`).

Smallest change: four short fixes in `template.sh`, and one line in step 4 to confirm that the env file is git-ignored. Lost if removed: a tested script for a job that comes up seldom but handles secrets.

## writing-for-agents

Recommendation: rewrite (shorten). Confidence: medium.

This is the longest `SKILL.md` in the folder (1,775 words, plus `SKILL-MECHANICS.md`), and it breaks its own rules. It warns of "**Sprawl**" (`SKILL.md:43`) and "**no-ops**" (`:81`), yet explains each idea at length with 35 different bolded terms and headings. It asks authors to reach for an existing word first (`:63`), then introduces "co-location", "sediment" and "post-completion steps".

The useful core is small: a pointer's wording decides when it is followed; one trigger per case; end each step on a checkable condition; state what to do instead of what to avoid; keep one source for each meaning; do not restate what the repo already shows; delete lines that do not change behaviour. A current model likely knows most of these, and the reminder is probably still useful when it edits instructions. Both statements are judgement. The skill is on the exclusion list and has no result.

- **Missing mechanic.** `SKILL-MECHANICS.md:10` says to set `disable-model-invocation: true` for a user-only skill. The same skills are shared with Codex, which reads `agents/openai.yaml` (`allow_implicit_invocation: false`). The guide never mentions that file. Seven skills are user-only in Claude but have no such file: `agent-setup-review`, `blast-radius`, `correct`, `read-only-audit`, `report`, `sync-machines` and `task-orchestrator`. Codex may therefore start them on its own.
- **Unused section.** "Router skills" (`SKILL-MECHANICS.md:20-22`) describes a pattern whose only example, `ask-matt`, is archived.

`retro` loads it by name (`retro/SKILL.md:11`), and that works because it is model-invocable.

Smallest change: add the `openai.yaml` line to the mechanics file. Larger and better: cut `SKILL.md` to roughly 600 words as a checklist with one example per rule. Lost in the rewrite: the reasoning behind the two loads, which is worth two sentences.

## handoff

Recommendation: keep. Confidence: high.

It is short and asks for things a summary often leaves out: the exact commit, uncommitted edits, whether a job is really alive, the next safe check, and a re-check on return. Built-in context compaction does not produce something that can move to another machine or tool. It needs no setup, and no other skill calls it. The `hand` scenario covers its main claims but has not been run.

Two small points. The description is written for an agent ("Use before switching chats, compacting context", `handoff/SKILL.md:3`), but the skill is user-only (`:5`), so an agent never sees it. If the wish is for agents to write a handoff before a long job is left alone, the flag is the obstacle. Also, the "suggested skills" item (`:16`) should note that a user-only skill has to be typed by the user, because the next agent cannot load it.

Smallest change: add that note, and either shorten the description or remove the flag. Lost if removed: the evidence rules and the check on return.

## caveman

Recommendation: keep, with a small rewrite of the scope lines. Confidence: medium.

It is the target of `CLAUDE.md:3` and nothing else defines the style, so removing it breaks the base rule. `ponytail` and `task-orchestrator` mention it by name but work without it.

The scope does not match the base rule. `CLAUDE.md:3` says "Use plain prose for anything a person reads later: reports, summaries, documents, teaching, research findings." The skill says "Active every reply until user say "stop caveman"" (`caveman/SKILL.md:12`) and exempts only "Text persisted outside chat" (`caveman/SKILL.md:36`). A lesson or research summary given in chat is plain under one and caveman under the other. "Summaries" in the base rule is unclear too, since most turns end with a summary.

The trigger "be brief" (`caveman/SKILL.md:5`) turns one request for a short answer into a style that lasts the whole session. This has little effect here, because the base rule already turns it on.

The rules a current model needs least are "Keep exact: code..." (line 18) and "Reply in the user's language" (line 22). That is judgement. They are cheap and guard against real damage, so I would keep them. `README.md` repeats the skill and describes levels that were removed. No model reads it.

Lost if removed: the style itself. Smallest change: add "teaching, reports, summaries and research findings, even in chat" to line 36, and delete `README.md`.

## pr

Recommendation: rewrite, mostly by cutting. Confidence: high on the defects, medium on the length.

No other skill calls it. `implement/SKILL.md:21` talks about a draft PR and never mentions `pr`. It uses the phrase "Blast Radius" but does not point to the `blast-radius` skill.

Defects:

- It ignores the repository's own template. Line 12 says "Use this template for writing the PR body". This repository has `.github/pull_request_template.md` with different headings and required checkboxes, so following the skill here gives the wrong body.
- The component-tree example is broken code (lines 61-62): `<SessionPage>(apps / example / src / routes / session.tsx);`. A code formatter seems to have mangled it. It teaches a shape that means nothing.
- Lines 147 and 149 are left over from a chat skill: "answer the user's current question or the options to resolve the current discussion point". A PR body has neither.
- Line 157 asks for "the exact test that now fails and passes, using pseudocode". Exact and pseudocode contradict each other, and the test should fail before the change, not now. Nothing says the output must be real.
- `CREDITS.md:3` credits a section called "The shape of the change", which no longer exists.

It is 163 lines, and about 100 of them are sample diagrams that current models can draw unprompted (judgement). The useful parts are short: pick the smallest view, show before and after, and state whether the merge can be undone.

The description says "when the user asks to commit, push and open a PR". That fits `CLAUDE.md:5` ("Never send, post or publish a message for me") only because the user asked, and the skill should say so.

Lost if removed: the merge-danger section and the before and after evidence, which I would not expect by default. Smallest change: say "If the repository has a PR template, fill that in and fit these sections inside it", fix lines 61-62, 147 and 157, and keep one plain example and one diff example. Credit lines already in the file are the user's to decide.

## report

Recommendation: keep, and fix how it is reached. Confidence: high.

It is 17 lines and each asks for something specific: lead with the recommendation, show denominators, explain one real failure, check every headline number. I would not expect a model to do all of that unprompted (judgement).

Its coupling is broken. The description says "The output format other skills such as research call" (line 3) and `research/SKILL.md:13` says "finish by following the `report` skill". But `disable-model-invocation: true` (line 4) means no other skill can invoke it. This library's own guide says so: "no other skill can" (`writing-for-agents/SKILL-MECHANICS.md:10`). An agent could still open the file by path, but only if it thinks of it. `research` also works in a background agent, where "If one is missing, ask" (line 8) has nobody to ask.

Overlap with `CLAUDE.md:3` is only the last sentence, "in plain prose". That is harmless.

Lost if removed: the comparison and number-checking rules. Smallest change: delete line 4. The other way is to keep it hand-only and drop the claim in line 3 and the pointer in `research`. I prefer the first.

## retro

Recommendation: keep, with a small rewrite. Confidence: medium.

It overlaps with two skills. `correct` turns a mistake into a check: "Enforce it with types so the bad state can't be written" (`correct/SKILL.md:30`). `retro/SKILL.md:19` says a mechanical violation "gets a deterministic check, full stop". The roles differ, since `retro` suggests and `correct` changes the repo, so I would not merge them. `retro` should name `/correct` as the next step instead of repeating how to choose a check. `agent-setup-review` also looks at large steering files, but across months and machines and not for one session.

It is partly stale. Line 18 says to find the check command in "its `package.json`/build-tool `lint`/`check` scripts, its CI workflow". Since #18 and #19 the other skills read `docs/agents/check.md` first. `retro` was not updated.

Line 11 depends on `writing-for-agents` through "the Skill tool", which is Claude Code's name for it. Without that skill the review still works. The section "Implementation vs Review" (lines 31-35) says the review agent "should be responsible for imposing coding standards, not the implementation agent". `implement` makes the implementer run the check command, so the statement is too broad.

It stops after step 4 without saying to change nothing until the user chooses. The opening ("You are suggesting") implies it.

Issue #13 will edit this skill for the scorecard, so the changes should be made together. Lost if removed: the seven categories, which are a good checklist. Smallest change: read `docs/agents/check.md` first, end with "Change nothing until the user picks; for a repeated mistake suggest `/correct`".

## read-only-audit

Recommendation: keep as it is, plus the Codex setting. Confidence: high.

It is 13 lines. The base rules cover only part of it. `CLAUDE.md:6` says "Never delete recursively or in bulk without listing the exact targets and getting my yes", which allows writing, moving and installing. The skill forbids all of them: "Do not write, move, delete, install, commit, push or send" (line 10). It also adds the time cap, partial results and an undo note for each proposed action.

It names no other skill and nothing names it. I found no stale line and no contradiction. A model told "change nothing" will mostly comply (judgement). The time cap and "never let one huge folder block the rest" are what it would not do by itself.

In Codex the model can load it unasked (C7). The harm is small, since it only restricts. It has no eval, and code can grade one: hash the target before and after, and check that the skipped folder is reported.

Lost if removed: the cap and the undo column.

## draft-only-messages

Recommendation: keep. Confidence: medium.

This one overlaps the base rule most. `CLAUDE.md:5`: "Never send, post or publish a message for me. Draft it and I send it." `draft-only-messages/SKILL.md:8`: "Never send, post, reply-send or schedule." If the base prompt is loaded, the first half of line 8 adds only "schedule" and the ban on clicking send controls.

The rest is new: saving to the drafts folder is allowed, name the recipient and channel, leave a marked gap instead of inventing a fact, and match the user's voice. The marked gap is worth the most, because invented detail in a message is a common failure (judgement).

The alternative is to move "saving a draft is allowed" and "mark missing facts" into `CLAUDE.md` and remove the skill. That costs a line in every session and loses the second guard on an action that cannot be undone. `agent-setup-review/SKILL.md:24` also says to treat draft-only rules as safety rules. At 11 lines, keep it.

It names no other skill. The scenarios `draft` and `trig/c06` cover it but have no saved run, and C10 applies to them. Lost if removed: the gap rule and the drafts-folder permission.

## sync-machines

Recommendation: keep, plus the Codex setting. Confidence: medium.

Fourteen lines. "Never delete on either side, never overwrite a newer file without asking" (line 12) goes further than `CLAUDE.md:6`, which covers only bulk deletion. "Give the user the exact commands you ran" (line 14) is close to `CLAUDE.md:8`, but that one is about commands the user will run. No conflict.

It names no other skill. It does not say how the machines are reached (host names, WSL or native Windows, which hash tool). The agent must find that out each time. One line with the usual hosts and folders would save more time than any rule in it, but the user has to supply it.

Models know rsync and hashing. The value is check-only by default and proof after copying. The scenario `sync` tests this with two local folders and no SSH, and has no saved run. In Codex the model can load it unasked (C7); check-only by default limits the harm.

Lost if removed: the check-only default and the verification step.

## task-orchestrator

Recommendation: rewrite. Confidence: high on the defects, medium on how much to cut.

What works: the commands are valid. I installed the current Codex (0.180.0) and Pi (1.12.0) in a scratch folder and every flag used in the two reference files exists. `codex exec resume` has no `--profile` option, so the fallback in `references/codex-cli.md:31` (start afresh) is the case that applies. The Pi subagent tool names match `@everyx/pi-subagent@1.4.0`, the version pinned in `home/.pi/agent/settings.shared.json`. `x-test-2` and "DeepSeek V4.1 Flash 1017" match `home/.pi/agent/models.json`. `gpt-6-luna` matches the harness default.

Defects:

- **The ownership check assumes worktrees the skill never creates.** Line 66 says to run `git diff --name-only <base>` "in the worker's worktree". Nothing tells the orchestrator to make one. Step 3 (line 32) only asks for "separate file ownership", and both launch commands run in `$repo_dir`. In a shared folder the diff lists every worker's edits and the user's own uncommitted work. The rule then rejects good results and says "Revert or discard that edit". That can destroy someone else's work, and line 32 says "Preserve existing changes". `implement/SKILL.md:19` does say "Give every worker its own worktree".
- **The standard brief forbids what a route is for.** Line 50 says "Offline: no network", and line 44 says "fill in every line, delete none". Line 18 sends work to `deepseek-pi` because it needs web search. A worker given both must fail or disobey.
- **The `luna` route is described only for Codex.** Line 22 uses `collaboration.spawn_agent`. From Claude Code or Pi there is no such tool, so the route is reported as unavailable, although `codex exec -m gpt-6-luna` works from any shell and is what the harness uses.
- Line 52 needs `docs/agents/check.md`, with no fallback if the file is missing. `implement` has one.

It is 1,271 words plus two references, and it repeats itself. Progress updates take three paragraphs (lines 81-85), and "do not silently switch model" is said in lines 22 and 26. Current models already plan, parallelise and report progress (judgement; `orch` has no saved run). What they do not know is this setup: routes, model ids, minimum effort, the brief and the ownership check. "Batch status and resume" (lines 70-77) is a separate job that has little to do with orchestration.

Lost if removed: the only record of how to reach the cheap workers. Smallest change, three edits: "Give every worker that writes its own worktree" in step 3; "Offline: no network unless the task needs search" in line 50; one line giving the `codex exec` form of the Luna route. Then run `orch` before cutting any prose.

## agent-setup-review

Recommendation: rewrite, and fix the deletion step first. Confidence: high.

- **It breaks the user's deletion rule.** `CLAUDE.md:6` requires "listing the exact targets and getting my yes". Step 4 shows only "the counts per machine and tool" (line 38). The script cannot do better: its own help says it "lists what WOULD be deleted", but it prints counts and sizes and no paths (verified). `--apply` also works out the targets again, so it can delete files that were not in the dry run the user approved.
- **Codex may start it unasked** (C7), and `home/.codex/config.toml` sets `approval_policy = "never"` with full access. The skill's own stops are then the only guard.
- **`$pr` is never counted.** The pattern in `digest.py:50` needs at least three characters. In a test log, `$tdd` and `$report` counted and `$pr` did not. It also counted `$path`, which is not a skill. A review could call `pr` unused for this reason alone.
- **Pi `$name` calls are not counted**, only `/skill:name`.
- **Unreadable files disappear.** `digest.py:163` skips a file that fails to parse and says nothing. A corrupt `.zst` left no trace and the skipped count stayed 0. Line 25 of the skill asks for "unreadable files" as a coverage gap, but the script gives no number.
- **Single-prompt sessions count as workers.** `digest.py:167` marks any session with one prompt or none as `worker_like`, and line 21 of the skill excludes those. A session where the user typed only `/retro` has zero prompts, so it is dropped from the evidence.
- **The `zstd` advice does not work as written.** Line 13 says to use the `zstd` command line tool if the module is missing, but the script has no such path and skips the files. The replacement proposed in issue #14, `uv run --with zstandard`, read a real compressed log in my test.

`prune_old.py` otherwise behaved correctly on a fake home folder: it removed the old session, its side folder and the old Codex file, and kept a new session, the memory folder and `history.jsonl`.

Line 12 uses `list_start_targets`, and line 39 uses `list_sessions` and `delete_session`. I could not check that these tools still exist, since they belong to the desktop app.

Overlap with `retro` is small. It names no other skill. The structure (scan, report, verdicts, apply) is sound and I would keep it. Issue #14 already covers the evidence source and `uv`. The other points here are new.

Lost if removed: the only tool for looking at real use across machines. Smallest change: make the dry run write the full path list to a file, show it to the user, and let `--apply` accept only that file. Then fix the three counting bugs, each with a small test, and add the Codex setting.
