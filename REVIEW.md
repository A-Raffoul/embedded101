# /autoplan Review — Embedded101

Generated: 2026-04-23
Design doc: `/Users/raffoul/.gstack/projects/embedded101/raffoul-unknown-design-20260423-001314.md`
Status: **IN PROGRESS** (CEO + Eng phases complete; DX phase and final gate pending)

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

**PENDING — to be completed next session.**

---

## Phase 4: Final Gate

**PENDING — to be completed next session.**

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
