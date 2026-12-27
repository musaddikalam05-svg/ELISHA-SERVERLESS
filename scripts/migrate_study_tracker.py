"""Initialize and safely migrate both legacy ELISHA tracker databases."""
from app.handlers.study_tracker import init_db, DB_PATH, PROJECT_ROOT
from app.services.study_tracker_legacy_migration import migrate_legacy_neet_tracker

if __name__ == "__main__":
    init_db()  # imports data/study_tracker.sqlite3 once; source file is retained
    old_neet_db = PROJECT_ROOT / "elisha_neet_tracker" / "neet_tracker.sqlite3"
    result = migrate_legacy_neet_tracker(DB_PATH, old_neet_db)
    print("Study Tracker migration:", result)
    print("Source databases were not modified or deleted.")
