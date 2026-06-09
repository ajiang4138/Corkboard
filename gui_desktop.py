"""
GitHub Desktop-inspired Git Client UI using customtkinter.
A comprehensive desktop application with clean, minimal, developer-focused design.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional, Literal, Any
import customtkinter as ctk

from core import VCS_DIR_NAME, ensure_commit_schema, init_repo
from snapshot import (
    add_file, commit_staged, get_status, remove_file,
    reset_file, restore_commit, get_change_diff
)

# Configuration & Theme

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Color Palette
COLORS = {
    # Backgrounds
    "bg_primary": "#0d1117",       # Main background
    "bg_secondary": "#161b22",     # Secondary background
    "bg_tertiary": "#21262d",      # Tertiary background
    "bg_hover": "#30363d",         # Hover state
    
    # Text
    "text_primary": "#f0f6fc",     # Primary text
    "text_secondary": "#c9d1d9",   # Secondary text
    "text_muted": "#8b949e",       # Muted text
    
    # Accents
    "accent": "#1f6feb",           # GitHub blue
    "accent_hover": "#388bfd",     # GitHub blue hover
    "success": "#3fb950",          # Success green
    "danger": "#da3633",           # Danger red
    "warning": "#d29922",          # Warning orange
    
    # Borders
    "border": "#30363d",           # Border color
}

# Custom Widgets

class SafeCTkButton(ctk.CTkButton):
    """Button that safely manages font references."""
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


class StatusBadge(ctk.CTkLabel):
    """Visual badge for file status (M, A, D, etc.)."""
    def __init__(self, parent, status_text: str, **kwargs):
        status_colors = {
            "M": "#1f6feb",  # Blue for Modified
            "A": "#3fb950",  # Green for Added
            "D": "#da3633",  # Red for Deleted
            "R": "#d29922",  # Orange for Renamed
            "U": "#d29922",  # Orange for Untracked
        }
        color = status_colors.get(status_text, "#8b949e")
        super().__init__(
            parent,
            text=status_text,
            width=28,
            height=28,
            corner_radius=14,
            fg_color=color,
            text_color="white",
            font=ctk.CTkFont(size=11, weight="bold"),
            **kwargs
        )


class DiffLineViewer(ctk.CTkTextbox):
    """Specialized textbox for displaying diffs with syntax highlighting."""
    def __init__(self, parent, **kwargs):
        super().__init__(
            parent,
            corner_radius=8,
            border_width=1,
            border_color=COLORS["border"],
            fg_color=COLORS["bg_primary"],
            text_color=COLORS["text_secondary"],
            font=ctk.CTkFont(family="Courier", size=11),
            **kwargs
        )
        self.configure(state="disabled")
    
    def set_diff_content(self, diff_text: str) -> None:
        """Set diff content with proper formatting."""
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.insert("1.0", diff_text)
        self.configure(state="disabled")


class FileListItem(ctk.CTkFrame):
    """File item for changes with staging checkbox."""
    def __init__(self, parent, filename: str, status: str, status_badge: str,
                 is_staged: bool = False, on_select=None, on_toggle_stage=None, **kwargs):
        super().__init__(
            parent,
            corner_radius=8,
            fg_color=COLORS["bg_secondary"],
        )
        self.grid_columnconfigure(1, weight=1)
        self.on_select = on_select
        self.on_toggle_stage = on_toggle_stage
        self.is_staged = is_staged
        self.filename = filename
        
        # Checkbox for staging toggle
        self.checkbox = ctk.CTkCheckBox(
            self,
            text="",
            checkbox_width=24,
            checkbox_height=24,
            fg_color=COLORS["accent"],
            border_color=COLORS["border"],
            checkmark_color="white",
            command=self._on_checkbox_toggled,
        )
        if is_staged:
            self.checkbox.select()
        else:
            self.checkbox.deselect()
        self.checkbox.grid(row=0, column=0, padx=8, pady=10)
        
        # File info
        info_frame = ctk.CTkFrame(self, fg_color="transparent")
        info_frame.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=10)
        info_frame.grid_columnconfigure(0, weight=1)
        info_frame.grid_rowconfigure(0, weight=1)
        
        filename_label = ctk.CTkLabel(
            info_frame,
            text=filename,
            anchor="w",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        filename_label.grid(row=0, column=0, sticky="w")

        # Right-aligned status indicator
        status_frame = ctk.CTkFrame(self, fg_color="transparent")
        status_frame.grid(row=0, column=2, sticky="e", padx=(0, 12), pady=10)
        StatusBadge(status_frame, status_badge).grid(row=0, column=0, sticky="e")
        
        # Bind click event for the text block
        info_frame.bind("<Button-1>", lambda e: self.on_select() if self.on_select else None)
        filename_label.bind("<Button-1>", lambda e: self.on_select() if self.on_select else None)
    
    def _on_checkbox_toggled(self):
        """Handle checkbox toggle."""
        self.is_staged = self.checkbox.get()
        if self.on_toggle_stage:
            self.on_toggle_stage(self.filename, self.is_staged)


class CommitListItem(ctk.CTkFrame):
    """Commit item for history list."""
    def __init__(self, parent, commit_id: str, title: str, author: str,
                 timestamp: str, on_select=None, **kwargs):
        super().__init__(
            parent,
            corner_radius=8,
            fg_color=COLORS["bg_secondary"],
        )
        self.grid_columnconfigure(0, weight=1)
        self.on_select = on_select
        
        # Author avatar placeholder
        avatar = ctk.CTkLabel(
            self,
            text=author[0].upper(),
            width=40,
            height=40,
            corner_radius=20,
            fg_color=COLORS["accent"],
            text_color="white",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        avatar.grid(row=0, column=0, padx=12, pady=10, sticky="w")
        
        # Commit info
        info_frame = ctk.CTkFrame(self, fg_color="transparent")
        info_frame.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=10)
        info_frame.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            info_frame,
            text=title,
            anchor="w",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="ew")
        
        ctk.CTkLabel(
            info_frame,
            text=f"{author} • {commit_id[:12]} • {timestamp}",
            anchor="w",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=10),
        ).grid(row=1, column=0, sticky="ew")
        
        # Bind click event
        self.bind("<Button-1>", lambda e: self.on_select() if self.on_select else None)


class DialogBase(ctk.CTkToplevel):
    """Base class for dialogs and modals."""
    def __init__(self, parent, title: str, width: int = 500, height: int = 400):
        super().__init__(parent)
        self.geometry(f"{width}x{height}")
        self.title(title)
        self.resizable(False, False)
        
        # Center on parent
        self.update_idletasks()
        parent_x = parent.winfo_x()
        parent_y = parent.winfo_y()
        parent_w = parent.winfo_width()
        parent_h = parent.winfo_height()
        dialog_w = self.winfo_width()
        dialog_h = self.winfo_height()
        x = parent_x + (parent_w - dialog_w) // 2
        y = parent_y + (parent_h - dialog_h) // 2
        self.geometry(f"{dialog_w}x{dialog_h}+{x}+{y}")

# Main Application

class GitHubDesktopApp(ctk.CTk):
    """Main GitHub Desktop-inspired Git client application."""
    
    def __init__(self) -> None:
        super().__init__()
        self.title("Corkboard Desktop")
        self.geometry("1600x900")
        self.minsize(1200, 720)
        
        # State
        self.repo_path: Optional[Path] = None
        self.current_view = "changes"
        self.current_branch = "main"
        self.selected_file: Optional[str] = None
        self.selected_commit: Optional[str] = None
        self.staged_files: set[str] = set()
        self.ahead_count = 0
        self.behind_count = 0
        self.last_fetch_time = None
        self.change_row_map: dict[str, tuple[str, str, str]] = {}
        self.commit_row_map: dict[str, str] = {}
        
        # Build UI
        self._build_shell()
        self._refresh_all()
    
    def _build_shell(self) -> None:
        """Build the main shell layout."""
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        # Sidebar
        self.sidebar = ctk.CTkFrame(self, width=280, corner_radius=0, fg_color=COLORS["bg_secondary"])
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_rowconfigure(5, weight=1)
        
        # Top bar
        self.topbar = ctk.CTkFrame(self, height=50, corner_radius=0, fg_color=COLORS["bg_secondary"])
        self.topbar.grid(row=0, column=1, sticky="ew")
        self._build_topbar()
        
        # Main content
        self.main_container = ctk.CTkFrame(self, fg_color=COLORS["bg_primary"])
        self.main_container.grid(row=1, column=1, sticky="nsew", padx=16, pady=16)
        self.main_container.grid_columnconfigure(0, weight=1)
        self.main_container.grid_rowconfigure(0, weight=1)
        
        self._build_sidebar()
        self._build_main_content()
    
    def _build_topbar(self) -> None:
        """Build the top application bar."""
        self.topbar.grid_columnconfigure(0, weight=1)
        
        # Repository selector
        repo_frame = ctk.CTkFrame(self.topbar, fg_color="transparent")
        repo_frame.grid(row=0, column=0, sticky="w", padx=16, pady=(8, 8))
        
        ctk.CTkLabel(
            repo_frame,
            text="Repository:",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=11),
        ).pack(side="left", padx=(0, 6))
        
        self.repo_button = SafeCTkButton(
            repo_frame,
            text="No repository",
            width=200,
            height=28,
            corner_radius=6,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            command=self.select_repository,
        )
        self.repo_button.pack(side="left")
    
    def _build_sidebar(self) -> None:
        """Build the left sidebar."""
        # Header
        header = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 12))
        header.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            header,
            text="Corkboard",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")
        
        ctk.CTkLabel(
            header,
            text="Desktop",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=14),
        ).grid(row=1, column=0, sticky="w")
        
        # Navigation
        nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_frame.grid(row=1, column=0, sticky="ew", padx=8, pady=(8, 16))
        nav_frame.grid_columnconfigure((0, 1), weight=1)
        
        self.nav_changes_btn = SafeCTkButton(
            nav_frame,
            text="Changes",
            height=36,
            corner_radius=8,
            fg_color=COLORS["accent"],
            command=lambda: self.switch_view("changes"),
        )
        self.nav_changes_btn.grid(row=0, column=0, sticky="ew", padx=(8, 4))
        
        self.nav_history_btn = SafeCTkButton(
            nav_frame,
            text="History",
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            command=lambda: self.switch_view("history"),
        )
        self.nav_history_btn.grid(row=0, column=1, sticky="ew", padx=(4, 8))
        
        # Repository status
        status_card = ctk.CTkFrame(self.sidebar, corner_radius=12, fg_color=COLORS["bg_tertiary"])
        status_card.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 16))
        status_card.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            status_card,
            text="Repository Status",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=11, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 8))
        
        self.status_unstaged_label = ctk.CTkLabel(
            status_card,
            text="0 unstaged changes",
            text_color=COLORS["text_secondary"],
            font=ctk.CTkFont(size=11),
        )
        self.status_unstaged_label.grid(row=1, column=0, sticky="w", padx=12, pady=2)
        
        self.status_staged_label = ctk.CTkLabel(
            status_card,
            text="0 staged changes",
            text_color=COLORS["text_secondary"],
            font=ctk.CTkFont(size=11),
        )
        self.status_staged_label.grid(row=2, column=0, sticky="w", padx=12, pady=2)
        
        self.status_ahead_label = ctk.CTkLabel(
            status_card,
            text="0 commits ahead",
            text_color=COLORS["text_secondary"],
            font=ctk.CTkFont(size=11),
        )
        self.status_ahead_label.grid(row=3, column=0, sticky="w", padx=12, pady=(2, 10))
        
        # Commit form
        commit_card = ctk.CTkFrame(self.sidebar, corner_radius=12, fg_color=COLORS["bg_tertiary"])
        commit_card.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 16))
        commit_card.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            commit_card,
            text="Summary",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=11, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 6))
        
        self.commit_summary_entry = ctk.CTkEntry(
            commit_card,
            placeholder_text="Summary",
            height=36,
            corner_radius=6,
            border_width=1,
            border_color=COLORS["border"],
            fg_color=COLORS["bg_primary"],
        )
        self.commit_summary_entry.grid(row=1, column=0, sticky="ew", padx=12)
        
        ctk.CTkLabel(
            commit_card,
            text="Description",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=11, weight="bold"),
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(8, 6))
        
        self.commit_description_text = ctk.CTkTextbox(
            commit_card,
            height=80,
            corner_radius=6,
            border_width=1,
            border_color=COLORS["border"],
            fg_color=COLORS["bg_primary"],
        )
        self.commit_description_text.grid(row=3, column=0, sticky="ew", padx=12)
        
        SafeCTkButton(
            commit_card,
            text="Commit to main",
            height=36,
            corner_radius=6,
            command=self.on_commit_clicked,
        ).grid(row=4, column=0, sticky="ew", padx=12, pady=(8, 12))
        
        # File actions
        actions_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        actions_frame.grid(row=4, column=0, sticky="ew", padx=8, pady=(0, 16))
        actions_frame.grid_columnconfigure((0, 1), weight=1)
        
        SafeCTkButton(
            actions_frame,
            text="Open",
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            command=self.select_repository,
        ).grid(row=0, column=0, sticky="ew", padx=(8, 4))
        
        SafeCTkButton(
            actions_frame,
            text="Refresh",
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            command=self._refresh_all,
        ).grid(row=0, column=1, sticky="ew", padx=(4, 8))
        
        # Footer
        footer = ctk.CTkLabel(
            self.sidebar,
            text="v1.0 • Built with Corkboard",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=9),
        )
        footer.grid(row=6, column=0, sticky="sw", padx=16, pady=16)
    
    def _build_main_content(self) -> None:
        """Build the main content area."""
        # Create views
        self.changes_view = self._build_changes_view()
        self.history_view = self._build_history_view()
        
        self.changes_view.grid(row=0, column=0, sticky="nsew")
        self.history_view.grid(row=0, column=0, sticky="nsew")
        
        # Show changes by default
        self.changes_view.tkraise()
    
    def _build_changes_view(self) -> ctk.CTkFrame:
        """Build the changes/status view."""
        frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_columnconfigure(1, weight=2)
        frame.grid_rowconfigure(1, weight=1)
        
        # Header
        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            header,
            text="Changes",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")
        
        ctk.CTkLabel(
            header,
            text="Review local changes and prepare commits.",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=12),
        ).grid(row=1, column=0, sticky="w")
        
        # Left panel - file list
        left_panel = ctk.CTkFrame(frame, corner_radius=12, fg_color=COLORS["bg_secondary"])
        left_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            left_panel,
            text="Changed Files",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(16, 8))
        
        # File list
        self.changes_file_list = ctk.CTkScrollableFrame(
            left_panel,
            corner_radius=8,
            fg_color=COLORS["bg_primary"],
        )
        self.changes_file_list.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self.changes_file_list.grid_columnconfigure(0, weight=1)
        
        # Default empty message
        ctk.CTkLabel(
            self.changes_file_list,
            text="No files to show",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=0, sticky="w", padx=10, pady=12)
        
        # Right panel - diff viewer
        right_panel = ctk.CTkFrame(frame, corner_radius=12, fg_color=COLORS["bg_secondary"])
        right_panel.grid(row=1, column=1, sticky="nsew", padx=(12, 0))
        right_panel.grid_rowconfigure(2, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            right_panel,
            text="Diff View",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(16, 8))
        
        # Diff options
        options_frame = ctk.CTkFrame(right_panel, fg_color="transparent")
        options_frame.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 12))
        options_frame.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            options_frame,
            text="Split view • Line numbers • Code folding",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=10),
        ).grid(row=0, column=0, sticky="w")
        
        # Diff content
        self.changes_diff_viewer = DiffLineViewer(right_panel)
        self.changes_diff_viewer.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 16))
        
        # Default diff message
        self.changes_diff_viewer.configure(state="normal")
        self.changes_diff_viewer.delete("1.0", "end")
        self.changes_diff_viewer.insert("1.0", "Select a file to view changes.\n\n" + 
                                        "The diff viewer will show added, removed, and modified lines.")
        self.changes_diff_viewer.configure(state="disabled")
        
        return frame
    
    def _build_history_view(self) -> ctk.CTkFrame:
        """Build the history/commits view."""
        frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_columnconfigure(1, weight=2)
        frame.grid_rowconfigure(1, weight=1)
        
        # Header
        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            header,
            text="History",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")
        
        ctk.CTkLabel(
            header,
            text="Browse commits and view changes.",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=12),
        ).grid(row=1, column=0, sticky="w")
        
        # Left panel - commit list
        left_panel = ctk.CTkFrame(frame, corner_radius=12, fg_color=COLORS["bg_secondary"])
        left_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            left_panel,
            text="Commits",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(16, 12))
        
        # Commit list
        self.history_commit_list = ctk.CTkScrollableFrame(
            left_panel,
            corner_radius=8,
            fg_color=COLORS["bg_primary"],
        )
        self.history_commit_list.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self.history_commit_list.grid_columnconfigure(0, weight=1)
        
        # Default empty message
        ctk.CTkLabel(
            self.history_commit_list,
            text="No commits yet",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=0, sticky="w", padx=10, pady=12)
        
        # Right panel - commit details
        right_panel = ctk.CTkFrame(frame, corner_radius=12, fg_color=COLORS["bg_secondary"])
        right_panel.grid(row=1, column=1, sticky="nsew", padx=(12, 0))
        right_panel.grid_rowconfigure(3, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)
        
        self.history_title_label = ctk.CTkLabel(
            right_panel,
            text="Select a commit",
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self.history_title_label.grid(row=0, column=0, sticky="w", padx=16, pady=(16, 8))
        
        self.history_meta_label = ctk.CTkLabel(
            right_panel,
            text="Commit details will appear here.",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=11),
            justify="left",
            wraplength=500,
        )
        self.history_meta_label.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 12))
        
        # Changes list
        ctk.CTkLabel(
            right_panel,
            text="Files Changed",
            text_color=COLORS["text_muted"],
            font=ctk.CTkFont(size=11, weight="bold"),
        ).grid(row=2, column=0, sticky="w", padx=16, pady=(0, 8))
        
        self.history_changes_text = DiffLineViewer(right_panel)
        self.history_changes_text.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 16))
        
        # Default message
        self.history_changes_text.configure(state="normal")
        self.history_changes_text.delete("1.0", "end")
        self.history_changes_text.insert("1.0", "Select a commit to view details.")
        self.history_changes_text.configure(state="disabled")
        
        return frame
    
    # ========================================================================
    # Event Handlers
    # ========================================================================
    
    def switch_view(self, view_name: str) -> None:
        """Switch between Changes and History views."""
        self.current_view = view_name
        
        if view_name == "changes":
            self.nav_changes_btn.configure(fg_color=COLORS["accent"])
            self.nav_history_btn.configure(fg_color=COLORS["bg_tertiary"])
            self.changes_view.tkraise()
        else:
            self.nav_changes_btn.configure(fg_color=COLORS["bg_tertiary"])
            self.nav_history_btn.configure(fg_color=COLORS["accent"])
            self.history_view.tkraise()
    
    def select_repository(self) -> None:
        """Open file dialog to select repository."""
        selected = filedialog.askdirectory(title="Select Repository Directory")
        if selected:
            self.repo_path = Path(selected).resolve()
            self.repo_button.configure(text=self.repo_path.name)
            self._refresh_all()
    
    def _on_file_stage_toggled(self, filename: str, is_staged: bool) -> None:
        """Handle file staging toggle."""
        if not self._repo_ready(notify=False):
            return
        
        try:
            if is_staged:
                add_file(str(self.repo_path), filename)
            else:
                reset_file(str(self.repo_path), filename)
            self._refresh_all()
        except Exception as exc:
            messagebox.showerror("Staging", str(exc))
    
    def select_file(self, filename: str) -> None:
        """Select a file to view diff."""
        if not self._repo_ready(notify=False):
            return
        
        self.selected_file = filename
        
        try:
            row_kind = next(
                (row_kind for row_kind, _, path in self.change_row_map.values() if path == filename),
                "unstaged",
            )
            diff_text = get_change_diff(str(self.repo_path), filename, row_kind)
            self.changes_diff_viewer.set_diff_content(diff_text)
        except Exception as exc:
            self.changes_diff_viewer.set_diff_content(f"Error loading diff: {exc}")
    
    def select_commit(self, commit_id: str) -> None:
        """Select a commit to view details."""
        if not self._repo_ready(notify=False):
            return
        
        self.selected_commit = commit_id
        
        try:
            commit = self._get_commit_by_id(commit_id)
            changes = self._get_commit_changes(commit_id)
            
            self.history_title_label.configure(text=commit["title"])
            parent = commit["parent_id"] or "<none>"
            commit_message = (commit.get("message") or "").strip()
            
            meta_text = (
                f"SHA: {commit['id'][:12]}\n"
                f"Date: {commit['timestamp']}\n"
                f"Parent: {parent[:12] if parent != '<none>' else parent}\n\n"
                f"{commit_message if commit_message else '(no message)'}"
            )
            self.history_meta_label.configure(text=meta_text)
            
            # Show files changed
            if not changes:
                changes_text = "No file-level changes recorded for this commit."
            else:
                lines = [f"{change:<10}  {path}" for change, path in changes]
                changes_text = "\n".join(lines)
            
            self.history_changes_text.set_diff_content(changes_text)
        except Exception as exc:
            self.history_changes_text.set_diff_content(f"Error loading commit: {exc}")
    
    def on_commit_clicked(self) -> None:
        """Handle commit button click."""
        if not self._repo_ready():
            return
        
        summary = self.commit_summary_entry.get().strip()
        if not summary:
            messagebox.showwarning("Commit", "Please enter a summary.")
            return
        
        description = self.commit_description_text.get("1.0", "end").strip()
        
        try:
            commit_id = commit_staged(str(self.repo_path), summary, description)
            self.commit_summary_entry.delete(0, "end")
            self.commit_description_text.delete("1.0", "end")
            self.selected_commit = commit_id
            self._refresh_all()
            messagebox.showinfo("Commit", f"Created commit {commit_id[:12]}")
        except Exception as exc:
            messagebox.showerror("Commit", str(exc))
    
    # ========================================================================
    # Refresh & Utility
    # ========================================================================
    
    def _repo_ready(self, *, notify: bool = True) -> bool:
        """Check if repository is ready for operations."""
        if self.repo_path is None:
            if notify:
                messagebox.showinfo("Repository", "Select a directory first.")
            return False
        
        db_path = self.repo_path / VCS_DIR_NAME / "index.db"
        if not db_path.exists():
            if notify:
                messagebox.showinfo(
                    "Repository",
                    "This directory is not initialized as a Corkboard repository yet.",
                )
            return False
        
        ensure_commit_schema(str(self.repo_path))
        return True
    
    def _db_path(self) -> Path:
        """Get database path for current repository."""
        assert self.repo_path is not None
        return self.repo_path / VCS_DIR_NAME / "index.db"
    
    def _get_commit_columns(self, conn: Optional[sqlite3.Connection] = None) -> set[str]:
        """Get column names from commits table."""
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
        """Get commit history from database."""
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
        """Get commit details by ID."""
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
        """Get file snapshot for a commit."""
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
        """Get files changed in a commit."""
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
    
    def _populate_change_list(self, rows: list[tuple[str, str, str]]) -> None:
        """Populate the file list with changes."""
        # Clear existing widgets
        for widget in self.changes_file_list.winfo_children():
            widget.destroy()
        
        self.change_row_map.clear()
        
        if not rows:
            ctk.CTkLabel(
                self.changes_file_list,
                text="No files to show",
                text_color=COLORS["text_muted"],
                font=ctk.CTkFont(size=12),
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=12)
            return
        
        for idx, (row_kind, change, path) in enumerate(rows):
            row_id = f"row-{idx}"
            self.change_row_map[row_id] = (row_kind, change, path)
            
            # Map change type to badge
            change_to_badge = {
                "new file": "A",
                "deleted": "D",
                "modified": "M",
            }
            badge = change_to_badge.get(change, "U")
            
            FileListItem(
                self.changes_file_list,
                filename=path,
                status=change,
                status_badge=badge,
                is_staged=(row_kind == "staged"),
                on_select=lambda f=path: self.select_file(f),
                on_toggle_stage=self._on_file_stage_toggled,
            ).grid(sticky="ew", padx=6, pady=3)
    
    def _populate_commit_list(self, commits: list[dict[str, Optional[str]]]) -> None:
        """Populate the commit list."""
        # Clear existing widgets
        for widget in self.history_commit_list.winfo_children():
            widget.destroy()
        
        self.commit_row_map.clear()
        
        if not commits:
            ctk.CTkLabel(
                self.history_commit_list,
                text="No commits yet",
                text_color=COLORS["text_muted"],
                font=ctk.CTkFont(size=12),
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=12)
            return
        
        for idx, commit in enumerate(commits):
            commit_id = commit["id"]
            assert commit_id is not None
            self.commit_row_map[commit_id] = commit_id
            
            CommitListItem(
                self.history_commit_list,
                commit_id=commit_id,
                title=commit["title"],
                author="Author",
                timestamp=commit["timestamp"][:10] if commit["timestamp"] else "Unknown",
                on_select=lambda cid=commit_id: self.select_commit(cid),
            ).grid(sticky="ew", padx=6, pady=3)
    
    def _refresh_all(self) -> None:
        """Refresh all data from repository."""
        if not self._repo_ready(notify=False):
            self._populate_change_list([])
            self._populate_commit_list([])
            self.status_unstaged_label.configure(text="0 unstaged changes")
            self.status_staged_label.configure(text="0 staged changes")
            self.status_ahead_label.configure(text="0 commits ahead")
            return
        
        # Load changes
        try:
            status = get_status(str(self.repo_path))
        except Exception as exc:
            messagebox.showerror("Status", str(exc))
            return
        
        unstaged = [("unstaged", change, path) for change, path in status["unstaged"]]
        staged = [("staged", change, path) for change, path in status["staged"]]
        untracked = [("untracked", "new file", path) for path in status["untracked"]]
        
        # Update counts
        self.status_unstaged_label.configure(text=f"{len(unstaged)} unstaged changes")
        self.status_staged_label.configure(text=f"{len(staged)} staged changes")
        self.status_ahead_label.configure(text="0 commits ahead")
        
        visible_rows = staged + unstaged + untracked
        self._populate_change_list(visible_rows)
        
        # Load history
        try:
            commits = self._get_commit_history()
        except Exception:
            commits = []
        
        self._populate_commit_list(commits)
        self.selected_file = None
        self.selected_commit = None


if __name__ == "__main__":
    app = GitHubDesktopApp()
    app.mainloop()
