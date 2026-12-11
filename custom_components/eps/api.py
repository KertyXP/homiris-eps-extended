"""Async HTTP client for the EPS / Homiris smartphone API."""

from __future__ import annotations

import asyncio
from http import HTTPStatus
import logging
from time import monotonic
from typing import Any

from aiohttp import ClientError, ClientResponse, ClientSession, ClientTimeout

from .const import (
    API_BASE_URL,
    API_PREFIX,
    APP_VERSION,
    DEFAULT_ORIGIN_SESSION,
    DEFAULT_TOKEN,
)
from .models import EPSSiteInfo, parse_site_info

_LOGGER = logging.getLogger(__name__)

TIMEOUT = ClientTimeout(total=20)
FAILURES_BEFORE_REAUTH = 3


class EPSError(Exception):
    """Base error raised by the EPS API client."""


class EPSConnectionError(EPSError):
    """Raised when the EPS API cannot be reached or returns a server error."""


class EPSAuthError(EPSError):
    """Raised when credentials or session are rejected."""


class EPSApiClient:
    """Async read-only client for the EPS / Homiris API."""

    def __init__(
        self,
        session: ClientSession,
        username: str,
        password: str,
        token: str = DEFAULT_TOKEN,
        origin_session: str = DEFAULT_ORIGIN_SESSION,
        base_url: str = API_BASE_URL,
    ) -> None:
        """Initialize the EPS API client."""
        self._session = session
        self._username = str(username)
        self._password = password
        self._token = token or DEFAULT_TOKEN
        self._origin_session = origin_session or DEFAULT_ORIGIN_SESSION
        self._base_url = base_url.rstrip("/") + "/"

        self._access_token: str | None = None
        self._session_id: str | None = None
        self._token_expires_at: float = 0.0
        self._site_info: EPSSiteInfo | None = None
        self._consecutive_failures = 0
        self._auth_lock = asyncio.Lock()

    @property
    def site_info(self) -> EPSSiteInfo | None:
        """Return the cached site metadata obtained during connect."""
        return self._site_info

    def _invalidate_session(self, drop_token: bool = False) -> None:
        self._session_id = None
        if drop_token:
            self._access_token = None
            self._token_expires_at = 0.0

    async def async_connect(self) -> EPSSiteInfo:
        """Authenticate and return site metadata."""
        await self._async_ensure_authenticated()
        if self._site_info is None or not self._site_info.site_id:
            raise EPSAuthError("No site information returned by EPS API")
        return self._site_info

    async def _async_ensure_authenticated(self) -> None:
        async with self._auth_lock:
            now = monotonic()
            token_valid = (
                self._access_token is not None and now < self._token_expires_at
            )
            if not token_valid:
                await self._async_fetch_token()
                self._session_id = None
            if self._session_id is None:
                await self._async_fetch_session()

    async def _async_fetch_token(self) -> None:
        payload = await self._async_raw_request(
            "POST",
            "token",
            headers={
                "Authorization": f"Basic {self._token}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "client_credentials", "scope": "PRODUCTION"},
        )
        if not isinstance(payload, dict) or not payload.get("access_token"):
            raise EPSAuthError("EPS API did not return an access token")

        self._access_token = str(payload["access_token"])
        expires_in = payload.get("expires_in", 3600)
        if isinstance(expires_in, (int, float)) and expires_in > 0:
            self._token_expires_at = monotonic() + expires_in - min(30, expires_in / 2)
        else:
            self._token_expires_at = monotonic() + 3500

    async def _async_fetch_session(self) -> None:
        payload = await self._async_raw_request(
            "POST",
            f"{API_PREFIX}connect",
            headers=self._api_headers(),
            json={
                "application": "SMARTPHONE",
                "typeDevice": "SMARTPHONE",
                "pwd": self._password,
                "login": self._username,
                "originSession": self._origin_session,
                "phoneType": "",
                "codeLanguage": "FR",
                "version": APP_VERSION,
                "timestamp": "0",
                "system": "",
            },
        )
        if not isinstance(payload, dict) or not payload.get("idSession"):
            raise EPSAuthError("EPS API did not return a session ID")

        self._session_id = str(payload["idSession"])
        self._site_info = parse_site_info(payload)

    def _api_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
            "Eps-Ctx-Source": "MOB-ABO",
            "Eps-Ctx-Username": self._username,
        }

    async def _async_api_get(
        self, path_template: str, *, allow_optional_error: bool = False
    ) -> Any:
        """Perform an authenticated GET request with single retry on expired session."""
        await self._async_ensure_authenticated()

        for attempt in range(2):
            path = path_template.format(session_id=self._session_id)
            try:
                result = await self._async_raw_request(
                    "GET",
                    f"{API_PREFIX}{path}",
                    headers=self._api_headers(),
                    allow_optional_error=allow_optional_error,
                )
            except EPSAuthError:
                if attempt == 0:
                    _LOGGER.debug("EPS session or token expired; re-authenticating")
                    self._invalidate_session(drop_token=True)
                    await self._async_ensure_authenticated()
                    continue
                self._invalidate_session(drop_token=True)
                raise
            except EPSConnectionError:
                self._consecutive_failures += 1
                if self._consecutive_failures >= FAILURES_BEFORE_REAUTH:
                    _LOGGER.debug(
                        "%s consecutive EPS failures; resetting session",
                        self._consecutive_failures,
                    )
                    self._consecutive_failures = 0
                    self._invalidate_session(drop_token=True)
                raise

            self._consecutive_failures = 0
            return result

        return None

    async def _async_raw_request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        allow_optional_error: bool = False,
        **kwargs: Any,
    ) -> Any:
        request_headers = {
            "Accept": "*/*",
            "User-Agent": f"Homiris/{APP_VERSION}",
            **headers,
        }
        try:
            async with self._session.request(
                method,
                self._base_url + path,
                headers=request_headers,
                allow_redirects=False,
                timeout=TIMEOUT,
                **kwargs,
            ) as response:
                return await self._handle_response(
                    response, allow_optional_error=allow_optional_error
                )
        except ClientError as err:
            raise EPSConnectionError(f"Cannot reach EPS API: {err}") from err
        except TimeoutError as err:
            raise EPSConnectionError("EPS API request timed out") from err

    async def _handle_response(
        self, response: ClientResponse, *, allow_optional_error: bool
    ) -> Any:
        if response.status < 300:
            return await response.json(content_type=None)

        body = (await response.text())[:300].strip()

        if response.status == HTTPStatus.UNAUTHORIZED:
            raise EPSAuthError(f"HTTP 401 from {response.url.path}: {body}")

        if response.status == HTTPStatus.FORBIDDEN:
            if "SESSION_EXPIREE" in body or not allow_optional_error:
                raise EPSAuthError(f"HTTP 403 from {response.url.path}: {body}")
            _LOGGER.debug(
                "Optional endpoint %s returned 403: %s", response.url.path, body
            )
            return None

        if allow_optional_error and response.status == HTTPStatus.NOT_FOUND:
            _LOGGER.debug("Optional endpoint %s returned 404", response.url.path)
            return None

        if response.status >= 500:
            _LOGGER.warning(
                "EPS API temporary gateway error (%s) on %s: %s",
                response.status,
                response.url.path,
                body,
            )
        raise EPSConnectionError(
            f"HTTP {response.status} from {response.url.path}: {body}"
        )

    async def async_get_homepage(self) -> dict[str, Any]:
        """Fetch the main homepage payload (alarm status, fire, temperature summary)."""
        data = await self._async_api_get("homepage/{session_id}")
        if not isinstance(data, dict):
            raise EPSConnectionError("Unexpected payload from homepage endpoint")
        return data

    async def async_get_equipment_list(self) -> list[dict[str, Any]]:
        """Fetch the list of testable security equipments and their health status."""
        data = await self._async_api_get(
            "equipment/list/{session_id}", allow_optional_error=True
        )
        return data if isinstance(data, list) else []

    async def async_get_temperature_devices(self) -> list[dict[str, Any]]:
        """Fetch the list of temperature-capable devices and their activation status."""
        data = await self._async_api_get(
            "temperature/{session_id}", allow_optional_error=True
        )
        return data if isinstance(data, list) else []

    async def async_get_temperature_followup(self) -> dict[str, Any]:
        """Fetch the latest temperature readings for active temperature probes."""
        data = await self._async_api_get(
            "temperature/followup/last/{session_id}", allow_optional_error=True
        )
        return data if isinstance(data, dict) else {}
