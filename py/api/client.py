import asyncio
import logging
import re
import time
from contextlib import contextmanager

import httpx

from .capabilities import (
    API_SOURCE_AIHUBMIX,
    API_SOURCES,
    AIHUBMIX_BASE_URL,
    AUTH_MODES,
    DEFAULT_API_SOURCE,
    DEFAULT_AUTH_MODE,
    DEFAULT_BASE_URL,
    DEFAULT_SEND_SEED,
)
from .exceptions import NanoBananaAPIError


LOG = logging.getLogger(__name__)


class IncompleteResponseError(ConnectionError):
    def __init__(self, response, model, trace_id, expected, received):
        self.trace_id = trace_id
        self.status = response.status_code
        self.expected = expected
        self.received = received
        self.missing = expected - received if expected is not None else None
        super().__init__(f"Incomplete API response model={model} HTTP {self.status} "
                         f"received {received} bytes, expected {expected}, missing {self.missing}. "
                         "请先核实上游生成结果和扣费记录。")


@contextmanager
def _check_body(response, source, attempt):
    trace = response.headers.get("x-trace-id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", trace):
        trace = None
    match = re.search(r"/models/([a-zA-Z0-9._-]{1,100}):generateContent$", response.request.url.path)
    model = match[1] if match else "unknown"
    length = response.headers.get("content-length", "")
    expected = int(length) if re.fullmatch(r"[0-9]{1,18}", length) and "transfer-encoding" not in response.headers else None
    LOG.info("NanoBanana provider=%s model=%s attempt=%d status=%d trace_id=%s expected=%s",
             source, model, attempt, response.status_code, trace, expected)
    # Pre-buffered transports have already consumed the body before stream() returns.
    buffered = response.is_stream_consumed
    try:
        yield
    except (httpx.RemoteProtocolError, httpx.ReadError) as exc:
        if expected is None and "incomplete chunked read" not in str(exc):
            raise
        if expected is not None and response.num_bytes_downloaded >= expected:
            raise
        cause = exc
    else:
        if buffered or expected is None or response.num_bytes_downloaded >= expected:
            return
        cause = None
    error = IncompleteResponseError(response, model, trace, expected, response.num_bytes_downloaded)
    LOG.warning("NanoBanana provider=%s attempt=%d trace_id=%s %s", source, attempt, trace, error)
    raise error from cause


class _Recovery:
    def __init__(self, path, paid_retry):
        if path and (not isinstance(path, str) or not re.fullmatch(r"/(?:[a-zA-Z0-9_-]+/)+\{trace_id\}", path)):
            raise ValueError("result_path must be a relative path ending in /{trace_id}")
        if not isinstance(paid_retry, bool):
            raise ValueError("allow_paid_retry must be a JSON boolean")
        self.path = path
        self.paid_retry = paid_retry

    def lookup(self, error):
        if error.status == 200 and self.path and error.trace_id:
            return self.path.format(trace_id=error.trace_id)
        return None

    def retry(self, error, attempt):
        if not self.path and self.paid_retry and error.status == 200 and attempt == 1:
            LOG.warning("NanoBanana retrying interrupted generation once. Additional charges possible.")
            return True
        return False

    @staticmethod
    def result(response, error):
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, dict) and data.get("trace_id") == error.trace_id:
                result = data.get("response")
                if isinstance(result, dict) and isinstance(result.get("candidates"), list) and result["candidates"]:
                    LOG.info("NanoBanana retrieved original result trace_id=%s", error.trace_id)
                    return result
        raise error


def _build_timeout_config(timeout):
    return httpx.Timeout(connect=timeout, read=timeout, write=timeout, pool=timeout)


def _normalize_auth_mode(auth_mode):
    normalized = (auth_mode or DEFAULT_AUTH_MODE).strip().lower()
    if normalized not in AUTH_MODES:
        raise ValueError(f"auth_mode must be one of: {', '.join(AUTH_MODES)}.")
    return normalized


def _normalize_api_source(api_source):
    normalized = (api_source or DEFAULT_API_SOURCE).strip().lower()
    if normalized not in API_SOURCES:
        raise ValueError(f"api_source must be one of: {', '.join(API_SOURCES)}.")
    return normalized


def _build_headers(api_key, auth_mode):
    headers = {"Content-Type": "application/json"}
    if auth_mode == "bearer":
        headers["Authorization"] = f"Bearer {api_key}"
    elif auth_mode == "x-goog-api-key":
        headers["x-goog-api-key"] = api_key
    return headers


class Client:
    def __init__(
        self,
        api_key,
        timeout=60,
        base_url=None,
        auth_mode=None,
        send_seed=DEFAULT_SEND_SEED,
        api_source=DEFAULT_API_SOURCE,
        result_path="",
        allow_paid_retry=False,
    ):
        api_key = (api_key or "").strip()
        if not api_key:
            raise ValueError("api_key is required.")

        self._recovery = _Recovery(result_path, allow_paid_retry)
        self.api_key = api_key
        self.timeout = timeout
        self.api_source = self.normalize_api_source(api_source)
        default_url = AIHUBMIX_BASE_URL if self.api_source == API_SOURCE_AIHUBMIX else DEFAULT_BASE_URL
        default_auth = "x-goog-api-key" if self.api_source == API_SOURCE_AIHUBMIX else DEFAULT_AUTH_MODE
        self.base_url = (base_url or default_url).strip().rstrip("/")
        self.auth_mode = self.normalize_auth_mode(auth_mode or default_auth)
        self.send_seed = bool(send_seed)
        timeout_config = _build_timeout_config(timeout)
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout_config,
            headers=self.build_headers(self.api_key, self.auth_mode),
        )

    @staticmethod
    def normalize_auth_mode(auth_mode):
        return _normalize_auth_mode(auth_mode)

    @staticmethod
    def normalize_api_source(api_source):
        return _normalize_api_source(api_source)

    @staticmethod
    def build_headers(api_key, auth_mode):
        return _build_headers(api_key, auth_mode)

    def request(self, method, path, *, attempt=1, **kwargs):
        if "json" in kwargs and isinstance(kwargs["json"], dict):
            print(f"[ComfyUI-Nanobanana] {method} {path} payload keys={list(kwargs['json'].keys())}")

        try:
            with self._client.stream(method, path, **kwargs) as response:
                with _check_body(response, self.api_source, attempt):
                    response.read()
        except httpx.TimeoutException as exc:
            raise TimeoutError(f"API request timed out after {self.timeout}s while waiting for {method} {path}.") from exc
        except httpx.HTTPError as exc:
            raise ConnectionError(f"API request failed for {method} {path}: {exc}") from exc

        if response.status_code != 200:
            raise NanoBananaAPIError.from_response(response)

        return response.json()

    def list_models(self):
        return self.request("GET", str(httpx.URL(self.base_url).copy_with(path="/v1/models")), headers={"Authorization": f"Bearer {self.api_key}"})

    def generate_content(self, model_name, payload):
        path = f"/v1beta/models/{model_name}:generateContent"
        if self.api_source != API_SOURCE_AIHUBMIX:
            path = "/gemini" + path
        for attempt in (1, 2):
            try:
                return self.request("POST", path, json=payload, attempt=attempt)
            except IncompleteResponseError as error:
                lookup = self._recovery.lookup(error)
                if lookup:
                    try:
                        response = self._client.get(lookup, follow_redirects=False)
                        return self._recovery.result(response, error)
                    except (httpx.HTTPError, ValueError):
                        LOG.warning("NanoBanana result lookup failed, no resubmission")
                if not self._recovery.retry(error, attempt):
                    raise
                time.sleep(2)

    def close(self):
        self._client.close()


class AsyncClient:
    def __init__(
        self,
        api_key,
        timeout=60,
        base_url=None,
        auth_mode=None,
        send_seed=DEFAULT_SEND_SEED,
        api_source=DEFAULT_API_SOURCE,
        result_path="",
        allow_paid_retry=False,
    ):
        api_key = (api_key or "").strip()
        if not api_key:
            raise ValueError("api_key is required.")

        self._recovery = _Recovery(result_path, allow_paid_retry)
        self.api_key = api_key
        self.timeout = timeout
        self.api_source = self.normalize_api_source(api_source)
        default_url = AIHUBMIX_BASE_URL if self.api_source == API_SOURCE_AIHUBMIX else DEFAULT_BASE_URL
        default_auth = "x-goog-api-key" if self.api_source == API_SOURCE_AIHUBMIX else DEFAULT_AUTH_MODE
        self.base_url = (base_url or default_url).strip().rstrip("/")
        self.auth_mode = self.normalize_auth_mode(auth_mode or default_auth)
        self.send_seed = bool(send_seed)
        timeout_config = _build_timeout_config(timeout)
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout_config,
            headers=self.build_headers(self.api_key, self.auth_mode),
        )

    @staticmethod
    def normalize_auth_mode(auth_mode):
        return _normalize_auth_mode(auth_mode)

    @staticmethod
    def normalize_api_source(api_source):
        return _normalize_api_source(api_source)

    @staticmethod
    def build_headers(api_key, auth_mode):
        return _build_headers(api_key, auth_mode)

    async def request(self, method, path, *, attempt=1, **kwargs):
        if "json" in kwargs and isinstance(kwargs["json"], dict):
            print(f"[ComfyUI-Nanobanana] {method} {path} payload keys={list(kwargs['json'].keys())}")

        try:
            async with self._client.stream(method, path, **kwargs) as response:
                with _check_body(response, self.api_source, attempt):
                    await response.aread()
        except httpx.TimeoutException as exc:
            raise TimeoutError(f"API request timed out after {self.timeout}s while waiting for {method} {path}.") from exc
        except httpx.HTTPError as exc:
            raise ConnectionError(f"API request failed for {method} {path}: {exc}") from exc

        if response.status_code != 200:
            raise NanoBananaAPIError.from_response(response)

        return response.json()

    async def list_models(self):
        return await self.request("GET", str(httpx.URL(self.base_url).copy_with(path="/v1/models")), headers={"Authorization": f"Bearer {self.api_key}"})

    async def generate_content(self, model_name, payload):
        path = f"/v1beta/models/{model_name}:generateContent"
        if self.api_source != API_SOURCE_AIHUBMIX:
            path = "/gemini" + path
        for attempt in (1, 2):
            try:
                return await self.request("POST", path, json=payload, attempt=attempt)
            except IncompleteResponseError as error:
                lookup = self._recovery.lookup(error)
                if lookup:
                    try:
                        response = await self._client.get(lookup, follow_redirects=False)
                        return self._recovery.result(response, error)
                    except (httpx.HTTPError, ValueError):
                        LOG.warning("NanoBanana result lookup failed, no resubmission")
                if not self._recovery.retry(error, attempt):
                    raise
                await asyncio.sleep(2)

    async def close(self):
        await self._client.aclose()
