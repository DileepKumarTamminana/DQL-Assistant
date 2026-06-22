"""
run.py — Development startup helper.
Loads .env and starts Flask with init_db().
Usage: python run.py
"""
import os
from dotenv import load_dotenv

load_dotenv()

from app import app, init_db

if __name__ == "__main__":
    init_db()
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_ENV") == "development",
    )
