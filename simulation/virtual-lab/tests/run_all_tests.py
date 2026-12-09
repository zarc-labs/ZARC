#!/usr/bin/env python3
"""Test runner for P01 Virtual Hardware Lab."""
# SPDX-License-Identifier: MIT
import sys
import subprocess
from pathlib import Path


def run_test(test_file: Path) -> bool:
    """Run a single test file and return success status."""
    print(f"\n{'='*60}")
    print(f"Running: {test_file.name}")
    print('='*60)
    
    result = subprocess.run(
        [sys.executable, str(test_file)],
        capture_output=True,
        text=True
    )
    
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    
    if result.returncode != 0:
        print(f"FAILED: {test_file.name}")
        return False
    
    return True


def main():
    """Run all VHL tests."""
    print("="*60)
    print("P01 Virtual Hardware Lab - Test Suite")
    print("="*60)
    
    tests_dir = Path(__file__).parent
    test_files = sorted(tests_dir.glob('test_*.py'))
    
    if not test_files:
        print("No test files found!")
        return 1
    
    print(f"\nFound {len(test_files)} test files:")
    for test_file in test_files:
        print(f"  - {test_file.name}")
    
    results = {}
    for test_file in test_files:
        results[test_file.name] = run_test(test_file)
    
    # Summary
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)
    
    passed = sum(1 for v in results.values() if v)
    failed = sum(1 for v in results.values() if not v)
    total = len(results)
    
    for test_name, success in results.items():
        status = "PASS" if success else "FAIL"
        print(f"  [{status}] {test_name}")
    
    print(f"\nTotal: {passed}/{total} passed, {failed} failed")
    
    if failed > 0:
        print("\nSome tests failed!")
        return 1
    
    print("\nAll tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
