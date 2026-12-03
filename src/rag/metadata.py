"""Version and slot constants for the Chroma metadata schema.

Chroma only stores scalar values, so list-valued fields (sectors,
beneficiaries, geography, locations) are written as numbered keys:
``sector_1``, ``sector_2``, …  The retriever rebuilds an exact membership
filter from those slots.  The constants below cap the number of slots and are
shared by ingestion, filtering and the health checks.
"""

from __future__ import annotations

# Bump this whenever the metadata layout changes; ``ingest`` writes it to the
# manifest and ``stats``/``doctor`` use it to tell the user that a rebuild is
# needed.
METADATA_VERSION = 2

# Maximum list lengths observed in marts.dim_opportunity.  A record with fewer
# values simply omits the remaining keys.
MAX_SECTOR_SLOTS = 30
MAX_BENEFICIARY_SLOTS = 11
MAX_GEOGRAPHY_SLOTS = 8
MAX_LOCATION_SLOTS = 12
