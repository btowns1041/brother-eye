# tests

**Job:** prove the system works, and catch it when a change breaks something.

**Belongs here:** pytest files named `test_*.py`, named after what they test.

**Does not belong here:** tests that need the internet or leave data behind in
the development database.

**Key rule:** use fixed random seeds, so a failure can be repeated.

**By phase**
- Phase 1: detection rules, role checks, audit log entries
- Phase 2: 30 to 50 agent scenarios and a prompt injection attempt
- Phase 4: run in CI, failing if recall drops below a threshold
