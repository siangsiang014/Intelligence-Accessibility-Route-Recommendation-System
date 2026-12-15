# Intelligent Accessibility Route Recommendation System

SCSE3103 Cognitive Computing project: a web prototype that recommends campus
walking routes suited to different mobility needs.

The initial zone covers N28A, N28, N24, Othman Restaurant and UTM Digital.
Supported profiles are wheelchair users, crutch or elderly users, stroller
users and regular pedestrians. Context includes a manual rain toggle and lift
operating hours.

## Project structure

```text
.
|-- config/                     # Mobility profiles, hard rules and fuzzy settings
|-- data/
|   |-- raw/                    # Original OSM exports and field survey records
|   |-- processed/              # Validated walkway graph and building frames
|   |-- samples/                # Small synthetic datasets for development
|   `-- schemas/                # Data contracts and attribute definitions
|-- doc/
|   |-- proposal/               # Proposal documentation
|   |-- design/                 # Architecture, data flow and interface design
|   |-- evaluation/             # Evaluation method and usability materials
|   |-- report/                 # Final report materials
|   `-- presentation/           # Demonstration and presentation materials
|-- evaluation/
|   |-- queries/                # Benchmark route queries
|   `-- results/               # Exported metrics and evaluation evidence
|-- scripts/                    # Data preparation and evaluation entry points
|-- src/
|   `-- iars/
|       |-- knowledge/          # Campus graph, building frames and validation
|       |-- reasoning/          # Hard accessibility constraints
|       |-- fuzzy/              # Mamdani membership functions and inference
|       |-- routing/            # A* recommendation and distance-only Dijkstra
|       |-- services/           # Recommendation orchestration and explanations
|       |-- reports/            # Path reports and administrator verification
|       |-- storage/            # Data loading and persistence
|       `-- web/
|           |-- templates/      # Web page templates, if needed by chosen framework
|           `-- static/
|               |-- css/
|               |-- js/         # Map and interface interactions
|               `-- images/
|-- tests/
|   |-- unit/                   # Individual algorithm and rule checks
|   |-- integration/            # Recommendation and report workflow checks
|   `-- fixtures/               # Small deterministic test datasets
|-- .gitignore
|-- README.md
`-- SCSE3103 COGNITIVE COMPUTING PROPOSAL.pdf
```

This is a directory scaffold only. Application code, dependencies, configuration
values and run commands will be added when the implementation stack is chosen.
The Python source layout follows the repository's existing Python ignore file;
the web framework, mapping library and persistence format remain undecided.
Empty directories contain `.gitkeep` so they can be included in Git.

## Planned recommendation flow

1. Load the campus graph, building facilities and data verification metadata.
2. Apply hard constraints for the selected mobility profile and lift availability.
3. Use Mamdani fuzzy inference to assign each usable walkway a difficulty factor
   of at least 1, then multiply its distance by that factor.
4. Find the lowest-cost route with A*; use distance-only Dijkstra for evaluation.
5. Explain the recommendation and warn about old or unverified walkway data.

User reports must be verified by an administrator before changing the map.

## Evaluation targets from the proposal

- Record stairs, ramps, slope, width and cover for every walkway in the zone.
- Return no stairs on wheelchair routes.
- Return a route in less than 2 seconds per request.
- Reduce barriers against the distance-only baseline in at least 80% of queries.
- Keep extra distance within 50% of the shortest route.
- Explain every returned route and achieve a SUS score of at least 68.
- Evaluate at least 30 queries covering all four profiles and both weather states.

These are targets to measure, not results already achieved. Record cases where
constraints leave no usable route or where the distance target cannot be met.

## Scope

The prototype excludes indoor navigation, live GPS tracking, turn-by-turn
directions, vehicle and bus routes, live weather and crowd feeds, and support
requiring audio guidance for visual impairments.

## Development

Start with data schemas and a small synthetic graph, then implement constraints,
fuzzy scoring and routing before connecting the web interface. Keep campus
survey observations distinct from synthetic development data.

See [source responsibilities](src/README.md), [data guidance](data/README.md),
[test scope](tests/README.md) and [evaluation guidance](evaluation/README.md).
