import getpass
import os
import shutil
from pathlib import Path
from datetime import datetime

from app.services.api_key_manager import (
    get_api_keys,
    set_api_key,
)

KEY_FILE = Path("app/data/api_keys.json")
MAX_KEYS = 20


def show_keys():
    keys = get_api_keys("groq")
    print(f"\nConfigured Groq keys: {len(keys)}/{MAX_KEYS}")
    for slot, key in keys:
        print(f"Slot {slot}: {key[:4]}...{key[-4:]}")
    return keys


def main():
    keys = show_keys()

    print("\n1. Add a new key")
    print("2. Replace an existing slot")
    print("3. Exit")

    choice = input("Choose option: ").strip()

    if choice == "3":
        return

    if choice not in ("1", "2"):
        print("Invalid option.")
        return

    if choice == "1":
        if len(keys) >= MAX_KEYS:
            print("Maximum key limit reached.")
            return

        used = {slot for slot, _ in keys}
        slot = next(i for i in range(1, MAX_KEYS + 1) if i not in used)

    else:
        if not keys:
            print("No existing keys found.")
            return

        try:
            slot = int(input("Slot number to replace: ").strip())
        except ValueError:
            print("Invalid slot.")
            return

        if slot not in {s for s, _ in keys}:
            print("That slot does not exist.")
            return

    new_key = getpass.getpass("Enter new Groq API key (hidden): ").strip()

    if not new_key.startswith("gsk_"):
        print("Invalid format: Groq keys should start with gsk_.")
        return

    if any(key == new_key for _, key in keys):
        print("This key is already configured.")
        return

    confirm = input(
        f"Confirm {'adding' if choice == '1' else 'replacing'} slot {slot}? (yes/no): "
    ).strip().lower()

    if confirm != "yes":
        print("Cancelled.")
        return

    if KEY_FILE.exists():
        backup = KEY_FILE.with_name(
            f"api_keys.backup.{datetime.now():%Y%m%d_%H%M%S}.json"
        )
        shutil.copy2(KEY_FILE, backup)
        try:
            os.chmod(backup, 0o600)
        except OSError:
            pass
        print(f"Backup created: {backup}")

    set_api_key("groq", new_key, slot)

    print("Key saved.")
    print(f"Slot {slot}: updated successfully.")

    # Verify without printing the actual key.
    updated = dict(get_api_keys("groq"))
    print("Verification:", "PASS" if updated.get(slot) == new_key else "FAILED")


if __name__ == "__main__":
    main()
