#!/usr/bin/env python3
"""Launch the web demo from the project root."""

from app.main import app
import os

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
