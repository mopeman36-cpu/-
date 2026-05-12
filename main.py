#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
番茄钟 - 桌面番茄钟计时器
Pomodoro Timer Desktop Application
"""

import tkinter as tk
from tkinter import ttk, messagebox
import math
import time
import threading
import winsound
import json
import os
from datetime import datetime, date
from collections import OrderedDict

# ─── Constants ───────────────────────────────────────────────────────────────

APP_NAME = "番茄钟"
DATA_DIR = os.path.join(os.path.expanduser("~"), ".pomodoro")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
STATS_FILE = os.path.join(DATA_DIR, "stats.json")
TASKS_FILE = os.path.join(DATA_DIR, "tasks.json")

DEFAULT_CONFIG = {
    "work_duration": 25 * 60,
    "short_break": 5 * 60,
    "long_break": 15 * 60,
    "long_break_interval": 4,
    "auto_start_break": False,
    "auto_start_work": False,
    "sound_enabled": True,
    "always_on_top": False,
}

# Colors (Catppuccin-inspired dark theme)
COLOR_BG = "#1e1e2e"
COLOR_SURFACE = "#282840"
COLOR_CARD = "#313244"
COLOR_TEXT = "#cdd6f4"
COLOR_SUBTEXT = "#a6adc8"
COLOR_WORK = "#f38ba8"        # red-pink for work
COLOR_WORK_DIM = "#453041"
COLOR_BREAK = "#a6e3a1"       # green for break
COLOR_BREAK_DIM = "#35403A"
COLOR_LONG_BREAK = "#89b4fa"  # blue for long break
COLOR_BUTTON = "#cba6f7"      # purple accent
COLOR_BUTTON_HOVER = "#b4befe"
COLOR_COMPLETE = "#585b70"
COLOR_DANGER = "#f38ba8"

# ─── Application ─────────────────────────────────────────────────────────────

class PomodoroApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("380x640")
        self.root.resizable(False, False)
        self.root.configure(bg=COLOR_BG)
        self.root.iconify()  # will deiconify after setup

        # Center window
        self.center_window()

        # Timer state
        self.state = "idle"            # idle | work | short_break | long_break
        self.time_remaining = 0
        self.total_time = 0
        self.is_paused = False
        self.paused_time = 0
        self.timer_running = False
        self.timer_job = None
        self.session_count = 0         # pomodoros completed in current cycle
        self.total_completed = 0       # all-time completed pomodoros

        # Load data
        self.config = DEFAULT_CONFIG.copy()
        self.load_config()
        self.load_stats()
        self.tasks = []
        self.load_tasks()

        # Build UI
        self.setup_styles()
        self.create_widgets()
        self.update_stats_display()
        self.render_tasks()

        # Apply config
        self.root.attributes("-topmost", self.config["always_on_top"])
        self.update_button_styles()

        # Keyboard shortcuts
        self.root.bind("<space>", lambda e: self.toggle_timer())
        self.root.bind("<r>", lambda e: self.reset_timer())
        self.root.bind("<Escape>", lambda e: self.root.iconify())

        # On close
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.root.deiconify()

    def center_window(self):
        self.root.update_idletasks()
        w, h = 380, 640
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    # ─── Styles ──────────────────────────────────────────────────────────────

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("Timer.TLabel", background=COLOR_BG, foreground=COLOR_TEXT, font=("Segoe UI", 14))
        style.configure("Status.TLabel", background=COLOR_BG, foreground=COLOR_SUBTEXT, font=("Segoe UI", 12))
        style.configure("Stats.TLabel", background=COLOR_BG, foreground=COLOR_SUBTEXT, font=("Segoe UI", 10))
        style.configure("Task.TLabel", background=COLOR_CARD, foreground=COLOR_TEXT, font=("Segoe UI", 11))
        style.configure("TaskDone.TLabel", background=COLOR_CARD, foreground=COLOR_COMPLETE, font=("Segoe UI", 11))

        style.configure("Primary.TButton", background=COLOR_BUTTON, foreground=COLOR_BG,
                        borderwidth=0, focuscolor="none", font=("Segoe UI", 11, "bold"))
        style.map("Primary.TButton",
                  background=[("active", COLOR_BUTTON_HOVER), ("disabled", COLOR_COMPLETE)],
                  foreground=[("active", COLOR_BG), ("disabled", COLOR_BG)])

        style.configure("Secondary.TButton", background=COLOR_CARD, foreground=COLOR_TEXT,
                        borderwidth=0, focuscolor="none", font=("Segoe UI", 10))
        style.map("Secondary.TButton",
                  background=[("active", COLOR_SURFACE), ("disabled", COLOR_COMPLETE)],
                  foreground=[("active", COLOR_TEXT), ("disabled", COLOR_SUBTEXT)])

        style.configure("Small.TButton", background=COLOR_CARD, foreground=COLOR_SUBTEXT,
                        borderwidth=0, focuscolor="none", font=("Segoe UI", 9))
        style.map("Small.TButton",
                  background=[("active", COLOR_SURFACE)],
                  foreground=[("active", COLOR_TEXT)])

        style.configure("Add.TButton", background=COLOR_BUTTON, foreground=COLOR_BG,
                        borderwidth=0, focuscolor="none", font=("Segoe UI", 10))
        style.map("Add.TButton",
                  background=[("active", COLOR_BUTTON_HOVER)],
                  foreground=[("active", COLOR_BG)])

    # ─── UI Build ────────────────────────────────────────────────────────────

    def create_widgets(self):
        # Main container
        self.main_frame = tk.Frame(self.root, bg=COLOR_BG)
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=16)

        # ── Timer Display ──
        self.timer_frame = tk.Frame(self.main_frame, bg=COLOR_BG)
        self.timer_frame.pack(pady=(0, 8))

        self.canvas_size = 200
        self.canvas = tk.Canvas(
            self.timer_frame,
            width=self.canvas_size,
            height=self.canvas_size,
            bg=COLOR_BG,
            highlightthickness=0,
        )
        self.canvas.pack()

        # Draw static background circle
        cx = cy = self.canvas_size // 2
        r = 82
        self.canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            outline=COLOR_CARD, width=10, tags="bg_arc"
        )

        # Progress arc (updated dynamically)
        self.progress_arc = self.canvas.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=90, extent=0,
            outline=COLOR_WORK, width=10,
            style="arc", tags="progress_arc"
        )

        # Timer text
        self.timer_text = self.canvas.create_text(
            cx, cy - 14,
            text="25:00",
            fill=COLOR_TEXT,
            font=("Segoe UI", 44, "bold"),
            tags="timer_text",
        )

        # Status text (on canvas)
        self.status_text = self.canvas.create_text(
            cx, cy + 32,
            text="点击开始",
            fill=COLOR_SUBTEXT,
            font=("Segoe UI", 13),
            tags="status_text",
        )

        # Session info
        self.session_label = tk.Label(
            self.main_frame,
            text="今日已完成 0 个番茄",
            bg=COLOR_BG, fg=COLOR_SUBTEXT,
            font=("Segoe UI", 10),
        )
        self.session_label.pack(pady=(0, 12))

        # ── Controls ──
        self.control_frame = tk.Frame(self.main_frame, bg=COLOR_BG)
        self.control_frame.pack(fill=tk.X, pady=(0, 16))

        # Use custom button frame for centering
        btn_w = 110
        self.btn_start = self.create_custom_button(
            self.control_frame, "开始", self.toggle_timer,
            COLOR_BUTTON, btn_w, 38
        )
        self.btn_start.pack(side=tk.LEFT, padx=4)

        self.btn_pause = self.create_custom_button(
            self.control_frame, "暂停", self.pause_timer,
            COLOR_SURFACE, btn_w, 38,
            text_color=COLOR_TEXT
        )
        self.btn_pause.pack(side=tk.LEFT, padx=4)
        self.btn_pause.pack_forget()  # hidden initially

        self.btn_reset = self.create_custom_button(
            self.control_frame, "重置", self.reset_timer,
            COLOR_CARD, btn_w, 38,
            text_color=COLOR_SUBTEXT
        )
        self.btn_reset.pack(side=tk.LEFT, padx=4)

        # ── Todo Section ──
        self.todo_frame = tk.Frame(self.main_frame, bg=COLOR_BG)
        self.todo_frame.pack(fill=tk.BOTH, expand=True)

        # Label
        todo_header = tk.Frame(self.todo_frame, bg=COLOR_BG)
        todo_header.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            todo_header, text="待办事项", bg=COLOR_BG, fg=COLOR_TEXT,
            font=("Segoe UI", 12, "bold"),
        ).pack(side=tk.LEFT)

        self.todo_count_label = tk.Label(
            todo_header, text="0/0", bg=COLOR_BG, fg=COLOR_SUBTEXT,
            font=("Segoe UI", 10),
        )
        self.todo_count_label.pack(side=tk.RIGHT)

        # Input row
        input_row = tk.Frame(self.todo_frame, bg=COLOR_BG)
        input_row.pack(fill=tk.X, pady=(0, 8))

        self.task_entry = tk.Entry(
            input_row, bg=COLOR_CARD, fg=COLOR_TEXT,
            insertbackground=COLOR_TEXT,
            relief=tk.FLAT, font=("Segoe UI", 11),
            highlightthickness=1, highlightbackground=COLOR_SURFACE,
            highlightcolor=COLOR_BUTTON,
        )
        self.task_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 6))
        self.task_entry.bind("<Return>", lambda e: self.add_task())

        add_btn = self.create_custom_button(
            input_row, "添加", self.add_task,
            COLOR_BUTTON, 50, 32
        )
        add_btn.pack(side=tk.RIGHT)

        # Task list (scrollable)
        list_container = tk.Frame(self.todo_frame, bg=COLOR_CARD, highlightthickness=0)
        list_container.pack(fill=tk.BOTH, expand=True)
        # Round corners via padding
        list_container.pack_propagate(False)

        self.task_canvas = tk.Canvas(list_container, bg=COLOR_CARD, highlightthickness=0)
        self.task_scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.task_canvas.yview)
        self.task_list_frame = tk.Frame(self.task_canvas, bg=COLOR_CARD)

        self.task_list_frame.bind("<Configure>", lambda e: self.task_canvas.configure(scrollregion=self.task_canvas.bbox("all")))
        self.task_canvas.create_window((0, 0), window=self.task_list_frame, anchor="nw", tags="task_list")
        self.task_canvas.configure(yscrollcommand=self.task_scrollbar.set)

        self.task_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.task_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Mouse wheel scroll
        def _on_mousewheel(event):
            self.task_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        self.task_canvas.bind_all("<MouseWheel>", _on_mousewheel)
        # Unbind when focus leaves
        self.task_canvas.bind("<Enter>", lambda e: self.task_canvas.bind_all("<MouseWheel>", _on_mousewheel))
        self.task_canvas.bind("<Leave>", lambda e: self.task_canvas.unbind_all("<MouseWheel>"))

        # ── Bottom Bar ──
        self.bottom_frame = tk.Frame(self.main_frame, bg=COLOR_BG)
        self.bottom_frame.pack(fill=tk.X, pady=(10, 0))

        # Settings button
        self.create_custom_button(
            self.bottom_frame, "设置", self.show_settings,
            COLOR_CARD, 64, 30,
            text_color=COLOR_SUBTEXT
        ).pack(side=tk.LEFT, padx=2)

        # Stats button
        self.create_custom_button(
            self.bottom_frame, "统计", self.show_stats,
            COLOR_CARD, 64, 30,
            text_color=COLOR_SUBTEXT
        ).pack(side=tk.LEFT, padx=2)

        # Always-on-top toggle
        self.aot_btn = self.create_custom_button(
            self.bottom_frame, "置顶", self.toggle_always_on_top,
            COLOR_CARD, 64, 30,
            text_color=COLOR_SUBTEXT
        )
        self.aot_btn.pack(side=tk.LEFT, padx=2)

        # Spacer
        tk.Frame(self.bottom_frame, bg=COLOR_BG).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Minimize to tray button (just minimize)
        self.create_custom_button(
            self.bottom_frame, "隐藏", self.root.iconify,
            COLOR_CARD, 64, 30,
            text_color=COLOR_SUBTEXT
        ).pack(side=tk.RIGHT, padx=2)

        # Update AOT button style
        self.update_aot_button()

    def create_custom_button(self, parent, text, command, bg_color, width, height, text_color=None):
        """Create a flat rounded-corner-style button using Canvas."""
        if text_color is None:
            text_color = COLOR_BG

        frame = tk.Frame(parent, bg=COLOR_BG)
        canvas = tk.Canvas(frame, width=width, height=height, bg=COLOR_BG, highlightthickness=0)
        canvas.pack()

        r = 6
        rect = canvas.create_rounded_rect(1, 1, width - 1, height - 1, r=r, fill=bg_color, outline="", tags="btn_bg")
        txt = canvas.create_text(width // 2, height // 2, text=text, fill=text_color,
                                 font=("Segoe UI", 10, "bold"), tags="btn_text")

        def on_enter(e):
            # Brighten on hover
            canvas.itemconfig("btn_bg", fill=self.lighten_color(bg_color, 15))

        def on_leave(e):
            canvas.itemconfig("btn_bg", fill=bg_color)

        def on_click(e):
            command()

        canvas.tag_bind("btn_bg", "<Enter>", on_enter)
        canvas.tag_bind("btn_bg", "<Leave>", on_leave)
        canvas.tag_bind("btn_bg", "<Button-1>", on_click)
        canvas.tag_bind("btn_text", "<Enter>", on_enter)
        canvas.tag_bind("btn_text", "<Leave>", on_leave)
        canvas.tag_bind("btn_text", "<Button-1>", on_click)

        return frame

    def lighten_color(self, hex_color, amount):
        """Lighten a hex color by amount (0-255)."""
        hex_color = hex_color.lstrip("#")
        r = min(255, int(hex_color[0:2], 16) + amount)
        g = min(255, int(hex_color[2:4], 16) + amount)
        b = min(255, int(hex_color[4:6], 16) + amount)
        return f"#{r:02x}{g:02x}{b:02x}"

    # ─── Timer Logic ─────────────────────────────────────────────────────────

    @property
    def current_duration(self):
        if self.state == "work":
            return self.config["work_duration"]
        elif self.state == "short_break":
            return self.config["short_break"]
        elif self.state == "long_break":
            return self.config["long_break"]
        return 0

    @property
    def current_color(self):
        if self.state == "work":
            return COLOR_WORK
        elif self.state == "long_break":
            return COLOR_LONG_BREAK
        elif self.state in ("short_break",):
            return COLOR_BREAK
        return COLOR_WORK

    def toggle_timer(self):
        if self.state == "idle":
            self.start_work()
        elif self.is_paused:
            self.resume_timer()
        else:
            self.pause_timer()

    def start_work(self):
        self.state = "work"
        self.time_remaining = self.config["work_duration"]
        self.total_time = self.time_remaining
        self.is_paused = False
        self.timer_running = True
        self.update_display()
        self.start_countdown()

    def start_break(self):
        if self.session_count >= self.config["long_break_interval"]:
            self.state = "long_break"
            self.time_remaining = self.config["long_break"]
        else:
            self.state = "short_break"
            self.time_remaining = self.config["short_break"]
        self.total_time = self.time_remaining
        self.is_paused = False
        self.timer_running = True
        self.update_display()
        self.start_countdown()

    def pause_timer(self):
        if self.timer_running and not self.is_paused:
            self.is_paused = True
            if self.timer_job:
                self.root.after_cancel(self.timer_job)
                self.timer_job = None
            self.paused_time = self.time_remaining
            self.show_play_button()
            self.update_display()

    def resume_timer(self):
        if self.is_paused:
            self.is_paused = False
            self.timer_running = True
            self.show_pause_button()
            self.update_display()
            self.start_countdown()

    def reset_timer(self):
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None
        self.timer_running = False
        self.is_paused = False
        self.state = "idle"
        self.time_remaining = 0
        self.update_display()
        self.show_start_button()

    def start_countdown(self):
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None

        def tick():
            if not self.timer_running or self.is_paused:
                return
            if self.time_remaining <= 0:
                self.timer_complete()
                return

            self.time_remaining -= 1
            self.update_display()
            self.timer_job = self.root.after(1000, tick)

        self.timer_job = self.root.after(1000, tick)

    def timer_complete(self):
        self.timer_running = False
        self.timer_job = None

        # Play sound
        if self.config["sound_enabled"]:
            self.play_sound()

        if self.state == "work":
            self.total_completed += 1
            self.session_count += 1
            self.save_stats()

            # Check if it's time for a long break
            if self.session_count >= self.config["long_break_interval"]:
                self.session_count = 0

            # Show completion message
            self.show_notification("番茄完成！", f"已完成 {self.total_completed} 个番茄")

            # Auto-start break
            if self.config["auto_start_break"]:
                self.start_break()
            else:
                self.state = "idle"
                self.update_display()
                self.show_start_button()
        else:
            # Break finished
            self.show_notification("休息结束", "该继续工作了！")
            if self.config["auto_start_work"]:
                self.start_work()
            else:
                self.state = "idle"
                self.update_display()
                self.show_start_button()

        self.update_stats_display()

    def play_sound(self):
        def _play():
            for _ in range(3):
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                time.sleep(0.3)
        threading.Thread(target=_play, daemon=True).start()

    def show_notification(self, title, message):
        """Show a simple notification using tkinter."""
        try:
            from tkinter import messagebox as mb
            # Use a custom toplevel instead of blocking dialog
            top = tk.Toplevel(self.root)
            top.title(title)
            top.geometry("300x150")
            top.configure(bg=COLOR_BG)
            top.resizable(False, False)
            top.attributes("-topmost", True)

            # Center on parent
            x = self.root.winfo_x() + (self.root.winfo_width() - 300) // 2
            y = self.root.winfo_y() + (self.root.winfo_height() - 150) // 2
            top.geometry(f"+{x}+{y}")

            tk.Label(top, text=title, bg=COLOR_BG, fg=COLOR_TEXT,
                     font=("Segoe UI", 16, "bold")).pack(pady=(20, 8))
            tk.Label(top, text=message, bg=COLOR_BG, fg=COLOR_SUBTEXT,
                     font=("Segoe UI", 12)).pack(pady=(0, 16))

            def close():
                top.destroy()
                # Auto-start work after break if configured
                if self.state == "idle" and title == "休息结束" and self.config["auto_start_work"]:
                    self.start_work()

            tk.Button(top, text="确定", command=close,
                      bg=COLOR_BUTTON, fg=COLOR_BG, relief=tk.FLAT,
                      font=("Segoe UI", 10, "bold"), padx=24, pady=4
                      ).pack(pady=(8, 0))
            top.protocol("WM_DELETE_WINDOW", close)
            top.grab_set()
            self.root.wait_window(top)
        except Exception:
            pass

    # ─── Display Update ──────────────────────────────────────────────────────

    def update_display(self):
        """Update the timer display on canvas."""
        if self.state == "idle":
            display_time = self.format_time(self.config["work_duration"])
            status = "点击开始"
            progress = 0
            color = COLOR_WORK
        else:
            remaining = self.time_remaining if not self.is_paused else self.paused_time
            display_time = self.format_time(remaining)
            progress = 1.0 - (remaining / self.total_time) if self.total_time > 0 else 0
            color = self.current_color

            if self.state == "work":
                status = "工作中"
            elif self.state == "long_break":
                status = "长休息中"
            else:
                status = "休息中"

            if self.is_paused:
                status = "已暂停"

        # Update text
        self.canvas.itemconfig("timer_text", text=display_time)
        self.canvas.itemconfig("status_text", text=status)

        # Update arc
        cx = cy = self.canvas_size // 2
        r = 82
        self.canvas.delete("progress_arc")
        self.progress_arc = self.canvas.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=90, extent=-360 * progress,
            outline=color, width=10,
            style="arc", tags="progress_arc",
        )

        # Update status color
        self.canvas.itemconfig("status_text", fill=color if self.state != "idle" else COLOR_SUBTEXT)

    def update_stats_display(self):
        self.session_label.config(text=f"今日已完成 {self.total_completed} 个番茄")

    def update_button_styles(self):
        """Update button visibility based on state."""
        pass

    def show_start_button(self):
        self.btn_pause.pack_forget()
        self.btn_start.pack(side=tk.LEFT, padx=4, before=self.btn_reset)

    def show_pause_button(self):
        self.btn_start.pack_forget()
        self.btn_pause.pack(side=tk.LEFT, padx=4, before=self.btn_reset)

    def show_play_button(self):
        """Show start (resume) button when paused."""
        self.btn_pause.pack_forget()
        self.btn_start.pack(side=tk.LEFT, padx=4, before=self.btn_reset)
        # Update start button text
        # We'll handle this by updating the canvas text
        canvas = self.btn_start.winfo_children()[0]
        canvas.itemconfig("btn_text", text="继续")

    def format_time(self, seconds):
        seconds = max(0, int(seconds))
        m = seconds // 60
        s = seconds % 60
        return f"{m:02d}:{s:02d}"

    # ─── Todo ────────────────────────────────────────────────────────────────

    def add_task(self):
        text = self.task_entry.get().strip()
        if not text:
            return
        self.tasks.append({"text": text, "done": False, "created": datetime.now().isoformat()})
        self.task_entry.delete(0, tk.END)
        self.save_tasks()
        self.render_tasks()

    def toggle_task(self, index):
        self.tasks[index]["done"] = not self.tasks[index]["done"]
        self.save_tasks()
        self.render_tasks()

    def delete_task(self, index):
        del self.tasks[index]
        self.save_tasks()
        self.render_tasks()

    def render_tasks(self):
        for w in self.task_list_frame.winfo_children():
            w.destroy()

        if not self.tasks:
            empty_label = tk.Label(
                self.task_list_frame,
                text="还没有待办事项\n输入任务后点击添加",
                bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                font=("Segoe UI", 10),
                justify=tk.CENTER,
            )
            empty_label.pack(pady=30)
            self.todo_count_label.config(text="0/0")
            return

        done = sum(1 for t in self.tasks if t["done"])
        self.todo_count_label.config(text=f"{done}/{len(self.tasks)}")

        for i, task in enumerate(self.tasks):
            row = tk.Frame(self.task_list_frame, bg=COLOR_CARD)
            row.pack(fill=tk.X, padx=4, pady=2)

            # Checkbox-style indicator
            chk_color = COLOR_COMPLETE if task["done"] else COLOR_SUBTEXT
            chk = tk.Canvas(row, width=20, height=20, bg=COLOR_CARD, highlightthickness=0)
            chk.pack(side=tk.LEFT, padx=(4, 8))
            chk.create_rectangle(2, 2, 18, 18, outline=chk_color, width=2, tags="chk")
            if task["done"]:
                chk.create_line(4, 10, 9, 15, 14, 6, fill=COLOR_COMPLETE, width=2, tags="chk")
            chk.bind("<Button-1>", lambda e, idx=i: self.toggle_task(idx))

            # Task text
            text_color = COLOR_COMPLETE if task["done"] else COLOR_TEXT
            font_style = ("Segoe UI", 11, "overstrike" if task["done"] else "normal")
            lbl = tk.Label(
                row, text=task["text"], bg=COLOR_CARD, fg=text_color,
                font=font_style, anchor=tk.W, justify=tk.LEFT,
            )
            lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
            lbl.bind("<Button-1>", lambda e, idx=i: self.toggle_task(idx))

            # Delete button
            del_btn = tk.Label(row, text="✕", bg=COLOR_CARD, fg=COLOR_COMPLETE,
                               font=("Segoe UI", 10), cursor="hand2")
            del_btn.pack(side=tk.RIGHT, padx=(0, 4))
            del_btn.bind("<Button-1>", lambda e, idx=i: self.delete_task(idx))

        # Update scroll region
        self.task_list_frame.update_idletasks()

    # ─── Settings ────────────────────────────────────────────────────────────

    def show_settings(self):
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.geometry("360x480")
        win.configure(bg=COLOR_BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.grab_set()

        # Center
        x = self.root.winfo_x() + (self.root.winfo_width() - 360) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - 480) // 2
        win.geometry(f"+{x}+{y}")

        tk.Label(win, text="设置", bg=COLOR_BG, fg=COLOR_TEXT,
                 font=("Segoe UI", 16, "bold")).pack(pady=(20, 16))

        settings_frame = tk.Frame(win, bg=COLOR_BG)
        settings_frame.pack(fill=tk.BOTH, expand=True, padx=30)

        # Duration settings
        durations = [
            ("work_duration", "工作时长 (分钟)", 25),
            ("short_break", "短休息时长 (分钟)", 5),
            ("long_break", "长休息时长 (分钟)", 15),
            ("long_break_interval", "长休息间隔 (番茄数)", 4),
        ]

        vars = {}
        for key, label, default in durations:
            row = tk.Frame(settings_frame, bg=COLOR_BG)
            row.pack(fill=tk.X, pady=6)

            tk.Label(row, text=label, bg=COLOR_BG, fg=COLOR_TEXT,
                     font=("Segoe UI", 10), anchor=tk.W).pack(side=tk.LEFT)

            current = self.config.get(key, default)
            # Convert seconds to minutes for display
            if key in ("work_duration", "short_break", "long_break"):
                current = current // 60

            v = tk.StringVar(value=str(current))
            vars[key] = v
            entry = tk.Entry(
                row, textvariable=v, width=6, justify=tk.CENTER,
                bg=COLOR_CARD, fg=COLOR_TEXT, relief=tk.FLAT,
                font=("Segoe UI", 11),
                highlightthickness=1, highlightbackground=COLOR_SURFACE,
                highlightcolor=COLOR_BUTTON, insertbackground=COLOR_TEXT,
            )
            entry.pack(side=tk.RIGHT)

        # Separator
        tk.Frame(settings_frame, bg=COLOR_SURFACE, height=1).pack(fill=tk.X, pady=12)

        # Auto-start toggles
        auto_vars = {}
        auto_settings = [
            ("auto_start_break", "自动开始休息"),
            ("auto_start_work", "自动开始工作"),
            ("sound_enabled", "启用提示音"),
        ]

        for key, label in auto_settings:
            row = tk.Frame(settings_frame, bg=COLOR_BG)
            row.pack(fill=tk.X, pady=4)

            tk.Label(row, text=label, bg=COLOR_BG, fg=COLOR_TEXT,
                     font=("Segoe UI", 10), anchor=tk.W).pack(side=tk.LEFT)

            v = tk.BooleanVar(value=self.config.get(key, False))
            auto_vars[key] = v
            cb = tk.Checkbutton(
                row, variable=v, bg=COLOR_BG, fg=COLOR_TEXT,
                selectcolor=COLOR_CARD, activebackground=COLOR_BG,
                activeforeground=COLOR_TEXT,
            )
            cb.pack(side=tk.RIGHT)

        # Buttons
        btn_frame = tk.Frame(win, bg=COLOR_BG)
        btn_frame.pack(fill=tk.X, padx=30, pady=(16, 20))

        def save():
            try:
                for key in ("work_duration", "short_break", "long_break"):
                    val = int(vars[key].get())
                    if val < 1 or val > 120:
                        raise ValueError
                    self.config[key] = val * 60  # convert to seconds

                val = int(vars["long_break_interval"].get())
                if val < 1 or val > 20:
                    raise ValueError
                self.config["long_break_interval"] = val

                for key in auto_vars:
                    self.config[key] = auto_vars[key].get()

                self.save_config()
                self.update_display()
                self.update_stats_display()
                self.root.attributes("-topmost", self.config["always_on_top"])
                self.update_aot_button()
                win.destroy()
            except ValueError:
                messagebox.showerror("错误", "请输入有效的数值（工作时长: 1-120, 休息时长: 1-120）")

        self.create_custom_button(btn_frame, "保存", save, COLOR_BUTTON, 80, 34).pack(side=tk.LEFT, padx=4)
        self.create_custom_button(btn_frame, "取消", win.destroy, COLOR_CARD, 80, 34, text_color=COLOR_SUBTEXT).pack(side=tk.LEFT, padx=4)

    # ─── Stats ───────────────────────────────────────────────────────────────

    def show_stats(self):
        win = tk.Toplevel(self.root)
        win.title("统计")
        win.geometry("340x300")
        win.configure(bg=COLOR_BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.grab_set()

        x = self.root.winfo_x() + (self.root.winfo_width() - 340) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - 300) // 2
        win.geometry(f"+{x}+{y}")

        tk.Label(win, text="统计", bg=COLOR_BG, fg=COLOR_TEXT,
                 font=("Segoe UI", 16, "bold")).pack(pady=(20, 16))

        stats_frame = tk.Frame(win, bg=COLOR_BG)
        stats_frame.pack(fill=tk.BOTH, expand=True, padx=40)

        stats_data = self.load_stats()

        # Today
        today_str = date.today().isoformat()
        today_count = stats_data.get(today_str, 0)

        # Total
        total = sum(stats_data.values())

        items = [
            ("今日完成", f"{today_count} 个番茄"),
            ("累计完成", f"{total} 个番茄"),
            ("当前状态", "工作中" if self.state == "work" else "休息中" if "break" in str(self.state) else "闲置"),
        ]

        for label, value in items:
            row = tk.Frame(stats_frame, bg=COLOR_BG)
            row.pack(fill=tk.X, pady=8)
            tk.Label(row, text=label, bg=COLOR_BG, fg=COLOR_SUBTEXT,
                     font=("Segoe UI", 11)).pack(side=tk.LEFT)
            tk.Label(row, text=value, bg=COLOR_BG, fg=COLOR_TEXT,
                     font=("Segoe UI", 12, "bold")).pack(side=tk.RIGHT)

        # Reset button
        btn_frame = tk.Frame(win, bg=COLOR_BG)
        btn_frame.pack(fill=tk.X, padx=40, pady=(16, 20))

        def reset_stats():
            if messagebox.askyesno("确认", "确定要重置所有统计数据吗？"):
                if os.path.exists(STATS_FILE):
                    os.remove(STATS_FILE)
                self.total_completed = 0
                self.update_stats_display()
                win.destroy()

        self.create_custom_button(
            btn_frame, "重置统计", reset_stats, COLOR_DANGER, 80, 30,
            text_color="#ffffff"
        ).pack(side=tk.LEFT, padx=4)

        self.create_custom_button(
            btn_frame, "关闭", win.destroy, COLOR_CARD, 80, 30,
            text_color=COLOR_SUBTEXT
        ).pack(side=tk.LEFT, padx=4)

    # ─── Always on Top ───────────────────────────────────────────────────────

    def toggle_always_on_top(self):
        self.config["always_on_top"] = not self.config["always_on_top"]
        self.root.attributes("-topmost", self.config["always_on_top"])
        self.update_aot_button()
        self.save_config()

    def update_aot_button(self):
        canvas = self.aot_btn.winfo_children()[0]
        if self.config["always_on_top"]:
            canvas.itemconfig("btn_bg", fill=COLOR_BUTTON)
            canvas.itemconfig("btn_text", fill=COLOR_BG)
        else:
            canvas.itemconfig("btn_bg", fill=COLOR_CARD)
            canvas.itemconfig("btn_text", fill=COLOR_SUBTEXT)

    # ─── Persistence ─────────────────────────────────────────────────────────

    def ensure_data_dir(self):
        if not os.path.exists(DATA_DIR):
            os.makedirs(DATA_DIR, exist_ok=True)

    def load_config(self):
        try:
            self.ensure_data_dir()
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for k, v in DEFAULT_CONFIG.items():
                        if k in data:
                            self.config[k] = data[k]
        except Exception:
            pass

    def save_config(self):
        try:
            self.ensure_data_dir()
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load_stats(self):
        try:
            self.ensure_data_dir()
            if os.path.exists(STATS_FILE):
                with open(STATS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    today = date.today().isoformat()
                    self.total_completed = data.get(today, 0)
                    return data
            return {}
        except Exception:
            return {}

    def save_stats(self):
        try:
            self.ensure_data_dir()
            data = self.load_stats()
            today = date.today().isoformat()
            data[today] = self.total_completed
            with open(STATS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load_tasks(self):
        try:
            self.ensure_data_dir()
            if os.path.exists(TASKS_FILE):
                with open(TASKS_FILE, "r", encoding="utf-8") as f:
                    self.tasks = json.load(f)
        except Exception:
            self.tasks = []

    def save_tasks(self):
        try:
            self.ensure_data_dir()
            with open(TASKS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.tasks, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ─── Cleanup ─────────────────────────────────────────────────────────────

    def on_close(self):
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
        self.save_config()
        self.save_tasks()
        self.save_stats()
        self.root.destroy()


# ─── Canvas rounded rect shape ───────────────────────────────────────────────

def _create_rounded_rect(self, x1, y1, x2, y2, r=10, **kwargs):
    """Add rounded rectangle method to Canvas."""
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return self.create_polygon(points, smooth=True, **kwargs)

tk.Canvas.create_rounded_rect = _create_rounded_rect


# ─── Entry Point ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    root = tk.Tk()
    app = PomodoroApp(root)
    root.mainloop()
