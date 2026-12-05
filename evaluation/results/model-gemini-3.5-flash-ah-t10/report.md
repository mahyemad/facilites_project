# Evaluation results: core

- Suite: `ed9670865fb6`
- Sandbox: docker
- Runs per task: 3
- Agent settings: `{"agent_files": "49d129c1d062d79954f88bbd65b96bd24a0744e712742a6b4de47f6541d8d0c8", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.5-flash", "price_in": 0.0, "price_out": 0.0, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T10 | 0/3 | 0.00 | 0.00 | 0.00–0.56 | always fails | 61543 (16952–128777) | 0.00000 (0.00000–0.00000) | 45.0 (22.2–75.8) | 0 / 0 |

- Pass rate in each repeat: 0.00, 0.00, 0.00
- Mean: 0.00; standard deviation: 0.00; highest minus lowest: 0.00
