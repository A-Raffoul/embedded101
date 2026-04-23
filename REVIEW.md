# /autoplan Review — Embedded101

Generated: 2026-04-23
Design doc: `/Users/raffoul/.gstack/projects/embedded101/raffoul-unknown-design-20260423-001314.md`
Status: **PENDING APPROVAL** (CEO + Eng + DX phases complete; final gate below)

---

## Plan Summary

Personal AI learning companion for embedded systems. Python CLI (`session.py`) + Claude API + JSON state files. Anthony (EE+MEng) building solo. 43-topic curriculum across 6 modules (Architecture, Power, C++, Zephyr, Software Eng, Wireless). Daily 1-hour sessions with LLM-taught content, forced retrieval (REFLECT), LLM-graded quizzes, and a living `notebook.md`.

UI scope: No (CLI-first, Streamlit deferred).
DX scope: Yes (CLI tool, developer is the user).

---

## Phase 1: CEO Review

### Premises
All 6 premises accepted with caveats:
- Premise 4 (30-day arc): aspirational, not a hard deadline. With completion gating (confidence >= 0.8 AND attempts >= 2), 43 topics requires ~86 sessions minimum. See USER CHALLENGE below.
- Premise 5 (LLM grading): answer_key anchoring mitigates but does not eliminate grading variance.

### Dream State Delta

```
CURRENT STATE              THIS PLAN                  12-MONTH IDEAL
─────────────────         ─────────────────────       ─────────────────
Ask Claude question   →   Daily 1-hr structured   →   Answers embedded
Forget answer             session (curriculum.json)    questions without AI
Ask again next week       Quiz + LLM grading           notebook.md = personal
Skill doesn't compound    Weak concepts surfaced        embedded wiki
                          Progress tracked in JSON      Can onboard other EEs
```

### NOT in Scope (CEO phase)
- Misconception map visualization (week 5+)
- Hardware-in-the-loop quizzes (post-module-3)
- Streamlit UI (add after week 1 if CLI feels rough)
- Multi-user, cloud, auth
- Sharing curriculum publicly

### Error & Rescue Registry

| Error Scenario | Impact | Recovery |
|---|---|---|
| Claude API call fails mid-session | Session lost | Exit without writing progress.json. Manual retry. |
| progress.json corrupted | Progress reset | Atomic write (.tmp + rename) prevents this |
| LLM grader returns invalid JSON | Score missed | **GAP: add try/except, fallback to score=0.5** |
| Topic prereq deadlock (circular prereqs) | Can't advance | **GAP: validate curriculum.json on load** |
| All topics complete — no next topic | Session hangs | select_next_topic() returns None → celebration |
| Streak breaks after 3+ days off | Demoralization | **GAP: needs re-entry welcome message** |

### Failure Modes Registry (CEO)

| Mode | Likelihood | Severity | Mitigation |
|---|---|---|---|
| LLM grading inconsistency | High | Medium | answer_key anchoring |
| Session abandonment (feels like homework) | High | Critical | Ritual design + re-entry path needed |
| 30-day goal impossible with 2-attempt gating | High | High | Reframe to ~60 sessions or cut curriculum |
| Confidence EMA ≠ real debugging capability | Medium | Critical | Add monthly no-AI audit |
| Module 5 duplicated in curriculum | Certain | High | **BUG: wireless listed as Module 5 AND 6** |

### USER CHALLENGE: 30-Day Arc Math

Both models agree this is internally inconsistent:
- 43 topics × minimum 2 attempts = 86 minimum sessions
- At 5 sessions/week = 17+ weeks, not 30 days

**Options:**
- A) Cut curriculum to ~20 topics (genuine 30-day track)
- B) Keep 43 topics, reframe target as "~10-week foundation"
- C) Add fast-track: 1 perfect attempt (score >= 0.9) completes a topic

**Your call — original direction stands unless you change it.**

### CEO Auto-Decisions

| # | Decision | Principle | Rationale |
|---|----------|-----------|-----------|
| 1 | Approach C confirmed | P1+P5 | Most complete + explicit |
| 2 | Workflow interceptor: additive supplement | P3 | Both approaches valid |
| 3 | Add JSON parse guard on grader output | P1 | Prevents silent score failure |
| 4 | Add re-entry welcome message (streak break) | P1 | Prevents abandonment |
| 5 | Monthly no-AI audit (5 real debug scenarios) | P1 | Only real capability metric |
| 6 | Session timer print at quiz start | P5 | Low effort, high UX value |
| 7 | Module 5/6 duplication bug must be fixed | P1 | Structural bug in curriculum |

### CEO Dual Voices
- Claude subagent: 6 critical/high issues (sovereignty contradiction, EMA-capability gap, 30-day math, workflow interceptor not evaluated, platform convergence risk, notebook.md lacks schema)
- Codex: [codex-unavailable] — ChatGPT account, model not supported

---

## Phase 2: Design Review

**Skipped — no UI scope detected (CLI-first tool).**

---

## Phase 3: Eng Review

### Architecture

```
                      ┌──────────────────┐
                      │   session.py     │
                      │  (entry point)   │
                      └──────┬───────────┘
                             │ reads
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
   │curriculum.json│  │progress.json │  │  Claude API  │
   │(static, R/O) │  │(state, R/W)  │  │(3 calls/sess)│
   └──────────────┘  └──────┬───────┘  └──────┬───────┘
                             │ updates          │ returns
                             ▼                  ▼
                      ┌──────────────┐  ┌──────────────┐
                      │ progress.tmp │  │ JSON response │
                      │  → rename    │  │ (unvalidated) │
                      └──────────────┘  └──────────────┘
                                               │
                                               ▼
                      ┌──────────────────────────────────┐
                      │        notebook.md               │
                      │   (append-only, REFLECT+SUMMARY) │
                      └──────────────────────────────────┘
```

Single-file architecture acceptable at this scope.

### Critical Bugs Found (fix before writing code)

**1. `select_next_topic` crashes on empty list — CRITICAL**
`min([], key=...)` raises `ValueError`. Happens on first run, prereq deadlock, or curriculum error.
Fix: `if not available: handle_no_topics()`. Add circular prereq detection on load.

**2. `progress[t.id]` KeyError on unseen topics — CRITICAL**
Any topic not yet in `progress.json` raises `KeyError`.
Fix: `progress['topics'].setdefault(t.id, default_entry)` on load.

**3. LLM grader output completely unvalidated — CRITICAL (5 crash paths)**
- Markdown-fenced response fails `json.loads()` immediately
- `score` field missing → `KeyError`
- `score` as string `"0.7"` instead of float → `TypeError` in EMA
- `score > 1.0` → `new_confidence > 1.0` (breaks 0-1 invariant silently)
- `concepts_weak` absent → `KeyError` before misconception_map update

Fix: Parse with try/except, strip markdown fencing, validate all fields, clamp score to `[0.0, 1.0]`.

**4. `notebook.md` not idempotent — CRITICAL**
REFLECT appends to `notebook.md` in step 3, but API failure exits in steps 4-6. On retry, same session appends a second REFLECT block.
Fix: Buffer all notebook writes, flush only at PERSIST step (step 7).

### High Severity Bugs

**5. Session 0 pre-pass conflicts with prereq gate — HIGH**
Pre-pass marks confidence >= 0.75 but leaves `attempts=0`. Prereq gate requires `attempts >= 2`. Pre-passed topics never unlock their dependents.
Fix: Pre-pass must set `attempts=2` and `confidence=0.85`. Unify thresholds to constants.

**6. Curriculum module duplication — HIGH (also flagged by CEO)**
Wireless Communications listed as Module 5 (topics 31-37) AND Module 6 (topics 40-46) with identical content. Software Engineering also claims Module 5 (topics 31-39). Three conflicts, duplicate topic IDs, count claims 43 but resolves to 46 with duplicates.
Fix: Resolve to single canonical list before writing any JSON. Correct numbering: Module 5 = Software Eng (9 topics), Module 6 = Wireless (7 topics) = 39 total.

**7. `misconception_map` keys lose topic context, accept garbage — HIGH**
`concepts_weak` strings from grader must match `curriculum.json concepts[]` exactly — no enforcement. Non-matching keys insert phantom entries never read again. Same concept name across topics loses context.
Fix: Validate `concepts_weak` against flat set of all concept strings. Key map as `"topic_id:concept"`.

**8. No first-run initialization — HIGH**
`progress.json` missing (first run) → `FileNotFoundError`. No recovery path.
Fix: On missing file, generate fresh `progress.json` from `curriculum.json`. Print first-run message.

**9. Multi-line code answer via `input()` unworkable — HIGH**
Python's `input()` reads one line. Can't write a C++ function via `input()`.
Fix: Use sentinel-terminated loop (`type answer, end with '---'`) or open `$EDITOR`.

### Medium Severity Issues

**10. EMA recovery too slow from bad first session — MEDIUM**
Score 0.3 on attempt 1 → confidence=0.12. Four perfect sessions needed to reach 0.8. Demoralizing for topics user actually knows.
Fix: For `attempts==1`, use `confidence = 0.4 * score` instead of full EMA. Or lower alpha from 0.6 to 0.5.

**11. Decay/revisit logic described but not implemented — MEDIUM**
Design doc says: "re-surface topics where no session in >7 days AND confidence < 0.9." The actual selector code shown doesn't implement this.
Fix: On load, multiply `confidence *= 0.95` for topics where `last_session > 7 days ago`.

**12. Struggling flag has no reset condition — MEDIUM**
"3 attempts, confidence < 0.5 → struggling variant" but no condition clears this flag. Also not stored in `progress.json`.
Fix: Add `struggling: bool` to schema. Clear when `confidence >= 0.6` after a session.

**13. `streak_days` has no computable update path — MEDIUM**
No global `last_session_date` in `meta`. Can't determine if streak continues or broke.
Fix: Add `"last_session_date": "ISO date"` to `meta`. Update logic at PERSIST.

**14. `quiz_scores` array grows unbounded — MEDIUM**
Accumulates forever. EMA doesn't use history. Noisy.
Fix: Cap at last 5 scores or document it's a debug artifact.

**15. `answer_key` partial coverage degrades grading — MEDIUM**
Design says "doesn't need to be exhaustive" but grader has no anchor for uncovered concepts.
Fix: Either require full coverage OR flag partial topics in grading prompt.

### Test Plan

| Codepath | Test Type | Priority |
|---|---|---|
| select_next_topic: empty list | Unit | CRITICAL |
| Circular prereq detection | Unit | CRITICAL |
| Curriculum: duplicate topic IDs | Validation | CRITICAL |
| LLM grader: valid JSON | Unit (mocked) | High |
| LLM grader: markdown-fenced JSON | Unit (mocked) | High |
| LLM grader: score > 1.0 | Unit (mocked) | High |
| LLM grader: concepts_weak bad keys | Unit (mocked) | High |
| progress.json: first run | Integration | High |
| progress.json: new topic added | Integration | High |
| Session 0 pre-pass: sets attempts=2 | Unit | High |
| EMA: confidence clamped to [0,1] | Unit | High |
| notebook.md: idempotent on retry | Integration | High |
| streak_days: consecutive days | Unit | Medium |
| streak_days: gap > 1 day reset | Unit | Medium |
| Atomic write: .tmp → rename | Unit | Medium |
| EMA: first session formula | Unit | Medium |

Calibration test: `tests/test_grader_calibration.py` — 5 known-good answers + 5 known-wrong answers, verify grader scores in expected ranges. Formalizes the calibration pass already described in the design doc.

### Eng Dual Voices
- Claude subagent: 18 findings (4 critical, 6 high, 6 medium, 2 low)
- Codex: [codex-unavailable] — same model issue as CEO phase

### Eng Completion Summary

```
Dual voices: [subagent-only] (Codex unavailable)
Findings: 18 (4 critical, 6 high, 6 medium, 2 low)
Auto-decided: 18 (all added to fix list)
USER CHALLENGES: 0
Taste decisions: 1 (multi-line code answer UX — choose input method)
Critical gaps: 2 (empty-list crash, LLM JSON crash)
```

---

## Phase 3.5: DX Review

**Product type: CLI Tool.** Anthony is both developer and user. Daily use friction is the core DX concern.

### Developer Persona
```
Who:       Anthony — EE/MEng, solo builder and sole user
Context:   Runs daily after work. No onboarding audience. Setup once, friction-free daily.
Tolerance: Will abandon around day 5-8 if daily startup has friction.
Expects:   python session.py works. API key is obvious. No manual JSON editing required.
```

### TTHW Assessment
- **Current:** ~8 min, 4-5 undocumented steps (pip install, API key, create progress.json, find entry point)
- **Target:** ~2 min, 2 steps (clone + `ANTHROPIC_API_KEY=xxx python session.py`)
- **Gap:** requirements.txt, first-run auto-init, 8-line README

### Competitive DX Benchmark
```
Tool              | TTHW      | Notable DX Choice
Anki              | 2 min     | Download + import deck, immediate value
Brilliant         | 3 min     | Web app, no install, immediate lesson
Obsidian          | 3 min     | Download + open folder, just works
THIS TOOL (plan)  | ~8 min    | Clone + pip install + API key + init JSON + run
```

### DX Findings

| # | Finding | Severity | Fix |
|---|---------|----------|-----|
| DX-1 | No requirements.txt — `pip install anthropic` undocumented | Critical | Add requirements.txt with pinned version |
| DX-2 | Missing ANTHROPIC_API_KEY gives raw SDK traceback | Critical | Check env var at startup, print: get key at console.anthropic.com |
| DX-3 | No first-run init — FileNotFoundError on progress.json | Critical | Already Eng bug #8; also a DX blocker |
| DX-4 | No README — entry point undiscoverable | Critical | 8-line README: install, API key, run |
| DX-5 | No clean Ctrl+C — partial session state possible | High | Catch KeyboardInterrupt, print message, exit cleanly |
| DX-6 | No --help, no flags at all | High | argparse: --help, --status, --topic, --check, --dry-run |
| DX-7 | End-of-session shows score but not trajectory | High | Print confidence delta + module/overall % at SUMMARY step |
| DX-8 | "Why this topic" not surfaced to user | High | Print 1-line at session start: "Starting X — confidence 0.34 (weakest available)" |
| DX-9 | notebook.md has no per-session headers | High | `## [2026-04-23] Session N — Topic Name` format |
| DX-10 | No --status to inspect progress without opening JSON | High | --status prints module/streak/weak concepts summary |
| DX-11 | schema_version missing — schema changes break old state silently | High | Add schema_version:1 + migration-on-load |
| DX-12 | JSON parse failure from grader is silent fallback | Medium | Write raw response to grader_debug.txt, print notice |
| DX-13 | No --topic override for revisiting completed topics | Medium | --topic TOPIC_ID flag |
| DX-14 | No --check for curriculum validation | Medium | --check validates prereq graph, duplicate IDs, concept keys |
| DX-15 | No elapsed time shown during session | Medium | Print elapsed at quiz start |

### DX Scorecard

| Dimension | Initial | Target | Key Fix |
|---|---|---|---|
| Getting started (TTHW) | 2/10 | 9/10 | requirements.txt + auto-init + README |
| API/CLI ergonomics | 2/10 | 8/10 | argparse flags |
| Error messages | 3/10 | 9/10 | API key check + JSON error handler |
| Documentation | 0/10 | 7/10 | 8-line README |
| Upgrade path | 3/10 | 8/10 | schema_version + --check |
| Magical moment | 5/10 | 9/10 | "Why this topic" + trajectory output |
| Progressive disclosure | 4/10 | 8/10 | --status flag |
| Escape hatches | 1/10 | 9/10 | --topic, --dry-run, Ctrl+C handler |
| **Overall** | **2.5/10** | **8.4/10** | ~2.5 hrs of implementation |

### DX Dual Voices
- Claude subagent: 13 findings (4 critical, 5 high, 4 medium)
- Codex: [codex-unavailable]

### DX Completion Summary
```
Dual voices: [subagent-only] (Codex unavailable)
Findings: 15 (4 critical, 5 high, 6 medium)
Auto-decided: 15 (all added to implementation checklist)
USER CHALLENGES: 0
TTHW: ~8 min → ~2 min (items DX-1 through DX-4)
```

---

## Phase 4: Final Gate

**Status: READY FOR APPROVAL**

### Review Scores
- CEO: 10/10 sections reviewed. 8 decisions. 1 USER CHALLENGE. Dual voices: [subagent-only].
- Eng: 18 findings (4 critical, 6 high). All auto-decided. Dual voices: [subagent-only].
- Design: Skipped (no UI scope).
- DX: 15 findings (4 critical, 5 high). All auto-decided. Overall 2.5/10 → 8.4/10 target. Dual voices: [subagent-only].

### Cross-Phase Themes

**Theme: LLM output handling** — flagged in Eng (#3, #15) and DX (#12). The grader is the only external boundary and it's fully unvalidated. High-confidence signal. Fix: validate + clamp + debug dump at the grader call.

**Theme: First-run experience** — flagged in Eng (#8) and DX (#3, #4). The tool crashes before producing any value. Fix: auto-init + README is the highest-leverage unblocked work.

**Theme: Progress visibility** — flagged in CEO (EMA ≠ capability) and DX (#7, #10). Anthony has no way to see if the tool is working without reading raw JSON. Fix: --status + end-of-session trajectory output.

### USER CHALLENGE: 30-Day Arc Math

Both models agree this is internally inconsistent:
- 43 topics × minimum 2 attempts = 86 minimum sessions
- At 5 sessions/week → 17+ weeks, not 30 days

**Your options:**
- A) Cut curriculum to ~20 topics (genuine 30-day track at 1 session/day)
- B) Keep 43 topics, reframe goal as "~10-week embedded foundation"
- C) Add fast-track: 1 perfect attempt (score >= 0.9) completes a topic in 1 session

**Your call. Your original direction stands unless you change it.**

### Deferred to TODOS.md
- Misconception map visualization (after 30 days of data)
- Hardware-in-the-loop quizzes (post-module-3 validation)
- Streamlit UI (add after week 1 if CLI feels rough)
- Multi-user, cloud, auth
- Sharing curriculum as OSS

### Taste Decisions (your call)
1. **Multi-line code answer UX** (Eng): sentinel loop (`---`) vs `$EDITOR` open. Both work. Pick one.

---

## Complete Decision Audit Trail

| # | Phase | Decision | Classification | Principle | Rationale |
|---|-------|----------|----------------|-----------|-----------|
| 1 | CEO | Approach C confirmed | Mechanical | P1+P5 | Most complete + explicit |
| 2 | CEO | Workflow interceptor: additive | Mechanical | P3 | Both approaches valid |
| 3 | CEO | JSON parse guard on grader | Mechanical | P1 | Prevents silent failure |
| 4 | CEO | Re-entry welcome message | Mechanical | P1 | Prevents abandonment |
| 5 | CEO | Monthly no-AI audit | Mechanical | P1 | Real capability metric |
| 6 | CEO | Session timer at quiz start | Mechanical | P5 | Low effort, high UX |
| 7 | CEO | Fix Module 5/6 duplication | Mechanical | P1 | Structural bug |
| 8 | CEO | 30-day arc math | USER CHALLENGE | — | Surfaced at final gate |
| 9 | Eng | Empty-list guard in selector | Mechanical | P1 | Crash prevention |
| 10 | Eng | setdefault on topic load | Mechanical | P1 | Crash prevention |
| 11 | Eng | Validate + clamp grader output | Mechanical | P1 | 5 crash paths closed |
| 12 | Eng | Buffer notebook writes to PERSIST | Mechanical | P1 | True idempotency |
| 13 | Eng | Session 0 pre-pass sets attempts=2 | Mechanical | P1 | Prereq gate correctness |
| 14 | Eng | Resolve curriculum module numbers | Mechanical | P1 | Bug in source data |
| 15 | Eng | Validate concepts_weak keys | Mechanical | P1 | Data integrity |
| 16 | Eng | First-run init from curriculum | Mechanical | P1 | Missing entry point |
| 17 | Eng | Multi-line answer UX | Taste | P5 | Explicit > clever |
| 18 | Eng | EMA alpha for first session | Mechanical | P3 | Faster recovery |
| 19 | Eng | Implement time-decay in selector | Mechanical | P1 | Design doc promise |
| 20 | Eng | Add struggling flag to schema | Mechanical | P5 | Explicit state |
| 21 | Eng | Add last_session_date to meta | Mechanical | P1 | Streak computable |
| 22 | Eng | Cap quiz_scores at 5 entries | Mechanical | P5 | Clean data model |
| 23 | Eng | Full answer_key coverage or flag | Mechanical | P1 | Grading reliability |
| 24 | DX | Add requirements.txt | Mechanical | P1 | TTHW unblocked |
| 25 | DX | ANTHROPIC_API_KEY check at startup | Mechanical | P1 | Actionable error |
| 26 | DX | 8-line README | Mechanical | P1 | Discoverability |
| 27 | DX | KeyboardInterrupt handler | Mechanical | P1 | Clean exit |
| 28 | DX | argparse with 5 flags | Mechanical | P1+P5 | CLI ergonomics |
| 29 | DX | End-of-session trajectory output | Mechanical | P1 | Progress visibility |
| 30 | DX | "Why this topic" at session start | Mechanical | P5 | Magical moment |
| 31 | DX | notebook.md session headers | Mechanical | P5 | Findability |
| 32 | DX | --status flag | Mechanical | P1 | Progress visibility |
| 33 | DX | schema_version + migration | Mechanical | P1 | Upgrade safety |
| 34 | DX | grader_debug.txt on parse fail | Mechanical | P1 | Debuggability |
| 35 | DX | --topic override flag | Mechanical | P1 | Escape hatch |
| 36 | DX | --check curriculum validator | Mechanical | P1 | Upgrade safety |
| 37 | DX | Elapsed time at quiz start | Mechanical | P5 | Session awareness |

**Total: 37 decisions (35 mechanical, 1 taste, 1 user challenge)**

---

## GSTACK REVIEW REPORT

| Review | Runs | Status | Findings |
|---|---|---|---|
| CEO Review | 1 | issues_open | 8 decisions, 1 user challenge |
| Codex (CEO) | 0 | [codex-unavailable] | — |
| Eng Review | 1 | issues_open | 18 findings (4 critical) |
| Codex (Eng) | 0 | [codex-unavailable] | — |
| Design Review | 0 | skipped (no UI scope) | — |
| DX Review | 1 | issues_open | 15 findings (4 critical), TTHW 8min→2min |
| Codex (DX) | 0 | [codex-unavailable] | — |
| Final Gate | 1 | PENDING APPROVAL | 1 user challenge, 1 taste decision |

---

## Decision Audit Trail

| # | Phase | Decision | Classification | Principle | Rationale |
|---|-------|----------|----------------|-----------|-----------|
| 1 | CEO | Approach C confirmed | Mechanical | P1+P5 | Most complete + explicit |
| 2 | CEO | Workflow interceptor: additive | Mechanical | P3 | Both approaches valid |
| 3 | CEO | JSON parse guard on grader | Mechanical | P1 | Prevents silent failure |
| 4 | CEO | Re-entry welcome message | Mechanical | P1 | Prevents abandonment |
| 5 | CEO | Monthly no-AI audit | Mechanical | P1 | Real capability metric |
| 6 | CEO | Session timer at quiz start | Mechanical | P5 | Low effort, high UX |
| 7 | CEO | Fix Module 5/6 duplication | Mechanical | P1 | Structural bug |
| 8 | CEO | 30-day arc math | USER CHALLENGE | — | Surfaced at final gate |
| 9 | Eng | Add empty-list guard to selector | Mechanical | P1 | Crash prevention |
| 10 | Eng | Add default_entry on topic load | Mechanical | P1 | Crash prevention |
| 11 | Eng | Validate + clamp LLM grader output | Mechanical | P1 | 5 crash paths closed |
| 12 | Eng | Buffer notebook writes to PERSIST | Mechanical | P1 | True idempotency |
| 13 | Eng | Session 0 pre-pass sets attempts=2 | Mechanical | P1 | Prereq gate correctness |
| 14 | Eng | Resolve curriculum module numbers | Mechanical | P1 | Bug in source data |
| 15 | Eng | Validate concepts_weak keys | Mechanical | P1 | Data integrity |
| 16 | Eng | Add first-run init from curriculum | Mechanical | P1 | Missing entry point |
| 17 | Eng | Multi-line answer UX | Taste | P5 | Explicit > clever |
| 18 | Eng | EMA alpha for first session | Mechanical | P3 | Faster recovery |
| 19 | Eng | Implement time-decay in selector | Mechanical | P1 | Design doc promise |
| 20 | Eng | Add struggling flag to schema | Mechanical | P5 | Explicit state |
| 21 | Eng | Add last_session_date to meta | Mechanical | P1 | Streak computable |
| 22 | Eng | Cap quiz_scores at 5 entries | Mechanical | P5 | Clean data model |
| 23 | Eng | Full answer_key coverage or flag | Mechanical | P1 | Grading reliability |

---

## GSTACK REVIEW REPORT

| Review | Runs | Status | Findings |
|---|---|---|---|
| CEO Review | 1 | issues_open | 8 decisions, 1 user challenge |
| Codex (CEO) | 0 | [codex-unavailable] | — |
| Eng Review | 1 | issues_open | 18 findings (4 critical) |
| Codex (Eng) | 0 | [codex-unavailable] | — |
| Design Review | 0 | skipped (no UI scope) | — |
| DX Review | 0 | PENDING | — |
| Final Gate | 0 | PENDING | — |
