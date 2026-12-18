# Phase M — Source Code Excellence Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-m/source-excellence-20261212`
**Scope:** Windows compatibility fixes and source code quality review

---

## 1. Summary

This review identified and fixed POSIX-only API usage that caused test failures on Windows, and assessed overall source code quality across the ZARC runtime codebase.

**Key changes:**

- Fixed 6 instances of POSIX-only `os.O_DIRECTORY` and `os.O_NONBLOCK` flags across 4 source files
- Added graceful fallback for directory `fsync()` on Windows (where `os.open()` on directories raises `PermissionError`)
- Fixed SQLite connection leak in test cleanup that caused `PermissionError` on Windows

## 2. Windows Compatibility Fixes

### 2.1 POSIX-only `os.open()` flags

**Problem:** `os.O_DIRECTORY` is not defined on Windows. `os.O_NONBLOCK` has no effect on Windows regular files. Code using these flags raised `AttributeError` on Windows.

**Fix:** Replaced direct flag references with `getattr(os, 'FLAG', 0)` to gracefully degrade on platforms that lack the flag.

| File | Line | Flag | Fix |
|---|---|---|---|
| `src/engineering/services/calibration_store.py` | 54 | `O_NOFOLLOW \| O_NONBLOCK` | `getattr(os, 'O_NOFOLLOW', 0) \| getattr(os, 'O_NONBLOCK', 0)` |
| `src/engineering/services/calibration_store.py` | 86 | `O_DIRECTORY` | `getattr(os, 'O_DIRECTORY', 0)` |
| `src/engineering/platform/campaign_journal.py` | 56 | `O_DIRECTORY` | `getattr(os, 'O_DIRECTORY', 0)` |
| `src/engineering/services/persistent_block.py` | 142 | `O_NOFOLLOW \| O_NONBLOCK` | `getattr(os, 'O_NOFOLLOW', 0) \| getattr(os, 'O_NONBLOCK', 0)` |
| `src/engineering/services/persistent_block.py` | 195 | `O_DIRECTORY` | `getattr(os, 'O_DIRECTORY', 0)` |
| `src/engineering/simulation/diagnostic_events.py` | 223 | `O_DIRECTORY` | `getattr(os, 'O_DIRECTORY', 0)` (already guarded by `os.name != "posix"` check) |

### 2.2 Directory fsync on Windows

**Problem:** `os.open()` on a directory path raises `PermissionError` on Windows. The directory `fsync()` pattern used to ensure durability of file creation is POSIX-specific.

**Fix:** Wrapped directory open/fsync/close in `try/except (PermissionError, OSError)` to gracefully skip on Windows. Applied to 3 files:

- `src/engineering/services/calibration_store.py`
- `src/engineering/platform/campaign_journal.py`
- `src/engineering/services/persistent_block.py`

### 2.3 SQLite connection cleanup in tests

**Problem:** `with sqlite3.connect(path)` commits/rolls back the transaction but does NOT close the connection on Python. On Windows, the unclosed connection keeps the database file locked, causing `TemporaryDirectory.cleanup()` to fail with `PermissionError: [WinError 32]`.

**Fix:** Replaced `with sqlite3.connect()` pattern with explicit `db = sqlite3.connect(); try: ... finally: db.close()` in `tests/engineering_services/test_virtual_artifact_deployment.py`.

## 3. Source Code Quality Assessment

### 3.1 Strengths

- **Consistent module structure:** Each service module has clear allocation, bounded responsibilities, and explicit error handling
- **SPDX licensing:** All source files carry `SPDX-License-Identifier: MIT` headers
- **Defensive validation:** Input validation at module boundaries with specific error messages
- **Identity-based integrity:** SHA-256 digest verification for all retained artifacts
- **No arbitrary code execution:** Explicit comments where data is loaded but not executed
- **Platform guards:** Persistent block tests correctly skip on non-POSIX platforms

### 3.2 Observations

| Area | Observation | Recommendation |
|---|---|---|
| Error messages | Some error messages are generic ("invalid data identity") | Consider including the expected/actual values for debugging |
| Type hints | No type annotations in service modules | Add type hints incrementally for API boundaries |
| Documentation | Module docstrings focus on constraints, not usage | Add usage examples for public classes |
| Test coverage | 178 tests run, 14 skipped (POSIX-only) | Good coverage; consider adding Windows-specific test paths |

### 3.3 No Issues Found

- **Naming:** Consistent snake_case for functions/variables, PascalCase for classes
- **Modularity:** Clean separation between services, platform, local_exchange, and simulation
- **Error handling:** Proper use of try/finally for resource cleanup in production code
- **Security:** No hardcoded credentials, proper key custody patterns, no arbitrary code execution

## 4. Test Results

### Before fixes (Windows)

```
Ran 17 tests in 0.061s
FAILED (errors=1) — AttributeError: module 'os' has no attribute 'O_DIRECTORY'
```

### After fixes (Windows)

```
Ran 178 tests in ~87s
OK (skipped=14) — All POSIX-only tests correctly skipped
```

### Specific test modules verified

- `tests.engineering_services.test_calibration_store`: 5/5 pass
- `tests.engineering_services.test_virtual_artifact_deployment`: 5/5 pass
- `tests.engineering_services.test_persistent_block`: 10 skipped (POSIX), 4 pass

## 5. Remaining Work

| Item | Priority | Effort |
|---|---|---|
| Add type hints to service module APIs | Low | Medium |
| Windows-specific test paths for directory durability | Low | Low |
| Coverage aggregation across C runtime and Python | Medium | High |
| Mutation testing framework for Python tooling | Medium | High |
