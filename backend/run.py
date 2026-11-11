import argparse
import os
import sys
from pathlib import Path

# 将项目根目录加入 sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SAS-QA AI Backend Engine")
    parser.add_argument("pos_port", nargs="?", type=int, default=None, help="Service port (positional)")
    parser.add_argument("--port", "-p", type=int, default=None, help="Service port")
    parser.add_argument("--host", type=str, default=os.getenv("HOST", "0.0.0.0"), help="Service host")
    parser.add_argument("--reload", action="store_true", default=True, help="Enable auto-reload")
    args, _ = parser.parse_known_args()

    default_port = int(os.getenv("PORT", os.getenv("BACKEND_PORT", "8000")))
    port = args.port or args.pos_port or default_port
    host = args.host

    print("==================================================")
    print(">> Starting SAS-QA AI Backend Engine...")
    print(f">> API Swagger Docs: http://localhost:{port}/api/v1/docs")
    print(f">> API Redoc Docs:   http://localhost:{port}/api/v1/redoc")
    print(f">> Service Port:     {port}")
    print("==================================================")
    uvicorn.run(
        "backend.app.main:app",
        host=host,
        port=port,
        reload=args.reload
    )

