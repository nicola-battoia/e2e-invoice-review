#!/usr/bin/env bash

(cd backend && uv run --locked --no-sync uvicorn app.main:app --reload) &
(cd frontend && pnpm dev) &
wait
