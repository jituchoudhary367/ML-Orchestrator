import sys
import traceback

sys.path.insert(0, ".")
try:
    from main import app
    print(f"FastAPI app loaded successfully: {app.title}")
    sys.exit(0)
except Exception as e:
    print(f"Failed to load FastAPI app: {e}")
    traceback.print_exc()
    sys.exit(1)
