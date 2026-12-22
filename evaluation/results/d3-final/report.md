# Evaluation results: core

- Suite: `b08aa1b44125`
- Sandbox: docker
- Runs per task: 5
- Agent settings: `{"agent_files": "cd25b439282ab14a58f980c20d43655dbd1d7328a4b59a150bc5be8ebb81df95", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "insert_hint": true, "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.1-flash-lite", "output_limit": 30000, "price_in": 0.0, "price_out": 0.0, "stop_hint": true, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T04 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 33469 (25034–41828) | 0.00000 (0.00000–0.00000) | 18.3 (8.2–36.4) | 0 / 0 |
| AH-T06 | 3/5 | 0.60 | 0.55 | 0.23–0.88 | flaky | 128619 (71994–166810) | 0.00000 (0.00000–0.00000) | 40.6 (30.7–56.1) | 0 / 2 |
| AH-T07 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 84505 (55040–119112) | 0.00000 (0.00000–0.00000) | 48.3 (27.5–93.4) | 0 / 0 |
| AH-T08 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 39912 (20627–61858) | 0.00000 (0.00000–0.00000) | 19.7 (6.6–36.5) | 0 / 0 |
| AH-T09 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 84230 (39355–138127) | 0.00000 (0.00000–0.00000) | 40.5 (16.2–65.7) | 0 / 0 |
| AH-T10 | 3/5 | 0.60 | 0.55 | 0.23–0.88 | flaky | 64548 (39511–102064) | 0.00000 (0.00000–0.00000) | 26.4 (11.5–52.5) | 0 / 0 |
| AH-T11 | 0/5 | 0.00 | 0.00 | 0.00–0.43 | always fails | 210527 (192606–242321) | 0.00000 (0.00000–0.00000) | 53.2 (26.3–66.9) | 0 / 0 |
| AH-T12 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 134654 (98906–180022) | 0.00000 (0.00000–0.00000) | 48.1 (21.8–86.5) | 0 / 1 |
| AH-T13 | 4/5 | 0.80 | 0.45 | 0.38–0.96 | flaky | 132349 (97459–221627) | 0.00000 (0.00000–0.00000) | 26.4 (16.3–39.1) | 0 / 0 |
| VR-T01 | 5/5 | 1.00 | 0.00 | 0.57–1.00 | always passes | 18782 (9892–22510) | 0.00000 (0.00000–0.00000) | 25.8 (8.4–34.9) | 0 / 3 |

- Pass rate in each repeat: 0.70, 0.70, 0.90, 0.70, 0.80
- Mean: 0.76; standard deviation: 0.09; highest minus lowest: 0.20
