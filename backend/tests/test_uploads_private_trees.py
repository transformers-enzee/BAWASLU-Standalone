"""The public /uploads route must not serve the benchmark and review trees.

``UPLOAD_DIR`` is shared with the Human Review uploads, so the trees that hold review
sheets, frozen labels, post contents and the paid-call history would otherwise be
downloadable by anyone. Those trees are refused and ordinary uploads stay reachable.

Security-only: no dataset, provider, network or database access. The guarded mount is read
from ``app/main.py`` itself, so this test fails if the guard is removed or bypassed there.
"""
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

SOURCE = (BACKEND / "app" / "main.py").read_text(encoding="utf-8")
PRIVATE = ("history", "v5-review")


def _guarded_mount(directory):
    """The guard block as written in main.py, executed against a throwaway directory."""
    start = SOURCE.index("PRIVATE_UPLOAD_TREES")
    end = SOURCE.index("app.mount('/uploads'")
    namespace = {"StaticFiles": StaticFiles, "PlainTextResponse": PlainTextResponse}
    exec(SOURCE[start:end], namespace)  # noqa: S102 - the source under test
    app = FastAPI()
    app.mount("/uploads", namespace["_PublicUploads"](directory=str(directory)),
              name="uploads")
    return app


@pytest.fixture()
def client(tmp_path):
    for tree in PRIVATE:
        (tmp_path / tree).mkdir()
        (tmp_path / tree / "labels.json").write_text("frozen labels", encoding="utf-8")
    (tmp_path / "review.png").write_text("ordinary upload", encoding="utf-8")
    return TestClient(_guarded_mount(tmp_path))


def test_the_private_trees_are_named_in_the_source():
    assert "PRIVATE_UPLOAD_TREES=('history','v5-review')" in SOURCE
    assert "app.mount('/uploads',_PublicUploads(" in SOURCE
    assert "app.mount('/uploads',StaticFiles(" not in SOURCE


def test_ordinary_uploads_stay_public(client):
    response = client.get("/uploads/review.png")
    assert response.status_code == 200
    assert response.text == "ordinary upload"


@pytest.mark.parametrize("path", ["/uploads/history/labels.json",
                                  "/uploads/v5-review/labels.json",
                                  "/uploads/history/",
                                  "/uploads/v5-review/"])
def test_the_private_trees_are_refused(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/uploads//history/labels.json",
                                  "/uploads/./history/labels.json",
                                  "/uploads/v5-review/../history/labels.json",
                                  "/uploads/%68istory/labels.json",
                                  "/uploads/history%2Flabels.json"])
def test_encoded_and_dot_segment_paths_are_refused(client, path):
    response = client.get(path)
    assert response.status_code == 404, "%s served %s" % (path, response.status_code)


def test_a_missing_ordinary_upload_is_still_a_plain_404(client):
    assert client.get("/uploads/absent.png").status_code == 404
