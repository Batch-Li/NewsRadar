"""ChatGPT plan authorization for user-operated NewsRadar installations."""

from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import queue
import re
import secrets
from tempfile import NamedTemporaryFile
import threading
import time
from typing import Any, Callable
from urllib.parse import parse_qs, urlencode, urlsplit
import uuid
import webbrowser

from filelock import FileLock
import httpx
import jwt

from .errors import AIProviderUnavailableError


ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
AUTHORIZE_URL = ISSUER + "/api/accounts/authorize"
TOKEN_URL = ISSUER + "/api/accounts/oauth/token"
DISCOVERY_URL = ISSUER + "/.well-known/openid-configuration"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPES = "openid profile email offline_access resource.invoke " + PLAN_SCOPE
MANAGE_USAGE_URL = "https://chatgpt.com/settings/usage"

_TOKEN_FIELDS = ("access_token", "refresh_token", "id_token", "expires_at")
_INVALID_REFRESH = {
    "invalid_grant", "token_expired", "refresh_token_expired",
    "refresh_token_reused", "invalid_refresh_token", "refresh_token_invalidated",
}
_DYNAMIC = "dynamic_agent_client"
_RETURN_PATH = "/auth/callback"
_LOGIN = "newsradar-chatgpt login"
_ID_CHARS = re.compile(r"[a-zA-Z0-9_-]{1,256}")


def auth_directory() -> Path:
    override = os.getenv("NEWSRADAR_CHATGPT_AUTH_DIR")
    if override:
        return Path(override).expanduser()
    root = os.getenv("XDG_CONFIG_HOME") or "~/.config"
    return Path(root).expanduser() / "newsradar" / "chatgpt"


def _atomic_json(path: Path, data: dict) -> None:
    """Stage a private file on the destination filesystem before replacing it."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    staged = NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=".pending-", delete=False
    )
    try:
        with staged:
            json.dump(data, staged, indent=2, ensure_ascii=False, allow_nan=False)
            staged.write("\n")
            staged.flush()
            os.fsync(staged.fileno())
        os.replace(staged.name, path)
    except BaseException:
        Path(staged.name).unlink(missing_ok=True)
        raise


def _read_json(path: Path, default: dict) -> dict:
    try:
        with path.open(encoding="utf-8") as source:
            result = json.load(source)
        if isinstance(result, dict):
            return result
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        pass
    raise AIProviderUnavailableError(f"Invalid ChatGPT state file: {path}")


def _safe_code(value: Any) -> str:
    if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,99}", value):
        return value
    return "unknown_error"


def _json_object(response: httpx.Response) -> dict:
    try:
        result = response.json()
        if isinstance(result, dict):
            return result
    except ValueError:
        pass
    raise RuntimeError("Invalid JSON response from the ChatGPT service.")


def _error_payload(response: httpx.Response) -> dict:
    try:
        return _json_object(response)
    except RuntimeError:
        return {}


def api_error(body: Any, status: int | None = None, request_id: str | None = None) -> RuntimeError:
    """Expose machine-readable diagnostics without forwarding provider messages."""
    payload = body if isinstance(body, dict) else {}
    error = payload.get("error", payload)
    code = _safe_code(error.get("code") if isinstance(error, dict) else None)
    details = [code]
    if status is not None:
        details.append(f"HTTP {status}")
    if isinstance(request_id, str) and _ID_CHARS.fullmatch(request_id):
        details.append(f"request {request_id}")
    message = "ChatGPT request failed"
    stop = status in {400, 401, 403, 404, 422}
    if code == "subscription_sharing_usage_limit_exceeded":
        message = f"ChatGPT plan usage limit reached. Manage usage: {MANAGE_USAGE_URL}"
        stop = True
    elif code == "subscription_sharing_user_not_eligible":
        message = "ChatGPT plan usage is unavailable for the selected account or workspace"
        stop = True
    elif code == "subscription_sharing_unsupported_capability":
        stop = True
    elif status in {401, 403}:
        message += ". Verify permissions with newsradar-chatgpt status"
    failure = AIProviderUnavailableError if stop else RuntimeError
    return failure(f"{message} ({', '.join(details)})")


def _present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass
class _Authorization:
    """One PKCE exchange. Only the calling thread may commit credentials."""

    registration: str | None
    host: str
    consent: bool
    verifier: str = field(default_factory=lambda: secrets.token_urlsafe(48))
    nonce: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    state: str = field(default_factory=lambda: secrets.token_urlsafe(32))

    def url(self, redirect_uri: str) -> str:
        digest = hashlib.sha256(self.verifier.encode("ascii")).digest()
        query = {
            "client_id": self.registration or _DYNAMIC,
            "response_type": "code",
            "state": self.state,
            "nonce": self.nonce,
            "ext_agent_host_id": self.host,
            "redirect_uri": redirect_uri,
            "resource": RESOURCE,
            "scope": SCOPES,
            "code_challenge": base64.urlsafe_b64encode(digest).decode("ascii").rstrip("="),
            "code_challenge_method": "S256",
        }
        if self.registration is None:
            query["agent_name_hint"] = "NewsRadar"
        if self.consent:
            query["prompt"] = "consent"
        return AUTHORIZE_URL + "?" + urlencode(query)

    def authorize(self, open_browser: Callable, show_url: Callable, timeout: float) -> dict:
        mailbox: queue.Queue[dict] = queue.Queue(maxsize=1)
        callback = _callback_handler(self.state, mailbox)
        with ThreadingHTTPServer(("127.0.0.1", 0), callback) as listener:
            redirect = f"http://127.0.0.1:{listener.server_port}{_RETURN_PATH}"
            url = self.url(redirect)
            worker = threading.Thread(
                target=listener.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
            )
            worker.start()
            try:
                try:
                    opened = open_browser(url)
                except (OSError, webbrowser.Error):
                    opened = False
                if not opened:
                    show_url(url)
                reply = mailbox.get(timeout=timeout)
            except queue.Empty:
                raise AIProviderUnavailableError("ChatGPT sign-in timed out.") from None
            finally:
                listener.shutdown()
                worker.join()

        if "error" in reply:
            raise AIProviderUnavailableError("ChatGPT sign-in was declined.")
        ids, codes = reply.get("client_id", []), reply.get("code", [])
        if (
            len(ids) != 1 or not _ID_CHARS.fullmatch(ids[0]) or ids[0] == _DYNAMIC
            or (self.registration is not None and ids[0] != self.registration)
            or len(codes) != 1 or not _present(codes[0])
        ):
            raise AIProviderUnavailableError("Invalid ChatGPT client registration callback.")
        return {
            "grant_type": "authorization_code", "client_id": ids[0], "code": codes[0],
            "redirect_uri": redirect, "code_verifier": self.verifier, "resource": RESOURCE,
        }


def _callback_handler(state: str, mailbox: queue.Queue) -> type[BaseHTTPRequestHandler]:
    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            # A request target may include the one-time authorization code.
            pass

        def do_GET(self) -> None:
            try:
                parts = urlsplit(self.path)
                params = parse_qs(parts.query, keep_blank_values=True, max_num_fields=32)
                if parts.path != _RETURN_PATH or params.get("state") != [state]:
                    raise ValueError
                mailbox.put_nowait(params)
            except (ValueError, queue.Full):
                self.send_error(400, "Unexpected authorization callback")
                return

            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b"Return to NewsRadar to see the sign-in result.")

    return Callback


class ChatGPTAuth:
    def __init__(self, directory: Path | None = None, *, http_client: httpx.Client | None = None):
        self.directory = Path(directory) if directory is not None else auth_directory()
        self.credentials_path = self.directory / "credentials.json"
        self.host_path = self.directory / "host.json"
        self.http_client = http_client

    @contextmanager
    def _locked(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with FileLock(self.directory / ".lock"):
            state = _read_json(self.credentials_path, {"accounts": {}, "active": None})
            accounts = state.get("accounts")
            if (
                not isinstance(accounts, dict)
                or any(
                    not isinstance(row, dict) or row.get("client_id") != key
                    for key, row in accounts.items()
                )
                or not isinstance(state.get("active"), (str, type(None)))
            ):
                raise AIProviderUnavailableError("Invalid ChatGPT account store.")
            yield state

    @contextmanager
    def _http(self):
        try:
            if self.http_client is not None:
                yield self.http_client
            else:
                with httpx.Client(timeout=30) as client:
                    yield client
        except httpx.HTTPError:
            raise RuntimeError("ChatGPT network request failed. Retry when connected.") from None

    @staticmethod
    def _account(state: dict, account: str | None) -> dict:
        key = state.get("active") if account is None else account
        if key not in state["accounts"]:
            raise AIProviderUnavailableError(f"No ChatGPT account selected. Run {_LOGIN}.")
        return state["accounts"][key]

    def _host_id(self) -> str:
        host = _read_json(self.host_path, {})
        if not host:
            host = {"ext_agent_host_id": uuid.uuid4().urn}
            _atomic_json(self.host_path, host)
        value = host.get("ext_agent_host_id")
        if not _present(value):
            raise AIProviderUnavailableError("Invalid ChatGPT host ID.")
        return value

    def initialize(self) -> dict[str, str]:
        with self._locked():
            return {"directory": str(self.directory), "ext_agent_host_id": self._host_id()}

    @staticmethod
    def _public(record: dict, active: str | None) -> dict:
        connected = all(_present(record.get(key)) for key in ("access_token", "refresh_token"))
        scopes = record.get("scopes", [])
        return {
            "client_id": record.get("client_id"),
            "email": record.get("email"),
            "active": active == record.get("client_id"),
            "connected": connected,
            "plan_usage": connected and isinstance(scopes, list) and PLAN_SCOPE in scopes,
            "expires_at": record.get("expires_at"),
        }

    def status(self, account: str | None = None) -> dict:
        with self._locked() as state:
            if account is None and not state.get("active"):
                return {"client_id": None, "connected": False, "plan_usage": False}
            return self._public(self._account(state, account), state.get("active"))

    def accounts(self) -> list[dict]:
        with self._locked() as state:
            return [self._public(row, state.get("active")) for row in state["accounts"].values()]

    def select(self, account: str) -> None:
        with self._locked() as state:
            state["active"] = self._account(state, account)["client_id"]
            _atomic_json(self.credentials_path, state)

    @staticmethod
    def _discovery(client: httpx.Client) -> dict:
        result = client.get(DISCOVERY_URL)
        result.raise_for_status()
        metadata = _json_object(result)
        if metadata.get("issuer") != ISSUER:
            raise AIProviderUnavailableError("Unexpected ChatGPT authorization issuer.")
        return metadata

    @staticmethod
    def _auth_endpoint(metadata: dict, name: str) -> str:
        value = metadata.get(name)
        if _present(value):
            try:
                endpoint = urlsplit(value)
                if (endpoint.scheme == "https" and endpoint.netloc == urlsplit(ISSUER).netloc
                        and not endpoint.fragment):
                    return value
            except ValueError:
                pass
        raise AIProviderUnavailableError("Unexpected ChatGPT authorization endpoint.")

    def _identity(
        self, client: httpx.Client, token: str, client_id: str, nonce: str | None = None
    ) -> dict:
        # Only an issuer-published signing key may validate this registration.
        invalid = AIProviderUnavailableError("ChatGPT ID-token validation failed.")
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not _present(header.get("kid")):
                raise invalid
            jwks_url = self._auth_endpoint(self._discovery(client), "jwks_uri")
            keys = client.get(jwks_url)
            keys.raise_for_status()
            matches = [
                item for item in _json_object(keys)["keys"]
                if isinstance(item, dict) and item.get("kid") == header["kid"]
                and item.get("use", "sig") == "sig" and item.get("kty") == "RSA"
                and item.get("alg", "RS256") == "RS256"
            ]
            if len(matches) != 1:
                raise invalid
            public_key = jwt.PyJWK.from_dict(matches[0]).key
            claims = jwt.decode(
                token, public_key, algorithms=["RS256"], issuer=ISSUER, audience=client_id,
                options={"require": ["iss", "aud", "exp", "sub"]},
            )
        except (jwt.PyJWTError, KeyError, ValueError, TypeError, OverflowError):
            raise invalid from None

        aud = claims["aud"]
        multiple = isinstance(aud, list) and len(aud) > 1
        if (
            not _present(claims["sub"])
            or (nonce is not None and claims.get("nonce") != nonce)
            or (("azp" in claims or multiple) and claims.get("azp") != client_id)
        ):
            raise invalid
        email = claims.get("email")
        return {
            "issuer": claims["iss"], "subject": claims["sub"],
            "email": email if isinstance(email, str) else None,
        }

    @staticmethod
    def _token_update(data: dict, previous: dict) -> dict:
        invalid = AIProviderUnavailableError("Invalid ChatGPT token response. Credentials unchanged.")
        try:
            lifetime = float(data["expires_in"])
        except (TypeError, ValueError, OverflowError, KeyError):
            raise invalid from None
        if (
            isinstance(data["expires_in"], bool) or not math.isfinite(lifetime) or lifetime <= 0
            or str(data.get("token_type")).lower() != "bearer"
            or not all(_present(data.get(field)) for field in ("refresh_token", "access_token"))
        ):
            raise invalid
        scopes = previous.get("scopes", [])
        if "scope" in data:
            if not isinstance(data["scope"], str):
                raise invalid
            scopes = data["scope"].split()
        return {
            **previous,
            "access_token": data["access_token"],
            "refresh_token": data["refresh_token"],
            "id_token": data.get("id_token", previous.get("id_token")),
            "scopes": scopes,
            "expires_at": time.time() + lifetime,
        }

    def _validated_record(
        self, client: httpx.Client, data: dict, saved: dict, nonce: str | None = None
    ) -> dict:
        # Scope inheritance applies to refreshes of the same grant only.
        prior = saved if nonce is None else {"client_id": saved["client_id"]}
        entry = self._token_update(data, prior)
        if nonce is not None or "id_token" in data:
            identity = self._identity(client, data.get("id_token"), saved["client_id"], nonce)
            if any(saved.get(k) and saved[k] != identity[k] for k in ("issuer", "subject")):
                raise AIProviderUnavailableError("ChatGPT identity changed. Use --new-account.")
            entry.update(identity)
        return entry

    def sign_in(
        self,
        account: str | None = None,
        *,
        new_account: bool = False,
        enable_plan: bool = False,
        timeout: float = 300,
        open_browser: Callable[[str], Any] = webbrowser.open,
        show_url: Callable[[str], Any] = print,
    ) -> dict:
        if new_account and account is not None:
            raise ValueError("Choose either a saved account or a new account.")
        with self._locked() as state:
            chosen = account
            if chosen is None and not new_account:
                chosen = state.get("active")
            if chosen is not None:
                self._account(state, chosen)
            attempt = _Authorization(chosen, self._host_id(), enable_plan)

        # Leave the store accessible to other processes during browser interaction.
        form = attempt.authorize(open_browser, show_url, timeout)
        key = form["client_id"]
        with self._locked() as state, self._http() as client:
            registrations = state["accounts"]
            if key not in registrations:
                # A reconnect must remain possible if the exchange itself fails.
                registrations[key] = {"client_id": key}
                _atomic_json(self.credentials_path, state)
            reply = client.post(TOKEN_URL, data=form)
            if not reply.is_success:
                raise AIProviderUnavailableError(
                    f"ChatGPT code exchange failed (HTTP {reply.status_code}). "
                    f"Retry with {_LOGIN} --account {key}."
                )
            entry = self._validated_record(client, _json_object(reply), registrations[key], attempt.nonce)
            registrations[key] = entry
            state["active"] = key
            _atomic_json(self.credentials_path, state)
            return self._public(entry, key)

    def _refresh(self, state: dict, record: dict) -> dict:
        form = {
            "grant_type": "refresh_token", "resource": RESOURCE,
            "client_id": record["client_id"], "refresh_token": record["refresh_token"],
        }
        with self._http() as client:
            result = client.post(TOKEN_URL, data=form)
            if result.is_success:
                return self._validated_record(client, _json_object(result), record)
            code = _error_payload(result).get("error")
            if isinstance(code, dict):
                code = code.get("code")
            if isinstance(code, str) and code in _INVALID_REFRESH:
                self._forget(state, record)
                raise AIProviderUnavailableError(
                    f"ChatGPT session expired or was revoked. Run {_LOGIN}."
                )
            if code == "invalid_client":
                raise AIProviderUnavailableError("Invalid ChatGPT client registration. Reconnect the account.")
            raise RuntimeError(f"ChatGPT token refresh failed (HTTP {result.status_code}). Credentials retained.")

    def access_token(self, account: str | None = None) -> str:
        # Keep the process lock from the initial read through rotation and commit.
        with self._locked() as state:
            record = self._account(state, account)
            flags = self._public(record, state.get("active"))
            if not flags["connected"]:
                raise AIProviderUnavailableError(f"ChatGPT is signed out. Run {_LOGIN}.")
            if not flags["plan_usage"]:
                raise AIProviderUnavailableError(f"Enable ChatGPT plan usage with {_LOGIN} --enable-plan.")
            expiry = record.get("expires_at")
            if isinstance(expiry, (int, float)) and expiry > time.time() + 60:
                return record["access_token"]
            renewed = self._refresh(state, record)
            state["accounts"][renewed["client_id"]] = renewed
            _atomic_json(self.credentials_path, state)
            if PLAN_SCOPE not in renewed["scopes"]:
                raise AIProviderUnavailableError(f"Renew ChatGPT plan consent with {_LOGIN} --enable-plan.")
            return renewed["access_token"]

    def models(self, account: str | None = None) -> list[dict[str, str]]:
        headers = {"Authorization": "Bearer " + self.access_token(account)}
        with self._http() as client:
            response = client.get(RESOURCE + "/models", headers=headers)
        if not response.is_success:
            raise api_error(_error_payload(response), response.status_code, response.headers.get("x-request-id"))
        catalog = _json_object(response).get("models")
        if not isinstance(catalog, list):
            raise RuntimeError("Invalid ChatGPT model catalog.")
        result = []
        for item in catalog:
            if isinstance(item, dict) and item.get("visibility") == "list" and _present(item.get("slug")):
                slug, title = item["slug"], item.get("display_name")
                result.append({"slug": slug, "display_name": title if _present(title) else slug})
        return result

    def _forget(self, state: dict, record: dict) -> None:
        for field_name in _TOKEN_FIELDS:
            record.pop(field_name, None)
        _atomic_json(self.credentials_path, state)

    def sign_out(self, account: str | None = None) -> bool:
        with self._locked() as state:
            record = self._account(state, account)
            token = record.get("refresh_token")
            client_id = record["client_id"]
            self._forget(state, record)
        if not token:
            return True

        form = {"client_id": client_id, "token": token, "token_type_hint": "refresh_token"}
        try:
            with self._http() as client:
                endpoint = self._auth_endpoint(self._discovery(client), "revocation_endpoint")
                for delay in (0, 0.25, 0.5):
                    if delay:
                        time.sleep(delay)
                    try:
                        reply = client.post(endpoint, data=form)
                    except httpx.RequestError:
                        continue
                    if reply.is_success:
                        return True
                    if reply.status_code < 500 and reply.status_code not in (408, 429):
                        break
        except RuntimeError:
            return False
        return False
