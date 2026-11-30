"""Run against a local server:  uv run python examples/basic.py

Set DIGIPIN_URL and DIGIPIN_API_KEY if your server is elsewhere or needs a key.
"""

import os

from digipin_sdk import DigipinClient, DigipinError

with DigipinClient(
    os.environ.get("DIGIPIN_URL", "http://localhost:8000"),
    api_key=os.environ.get("DIGIPIN_API_KEY"),
) as client:
    # DIGIPIN to coordinates, with strings that open in a map
    place = client.digipin_to_coordinates("39J49LL8T4")
    print("lat,lng      ", place.map.coordinates)
    print("geo link     ", place.map.geo_uri)
    print("google maps  ", place.map.google_maps_url)

    # Address to DIGIPIN
    try:
        found = client.address_to_digipin("Dak Bhawan, Sansad Marg, New Delhi, Delhi 110001")
        print("digipin      ", found.formatted, "| matched at", found.match_level)
        if found.is_approximate:
            print("note: only the", found.match_level, "was found, the point is approximate")
    except DigipinError as err:
        print("error", err.code, err.message, "trace", err.trace_id)
