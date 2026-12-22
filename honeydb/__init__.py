"""HoneyDB — Python API wrapper and CLI for the HoneyDB API.

See https://honeydb.io for more information.
"""

from honeydb.api.client import (
    ASN_RISK_SCANNERS,
    BAD_HOSTS_FORMATS,
    BAD_HOSTS_TESTNET,
    DATACENTER_PROVIDERS,
    Client,
)
from honeydb.exceptions import (
    HoneyDBAuthError,
    HoneyDBError,
    HoneyDBNotFoundError,
    HoneyDBRateLimitError,
)

__version__ = "2.4.0"

__all__ = [
    "Client",
    "ASN_RISK_SCANNERS",
    "BAD_HOSTS_FORMATS",
    "BAD_HOSTS_TESTNET",
    "DATACENTER_PROVIDERS",
    "HoneyDBError",
    "HoneyDBAuthError",
    "HoneyDBNotFoundError",
    "HoneyDBRateLimitError",
    "__version__",
]
