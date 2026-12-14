import json
import threading

import pytest

from jsk_cloudflare_pages import (ApiError, AuthenticationError, LimitError, PagesDeployer, PagesFile,
                                  ProjectNotFoundError, TransportError, page_hash)
from jsk_cloudflare_pages import deployer as deployer_module


def site(**extra):
    files = {"/index.html": b"<html>", "/js/a.js": b"a()", **extra}
    return [PagesFile.from_bytes(p, c) for p, c in files.items()]


def test_only_missing_hashes_are_uploaded(server, make_deployer):
    d = make_deployer()
    first = d.deploy(site())
    assert (first.uploaded_files, first.skipped_files, first.total_files) == (2, 0, 2)
    second = d.deploy(site(**{"/new.txt": b"new"}))
    assert (second.uploaded_files, second.skipped_files) == (1, 2)
    assert len(server.blobs) == 3


def test_nothing_uploaded_when_all_present_but_deployment_created(server, make_deployer):
    d = make_deployer()
    d.deploy(site())
    uploads = len(server.requests_to("/pages/assets/upload"))
    result = d.deploy(site())
    assert result.uploaded_files == 0
    assert len(server.requests_to("/pages/assets/upload")) == uploads
    assert len(server.deployments) == 2
    assert result.url.startswith("https://dep0002.proj.pages.dev")


def test_identical_content_shares_one_upload(server, make_deployer):
    make_deployer().deploy([PagesFile.from_bytes("/a.txt", b"same"), PagesFile.from_bytes("/b.txt", b"same")])
    assert len(server.blobs) == 1
    assert set(server.deployments[0]["manifest"]) == {"/a.txt", "/b.txt"}
    assert len(server.requests_to("/pages/assets/check-missing")[0]["json"]["hashes"]) == 1


def test_special_files_go_to_form_not_manifest(server, make_deployer):
    files = site(**{"/_headers": b"/*\n  X-A: b", "/_redirects": b"/a /b 200", "/_routes.json": b"{}",
                    "/_worker.js": b"x"})
    make_deployer().deploy(files)
    deployment = server.deployments[0]
    assert set(deployment["manifest"]) == {"/index.html", "/js/a.js"}
    assert deployment["special"] == {"_headers": b"/*\n  X-A: b", "_redirects": b"/a /b 200",
                                     "_routes.json": b"{}"}


def test_create_deployment_sends_manifest_branch_commit_and_headers_file(server, make_deployer):
    make_deployer().deploy(site(**{"/_headers": b"h"}), branch="feature", commit_message="msg",
                           commit_hash="abc", commit_dirty=True)
    d = server.deployments[0]
    assert d["fields"]["branch"] == "feature"
    assert (d["fields"]["commit_message"], d["fields"]["commit_hash"], d["fields"]["commit_dirty"]) == ("msg", "abc", "true")
    assert d["manifest"]["/index.html"] == page_hash(PagesFile.from_bytes("/index.html", b"<html>").open(), "/index.html")
    assert d["special"]["_headers"] == b"h"
    auth = server.requests_to("/deployments")[0]["auth"]
    assert auth == "t"  # the API token, not the upload JWT


def test_content_type_is_sent_with_the_upload(server, make_deployer):
    make_deployer().deploy([PagesFile.from_bytes("/a.geojson", b"{}", "application/geo+json"),
                            PagesFile.from_bytes("/b.html", b"x")])
    assert sorted(server.blob_types.values()) == ["application/geo+json", "text/html"]


def test_limit_20000_files_raises_before_any_request(server, make_deployer):
    files = [PagesFile.from_bytes(f"/f{i}", b"") for i in range(20_001)]
    with pytest.raises(LimitError) as exc:
        make_deployer().deploy(files)
    assert exc.value.step == "validate"
    assert server.requests == []


def test_limit_25_mib_file_raises_before_any_request(server, make_deployer):
    big = PagesFile.from_stream("/big.bin", lambda: None, 25 * 1024 * 1024 + 1)
    with pytest.raises(LimitError):
        make_deployer().deploy([big])
    assert server.requests == []


def test_batches_split_at_2000_files_and_40_mib(server, make_deployer):
    d = make_deployer()
    by_hash = {f"h{i}": PagesFile.from_bytes(f"/f{i}", b"") for i in range(4500)}
    assert [len(b) for b in d._batches(list(by_hash), by_hash)] == [2000, 2000, 500]
    big = {f"h{i}": PagesFile.from_stream(f"/b{i}", lambda: None, 20 * 1024 * 1024) for i in range(3)}
    assert [len(b) for b in d._batches(list(big), big)] == [1, 1, 1]  # 20 MiB raw is 26.7 MiB base64
    small = {f"h{i}": PagesFile.from_stream(f"/b{i}", lambda: None, 15 * 1024 * 1024) for i in range(4)}
    assert [len(b) for b in d._batches(list(small), small)] == [2, 2]  # 20 MiB base64 each


def test_batches_are_uploaded_in_several_requests(server, make_deployer, monkeypatch):
    monkeypatch.setattr(deployer_module, "MAX_BATCH_FILES", 2)
    make_deployer().deploy([PagesFile.from_bytes(f"/f{i}.txt", str(i).encode()) for i in range(5)])
    assert [len(r["json"]) for r in server.requests_to("/pages/assets/upload")].count(2) == 2
    assert len(server.blobs) == 5


def test_upload_runs_three_batches_concurrently(server, make_deployer, monkeypatch):
    monkeypatch.setattr(deployer_module, "MAX_BATCH_FILES", 1)
    server.upload_delay = 0.3
    make_deployer().deploy([PagesFile.from_bytes(f"/f{i}.txt", str(i).encode()) for i in range(6)])
    assert server.max_concurrent_uploads == 3


def test_retry_on_503_then_success_with_backoff(server, make_deployer):
    delays = []
    server.fail_next("/pages/assets/check-missing", 503, times=3)
    make_deployer(sleep=delays.append).deploy(site())
    assert delays == [1, 2, 4]
    assert len(server.deployments) == 1


def test_gives_up_after_max_attempts_with_transport_or_api_error(server, make_deployer):
    delays = []
    server.fail_next("/pages/assets/upsert-hashes", 500, times=99, message="boom")
    with pytest.raises(ApiError) as exc:
        make_deployer(max_attempts=3, sleep=delays.append).deploy(site())
    assert exc.value.step == "upsert-hashes" and exc.value.status == 500
    assert delays == [1, 2]
    assert server.deployments == []


def test_network_failure_raises_transport_error():
    from jsk_cloudflare_pages import PagesDeployer
    d = PagesDeployer("t", "acc", "proj", base_url="http://127.0.0.1:1", max_attempts=2, sleep=lambda s: None, timeout=1)
    with pytest.raises(TransportError) as exc:
        d.check_access()
    assert exc.value.step == "upload-token"


def test_jwt_expiry_refreshes_once_and_retries(server, make_deployer):
    server.expire_jwt_after(1)  # check-missing works, the upload is refused once
    make_deployer().deploy(site())
    assert len(server.requests_to("/upload-token")) == 2
    assert len(server.requests_to("/pages/assets/upload")) == 2  # refused, then accepted
    assert len(server.deployments) == 1


def test_invalid_token_raises_authentication_error_at_upload_token(server, make_deployer):
    server.reject_token()
    with pytest.raises(AuthenticationError) as exc:
        make_deployer().deploy(site())
    assert exc.value.step == "upload-token" and exc.value.status == 403
    assert len(server.requests) == 1


def test_unknown_project_raises_not_found(server, make_deployer):
    server.unknown_project()
    with pytest.raises(ProjectNotFoundError) as exc:
        make_deployer().check_access()
    assert exc.value.status == 404


def test_failed_upload_creates_no_deployment(server, make_deployer):
    server.fail_next("/pages/assets/upload", 400, times=99, message="bad blob")
    with pytest.raises(ApiError):
        make_deployer().deploy(site())
    assert server.deployments == []


def test_error_carries_step_and_cloudflare_message(server, make_deployer):
    server.fail_next("/deployments", 400, times=1, message="Invalid manifest")
    with pytest.raises(ApiError) as exc:
        make_deployer().deploy(site())
    assert exc.value.step == "create-deployment"
    assert exc.value.cloudflare_errors == ("Invalid manifest",)
    assert str(exc.value) == "Invalid manifest"


def test_progress_callback_reports_steps(server, make_deployer):
    steps = []
    make_deployer().deploy(site(), progress=lambda step, message: steps.append(step))
    assert [s for i, s in enumerate(steps) if s not in steps[:i]] == [
        "upload-token", "check-missing", "upload", "upsert-hashes", "create-deployment"]


def test_empty_configuration_is_rejected():
    from jsk_cloudflare_pages import ConfigurationError
    with pytest.raises(ConfigurationError):
        PagesDeployer("", "acc", "proj")
    assert "secret" not in repr(PagesDeployer("secret", "acc", "proj"))
