# Route planner design

## Direction

Operate mode. Approved AccessMap-inspired sidebar/map composition with a maroon
and white theme. Code-first app surface. Used outdoors on phones and at desks:
light panels, dark text and deliberate contrast rather than a dark dashboard.

## Tokens

- Brand: #76243c; hover #59182c; selected tint #f8eff2.
- Ink: #272b30; secondary text #60666d; dividers #e2e4e7; surface #ffffff.
- Positive: #276345; warning ink #765015 on #fff7e7.
- Route: #76243c with a white casing; covered segment: #277464.
- Typography: system UI sans; body 14px, labels 13px, title 26px.
- Spacing: 4/8/12/16/20/24/32px. Controls at least 44px high.
- Panel is flat white with a dividing border; floating map controls use soft
  offset shadows. Corners 8px for controls and 12px for floating map surfaces.

## Composition and signature

72px top navigation; 388px desktop planner beside a full remaining map.
Signature interaction: rain and mobility selections change the illustrative
route and its concrete explanation together. Result is visible text, not map-only.
Mobile: map leads, a labelled collapsible planner forms the bottom work area.
No decorative hero, dashboard metrics, gradients, glass panels or card grids.

## States

Start with selected example endpoints and a clear demo notice. Submit reveals a
short loading state then labelled sample results. Changing inputs invalidates
the previous result. Equal endpoints show an inline error. Location is requested
only by a click and never stored. Reports are demo-only and are not submitted
or persisted. Leaflet failure retains an explicit recovery message and text UI.
Respect reduced motion. Native selects and radio controls preserve keyboard use.
