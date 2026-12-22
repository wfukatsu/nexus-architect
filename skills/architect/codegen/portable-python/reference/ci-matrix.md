# Native CI Matrix

The matrix is the support contract of @rules/delivery/python-portability.md §2 written as CI: one
job per operating system, at the lowest and the highest supported Python. Versions of actions,
images and Python are looked up per @rules/delivery/dependency-versions.md — the placeholders
below are not versions.

## GitHub Actions

```yaml
jobs:
  test:
    strategy:
      fail-fast: false                       # one platform's failure must not hide another's
      matrix:
        os: [ubuntu-latest, macos-latest, windows-latest]
        python: ["<lowest supported>", "<highest supported>"]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@<pinned>
      - uses: actions/setup-python@<pinned>
        with:
          python-version: ${{ matrix.python }}
      - run: python -m pip install -e ".[test]"     # a clean install is the packaging check
      - run: python -m pytest -ra                   # -ra lists every skip with its reason
```

`shell: bash` on a Windows job runs the step in Git Bash: use it for the project's own shell
scripts, not as the way the Python under test is started. An arm64 target needs its own runner
label; `macos-latest` is arm64, and Linux arm64 and Windows arm64 are separate labels to look up.

## GitLab CI

```yaml
.test:
  script:
    - python -m pip install -e ".[test]"
    - python -m pytest -ra

test:linux:
  extends: .test
  image: python:<version>

test:windows:
  extends: .test
  tags: [windows]            # a runner on Windows — a Linux image is not Windows

test:macos:
  extends: .test
  tags: [macos]
```

A Windows or macOS job needs a runner on that system (GitLab's hosted runners, or the project's
own). Where none exists, keep the job in the file as `when: manual` with a comment naming the gap,
and report the platform as `not-run`.

## What the matrix must not do

- `continue-on-error` / `allow_failure` on a required platform — a required failure would read as
  green.
- Drop a platform because it fails. Record it as failing, with the issue that tracks it.
- Run the Windows tests under WSL or in a container and report them as Windows.
