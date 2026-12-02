# Evaluation results: core

- Suite: `b08aa1b44125`
- Sandbox: docker
- Runs per task: 5
- Agent settings: `{"agent_files": "49d129c1d062d79954f88bbd65b96bd24a0744e712742a6b4de47f6541d8d0c8", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.1-flash-lite", "price_in": 0.0, "price_out": 0.0, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T04 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 118893 (67442–154222) | 0.00000 (0.00000–0.00000) | 26.9 (16.6–44.8) | 0 / 0 |
| AH-T06 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 82913 (65578–104402) | 0.00000 (0.00000–0.00000) | 94.4 (32.5–182.2) | 0 / 9 |
| AH-T07 | 2/5 | 0.40 | 0.55 | 0.12–0.77 | flaky | 88212 (52254–104912) | 0.00000 (0.00000–0.00000) | 47.9 (39.9–55.8) | 0 / 0 |
| AH-T08 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 85313 (49815–124412) | 0.00000 (0.00000–0.00000) | 68.5 (11.5–245.7) | 0 / 6 |
| AH-T09 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 74060 (55299–101432) | 0.00000 (0.00000–0.00000) | 54.2 (20.3–116.7) | 0 / 0 |
| AH-T10 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 98885 (81879–105751) | 0.00000 (0.00000–0.00000) | 41.0 (17.7–94.4) | 0 / 5 |
| AH-T11 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 158105 (153950–166268) | 0.00000 (0.00000–0.00000) | 62.5 (41.4–89.3) | 0 / 5 |
| AH-T12 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 130458 (120612–140217) | 0.00000 (0.00000–0.00000) | 51.6 (28.0–106.3) | 0 / 0 |
| AH-T13 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 94148 (50753–142033) | 0.00000 (0.00000–0.00000) | 49.7 (20.8–112.0) | 0 / 0 |
| VR-T01 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 19040 (16195–29747) | 0.00000 (0.00000–0.00000) | 66.5 (23.2–134.5) | 0 / 1 |

- Pass rate in each repeat: 0.80, 0.70, 0.60, 0.60, 0.60
- Mean: 0.66; standard deviation: 0.09; highest minus lowest: 0.20
