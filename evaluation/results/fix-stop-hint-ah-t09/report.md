# Evaluation results: core

- Suite: `2d6bf70f23b8`
- Sandbox: docker
- Runs per task: 3
- Agent settings: `{"agent_files": "cd25b439282ab14a58f980c20d43655dbd1d7328a4b59a150bc5be8ebb81df95", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.1-flash-lite", "price_in": 0.0, "price_out": 0.0, "stop_hint": true, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T09 | 3/3 | 1.00 | 0.00 | 0.44–1.00 | always passes | 73178 (49001–97106) | 0.00000 (0.00000–0.00000) | 15.7 (13.0–19.0) | 0 / 0 |

- Pass rate in each repeat: 1.00, 1.00, 1.00
- Mean: 1.00; standard deviation: 0.00; highest minus lowest: 0.00
