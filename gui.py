import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from vcs_core import VCS_DIR_NAME, init_repo
from vcs_snapshot import get_status, restore_commit


class CorkboardGUI(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Corkboard GUI")
        self.geometry("1100x720")
        self.minsize(960, 620)

        self.repo_path: Optional[Path] = None

        self._build_header()
        self._build_tabs()
        self._set_repo_state(None)

    # -----------------------------
    # UI construction
    # -----------------------------
    def _build_header(self) -> None:
        header = ttk.Frame(self, padding=12)
        header.pack(fill="x")

        ttk.Button(header, text="Select Directory", command=self.select_directory).pack(
            side="left"
        )
        ttk.Button(header, text="Initialize Corkboard Here", command=self.init_selected_repo).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(header, text="Refresh", command=self.refresh_all).pack(
            side="left", padx=(8, 0)
        )

        self.repo_label = ttk.Label(header, text="No repository selected")
        self.repo_label.pack(side="left", padx=(16, 0))

    def _build_tabs(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.status_tab = ttk.Frame(self.notebook, padding=12)
        self.history_tab = ttk.Frame(self.notebook, padding=12)

        self.notebook.add(self.status_tab, text="Status")
        self.notebook.add(self.history_tab, text="Commit History")

        self._build_status_tab()
        self._build_history_tab()

    def _build_status_tab(self) -> None:
        columns = ("category", "change", "path")
        self.status_tree = ttk.Treeview(
            self.status_tab,
            columns=columns,
            show="headings",
            height=22,
        )

        self.status_tree.heading("category", text="Category")
        self.status_tree.heading("change", text="Change")
        self.status_tree.heading("path", text="Path")

        self.status_tree.column("category", width=170, anchor="w")
        self.status_tree.column("change", width=140, anchor="w")
        self.status_tree.column("path", width=700, anchor="w")

        status_scroll = ttk.Scrollbar(
            self.status_tab, orient="vertical", command=self.status_tree.yview
        )
        self.status_tree.configure(yscrollcommand=status_scroll.set)

        self.status_tree.pack(side="left", fill="both", expand=True)
        status_scroll.pack(side="right", fill="y")

    def _build_history_tab(self) -> None:
        outer = ttk.Panedwindow(self.history_tab, orient="horizontal")
        outer.pack(fill="both", expand=True)

        left = ttk.Frame(outer, padding=(0, 0, 8, 0))
        right = ttk.Frame(outer)
        outer.add(left, weight=3)
        outer.add(right, weight=4)

        self.commit_tree = ttk.Treeview(
            left,
            columns=("short_id", "timestamp", "message"),
            show="headings",
            height=24,
        )
        self.commit_tree.heading("short_id", text="Commit")
        self.commit_tree.heading("timestamp", text="Timestamp")
        self.commit_tree.heading("message", text="Message")
        self.commit_tree.column("short_id", width=150, anchor="w")
        self.commit_tree.column("timestamp", width=210, anchor="w")
        self.commit_tree.column("message", width=420, anchor="w")
        self.commit_tree.bind("<<TreeviewSelect>>", self.on_commit_selected)

        commit_scroll = ttk.Scrollbar(left, orient="vertical", command=self.commit_tree.yview)
        self.commit_tree.configure(yscrollcommand=commit_scroll.set)

        self.commit_tree.pack(side="left", fill="both", expand=True)
        commit_scroll.pack(side="right", fill="y")

        detail_header = ttk.Frame(right)
        detail_header.pack(fill="x", pady=(0, 8))

        self.commit_detail_title = ttk.Label(
            detail_header,
            text="Select a commit to inspect",
            font=("TkDefaultFont", 11, "bold"),
        )
        self.commit_detail_title.pack(side="left")

        self.restore_button = ttk.Button(
            detail_header,
            text="Restore This Version",
            command=self.restore_selected_commit,
            state="disabled",
        )
        self.restore_button.pack(side="right")

        self.commit_meta = tk.Text(right, height=6, wrap="word")
        self.commit_meta.pack(fill="x", pady=(0, 8))
        self.commit_meta.configure(state="disabled")

        changed_frame = ttk.LabelFrame(right, text="Files changed in this commit")
        changed_frame.pack(fill="both", expand=True)

        self.changed_tree = ttk.Treeview(
            changed_frame,
            columns=("change", "path"),
            show="headings",
            height=18,
        )
        self.changed_tree.heading("change", text="Change")
        self.changed_tree.heading("path", text="Path")
        self.changed_tree.column("change", width=130, anchor="w")
        self.changed_tree.column("path", width=520, anchor="w")

        changed_scroll = ttk.Scrollbar(
            changed_frame, orient="vertical", command=self.changed_tree.yview
        )
        self.changed_tree.configure(yscrollcommand=changed_scroll.set)

        self.changed_tree.pack(side="left", fill="both", expand=True)
        changed_scroll.pack(side="right", fill="y")

    # -----------------------------
    # Repo selection / state
    # -----------------------------
    def select_directory(self) -> None:
        selected = filedialog.askdirectory(title="Select a project directory")
        if not selected:
            return

        path = Path(selected).resolve()
        self._set_repo_state(path)
        self.refresh_all()

    def init_selected_repo(self) -> None:
        if self.repo_path is None:
            messagebox.showinfo("Initialize Repository", "Select a directory first.")
            return

        try:
            message = init_repo(str(self.repo_path))
            messagebox.showinfo("Initialize Repository", message)
            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Initialize Repository", str(exc))

    def _set_repo_state(self, path: Optional[Path]) -> None:
        self.repo_path = path
        if path is None:
            self.repo_label.config(text="No repository selected")
        else:
            self.repo_label.config(text=f"Selected: {path}")
    
    def _repo_ready(self) -> bool:
        if self.repo_path is None:
            messagebox.showinfo("Corkboard", "Select a directory first.")
            return False

        db_path = self.repo_path / VCS_DIR_NAME / "index.db"
        if not db_path.exists():
            messagebox.showinfo(
                "Corkboard",
                "This directory is not initialized as a Corkboard repository yet."
            )
            return False

        return True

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
                    "This directory is not initialized as a Corkboard repository yet."
                )
            return False

        return True
    
    def refresh_all(self) -> None:
        
        if not self._repo_ready():
            self.refresh_status(clear_only=True)
            self.refresh_history(clear_only=True)
            return
        
        self.refresh_status()
        self.refresh_history()

    # -----------------------------
    # Status tab
    # -----------------------------
    def refresh_status(self, clear_only: bool = False) -> None:
        self.status_tree.delete(*self.status_tree.get_children())

        if clear_only:
            return

        try:
            status = get_status(str(self.repo_path))
        except Exception as exc:
            messagebox.showerror("Status", str(exc))
            return

        for change, path in status["staged"]:
            self.status_tree.insert("", "end", values=("Staged", change, path))

        for change, path in status["unstaged"]:
            self.status_tree.insert("", "end", values=("Unstaged", change, path))

        for path in status["untracked"]:
            self.status_tree.insert("", "end", values=("Untracked", "new file", path))

        if not any(status.values()):
            self.status_tree.insert("", "end", values=("Working Tree", "empty", ""))

    # -----------------------------
    # History tab
    # -----------------------------
    def refresh_history(self, clear_only: bool = False) -> None:
        self.commit_tree.delete(*self.commit_tree.get_children())
        self.changed_tree.delete(*self.changed_tree.get_children())
        self._set_commit_meta("Select a commit to inspect.")
        self.commit_detail_title.config(text="Select a commit to inspect")
        self.restore_button.config(state="disabled")

        if clear_only:
            return

        try:
            for commit in self._get_commit_history():
                self.commit_tree.insert(
                    "",
                    "end",
                    iid=commit["id"],
                    values=(commit["short_id"], commit["timestamp"], commit["message"]),
                )
        except Exception as exc:
            messagebox.showerror("Commit History", str(exc))

    def on_commit_selected(self, _event=None) -> None:
        selected = self.commit_tree.selection()
        if not selected or not self._repo_ready():
            self.restore_button.config(state="disabled")
            return

        commit_id = selected[0]

        try:
            commit = self._get_commit_by_id(commit_id)
            changes = self._get_commit_changes(commit_id)
        except Exception as exc:
            messagebox.showerror("Commit Details", str(exc))
            return

        self.commit_detail_title.config(text=f"Commit {commit_id[:12]}")
        self.restore_button.config(state="normal")

        parent = commit["parent_id"] if commit["parent_id"] else "<none>"
        meta = (
            f"Message: {commit['message']}\n"
            f"Timestamp: {commit['timestamp']}\n"
            f"Commit ID: {commit['id']}\n"
            f"Parent ID: {parent}"
        )
        self._set_commit_meta(meta)

        self.changed_tree.delete(*self.changed_tree.get_children())
        for change, path in changes:
            self.changed_tree.insert("", "end", values=(change, path))

        if not changes:
            self.changed_tree.insert("", "end", values=("no file changes", ""))

    def restore_selected_commit(self) -> None:
        selected = self.commit_tree.selection()
        if not selected or not self._repo_ready():
            return

        commit_id = selected[0]
        confirmed = messagebox.askyesno(
            "Restore Commit",
            "This will rewrite tracked files in the working directory to match the selected commit.\n\n"
            "Untracked files are preserved, and staged changes will be cleared.\n\n"
            "Continue?"
        )
        if not confirmed:
            return

        try:
            message = restore_commit(str(self.repo_path), commit_id)
            messagebox.showinfo("Restore Commit", message)
            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Restore Commit", str(exc))

    def _set_commit_meta(self, text: str) -> None:
        self.commit_meta.configure(state="normal")
        self.commit_meta.delete("1.0", "end")
        self.commit_meta.insert("1.0", text)
        self.commit_meta.configure(state="disabled")

    # -----------------------------
    # SQLite helpers for history view
    # -----------------------------
    def _db_path(self) -> Path:
        assert self.repo_path is not None
        return self.repo_path / VCS_DIR_NAME / "index.db"

    def _get_commit_history(self) -> list[dict[str, Optional[str]]]:
        query = """
            SELECT id, message, timestamp, parent_id
            FROM commits
            ORDER BY timestamp DESC, rowid DESC
        """
        with sqlite3.connect(self._db_path()) as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            rows = cursor.fetchall()

        history = []
        for commit_id, message, timestamp, parent_id in rows:
            history.append(
                {
                    "id": commit_id,
                    "short_id": commit_id[:12],
                    "message": message,
                    "timestamp": timestamp,
                    "parent_id": parent_id,
                }
            )
        return history

    def _get_commit_by_id(self, commit_id: str) -> dict[str, Optional[str]]:
        with sqlite3.connect(self._db_path()) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, message, timestamp, parent_id FROM commits WHERE id = ?",
                (commit_id,),
            )
            row = cursor.fetchone()

        if row is None:
            raise ValueError(f"Commit {commit_id} not found.")

        return {
            "id": row[0],
            "message": row[1],
            "timestamp": row[2],
            "parent_id": row[3],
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


if __name__ == "__main__":
    app = CorkboardGUI()
    app.mainloop()
