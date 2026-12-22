"""Data steps that run on every start of the API: python -m app.startup_data

One light process for both, because each extra Python start costs seconds on a 0.1-CPU instance.
"""

from app.db.session import SessionLocal
from app.discovery.snapshot import load_if_changed
from app.seed_demo_data import main as seed_demo


def main():
    with SessionLocal() as db:
        written = load_if_changed(db)
    print(f"Discovery catalog: {written} rows written" if written else "Discovery catalog: current")
    seed_demo()


if __name__ == "__main__":
    main()
