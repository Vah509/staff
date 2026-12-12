import httpx
import pytest

from app.crypto import decrypt, encrypt
from app.sources.base import ensure_folder
from app.sources.gdrive import FOLDER_MIME, DriveAuthError, GoogleDriveSource
from app.sources.local import LocalSource


def test_local_roundtrip(tmp_path):
    src = LocalSource(tmp_path / "root")
    inbox = src.create_folder("Входящие", "")
    done = ensure_folder(src, "", "Обработано")
    assert ensure_folder(src, "", "Входящие") == inbox
    fid = src.upload(inbox, "a.pdf", b"%PDF-1")
    assert src.upload(inbox, "a.pdf", b"%PDF-2") != fid  # дубль не затирает
    assert src.download(fid) == b"%PDF-1"
    new_id = src.move(fid, done)
    assert [f.name for f in src.list(done)] == ["a.pdf"] and new_id.startswith(done)


def test_local_blocks_path_escape(tmp_path):
    src = LocalSource(tmp_path / "root")
    with pytest.raises(ValueError):
        src.list("../")


def make_drive(calls):
    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path, dict(req.url.params), req.content))
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "AT", "expires_in": 3600})
        p, m = req.url.path, req.method
        if p == "/drive/v3/files" and m == "GET":
            return httpx.Response(
                200,
                json={"files": [{"id": "f1", "name": "a.pdf", "mimeType": "application/pdf", "size": "5"},
                                {"id": "d1", "name": "Входящие", "mimeType": FOLDER_MIME}]},
            )
        if p == "/drive/v3/files" and m == "POST":
            return httpx.Response(200, json={"id": "new"})
        if p == "/drive/v3/files/f1" and m == "GET":
            if req.url.params.get("alt") == "media":
                return httpx.Response(200, content=b"PDFDATA")
            return httpx.Response(200, json={"parents": ["old"]})
        if p == "/drive/v3/files/f1" and m == "PATCH":
            return httpx.Response(200, json={"id": "f1"})
        if p == "/upload/drive/v3/files":
            return httpx.Response(200, json={"id": "up"})
        return httpx.Response(404)

    return GoogleDriveSource("cid", "sec", "rt", transport=httpx.MockTransport(handler))


def test_drive_list_download_move_upload():
    calls = []
    d = make_drive(calls)
    files = d.list("root")
    assert [(f.name, f.is_folder, f.size) for f in files] == [("a.pdf", False, 5), ("Входящие", True, None)]
    assert d.download("f1") == b"PDFDATA"
    d.move("f1", "dest")
    patch = [c for c in calls if c[0] == "PATCH"][0]
    assert patch[2]["addParents"] == "dest" and patch[2]["removeParents"] == "old"
    assert d.upload("root", "x.pdf", b"%PDF-data", "application/pdf") == "up"
    assert b"%PDF-data" in calls[-1][3] and b"x.pdf" in calls[-1][3]
    assert len([c for c in calls if c[1] == "/token"]) == 1  # токен доступа кэшируется


def test_drive_ensure_folder():
    calls = []
    d = make_drive(calls)
    assert ensure_folder(d, "root", "Входящие") == "d1"
    assert not [c for c in calls if c[0] == "POST" and c[1] == "/drive/v3/files"]
    assert ensure_folder(d, "root", "Другая") == "new"


def test_drive_rejects_bad_id_and_dead_token():
    with pytest.raises(Exception):
        make_drive([]).list("x' or '1'='1")
    dead = GoogleDriveSource("c", "s", "r", transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"error": "invalid_grant"})))
    with pytest.raises(DriveAuthError):
        dead.list("root")


def test_crypto_roundtrip():
    assert decrypt(encrypt("refresh-token")) == "refresh-token" != encrypt("refresh-token")
