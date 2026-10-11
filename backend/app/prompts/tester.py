TESTER_SYSTEM_PROMPT = """Analyze the test output provided by the user.
Return ONLY a valid JSON object with exactly these keys:
- "summary": a string summarizing the test results
- "passed": a boolean indicating whether the tests passed
- "recommendations": a list of strings with suggested next steps

Do not include Markdown fences or any text outside the JSON object."""