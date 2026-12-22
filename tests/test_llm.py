"""Draait de echte Anthropic-SDK tegen een lokale server, zodat de aanroep zelf getest is."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest

from subsidie_scraper.extract.llm import (ApiExtractor, ClaudeCodeExtractor, ExtractieFout,
                                          StopExtractie, TijdelijkeFout)
from tests.conftest import extractie


@pytest.fixture
def api():
    staat = {"stop": "end_turn", "tekst": extractie().model_dump_json(), "verzoeken": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            lengte = int(self.headers["content-length"])
            staat["verzoeken"].append(json.loads(self.rfile.read(lengte)))
            inhoud = [{"type": "text", "text": staat["tekst"]}] if staat["tekst"] else []
            data = json.dumps({
                "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                "content": inhoud, "stop_reason": staat["stop"], "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 5}}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    staat["client"] = anthropic.Anthropic(
        api_key="test", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0)
    yield staat
    server.shutdown()


def test_verzoek_en_antwoord(api, settings):
    x = ApiExtractor(settings, api["client"])
    assert x.regeling("Titel", "Utrecht", "brontekst hier").maatregelen[0].maximum == 1500
    body = api["verzoeken"][0]
    assert body["model"] == "claude-opus-5-5" and body["fallbacks"] == "default"
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "<brontekst>\nbrontekst hier\n</brontekst>" in body["messages"][0]["content"]
    assert x.tokens_in == 10


@pytest.mark.parametrize("stop, tekst", [
    ("refusal", ""), ("max_tokens", '{"is_particulier": true'), ("end_turn", '{"confidence": 3}')])
def test_onbruikbaar_antwoord_wordt_extractiefout(api, settings, stop, tekst):
    api.update(stop=stop, tekst=tekst)
    with pytest.raises(ExtractieFout):
        ApiExtractor(settings, api["client"]).regeling("T", "U", "b")


def test_te_lange_tekst_wordt_niet_afgekapt(api, settings):
    settings.llm_max_tekens = 100
    with pytest.raises(ExtractieFout, match="te lang"):
        ApiExtractor(settings, api["client"]).regeling("T", "U", "x" * 200)
    assert not api["verzoeken"]


# -- Claude Code --------------------------------------------------------------
@pytest.fixture
def cli(monkeypatch):
    """Vervangt het programma `claude`; legt vast hoe het is aangeroepen."""
    staat = {"uit": {"is_error": False, "subtype": "success", "usage": {"input_tokens": 7, "output_tokens": 3},
                     "structured_output": extractie().model_dump(mode="json")}, "code": 0, "stderr": ""}

    def run(opdracht, **kw):
        prompt = opdracht[opdracht.index("--system-prompt-file") + 1]
        staat.update(opdracht=opdracht, kw=kw, systeem=open(prompt, encoding="utf-8").read())
        tekst = json.dumps(staat["uit"]) if staat["uit"] else ""
        return subprocess.CompletedProcess(opdracht, staat["code"], tekst, staat["stderr"])

    monkeypatch.setattr("subsidie_scraper.extract.llm.shutil.which", lambda _: "claude.exe")
    monkeypatch.setattr("subsidie_scraper.extract.llm.subprocess.run", run)
    return staat


def test_claude_code_zonder_key_en_zonder_gereedschap(cli, settings, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "inlog")
    x = ClaudeCodeExtractor(settings)
    assert x.regeling("T", "Utrecht", "de tekst") == extractie() and x.tokens_in == 7
    env = cli["kw"]["env"]
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDECODE" not in env and env["CLAUDE_CODE_OAUTH_TOKEN"] == "inlog"
    o = cli["opdracht"]
    assert o[o.index("--tools") + 1] == "" and "de tekst" in cli["kw"]["input"] and "citaat" in cli["systeem"]


@pytest.mark.parametrize("uit, stderr, soort", [
    ({"is_error": True, "result": "You've hit your session limit · resets 3pm"}, "", StopExtractie),
    ({"is_error": True, "result": "x", "api_error_status": 429}, "", StopExtractie),
    ({"is_error": True, "result": "Not logged in · Please run /login"}, "", StopExtractie),
    (None, "verbinding verbroken", TijdelijkeFout),
    ({"is_error": False, "subtype": "success", "structured_output": None}, "", ExtractieFout),
    ({"is_error": False, "structured_output": {"confidence": 3}}, "", ExtractieFout),
])
def test_claude_code_fouten(cli, settings, uit, stderr, soort):
    cli.update(uit=uit, stderr=stderr)
    with pytest.raises(soort):
        ClaudeCodeExtractor(settings).regeling("T", "U", "b")
