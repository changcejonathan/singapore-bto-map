"""Readers for the keyed site fields in data/curated/site_locations.csv.

bounding_roads holds the roads printed around a site on its site plan, '|'-separated with no
spaces (user, 2026-11-06), e.g. 'Bayshore Drive|Bayshore Walk'. Block 5 reads it through
bounding_roads().

road_check_exceptions holds roads whose bounding-road check the user reviewed and accepted,
'road=reason' parts '|'-separated (user, 2026-11-07); read with road_check_exceptions().
"""

SEPARATOR = "|"


class SiteFieldError(Exception):
    pass


def bounding_roads(value):
    """['Bayshore Drive', 'Bayshore Walk'] from 'Bayshore Drive|Bayshore Walk': split on '|',
    each name trimmed. Blank gives []. An empty name (e.g. 'A||B' or a trailing '|') raises
    SiteFieldError rather than being dropped."""
    if not (value or "").strip():
        return []
    roads = [part.strip() for part in value.split(SEPARATOR)]
    if any(not r for r in roads):
        raise SiteFieldError(f"bounding_roads {value!r}: empty road name")
    return roads


def road_check_exceptions(value, roads=None):
    """{road: reason} from 'Road A=reason|Road B=reason' (user, 2026-11-07): roads whose
    bounding-road check the user has reviewed. Blank gives {}. Each part needs a road name,
    '=' and a reason; the road must be one of `roads` (its bounding_roads) when given, and
    may appear once. Anything else raises SiteFieldError."""
    if not (value or "").strip():
        return {}
    out = {}
    for part in value.split(SEPARATOR):
        road, eq, reason = part.partition("=")
        road, reason = road.strip(), reason.strip()
        if not eq or not road or not reason:
            raise SiteFieldError(f"road_check_exceptions {value!r}: {part!r} isn't road=reason")
        if road in out:
            raise SiteFieldError(f"road_check_exceptions {value!r}: {road!r} twice")
        if roads is not None and road not in roads:
            raise SiteFieldError(f"road_check_exceptions {value!r}: {road!r} isn't in "
                                 f"bounding_roads {roads}")
        out[road] = reason
    return out
