import json
import re
import secrets
import time

import httpx

from app.sources.base import SourceFile

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER_MIME = "application/vnd.google-apps.folder"
_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class DriveError(RuntimeError):
    pass


class DriveAuthError(DriveError):
    """Токен недействителен или отозван: нужно заново нажать «Подключить Диск»."""


def _check_id(value: str) -> str:
    if not _ID_RE.match(value or ""):
        raise DriveError("Некорректный идентификатор файла или папки")
    return value


class GoogleDriveSource:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, transport: httpx.BaseTransport | None = None):
        self._cid, self._secret, self._refresh = client_id, client_secret, refresh_token
        self._http = httpx.Client(timeout=30, transport=transport)
        self._token: str | None = None
        self._expires = 0.0

    def _access_token(self) -> str:
        if self._token and time.time() < self._expires - 60:
            return self._token
        try:
            r = self._http.post(
                TOKEN_URL,
                data={
                    "client_id": self._cid,
                    "client_secret": self._secret,
                    "refresh_token": self._refresh,
                    "grant_type": "refresh_token",
                },
            )
        except httpx.TransportError as err:
            raise DriveError(f"Нет связи с Google: {err}") from err
        if r.status_code in (400, 401):
            raise DriveAuthError("Google отклонил токен (отозван, сменён пароль или истёк срок)")
        if r.status_code >= 400:
            raise DriveError(f"Google token {r.status_code}")
        data = r.json()
        self._token = data["access_token"]
        self._expires = time.time() + int(data.get("expires_in", 3600))
        return self._token

    def _request(self, method: str, url: str, **kw) -> httpx.Response:
        extra = kw.pop("headers", {})
        for attempt in range(3):
            try:
                r = self._http.request(
                    method, url, headers={"Authorization": f"Bearer {self._access_token()}", **extra}, **kw
                )
            except httpx.TransportError as err:
                if attempt == 2:
                    raise DriveError(f"Нет связи с Google: {err}") from err
                time.sleep(1 + attempt)
                continue
            if r.status_code == 401:
                self._token = None
                if attempt == 2:
                    raise DriveAuthError("Google отклонил доступ")
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1 + 2 * attempt)
                continue
            if r.status_code >= 400:
                raise DriveError(f"Drive {r.status_code}: {r.text[:200]}")
            return r
        raise DriveError("Не удалось выполнить запрос")

    def get_file(self, file_id: str) -> dict:
        r = self._request("GET", f"{API}/files/{_check_id(file_id)}", params={"fields": "id,name,mimeType,trashed"})
        return r.json()

    def list(self, folder_id: str) -> list[SourceFile]:
        items: list[SourceFile] = []
        page = None
        while True:
            params = {
                "q": f"'{_check_id(folder_id)}' in parents and trashed=false",
                "fields": "nextPageToken,files(id,name,mimeType,size,modifiedTime)",
                "pageSize": 200,
            }
            if page:
                params["pageToken"] = page
            data = self._request("GET", f"{API}/files", params=params).json()
            for f in data.get("files", []):
                items.append(
                    SourceFile(
                        f["id"],
                        f["name"],
                        f.get("mimeType") == FOLDER_MIME,
                        int(f["size"]) if f.get("size") else None,
                        f.get("mimeType"),
                        f.get("modifiedTime"),
                    )
                )
            page = data.get("nextPageToken")
            if not page:
                return items

    def download(self, file_id: str) -> bytes:
        return self._request("GET", f"{API}/files/{_check_id(file_id)}", params={"alt": "media"}).content

    def upload(self, folder_id: str, name: str, data: bytes, mime: str = "application/octet-stream") -> str:
        boundary = "staff" + secrets.token_hex(8)
        meta = json.dumps({"name": name, "parents": [_check_id(folder_id)]})
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: {mime}\r\n\r\n"
        ).encode() + data + f"\r\n--{boundary}--".encode()
        r = self._request(
            "POST",
            UPLOAD,
            params={"uploadType": "multipart", "fields": "id"},
            content=body,
            headers={"Content-Type": f"multipart/related; boundary={boundary}"},
        )
        return r.json()["id"]

    def trash(self, file_id: str) -> None:
        self._request("PATCH", f"{API}/files/{_check_id(file_id)}", json={"trashed": True})

    def move(self, file_id: str, new_folder_id: str, name: str | None = None) -> str:
        meta = self._request("GET", f"{API}/files/{_check_id(file_id)}", params={"fields": "parents"}).json()
        old = ",".join(meta.get("parents", []))
        self._request(
            "PATCH",
            f"{API}/files/{file_id}",
            params={"addParents": _check_id(new_folder_id), "removeParents": old, "fields": "id"},
            json={"name": name} if name else {},
        )
        return file_id

    def create_folder(self, name: str, parent_id: str) -> str:
        r = self._request(
            "POST",
            f"{API}/files",
            params={"fields": "id"},
            json={"name": name, "mimeType": FOLDER_MIME, "parents": [_check_id(parent_id)]},
        )
        return r.json()["id"]
