# Pack format

## Rule pack (law)

```yaml
id: demo-rules
jurisdiction: DEMO
version: 0.1.0
valid_from: "2026-01-01"
rules:
  - id: demo.closed.liquid-organic.altitude-800    # unique, stable
    title: Closed period for liquid organic fertilisers above 800 m
    type: closed_period                            # generic rule type
    group: closed.liquid_organic                   # rules in a group compete...
    priority: 10                                   # ...the highest matching priority wins
    applies_to: {fertiliser_classes: [liquid_organic]}
    when: {altitude_m_gt: 800}                     # parcel/season conditions
    params: {from: "11-15", to: "03-01"}           # [from, to) MM-DD, may wrap New Year
    outcome: block                                 # pass | warn | block | obligation
    status: example                                # verified | draft | placeholder | example
    source: {act: "...", url: "https://..."}       # shown to the user with every result
```

### Rule types

| Type | Params | Checks |
| --- | --- | --- |
| `closed_period` | `from`, `to` | application date |
| `buffer` | `min_distance_m` | parcel distance to water |
| `single_dose_max` | `max_n_kg_ha` | one application |
| `holding_annual_cap` | `max_kg_n_per_ha`, `warn_ratio` | livestock-manure N averaged over the holding |
| `plan_required_above_reference` | – | planned N vs the crop reference in the model pack |

### Conditions (`when`)

`altitude_m_gt`, `municipality_in`, `green_cover`. New conditions are added in
`compliance._when` and documented here.

## Model pack (agronomy)

Crop parameters (`n_uptake_kg_per_t`, `default_nmin_kg_ha`, `n_reference_limit_kg_ha`,
`n_credit_to_next_kg_ha`, `dressings`), fertiliser classes and nutrient contents, SOM model
parameters and timing thresholds.

## Lifecycle

1. Author from legal text, one rule per obligation, each with its source.
2. Add test cases; run `pytest`.
3. Review and sign-off by a domain authority; set `status: verified`.
4. Publish a new version; seasons pin the pack version and hash they were checked against.
