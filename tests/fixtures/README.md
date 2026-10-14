# Test fixtures

| File | What it protects | Runs against |
| --- | --- | --- |
| `policy-cases.json` | The decision rules: how one placement is judged under a policy. | One made-up placement, so catalog changes never affect it. |
| `verified-cases.json` | Real answers checked by hand against provider documentation. | The real `catalogs/` in this repository. |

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
      "expected": "ALLOWED"
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `name` | Short description; shown as the test name. |
| `policy` | Same fields as a [policy file](../../docs/usage.md#policy-files). With `models`, the case runs `check`; without, it runs `search`. |
| `expected` | The result the documentation supports: `ALLOWED`, `BLOCKED` or `UNKNOWN`. |

Verified cases ignore evidence age: they pin where processing happens, not how recently the
documentation was read. Evidence age has its own tests.
