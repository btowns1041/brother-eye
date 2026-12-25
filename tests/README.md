# tests

**Job:** prove the system works, and catch it when a change breaks something.

**Belongs here:** pytest files named `test_*.py`, named after what they test.

**Does not belong here:** tests that need the internet or leave data behind in
the development database.

**Key rule:** use fixed random seeds, so a failure can be repeated.

**Run them:** `pytest -n 4`. Each process builds its own temporary tables, so
tests can run side by side. The AI agent's tests use a stand-in for the model.
