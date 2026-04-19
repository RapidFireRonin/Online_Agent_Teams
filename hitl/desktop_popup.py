"""Desktop popup provider using tkinter for HTML/CSS-based dialogs.

Uses multiprocessing to avoid tkinter threading issues.
"""

import asyncio
import multiprocessing
import tkinter as tk
from tkinter import scrolledtext
from typing import Any, Dict
from .base import HITLProvider, HITLRequest, HITLResponse, HITLType
import webbrowser


def _show_popup_process(request_dict: dict, result_queue: multiprocessing.Queue):
    """Run popup in separate process (avoids tkinter threading issues)."""
    import tkinter as tk
    from tkinter import scrolledtext
    
    root = tk.Tk()
    root.title(f"Agent Request - {request_dict.get('agent_name', 'Unknown')}")
    
    # Position in center of screen
    width = 650
    height = 550
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    x = (screen_width - width) // 2
    y = (screen_height - height) // 2
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.resizable(True, True)
    root.minsize(500, 400)
    
    # Always on top
    root.attributes('-topmost', True)
    root.lift()
    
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
    title_frame.pack(side=tk.LEFT, fill=tk.Y, expand=True)
    
    title_label = tk.Label(
        title_frame,
        text=request_dict.get('title', 'Agent Request'),
        font=("Segoe UI", 16, "bold"),
        bg=bg_color,
        fg=text_color,
        wraplength=400
    )
    title_label.pack(anchor=tk.W)
    
    subtitle = tk.Label(
        title_frame,
        text=f"Agent: {request_dict.get('agent_name', 'Unknown')} ({request_dict.get('agent_id', 'N/A')})",
        font=("Segoe UI", 9),
        bg=bg_color,
        fg=subtext_color
    )
    subtitle.pack(anchor=tk.W)
    
    # Request type badge
    badge_type = request_dict.get('type', 'input').lower()
    badge_colors = {
        'code_2fa': warning_color,
        'captcha': error_color,
        'confirmation': accent_color,
        'input': accent_color,
        'select': accent_color,
        'review': warning_color,
        'error': error_color,
        'custom': accent_color
    }
    badge_color = badge_colors.get(badge_type, accent_color)
    badge = tk.Label(
        header_frame,
        text=badge_type.upper(),
        font=("Segoe UI", 8, "bold"),
        bg=badge_color,
        fg=bg_color,
        padx=8,
        pady=2
    )
    badge.pack(side=tk.RIGHT)
    
    # Message card
    message_card = tk.Frame(main_frame, bg=card_bg, padx=20, pady=15)
    message_card.pack(fill=tk.X, pady=(0, 15))
    
    message_label = tk.Label(
        message_card,
        text=request_dict.get('message', 'Agent needs your input'),
        font=("Segoe UI", 11),
        bg=card_bg,
        fg=text_color,
        wraplength=550,
        justify=tk.LEFT
    )
    message_label.pack(anchor=tk.W)
    
    # Timeout indicator
    timeout_label = tk.Label(
        message_card,
        text=f"⏱️ Timeout: {request_dict.get('timeout_seconds', 300) // 60} minutes",
        font=("Segoe UI", 9),
        bg=card_bg,
        fg=subtext_color
    )
    timeout_label.pack(anchor=tk.W, pady=(10, 0))
    
    # Response variables
    result = {'approved': False, 'data': None, 'save': False}
    
    def submit_response(approved: bool, data: str = None, save: bool = False):
        result['approved'] = approved
        result['data'] = data
        result['save'] = save
        root.destroy()
    
    # Build input area based on type
    req_type = request_dict.get('type', 'input').lower()
    
    if req_type == 'confirmation':
        # Yes/No buttons
        btn_frame = tk.Frame(main_frame, bg=bg_color)
        btn_frame.pack(fill=tk.X, pady=20)
        
        tk.Button(
            btn_frame,
            text="✓ Yes, Proceed",
            font=("Segoe UI", 12, "bold"),
            bg=success_color,
            fg="#1e1e2e",
            relief=tk.FLAT,
            padx=25,
            pady=10,
            cursor="hand2",
            command=lambda: submit_response(True)
        ).pack(side=tk.LEFT, padx=5)
        
        tk.Button(
            btn_frame,
            text="✗ No, Cancel",
            font=("Segoe UI", 12, "bold"),
            bg=error_color,
            fg="#1e1e2e",
            relief=tk.FLAT,
            padx=25,
            pady=10,
            cursor="hand2",
            command=lambda: submit_response(False)
        ).pack(side=tk.LEFT, padx=5)
        
    elif req_type in ('input', 'code_2fa'):
        # Multi-line text input
        input_frame = tk.Frame(main_frame, bg=card_bg, padx=15, pady=15)
        input_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))
        
        label_text = "🔐 Enter 2FA/Verification Code:" if req_type == 'code_2fa' else "Your Response:"
        label_color = warning_color if req_type == 'code_2fa' else text_color
        
        tk.Label(
            input_frame,
            text=label_text,
            font=("Segoe UI", 11, "bold"),
            bg=card_bg,
            fg=label_color
        ).pack(anchor=tk.W, pady=(0, 10))
        
        # Multi-line text widget instead of single-line entry
        text_widget = scrolledtext.ScrolledText(
            input_frame,
            font=("Segoe UI", 11),
            bg="#45475a",
            fg=text_color,
            insertbackground=text_color,
            relief=tk.FLAT,
            height=6,
            wrap=tk.WORD
        )
        text_widget.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        text_widget.focus()
        
        # Save checkbox
        save_var = tk.BooleanVar(value=False)
        save_checkbox = tk.Checkbutton(
            input_frame,
            text="💾 Save this response for future tasks",
            variable=save_var,
            font=("Segoe UI", 10),
            bg=card_bg,
            fg=text_color,
            selectcolor="#45475a",
            activebackground=card_bg,
            activeforeground=text_color
        )
        save_checkbox.pack(anchor=tk.W, pady=(5, 10))
        
        # Button frame at bottom
        btn_frame = tk.Frame(input_frame, bg=card_bg)
        btn_frame.pack(fill=tk.X)
        
        submit_color = warning_color if req_type == 'code_2fa' else accent_color
        submit_text = "Submit Code" if req_type == 'code_2fa' else "Submit Response"
        
        tk.Button(
            btn_frame,
            text="Cancel",
            font=("Segoe UI", 10),
            bg="#45475a",
            fg=text_color,
            relief=tk.FLAT,
            padx=20,
            pady=8,
            command=lambda: submit_response(False)
        ).pack(side=tk.LEFT)
        
        def on_submit():
            response_data = text_widget.get("1.0", tk.END).strip()
            submit_response(True, response_data, save_var.get())
        
        tk.Button(
            btn_frame,
            text=submit_text,
            font=("Segoe UI", 11, "bold"),
            bg=submit_color,
            fg="#1e1e2e",
            relief=tk.FLAT,
            padx=25,
            pady=8,
            cursor="hand2",
            command=on_submit
        ).pack(side=tk.RIGHT)
        
        # Bind Enter key to submit (Ctrl+Enter for multi-line)
        def on_ctrl_enter(event):
            response_data = text_widget.get("1.0", tk.END).strip()
            submit_response(True, response_data, save_var.get())
            return "break"
        text_widget.bind("<Control-Return>", on_ctrl_enter)
        
    elif req_type == 'captcha':
        captcha_frame = tk.Frame(main_frame, bg=card_bg, padx=20, pady=15)
        captcha_frame.pack(fill=tk.X, pady=(0, 15))
        
        tk.Label(
            captcha_frame,
            text="🧩 CAPTCHA Required",
            font=("Segoe UI", 14, "bold"),
            bg=card_bg,
            fg=error_color
        ).pack(anchor=tk.W, pady=(0, 10))
        
        tk.Label(
            captcha_frame,
            text="Please solve the CAPTCHA in the browser window, then click continue.",
            font=("Segoe UI", 11),
            bg=card_bg,
            fg=text_color,
            wraplength=500
        ).pack(anchor=tk.W, pady=(0, 15))
        
        btn_frame = tk.Frame(captcha_frame, bg=card_bg)
        btn_frame.pack(fill=tk.X)
        
        tk.Button(
            btn_frame,
            text="I've Solved It",
            font=("Segoe UI", 12, "bold"),
            bg=error_color,
            fg="#1e1e2e",
            relief=tk.FLAT,
            padx=25,
            pady=10,
            cursor="hand2",
            command=lambda: submit_response(True, "solved")
        ).pack(side=tk.LEFT, padx=5)
        
        tk.Button(
            btn_frame,
            text="Skip",
            font=("Segoe UI", 10),
            bg="#45475a",
            fg=text_color,
            relief=tk.FLAT,
            padx=20,
            pady=10,
            command=lambda: submit_response(False, "skipped")
        ).pack(side=tk.LEFT, padx=5)
    
    else:
        # Default confirmation
        btn_frame = tk.Frame(main_frame, bg=bg_color)
        btn_frame.pack(fill=tk.X, pady=20)
        
        tk.Button(
            btn_frame,
            text="✓ Confirm",
            font=("Segoe UI", 12, "bold"),
            bg=accent_color,
            fg="#1e1e2e",
            relief=tk.FLAT,
            padx=30,
            pady=10,
            cursor="hand2",
            command=lambda: submit_response(True)
        ).pack(side=tk.LEFT, padx=5)
        
        tk.Button(
            btn_frame,
            text="✗ Cancel",
            font=("Segoe UI", 12, "bold"),
            bg="#45475a",
            fg=text_color,
            relief=tk.FLAT,
            padx=30,
            pady=10,
            command=lambda: submit_response(False)
        ).pack(side=tk.LEFT, padx=5)
    
    # Footer with request ID
    footer = tk.Frame(main_frame, bg=bg_color)
    footer.pack(fill=tk.X, side=tk.BOTTOM, pady=(10, 0))
    
    req_id_label = tk.Label(
        footer,
        text=f"Request ID: {request_dict.get('request_id', 'N/A')}",
        font=("Segoe UI", 8),
        bg=bg_color,
        fg=subtext_color
    )
    req_id_label.pack(side=tk.LEFT)
    
    # Focus and run
    root.focus_force()
    root.mainloop()
    
    # Put result in queue
    result_queue.put(result)


class DesktopPopupProvider(HITLProvider):
    """Desktop popup provider using HTML/CSS-based dialogs."""
    
    provider_type = "desktop_popup"
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self._active = False
    
    async def initialize(self) -> bool:
        """Initialize the provider."""
        self._active = True
        return True
    
    async def shutdown(self):
        """Shutdown the provider."""
        self._active = False
    
    async def is_available(self) -> bool:
        """Check if provider is available."""
        return self._active
    
    async def send_request(self, request: HITLRequest) -> HITLResponse:
        """Show desktop popup and wait for response using multiprocessing."""
        # Convert request to dict for serialization
        request_dict = {
            'request_id': request.request_id,
            'type': request.type.value,
            'title': request.title,
            'message': request.message,
            'agent_id': request.agent_id,
            'agent_name': request.agent_name,
            'timeout_seconds': request.timeout_seconds,
            'options': request.options or [],
            'context': request.context or {}
        }
        
        # Use multiprocessing to avoid tkinter threading issues
        result_queue = multiprocessing.Queue()
        process = multiprocessing.Process(
            target=_show_popup_process,
            args=(request_dict, result_queue)
        )
        
        process.start()
        
        # Wait for process to complete with timeout
        try:
            await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(None, process.join, request.timeout_seconds),
                timeout=request.timeout_seconds + 5  # Extra buffer
            )
        except asyncio.TimeoutError:
            # Timeout - terminate process
            process.terminate()
            process.join(timeout=5)
            if process.is_alive():
                process.kill()
            
            return HITLResponse(
                request_id=request.request_id,
                approved=False,
                response_data=None,
                provider_type=self.provider_type
            )
        
        # Get result from queue
        try:
            if not result_queue.empty():
                result = result_queue.get_nowait()
                response = HITLResponse(
                    request_id=request.request_id,
                    approved=result.get('approved', False),
                    response_data=result.get('data'),
                    provider_type=self.provider_type
                )
                response.save_for_future = result.get('save', False)
                return response
        except Exception:
            pass
        
        # No result - user closed window or error
        return HITLResponse(
            request_id=request.request_id,
            approved=False,
            response_data=None,
            provider_type=self.provider_type
        )
