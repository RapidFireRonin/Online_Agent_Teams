# Browse Agent Engine

A multi-agent browser automation system powered by **browser-use** + **Gemini LLM**. Create AI agents that understand natural language and control browsers autonomously.

## Features

- **Natural Language Control**: Tell agents what to do in plain English
- **Multi-Agent**: Run multiple browser agents simultaneously
- **Gemini LLM**: Powered by Google's Gemini 1.5 Flash/Pro models
- **Profile System**: Pre-configured profiles for research, shopping, testing
- **Task Queue**: Async task management with priority support
- **Interactive CLI**: Command-line interface for agent management

## Quick Start

### 1. Setup with UV (Recommended)

```bash
cd browse-agent-engine

# Install UV if not already installed
pip install uv

# Create virtual environment and install dependencies
uv venv
uv pip install -e .

# Copy environment config
cp .env.example .env

# Edit .env and add your Gemini API key
# Get yours at: https://makersuite.google.com/app/apikey
```

### 2. Run Web UI (Recommended)

```bash
# Launch the beautiful web UI - opens automatically in browser
python app.py

# Or run on custom port
python app.py --port 8080
```

### 3. Or use CLI

```bash
# Interactive mode
python main.py interactive

# Or use CLI commands
python main.py profiles
python main.py create researcher --name my_bot
python main.py run <agent_id> "Go to google.com and search for Python tutorials"
```

## Commands

### CLI Usage

```bash
# List available profiles
python main.py profiles

# Create an agent with a profile
python main.py create researcher --name "MyResearcher"

# Run a natural language task
python main.py run a1f2b3c4 "Navigate to example.com and extract the page title"

# Run with visible browser
python main.py create shopper --name "MyShopper" --visible

# Use specific Gemini model
python main.py create researcher --llm-model gemini-1.5-pro-latest

# Interactive mode
python main.py interactive
```

### Interactive Mode Commands

```
> create <profile> [name] [--visible]   # Create new agent
> run <agent_id> <task_description>     # Run natural language task
> agents                                # List all agents
> tasks                                 # Show task queue
> quit                                  # Exit

Example:
> create researcher my_bot
> run a1f2b3c4 "Search for latest AI news on techcrunch.com"
```

## Architecture

```
browse-agent-engine/
├── core/
│   ├── agent_manager.py      # Manages browser-use agents with Gemini
│   ├── profile_manager.py    # CRUD for agent profiles
│   ├── task_queue.py         # Async task execution
│   └── browser_pool.py       # Browser instance pooling
├── llm/
│   ├── gemini_config.py      # Gemini LLM configuration
│   └── __init__.py
├── models/
│   ├── profile.py            # Profile data models
│   └── database.py           # SQLite persistence
├── ui/
│   ├── main_dashboard.py     # System monitoring UI
│   ├── profile_editor.py     # Profile management
│   └── agent_card.py         # Agent status widgets
└── profiles/                 # Pre-configured profiles
    ├── default.json
    ├── researcher.json       # Data extraction
    ├── shopper.json          # E-commerce
    └── tester.json           # QA automation
```

## Profiles

- **default** - General purpose browsing with balanced settings
- **researcher** - Data extraction with headless browser, optimized for scraping
- **shopper** - E-commerce with visible browser for interactive sites
- **tester** - QA automation with debug logging and fast execution

## Environment Variables

```env
# Required
GOOGLE_API_KEY=your_gemini_api_key_here

# Optional - LLM Configuration
GEMINI_MODEL=gemini-3-flash-preview  # or gemini-3.1-pro-preview
GEMINI_TEMPERATURE=0.7
GEMINI_MAX_TOKENS=8192

# Optional - Browser
HEADLESS=true
SLOW_MO=0

# Optional - Engine
MAX_BROWSERS=3
MAX_CONCURRENT_TASKS=2
LOG_LEVEL=INFO
```

## Human-in-the-Loop (HITL)

The engine supports human intervention for critical actions:

- **2FA/Verification Codes** - Desktop popup for authentication
- **CAPTCHA Solving** - Browser integration for manual solving
- **Confirmations** - Yes/No prompts before sensitive actions
- **Input Requests** - Text input for user data
- **Selection** - Choose from multiple options

### Default: Desktop Popup

Beautiful HTML/CSS-styled desktop notifications appear automatically when agents need input.

### Future Integrations (Modular)

The HITL system is designed to support multiple providers:

```python
from hitl import HITLFactory, HITLRequest, HITLType

# Desktop popup (default)
provider = HITLFactory.create('desktop_popup')

# Future integrations:
# provider = HITLFactory.create('telegram')
# provider = HITLFactory.create('slack')
# provider = HITLFactory.create('email')
```

### Usage in Tasks

```python
from hitl import HITLRequest, HITLType

request = HITLRequest(
    type=HITLType.CODE_2FA,
    title="2FA Required",
    message="Enter the verification code sent to your phone",
    agent_id=agent.id,
    agent_name=agent.name,
    timeout_seconds=300
)

provider = HITLFactory.create_default()
response = await provider.send_request(request)

if response.approved:
    code = response.response_data
    # Use the 2FA code...
```

## Programmatic Usage

```python
import asyncio
from main import BrowseEngine

async def main():
    # Initialize engine
    engine = BrowseEngine()
    await engine.start()
    
    # Create an agent with Gemini LLM
    agent = await engine.create_agent(
        profile_id="researcher",
        name="MyResearchBot",
        headless=True
    )
    
    # Run natural language task
    result = await engine.run_agent_task(
        agent.id,
        "Go to news.ycombinator.com and get the top 5 story titles"
    )
    
    print(result)
    
    await engine.stop()

asyncio.run(main())
```

## Gemini Models

The engine supports all Gemini 3.x family models:

- `gemini-3-flash-preview` (default) - Fast, cost-effective
- `gemini-3.1-flash-lite-preview` - Ultra-fast, smallest
- `gemini-3.1-pro-preview` - Most capable, best for complex tasks

## Dependencies

- [browser-use](https://github.com/browser-use/browser-use) - Browser automation with LLMs
- [google-generativeai](https://github.com/google/generative-ai-python) - Gemini API
- [langchain-google-genai](https://python.langchain.com/docs/integrations/chat/google_generative_ai/) - LangChain integration
- [playwright](https://playwright.dev/python/) - Browser control

## License

MIT
