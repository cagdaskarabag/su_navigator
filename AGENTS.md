# Instructions for coding agents working on SUNavigator

Read this file first, every session. It applies to any agent, cloud or local. The current state of the work is in
[docs/LOCAL_AGENT_HANDOVER.md](docs/LOCAL_AGENT_HANDOVER.md); the developer handover is [docs/HANDOVER.md](docs/HANDOVER.md).

SUNavigator is an Apache-2.0 Splunk app (Splunk Enterprise 10.6.x) that catalogues detection use cases, assesses their
readiness against what discovery found in the instance, and deploys approved searches through a governed workflow. The app
code under `sunavigator/` imports only the Python standard library.

## Rules that do not bend

1. **Never tag a release and never create a GitHub release.** The maintainer does.
2. **Never commit, print, log or paste credentials, tokens or cookies.** Read them from the environment. Never commit
   `sun_discovery_diag.txt`, `.env*`, anything under `sunavigator/local/`, or a package in `dist/`.
3. **Never touch Splunk Security Essentials (SSE)** content, saved searches or configuration.
4. **Never weaken, skip or loosen a test to make it pass.** A failing assertion is a finding. Every bug fix comes with a
   test that fails without the fix. Do not skip a test because a dependency is missing; install the dependency.
5. **Push in this order.** Unit tests print `OK` and the Node tests print no `FAIL`, then push a branch named
   `cursor/<short-description>`. Read the GitHub Actions result for that commit (both Python versions, package and
   AppInspect must be green) before anything reaches `main`. `main` only moves by fast-forward, and only when the maintainer
   says so. A local pass is not a CI pass: CI was red for eight days without anyone looking.
6. **Do not create, comment on, label or close GitHub issues or pull requests** unless the maintainer asks.
7. **Report evidence, not impressions:** the command, the counts, the verbatim failing assertion. Anything not run on a live
   Splunk is written down as "not run on a live Splunk".
8. **No feature work unless the maintainer decides it.** The project is in stabilisation (Phase 0 of the roadmap). Decisions
   waiting for the maintainer are listed in the handover; do not take them yourself.
9. **The lab is the maintainer's Mac.** Never start Splunk on a cloud machine. Use the management port 8089, not Splunk Web.
   Do not rebuild the lab. Remove what you create on it (users, saved searches, indexes, fixture use cases) and say what is
   left. Do not stop Splunk.
10. **Plain language.** Short sentences, no hype, no emojis. Say what you could not check.

## Commands

Run the unit tests from `tests/` with a Python that has PyYAML (Splunk's own is the easiest:
`$SPLUNK_HOME/bin/splunk cmd python3 -m unittest discover -s unit -t .`). Node is needed for the JS tests.

```bash
cd tests && python3 -m unittest discover -s unit -t .          # expect the last line OK
cd tests && UCM_TEST_KV=element_match python3 -m unittest discover -s unit -t .   # expect OK (skipped=4)
for f in tests/js/test_*.js; do node $f; done                  # expect no FAIL line
python3 tools/build_guide.py                                   # after editing any in-app document
./tools/package.sh                                             # dist/sunavigator-<version>.tar.gz
splunk-appinspect inspect dist/*.tar.gz --mode precert                           # 0 errors, 0 failures
splunk-appinspect inspect dist/*.tar.gz --mode precert --included-tags cloud     # 0 errors, 0 failures
SPLUNK_HOME=/Applications/Splunk bash tools/dev_deploy.sh --restart              # deploy to the lab
# live suite (lab only): UCM_LIVE_SPLUNK=1 UCM_SPLUNK_URL=https://127.0.0.1:8089 UCM_SPLUNK_USER=... UCM_SPLUNK_PASSWORD=...
#   UCM_SPLUNK_VERIFY_TLS=0, then from tests/:  PYTHONPATH=.:live:../tools python3 -m unittest live.test_live_splunk
```

## When you change something

- A change to the app, an in-app document or a version needs the release housekeeping in `docs/HANDOVER.md` section 13:
  version strings, README test count (badge and tree comment), the latest decision record in `docs/DECISIONS.md`, the
  changelog and the operator guide entry, `python3 tools/build_guide.py`, then package and AppInspect.
- A document-only change outside the seven in-app documents needs no version bump; add or update its row in
  `docs/DOCUMENTATION_STATUS.md`.
- Decisions go into `docs/DECISIONS.md` as the next `D-nnn`. Open questions go into `docs/ISSUES_PENDING.md`.
