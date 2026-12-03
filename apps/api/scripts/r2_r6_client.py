import argparse
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
import httpx


def _default_window() -> tuple[str, str]:
    start = (datetime.now(timezone.utc) + timedelta(days=20)).replace(
        hour=9, minute=0, second=0, microsecond=0
    )
    end = start + timedelta(hours=2)
    return start.isoformat(), end.isoformat()


def run_demo(base_url: str, r2_key: str, r6_key: str) -> int:
    start_iso, end_iso = _default_window()
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        avail_res = client.post(
            "/api/v1/interop/availability",
            headers={"X-Service-Key": r2_key},
            json={
                "start_time": start_iso,
                "end_time": end_iso,
                "min_capacity": 40,
                "equipment": ["vp", "pmr"],
            },
        )
        print(f"[R2 AP-01] Availability HTTP {avail_res.status_code}")
        if avail_res.status_code != 200:
            print(avail_res.text)
            return 1
        avail_data = avail_res.json()
        free_rooms = [
            r for r in avail_data["rooms"] if r["availability"] == "libre"
        ]
        print(
            f"[R2 AP-01] Matching rooms={len(avail_data['rooms'])}, free={len(free_rooms)}"
        )
        if not free_rooms:
            return 1

        target_r2 = free_rooms[0]
        idem_r2 = f"CLI-R2-{uuid.uuid4().hex[:8]}"
        book_r2 = client.post(
            "/api/v1/interop/reservations",
            headers={"X-Service-Key": r2_key, "Idempotency-Key": idem_r2},
            json={
                "room_id": target_r2["room_id"],
                "start_time": start_iso,
                "end_time": end_iso,
                "motif": "Cours magistral R2 EDT",
                "usage_type": "cours_regulier",
                "headcount": 40,
                "required_equipment": {"vp": True, "pmr": True},
            },
        )
        print(
            f"[R2 AP-02] Room={target_r2['room_code']} HTTP={book_r2.status_code}"
        )

        if len(free_rooms) > 1:
            target_r6 = free_rooms[1]
            idem_r6 = f"CLI-R6-{uuid.uuid4().hex[:8]}"
            book_r6 = client.post(
                "/api/v1/interop/reservations",
                headers={"X-Service-Key": r6_key, "Idempotency-Key": idem_r6},
                json={
                    "room_id": target_r6["room_id"],
                    "start_time": start_iso,
                    "end_time": end_iso,
                    "motif": "Colloque scientifique R6",
                    "usage_type": "evenement",
                    "headcount": 40,
                    "required_equipment": {"vp": True, "pmr": True},
                },
            )
            print(
                f"[R6 AP-02] Room={target_r6['room_code']} HTTP={book_r6.status_code}"
            )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="UBMA R13 Interoperability CLI Client (R2 EDT & R6 Events)"
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("R13_API_URL", "http://127.0.0.1:8000"),
    )
    parser.add_argument(
        "--r2-key",
        default=os.getenv("R2_SERVICE_KEY", "r2-edt-ubma-service-key-dev"),
    )
    parser.add_argument(
        "--r6-key",
        default=os.getenv("R6_SERVICE_KEY", "r6-manif-ubma-service-key-dev"),
    )
    args = parser.parse_args()
    return run_demo(args.base_url, args.r2_key, args.r6_key)


if __name__ == "__main__":
    sys.exit(main())
