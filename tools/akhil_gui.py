"""A small desktop chat surface for AKHIL's existing local router."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
import ctypes
import os
from pathlib import Path
from tkinter import filedialog

try:
    from . import akhil
except ImportError:
    import akhil


BG = "#0b1220"
SIDEBAR = "#0e1829"
PANEL = "#17263b"
INPUT = "#121f32"
BORDER = "#283b53"
USER_CARD = "#213954"
TEXT = "#edf4ff"
MUTED = "#93a7bf"
ACCENT = "#73dfc3"
BLUE = "#7ab6ff"


def visible_cmd_windows() -> set[int]:
    """Find visible CMD windows without affecting existing terminal sessions."""
    if os.name != "nt":
        return set()
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    windows: set[int] = set()

    @callback_type
    def collect(hwnd, _unused):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title, length + 1)
            window_class = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, window_class, 256)
            if (title.value.strip().lower().endswith("cmd.exe") and
                    window_class.value in {"CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"}):
                windows.add(hwnd)
        return True

    user32.EnumWindows(collect, 0)
    return windows


class AkhilWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.state = akhil.load_state()
        self.project = Path.cwd().resolve()
        akhil.remember_project(self.state, self.project)
        self.attachments: list[Path] = []
        self.results: queue.Queue[tuple[bool, str]] = queue.Queue()
        self.busy = False
        self.closing = False
        self.stop_event = threading.Event()
        self.history_window: tk.Toplevel | None = None
        self._cmd_job: str | None = None
        self._known_cmd_windows: set[int] = set()
        self._hidden_cmd_windows: set[int] = set()

        root.title("AKHIL")
        root.geometry("1080x740")
        root.minsize(760, 520)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)

        shell = tk.Frame(root, bg=BG)
        shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(shell, bg=SIDEBAR, width=215)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        main = tk.Frame(shell, bg=BG)
        main.pack(side="left", fill="both", expand=True)

        brand = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=22)
        brand.pack(fill="x")
        tk.Label(brand, text="A", bg=ACCENT, fg=BG, width=2,
                 font=("Segoe UI", 16, "bold")).pack(side="left", padx=(0, 10))
        brand_text = tk.Frame(brand, bg=SIDEBAR)
        brand_text.pack(side="left")
        tk.Label(brand_text, text="AKHIL", bg=SIDEBAR, fg=TEXT,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(brand_text, text="PROJECT ASSISTANT", bg=SIDEBAR, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Frame(self.sidebar, bg=BORDER, height=1).pack(fill="x", padx=18)
        tk.Label(self.sidebar, text="WORKSPACES", bg=SIDEBAR, fg=MUTED,
                 font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x", padx=18, pady=(25, 9))
        self.sidebar_projects = tk.Frame(self.sidebar, bg=SIDEBAR)
        self.sidebar_projects.pack(fill="x", padx=10)
        tk.Button(self.sidebar, text="+  Open a folder", command=self.choose_project,
                  bg=SIDEBAR, fg=BLUE, activebackground=PANEL, activeforeground=TEXT,
                  relief="flat", bd=0, padx=12, pady=9, anchor="w", cursor="hand2",
                  font=("Segoe UI", 10)).pack(fill="x", padx=10, pady=(5, 0))
        tk.Label(self.sidebar, text="One project at a time", bg=SIDEBAR, fg=MUTED,
                 font=("Segoe UI", 9), anchor="w").pack(side="bottom", fill="x", padx=18, pady=20)

        header = tk.Frame(main, bg=BG, padx=26, pady=19)
        header.pack(side="top", fill="x")
        heading = tk.Frame(header, bg=BG)
        heading.pack(side="left", fill="x", expand=True)
        tk.Label(heading, text="ACTIVE WORKSPACE", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 8, "bold"), anchor="w").pack(anchor="w")
        self.project_name = tk.Label(heading, text="", bg=BG, fg=TEXT,
                                     font=("Segoe UI", 19, "bold"), anchor="w")
        self.project_name.pack(anchor="w", pady=(2, 0))
        self.project_path = tk.Label(heading, text="", bg=BG, fg=MUTED,
                                     font=("Segoe UI", 9), anchor="w")
        self.project_path.pack(anchor="w")
        self.exit_button = tk.Button(
            header, text="X", command=self.close, bg=PANEL, fg=MUTED,
            activebackground="#803b42", activeforeground=TEXT, relief="flat", bd=0,
            padx=10, pady=7, font=("Segoe UI", 9, "bold"), cursor="hand2",
        )
        self.exit_button.pack(side="right", padx=(8, 0))
        self.project_button = tk.Button(
            header, text="Switch project", command=self.open_project_menu, bg=PANEL, fg=TEXT,
            activebackground=INPUT, activeforeground=TEXT, relief="flat", bd=0,
            padx=12, pady=8, font=("Segoe UI", 9), cursor="hand2",
        )
        self.project_button.pack(side="right")
        self.history_button = tk.Button(
            header, text="History", command=self.open_history, bg=PANEL, fg=TEXT,
            activebackground=INPUT, activeforeground=TEXT, relief="flat", bd=0,
            padx=12, pady=8, font=("Segoe UI", 9), cursor="hand2",
        )
        self.history_button.pack(side="right", padx=(0, 8))
        self.mode = tk.StringVar(value=akhil.current_mode(self.state))
        mode_frame = tk.Frame(header, bg=INPUT, padx=3, pady=3)
        mode_frame.pack(side="right", padx=(0, 10))
        self.mode_buttons = []
        for label, value in (("Full access", akhil.MODE_FULL), ("Plan", akhil.MODE_PLAN)):
            button = tk.Radiobutton(
                mode_frame, text=label, variable=self.mode, value=value, command=self.set_mode,
                indicatoron=False, bg=INPUT, fg=MUTED, selectcolor=INPUT,
                activebackground=PANEL, activeforeground=TEXT, relief="flat", bd=0,
                padx=9, pady=6, font=("Segoe UI", 9, "bold"), cursor="hand2",
            )
            button.pack(side="left", padx=(0, 3))
            self.mode_buttons.append(button)

        tk.Frame(main, bg=BORDER, height=1).pack(side="top", fill="x")
        self.transcript = tk.Text(
            main, wrap="word", bg=BG, fg=TEXT, insertbackground=TEXT,
            selectbackground="#355577", relief="flat", bd=0, padx=36, pady=25,
            font=("Segoe UI", 11), spacing3=8, state="disabled", cursor="arrow",
        )
        self.transcript.tag_configure("speaker_user", foreground=BLUE, font=("Segoe UI", 9, "bold"),
                                      spacing1=14, spacing3=7)
        self.transcript.tag_configure("speaker_akhil", foreground=ACCENT, font=("Segoe UI", 9, "bold"),
                                      spacing1=14, spacing3=7)
        self.transcript.tag_configure("body_user", foreground=TEXT, background=USER_CARD,
                                      lmargin1=16, lmargin2=16, rmargin=16, spacing3=10)
        self.transcript.tag_configure("body_akhil", foreground=TEXT, background=PANEL,
                                      lmargin1=16, lmargin2=16, rmargin=16, spacing3=10)
        self.transcript.tag_configure("muted", foreground=MUTED, font=("Segoe UI", 9))
        self.transcript.tag_configure("welcome", foreground=TEXT, font=("Segoe UI", 21, "bold"),
                                      spacing1=50, spacing3=12)

        bottom = tk.Frame(main, bg=BG, padx=26, pady=17)
        bottom.pack(side="bottom", fill="x")
        self.composer_title = tk.Label(bottom, text="", bg=BG, fg=TEXT,
                                        font=("Segoe UI", 10, "bold"), anchor="w")
        self.composer_title.pack(fill="x", pady=(0, 9))
        composer = tk.Frame(bottom, bg=INPUT, highlightbackground=BORDER,
                            highlightthickness=1, padx=14, pady=10)
        composer.pack(fill="x")
        self.prompt = tk.Text(
            composer, height=3, wrap="word", bg=INPUT, fg=TEXT,
            insertbackground=TEXT, relief="flat", bd=0, padx=2, pady=4,
            font=("Segoe UI", 11), undo=True,
        )
        self.prompt.pack(fill="x")
        self.prompt.bind("<Return>", self.enter_to_send)
        self.attachment_row = tk.Frame(composer, bg=INPUT)
        self.attachment_row.pack(fill="x")
        composer_footer = tk.Frame(composer, bg=INPUT)
        composer_footer.pack(fill="x", pady=(8, 0))
        self.add_button = tk.Button(
            composer_footer, text="+  Attach", command=self.add_files, bg=PANEL, fg=BLUE,
            activebackground=BORDER, activeforeground=TEXT, relief="flat", bd=0,
            padx=12, pady=8, font=("Segoe UI", 9), cursor="hand2",
        )
        self.add_button.pack(side="left")
        self.send_button = tk.Button(
            composer_footer, text="Send  →", command=self.send, bg=ACCENT, fg=BG,
            activebackground="#9aebd6", relief="flat", bd=0, padx=17, pady=8,
            font=("Segoe UI", 10, "bold"), cursor="hand2",
        )
        self.send_button.pack(side="right")
        self.status = tk.Label(bottom, text="Enter to send  ·  Shift+Enter for a new line", bg=BG, fg=MUTED,
                               anchor="w", font=("Segoe UI", 9))
        self.status.pack(fill="x", pady=(8, 0))
        chat_area = tk.Frame(main, bg=BG)
        chat_area.pack(fill="both", expand=True)
        transcript_scroll = tk.Scrollbar(
            chat_area, command=self.transcript.yview, bg=PANEL, troughcolor=BG,
            activebackground=BORDER, highlightthickness=0, relief="flat", bd=0, width=10,
        )
        transcript_scroll.pack(side="right", fill="y")
        self.transcript.configure(yscrollcommand=transcript_scroll.set)
        self.transcript.pack(side="left", fill="both", expand=True)
        self.update_project_label()
        self.refresh_projects()
        self.show_project_chat()
        self.set_mode()
        self.prompt.focus_set()
        self._poll_job = root.after(100, self.poll_results)

    def add_message(self, speaker: str, body: str, files: list[Path] | None = None) -> None:
        self.transcript.configure(state="normal")
        if self.transcript.index("end-1c") != "1.0":
            self.transcript.insert("end", "\n")
        is_user = speaker == "You"
        self.transcript.insert("end", ("YOU" if is_user else "AKHIL") + "\n",
                               "speaker_user" if is_user else "speaker_akhil")
        self.transcript.insert("end", body.strip() + "\n",
                               "body_user" if is_user else "body_akhil")
        if files:
            self.transcript.insert("end", "Attached: " + ", ".join(p.name for p in files) + "\n", "muted")
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def show_project_chat(self) -> None:
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        self.transcript.configure(state="disabled")
        project = self.state["projects"][str(self.project)]
        history = akhil.project_history(project)
        if not history:
            self.transcript.configure(state="normal")
            self.transcript.insert("end", f"Ready for {self.project.name}\n", "welcome")
            self.transcript.insert("end", "Ask about this project, its files, or the next change you want to make.\n", "muted")
            self.transcript.configure(state="disabled")
        for exchange in history:
            files = [Path(item) for item in exchange.get("attachments", [])]
            self.add_message("You", exchange.get("user", ""), files)
            self.add_message("AKHIL", exchange.get("assistant", ""))

    def open_history(self) -> None:
        if self.history_window is not None and self.history_window.winfo_exists():
            self.history_window.lift()
            return
        window = tk.Toplevel(self.root)
        self.history_window = window
        window.title(f"{self.project.name} chat history")
        window.geometry("860x580")
        window.minsize(620, 380)
        window.configure(bg=BG)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        tk.Label(
            window, text=f"{self.project.name} history", bg=BG, fg=TEXT,
            font=("Segoe UI", 17, "bold"), anchor="w",
        ).pack(fill="x", padx=24, pady=(20, 14))
        content = tk.Frame(window, bg=BG)
        content.pack(fill="both", expand=True, padx=24, pady=(0, 24))
        list_panel = tk.Frame(content, bg=INPUT)
        list_panel.pack(side="left", fill="y", padx=(0, 12))
        list_scroll = tk.Scrollbar(list_panel, bg=PANEL, troughcolor=INPUT,
                                   activebackground=BORDER, relief="flat", bd=0, width=10)
        list_scroll.pack(side="right", fill="y")
        self.history_list = tk.Listbox(
            list_panel, bg=INPUT, fg=TEXT, selectbackground=USER_CARD,
            selectforeground=TEXT, relief="flat", bd=0, width=33,
            font=("Segoe UI", 10), activestyle="none", yscrollcommand=list_scroll.set,
        )
        self.history_list.pack(side="left", fill="y")
        list_scroll.configure(command=self.history_list.yview)
        detail_panel = tk.Frame(content, bg=INPUT)
        detail_panel.pack(side="left", fill="both", expand=True)
        detail_scroll = tk.Scrollbar(detail_panel, bg=PANEL, troughcolor=INPUT,
                                     activebackground=BORDER, relief="flat", bd=0, width=10)
        detail_scroll.pack(side="right", fill="y")
        self.history_detail = tk.Text(
            detail_panel, wrap="word", bg=INPUT, fg=TEXT, relief="flat", bd=0,
            padx=14, pady=12, font=("Segoe UI", 10), state="disabled",
            yscrollcommand=detail_scroll.set,
        )
        self.history_detail.pack(side="left", fill="both", expand=True)
        detail_scroll.configure(command=self.history_detail.yview)
        self.history_list.bind("<<ListboxSelect>>", self.show_history_entry)
        self.refresh_history()

    def refresh_history(self) -> None:
        if self.history_window is None or not self.history_window.winfo_exists():
            return
        project = self.state["projects"][str(self.project)]
        self.history_entries = akhil.project_history(project)
        self.history_list.delete(0, "end")
        for exchange in self.history_entries:
            when = akhil.format_time(exchange["at"]) if exchange.get("at") else "Earlier chat"
            summary = exchange.get("user", "").replace("\n", " ")[:40]
            self.history_list.insert("end", f"{when}  {summary}")
        if self.history_entries:
            self.history_list.selection_set(len(self.history_entries) - 1)
            self.history_list.see("end")
            self.show_history_entry()
        else:
            self.history_detail.configure(state="normal")
            self.history_detail.delete("1.0", "end")
            self.history_detail.insert("end", "No chats for this project yet.")
            self.history_detail.configure(state="disabled")

    def show_history_entry(self, _event=None) -> None:
        selection = self.history_list.curselection()
        if not selection:
            return
        exchange = self.history_entries[selection[0]]
        details = f"You\n{exchange.get('user', '')}\n\n"
        if exchange.get("attachments"):
            details += "Attached: " + ", ".join(Path(item).name for item in exchange["attachments"]) + "\n\n"
        details += f"AKHIL\n{exchange.get('assistant', '')}"
        self.history_detail.configure(state="normal")
        self.history_detail.delete("1.0", "end")
        self.history_detail.insert("end", details)
        self.history_detail.configure(state="disabled")

    def update_project_label(self) -> None:
        self.project_name.configure(text=self.project.name)
        self.project_path.configure(text=str(self.project))
        self.composer_title.configure(text=f"Ask about {self.project.name}")

    def refresh_projects(self) -> None:
        for child in self.sidebar_projects.winfo_children():
            child.destroy()
        projects = akhil.recent_projects(self.state)
        if all(Path(path) != self.project for path, _ in projects):
            projects.insert(0, (str(self.project), {}))
        for path, _ in projects[:5]:
            folder = Path(path)
            active = folder == self.project
            tk.Button(
                self.sidebar_projects, text="  " + (folder.name[:21] + "..." if len(folder.name) > 24 else folder.name),
                command=lambda target=folder: self.switch_project(target),
                bg=PANEL if active else SIDEBAR, fg=ACCENT if active else TEXT,
                activebackground=PANEL, activeforeground=TEXT,
                relief="flat", bd=0, padx=12, pady=9, anchor="w",
                font=("Segoe UI", 10, "bold" if active else "normal"), cursor="hand2",
            ).pack(fill="x", pady=2)

    def set_mode(self) -> None:
        self.state["mode"] = self.mode.get()
        akhil.save_state(self.state)
        for control, value in zip(self.mode_buttons, (akhil.MODE_FULL, akhil.MODE_PLAN)):
            selected = self.mode.get() == value
            control.configure(bg=ACCENT if selected else INPUT, fg=BG if selected else MUTED,
                              selectcolor=ACCENT if selected else INPUT)
        self.status.configure(
            text="Plan mode  |  Enter to send, Shift+Enter for a new line"
            if self.mode.get() == akhil.MODE_PLAN
            else "Full access  |  Enter to send, Shift+Enter for a new line"
        )

    def open_project_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=False, bg=PANEL, fg=TEXT, activebackground=INPUT,
                       activeforeground=TEXT)
        for path, _ in akhil.recent_projects(self.state):
            project = Path(path)
            menu.add_command(label=f"{project.name}  —  {project}", command=lambda p=project: self.switch_project(p))
        if menu.index("end") is not None:
            menu.add_separator()
        menu.add_command(label="Open another folder…", command=self.choose_project)
        menu.tk_popup(self.project_button.winfo_rootx(),
                      self.project_button.winfo_rooty() + self.project_button.winfo_height())

    def choose_project(self) -> None:
        chosen = filedialog.askdirectory(title="Choose a project", initialdir=str(self.project), parent=self.root)
        if chosen:
            self.switch_project(Path(chosen).resolve())

    def switch_project(self, path: Path) -> None:
        if self.busy or path == self.project:
            return
        if self.history_window is not None and self.history_window.winfo_exists():
            self.history_window.destroy()
            self.history_window = None
        self.project = path
        akhil.remember_project(self.state, path)
        self.attachments.clear()
        self.render_attachments()
        self.prompt.delete("1.0", "end")
        self.update_project_label()
        self.refresh_projects()
        self.show_project_chat()
        self.prompt.focus_set()

    def add_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Attach images, documents, or files", parent=self.root,
            filetypes=[("All files", "*.*")],
        )
        for name in paths:
            path = Path(name).resolve()
            if path.is_file() and path not in self.attachments:
                self.attachments.append(path)
        self.render_attachments()
        self.prompt.focus_set()

    def render_attachments(self) -> None:
        for child in self.attachment_row.winfo_children():
            child.destroy()
        for path in self.attachments:
            chip = tk.Frame(self.attachment_row, bg=PANEL, padx=8, pady=4)
            chip.pack(side="left", padx=(0, 6), pady=(0, 8))
            tk.Label(chip, text=path.name, bg=PANEL, fg=TEXT, font=("Segoe UI", 9)).pack(side="left")
            tk.Button(chip, text="×", command=lambda p=path: self.remove_file(p), bg=PANEL, fg=MUTED,
                      activebackground=PANEL, activeforeground=TEXT, relief="flat", bd=0,
                      padx=5, cursor="hand2").pack(side="left")

    def remove_file(self, path: Path) -> None:
        self.attachments.remove(path)
        self.render_attachments()

    def enter_to_send(self, event: tk.Event) -> str | None:
        if event.state & 0x0001:  # Shift+Enter inserts a newline.
            return None
        self.send()
        return "break"

    def watch_cmd_windows(self) -> None:
        self._cmd_job = None
        if not self.busy or os.name != "nt":
            return
        for hwnd in visible_cmd_windows() - self._known_cmd_windows:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
            self._hidden_cmd_windows.add(hwnd)
        self._cmd_job = self.root.after(20, self.watch_cmd_windows)

    def finish_cmd_watch(self) -> None:
        if self._cmd_job is not None:
            self.root.after_cancel(self._cmd_job)
            self._cmd_job = None
        if os.name == "nt":
            for hwnd in self._hidden_cmd_windows:
                if ctypes.windll.user32.IsWindow(hwnd):
                    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
        self._hidden_cmd_windows.clear()

    def send(self) -> None:
        if self.busy:
            return
        message = self.prompt.get("1.0", "end-1c").strip()
        if not message and not self.attachments:
            return
        if not message:
            message = "Please review the attached files."
        files = list(self.attachments)
        self.prompt.delete("1.0", "end")
        self.add_message("You", message, files)
        self._known_cmd_windows = visible_cmd_windows()
        self.busy = True
        self.stop_event.clear()
        self.send_button.configure(state="disabled")
        self.add_button.configure(state="disabled")
        self.project_button.configure(state="disabled")
        for button in self.mode_buttons:
            button.configure(state="disabled")
        self.status.configure(text="AKHIL is working…")
        threading.Thread(target=self.run_request, args=(message, files, self.mode.get()), daemon=True).start()
        self.watch_cmd_windows()

    def run_request(self, message: str, files: list[Path], mode: str) -> None:
        try:
            outcome = akhil.run_prompt_result(
                self.state, self.project, message, files, quiet=True, mode=mode, stop_event=self.stop_event
            )
        except (OSError, RuntimeError, ValueError) as exc:
            outcome = False, str(exc)
        self.results.put(outcome)

    def poll_results(self) -> None:
        self._poll_job = None
        try:
            success, reply = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.finish_cmd_watch()
            if self.closing:
                self.destroy()
                return
            self.busy = False
            self.send_button.configure(state="normal")
            self.add_button.configure(state="normal")
            self.project_button.configure(state="normal")
            for button in self.mode_buttons:
                button.configure(state="normal")
            self.set_mode()
            if success:
                self.attachments.clear()
                self.render_attachments()
                self.add_message("AKHIL", reply)
                self.refresh_history()
            else:
                self.add_message("AKHIL", "I couldn't complete that request. Please check the account sign-ins and try again.")
            self.prompt.focus_set()
        self._poll_job = self.root.after(100, self.poll_results)

    def destroy(self) -> None:
        self.finish_cmd_watch()
        if self._poll_job is not None:
            self.root.after_cancel(self._poll_job)
            self._poll_job = None
        self.root.destroy()

    def close(self) -> None:
        if self.busy:
            self.closing = True
            self.stop_event.set()
            self.exit_button.configure(state="disabled")
            self.status.configure(text="Stopping request and closing…")
            return
        self.destroy()


def main() -> int:
    try:
        root = tk.Tk()
        AkhilWindow(root)
        root.mainloop()
        return 0
    except tk.TclError as exc:
        print(f"AKHIL could not open its window: {exc}")
        print("Use 'akhil terminal' in a terminal without a desktop.")
        return 1
