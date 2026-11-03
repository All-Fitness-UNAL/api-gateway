# Contract-shaped LLM tasks, awaited synchronously by the gateway

The Android contract needs a 7-day Routine and a 7-day Diet with structured ingredients, and alternatives for a single Exercise or Recipe. The LLM service only offered a single workout, a single recipe with ingredients as free text, and an exercise guide. We extended the LLM service with request types whose output matches the contract (`GENERATE_WEEKLY_ROUTINE`, `GENERATE_DIET_DAY`, `GENERATE_EXERCISE_ALTERNATIVE`, `GENERATE_RECIPE_ALTERNATIVE`) instead of having the gateway compose many small tasks and parse free text, which would be fragile and too slow for the app's time budget.

The LLM service is queue-based (Redis `LPUSH` in, result key out), but the contract makes AI endpoints blocking with an 85 s server deadline. The gateway therefore pushes the Generation Task and polls the result key until an 80 s deadline, answering `AI_TIMEOUT` after it, rather than exposing a 202-and-poll API the app does not support. A Diet is generated as 7 parallel per-day tasks, because one task for 20–35 recipes risks the deadline and the model's output limit; the trade-off is that days cannot see each other's meals, so variety relies on the prompt and on avoiding the recipes of the Diet being replaced.

## Consequences

- Each blocking AI request holds a gateway worker for up to 80 s; the gateway must run with enough workers or threads.
- A Diet Regeneration fails as a whole if any of its 7 day tasks fails, leaving the Active Diet intact.
- The two repos share a task contract (documented in the LLM service's `API_INTEGRATION.md`) and must change together.
