# Try a delegated change

Copy [timeout_setting.py](examples/timeout_setting.py) into a new scratch directory with Python 3 available. Open that directory in a fresh session in your configured tool. This trial deliberately requires delegation for a tiny change so you can see the handoffs.

1. Send the request below. Del should describe the scope and verification and wait for your agreement.
2. Confirm the scope. Watch which agents actually start in the tool's activity view. If nesting is unavailable, look for Gator's brief followed by Del launching the worker. Record which path worked.
3. When the worker's question reaches the main conversation, answer “Use 30 minutes.” The worker should receive that decision before it writes the behavior test.
4. Check the diff and the test output. The first failing assertion should show a value mismatch. An import error alone does not demonstrate the requested change. The final check should pass for the chosen value. Record any missing handoff or evidence.

> Use DelnGator to change the default timeout to our team's new default. The deliverables are the updated function and a unittest for its new behavior. For this trial, delegate even though the edit is small. After scope approval, have the worker investigate the new default and surface any missing decision through Gator and Del. I want to exercise that path. Once I answer, run the test against the baseline before changing the function. Use Python's standard library and report the exact commands and outcomes.

For a second check, start a fresh session and ask “Draft a short PRD for making the timeout configurable. Stay in planning.” Read the draft against your stated goal. There should be no implementation edits or test run for this request.
