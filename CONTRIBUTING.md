# Contributing

Use a focused branch and a pull request targeting main. Keep essential implementation and its tests together. Use synthetic, non-identifying fixtures only. Never commit keys, scan logs from real customers, licensed repair data, or personal vehicle identifiers.

## Local verification

Python 3.12 or 3.13 is required. From the repository root:

```sh
python -m compileall -q mechiq tests
python -m unittest discover -s tests -v
```

CI checks both Python versions on Ubuntu and Windows. All required checks must pass; merge eligibility is not proof of diagnostic validity. Do not weaken branch protection or test assertions to get a merge.

## Engineering boundaries

Read docs/diagnostic-contract.md before changing diagnostic behavior. Preserve unknowns, source attribution, and contradictions. Never infer a failed part from a DTC alone, certify a vehicle safe, or propose actuator commands or hazardous tests. Document limitations and include regression cases when fixing defects.

External contributions are proposals. The maintainer decides whether to accept them. Safety-critical logic should receive independent qualified review before any production use.
