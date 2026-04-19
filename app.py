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


def main():
    """Entry point."""
    parser = argparse.ArgumentParser(description="Browse Agent Engine Web UI")
    parser.add_argument("--port", type=int, default=8000, help="Port to run on (default: 8000)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host to bind to (default: 127.0.0.1)")
    parser.add_argument("--no-browser", action="store_true", help="Don't open browser automatically")
    args = parser.parse_args()
    
    url = f"http://{args.host}:{args.port}"
    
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
    uvicorn.run("web.app:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
