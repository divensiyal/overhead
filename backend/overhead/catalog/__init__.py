"""Satellite catalog toolkit: download, parse and summarise CelesTrak data.

Reusable on its own (no web framework or database imports):

    from overhead.catalog import CelesTrakClient, parse_satcat_csv, enrich_satcat
"""

from .celestrak import (
    DEFAULT_GP_SOURCES,
    CelesTrakClient,
    CelesTrakError,
    DataSource,
    GPSource,
    LocalDirSource,
)
from .gp import frame_to_elements, merge_gp_sources, parse_gp_csv, row_to_elements
from .satcat import CATEGORIES, WORKING_STATUS, enrich_satcat, parse_satcat_csv
from .stats import build_stats

__all__ = [
    "CATEGORIES",
    "DEFAULT_GP_SOURCES",
    "WORKING_STATUS",
    "CelesTrakClient",
    "CelesTrakError",
    "DataSource",
    "GPSource",
    "LocalDirSource",
    "build_stats",
    "enrich_satcat",
    "frame_to_elements",
    "merge_gp_sources",
    "parse_gp_csv",
    "parse_satcat_csv",
    "row_to_elements",
]
