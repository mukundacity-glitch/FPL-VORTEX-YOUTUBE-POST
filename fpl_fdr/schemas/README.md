# Offline ingestion contracts

The registry contains observed source schemas, not implicit permission to ingest them.
An approved source must declare a nonempty `schema.required` mapping from field
names to allowed JSON types (`integer`, `number`, `string`, `boolean`, `null`,
`object`, `array`). Optional keys are `primary_key`, `nonnegative`,
`probabilities`, `timestamps`, and `allow_empty`.

Validation inspects every record without coercion. CSV cells are strings until an
explicit, reviewed transformation creates a typed JSON row file. Store the
transformation version in a versioned approved registry. Do not silently parse
empty cells as zero. Source schemas and license permissions are separate checks.

`row_contract.example.json` is synthetic documentation, not an enabled provider.
Changing a registry does not integrate it into the production pipeline. Existing
bootstrap/fixture/schedule validators stay unchanged. Field availability joins
and historical membership validity are Stage 2, not established by this schema.
