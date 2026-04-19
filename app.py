"""Browse Agent Engine - Web UI Entry Point

Launch the beautiful web-based UI for managing browser-use agents with Gemini LLM.

Usage:
    python app.py              # Start web server on http://localhost:8000
    python app.py --port 8080  # Start on custom port
"""

import argparse
import os
import sys
import webbrowser
from pathlib import Path

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import uvicorn


import socket

def find_free_port(start_port=8000, max_port=9000):
    """Find a free port starting from start_port."""
    for port in range(start_port, max_port):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start_port


def main():
    """Entry point."""
    parser = argparse.ArgumentParser(description="Browse Agent Engine Web UI")
    parser.add_argument("--port", type=int, default=None, help="Port to run on (default: auto-find free port starting at 8000)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host to bind to (default: 127.0.0.1)")
    parser.add_argument("--no-browser", action="store_true", help="Don't open browser automatically")
    args = parser.parse_args()
    
    # Find free port if not specified
    port = args.port if args.port else find_free_port(8000)
    url = f"http://{args.host}:{port}"
    
    print(f"""
╔═══════════════════════════════════════════════════════════╗
║        Browse Agent Engine - browser-use + Gemini         ║
╠═══════════════════════════════════════════════════════════╣
║  🌐 Web UI: {url:<45} ║
║                                                           ║
║  Press Ctrl+C to stop                                     ║
╚═══════════════════════════════════════════════════════════╝
""")
    
    # Open browser after a short delay
    if not args.no_browser:
        def open_browser():
            import time
            time.sleep(1.5)
            webbrowser.open(url)
        
        import threading
        threading.Thread(target=open_browser, daemon=True).start()
    
    # Run the server
    try:
        uvicorn.run("web.app:app", host=args.host, port=port, reload=False)
    except Exception as e:
        if "address" in str(e).lower() or "port" in str(e).lower():
            print(f"\n⚠️  Port {port} is already in use. Trying another port...")
            port = find_free_port(port + 1)
            print(f"🔄 Retrying on port {port}...")
            uvicorn.run("web.app:app", host=args.host, port=port, reload=False)
        else:
            raise


if __name__ == "__main__":
    main()
