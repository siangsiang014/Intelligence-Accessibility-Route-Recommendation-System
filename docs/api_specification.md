# API planning

These endpoints come from the shared development plan. They are proposed
contracts, not implemented endpoints. Backend and frontend should agree on
field names, response schemas and error statuses before integrating.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/locations` | Available campus locations and coordinates |
| GET | `/api/pathways` | Campus walkway geometry and attributes |
| GET | `/api/profiles` | Supported mobility profiles |
| POST | `/api/route` | Accessible route recommendation |
| POST | `/api/reports` | Submit an inaccessible-path report |
| POST | `/api/admin/login` | Administrator authentication |
| GET | `/api/admin/reports` | Reports for administrator review |
| PATCH | `/api/admin/reports/<id>` | Approve or reject a report |

Example route request from the shared plan:

```json
{
  "start": "N28A",
  "destination": "UTM_DIGITAL",
  "profile": "wheelchair",
  "weather": "raining"
}
```

Agree on route geometry, distance in metres, accessibility cost, explanation
and warnings in the response. Define geometry coordinate order explicitly:
GeoJSON uses longitude/latitude, whereas Leaflet coordinate arrays normally
use latitude/longitude. Define responses for invalid input, no usable route,
missing data, unauthenticated administrators and server errors.

Location IDs in this example are illustrative until confirmed by the data
member. Also agree on profile IDs, weather values and report fields. Mock
responses should follow the agreed schema and be labelled synthetic.

Foreground tracking remains in the browser. Selecting a starting network node
from a device location needs an agreed matching policy; a nearby node alone
does not prove there is a usable connecting path. Do not store location history
by default or continuously send tracking updates to the backend.
