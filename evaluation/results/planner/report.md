# Evaluation results: core

- Suite: `b08aa1b44125`
- Sandbox: docker
- Runs per task: 2
- Agent settings: `{"agent_files": "49d129c1d062d79954f88bbd65b96bd24a0744e712742a6b4de47f6541d8d0c8", "architecture": "planner, then implementer", "edit_approval": "automatic", "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "max_cost": 0.25, "max_steps": 12, "model": "gemini-3.1-flash-lite", "planner_files": "01a7f76fac376b71a991da22da097149a0823537266cb665e5e445b1e3293b23", "price_in": 0.0, "price_out": 0.0, "test_timeout": 60}`

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | Errors (now / retried) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AH-T04 | 2/2 | 1.00 | 0.00 | 0.34–1.00 | always passes | 71461 (65173–77749) | 0.00000 (0.00000–0.00000) | 41.7 (23.8–59.6) | 0 / 0 |
| AH-T06 | 1/2 | 0.50 | 0.71 | 0.09–0.91 | flaky | 103014 (88806–117222) | 0.00000 (0.00000–0.00000) | 141.7 (88.7–194.7) | 0 / 1 |
| AH-T07 | 2/2 | 1.00 | 0.00 | 0.34–1.00 | always passes | 82034 (56098–107969) | 0.00000 (0.00000–0.00000) | 78.8 (49.3–108.2) | 0 / 0 |
| AH-T08 | 1/2 | 0.50 | 0.71 | 0.09–0.91 | flaky | 103191 (80567–125815) | 0.00000 (0.00000–0.00000) | 71.1 (22.2–119.9) | 0 / 1 |
| AH-T09 | 2/2 | 1.00 | 0.00 | 0.34–1.00 | always passes | 89082 (57952–120212) | 0.00000 (0.00000–0.00000) | 33.8 (15.0–52.7) | 0 / 0 |
| AH-T10 | 0/2 | 0.00 | 0.00 | 0.00–0.66 | always fails | 121368 (115356–127379) | 0.00000 (0.00000–0.00000) | 48.4 (43.2–53.6) | 0 / 0 |
| AH-T11 | 0/2 | 0.00 | 0.00 | 0.00–0.66 | always fails | 181381 (175243–187519) | 0.00000 (0.00000–0.00000) | 46.7 (36.3–57.1) | 0 / 0 |
| AH-T12 | 2/2 | 1.00 | 0.00 | 0.34–1.00 | always passes | 125632 (122683–128582) | 0.00000 (0.00000–0.00000) | 93.5 (39.8–147.1) | 0 / 0 |
| AH-T13 | 2/2 | 1.00 | 0.00 | 0.34–1.00 | always passes | 144082 (120580–167584) | 0.00000 (0.00000–0.00000) | 175.0 (22.2–327.8) | 0 / 0 |
| VR-T01 | 2/2 | 1.00 | 0.00 | 0.34–1.00 | always passes | 38306 (35092–41520) | 0.00000 (0.00000–0.00000) | 106.7 (52.4–160.9) | 0 / 1 |

- Pass rate in each repeat: 0.60, 0.80
- Mean: 0.70; standard deviation: 0.14; highest minus lowest: 0.20
