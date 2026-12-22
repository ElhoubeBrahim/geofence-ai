# Test fixtures

| File | What it protects | Runs against |
| --- | --- | --- |
| `policy-cases.json` | The decision rules: how one placement is judged under a policy. | One made-up placement, so catalog changes never affect it. |
| `verified-placements.json` | Where processing happens for one model, region and deployment type, checked by hand against provider documentation. | The real `catalogs/` in this repository. |
| `verified-cases.json` | Whole `check` or `search` answers checked by hand against provider documentation. | The real `catalogs/` in this repository. |

## Adding a verified placement

This is the golden dataset. Each row is one fact from the provider documentation: is this model
offered in this region with this deployment type, and if so, in which countries can prompts and
responses be processed?

```json
{
  "provider": "azure",
  "model": "gpt-4.1-mini",
  "region": "westeurope",
  "deployment_type": "Standard",
  "offered": true,
  "processing": ["IE", "NL"],
  "sources": ["https://learn.microsoft.com/..."],
  "quote": "Prompts and responses are processed within the customer-specified Azure geography",
  "notes": "Europe geography: West Europe (NL) and North Europe (IE)",
  "verified_at": "2026-10-25"
}
```

| Field | Meaning |
| --- | --- |
| `provider`, `model`, `region`, `deployment_type` | The placement, spelled as in `catalogs/`. |
| `model_version` | Optional. Without it, every version of the model in that region and deployment type must match. |
| `offered` | `false` when the documentation does not list the model there; the catalog must not list it either. |
| `processing` | Countries as ISO codes, where `EU` and `EEA` expand to their members; or `"GLOBAL"`, or `"UNKNOWN"` when the documentation does not say. Not needed when `offered` is `false`. |
| `sources`, `quote` | The pages read and the sentence that settles the boundary, so the row can be rechecked when it fails. |
| `verified_at` | The date you checked it. `null` marks a draft, which is skipped. |

For every verified row, `test_verified_placements.py`:

1. Checks that the catalog has the placement (or doesn't, for `offered: false`) with exactly these
   processing countries. This catches the catalog builder misreading the documentation.
2. Generates policies from the documented countries and checks each decision: the exact boundary is
   `ALLOWED`, the boundary minus one country is `BLOCKED`, a country outside it is `BLOCKED`, `EU`
   is `ALLOWED` only when every country is in the EU, and `GLOBAL` is `ALLOWED`. Global and unknown
   boundaries get their own variants.

How to collect rows:

- Read the documentation first and write the row, then compare with the catalog. Looking at the
  tool's answer first makes it easy to confirm a wrong one.
- The boundary usually depends on the deployment type and region, not the model. Settle the rule
  once per deployment type and region, then sample models from the availability tables.
- Keep `offered: false` rows: they catch placements the catalog lists by mistake.
- When a verified row fails, fix the catalog builder or the evaluator, not the row, unless the
  documentation changed. Then update `quote` and `verified_at`.

## Adding a verified case

When you check a model, region and policy against the provider's documentation, and especially
after fixing a wrong result in the catalog builder or the evaluator, record what the
documentation says in `verified-cases.json`. If a later catalog refresh or code change contradicts
it, `pytest libs/tests` fails. The daily catalog refresh runs the same tests before it opens its
pull request, so a regression never reaches `main` unnoticed.

For example, a check that Claude Sonnet 4.5 can run with EU-only processing on AWS:

```json
{
  "cases": [
    {
      "name": "claude-sonnet-4-5 on AWS can stay in the EU",
      "policy": { "models": ["claude-sonnet-4-5"], "providers": ["aws"], "processing": "EU" },
      "expected": "ALLOWED",
      "why": "The eu. profile from Frankfurt goes to DE, SE, IT, ES, IE and FR.",
      "sources": ["https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-5.html"]
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `name` | Short description; shown as the test name. |
| `policy` | Same fields as a [policy file](../../docs/usage.md#policy-files). With `models`, the case runs `check`; without, it runs `search`. |
| `expected` | The result the documentation supports: `ALLOWED`, `BLOCKED` or `UNKNOWN`. |
| `why`, `sources` | What settles the answer and the pages it comes from, shown when the case fails. |

Verified cases ignore evidence age: they pin where processing happens, not how recently the
documentation was read. Evidence age has its own tests.
