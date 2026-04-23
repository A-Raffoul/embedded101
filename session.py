#!/usr/bin/env python3
"""Embedded101 — daily embedded systems learning session."""

import argparse
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import anthropic

SCRIPT_DIR = Path(__file__).parent.resolve()
CURRICULUM_FILE = SCRIPT_DIR / "curriculum.json"
PROGRESS_FILE = SCRIPT_DIR / "progress.json"
NOTEBOOK_FILE = SCRIPT_DIR / "notebook.md"
GRADER_DEBUG_FILE = SCRIPT_DIR / "grader_debug.txt"

COMPLETION_THRESHOLD = 0.8
PREREQ_THRESHOLD = 0.8
PREREQ_ATTEMPTS = 2
STRUGGLING_THRESHOLD = 0.5
STRUGGLING_ATTEMPTS = 3
FAST_TRACK_THRESHOLD = 0.9
DECAY_DAYS = 7
DECAY_FACTOR = 0.95
EMA_ALPHA = 0.6
SCHEMA_VERSION = 1


# ── data loading ──────────────────────────────────────────────────────────────

def load_curriculum():
    if not CURRICULUM_FILE.exists():
        sys.exit(f"Error: curriculum.json not found at {CURRICULUM_FILE}\nRun from the embedded101 directory.")
    with open(CURRICULUM_FILE) as f:
        curriculum = json.load(f)
    _validate_curriculum(curriculum)
    return curriculum


def _validate_curriculum(curriculum):
    ids = [t["id"] for t in curriculum]
    if len(ids) != len(set(ids)):
        dupes = [x for x in ids if ids.count(x) > 1]
        sys.exit(f"Error: duplicate topic IDs in curriculum.json: {set(dupes)}")
    id_set = set(ids)
    for topic in curriculum:
        for prereq in topic.get("prereqs", []):
            if prereq not in id_set:
                sys.exit(f"Error: topic '{topic['id']}' has unknown prereq '{prereq}'")
    _check_circular_prereqs(curriculum)


def _check_circular_prereqs(curriculum):
    deps = {t["id"]: set(t.get("prereqs", [])) for t in curriculum}
    visited, in_stack = set(), set()

    def dfs(node):
        visited.add(node)
        in_stack.add(node)
        for dep in deps.get(node, []):
            if dep not in visited:
                dfs(dep)
            elif dep in in_stack:
                sys.exit(f"Error: circular prereq detected involving '{node}' and '{dep}'")
        in_stack.discard(node)

    for node in deps:
        if node not in visited:
            dfs(node)


def load_progress(curriculum):
    if not PROGRESS_FILE.exists():
        return _init_progress(curriculum)
    with open(PROGRESS_FILE) as f:
        progress = json.load(f)
    progress = _migrate_progress(progress)
    _backfill_topics(progress, curriculum)
    _apply_decay(progress, curriculum)
    return progress


def _init_progress(curriculum):
    print("First run — initialising progress.json from curriculum.")
    progress = {
        "schema_version": SCHEMA_VERSION,
        "topics": {},
        "misconception_map": {},
        "meta": {
            "sessions_completed": 0,
            "streak_days": 0,
            "last_session_date": None,
        },
    }
    for topic in curriculum:
        progress["topics"][topic["id"]] = _default_entry()
    _save_progress(progress)
    return progress


def _default_entry():
    return {
        "status": "not_started",
        "confidence": 0.0,
        "attempts": 0,
        "last_session": None,
        "quiz_scores": [],
        "struggling": False,
    }


def _migrate_progress(progress):
    version = progress.get("schema_version", 0)
    if version < 1:
        progress["schema_version"] = 1
        progress.setdefault("misconception_map", {})
        progress.setdefault("meta", {"sessions_completed": 0, "streak_days": 0, "last_session_date": None})
        progress["meta"].setdefault("last_session_date", None)
        for tid, entry in progress.get("topics", {}).items():
            entry.setdefault("struggling", False)
            entry.setdefault("quiz_scores", [])
    return progress


def _backfill_topics(progress, curriculum):
    for topic in curriculum:
        if topic["id"] not in progress["topics"]:
            progress["topics"][topic["id"]] = _default_entry()


def _apply_decay(progress, curriculum):
    today = date.today()
    for topic in curriculum:
        entry = progress["topics"][topic["id"]]
        last = entry.get("last_session")
        if last and entry["confidence"] >= COMPLETION_THRESHOLD:
            last_date = datetime.fromisoformat(last).date()
            if (today - last_date).days > DECAY_DAYS:
                entry["confidence"] = round(entry["confidence"] * DECAY_FACTOR, 4)


def _save_progress(progress):
    tmp = PROGRESS_FILE.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(progress, f, indent=2)
    tmp.rename(PROGRESS_FILE)


# ── topic selection ───────────────────────────────────────────────────────────

def prereqs_met(topic, progress):
    for prereq_id in topic.get("prereqs", []):
        entry = progress["topics"].get(prereq_id, _default_entry())
        if entry["confidence"] < PREREQ_THRESHOLD or entry["attempts"] < PREREQ_ATTEMPTS:
            return False
    return True


def select_next_topic(progress, curriculum):
    available = [t for t in curriculum if prereqs_met(t, progress)
                 and progress["topics"][t["id"]]["status"] != "complete"]
    if not available:
        # Check if everything is complete
        all_complete = all(
            progress["topics"][t["id"]]["status"] == "complete" for t in curriculum
        )
        if all_complete:
            return None, "complete"
        return None, "deadlock"
    return min(available, key=lambda t: progress["topics"][t["id"]]["confidence"]), "ok"


# ── LLM calls ─────────────────────────────────────────────────────────────────

def make_client():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit(
            "Error: ANTHROPIC_API_KEY not set.\n"
            "Get your key at https://console.anthropic.com\n"
            "Then run:  export ANTHROPIC_API_KEY=sk-ant-..."
        )
    return anthropic.Anthropic(api_key=key)


def llm_intro(client, topic, progress):
    prereq_names = [t_id for t_id in topic.get("prereqs", [])]
    prompt = (
        f"Teach '{topic['name']}' in about 20 minutes of reading.\n"
        f"The student is Anthony: EE/MEng background. He understands electronics fundamentals "
        f"but is building embedded software intuition.\n"
        f"He already knows: {', '.join(prereq_names) if prereq_names else 'this is a foundational topic'}.\n"
        f"Structure:\n"
        f"1. One concrete worked example using real register/address/code values (not pseudocode).\n"
        f"2. Cover these concepts: {', '.join(topic['concepts'])}.\n"
        f"3. End with a single 'so what' sentence — why does this matter in real embedded code?\n"
        f"Be dense. No padding. He learns fast."
    )
    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


def llm_generate_quiz(client, topic):
    prompt = (
        f"Generate exactly 3 quiz questions for '{topic['name']}'.\n"
        f"Concepts to cover: {', '.join(topic['concepts'])}.\n"
        f"Format:\n"
        f"Q1 (conceptual): ...\n"
        f"Q2 (conceptual): ...\n"
        f"Q3 (code/practical): ...\n"
        f"Q3 must involve either reading/writing a register, interpreting a code snippet, "
        f"or predicting behaviour of a piece of embedded C/C++.\n"
        f"No multiple choice. Free-text answers only."
    )
    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


def llm_grade(client, topic, questions_text, answers):
    answer_key_str = json.dumps(topic.get("answer_key", {}), indent=2)
    answers_str = "\n".join(f"Q{i+1}: {a}" for i, a in enumerate(answers))
    prompt = (
        f"You are grading an embedded systems quiz.\n"
        f"Topic: {topic['name']}\n"
        f"Concepts: {', '.join(topic['concepts'])}\n\n"
        f"Questions:\n{questions_text}\n\n"
        f"Correct answer guidance:\n{answer_key_str}\n\n"
        f"Student answers:\n{answers_str}\n\n"
        f"Return ONLY valid JSON (no markdown fencing) in this exact format:\n"
        f'{{"score": 0.0, "feedback": "...", "concepts_weak": [...]}}\n\n'
        f"score: 0.0–1.0 average across all 3 questions. "
        f"Be strict. Partial understanding = 0.5. Wrong mental model = 0.2.\n"
        f"concepts_weak: list of concept strings from this list that were weak: {topic['concepts']}\n"
        f"Only include concepts from that list, spelled exactly as shown."
    )
    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=400,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.content[0].text.strip()
    return _parse_grader_response(raw, topic)


def _parse_grader_response(raw, topic):
    # Strip markdown fencing if present
    text = raw
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        _write_grader_debug(raw)
        print(f"\n[grader] Could not parse response — using default score 0.5. Raw saved to {GRADER_DEBUG_FILE.name}.")
        return {"score": 0.5, "feedback": "Grader response could not be parsed.", "concepts_weak": []}

    # Validate and clamp
    score = result.get("score", 0.5)
    try:
        score = float(score)
    except (TypeError, ValueError):
        score = 0.5
    score = max(0.0, min(1.0, score))
    result["score"] = score

    feedback = result.get("feedback", "")
    if not isinstance(feedback, str):
        feedback = str(feedback)
    result["feedback"] = feedback

    # Validate concepts_weak against known concepts
    known = set(topic.get("concepts", []))
    raw_weak = result.get("concepts_weak", [])
    if not isinstance(raw_weak, list):
        raw_weak = []
    valid_weak = [c for c in raw_weak if c in known]
    invalid = [c for c in raw_weak if c not in known]
    if invalid:
        print(f"[grader] Ignoring unknown concept keys: {invalid}")
    result["concepts_weak"] = valid_weak

    return result


def _write_grader_debug(raw):
    with open(GRADER_DEBUG_FILE, "a") as f:
        f.write(f"\n--- {datetime.now().isoformat()} ---\n")
        f.write(raw)
        f.write("\n")


# ── input helpers ─────────────────────────────────────────────────────────────

def get_multiline_input(prompt):
    """Read multi-line input terminated by a line containing only '---'."""
    print(prompt)
    print("(Type your answer. Enter '---' on its own line when done.)")
    lines = []
    while True:
        try:
            line = input()
        except KeyboardInterrupt:
            raise
        if line.strip() == "---":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def get_single_input(prompt):
    print(prompt)
    return input("> ").strip()


# ── notebook ──────────────────────────────────────────────────────────────────

class NotebookBuffer:
    """Buffers notebook writes; only flushes to disk at PERSIST step."""

    def __init__(self):
        self._entries = []

    def add(self, text):
        self._entries.append(text)

    def flush(self, session_num, topic_name):
        today = date.today().isoformat()
        header = f"\n## [{today}] Session {session_num} — {topic_name}\n"
        content = header + "\n".join(self._entries) + "\n"
        with open(NOTEBOOK_FILE, "a") as f:
            f.write(content)


# ── EMA and scoring ───────────────────────────────────────────────────────────

def update_confidence(entry, quiz_score):
    old = entry["confidence"]
    attempts = entry["attempts"]
    if attempts == 0:
        # First session: gentler initial penalty
        new = 0.4 * quiz_score
    else:
        new = EMA_ALPHA * old + (1 - EMA_ALPHA) * quiz_score
    new = max(0.0, min(1.0, round(new, 4)))
    entry["confidence"] = new
    entry["attempts"] += 1
    # Cap quiz_scores history at 5
    entry["quiz_scores"].append(round(quiz_score, 3))
    entry["quiz_scores"] = entry["quiz_scores"][-5:]
    # Update status
    if new >= COMPLETION_THRESHOLD and entry["attempts"] >= PREREQ_ATTEMPTS:
        entry["status"] = "complete"
    elif entry["status"] == "not_started":
        entry["status"] = "in_progress"
    # Update struggling flag
    if entry["attempts"] >= STRUGGLING_ATTEMPTS and new < STRUGGLING_THRESHOLD:
        entry["struggling"] = True
    elif new >= 0.6:
        entry["struggling"] = False
    entry["last_session"] = datetime.now().isoformat()


def update_misconception_map(progress, topic, concepts_weak):
    topic_id = topic["id"]
    for concept in concepts_weak:
        key = f"{topic_id}:{concept}"
        current = progress["misconception_map"].get(key, 1.0)
        # Decay confidence in this concept
        progress["misconception_map"][key] = round(current * 0.7, 4)


def update_streak(progress):
    today = date.today().isoformat()
    last = progress["meta"].get("last_session_date")
    if last is None:
        progress["meta"]["streak_days"] = 1
    elif last == today:
        pass  # Already ran today
    elif (date.today() - date.fromisoformat(last)).days == 1:
        progress["meta"]["streak_days"] += 1
    else:
        # Gap — re-entry
        gap = (date.today() - date.fromisoformat(last)).days
        print(f"\nWelcome back! It's been {gap} days. Streak reset to 1 — but you're here, that's what matters.")
        progress["meta"]["streak_days"] = 1
    progress["meta"]["last_session_date"] = today
    progress["meta"]["sessions_completed"] += 1


# ── status display ────────────────────────────────────────────────────────────

def print_status(progress, curriculum):
    topics_by_module = {}
    for topic in curriculum:
        m = topic["module"]
        topics_by_module.setdefault(m, []).append(topic)

    total = len(curriculum)
    completed = sum(1 for t in curriculum if progress["topics"][t["id"]]["status"] == "complete")
    print(f"\n{'─'*50}")
    print(f"Overall: {completed}/{total} topics complete ({100*completed//total}%)")
    print(f"Streak: {progress['meta']['streak_days']} days | Sessions: {progress['meta']['sessions_completed']}")

    for module_num, topics in sorted(topics_by_module.items()):
        done = sum(1 for t in topics if progress["topics"][t["id"]]["status"] == "complete")
        print(f"\nModule {module_num}: {done}/{len(topics)} complete")
        for topic in topics:
            entry = progress["topics"][topic["id"]]
            status_char = "✓" if entry["status"] == "complete" else ("→" if prereqs_met(topic, progress) else "·")
            conf = f"{entry['confidence']:.2f}"
            struggling = " [struggling]" if entry.get("struggling") else ""
            print(f"  {status_char} {topic['name']} (conf: {conf}, attempts: {entry['attempts']}){struggling}")

    # Top weak concepts
    weak = sorted(progress["misconception_map"].items(), key=lambda x: x[1])[:5]
    if weak:
        print("\nWeakest concepts:")
        for key, score in weak:
            topic_id, concept = key.split(":", 1)
            print(f"  {concept} ({topic_id}) — confidence {score:.2f}")
    print(f"{'─'*50}\n")


# ── curriculum check ──────────────────────────────────────────────────────────

def run_check(curriculum, progress):
    print("Checking curriculum integrity...")
    # Curriculum validation already ran in load_curriculum()
    print("  ✓ No duplicate topic IDs")
    print("  ✓ All prereqs reference existing topics")
    print("  ✓ No circular prereqs")

    # Check concept key consistency vs misconception_map
    known_keys = set()
    for topic in curriculum:
        for concept in topic.get("concepts", []):
            known_keys.add(f"{topic['id']}:{concept}")
    orphans = [k for k in progress["misconception_map"] if k not in known_keys]
    if orphans:
        print(f"  ⚠ Orphaned misconception_map keys (concepts renamed/removed): {orphans}")
    else:
        print("  ✓ No orphaned misconception_map keys")

    # Check answer_key coverage
    for topic in curriculum:
        concepts = set(topic.get("concepts", []))
        covered = set(topic.get("answer_key", {}).keys())
        missing = concepts - covered
        if missing:
            print(f"  ⚠ {topic['id']}: answer_key missing concepts: {missing}")
    print("Check complete.\n")


# ── main session ──────────────────────────────────────────────────────────────

def run_session(progress, curriculum, topic, client):
    entry = progress["topics"][topic["id"]]
    session_num = progress["meta"]["sessions_completed"] + 1
    notebook = NotebookBuffer()
    session_start = time.time()

    # Why this topic
    reason = f"confidence {entry['confidence']:.2f}"
    if entry["attempts"] == 0:
        reason = "first attempt"
    elif entry.get("struggling"):
        reason = "you've been struggling here — let's go from first principles"
    print(f"\n{'═'*50}")
    print(f"Session {session_num} — {topic['name']}")
    print(f"Reason: {reason}")
    print(f"Module {topic['module']} | Attempts so far: {entry['attempts']}")
    print(f"{'═'*50}\n")

    # ── STEP 2: INTRO ──
    print("Loading lesson from Claude... (this takes ~10 seconds)\n")
    try:
        intro_text = llm_intro(client, topic, progress)
    except anthropic.APIError as e:
        print(f"API error during intro: {e}")
        sys.exit("Session aborted. Progress not saved.")

    print(intro_text)
    print()

    # ── STEP 3: REFLECT ──
    try:
        reflect = get_multiline_input("\nREFLECT: In 2-3 sentences, explain what you just learned in your own words.")
    except KeyboardInterrupt:
        print("\n\nSession interrupted. Progress not saved.")
        sys.exit(0)

    notebook.add(f"\n### Reflect\n{reflect}\n")

    # ── STEP 4: QUIZ ──
    elapsed = int(time.time() - session_start)
    print(f"\n[{elapsed//60}m{elapsed%60:02d}s elapsed] Generating quiz...\n")
    try:
        quiz_text = llm_generate_quiz(client, topic)
    except anthropic.APIError as e:
        print(f"API error generating quiz: {e}\nRetrying once...")
        try:
            quiz_text = llm_generate_quiz(client, topic)
        except anthropic.APIError as e2:
            print(f"Retry failed: {e2}")
            sys.exit("Session aborted. Progress not saved.")

    print(quiz_text)
    print()

    answers = []
    for i in range(1, 4):
        try:
            ans = get_multiline_input(f"Your answer to Q{i}:")
        except KeyboardInterrupt:
            print("\n\nSession interrupted. Progress not saved.")
            sys.exit(0)
        answers.append(ans)

    # ── STEP 5: GRADE ──
    print("\nGrading your answers...\n")
    try:
        result = llm_grade(client, topic, quiz_text, answers)
    except anthropic.APIError as e:
        print(f"API error during grading: {e}\nRetrying once...")
        try:
            result = llm_grade(client, topic, quiz_text, answers)
        except anthropic.APIError as e2:
            print(f"Retry failed: {e2}")
            sys.exit("Session aborted. Progress not saved.")

    quiz_score = result["score"]
    feedback = result["feedback"]
    concepts_weak = result["concepts_weak"]

    old_confidence = entry["confidence"]
    update_confidence(entry, quiz_score)
    update_misconception_map(progress, topic, concepts_weak)

    conf_delta = entry["confidence"] - old_confidence
    delta_str = f"+{conf_delta:.2f}" if conf_delta >= 0 else f"{conf_delta:.2f}"

    # ── STEP 6: SUMMARY ──
    completed = sum(1 for t in curriculum if progress["topics"][t["id"]]["status"] == "complete")
    total = len(curriculum)

    print(f"\n{'─'*50}")
    print(f"Quiz score: {quiz_score:.0%}")
    print(f"Confidence: {old_confidence:.2f} → {entry['confidence']:.2f} ({delta_str})")
    if concepts_weak:
        print(f"Weak concepts: {', '.join(concepts_weak)}")
    print(f"\nFeedback: {feedback}")
    print(f"\nOverall progress: {completed}/{total} topics complete ({100*completed//total}%)")
    print(f"Streak: {progress['meta']['streak_days'] + 1} days")
    if entry["status"] == "complete":
        print(f"\n✓ Topic complete!")
    print(f"{'─'*50}")

    try:
        surprise = get_single_input("\nOne thing that surprised you today (or 'nothing'):")
    except KeyboardInterrupt:
        surprise = ""

    if surprise and surprise.lower() != "nothing":
        notebook.add(f"\n### Surprise\n{surprise}\n")

    notebook.add(f"\n### Quiz score: {quiz_score:.0%} | Confidence: {old_confidence:.2f} → {entry['confidence']:.2f}")

    # ── STEP 7: PERSIST ──
    update_streak(progress)
    notebook.flush(session_num, topic["name"])
    _save_progress(progress)

    # Next topic preview
    next_topic, status = select_next_topic(progress, curriculum)
    if status == "complete":
        print("\nAll 20 topics complete. You built this. Time to write a Zephyr driver from scratch.")
    elif status == "deadlock":
        print("\nNo topics available. Run `python session.py --check` to diagnose.")
    else:
        print(f"\nNext up: {next_topic['name']} (confidence: {progress['topics'][next_topic['id']]['confidence']:.2f})")

    print()


# ── entry point ───────────────────────────────────────────────────────────────

def main():
    # Ensure we can find data files
    os.chdir(SCRIPT_DIR)

    parser = argparse.ArgumentParser(
        description="Embedded101 — daily embedded systems learning session",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python session.py                   # run today's session\n"
            "  python session.py --status          # show progress summary\n"
            "  python session.py --topic arm_cortex_pipeline  # force a specific topic\n"
            "  python session.py --check           # validate curriculum integrity\n"
            "  python session.py --dry-run         # show what session would run, no API calls\n"
        ),
    )
    parser.add_argument("--status", action="store_true", help="Show progress summary and exit")
    parser.add_argument("--topic", metavar="TOPIC_ID", help="Force a specific topic (bypasses selector)")
    parser.add_argument("--check", action="store_true", help="Validate curriculum.json integrity and exit")
    parser.add_argument("--dry-run", action="store_true", help="Show what would run without making API calls")
    args = parser.parse_args()

    curriculum = load_curriculum()
    progress = load_progress(curriculum)

    if args.check:
        run_check(curriculum, progress)
        return

    if args.status:
        print_status(progress, curriculum)
        return

    if args.dry_run:
        topic, status = select_next_topic(progress, curriculum)
        if status == "complete":
            print("All topics complete.")
        elif status == "deadlock":
            print("No topics available — run --check to diagnose.")
        else:
            entry = progress["topics"][topic["id"]]
            print(f"Would run: {topic['name']} (confidence: {entry['confidence']:.2f}, attempts: {entry['attempts']})")
        return

    if args.topic:
        topic_map = {t["id"]: t for t in curriculum}
        if args.topic not in topic_map:
            ids = [t["id"] for t in curriculum]
            sys.exit(f"Unknown topic '{args.topic}'.\nAvailable: {', '.join(ids)}")
        topic = topic_map[args.topic]
        entry = progress["topics"][topic["id"]]
        if entry["status"] == "complete":
            print(f"Revisiting '{topic['name']}' (already complete, confidence {entry['confidence']:.2f})")
    else:
        topic, status = select_next_topic(progress, curriculum)
        if status == "complete":
            print("All 20 topics complete. You built this. Time to write a Zephyr driver from scratch.")
            print_status(progress, curriculum)
            return
        if status == "deadlock":
            print("No topics currently available (prereqs not met).")
            print("Run `python session.py --check` to diagnose, or `--status` to see your progress.")
            return

    client = make_client()
    run_session(progress, curriculum, topic, client)


if __name__ == "__main__":
    main()
