import os
import sys

key = os.getenv("GEMINI_API_KEY", "").strip()

print("Python environment: OK")

if not key:
    print("GEMINI_API_KEY: MISSING")
    print("Add it in Settings > Secrets and variables > Actions.")
    sys.exit(1)

print("GEMINI_API_KEY: CONFIGURED (value hidden)")
print("Initial setup check: PASSED")
