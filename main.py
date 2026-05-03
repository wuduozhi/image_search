"""
Legacy entrypoint. Run the API from the backend package:

  cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

if __name__ == "__main__":
    print("See README.md — use backend/ FastAPI app (uvicorn app.main:app).")
