# Embedded101

Daily 1-hour embedded systems learning. 20 topics, 30 days, zero dependency on AI for answers by the end.

## Setup

```bash
git clone https://github.com/A-Raffoul/embedded101
cd embedded101
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...   # get yours at console.anthropic.com
```

## Daily use

```bash
python session.py            # run today's session (~55 min)
python session.py --status   # check your progress
python session.py --dry-run  # see what topic is next without starting
```

## Other commands

```bash
python session.py --topic arm_cortex_pipeline   # force a specific topic
python session.py --check                        # validate curriculum integrity
```

## Alias (optional)

Add to your shell profile for one-command launch from anywhere:

```bash
alias emb='cd ~/path/to/embedded101 && python session.py'
```

## Files

- `curriculum.json` — 20-topic curriculum across 5 modules
- `progress.json` — your confidence scores and session history (auto-created on first run)
- `notebook.md` — your reflections and surprises, one entry per session
