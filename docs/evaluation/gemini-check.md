# Gemini API check

Can `gemini-3.5-flash-lite` use a tool, return JSON to a schema and stream, all in one request? Google's documentation does not say so for this model.

**Yes.** Checked with real calls on 2026-12-31: the model asked for the tool in the first turn and streamed schema-valid JSON in the second.

| Turn | Result | Time to first text | Total | Input / output tokens | Cost |
|---|---|---|---|---|---|
| 1: question, tool and schema | tool call | (no text) | 1.44 s | 73 / 24 | $0.0000819 |
| 2: tool result | JSON answer in 3 pieces | 0.84 s | 1.08 s | 126 / 26 | $0.0001028 |

Total spent: $0.00018. This is one run of a tiny request, so the times show the order of magnitude only. Real questions carry far more text.

Saved: [`check.json`](../../evaluation/gemini/results/check.json) and the two raw responses beside it, which CI replays.

Not checked: that `store: false`, which was accepted, also keeps calls out of the AI Studio project logs. The owner can confirm it on the Logs page there.

Run it again (needs `GEMINI_API_KEY` in `.env` and the PostgreSQL container):

```sh
docker compose --env-file .env -f infra/compose.yaml up -d --wait postgres
GEMINI_SPEND_CAP_USD=0.10 uv run python evaluation/gemini/check.py
```
