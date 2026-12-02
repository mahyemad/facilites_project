# Evaluation results: core

- Suite: `b08aa1b44125`
- Sandbox: docker
- Runs per task: 5
- Agent settings: `{"agent_files": "49d129c1d062d79954f88bbd65b96bd24a0744e712742a6b4de47f6541d8d0c8", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "max_cost": 0.25, "max_steps": 3, "model": "gemini-3.1-flash-lite", "price_in": 0.0, "price_out": 0.0, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T04 | 2/5 | 0.40 | 0.55 | 0.12–0.77 | flaky | 26485 (25840–26989) | 0.00000 (0.00000–0.00000) | 45.5 (6.5–122.6) | 0 / 0 |
| AH-T06 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 18548 (18007–19750) | 0.00000 (0.00000–0.00000) | 9.2 (4.5–15.2) | 0 / 0 |
| AH-T07 | 1/5 | 0.20 | 0.45 | 0.04–0.62 | flaky | 18654 (17867–19288) | 0.00000 (0.00000–0.00000) | 22.4 (4.5–87.4) | 0 / 0 |
| AH-T08 | 1/5 | 0.20 | 0.45 | 0.04–0.62 | flaky | 20413 (19729–21877) | 0.00000 (0.00000–0.00000) | 14.0 (6.3–29.4) | 0 / 0 |
| AH-T09 | 2/5 | 0.40 | 0.55 | 0.12–0.77 | flaky | 18878 (18442–19615) | 0.00000 (0.00000–0.00000) | 33.4 (4.2–134.0) | 0 / 0 |
| AH-T10 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 20232 (18756–21286) | 0.00000 (0.00000–0.00000) | 57.2 (7.5–126.7) | 0 / 1 |
| AH-T11 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 29643 (29506–29682) | 0.00000 (0.00000–0.00000) | 7.6 (4.0–14.9) | 0 / 1 |
| AH-T12 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 27861 (27709–28043) | 0.00000 (0.00000–0.00000) | 14.8 (4.9–45.4) | 0 / 0 |
| AH-T13 | 1/5 | 0.20 | 0.45 | 0.04–0.62 | flaky | 34517 (33479–35727) | 0.00000 (0.00000–0.00000) | 22.6 (7.2–45.7) | 0 / 1 |
| VR-T01 | 3/5 | 0.60 | 0.55 | 0.23–0.88 | flaky | 9963 (9497–10495) | 0.00000 (0.00000–0.00000) | 14.9 (5.9–21.8) | 0 / 2 |

- Pass rate in each repeat: 0.00, 0.20, 0.40, 0.30, 0.10
- Mean: 0.20; standard deviation: 0.16; highest minus lowest: 0.40
