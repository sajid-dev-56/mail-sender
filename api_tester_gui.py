#!/usr/bin/env python3
"""
Simple desktop UI for testing API keys.

Run:
  python3 api_tester_gui.py
"""

from __future__ import annotations

import threading
import tkinter as tk
from argparse import Namespace
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from universal_api_tester import build_config, detect_provider_from_key, mask_key, run_test


class ApiTesterGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Universal API Tester")
        self.root.geometry("820x620")
        self.root.minsize(760, 560)

        self.provider_var = tk.StringVar(value="auto")
        self.api_key_var = tk.StringVar()
        self.endpoint_var = tk.StringVar()
        self.method_var = tk.StringVar(value="GET")
        self.valid_statuses_var = tk.StringVar(value="200")
        self.timeout_var = tk.StringVar(value="12")
        self.header_var = tk.StringVar(value="Authorization")
        self.prefix_var = tk.StringVar(value="Bearer")

        self._build_ui()
        self._set_defaults_for_provider("openai")
        self._on_provider_change()

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}

        container = ttk.Frame(self.root)
        container.pack(fill="both", expand=True, padx=10, pady=10)

        title = ttk.Label(container, text="Universal API Key Tester", font=("TkDefaultFont", 14, "bold"))
        title.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))

        ttk.Label(container, text="Provider").grid(row=1, column=0, sticky="w", **pad)
        self.provider_combo = ttk.Combobox(
            container,
            textvariable=self.provider_var,
            values=["auto", "openai", "claude", "gemini", "custom"],
            state="readonly",
            width=20,
        )
        self.provider_combo.grid(row=1, column=1, sticky="ew", **pad)
        self.provider_combo.bind("<<ComboboxSelected>>", lambda _evt: self._on_provider_change())

        ttk.Label(container, text="HTTP Method").grid(row=1, column=2, sticky="w", **pad)
        self.method_combo = ttk.Combobox(
            container,
            textvariable=self.method_var,
            values=["GET", "POST", "PUT", "PATCH", "DELETE"],
            state="readonly",
            width=12,
        )
        self.method_combo.grid(row=1, column=3, sticky="ew", **pad)

        ttk.Label(container, text="API Key").grid(row=2, column=0, sticky="w", **pad)
        self.api_key_entry = ttk.Entry(container, textvariable=self.api_key_var, show="*")
        self.api_key_entry.grid(row=2, column=1, columnspan=3, sticky="ew", **pad)

        ttk.Label(container, text="Endpoint (optional for known providers)").grid(row=3, column=0, sticky="w", **pad)
        self.endpoint_entry = ttk.Entry(container, textvariable=self.endpoint_var)
        self.endpoint_entry.grid(row=3, column=1, columnspan=3, sticky="ew", **pad)

        ttk.Label(container, text="Valid Status Codes").grid(row=4, column=0, sticky="w", **pad)
        self.status_entry = ttk.Entry(container, textvariable=self.valid_statuses_var)
        self.status_entry.grid(row=4, column=1, sticky="ew", **pad)

        ttk.Label(container, text="Timeout (seconds)").grid(row=4, column=2, sticky="w", **pad)
        self.timeout_entry = ttk.Entry(container, textvariable=self.timeout_var)
        self.timeout_entry.grid(row=4, column=3, sticky="ew", **pad)

        self.custom_header_label = ttk.Label(container, text="Custom Header")
        self.custom_header_label.grid(row=5, column=0, sticky="w", **pad)
        self.custom_header_entry = ttk.Entry(container, textvariable=self.header_var)
        self.custom_header_entry.grid(row=5, column=1, sticky="ew", **pad)

        self.custom_prefix_label = ttk.Label(container, text="Custom Prefix")
        self.custom_prefix_label.grid(row=5, column=2, sticky="w", **pad)
        self.custom_prefix_entry = ttk.Entry(container, textvariable=self.prefix_var)
        self.custom_prefix_entry.grid(row=5, column=3, sticky="ew", **pad)

        ttk.Label(container, text="Optional JSON Body").grid(row=6, column=0, sticky="nw", **pad)
        self.body_text = ScrolledText(container, height=7, wrap="word")
        self.body_text.grid(row=6, column=1, columnspan=3, sticky="nsew", **pad)

        button_row = ttk.Frame(container)
        button_row.grid(row=7, column=0, columnspan=4, sticky="ew", padx=10, pady=(6, 4))

        self.test_btn = ttk.Button(button_row, text="Test API Key", command=self._start_test)
        self.test_btn.pack(side="left")

        self.clear_btn = ttk.Button(button_row, text="Clear Output", command=self._clear_output)
        self.clear_btn.pack(side="left", padx=(8, 0))

        ttk.Label(container, text="Result").grid(row=8, column=0, sticky="nw", **pad)
        self.output_text = ScrolledText(container, height=12, wrap="word")
        self.output_text.grid(row=8, column=1, columnspan=3, sticky="nsew", **pad)
        self.output_text.configure(state="disabled")

        for col in range(4):
            container.grid_columnconfigure(col, weight=1)
        container.grid_rowconfigure(8, weight=1)

    def _clear_output(self) -> None:
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", tk.END)
        self.output_text.configure(state="disabled")

    def _append_output(self, text: str) -> None:
        self.output_text.configure(state="normal")
        self.output_text.insert(tk.END, text + "\n")
        self.output_text.see(tk.END)
        self.output_text.configure(state="disabled")

    def _set_defaults_for_provider(self, provider: str) -> None:
        defaults = {
            "openai": "https://api.openai.com/v1/models",
            "claude": "https://api.anthropic.com/v1/models",
            "gemini": "https://generativelanguage.googleapis.com/v1beta/models",
            "custom": "",
        }
        if provider in defaults:
            self.endpoint_var.set(defaults[provider])

    def _on_provider_change(self) -> None:
        provider = self.provider_var.get().strip().lower()

        if provider in {"openai", "claude", "gemini", "custom"}:
            self._set_defaults_for_provider(provider)

        show_custom = provider == "custom"
        state = "normal" if show_custom else "disabled"

        self.custom_header_entry.configure(state=state)
        self.custom_prefix_entry.configure(state=state)

        method = self.method_var.get().strip().upper() or "GET"
        self.method_var.set(method)

    def _collect_args(self) -> Namespace:
        provider = self.provider_var.get().strip().lower()
        api_key = self.api_key_var.get().strip()
        endpoint = self.endpoint_var.get().strip() or None
        method = self.method_var.get().strip().upper() or "GET"
        valid_statuses = self.valid_statuses_var.get().strip() or "200"

        timeout_raw = self.timeout_var.get().strip() or "12"
        try:
            timeout = int(timeout_raw)
            if timeout <= 0:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Timeout must be a positive integer.") from exc

        body = self.body_text.get("1.0", tk.END).strip() or None

        if not api_key:
            raise ValueError("API key is required.")

        if provider == "auto":
            detected = detect_provider_from_key(api_key)
            if not detected:
                raise ValueError("Provider could not be auto-detected. Select provider manually.")
            provider = detected
            self._append_output(f"Detected provider: {provider}")

        if provider == "custom" and not endpoint:
            raise ValueError("Custom mode requires endpoint.")

        header = self.header_var.get().strip() if provider == "custom" else None
        prefix = self.prefix_var.get() if provider == "custom" else None

        if provider == "custom":
            header = header or "Authorization"
            if prefix is None:
                prefix = "Bearer"

        args = Namespace(
            endpoint=endpoint,
            header=header,
            prefix=prefix,
            method=method,
            body=body,
            valid_statuses=valid_statuses,
            timeout=timeout,
        )

        return Namespace(provider=provider, api_key=api_key, args=args, timeout=timeout)

    def _start_test(self) -> None:
        try:
            payload = self._collect_args()
        except ValueError as exc:
            messagebox.showerror("Input Error", str(exc))
            return

        self.test_btn.configure(state="disabled")
        self._append_output("Starting test...")

        worker = threading.Thread(target=self._run_test_worker, args=(payload,), daemon=True)
        worker.start()

    def _run_test_worker(self, payload: Namespace) -> None:
        try:
            config = build_config(payload.provider, payload.api_key, payload.args)
            result, status_code, message = run_test(config, timeout=payload.timeout)
            masked = mask_key(payload.api_key)
            lines = [
                f"Provider: {config.provider}",
                f"API Key: {masked}",
                f"Endpoint: {config.endpoint}",
                f"Method: {config.method}",
                f"Result: {result}",
                f"Status: {status_code if status_code is not None else 'N/A'}",
                f"Message: {message}",
                "-" * 60,
            ]
            self.root.after(0, lambda: self._append_output("\n".join(lines)))
        except Exception as exc:
            self.root.after(0, lambda: messagebox.showerror("Test Error", str(exc)))
        finally:
            self.root.after(0, lambda: self.test_btn.configure(state="normal"))


def main() -> None:
    root = tk.Tk()
    app = ApiTesterGUI(root)
    # Keep a reference for tkinter lifecycle.
    _ = app
    root.mainloop()


if __name__ == "__main__":
    main()
