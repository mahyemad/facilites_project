# Evaluation results: core

- Suite: `31e67ad7693e`
- Sandbox: docker
- Runs per task: 5
- Agent settings: `{"agent_files": "cd25b439282ab14a58f980c20d43655dbd1d7328a4b59a150bc5be8ebb81df95", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "insert_hint": true, "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.1-flash-lite", "output_limit": 30000, "price_in": 0.0, "price_out": 0.0, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T07 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 89502 (51358–124357) | 0.00000 (0.00000–0.00000) | 44.3 (19.0–67.0) | 0 / 0 |

- Pass rate in each repeat: 0.00, 1.00, 1.00, 1.00, 1.00
- Mean: 0.80; standard deviation: 0.45; highest minus lowest: 1.00
