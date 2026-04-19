"""Gemini LLM configuration for browser-use."""

import os
from typing import Optional

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Optional imports
# Try browser-use's native ChatGoogle first (preferred)
try:
    from browser_use import ChatGoogle as BrowserUseChatGoogle
    BROWSER_USE_CHATGOOGLE = True
except ImportError:
    BROWSER_USE_CHATGOOGLE = False
    BrowserUseChatGoogle = None

# Fallback to LangChain
try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    ChatGoogleGenerativeAI = None

try:
    from browser_use import Agent
    BROWSER_USE_AVAILABLE = True
except ImportError:
    BROWSER_USE_AVAILABLE = False
    Agent = None


class GeminiConfig:
    """Configuration for Gemini models."""
    
    # Gemini 3.x family models
    PRO_PREVIEW = "gemini-3.1-pro-preview"
    FLASH_PREVIEW = "gemini-3-flash-preview"
    FLASH_LITE_PREVIEW = "gemini-3.1-flash-lite-preview"
    
    # Aliases for convenience
    PRO = PRO_PREVIEW
    FLASH = FLASH_PREVIEW
    FLASH_LITE = FLASH_LITE_PREVIEW
    
    DEFAULT_MODEL = os.getenv("GEMINI_MODEL", FLASH_PREVIEW)
    DEFAULT_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.7"))
    DEFAULT_MAX_TOKENS = int(os.getenv("GEMINI_MAX_TOKENS", "8192"))
    
    @classmethod
    def get_api_key(cls) -> str:
        """Get Gemini API key from environment."""
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError(
                "GOOGLE_API_KEY not set. Please set it in .env file or environment.\n"
                "Get your API key at: https://makersuite.google.com/app/apikey"
            )
        return api_key
    
    @classmethod
    def create_llm(
        cls,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        use_browser_native: bool = True
    ):
        """Create a Gemini LLM instance.
        
        Args:
            use_browser_native: If True (default), uses browser-use's native ChatGoogle
                               which is what browser-use Agent expects.
        """
        api_key = cls.get_api_key()
        
        # Prefer browser-use's native ChatGoogle for browser-use Agent compatibility
        if use_browser_native and BROWSER_USE_CHATGOOGLE:
            return BrowserUseChatGoogle(
                model=model or cls.DEFAULT_MODEL,
                temperature=temperature or cls.DEFAULT_TEMPERATURE,
                api_key=api_key
            )
        
        # Fallback to LangChain
        if not LANGCHAIN_AVAILABLE:
            raise ImportError(
                "langchain-google-genai is not installed. "
                "Install with: pip install langchain-google-genai>=2.0.0"
            )
        
        return ChatGoogleGenerativeAI(
            model=model or cls.DEFAULT_MODEL,
            temperature=temperature or cls.DEFAULT_TEMPERATURE,
            max_tokens=max_tokens or cls.DEFAULT_MAX_TOKENS,
            google_api_key=api_key,
            convert_system_message_to_human=True
        )


def get_llm(
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    use_browser_native: bool = True
):
    """Get configured Gemini LLM for browser-use.
    
    By default returns browser-use's native ChatGoogle which is what
    browser-use Agent expects. Set use_browser_native=False for LangChain.
    """
    return GeminiConfig.create_llm(model, temperature, max_tokens, use_browser_native)


async def create_browser_agent(
    task: str,
    llm = None,
    headless: bool = True,
    slow_mo: int = 0
):
    """Create a browser-use Agent with Gemini LLM."""
    if not BROWSER_USE_AVAILABLE:
        raise ImportError(
            "browser-use is not installed. "
            "Install with: pip install browser-use>=0.1.40"
        )
    
    from browser_use import Browser
    
    # Handle different browser-use API versions
    # Try BrowserProfile first (newer API)
    try:
        from browser_use.browser.profile import BrowserProfile
        profile = BrowserProfile(headless=headless, keep_alive=True)
        browser = Browser(browser_profile=profile)
    except ImportError:
        # Fall back to BrowserConfig (older API)
        try:
            from browser_use import BrowserConfig
            browser_config = BrowserConfig(
                headless=headless,
                slow_mo=slow_mo
            )
            browser = Browser(config=browser_config)
        except ImportError:
            # Try direct Browser creation
            try:
                browser = Browser(headless=headless, slow_mo=slow_mo)
            except TypeError:
                browser = Browser()
    
    agent = Agent(
        task=task,
        llm=llm or get_llm(),
        browser=browser
    )
    
    return agent
