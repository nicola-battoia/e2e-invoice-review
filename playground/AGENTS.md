# Playground agent instructions

Read [../AGENTS.md](../AGENTS.md) first. Playground scripts are explicit live evaluators and provider checks. They run outside `backend/` but import the application package from there.

## Running scripts

Run every playground script from `backend` with the locked environment and local `.env` present:

```bash
uv run --locked --no-sync python ../playground/<script>.py
```

## Backend import bootstrap

Each script must add `backend/` to `sys.path` before importing `app.*`. Use this one-line pattern with `append` (not `insert`) and a walrus assignment so `REPOSITORY_ROOT` is available for sample paths:

```python
import json
import sys
from pathlib import Path

import nest_asyncio  # only when the script needs nested asyncio

sys.path.append(
    str((REPOSITORY_ROOT := Path(__file__).resolve().parents[1]) / "backend")
)

from app.services.document_classification_service import (  # noqa: E402
    DocumentClassificationService,
)
```

Keep these rules so Ruff and basedpyright stay clean:

- Put standard-library imports first, then a blank line, then third-party imports (`I001`).
- Append the backend path before any `app` import.
- Mark every deferred `app` import with `# noqa: E402` because it intentionally follows the path setup.
- Do not split `REPOSITORY_ROOT` and the `sys.path.append` call across separate assignments; the walrus form above is the project convention.
- Reuse `REPOSITORY_ROOT` for corpus paths such as `samples/manifest.json` and `samples/generated/`.

Static analysis for playground files is configured in [../pyrightconfig.json](../pyrightconfig.json) with `extraPaths: ["backend"]`. Do not add per-file pyright ignores when that config already resolves `app.*` imports.

## Verification

After editing a playground script:

```bash
uv run --locked --no-sync ruff check ../playground/<script>.py
```

Run the script itself when the change depends on Azure or the fictional corpus.
