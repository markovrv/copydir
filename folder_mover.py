import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import os
import shutil
import ctypes
import sys
import subprocess
from pathlib import Path
from datetime import datetime

INSTALL_DIR = Path(os.environ["LOCALAPPDATA"]) / "FolderMover"
LOG_FILE = INSTALL_DIR / "folder_mover_log.json"


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False


def run_as_admin():
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, " ".join(sys.argv), None, 1
    )


def create_symlink(src, dst):
    os.symlink(str(dst), str(src), target_is_directory=True)


def is_frozen():
    return getattr(sys, "frozen", False)


def install_and_launch():
    installed_exe = INSTALL_DIR / "folder_mover.exe"

    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    if Path(sys.executable).resolve() != installed_exe.resolve():
        shutil.copy2(sys.executable, str(installed_exe))

    desktop = Path(os.environ["USERPROFILE"]) / "Desktop"
    shortcut_path = desktop / "FolderMover.lnk"
    ps_code = f"""
    $WS = New-Object -ComObject WScript.Shell
    $sc = $WS.CreateShortcut('{shortcut_path}')
    $sc.TargetPath = '{installed_exe}'
    $sc.Description = 'Folder Mover - перемещение папок с симлинком'
    $sc.Save()
    """
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_code], check=False)

    subprocess.Popen([str(installed_exe)])
    sys.exit(0)


class FolderMoverApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Перемещение папок с симлинком")
        self.root.geometry("700x500")
        self.root.minsize(600, 400)

        self.log: list[dict] = self._load_log()

        self._build_ui()
        self._refresh_list()

    # --- log persistence ---

    def _load_log(self):
        if LOG_FILE.exists():
            try:
                with open(LOG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def _save_log(self):
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.log, f, ensure_ascii=False, indent=2)

    # --- ui ---

    def _build_ui(self):
        top_frame = ttk.Frame(self.root, padding=10)
        top_frame.pack(fill=tk.X)

        ttk.Button(top_frame, text="Переместить папку", command=self._move_folder).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        ttk.Button(top_frame, text="Откатить всё", command=self._rollback_all).pack(
            side=tk.LEFT, padx=5
        )
        ttk.Button(top_frame, text="Обновить", command=self._refresh_list).pack(
            side=tk.LEFT, padx=5
        )
        ttk.Button(top_frame, text="Очистить лог", command=self._clear_log).pack(
            side=tk.RIGHT, padx=5
        )

        columns = ("old_path", "new_path", "moved_at", "status")
        self.tree = ttk.Treeview(
            self.root, columns=columns, show="headings", selectmode="browse"
        )
        self.tree.heading("old_path", text="Исходное расположение")
        self.tree.heading("new_path", text="Новое расположение")
        self.tree.heading("moved_at", text="Дата перемещения")
        self.tree.heading("status", text="Статус")
        self.tree.column("old_path", width=200)
        self.tree.column("new_path", width=200)
        self.tree.column("moved_at", width=140)
        self.tree.column("status", width=80, anchor=tk.CENTER)

        scroll_y = ttk.Scrollbar(self.root, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll_y.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0), pady=(0, 10))
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y, pady=(0, 10))

        self.tree.bind("<Double-1>", self._on_double_click)

        status_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        status_frame.pack(fill=tk.X)
        self.status_label = ttk.Label(status_frame, text="Готов")
        self.status_label.pack(side=tk.LEFT)
        ttk.Label(
            status_frame,
            text="Двойной клик — откат / повтор при ошибке",
            foreground="gray",
        ).pack(side=tk.RIGHT)

    def _set_status(self, msg):
        self.status_label.config(text=msg)
        self.root.update_idletasks()

    # --- core logic ---

    def _move_folder(self, src=None, dst=None):
        if src is None:
            src = filedialog.askdirectory(title="Выберите папку для перемещения")
            if not src:
                return
        if dst is None:
            dst = filedialog.askdirectory(title="Выберите папку назначения")
            if not dst:
                return

        src_path = Path(src).resolve()
        dst_path = Path(dst).resolve() / src_path.name

        if not src_path.is_dir():
            messagebox.showerror("Ошибка", "Исходная папка не существует.")
            return
        if dst_path.exists():
            messagebox.showerror("Ошибка", f"Папка назначения уже существует:\n{dst_path}")
            return

        moved = False
        try:
            self._set_status(f"Перемещение '{src_path.name}' ...")
            shutil.move(str(src_path), str(dst_path))
            moved = True
            create_symlink(src_path, dst_path)
            self.log.append({
                "old_path": str(src_path),
                "new_path": str(dst_path),
                "moved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": "active",
            })
            self._save_log()
            self._refresh_list()
            self._set_status(f"Перемещено: {src_path.name} -> {dst_path}")
        except Exception as e:
            if moved:
                try:
                    shutil.move(str(dst_path), str(src_path))
                except Exception:
                    pass
            self.log.append({
                "old_path": str(src_path),
                "new_path": str(dst_path),
                "moved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": "error",
                "error": str(e),
            })
            self._save_log()
            self._refresh_list()
            messagebox.showerror("Ошибка", f"Не удалось переместить папку:\n{e}")
            self._set_status("Ошибка при перемещении")

    def _on_double_click(self, event=None):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        record = self.log[idx]
        if record["status"] == "active":
            if not messagebox.askyesno(
                "Подтверждение отката",
                f"Откатить:\n  {record['old_path']}\n  <- {record['new_path']}",
            ):
                return
            self._do_rollback(idx)
        elif record["status"] == "error":
            old = Path(record["old_path"])
            new_parent = Path(record["new_path"]).parent
            if not old.is_dir() or old.is_symlink():
                messagebox.showerror("Ошибка", "Исходная папка недоступна для повтора.")
                return
            target = new_parent / old.name
            if target.exists():
                if not messagebox.askyesno(
                    "Перезаписать?",
                    f"Папка назначения уже существует. Удалить?\n{target}",
                ):
                    return
                shutil.rmtree(str(target))
            self.log.pop(idx)
            self._save_log()
            self._refresh_list()
            self._move_folder(src=str(old), dst=str(new_parent))

    def _rollback_all(self):
        active = [r for r in self.log if r["status"] == "active"]
        if not active:
            messagebox.showinfo("Инфо", "Нет активных записей для отката.")
            return
        if not messagebox.askyesno(
            "Подтверждение отката",
            f"Откатить все {len(active)} перемещённые папки обратно?",
        ):
            return
        for i in range(len(self.log) - 1, -1, -1):
            if self.log[i]["status"] == "active":
                self._do_rollback(i)
        self._refresh_list()

    def _do_rollback(self, idx):
        record = self.log[idx]
        old = Path(record["old_path"])
        new = Path(record["new_path"])

        if not new.is_dir():
            messagebox.showerror(
                "Ошибка",
                f"Папка назначения больше не существует:\n{new}\nОткат невозможен.",
            )
            return

        if old.is_dir() and not old.is_symlink():
            if not messagebox.askyesno(
                "Перезаписать?",
                f"Исходное расположение уже занято реальной папкой:\n{old}\nУдалить её и восстановить из нового места?",
            ):
                return
            shutil.rmtree(str(old))
        elif old.is_symlink():
            os.unlink(str(old))

        try:
            self._set_status(f"Откат '{old.name}' ...")
            shutil.move(str(new), str(old))
            self.log.pop(idx)
            self._save_log()
            self._set_status(f"Откачено: {old.name}")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Откат не удался:\n{e}")
            self._set_status("Ошибка при откате")

    # --- list ---

    def _refresh_list(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        status_map = {"active": "активно", "error": "ошибка"}
        for entry in reversed(self.log):
            vals = (
                entry["old_path"],
                entry["new_path"],
                entry["moved_at"],
                status_map.get(entry["status"], entry["status"]),
            )
            self.tree.insert("", tk.END, values=vals)

    def _clear_log(self):
        if not self.log:
            return
        if not messagebox.askyesno("Очистка лога", "Удалить все записи из лога?"):
            return
        self.log.clear()
        self._save_log()
        self._refresh_list()
        self._set_status("Лог очищен")


def main():
    if is_frozen() and not str(sys.executable).startswith(str(INSTALL_DIR)):
        install_and_launch()

    if not is_admin():
        if messagebox.askyesno(
            "Требуются права администратора",
            "Создание символических ссылок требует прав администратора.\n"
            "Перезапустить с правами администратора?",
        ):
            run_as_admin()
        return

    root = tk.Tk()
    FolderMoverApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
