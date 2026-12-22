"""HoneyDB API client.

A thin, typed wrapper around the HoneyDB REST API (https://honeydb.io).
Requests are made over a pooled :class:`requests.Session` with automatic
retries on transient failures.
"""

from __future__ import annotations

import datetime
import ipaddress
import re
from typing import Any
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from honeydb.exceptions import (
    HoneyDBAuthError,
    HoneyDBError,
    HoneyDBNotFoundError,
    HoneyDBRateLimitError,
)

__all__ = [
    "ASN_RISK_SCANNERS",
    "BAD_HOSTS_FORMATS",
    "BAD_HOSTS_TESTNET",
    "Client",
    "DATACENTER_PROVIDERS",
]

#: Response formats accepted by :meth:`Client.bad_hosts`. ``csv`` is returned
#: as unparsed text.
BAD_HOSTS_FORMATS: tuple[str, ...] = (
    "json",
    "csv",
)

#: Values accepted by the ``testnet`` argument of the bad-hosts methods.
#: ``exclude`` (the API's default) leaves out addresses in the RFC 5737
#: documentation blocks (192.0.2.0/24, 198.51.100.0/24 and 203.0.113.0/24);
#: ``include`` keeps them.
BAD_HOSTS_TESTNET: tuple[str, ...] = (
    "exclude",
    "include",
)

#: Datacenter/cloud providers supported by the ``/datacenter/<provider>`` endpoint.
DATACENTER_PROVIDERS: tuple[str, ...] = (
    "aws",
    "azure",
    "azure/china",
    "azure/germany",
    "azure/gov",
    "cloudflare",
    "gcp",
    "ibm",
    "oracle",
)

#: Scanner selectors accepted by the ``/asn-risk`` endpoint. Mirrors the API's
#: ``scanners`` validator (``/^(exclude|only|include)$/``). From the August
#: 2026 report on, known internet scanners are excluded from the ranking and
#: reported separately, so ``only`` selects that scanner report while
#: ``exclude`` and ``include`` are compatibility no-ops that return the
#: ranking. On the July 2026 report the values are a legacy row filter.
ASN_RISK_SCANNERS: tuple[str, ...] = (
    "exclude",
    "only",
    "include",
)

# Shapes accepted by the ``/asn-risk`` validators: ``period`` is
# ``/^[0-9]{4}-(0[1-9]|1[0-2])$/`` and ``limit`` is ``/^([0-9]{1,5}|all)$/``.
_PERIOD_RE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_LIMIT_DIGITS_RE = re.compile(r"^[0-9]{1,5}$")
_LIMIT_ALL = "all"
# 0 is rejected because the API silently floors it to 1; the ceiling is the
# largest value the API's 5-digit ``limit`` validator accepts.
_LIMIT_MIN = 1
_LIMIT_MAX = 99999
# ``Retry-After`` as a plain number of seconds. float() alone would also accept
# exponents, underscores and "inf"; the HTTP-date form is not converted.
_RETRY_AFTER_RE = re.compile(r"^[0-9]+(\.[0-9]+)?$", re.ASCII)
_CSV_MEDIA_TYPE = "text/csv"

JSON = Any


# -- argument validation ---------------------------------------------------


def _validate_period(period: str | None) -> str | None:
    """Return ``period`` unchanged, or ``None``.

    Raises:
        ValueError: If ``period`` is not a ``YYYY-MM`` month.
    """
    if period is None:
        return None
    if not isinstance(period, str) or not _PERIOD_RE.match(period):
        raise ValueError(
            f"Invalid period {period!r}; expected a YYYY-MM month, e.g. '2026-08'"
        )
    return period


def _validate_limit(limit: int | str | None) -> str | None:
    """Return the query-string form of ``limit``, or ``None``.

    Accepts ``"all"``, an ``int`` from 1 to 99999, or a string of 1-5 decimal
    digits (the form the CLI's ``--limit`` produces).

    Raises:
        ValueError: If ``limit`` is none of those.
    """
    if limit is None:
        return None
    if limit == _LIMIT_ALL:
        return _LIMIT_ALL
    # bool is a subclass of int, so limit=True must not pass as limit=1.
    if isinstance(limit, int) and not isinstance(limit, bool):
        if _LIMIT_MIN <= limit <= _LIMIT_MAX:
            return str(limit)
    elif (
        isinstance(limit, str)
        and _LIMIT_DIGITS_RE.match(limit)
        and int(limit) >= _LIMIT_MIN
    ):
        return limit
    raise ValueError(
        f"Invalid limit {limit!r}; expected {_LIMIT_ALL!r} or an integer "
        f"between {_LIMIT_MIN} and {_LIMIT_MAX}"
    )


def _validate_scanners(scanners: str | None) -> str | None:
    """Return ``scanners`` unchanged, or ``None``.

    Raises:
        ValueError: If ``scanners`` is not one of :data:`ASN_RISK_SCANNERS`.
    """
    if scanners is None:
        return None
    if scanners not in ASN_RISK_SCANNERS:
        raise ValueError(
            f"Unknown scanners filter {scanners!r}; "
            f"expected one of {', '.join(ASN_RISK_SCANNERS)}"
        )
    return scanners


def _validate_format(format: str | None) -> str | None:
    """Return ``format`` unchanged, or ``None``.

    Raises:
        ValueError: If ``format`` is not one of :data:`BAD_HOSTS_FORMATS`.
    """
    if format is None:
        return None
    if not isinstance(format, str) or format not in BAD_HOSTS_FORMATS:
        raise ValueError(
            f"Unknown format {format!r}; expected one of {', '.join(BAD_HOSTS_FORMATS)}"
        )
    return format


def _validate_testnet(testnet: str | None) -> str | None:
    """Return ``testnet`` unchanged, or ``None``.

    Raises:
        ValueError: If ``testnet`` is not one of :data:`BAD_HOSTS_TESTNET`.
    """
    if testnet is None:
        return None
    if not isinstance(testnet, str) or testnet not in BAD_HOSTS_TESTNET:
        raise ValueError(
            f"Unknown testnet value {testnet!r}; "
            f"expected one of {', '.join(BAD_HOSTS_TESTNET)}"
        )
    return testnet


# The API's own rule for ``/domains/<domain>``: two or more labels, so neither
# ``..`` nor the sibling routes ``index`` and ``root-domains`` can match.
_DOMAIN_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_DOMAIN_RE = re.compile(rf"{_DOMAIN_LABEL}(?:\.{_DOMAIN_LABEL})+\.?\Z")
_DOMAIN_MAX = 253
_DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_SHA256_RE = re.compile(r"[0-9A-Fa-f]{64}\Z")


def _validate_domain(domain: str) -> str:
    """Return ``domain`` unchanged, or raise ``ValueError``."""
    if (
        not isinstance(domain, str)
        or len(domain.rstrip(".")) > _DOMAIN_MAX
        or not _DOMAIN_RE.match(domain)
    ):
        raise ValueError(
            f"Invalid domain {domain!r}; expected a name such as 'example.com'"
        )
    return domain


def _validate_day(day: str) -> str:
    """Return ``day`` unchanged if it is a real ``YYYY-MM-DD`` date."""
    if isinstance(day, str) and _DAY_RE.match(day):
        try:
            datetime.date.fromisoformat(day)
        except ValueError:
            pass
        else:
            return day
    raise ValueError(
        f"Invalid day {day!r}; expected a real date as YYYY-MM-DD, e.g. '2026-12-13'"
    )


def _validate_sha256(sha256: str) -> str:
    """Return ``sha256`` in lowercase, or raise ``ValueError``."""
    if not isinstance(sha256, str) or not _SHA256_RE.match(sha256):
        raise ValueError(
            f"Invalid SHA-256 {sha256!r}; expected 64 hexadecimal characters"
        )
    return sha256.lower()


def _validate_ipv4(ip_address: str) -> str:
    """Return ``ip_address`` unchanged if it is a dotted-quad IPv4 address."""
    if isinstance(ip_address, str):
        try:
            return str(ipaddress.IPv4Address(ip_address))
        except ValueError:
            pass
    raise ValueError(f"Invalid IPv4 address {ip_address!r}")


def _parse_retry_after(value: str | None) -> float | None:
    """Return a ``Retry-After`` header value in seconds, or ``None``."""
    if value is None:
        return None
    value = value.strip()
    if not _RETRY_AFTER_RE.match(value):
        return None
    return float(value)


class Client:
    """Client for the HoneyDB API.

    Args:
        api_id: Your HoneyDB API ID.
        api_key: Your HoneyDB API key.
        timeout: Per-request timeout in seconds.
        base_url: Base URL of the API (override for testing/proxies).
        session: An existing :class:`requests.Session` to reuse. If omitted, a
            pooled session with retries is created and owned by this client.
        retries: Number of automatic retries for transient errors (429/5xx).

    Example:
        >>> from honeydb import Client
        >>> with Client("api_id", "api_key") as honeydb:
        ...     hosts = honeydb.bad_hosts()
    """

    DEFAULT_BASE_URL = "https://honeydb.io/api"

    def __init__(
        self,
        api_id: str,
        api_key: str,
        *,
        timeout: float = 30.0,
        base_url: str = DEFAULT_BASE_URL,
        session: requests.Session | None = None,
        retries: int = 3,
    ) -> None:
        self.api_id = api_id
        self.api_key = api_key
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")

        self._owns_session = session is None
        self.session = session or self._build_session(retries)
        self.session.headers.update(
            {
                "X-HoneyDb-ApiId": self.api_id,
                "X-HoneyDb-ApiKey": self.api_key,
                "Accept": "application/json",
            }
        )

    # -- infrastructure ---------------------------------------------------

    @staticmethod
    def _build_session(retries: int) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=retries,
            connect=retries,
            read=retries,
            status=retries,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET", "PUT", "DELETE"}),
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any | None = None,
    ) -> requests.Response:
        """Send a request and return the response once its status is OK."""
        url = f"{self.base_url}{path}"
        try:
            response = self.session.request(
                method,
                url,
                params=params,
                json=json,
                timeout=self.timeout,
            )
        except requests.RequestException as error:
            raise HoneyDBError(f"Request to {url} failed: {error}") from error

        self._raise_for_status(response)
        return response

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any | None = None,
    ) -> JSON:
        """Send a request and return the parsed JSON body.

        Raises:
            HoneyDBAuthError: On HTTP 401/403.
            HoneyDBNotFoundError: On HTTP 404.
            HoneyDBRateLimitError: On HTTP 429.
            HoneyDBError: On any other HTTP or transport error, or an
                unparseable response body.
        """
        url = f"{self.base_url}{path}"
        response = self._send(method, path, params=params, json=json)

        # Some endpoints (e.g. datacenter feeds with no entitlement/data) return
        # an empty or whitespace-only body with a success status; treat as None.
        if not response.content or not response.text.strip():
            return None
        try:
            return response.json()
        except ValueError as error:
            raise HoneyDBError(
                f"Response from {url} was not valid JSON",
                status_code=response.status_code,
                response=response.text,
            ) from error

    def _request_csv(self, path: str, *, params: dict[str, Any] | None = None) -> str:
        """Send a GET request and return the CSV body as text, unparsed.

        Raises:
            HoneyDBAuthError: On HTTP 401/403.
            HoneyDBNotFoundError: On HTTP 404.
            HoneyDBRateLimitError: On HTTP 429.
            HoneyDBError: On any other HTTP or transport error, or a response
                that is not non-empty UTF-8 CSV.
        """
        url = f"{self.base_url}{path}"
        response = self._send("GET", path, params=params)

        # A server or proxy that dropped ``format`` answers 200 with JSON; that
        # must not be handed back as CSV.
        content_type = response.headers.get("Content-Type")
        media_type = (content_type or "").split(";", 1)[0].strip().lower()
        if media_type != _CSV_MEDIA_TYPE:
            raise HoneyDBError(
                f"Expected CSV from {url} but the response Content-Type "
                f"was {content_type!r}",
                status_code=response.status_code,
                response=response.text,
            )
        # Decoded here rather than via response.text: without a charset,
        # requests falls back to ISO-8859-1 for text/* bodies.
        try:
            text = response.content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise HoneyDBError(
                f"CSV response from {url} was not valid UTF-8",
                status_code=response.status_code,
                response=response.content.decode("utf-8", errors="replace"),
            ) from error
        # The API always sends the header line, so an empty body is a fault,
        # not an empty list.
        if not text or text.isspace():
            raise HoneyDBError(
                f"CSV response from {url} was empty",
                status_code=response.status_code,
                response=text,
            )
        return text

    @staticmethod
    def _raise_for_status(response: requests.Response) -> None:
        if response.ok:
            return

        status = response.status_code
        body = response.text
        message = f"HoneyDB API returned HTTP {status}: {body[:200]}"
        details: dict[str, Any] = {
            "status_code": status,
            "response": body,
            "retry_after": _parse_retry_after(response.headers.get("Retry-After")),
        }

        if status in (401, 403):
            raise HoneyDBAuthError(message, **details)
        if status == 404:
            raise HoneyDBNotFoundError(message, **details)
        if status == 429:
            raise HoneyDBRateLimitError(message, **details)
        raise HoneyDBError(message, **details)

    @staticmethod
    def _seg(value: Any) -> str:
        """URL-encode a single path segment."""
        return quote(str(value), safe="")

    # -- lifecycle --------------------------------------------------------

    def close(self) -> None:
        """Close the underlying session if this client owns it."""
        if self._owns_session:
            self.session.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- bad hosts --------------------------------------------------------

    def bad_hosts(
        self,
        mydata: bool = False,
        *,
        format: str | None = None,
        testnet: str | None = None,
    ) -> JSON:
        """Return bad hosts seen in the last 24 hours.

        Args:
            mydata: If ``True``, return only data from sensors you operate.
            format: ``"json"`` (the default) or ``"csv"``; see
                :data:`BAD_HOSTS_FORMATS`. Ignored when ``mydata`` is ``True``:
                the API serves own-sensor data as JSON only, so parsed JSON
                is returned.
            testnet: ``"exclude"`` (the API's default) leaves out addresses in
                the RFC 5737 documentation blocks; ``"include"`` keeps them.
                See :data:`BAD_HOSTS_TESTNET`. Applies to JSON and CSV, with
                or without ``mydata``.

        Returns:
            The parsed JSON list by default. With ``format="csv"``, the CSV
            text as a ``str``, exactly as sent by the API (header line
            ``remote_host,count,last_seen``) and not parsed.

        Raises:
            ValueError: If ``format`` or ``testnet`` is not a supported value.
            HoneyDBError: If CSV was requested and the response is not CSV.
        """
        format = _validate_format(format)
        testnet = _validate_testnet(testnet)
        params = {} if testnet is None else {"testnet": testnet}
        if format == "csv" and not mydata:
            return self._request_csv("/bad-hosts", params={"format": "csv", **params})
        path = "/bad-hosts/mydata" if mydata else "/bad-hosts"
        return self._request("GET", path, params=params)

    def bad_hosts_by_service(
        self, service: str, mydata: bool = False, *, testnet: str | None = None
    ) -> JSON:
        """Return bad hosts for a given service (last 24 hours).

        This endpoint is JSON only.

        Args:
            service: Service/protocol name to filter on.
            mydata: If ``True``, return only data from sensors you operate.
            testnet: ``"exclude"`` (the API's default) leaves out addresses in
                the RFC 5737 documentation blocks; ``"include"`` keeps them.
                See :data:`BAD_HOSTS_TESTNET`.

        Raises:
            ValueError: If ``testnet`` is not a supported value.
        """
        testnet = _validate_testnet(testnet)
        path = f"/bad-hosts/{self._seg(service)}"
        if mydata:
            path += "/mydata"
        params = {} if testnet is None else {"testnet": testnet}
        return self._request("GET", path, params=params)

    # -- ip context -------------------------------------------------------

    def ip(self, ip_address: str) -> JSON:
        """Return full context for an IP (netinfo, threat, history, scanner...)."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}")

    def ip_geo(self, ip_address: str) -> JSON:
        """Return geolocation information for an IP."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}/geo")

    def ip_netinfo(self, ip_address: str) -> JSON:
        """Return AS number, organization and location data for an IP."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}/netinfo")

    def ip_threatinfo(self, ip_address: str) -> JSON:
        """Return threat intel information for an IP."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}/threatinfo")

    def ip_internet_scanner(self, ip_address: str) -> JSON:
        """Return whether an IP is a known internet scanner."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}/internet-scanner")

    def ip_history(self, ip_address: str) -> JSON:
        """Return history of an IP's interactions with the HoneyDB network."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}/history")

    def ip_cve(self, ip_address: str) -> JSON:
        """Return CVEs observed from an IP."""
        return self._request("GET", f"/ip/{self._seg(ip_address)}/cve")

    def ip_captured_files(self, ip_address: str) -> JSON:
        """Return the files an IPv4 address delivered to HoneyDB sensors.

        Returns an empty list when it delivered none. See
        :meth:`captured_files` for how to treat the data.

        Raises:
            ValueError: If ``ip_address`` is not an IPv4 address.
        """
        return self._request("GET", f"/ip/{_validate_ipv4(ip_address)}/captured-files")

    def ip_cidr(self, cidr: str) -> JSON:
        """Return all IP addresses within a network range (CIDR)."""
        return self._request("GET", f"/ip/cidr/{self._seg(cidr)}")

    # -- asn --------------------------------------------------------------

    def asn(self, as_number: int | str) -> JSON:
        """Return AS number and organization name. Counts against monthly limits."""
        return self._request("GET", f"/asn/{self._seg(as_number)}")

    def asn_prefixes(self, as_number: int | str) -> JSON:
        """Return IP prefixes for an ASN. Counts against monthly limits."""
        return self._request("GET", f"/asn/{self._seg(as_number)}/prefixes")

    def asn_risk(
        self,
        *,
        period: str | None = None,
        limit: int | str | None = None,
        scanners: str | None = None,
    ) -> JSON:
        """Return the monthly ASN risk report. Counts against monthly limits.

        From the August 2026 report on, known internet scanners are excluded
        from the ranking and listed, unscored, in ``scanner_report`` as benign
        activity. Such a month is marked by
        ``methodology["scanner_handling"] == "separate_report"``.

        Args:
            period: Report month as ``YYYY-MM``. Omit for the newest report.
            limit: Row cap: ``"all"``, an ``int`` from 1 to 99999, or a string
                of 1-5 decimal digits. Omit for an uncapped report. Caps
                ``asns`` only, never ``scanner_report["asns"]``.
            scanners: Report selector, one of :data:`ASN_RISK_SCANNERS`.
                ``"only"`` puts the scanner report's rows in ``asns``;
                omitted, ``"include"`` and ``"exclude"`` all return the
                ranking. On the July 2026 report (methodology 1.0) there is no
                scanner report, so ``"only"`` returns a report whose ``asns``
                is empty.

        Returns:
            The parsed JSON body: a report object on success, or an empty list
            when no report exists for that month. ``available_months`` lists
            the valid ``period`` values, but it is present only on a
            successful response -- so call with no ``period`` first, read the
            months off that response, then request a specific one. The
            uncapped report is large (~600 KB); pass ``limit`` for interactive
            use.

            ``asns_report`` (``"ranking"`` or ``"scanners"``) says which
            report ``asns`` holds. Scanner rows are activity rows: they carry
            no ``risk_score``, ``rank``, ``percentile``, ``components`` or
            ``prior`` key. ``scanner_report`` is present on every response
            from August 2026 on, whatever ``scanners`` is. See the "ASN risk"
            section of the README for the full field notes.

        Raises:
            ValueError: If ``period``, ``limit`` or ``scanners`` is malformed.
        """
        validated = {
            "period": _validate_period(period),
            "limit": _validate_limit(limit),
            "scanners": _validate_scanners(scanners),
        }
        params = {key: value for key, value in validated.items() if value is not None}
        return self._request("GET", "/asn-risk", params=params)

    def asn_risk_history(self, as_number: int | str) -> JSON:
        """Return an ASN's risk row, scanner status and history. Counts against limits.

        Returns:
            The parsed JSON body: an object, or an empty list when the ASN is
            in neither the ranking nor the scanner report anywhere in the
            six-month look-back.

            ``latest`` is the ASN's row in the newest month: a ranked row, an
            activity row with no ``rank``, ``risk_score`` or ``percentile``
            when the ASN is a known scanner, or ``None``. The top-level
            ``known_scanner`` is ``None`` or an object describing the newest
            month in which the ASN was a known scanner; its ``period`` may
            differ from ``latest_month``, so compare the two. Each ``history``
            entry carries a boolean ``known_scanner``; entries for scanner
            months have ``None`` rank, score and percentile. See the "ASN
            risk" section of the README for the full field notes.
        """
        return self._request("GET", f"/asn/{self._seg(as_number)}/risk")

    def asns(self) -> JSON:
        """Return ASNs that interacted with the network in the previous day."""
        return self._request("GET", "/asns")

    def asns_7d(self) -> JSON:
        """Return ASNs that interacted with the network in the last 7 days."""
        return self._request("GET", "/asns-7d")

    # -- cve --------------------------------------------------------------

    def cve(self, cve: str) -> JSON:
        """Return IP history for a given CVE."""
        return self._request("GET", f"/cve/{self._seg(cve)}")

    def cve_ip(self, ip_address: str) -> JSON:
        """Return CVE history for a given IP address."""
        return self._request("GET", f"/cve/ip/{self._seg(ip_address)}")

    def cve_report(
        self, *, period: str | None = None, limit: int | str | None = None
    ) -> JSON:
        """Return the monthly CVE Exploitation Report. Counts against limits.

        Args:
            period: Report month as ``YYYY-MM``. Omit for the newest report.
            limit: Maximum number of rows in ``cves``: ``"all"``, an ``int``
                from 1 to 99999, or a string of 1-5 decimal digits. Omit for
                every row, which is a large response.

        Returns:
            The report object, or an empty list when that month has no report.
            ``available_months`` on a report lists the valid ``period`` values.

        Raises:
            ValueError: If ``period`` or ``limit`` is malformed.
        """
        validated = {
            "period": _validate_period(period),
            "limit": _validate_limit(limit),
        }
        params = {key: value for key, value in validated.items() if value is not None}
        return self._request("GET", "/cve-report", params=params)

    # -- domains ----------------------------------------------------------

    def domains(self) -> JSON:
        """Return every domain extracted from honeypot traffic (beta)."""
        return self._request("GET", "/domains")

    def domains_index(self) -> JSON:
        """Return the domains with first/last seen, services and counts (beta)."""
        return self._request("GET", "/domains/index")

    def domains_root_domains(self) -> JSON:
        """Return the unique root domains seen in honeypot traffic (beta)."""
        return self._request("GET", "/domains/root-domains")

    def domain(self, domain: str) -> JSON:
        """Return the daily activity history of one domain (beta).

        Raises:
            ValueError: If ``domain`` is not a domain name.
        """
        return self._request("GET", f"/domains/{_validate_domain(domain)}")

    # -- captured files ---------------------------------------------------

    def captured_files(self) -> JSON:
        """Return a summary of the files attackers delivered to the sensors.

        Metadata only: file contents are never returned. File names, usernames
        and URLs were chosen by attackers, so treat them as untrusted text and
        do not open the URLs.
        """
        return self._request("GET", "/captured-files")

    def captured_files_daily(self, day: str) -> JSON:
        """Return the files captured on one UTC day, at most 5,000 listed.

        Args:
            day: The day as ``YYYY-MM-DD``.

        Returns an empty list when nothing was captured. See
        :meth:`captured_files` for how to treat the data.

        Raises:
            ValueError: If ``day`` is not a real date in that form.
        """
        return self._request("GET", f"/captured-files/daily/{_validate_day(day)}")

    def captured_files_sample(self, sha256: str) -> JSON:
        """Return what HoneyDB knows about one captured file.

        Args:
            sha256: The file's SHA-256, in either letter case.

        Returns an empty list when HoneyDB has not seen the file. See
        :meth:`captured_files` for how to treat the data.

        Raises:
            ValueError: If ``sha256`` is not 64 hexadecimal characters.
        """
        return self._request(
            "GET", f"/captured-files/sample/{_validate_sha256(sha256)}"
        )

    # -- sensor data ------------------------------------------------------

    def sensor_data(
        self,
        sensor_data_date: str,
        from_id: int | str | None = None,
        mydata: bool = True,
    ) -> JSON:
        """Return sensor event data for a given date.

        Args:
            sensor_data_date: Date in ``YYYY-MM-DD`` format.
            from_id: Continue retrieving records after this event id (paging).
            mydata: If ``True`` (default), return only data from your sensors.
        """
        path = "/sensor-data/mydata" if mydata else "/sensor-data"
        params: dict[str, Any] = {"sensor-data-date": sensor_data_date}
        if from_id is not None:
            params["from-id"] = from_id
        return self._request("GET", path, params=params)

    def sensor_data_count(self, sensor_data_date: str, mydata: bool = True) -> JSON:
        """Return a count of sensor event data for a given date.

        Args:
            sensor_data_date: Date in ``YYYY-MM-DD`` format.
            mydata: If ``True`` (default), count only data from your sensors.
        """
        path = "/sensor-data/count/mydata" if mydata else "/sensor-data/count"
        return self._request("GET", path, params={"sensor-data-date": sensor_data_date})

    # -- services / stats -------------------------------------------------

    def services(self) -> JSON:
        """Return the network services (protocols) emulated by sensors."""
        return self._request("GET", "/services")

    def stats(self, year: int, month: int) -> JSON:
        """Return summary stats for a given year and month."""
        return self._request("GET", "/stats", params={"year": year, "month": month})

    # -- monitors ---------------------------------------------------------

    def monitors(self) -> JSON:
        """Return the list of current monitors. Not counted against monthly limits."""
        return self._request("GET", "/monitors")

    def create_monitors(self, monitors: list[dict[str, Any]]) -> JSON:
        """Create one or more monitors.

        Args:
            monitors: A list of monitor definitions. Each is a dict such as
                ``{"monitor_type": "ip_address", "ip_address": "1.2.3.4",
                "description": "..."}``. Supported ``monitor_type`` values include
                ``ip_address``, ``ip_range``, ``asn`` and ``string``.
        """
        return self._request("PUT", "/monitors", json=monitors)

    def delete_monitors(self, ids: list[int]) -> JSON:
        """Delete monitors by id.

        Args:
            ids: List of monitor ids to delete.
        """
        return self._request("DELETE", "/monitors", json={"ids": ids})

    def monitors_logs(self) -> JSON:
        """Return all monitor logs."""
        return self._request("GET", "/monitors/logs")

    def monitors_notifications(self) -> JSON:
        """Return the list of configured monitor notifications."""
        return self._request("GET", "/monitors/notifications")

    # -- nodes ------------------------------------------------------------

    def nodes(self, mydata: bool = False) -> JSON:
        """Return honeydb-agent nodes seen in the last 3 days.

        Does not count against monthly limits.

        Args:
            mydata: If ``True``, return only your nodes.
        """
        path = "/nodes/mydata" if mydata else "/nodes"
        return self._request("GET", path)

    # -- payload history --------------------------------------------------

    def payload_history_remote_hosts(self) -> JSON:
        """Return remote hosts from which payload data was extracted, by year."""
        return self._request("GET", "/payload-history/remote-hosts")

    def payload_history_attributes(self) -> JSON:
        """Return the list of attributes extracted from payload data."""
        return self._request("GET", "/payload-history/attributes")

    def payload_history_attribute(self, attribute: str) -> JSON:
        """Return historical payload data grouped by the given attribute."""
        return self._request(
            "GET", f"/payload-history/attributes/{self._seg(attribute)}"
        )

    def payload_history(self, year: int, month: int | None = None) -> JSON:
        """Return payload data for a year (and optional month).

        .. deprecated::
            This endpoint is deprecated by the HoneyDB API and may be removed.
        """
        path = f"/payload-history/{self._seg(year)}"
        if month is not None:
            path += f"/{self._seg(month)}"
        return self._request("GET", path)

    def payload_history_services(self) -> JSON:
        """Return services from which payload data was extracted.

        .. deprecated:: Deprecated by the HoneyDB API.
        """
        return self._request("GET", "/payload-history/services")

    def payload_history_service(self, service: str) -> JSON:
        """Return payload data for a given service.

        .. deprecated:: Deprecated by the HoneyDB API.
        """
        return self._request("GET", f"/payload-history/{self._seg(service)}")

    def payload_history_hash(self, hash: str) -> JSON:
        """Return payload data for a given hash.

        .. deprecated:: Deprecated by the HoneyDB API.
        """
        return self._request("GET", f"/payload-history/{self._seg(hash)}")

    def payload_history_hash_remote_hosts(self, hash: str, year: int) -> JSON:
        """Return remote hosts for a given hash and year.

        .. deprecated:: Deprecated by the HoneyDB API.
        """
        return self._request(
            "GET",
            f"/payload-history/{self._seg(hash)}/remote-hosts/{self._seg(year)}",
        )

    def payload_history_remote_host(self, remote_host: str) -> JSON:
        """Return payload data hashes for a given remote host.

        .. deprecated:: Deprecated by the HoneyDB API.
        """
        return self._request(
            "GET", f"/payload-history/remote-hosts/{self._seg(remote_host)}"
        )

    # -- internet scanner -------------------------------------------------

    def internet_scanner(self, ip_address: str) -> JSON:
        """Return whether an IP is part of a known internet scanning service."""
        return self._request("GET", f"/internet-scanner/{self._seg(ip_address)}")

    def internet_scanner_info(self, ip_address: str) -> JSON:
        """Return internet-scanner status plus details about the scanning entity."""
        return self._request("GET", f"/internet-scanner/info/{self._seg(ip_address)}")

    # -- datacenter -------------------------------------------------------

    def datacenter(self, provider: str) -> JSON:
        """Return datacenter/cloud IP ranges for a provider.

        Does not count against monthly limits. See https://honeydb.io/threats
        for the full list of uncounted endpoints.

        Args:
            provider: One of :data:`DATACENTER_PROVIDERS` (e.g. ``"aws"``,
                ``"gcp"``, ``"azure/china"``).

        Raises:
            ValueError: If ``provider`` is not recognized.
        """
        if provider not in DATACENTER_PROVIDERS:
            raise ValueError(
                f"Unknown datacenter provider {provider!r}; "
                f"expected one of {', '.join(DATACENTER_PROVIDERS)}"
            )
        # provider may contain a sub-path (e.g. "azure/china"); keep the slash.
        return self._request("GET", f"/datacenter/{provider}")
