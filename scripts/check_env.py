"""Sanity check for the AdOps Agent development environment.

Verifies: Python version, .env loading, Groq API access, Qdrant connectivity.
Never prints secret values.
"""
import os
import sys

from dotenv import load_dotenv

GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"


def report(name: str, ok: bool, detail: str = "") -> bool:
    status = f"{GREEN}OK  {RESET}" if ok else f"{RED}FAIL{RESET}"
    print(f"[{status}] {name}" + (f" - {detail}" if detail else ""))
    return ok


def check_python() -> bool:
    v = sys.version_info
    return report("Python version", (v.major, v.minor) == (3, 11), f"{v.major}.{v.minor}.{v.micro}")


def check_env() -> bool:
    load_dotenv()
    key = os.getenv("GROQ_API_KEY", "")
    ok = bool(key) and key != "your_groq_api_key_here"
    return report("GROQ_API_KEY set in .env", ok, "found" if ok else "missing or still the placeholder")


def check_groq() -> bool:
    try:
        from groq import Groq

        client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        model_ids = sorted(m.id for m in client.models.list().data)
        report("Groq API reachable", True, f"{len(model_ids)} models available")
        print("\nAvailable Groq models:")
        for mid in model_ids:
            print(f"  - {mid}")
        print()
        return True
    except Exception as exc:  # broad on purpose: this is a diagnostic script
        return report("Groq API reachable", False, f"{type(exc).__name__}: {exc}")


def check_qdrant() -> bool:
    try:
        from qdrant_client import QdrantClient

        url = os.getenv("QDRANT_URL", "http://localhost:6333")
        api_key = os.getenv("QDRANT_API_KEY") or None
        client = QdrantClient(url=url, api_key=api_key, timeout=5)
        collections = client.get_collections().collections
        return report("Qdrant reachable", True, f"{url}, {len(collections)} collections")
    except Exception as exc:
        return report("Qdrant reachable", False, f"{type(exc).__name__}: {exc}")


def main() -> int:
    results = [check_python(), check_env()]
    # Only call Groq if the key exists; otherwise the failure is just noise.
    results.append(check_groq() if results[-1] else report("Groq API reachable", False, "skipped (no key)"))
    results.append(check_qdrant())
    print("\nAll checks passed." if all(results) else "\nSome checks failed. Fix them before continuing.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())