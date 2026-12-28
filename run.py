import uvicorn
import os
import sys

# Ensure project root directory is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

if __name__ == "__main__":
    print("Starting DiaCare Health Backend with Machine Learning & Decision Support...")
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
