
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SECURITY_TESTS = [
    "test_auth_security.py",
    "test_rbac_security.py",
    "test_session_security.py",
    "test_admin_authorization.py",
    "test_upload_security.py",
    "test_approval_security.py",
    "test_chat_privacy_security.py",
]


def run_security_suite():
    print("=" * 65)
    print(" UNIVERSITY COMPANION - FINAL SECURITY VALIDATION")
    print("=" * 65)

    results = []

    for index, test_file in enumerate(SECURITY_TESTS, start=1):
        test_path = PROJECT_ROOT / "tests" / test_file

        print(f"\n[{index}/{len(SECURITY_TESTS)}] Running: {test_file}")
        print("-" * 65)

        if not test_path.exists():
            print("ERROR: Test file not found.")
            results.append((test_file, "NOT FOUND"))
            continue

        result = subprocess.run(
            [sys.executable, str(test_path)],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            errors="replace"
        )

        if result.stdout:
            print(result.stdout)

        if result.stderr:
            print("STDERR:")
            print(result.stderr)

        if result.returncode == 0:
            print(f"RESULT: PASSED - {test_file}")
            results.append((test_file, "PASSED"))
        else:
            print(f"RESULT: FAILED - {test_file}")
            results.append((test_file, "FAILED"))

    print("\n" + "=" * 65)
    print(" FINAL SECURITY VALIDATION SUMMARY")
    print("=" * 65)

    passed = sum(status == "PASSED" for _, status in results)
    failed = sum(status != "PASSED" for _, status in results)

    for test_file, status in results:
        print(f"{test_file:<38} {status}")

    print("-" * 65)
    print(f"Total test suites : {len(results)}")
    print(f"Passed            : {passed}")
    print(f"Failed            : {failed}")

    if failed == 0:
        print("\nALL SECURITY TEST SUITES PASSED!")
    else:
        print("\nSECURITY VALIDATION FAILED.")
        print("Please review the failed test suites.")

    print("=" * 65)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run_security_suite())
