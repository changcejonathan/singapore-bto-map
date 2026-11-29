"""The post-deploy check (user, 2026-11-29): smoke --base-url waits until the deployed site serves
the local web/ build byte for byte, then runs the smoke test against it. No network here: the
fetch is faked, and the browser run is replaced."""
from pipeline import cli, smoke_test


def make_web(tmp_path):
    web = tmp_path / "web"
    (web / "data").mkdir(parents=True)
    (web / "index.html").write_bytes(b"<html>")
    (web / "data" / "releases.json").write_bytes(b"{}")
    return tmp_path


def test_deployed_files_lists_every_file_under_web(tmp_path):
    root = make_web(tmp_path)
    assert smoke_test.deployed_files(root / "web") == ["data/releases.json", "index.html"]


def test_wait_for_deploy_passes_when_every_file_matches(tmp_path):
    root = make_web(tmp_path)
    served = {"https://x.test/site/index.html": b"<html>", "https://x.test/site/data/releases.json": b"{}"}
    lines = []
    assert smoke_test.wait_for_deploy(root, "https://x.test/site/", timeout=0, say=lines.append,
                                      fetch=served.__getitem__)
    assert lines == ["  deploy matches the local build: 2 files at https://x.test/site"]


def test_wait_for_deploy_waits_for_the_cdn_then_passes(tmp_path):
    root = make_web(tmp_path)
    polls = []

    def fetch(url):   # the first poll still sees the previous deploy's releases.json
        polls.append(url)
        if url.endswith("releases.json") and len(polls) <= 2:
            return b'{"old": 1}'
        return (root / "web" / url.split("/site/")[1]).read_bytes()
    lines = []
    assert smoke_test.wait_for_deploy(root, "https://x.test/site", timeout=60, interval=0,
                                      say=lines.append, fetch=fetch)
    assert lines[0] == "  waiting for the deploy: 1 of 2 files differ"
    assert lines[-1].startswith("  deploy matches")


def test_wait_for_deploy_fails_on_timeout_or_a_missing_file(tmp_path):
    root = make_web(tmp_path)

    def fetch(url):
        if url.endswith("index.html"):
            raise OSError("404")
        return b"{}"
    lines = []
    assert not smoke_test.wait_for_deploy(root, "https://x.test/site", timeout=0, say=lines.append, fetch=fetch)
    assert lines == ["  FAIL  deploy still differs from the local build after 0 s: index.html"]


def test_cli_smoke_base_url_waits_then_runs_against_the_url(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(smoke_test, "wait_for_deploy",
                        lambda root, url, timeout: calls.append(("wait", url, timeout)) or True)
    monkeypatch.setattr(smoke_test, "run",
                        lambda root, live_tiles, base_url: calls.append(("run", live_tiles, base_url)) or 0)
    assert cli.main(["smoke", "--no-live-tiles", "--base-url", "https://x.test/site/"], root=tmp_path) == 0
    assert calls == [("wait", "https://x.test/site/", 600), ("run", False, "https://x.test/site/")]


def test_cli_smoke_base_url_stops_if_the_deploy_never_matches(tmp_path, monkeypatch):
    monkeypatch.setattr(smoke_test, "wait_for_deploy", lambda root, url, timeout: False)
    monkeypatch.setattr(smoke_test, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
    assert cli.main(["smoke", "--base-url", "https://x.test/site/", "--wait", "5"], root=tmp_path) == 1


def test_cli_smoke_without_base_url_serves_locally(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(smoke_test, "wait_for_deploy", lambda *a, **k: calls.append("wait"))
    monkeypatch.setattr(smoke_test, "run",
                        lambda root, live_tiles, base_url: calls.append(("run", live_tiles, base_url)) or 0)
    assert cli.main(["smoke"], root=tmp_path) == 0
    assert calls == [("run", True, None)]
