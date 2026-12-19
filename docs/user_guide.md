# Frontend preview guide

From the project root, with Flask installed in the local MSYS2 environment:

```powershell
.\.venv\bin\python.exe -m flask --app run run --debug
```

Open http://127.0.0.1:5000/. Stop the server with Ctrl+C. Development only.

## Plan an example route

Choose different start and destination locations, a mobility profile and the
manual rain setting. Select Find a route. The map and text result show an
illustrative route and explain the sample decision. Change an input to clear
the old result; use the swap control to reverse endpoints. On phones, scroll
inside the planner or collapse its labelled header to reveal more of the map.
Map controls zoom and fit the example campus locations; the Map key expands
or collapses its legend.

The demo adapter in `app/static/js/api.js` creates synthetic geometry; it does
not implement A*, fuzzy logic, hard safety constraints or an API connection.
None of its coordinates, distances or accessibility properties are surveyed.
Do not use the displayed route for real navigation.

## Optional location marker

Select Show my location to request browser permission. On HTTPS or localhost,
the browser can display a marker and accuracy circle. The selected starting
point does not change automatically; select it manually. Select Stop location
tracking to end the watch. Tracking also stops when the app becomes hidden.
The application does not store location history or upload location updates.
Map tiles are fetched from OpenStreetMap. Permission denial or positioning
failure leaves manual planning available. Real-device geolocation still needs
manual testing.

## Preview a barrier report

Open Report a barrier, choose location and barrier type, then add a description
of 10–1,000 characters. Preview report validates the form and shows a confirmation
that nothing was submitted or saved. Edit this report returns to the form.
No report API or administrator workflow is connected yet.

## Remaining work

Backend integration and verified campus data, admin screens, PWA installation,
icons, and real-device testing are still pending. Admin template placeholders
are not exposed as functional authentication pages.

## Design and verification

`PRODUCT.md` records the product brief. `DESIGN.md` records the maroon-and-white
Operate-mode interface and tokens. Desktop and narrow-screen layout were
inspected in-browser; route generation, rain, equal endpoints and swapping were
exercised. Phone layout was checked at 390 x 844 without document overflow;
planner collapse and report preview/edit were also verified in-browser.
The Impeccable engine could not initialize its cache, so the design
used its written guidance with a separate code review instead of an engine audit.
