# grok-log-detective

**Turn thousands of log lines into a handful of patterns, then get root-cause hypotheses from Grok.**

Sending a whole log file to an LLM is slow, expensive and noisy. `grok-log-detective` first does the heavy lifting **locally**: it masks variable parts (timestamps, IPs, UUIDs, numbers, paths) and groups lines into templates with a Drain-style miner. It then ranks clusters by severity and frequency. Only the top clusters (template, counts, line range, a few samples) go to the xAI Grok API, which replies with ranked root-cause hypotheses, a timeline and next steps. Everything ends up in one markdown report.

## Features

- Dependency-free template mining (simplified Drain algorithm, written from scratch)
- Masks timestamps, times, UUIDs, IPs (with ports), emails, URLs, hex IDs, file paths and numbers with units
- Detects levels (`FATAL/ERROR/WARN/INFO/DEBUG/TRACE`, plus common aliases) and ranks clusters by severity × log(frequency), so 3 errors outrank 10,000 heartbeats
- Sends only clustered evidence to Grok, not your raw log
- Markdown report: summary, top-cluster table, collapsible samples, Grok analysis
- `--no-ai` mode for a fully offline clustering report; reads files or stdin

## Quick start

```bash
git clone https://github.com/lowemalone141-afk/grok-log-detective.git
cd grok-log-detective
pip install -e .
export XAI_API_KEY="your-key"    # from https://console.x.ai
```

## Usage

```bash
log-detective examples/app.log --context "orders API with a Postgres pool" -o report.md
kubectl logs deploy/api --since=1h | log-detective - --top 8
log-detective examples/app.log --no-ai          # offline
```

Real offline output for the bundled `examples/app.log` (93 lines):

```markdown
- **Lines analysed:** 93
- **Distinct templates:** 7
- **Levels:** INFO 46, ERROR 36, WARN 10, FATAL 1

| ID | Level | Count | Lines | Template |
|---|---|---:|---|---|
| C4 | ERROR | 18 | 53-91 | `<TS> ERROR db.pool timeout acquiring connection after <NUM> (pool=orders-db size=<NUM>)` |
| C5 | ERROR | 18 | 54-92 | `<TS> ERROR api.request method=POST path=<PATH> status=<NUM> duration=<NUM> ip=<IP>` |
| C7 | FATAL | 1 | 93-93 | `<TS> FATAL healthcheck failed <NUM> times in a row, marking instance unhealthy` |
| C3 | WARN | 6 | 47-52 | `<TS> WARN db.pool connections in use <NUM>/<NUM>, waiting=<NUM>` |
| C6 | WARN | 4 | 55-88 | `<TS> WARN worker.job id=<NUM> type=report_export holding connection for <NUM>` |
```

With Grok enabled, the report gets a section like this (illustrative, the wording varies):

```markdown
## Grok analysis
### Likely root causes
1. **Connection pool exhaustion caused by long-running report exports** (C6 → C3 → C4 → C5, confidence: high)
   report_export jobs hold DB connections for 30-90 s while the pool (size 20) fills up; checkout requests then
   time out after 5000 ms and return 503. Confirm: `SELECT state, query_start FROM pg_stat_activity WHERE ...`
...
```

## Configuration

| Option / variable | Default | Purpose |
|---|---|---|
| `XAI_API_KEY` | (needed unless `--no-ai`) | xAI API key, read from the environment only |
| `GROK_MODEL` | `grok-4` | Model name |
| `XAI_BASE_URL` | `https://api.x.ai/v1` | OpenAI-compatible base URL |
| `--top` | 10 | Number of clusters in the report and the prompt |
| `--similarity` | 0.5 | Lower merges more aggressively, higher keeps templates apart |
| `--context` | | One line about the system, to improve the hypotheses |

Privacy: samples (up to 3 per cluster, truncated) are sent to the API. Use `--no-ai` for logs that must not leave your machine.

## Running tests

```bash
pip install -e ".[dev]"
pytest -q
```

Grok is stubbed in tests, so no key is needed.

## Built with the xAI Grok API

Uses the [xAI Grok API](https://docs.x.ai) (`/v1/chat/completions`, OpenAI-compatible). The mining approach is inspired by the Drain paper (He et al., 2017); the implementation here is original.

## License

MIT © 2026 Lowe Malone
