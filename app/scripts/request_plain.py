from __future__ import annotations

from pathlib import Path

import requests


def main() -> None:
    base_url = "http://127.0.0.1:8000"
    script_dir = Path(__file__).resolve().parent
    app_root = script_dir.parent
    pdf_path = app_root / "GeM-Bidding-8513038 (2).pdf"

    if not pdf_path.exists():
        raise FileNotFoundError(f"Tender PDF not found at {pdf_path}")

    with pdf_path.open("rb") as file_obj:
        response = requests.post(
            f"{base_url}/parse-tender?format=plain",
            files={"file": (pdf_path.name, file_obj, "application/pdf")},
        )

    print("Status:", response.status_code)
    print(response.text)


if __name__ == "__main__":
    main()


