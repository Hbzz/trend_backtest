from pathlib import Path


def test_strategy_theory_document_exists():
    path = Path("docs") / "趋势票BS点策略理论说明.md"

    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert "# 趋势票 B/S 点策略理论说明" in content
    assert "策略理论文档维护规则" not in content
    assert "V2.0" in content

