"""Desktop popup provider using tkinter for HTML/CSS-based dialogs."""

import asyncio
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from typing import Any, Dict
from .base import HITLProvider, HITLRequest, HITLResponse, HITLType
import webbrowser
import tempfile
import os


class DesktopPopupProvider(HITLProvider):
    """Desktop popup provider using HTML/CSS-based dialogs."""
    
    provider_type = "desktop_popup"
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self._response_event: asyncio.Event = None
        self._current_response: HITLResponse = None
        self._root = None
        self._lock = asyncio.Lock()
    
    async def initialize(self) -> bool:
        """Initialize the provider."""
        self._active = True
        return True
    
    async def shutdown(self):
        """Shutdown the provider."""
        self._active = False
        if self._root:
            self._root.quit()
    
    async def is_available(self) -> bool:
        """Check if provider is available."""
        return self._active
    
    async def send_request(self, request: HITLRequest) -> HITLResponse:
        """Show desktop popup and wait for response."""
        self._response_event = asyncio.Event()
        self._current_response = None
        
        # Run popup in separate thread
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, 
            self._show_popup_blocking, 
            request
        )
        
        # Wait for response with timeout
        try:
            await asyncio.wait_for(
                self._response_event.wait(),
                timeout=request.timeout_seconds
            )
        except asyncio.TimeoutError:
            return HITLResponse(
                request_id=request.request_id,
                approved=False,
                response_data=None,
                provider_type=self.provider_type
            )
        
        if self._current_response:
            self._current_response.provider_type = self.provider_type
        
        return self._current_response
    
    def _show_popup_blocking(self, request: HITLRequest):
        """Show popup in blocking mode (must run in separate thread)."""
        self._root = tk.Tk()
        self._root.title(f"Agent Request - {request.agent_name}")
        
        # Position in center of screen
        width = 600
        height = 450
        screen_width = self._root.winfo_screenwidth()
        screen_height = self._root.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self._root.geometry(f"{width}x{height}+{x}+{y}")
        self._root.resizable(False, False)
        
        # Always on top
        self._root.attributes('-topmost', True)
        self._root.lift()
        
        # Build HTML-styled content
        self._build_ui(request)
        
        # Focus
        self._root.focus_force()
        
        self._root.mainloop()
    
    def _build_ui(self, request: HITLRequest):
        """Build beautiful HTML/CSS-styled UI."""
        root = self._root
        
        # Colors
        bg_color = "#1e1e2e"
        card_bg = "#313244"
        accent_color = "#89b4fa"
        text_color = "#cdd6f4"
        subtext_color = "#a6adc8"
        success_color = "#a6e3a1"
        error_color = "#f38ba8"
        warning_color = "#fab387"
        
        root.configure(bg=bg_color)
        
        # Main container with padding
        main_frame = tk.Frame(root, bg=bg_color, padx=30, pady=25)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Header
        header_frame = tk.Frame(main_frame, bg=bg_color)
        header_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Agent icon/label
        icon_label = tk.Label(
            header_frame,
            text="🤖",
            font=("Segoe UI", 24),
            bg=bg_color,
            fg=accent_color
        )
        icon_label.pack(side=tk.LEFT, padx=(0, 15))
        
        # Title
        title_frame = tk.Frame(header_frame, bg=bg_color)
        title_frame.pack(side=tk.LEFT, fill=tk.Y)
        
        title_label = tk.Label(
            title_frame,
            text=request.title,
            font=("Segoe UI", 18, "bold"),
            bg=bg_color,
            fg=text_color
        )
        title_label.pack(anchor=tk.W)
        
        subtitle = tk.Label(
            title_frame,
            text=f"Agent: {request.agent_name} ({request.agent_id})",
            font=("Segoe UI", 10),
            bg=bg_color,
            fg=subtext_color
        )
        subtitle.pack(anchor=tk.W)
        
        # Request type badge
        type_colors = {
            HITLType.CODE_2FA: warning_color,
            HITLType.CAPTCHA: error_color,
            HITLType.CONFIRMATION: accent_color,
            HITLType.INPUT: accent_color,
            HITLType.SELECT: accent_color,
            HITLType.REVIEW: warning_color,
            HITLType.ERROR: error_color,
            HITLType.CUSTOM: accent_color
        }
        
        badge_color = type_colors.get(request.type, accent_color)
        badge = tk.Label(
            header_frame,
            text=request.type.value.upper(),
            font=("Segoe UI", 9, "bold"),
            bg=badge_color,
            fg=bg_color,
            padx=10,
            pady=3
        )
        badge.pack(side=tk.RIGHT)
        
        # Message card
        message_card = tk.Frame(main_frame, bg=card_bg, padx=20, pady=20)
        message_card.pack(fill=tk.X, pady=(0, 20))
        
        message_label = tk.Label(
            message_card,
            text=request.message,
            font=("Segoe UI", 12),
            bg=card_bg,
            fg=text_color,
            wraplength=500,
            justify=tk.LEFT
        )
        message_label.pack(anchor=tk.W)
        
        # Timeout indicator
        timeout_label = tk.Label(
            message_card,
            text=f"⏱️ Timeout: {request.timeout_seconds // 60} minutes",
            font=("Segoe UI", 9),
            bg=card_bg,
            fg=subtext_color
        )
        timeout_label.pack(anchor=tk.W, pady=(10, 0))
        
        # Response area
        self.response_data = None
        
        if request.type == HITLType.CONFIRMATION:
            self._build_confirmation_ui(main_frame, request, success_color, error_color, card_bg, text_color)
        elif request.type == HITLType.INPUT:
            self._build_input_ui(main_frame, request, accent_color, card_bg, text_color)
        elif request.type == HITLType.CODE_2FA:
            self._build_code_ui(main_frame, request, warning_color, card_bg, text_color)
        elif request.type == HITLType.SELECT:
            self._build_select_ui(main_frame, request, options=request.options, accent_color=accent_color, card_bg=card_bg, text_color=text_color)
        elif request.type == HITLType.CAPTCHA:
            self._build_captcha_ui(main_frame, request, error_color, card_bg, text_color)
        else:
            self._build_confirmation_ui(main_frame, request, success_color, error_color, card_bg, text_color)
        
        # Footer
        footer = tk.Frame(main_frame, bg=bg_color)
        footer.pack(fill=tk.X, side=tk.BOTTOM)
        
        # Request ID
        req_id_label = tk.Label(
            footer,
            text=f"Request ID: {request.request_id}",
            font=("Segoe UI", 8),
            bg=bg_color,
            fg=subtext_color
        )
        req_id_label.pack(side=tk.LEFT)
    
    def _build_confirmation_ui(self, parent, request, yes_color, no_color, card_bg, text_color):
        """Build yes/no confirmation UI."""
        btn_frame = tk.Frame(parent, bg=parent['bg'])
        btn_frame.pack(pady=20)
        
        tk.Button(
            btn_frame,
            text="✓ Yes, Proceed",
            font=("Segoe UI", 12, "bold"),
            bg=yes_color,
            fg="#1e1e2e",
            activebackground=yes_color,
            activeforeground="#1e1e2e",
            relief=tk.FLAT,
            padx=30,
            pady=12,
            cursor="hand2",
            command=lambda: self._submit_response(request.request_id, True)
        ).pack(side=tk.LEFT, padx=10)
        
        tk.Button(
            btn_frame,
            text="✗ No, Cancel",
            font=("Segoe UI", 12, "bold"),
            bg=no_color,
            fg="#1e1e2e",
            activebackground=no_color,
            activeforeground="#1e1e2e",
            relief=tk.FLAT,
            padx=30,
            pady=12,
            cursor="hand2",
            command=lambda: self._submit_response(request.request_id, False)
        ).pack(side=tk.LEFT, padx=10)
    
    def _build_input_ui(self, parent, request, accent_color, card_bg, text_color):
        """Build text input UI."""
        input_frame = tk.Frame(parent, bg=card_bg, padx=20, pady=15)
        input_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(
            input_frame,
            text="Your Response:",
            font=("Segoe UI", 11, "bold"),
            bg=card_bg,
            fg=text_color
        ).pack(anchor=tk.W, pady=(0, 10))
        
        self.input_var = tk.StringVar()
        entry = tk.Entry(
            input_frame,
            textvariable=self.input_var,
            font=("Segoe UI", 12),
            bg="#45475a",
            fg=text_color,
            insertbackground=text_color,
            relief=tk.FLAT,
            highlightthickness=2,
            highlightbackground=accent_color,
            highlightcolor=accent_color
        )
        entry.pack(fill=tk.X, pady=(0, 15))
        entry.focus()
        
        tk.Button(
            input_frame,
            text="Submit",
            font=("Segoe UI", 11, "bold"),
            bg=accent_color,
            fg="#1e1e2e",
            activebackground=accent_color,
            relief=tk.FLAT,
            padx=25,
            pady=8,
            cursor="hand2",
            command=lambda: self._submit_response(
                request.request_id, 
                True, 
                self.input_var.get()
            )
        ).pack(anchor=tk.E)
    
    def _build_code_ui(self, parent, request, warning_color, card_bg, text_color):
        """Build 2FA/code input UI."""
        input_frame = tk.Frame(parent, bg=card_bg, padx=20, pady=15)
        input_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(
            input_frame,
            text="🔐 Enter 2FA/Verification Code:",
            font=("Segoe UI", 11, "bold"),
            bg=card_bg,
            fg=warning_color
        ).pack(anchor=tk.W, pady=(0, 10))
        
        self.code_var = tk.StringVar()
        entry = tk.Entry(
            input_frame,
            textvariable=self.code_var,
            font=("Segoe UI", 16, "bold"),
            bg="#45475a",
            fg=text_color,
            insertbackground=text_color,
            relief=tk.FLAT,
            highlightthickness=2,
            highlightbackground=warning_color,
            highlightcolor=warning_color,
            justify=tk.CENTER
        )
        entry.pack(fill=tk.X, pady=(0, 15))
        entry.focus()
        
        btn_frame = tk.Frame(input_frame, bg=card_bg)
        btn_frame.pack(fill=tk.X)
        
        tk.Button(
            btn_frame,
            text="Cancel",
            font=("Segoe UI", 10),
            bg="#45475a",
            fg=text_color,
            activebackground="#585b70",
            relief=tk.FLAT,
            padx=20,
            pady=8,
            command=lambda: self._submit_response(request.request_id, False)
        ).pack(side=tk.LEFT)
        
        tk.Button(
            btn_frame,
            text="Submit Code",
            font=("Segoe UI", 11, "bold"),
            bg=warning_color,
            fg="#1e1e2e",
            activebackground=warning_color,
            relief=tk.FLAT,
            padx=25,
            pady=8,
            cursor="hand2",
            command=lambda: self._submit_response(
                request.request_id, 
                True, 
                self.code_var.get()
            )
        ).pack(side=tk.RIGHT)
    
    def _build_select_ui(self, parent, request, options, accent_color, card_bg, text_color):
        """Build selection UI."""
        select_frame = tk.Frame(parent, bg=card_bg, padx=20, pady=15)
        select_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(
            select_frame,
            text="Select an option:",
            font=("Segoe UI", 11, "bold"),
            bg=card_bg,
            fg=text_color
        ).pack(anchor=tk.W, pady=(0, 10))
        
        self.selected_option = tk.StringVar(value=options[0] if options else "")
        
        for option in options:
            rb = tk.Radiobutton(
                select_frame,
                text=option,
                variable=self.selected_option,
                value=option,
                font=("Segoe UI", 11),
                bg=card_bg,
                fg=text_color,
                selectcolor="#45475a",
                activebackground=card_bg,
                activeforeground=text_color
            )
            rb.pack(anchor=tk.W, pady=3)
        
        tk.Button(
            select_frame,
            text="Submit",
            font=("Segoe UI", 11, "bold"),
            bg=accent_color,
            fg="#1e1e2e",
            activebackground=accent_color,
            relief=tk.FLAT,
            padx=25,
            pady=8,
            cursor="hand2",
            command=lambda: self._submit_response(
                request.request_id,
                True,
                self.selected_option.get()
            )
        ).pack(anchor=tk.E, pady=(15, 0))
    
    def _build_captcha_ui(self, parent, request, error_color, card_bg, text_color):
        """Build CAPTCHA UI."""
        captcha_frame = tk.Frame(parent, bg=card_bg, padx=20, pady=15)
        captcha_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(
            captcha_frame,
            text="🧩 CAPTCHA Required",
            font=("Segoe UI", 14, "bold"),
            bg=card_bg,
            fg=error_color
        ).pack(anchor=tk.W, pady=(0, 10))
        
        tk.Label(
            captcha_frame,
            text="Please solve the CAPTCHA in the browser window and click continue.",
            font=("Segoe UI", 11),
            bg=card_bg,
            fg=text_color,
            wraplength=500
        ).pack(anchor=tk.W, pady=(0, 15))
        
        if request.context.get('captcha_url'):
            url = request.context['captcha_url']
            tk.Label(
                captcha_frame,
                text=f"URL: {url[:60]}..." if len(url) > 60 else f"URL: {url}",
                font=("Segoe UI", 9),
                bg=card_bg,
                fg="#89b4fa",
                cursor="hand2"
            ).pack(anchor=tk.W, pady=(0, 10))
            
            tk.Button(
                captcha_frame,
                text="Open in Browser",
                font=("Segoe UI", 10),
                bg="#45475a",
                fg=text_color,
                relief=tk.FLAT,
                padx=15,
                pady=5,
                command=lambda: webbrowser.open(url)
            ).pack(anchor=tk.W, pady=(0, 15))
        
        btn_frame = tk.Frame(captcha_frame, bg=card_bg)
        btn_frame.pack(fill=tk.X)
        
        tk.Button(
            btn_frame,
            text="I've Solved It",
            font=("Segoe UI", 12, "bold"),
            bg=error_color,
            fg="#1e1e2e",
            activebackground=error_color,
            relief=tk.FLAT,
            padx=30,
            pady=10,
            cursor="hand2",
            command=lambda: self._submit_response(request.request_id, True, "solved")
        ).pack(side=tk.LEFT, padx=(0, 10))
        
        tk.Button(
            btn_frame,
            text="Skip",
            font=("Segoe UI", 10),
            bg="#45475a",
            fg=text_color,
            activebackground="#585b70",
            relief=tk.FLAT,
            padx=20,
            pady=10,
            command=lambda: self._submit_response(request.request_id, False, "skipped")
        ).pack(side=tk.LEFT)
    
    def _submit_response(self, request_id: str, approved: bool, data: any = None):
        """Submit response and close popup."""
        self._current_response = HITLResponse(
            request_id=request_id,
            approved=approved,
            response_data=data
        )
        self._response_event.set()
        
        if self._root:
            self._root.quit()
            self._root.destroy()
            self._root = None
