"""Import trafilatura once, without its import-time noise.

trafilatura imports urllib3's optional SOCKS support, which warns when PySocks
is absent. Smart Crawler never uses a proxy (the HTTP fetcher ignores proxy
settings so the network guard sees the real server), so the warning is noise.
Every module in this package imports trafilatura from here.
"""

import warnings

with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
    import trafilatura

__all__ = ["trafilatura"]
