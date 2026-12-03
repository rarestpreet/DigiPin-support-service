# lockin-sdk (Python)

Client for the sher-lockin. Python 3.9 or newer.

```bash
pip install ./sdks/python        # from this repository
```

```python
from lockin_sdk import LockinClient

client = LockinClient("https://your-host", api_key="...")  # api_key only if the server needs one

# Address to DIGIPIN
r = client.address_to_digipin("Flat 302, Sector 62, Noida, Uttar Pradesh 201301")
r.digipin  # "39J438TJC7" style, 10 characters
r.match_level  # "street", "locality", "city" or "pincode": how much of the address matched
r.is_approximate  # True when only the city or PIN area was found
r.parsed.get("city")  # fields found in the text

# DIGIPIN to coordinates, with strings that open in a map
c = client.digipin_to_coordinates("39J49LL8T4")
c.latitude, c.longitude
c.map.coordinates  # "28.622793,77.213049"
c.map.geo_uri  # "geo:28.622793,77.213049"
c.map.google_maps_url
c.map.openstreetmap_url
```

Other calls: `encode(lat, lng)`, `parse(address)`, `digipin_to_address(digipin)` (nearest address, a hint only).

Errors raise `LockinError` with `code` (for example `INVALID_DIGIPIN`, `ADDRESS_NOT_FOUND`, `RATE_LIMITED`), `message`, `status`, `trace_id` and, for rate limits, `retry_after`. A network failure raises `LockinConnectionError`.

Use `with LockinClient(...) as client:` to close the connection automatically.
