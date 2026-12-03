"""Tiny HTTP helper built on the standard library (no pip installs needed)."""
import json
import time
import urllib.error
import urllib.request

USER_AGENT = "OpenOpportunitiesIndia/1.0 (+https://github.com/) job-aggregator"


class FetchError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def get_json(url, *, method="GET", body=None, headers=None, timeout=25, retries=2):
    """Fetch a URL and parse JSON. Retries on network errors and 429/5xx."""
    data = None
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"

    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return json.loads(raw) if raw.strip() else {}  # e.g. Discord's 204
        except urllib.error.HTTPError as e:
            last = FetchError(f"HTTP {e.code} for {url}", e.code)
            if e.code in (400, 401, 403, 404, 410):
                break  # permanent: wrong slug or key, don't retry
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            last = FetchError(f"{type(e).__name__}: {e} for {url}")
        if attempt < retries:
            time.sleep(2 * (attempt + 1))
    raise last
