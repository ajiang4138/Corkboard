from __future__ import annotations

import sqlite3
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk

from core import VCS_DIR_NAME, ensure_commit_schema, init_repo
from snapshot import (add_file, commit_staged, get_status, remove_file,
                          reset_file, restore_commit, get_change_diff)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class SafeCTkButton(ctk.CTkButton):
    def __init__(self, *args, **kwargs):
        initial_font = kwargs.get("font")
        self._font = initial_font if initial_font is not None else ctk.CTkFont()
        super().__init__(*args, **kwargs)
        self._sync_font_ref()

    def configure(self, require_redraw=False, **kwargs):
        result = super().configure(require_redraw=require_redraw, **kwargs)
        self._sync_font_ref()
        return result

    config = configure

    def _sync_font_ref(self) -> None:
        try:
            current_font = self.cget("font")
            if current_font is not None:
                self._font = current_font
        except Exception:
            if not hasattr(self, "_font") or self._font is None:
                self._font = ctk.CTkFont()


class GitHubDesktopLikeGUI(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Corkboard Desktop")
        self.geometry("1420x860")
        self.minsize(1180, 720)

        self.repo_path: Optional[Path] = None
        self.current_change_scope = "unstaged"
        self.selected_commit_id: Optional[str] = None
        self.commit_row_map: dict[str, str] = {}
        self.change_row_map: dict[str, tuple[str, str, str]] = {}

        self._build_shell()
        self._set_repo_state(None)
        self.refresh_all(clear_notify=True)

    # -------------------------------------------------
    # Layout
    # -------------------------------------------------
    def _build_shell(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=310, corner_radius=0, fg_color="#17191c")
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(7, weight=1)

        self.main = ctk.CTkFrame(self, corner_radius=0, fg_color="#0f1114")
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_rowconfigure(2, weight=1)
        self.main.grid_columnconfigure(0, weight=1)

        self._build_sidebar()
        self._build_topbar()
        self._build_body()

    def _build_sidebar(self) -> None:
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 10))
        brand.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            brand,
            text="Corkboard",
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color="#f5f7fb",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            brand,
            text="Desktop",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#7d8590",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        repo_card = ctk.CTkFrame(self.sidebar, corner_radius=16, fg_color="#20242a")
        repo_card.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        repo_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            repo_card,
            text="Current repository",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#8b949e",
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))

        self.repo_name_label = ctk.CTkLabel(
            repo_card,
            text="No repository selected",
            anchor="w",
            justify="left",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#f5f7fb",
        )
        self.repo_name_label.grid(row=1, column=0, sticky="ew", padx=14)

        self.repo_path_label = ctk.CTkLabel(
            repo_card,
            text="Choose a project directory to begin.",
            anchor="w",
            justify="left",
            wraplength=250,
            text_color="#8b949e",
        )
        self.repo_path_label.grid(row=2, column=0, sticky="ew", padx=14, pady=(4, 12))

        actions = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=18)
        actions.grid_columnconfigure((0, 1), weight=1)

        SafeCTkButton(
            actions,
            text="Open Repository",
            height=38,
            command=self.select_directory,
            corner_radius=12,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=(0, 10))
        SafeCTkButton(
            actions,
            text="Initialize",
            height=38,
            command=self.init_selected_repo,
            corner_radius=12,
            fg_color="#30363d",
            hover_color="#3b434c",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=(0, 10))

        self.summary_card = ctk.CTkFrame(self.sidebar, corner_radius=16, fg_color="#20242a")
        self.summary_card.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 14))
        self.summary_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.summary_card,
            text="Changes",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#8b949e",
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 8))

        self.unstaged_count = self._stat_pill(self.summary_card, "Unstaged", 0)
        self.unstaged_count.grid(row=1, column=0, sticky="ew", padx=14, pady=4)
        self.staged_count = self._stat_pill(self.summary_card, "Staged", 0)
        self.staged_count.grid(row=2, column=0, sticky="ew", padx=14, pady=4)
        self.untracked_count = self._stat_pill(self.summary_card, "Untracked", 0)
        self.untracked_count.grid(row=3, column=0, sticky="ew", padx=14, pady=(4, 14))

        commit_box = ctk.CTkFrame(self.sidebar, corner_radius=16, fg_color="#20242a")
        commit_box.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 14))
        commit_box.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            commit_box,
            text="Title",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#8b949e",
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 6))

        self.commit_title_entry = ctk.CTkEntry(
            commit_box,
            height=40,
            corner_radius=12,
            border_width=1,
            border_color="#30363d",
            fg_color="#111418",
            placeholder_text="Add me!",
        )
        self.commit_title_entry.grid(row=1, column=0, sticky="ew", padx=14)

        ctk.CTkLabel(
            commit_box,
            text="Summary",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#8b949e",
        ).grid(row=2, column=0, sticky="w", padx=14, pady=(10, 6))

        self.commit_message_entry = ctk.CTkTextbox(
            commit_box,
            height=84,
            corner_radius=12,
            border_width=1,
            border_color="#30363d",
            fg_color="#111418",
        )
        self.commit_message_entry.grid(row=3, column=0, sticky="ew", padx=14)

        SafeCTkButton(
            commit_box,
            text="Commit staged changes",
            height=40,
            corner_radius=12,
            command=self.commit_changes,
        ).grid(row=4, column=0, sticky="ew", padx=14, pady=(10, 14))

        utility_box = ctk.CTkFrame(self.sidebar, corner_radius=16, fg_color="#20242a")
        utility_box.grid(row=5, column=0, sticky="ew", padx=18)
        utility_box.grid_columnconfigure((0, 1), weight=1)

        SafeCTkButton(
            utility_box,
            text="Refresh",
            height=36,
            corner_radius=12,
            command=self.refresh_all,
            fg_color="#30363d",
            hover_color="#3b434c",
        ).grid(row=0, column=0, sticky="ew", padx=(14, 6), pady=14)

        SafeCTkButton(
            utility_box,
            text="Restore commit",
            height=36,
            corner_radius=12,
            command=self.restore_selected_commit,
            fg_color="#30363d",
            hover_color="#3b434c",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 14), pady=14)

        footer = ctk.CTkLabel(
            self.sidebar,
            text="Built on your Corkboard backend",
            text_color="#6e7681",
            font=ctk.CTkFont(size=12),
        )
        footer.grid(row=8, column=0, sticky="sw", padx=18, pady=16)

    def _stat_pill(self, parent, label: str, value: int) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(parent, corner_radius=12, fg_color="#15181d")
        frame.grid_columnconfigure(0, weight=1)
        title = ctk.CTkLabel(frame, text=label, text_color="#c9d1d9")
        title.grid(row=0, column=0, sticky="w", padx=12, pady=10)
        value_label = ctk.CTkLabel(
            frame,
            text=str(value),
            width=30,
            corner_radius=999,
            fg_color="#2f81f7",
            text_color="white",
            font=ctk.CTkFont(weight="bold"),
        )
        value_label.grid(row=0, column=1, sticky="e", padx=12)
        frame.value_label = value_label  # type: ignore[attr-defined]
        return frame

    def _build_topbar(self) -> None:
        topbar = ctk.CTkFrame(self.main, height=72, fg_color="#161b22", corner_radius=0)
        topbar.grid(row=0, column=0, sticky="ew")
        topbar.grid_columnconfigure(0, weight=1)

        self.page_title = ctk.CTkLabel(
            topbar,
            text="Changes",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color="#f5f7fb",
        )
        self.page_title.grid(row=0, column=0, sticky="w", padx=22, pady=(14, 0))

        self.page_subtitle = ctk.CTkLabel(
            topbar,
            text="Review local changes and commit snapshots.",
            text_color="#8b949e",
        )
        self.page_subtitle.grid(row=1, column=0, sticky="w", padx=22, pady=(0, 14))

    def _build_body(self) -> None:
        switcher = ctk.CTkFrame(self.main, fg_color="#0f1114")
        switcher.grid(row=1, column=0, sticky="ew", padx=18, pady=(18, 10))
        switcher.grid_columnconfigure((0, 1), weight=1)

        self.view_selector = ctk.CTkSegmentedButton(
            switcher,
            values=["Changes", "History"],
            command=self.switch_view,
            height=36,
        )
        self.view_selector.grid(row=0, column=0, sticky="w")
        self.view_selector.set("Changes")

        self.body_stack = ctk.CTkFrame(self.main, fg_color="#0f1114")
        self.body_stack.grid(row=2, column=0, sticky="nsew", padx=18, pady=(0, 18))
        self.body_stack.grid_rowconfigure(0, weight=1)
        self.body_stack.grid_columnconfigure(0, weight=1)

        self.changes_view = ctk.CTkFrame(self.body_stack, fg_color="#0f1114")
        self.history_view = ctk.CTkFrame(self.body_stack, fg_color="#0f1114")
        for frame in (self.changes_view, self.history_view):
            frame.grid(row=0, column=0, sticky="nsew")

        self._build_changes_view()
        self._build_history_view()
        self.changes_view.tkraise()

    def _build_changes_view(self) -> None:
        self.changes_view.grid_columnconfigure(0, weight=3)
        self.changes_view.grid_columnconfigure(1, weight=4)
        self.changes_view.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(self.changes_view, corner_radius=16, fg_color="#161b22")
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        toolbar.grid_columnconfigure(0, weight=1)

        self.change_scope = ctk.CTkSegmentedButton(
            toolbar,
            values=["Unstaged", "Staged"],
            command=self.on_change_scope_changed,
            height=34,
        )
        self.change_scope.grid(row=0, column=0, sticky="w", padx=14, pady=14)
        self.change_scope.set("Unstaged")

        self.stage_action_button = SafeCTkButton(
            toolbar,
            text="Stage selected",
            width=140,
            height=34,
            corner_radius=10,
            command=self.toggle_selected_change,
        )
        self.stage_action_button.grid(row=0, column=1, sticky="e", padx=(0, 14), pady=14)

        left_card = ctk.CTkFrame(self.changes_view, corner_radius=18, fg_color="#161b22")
        left_card.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        left_card.grid_rowconfigure(1, weight=1)
        left_card.grid_columnconfigure(0, weight=1)

        self.change_list_title = ctk.CTkLabel(
            left_card,
            text="Changed files",
            font=ctk.CTkFont(size=18, weight="bold"),
        )
        self.change_list_title.grid(row=0, column=0, sticky="w", padx=16, pady=(14, 8))

        self.change_list = ctk.CTkScrollableFrame(left_card, corner_radius=12, fg_color="#111418")
        self.change_list.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        self.change_list.grid_columnconfigure(0, weight=1)

        right_card = ctk.CTkFrame(self.changes_view, corner_radius=18, fg_color="#161b22")
        right_card.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        right_card.grid_rowconfigure(2, weight=1)
        right_card.grid_columnconfigure(0, weight=1)

        self.selection_title = ctk.CTkLabel(
            right_card,
            text="No file selected",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="#f5f7fb",
        )
        self.selection_title.grid(row=0, column=0, sticky="w", padx=18, pady=(16, 4))

        self.selection_subtitle = ctk.CTkLabel(
            right_card,
            text="Choose a file from the list to inspect its status.",
            justify="left",
            anchor="w",
            text_color="#8b949e",
        )
        self.selection_subtitle.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))

        self.selection_detail = ctk.CTkTextbox(
            right_card,
            corner_radius=12,
            border_width=1,
            border_color="#30363d",
            fg_color="#111418",
        )
        self.selection_detail.grid(row=2, column=0, sticky="nsew", padx=18, pady=(0, 18))
        self.selection_detail.insert("1.0", "Select a file to inspect its diff.")
        self.selection_detail.configure(state="disabled")

    def _build_history_view(self) -> None:
        self.history_view.grid_columnconfigure(0, weight=3)
        self.history_view.grid_columnconfigure(1, weight=4)
        self.history_view.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self.history_view, corner_radius=18, fg_color="#161b22")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            left,
            text="History",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 8))

        self.commit_list = ctk.CTkScrollableFrame(left, corner_radius=12, fg_color="#111418")
        self.commit_list.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        self.commit_list.grid_columnconfigure(0, weight=1)

        right = ctk.CTkFrame(self.history_view, corner_radius=18, fg_color="#161b22")
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.grid_rowconfigure(3, weight=1)
        right.grid_columnconfigure(0, weight=1)

        self.commit_detail_title = ctk.CTkLabel(
            right,
            text="Select a commit",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="#f5f7fb",
        )
        self.commit_detail_title.grid(row=0, column=0, sticky="w", padx=18, pady=(16, 4))

        self.commit_meta_label = ctk.CTkLabel(
            right,
            text="Commit metadata will show up here.",
            justify="left",
            anchor="w",
            text_color="#8b949e",
        )
        self.commit_meta_label.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))

        SafeCTkButton(
            right,
            text="Restore selected commit",
            height=36,
            corner_radius=12,
            command=self.restore_selected_commit,
        ).grid(row=2, column=0, sticky="w", padx=18, pady=(0, 12))

        self.commit_changes_box = ctk.CTkTextbox(
            right,
            corner_radius=12,
            border_width=1,
            border_color="#30363d",
            fg_color="#111418",
        )
        self.commit_changes_box.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 18))
        self.commit_changes_box.insert("1.0", "Changed files for the selected commit will appear here.")
        self.commit_changes_box.configure(state="disabled")

    # -------------------------------------------------
    # Repo state
    # -------------------------------------------------
    def select_directory(self) -> None:
        selected = filedialog.askdirectory(title="Select a project directory")
        if not selected:
            return

        self._set_repo_state(Path(selected).resolve())
        self.refresh_all(clear_notify=False)

    def init_selected_repo(self) -> None:
        if self.repo_path is None:
            messagebox.showinfo("Initialize Repository", "Select a directory first.")
            return

        try:
            message = init_repo(str(self.repo_path))
            messagebox.showinfo("Initialize Repository", message)
            ensure_commit_schema(str(self.repo_path))
            self.refresh_all(clear_notify=False)
        except Exception as exc:
            messagebox.showerror("Initialize Repository", str(exc))

    def _set_repo_state(self, path: Optional[Path]) -> None:
        self.repo_path = path
        if path is None:
            self.repo_name_label.configure(text="No repository selected")
            self.repo_path_label.configure(text="Choose a project directory to begin.")
        else:
            self.repo_name_label.configure(text=path.name)
            self.repo_path_label.configure(text=str(path))

    def _repo_ready(self, *, notify: bool = True) -> bool:
        if self.repo_path is None:
            if notify:
                messagebox.showinfo("Corkboard", "Select a directory first.")
            return False

        db_path = self.repo_path / VCS_DIR_NAME / "index.db"
        if not db_path.exists():
            if notify:
                messagebox.showinfo(
                    "Corkboard",
                    "This directory is not initialized as a Corkboard repository yet.",
                )
            return False

        ensure_commit_schema(str(self.repo_path))
        return True

    # -------------------------------------------------
    # View switching
    # -------------------------------------------------
    def switch_view(self, value: str) -> None:
        if value == "History":
            self.page_title.configure(text="History")
            self.page_subtitle.configure(text="Browse commits and restore earlier snapshots.")
            self.history_view.tkraise()
        else:
            self.page_title.configure(text="Changes")
            self.page_subtitle.configure(text="Review local changes and prepare a commit with a required title.")
            self.changes_view.tkraise()

    def on_change_scope_changed(self, value: str) -> None:
        self.current_change_scope = value.lower()
        self.stage_action_button.configure(
            text="Unstage selected" if self.current_change_scope == "staged" else "Stage selected"
        )
        self.refresh_status(notify=False)

    # -------------------------------------------------
    # Refresh
    # -------------------------------------------------
    def refresh_all(self, clear_notify: bool = False) -> None:
        notify = not clear_notify
        if not self._repo_ready(notify=notify):
            self._update_counts(0, 0, 0)
            self._populate_change_list([])
            self._populate_commit_list([])
            self._set_selection_state(None)
            self._set_commit_detail(None)
            return

        self.refresh_status(notify=False)
        self.refresh_history(notify=False)

    def refresh_status(self, *, notify: bool = False) -> None:
        if not self._repo_ready(notify=notify):
            self._update_counts(0, 0, 0)
            self._populate_change_list([])
            self._set_selection_state(None)
            return

        try:
            status = get_status(str(self.repo_path))
        except Exception as exc:
            messagebox.showerror("Status", str(exc))
            return

        unstaged = [("unstaged", change, path) for change, path in status["unstaged"]]
        staged = [("staged", change, path) for change, path in status["staged"]]
        untracked = [("untracked", "new file", path) for path in status["untracked"]]

        self._update_counts(len(unstaged), len(staged), len(untracked))

        visible_rows = staged if self.current_change_scope == "staged" else (unstaged + untracked)
        self._populate_change_list(visible_rows)

    def refresh_history(self, *, notify: bool = False) -> None:
        if not self._repo_ready(notify=notify):
            self._populate_commit_list([])
            self._set_commit_detail(None)
            return

        try:
            commits = self._get_commit_history()
        except Exception as exc:
            messagebox.showerror("Commit History", str(exc))
            return

        self._populate_commit_list(commits)
        if self.selected_commit_id:
            try:
                self._load_commit_detail(self.selected_commit_id)
            except Exception:
                self._set_commit_detail(None)

    # -------------------------------------------------
    # Change interactions
    # -------------------------------------------------
    def _populate_change_list(self, rows: list[tuple[str, str, str]]) -> None:
        for widget in self.change_list.winfo_children():
            widget.destroy()

        self.change_row_map.clear()

        if not rows:
            ctk.CTkLabel(
                self.change_list,
                text="Nothing to show here yet.",
                text_color="#8b949e",
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=12)
            return

        for idx, (row_kind, change, path) in enumerate(rows):
            row_id = f"row-{idx}"
            self.change_row_map[row_id] = (row_kind, change, path)

            card = ctk.CTkFrame(self.change_list, corner_radius=12, fg_color="#161b22")
            card.grid(row=idx, column=0, sticky="ew", padx=6, pady=5)
            card.grid_columnconfigure(1, weight=1)

            badge = ctk.CTkLabel(
                card,
                text=change,
                width=90,
                corner_radius=999,
                fg_color="#30363d",
                text_color="#f5f7fb",
                font=ctk.CTkFont(size=11, weight="bold"),
            )
            badge.grid(row=0, column=0, sticky="w", padx=(12, 10), pady=12)

            button = SafeCTkButton(
                card,
                text=path,
                anchor="w",
                fg_color="transparent",
                hover_color="#21262d",
                text_color="#c9d1d9",
                font=ctk.CTkFont(size=13),
                corner_radius=8,
                command=lambda rid=row_id: self._select_change_row(rid),
            )
            button.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=8)

    def _select_change_row(self, row_id: str) -> None:
        row_kind, change, path = self.change_row_map[row_id]
        self._set_selection_state((row_kind, change, path))

    def _set_selection_state(self, row: Optional[tuple[str, str, str]]) -> None:
        self.selection_detail.configure(state="normal")
        self.selection_detail.delete("1.0", "end")

        if row is None:
            self.selection_title.configure(text="No file selected")
            self.selection_subtitle.configure(text="Choose a file from the list to inspect its status.")
            self.selection_detail.insert("1.0", "Select a file to inspect its diff.")
        else:
            row_kind, change, path = row
            action_text = "Unstage" if self.current_change_scope == "staged" else "Stage"
            self.selection_title.configure(text=path)
            self.selection_subtitle.configure(
                text=f"Status: {change}  •  Scope: {row_kind.title()}"
            )
            try:
                diff_text = get_change_diff(str(self.repo_path), path, row_kind)
            except Exception as exc:
                diff_text = f"Unable to build diff: {exc}"

            self.selection_detail.insert(
                "1.0",
                f"File: {path}\n"
                f"Change type: {change}\n"
                f"Source: {row_kind}\n\n"
                f"Available action:\n- {action_text} this file\n\n"
                f"Diff:\n{diff_text}\n"
            )

        self.selection_detail.configure(state="disabled")

    def toggle_selected_change(self) -> None:
        if not self._repo_ready():
            return

        title = self.selection_title.cget("text")
        if title == "No file selected":
            messagebox.showinfo("Changes", "Select a file first.")
            return

        path = title
        subtitle = self.selection_subtitle.cget("text").lower()

        try:
            if self.current_change_scope == "staged":
                message = reset_file(str(self.repo_path), path)
            else:
                if "status: deleted" in subtitle:
                    message = remove_file(str(self.repo_path), path)
                else:
                    message = add_file(str(self.repo_path), path)

            self.refresh_status(notify=False)
            messagebox.showinfo("Changes", message)
        except Exception as exc:
            messagebox.showerror("Changes", str(exc))

    def commit_changes(self) -> None:
        if not self._repo_ready():
            return

        title = self.commit_title_entry.get().strip()
        message = self.commit_message_entry.get("1.0", "end").strip()
        try:
            commit_id = commit_staged(str(self.repo_path), title, message)
            self.commit_title_entry.delete(0, "end")
            self.commit_message_entry.delete("1.0", "end")
            self.selected_commit_id = commit_id
            self.refresh_all(clear_notify=False)
            self.view_selector.set("History")
            self.switch_view("History")
            messagebox.showinfo("Commit", f"Created commit {commit_id[:12]}")
        except Exception as exc:
            messagebox.showerror("Commit", str(exc))

    # -------------------------------------------------
    # Commit interactions
    # -------------------------------------------------
    def _populate_commit_list(self, commits: list[dict[str, Optional[str]]]) -> None:
        for widget in self.commit_list.winfo_children():
            widget.destroy()

        self.commit_row_map.clear()

        if not commits:
            ctk.CTkLabel(
                self.commit_list,
                text="No commits yet.",
                text_color="#8b949e",
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=12)
            return

        for idx, commit in enumerate(commits):
            commit_id = commit["id"]
            assert commit_id is not None
            self.commit_row_map[commit_id] = commit_id

            card = ctk.CTkFrame(self.commit_list, corner_radius=12, fg_color="#161b22")
            card.grid(row=idx, column=0, sticky="ew", padx=6, pady=5)
            card.grid_columnconfigure(0, weight=1)

            btn = SafeCTkButton(
                card,
                text=f"{commit['title']}\n{commit['short_id']}  •  {commit['timestamp']}",
                anchor="w",
                height=62,
                fg_color="transparent",
                hover_color="#21262d",
                corner_radius=10,
                command=lambda cid=commit_id: self._load_commit_detail(cid),
            )
            btn.grid(row=0, column=0, sticky="ew", padx=8, pady=8)

    def _load_commit_detail(self, commit_id: str) -> None:
        if not self._repo_ready(notify=False):
            self._set_commit_detail(None)
            return

        try:
            commit = self._get_commit_by_id(commit_id)
            changes = self._get_commit_changes(commit_id)
        except Exception as exc:
            messagebox.showerror("Commit Details", str(exc))
            return

        self.selected_commit_id = commit_id
        self._set_commit_detail((commit, changes))

    def _set_commit_detail(self, data) -> None:
        self.commit_changes_box.configure(state="normal")
        self.commit_changes_box.delete("1.0", "end")

        if data is None:
            self.commit_detail_title.configure(text="Select a commit")
            self.commit_meta_label.configure(text="Commit metadata will show up here.")
            self.commit_changes_box.insert("1.0", "Changed files for the selected commit will appear here.")
            self.commit_changes_box.configure(state="disabled")
            return

        commit, changes = data
        parent = commit["parent_id"] or "<none>"
        commit_message = (commit.get("message") or "").strip()

        self.commit_detail_title.configure(text=f"{commit['title']}")
        self.commit_meta_label.configure(
            text=(
                f"Commit: {commit['id'][:12]}\n"
                f"Timestamp: {commit['timestamp']}\n"
                f"Parent: {parent[:12] if parent != '<none>' else parent}\n\n"
                f"Message:\n{commit_message if commit_message else '(no message)'}"
            )
        )

        if not changes:
            self.commit_changes_box.insert("1.0", "No file-level changes recorded for this commit.")
        else:
            lines = [f"{change:<10}  {path}" for change, path in changes]
            self.commit_changes_box.insert("1.0", "\n".join(lines))

        self.commit_changes_box.configure(state="disabled")

    def restore_selected_commit(self) -> None:
        if not self._repo_ready():
            return

        if not self.selected_commit_id:
            messagebox.showinfo("Restore Commit", "Select a commit first.")
            return

        confirmed = messagebox.askyesno(
            "Restore Commit",
            "This will rewrite tracked files in the working directory to match the selected commit.\n\n"
            "Untracked files are preserved, and staged changes will be cleared.\n\nContinue?",
        )
        if not confirmed:
            return

        try:
            message = restore_commit(str(self.repo_path), self.selected_commit_id)
            self.refresh_all(clear_notify=False)
            messagebox.showinfo("Restore Commit", message)
        except Exception as exc:
            messagebox.showerror("Restore Commit", str(exc))

    # -------------------------------------------------
    # SQLite helpers
    # -------------------------------------------------
    def _db_path(self) -> Path:
        assert self.repo_path is not None
        return self.repo_path / VCS_DIR_NAME / "index.db"

    def _get_commit_columns(self, conn: Optional[sqlite3.Connection] = None) -> set[str]:
        owns_connection = conn is None
        connection = conn or sqlite3.connect(self._db_path())
        try:
            cursor = connection.cursor()
            cursor.execute("PRAGMA table_info(commits)")
            return {row[1] for row in cursor.fetchall()}
        finally:
            if owns_connection:
                connection.close()

    def _get_commit_history(self) -> list[dict[str, Optional[str]]]:
        commit_columns = self._get_commit_columns()
        title_expr = "title" if "title" in commit_columns else "message"
        message_expr = "message" if "title" in commit_columns else "NULL"
        query = f"""
            SELECT id, {title_expr}, {message_expr}, timestamp, parent_id
            FROM commits
            ORDER BY timestamp DESC, rowid DESC
        """
        with sqlite3.connect(self._db_path()) as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            rows = cursor.fetchall()

        history = []
        for commit_id, title, message, timestamp, parent_id in rows:
            history.append(
                {
                    "id": commit_id,
                    "short_id": commit_id[:12],
                    "title": title,
                    "message": message,
                    "timestamp": timestamp,
                    "parent_id": parent_id,
                }
            )
        return history

    def _get_commit_by_id(self, commit_id: str) -> dict[str, Optional[str]]:
        with sqlite3.connect(self._db_path()) as conn:
            cursor = conn.cursor()
            commit_columns = self._get_commit_columns(conn)
            title_expr = "title" if "title" in commit_columns else "message"
            message_expr = "message" if "title" in commit_columns else "NULL"
            cursor.execute(
                f"SELECT id, {title_expr}, {message_expr}, timestamp, parent_id FROM commits WHERE id = ?",
                (commit_id,),
            )
            row = cursor.fetchone()

        if row is None:
            raise ValueError(f"Commit {commit_id} not found.")

        return {
            "id": row[0],
            "title": row[1],
            "message": row[2],
            "timestamp": row[3],
            "parent_id": row[4],
        }

    def _get_snapshot_for_commit(self, commit_id: Optional[str]) -> dict[str, str]:
        if not commit_id:
            return {}

        with sqlite3.connect(self._db_path()) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT file_path, blob_hash FROM tree WHERE commit_id = ?",
                (commit_id,),
            )
            rows = cursor.fetchall()

        return {file_path: blob_hash for file_path, blob_hash in rows}

    def _get_commit_changes(self, commit_id: str) -> list[tuple[str, str]]:
        commit = self._get_commit_by_id(commit_id)
        current_snapshot = self._get_snapshot_for_commit(commit_id)
        parent_snapshot = self._get_snapshot_for_commit(commit["parent_id"])

        changes: list[tuple[str, str]] = []
        all_paths = sorted(set(parent_snapshot) | set(current_snapshot))

        for path in all_paths:
            in_parent = path in parent_snapshot
            in_current = path in current_snapshot

            if not in_parent and in_current:
                changes.append(("new file", path))
            elif in_parent and not in_current:
                changes.append(("deleted", path))
            elif in_parent and in_current and parent_snapshot[path] != current_snapshot[path]:
                changes.append(("modified", path))

        return changes

    def _update_counts(self, unstaged: int, staged: int, untracked: int) -> None:
        self.unstaged_count.value_label.configure(text=str(unstaged))  # type: ignore[attr-defined]
        self.staged_count.value_label.configure(text=str(staged))  # type: ignore[attr-defined]
        self.untracked_count.value_label.configure(text=str(untracked))  # type: ignore[attr-defined]


if __name__ == "__main__":
    app = GitHubDesktopLikeGUI()
    app.mainloop()
