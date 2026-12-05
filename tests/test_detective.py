from pathlib import Path

from log_detective.cli import main
from log_detective.mining import WILDCARD, detect_level, mask, mine
from log_detective.report import hypotheses, render

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "app.log"


def test_mask_variables():
    line = "2026-12-05T14:00:01.123Z ERROR user 42 from 10.0.0.7:8080 id 3fa85f64-5717-4562-b3fc-2c963f66afa6 at /var/log/x.log took 35ms"
    m = mask(line)
    for token in ["<TS>", "<NUM>", "<IP>", "<UUID>", "<PATH>"]:
        assert token in m
    assert "42" not in m and "35ms" not in m


def test_detect_level():
    assert detect_level("2026 [warning] disk") == "WARN"
    assert detect_level("E ERR failed") == "ERROR"
    assert detect_level("hello") is None


def test_similar_lines_merge_into_one_template():
    miner = mine([
        "ERROR Connection refused to host db1 port 5432",
        "ERROR Connection refused to host db2 port 5432",
        "INFO user alice logged in",
        "INFO user bob logged in",
    ])
    assert len(miner.clusters) == 2
    conn = miner.ranked()[0]
    assert conn.count == 2 and WILDCARD in conn.template and conn.level == "ERROR"


def test_ranking_prefers_severity_over_volume():
    lines = [f"INFO heartbeat ok seq {i}" for i in range(200)] + ["ERROR disk full on /dev/sda1"] * 3
    top = mine(lines).ranked()[0]
    assert top.level == "ERROR" and top.count == 3


def test_example_log_clusters():
    miner = mine(EXAMPLE.read_text().splitlines())
    ranked = miner.ranked()
    assert "timeout acquiring connection" in ranked[0].text and ranked[0].count == 18
    assert "FATAL" in {c.level for c in ranked[:3]}
    texts = [c.text for c in ranked[:4]]
    assert any("status=<NUM>" in t and "POST" in t for t in texts)
    assert len(miner.clusters) <= 10


def test_hypotheses_prompt_and_report(fake):
    miner = mine(EXAMPLE.read_text().splitlines())
    client = fake("### Likely root causes\n1. DB pool exhaustion (C5)")
    analysis = hypotheses(miner, client, top=5, context="checkout service")
    prompt = client.calls[0][1]["content"]
    assert "checkout service" in prompt and "template:" in prompt and "sample:" in prompt
    md = render(miner, "app.log", 5, analysis)
    assert md.startswith("# Log Detective report") and "## Grok analysis" in md and "| C" in md


def test_cli_offline(tmp_path, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    out = tmp_path / "r.md"
    assert main([str(EXAMPLE), "--no-ai", "-o", str(out)]) == 0
    assert "Top" in out.read_text()
    assert main([str(tmp_path / "missing.log")]) == 2
