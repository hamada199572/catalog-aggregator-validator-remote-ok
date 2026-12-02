# src/catalog_pipeline/fetcher.py
import json
import logging
import time
from typing import Any, List

import requests
from requests import ConnectionError, HTTPError, Timeout

log = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# Default configuration
# ----------------------------------------------------------------------
DEFAULT_URL = "https://remoteok.com/api"
DEFAULT_USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:161.0) Gecko/20100101 Firefox/161.0")


def _exponential_backoff(attempt: int) -> float:
    """
    Return a delay (in seconds) that grows exponentially with the attempt
    number and adds a tiny random jitter.

    The sequence is: 1 s, 2 s, 4 s, 8 s … (+/‑ ~0.1 s).
    This pattern is a common best‑practice for retry loops because:

    * It gives the remote service a chance to recover between retries.
    * The jitter prevents many clients from retrying at the exact same moment,
      which could create a “thundering‑herd” problem.
    """
    base = 2 ** (attempt - 1)                     # 1, 2, 4, 8, …
    jitter = (0.5 - time.monotonic() % 1) * 0.1   # ±0.1 s random‑ish offset
    return base + jitter


def fetch_remoteok_jobs(
    url: str = DEFAULT_URL,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: int = 10,
    max_retries: int = 3,
) -> List[dict[str, Any]]:
    """
    Pull the list of job postings from the RemoteOK JSON API.

    Parameters
    ----------
    url : str, optional
        RemoteOK endpoint (default = ``DEFAULT_URL``).
    user_agent : str, optional
        Value for the ``User‑Agent`` request header.
    timeout : int, optional
        Seconds to wait for a response before raising ``Timeout``.
    max_retries : int, optional
        Number of total attempts (must be >= 1). Retries are performed only
        on connection‑level errors or on HTTP 5xx responses.

    Returns
    -------
    List[dict[str, Any]]
        A list of dictionaries, each representing a **valid job record**.
        The function automatically discards the “legal” metadata element
        that RemoteOK includes (it lacks an ``id`` key).

    Raises
    ------
    ValueError
        * ``max_retries`` is less than 1.
        * The API returned data that is not a JSON list.
        * The response body could not be parsed as JSON.
    RuntimeError
        All retry attempts failed (e.g., persistent network trouble).
    """
    if max_retries < 1:
        raise ValueError("max_retries must be >= 1")

    headers = {"User-Agent": user_agent}
    attempt = 0

    while attempt < max_retries:
        attempt += 1
        try:
            # ``requests.get`` is used as a context manager so the connection
            # is closed automatically.
            with requests.get(url, headers=headers, timeout=timeout) as response:
                response.raise_for_status()          # may raise HTTPError (4xx/5xx)
                data = response.json()               # may raise JSONDecodeError
        except (ConnectionError, Timeout) as exc:
            log.warning(
                "Attempt %d/%d failed due to a connection issue: %s",
                attempt,
                max_retries,
                exc,
            )
        except HTTPError as exc:
            # ``exc.response`` can be None → guard safely.
            status = getattr(exc.response, "status_code", None)

            if status is not None and 500 <= status < 600:
                # Server‑side error – safe to retry.
                log.warning(
                    "Attempt %d/%d received a 5xx server error (status %s): %s",
                    attempt,
                    max_retries,
                    status,
                    exc,
                )
            else:
                # 4xx errors or missing response are considered permanent.
                raise RuntimeError(
                    f"Unrecoverable HTTP error (status {status})"
                ) from exc
        except (json.JSONDecodeError, ValueError) as exc:
            # The response body could not be parsed as valid JSON.
            raise ValueError("Invalid JSON returned by RemoteOK") from exc
        else:
            # SUCCESS – filter out any entry that does not look like a job.
            # RemoteOK adds a single “legal” dict that lacks an ``id`` key.
            filtered = [
                item for item in data if isinstance(item, dict) and "id" in item
            ]
            return filtered

        # If we still have retries left, wait before the next attempt.
        if attempt < max_retries:
            time.sleep(_exponential_backoff(attempt))

    # All attempts exhausted – raise a clear error.
    raise RuntimeError(
        f"Failed to fetch RemoteOK jobs after {max_retries} attempts"
    )