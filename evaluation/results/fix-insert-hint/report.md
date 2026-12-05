# Evaluation results: core

- Suite: `f913f205f2d2`
- Sandbox: docker
- Runs per task: 3
- Agent settings: `{"agent_files": "cd25b439282ab14a58f980c20d43655dbd1d7328a4b59a150bc5be8ebb81df95", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "insert_hint": true, "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.1-flash-lite", "price_in": 0.0, "price_out": 0.0, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T10 | 0/3 | 0.00 | 0.00 | 0.00–0.56 | always fails | 114215 (110118–117505) | 0.00000 (0.00000–0.00000) | 57.8 (28.1–89.8) | 0 / 1 |
| AH-T11 | 0/3 | 0.00 | 0.00 | 0.00–0.56 | always fails | 162634 (161156–163748) | 0.00000 (0.00000–0.00000) | 35.2 (23.7–52.7) | 0 / 3 |

- Pass rate in each repeat: 0.00, 0.00, 0.00
- Mean: 0.00; standard deviation: 0.00; highest minus lowest: 0.00
