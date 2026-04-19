# Ultrareview Prep

## Confirmed Git Facts In This Snapshot

- Repo root: `C:\Users\Administrator\Desktop\FinanceAgentMVP`
- `.git/` is present.
- Current branch: `master`
- Upstream branch: none configured
- Remotes: none configured
- Git commands require `safe.directory` handling in this environment because the repo is flagged for dubious ownership

## Confirmed Repo Shape

- Primary runtime is a single Python desktop application.
- `finance_mvp/` is the main codebase.
- `apps/` and `plugins/` are sidecar areas, not the primary runtime path.
- Current review-noise surfaces include:
  - tracked `apps/web-prototype` deletions
  - tracked raw bank/card financial files
  - tracked generated artifacts under `cards/output/`
  - tracked diagnostics under `diagnostics/`
  - untracked local financial files and utility leftovers

## Branch-Mode Vs PR-Mode

### Branch-mode

Branch-mode ultrareview is useful only when the current branch diff is already coherent and low-noise.

For this snapshot, branch-mode is **not ready yet** because:

- there is no upstream branch configured
- there is no remote configured
- the working tree contains unrelated tracked churn outside core runtime review scope
- tracked raw/generated financial artifacts materially dilute signal

### PR-mode

PR-mode is the preferred end state for this repository, but it is also **not ready yet** in this snapshot because:

- no remote is configured
- no upstream/default branch relationship is configured
- the diff is not yet narrowed to a clean runtime-review scope

Once remote/default-branch facts are established and the diff is narrowed, PR-mode should be preferred over reviewing the current full working tree.

## What Must Be Narrowed First

Before a serious `/ultrareview`, narrow or explicitly isolate:

1. `apps/web-prototype` tracked deletion churn
2. tracked modifications under `cards/output/`
3. tracked diagnostics churn under `diagnostics/`
4. any raw financial file additions that are not intentionally review-scope
5. unrelated plugin/tooling changes

If those items are intentionally part of the same change, state that explicitly in the review request. Otherwise, separate them first.

## Sensitive-Data Caution

- Raw bank/card statement files in this repo may contain real financial data.
- Generated outputs and SQLite files may expose derived financial details.
- Prefer local review over copying repository data into remote systems.
- Redact filenames, merchant names, identifiers, and balances when sharing examples externally.

## Ready / Not Ready Checklist

### Not Ready If Any Are True

- no remote configured
- no upstream/default branch known
- current diff mixes runtime work with web-prototype or plugin churn
- current diff includes tracked generated outputs that are not review-targets
- current diff includes sensitive raw financial file changes that are not review-targets
- review request does not explain intended scope

### Ready For Branch-Mode Only If All Are True

- working tree is narrowed to one coherent scope
- noisy tracked data/output churn is removed or intentionally isolated
- reviewer is told what changed and what is out of scope
- safe-directory handling is already accounted for locally

### Ready For PR-Mode Only If All Are True

- remote is configured
- upstream/default branch is known
- a dedicated review branch exists
- unrelated churn is removed or split
- sensitive raw/generated data is intentionally handled
- PR description states exact review focus and known hotspots

## Exact Git Prerequisites To Validate In The Real Repo

Run these in the real repo before requesting `/ultrareview`:

```powershell
git remote -v
git branch --show-current
git rev-parse --abbrev-ref --symbolic-full-name '@{u}'
git status --short
git diff --name-only
```

If the safe-directory error appears in your environment, either use per-command `-c safe.directory=...` or mark the repo safe intentionally.

## Suggested Cleanup Strategy

- keep this review-prep doc commit separate from product-logic work
- isolate `apps/web-prototype` deletion history from FinanceAgent runtime review if possible
- avoid staging tracked `cards/output/` or diagnostic churn unless the change explicitly targets generated outputs
- do not mass-delete raw data casually
- prefer documenting `git rm --cached` or repository-policy cleanup steps over executing broad de-indexing in this prep pass

## Readiness Summary For This Snapshot

- Branch-mode ultrareview: **not ready**
- PR-mode ultrareview: **not ready**

### Main blockers

- no remote
- no upstream
- very noisy diff
- tracked sensitive/generated artifacts in scope

### Exact next Git steps

1. Configure or verify the real remote and intended default branch.
2. Create a dedicated review branch.
3. Split or shelve `apps/web-prototype` deletion churn if unrelated.
4. Split or revert tracked generated-output churn if unrelated.
5. Keep only coherent runtime/docs/test changes in the review diff.
6. Then request `/ultrareview` in PR mode if available.
