from haanji.config import load_env


def test_env_file_loads_without_overriding_real_env(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("SARVAM_API_KEY=abc123   # comment\nLLM_MODEL=\nHAANJI_NLU=hybrid\n")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setenv("HAANJI_NLU", "rules")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    load_env(f)
    import os
    assert os.environ["SARVAM_API_KEY"] == "abc123"
    assert os.environ["HAANJI_NLU"] == "rules"      # real environment wins
    assert "LLM_MODEL" not in os.environ            # empty values are skipped
