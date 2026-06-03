import ctypes
import sys
import tkinter as tk
from tkinter import ttk, messagebox

from core import add_rule, clear_log, delete_rule, get_log, show_all


def _elevate_if_needed() -> None:
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return
    except Exception:
        return
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, " ".join(sys.argv), None, 1
    )
    sys.exit()


def _add_copy_menu(tree: ttk.Treeview) -> None:
    menu = tk.Menu(tree, tearoff=False)

    def copy_selected() -> None:
        sel = tree.selection()
        if not sel:
            return
        lines: list[str] = []
        columns = tree.cget("columns")
        for item in sel:
            vals = tree.item(item, "values")
            parts = [f"{col}:{val}" for col, val in zip(columns, vals)]
            lines.append("  ".join(parts))
        tree.clipboard_clear()
        tree.clipboard_append("\n".join(lines))

    menu.add_command(label="复制选中", command=copy_selected)
    tree.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))


class PortProxyGUI:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("netsh portproxy 管理器")
        self.root.geometry("900x500")
        self.root.minsize(700, 400)

        self.tree: ttk.Treeview | None = None
        self.log_tree: ttk.Treeview | None = None
        self._log_entry_map: dict[str, LogEntry] = {}
        self._setup_ui()
        self._refresh()

    def _setup_ui(self) -> None:
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        rules_frame = ttk.Frame(notebook)
        log_frame = ttk.Frame(notebook)
        notebook.add(rules_frame, text="规则管理")
        notebook.add(log_frame, text="操作日志")

        self._setup_rules_tab(rules_frame)
        self._setup_log_tab(log_frame)

    def _setup_rules_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent)
        top.pack(side=tk.TOP, fill=tk.X, padx=4, pady=4)

        ttk.Button(top, text="刷新", command=self._refresh).pack(side=tk.LEFT, padx=2)
        ttk.Button(top, text="添加规则", command=self._add_dialog).pack(side=tk.LEFT, padx=2)
        ttk.Button(top, text="删除选中", command=self._delete_selected).pack(side=tk.LEFT, padx=2)
        ttk.Button(top, text="清空所有", command=self._clear_all).pack(side=tk.LEFT, padx=2)

        cols = ("协议", "监听地址", "监听端口", "连接地址", "连接端口")
        tree = ttk.Treeview(parent, columns=cols, show="headings", selectmode="extended")
        tree.pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, 4))

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=160, anchor=tk.CENTER)

        tree.bind("<Delete>", lambda _: self._delete_selected())
        _add_copy_menu(tree)
        self.tree = tree

    def _setup_log_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent)
        top.pack(side=tk.TOP, fill=tk.X, padx=4, pady=4)

        ttk.Button(top, text="刷新日志", command=self._refresh_log).pack(side=tk.LEFT, padx=2)
        ttk.Button(top, text="清空日志", command=self._clear_log).pack(side=tk.LEFT, padx=2)

        cols = ("时间", "命令", "状态", "详情")
        tree = ttk.Treeview(parent, columns=cols, show="headings", selectmode="extended")
        tree.pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, 4))

        tree.heading("时间", text="时间")
        tree.heading("命令", text="命令")
        tree.heading("状态", text="状态")
        tree.heading("详情", text="详情")

        tree.column("时间", width=160, anchor=tk.CENTER)
        tree.column("命令", width=400)
        tree.column("状态", width=60, anchor=tk.CENTER)
        tree.column("详情", width=300)

        tree.bind("<Double-1>", lambda _: self._show_log_detail())
        _add_copy_menu(tree)
        self.log_tree = tree

    @staticmethod
    def _truncate(text: str, max_len: int = 120) -> str:
        first_line = text.splitlines()[0] if text else ""
        if len(first_line) > max_len:
            return first_line[:max_len] + "…"
        return first_line

    def _refresh_log(self) -> None:
        tree = self.log_tree
        assert tree is not None
        self._log_entry_map.clear()
        for item in tree.get_children():
            tree.delete(item)
        for entry in get_log():
            status = "✓" if entry.success else "✗"
            detail = self._truncate(entry.detail)
            iid = tree.insert("", tk.END, values=(entry.timestamp, entry.command, status, detail))
            self._log_entry_map[iid] = entry

    def _show_log_detail(self) -> None:
        tree = self.log_tree
        assert tree is not None
        sel = tree.selection()
        if not sel:
            return
        entry = self._log_entry_map.get(sel[0])
        if not entry:
            return

        win = tk.Toplevel(self.root)
        win.title("日志详情")
        win.geometry("700x400")
        win.minsize(400, 200)
        win.transient(self.root)

        text = tk.Text(win, wrap=tk.WORD, font=("Consolas", 10))
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8, pady=8)

        scroll = ttk.Scrollbar(win, orient=tk.VERTICAL, command=text.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        text.config(yscrollcommand=scroll.set)

        text.insert(tk.END, f"时间: {entry.timestamp}\n")
        text.insert(tk.END, f"命令: {entry.command}\n")
        text.insert(tk.END, f"状态: {"✓" if entry.success else "✗"}\n\n")
        text.insert(tk.END, entry.detail)

        text.config(state=tk.DISABLED)

    def _clear_log(self) -> None:
        if not messagebox.askyesno("确认", "确定清空所有操作日志吗？"):
            return
        clear_log()
        self._refresh_log()

    def _refresh(self) -> None:
        rows = show_all()
        tree = self.tree
        assert tree is not None

        for item in tree.get_children():
            tree.delete(item)

        for r in rows:
            tree.insert("", tk.END, values=r)

    def _add_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("添加端口转发规则")
        win.geometry("420x250")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        fields = [
            ("协议", ttk.Combobox(win, values=["v4tov4", "v4tov6", "v6tov4", "v6tov6"], state="readonly", width=24)),
            ("监听地址", tk.StringVar(value="0.0.0.0")),
            ("监听端口", tk.StringVar()),
            ("连接地址", tk.StringVar(value="127.0.0.1")),
            ("连接端口", tk.StringVar()),
        ]
        fields[0][1].set("v4tov4")
        entries: list[ttk.Entry | ttk.Combobox] = []

        for i, (label, widget_or_var) in enumerate(fields):
            ttk.Label(win, text=label + "：").grid(row=i, column=0, sticky=tk.E, padx=8, pady=4)
            if i == 0:
                widget_or_var.grid(row=i, column=1, sticky=tk.W, padx=4)
                entries.append(widget_or_var)
            else:
                e = ttk.Entry(win, textvariable=widget_or_var, width=27)
                e.grid(row=i, column=1, sticky=tk.W, padx=4)
                entries.append(e)

        err = tk.StringVar()
        ttk.Label(win, textvariable=err, foreground="red").grid(row=5, column=0, columnspan=2, pady=2)

        def submit() -> None:
            proto = entries[0].get()
            listen_addr = fields[1][1].get()
            listen_port = fields[2][1].get()
            connect_addr = fields[3][1].get()
            connect_port = fields[4][1].get()

            if not listen_port or not connect_port:
                err.set("监听端口和连接端口不能为空")
                return

            try:
                add_rule(proto, listen_addr, listen_port, connect_addr, connect_port)
            except RuntimeError as e:
                err.set(str(e))
                return

            win.destroy()
            self._refresh()

        btn_frame = ttk.Frame(win)
        btn_frame.grid(row=6, column=0, columnspan=2, pady=10)
        ttk.Button(btn_frame, text="确定", command=submit).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="取消", command=win.destroy).pack(side=tk.LEFT, padx=6)

    def _selected_rows(self) -> list[dict[str, str]]:
        tree = self.tree
        assert tree is not None
        sel = tree.selection()
        if not sel:
            messagebox.showinfo("提示", "请先选择要删除的规则")
            return []
        rows: list[dict[str, str]] = []
        for item in sel:
            vals = tree.item(item, "values")
            if len(vals) >= 5:
                rows.append({
                    "protocol": vals[0],
                    "listenaddr": vals[1],
                    "listenport": vals[2],
                    "connectaddr": vals[3],
                    "connectport": vals[4],
                })
        return rows

    def _delete_selected(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        if not messagebox.askyesno("确认", f"确定删除选中的 {len(rows)} 条规则吗？"):
            return

        for r in rows:
            try:
                delete_rule(r["protocol"], r["listenaddr"], r["listenport"])
            except RuntimeError as e:
                messagebox.showerror("错误", f"删除失败: {e}")
                return
        self._refresh()

    def _clear_all(self) -> None:
        if not messagebox.askyesno("确认", "确定清空所有端口转发规则吗？"):
            return
        rows = show_all()
        for r in rows:
            try:
                delete_rule(r[0], r[1], r[2])
            except RuntimeError as e:
                messagebox.showerror("错误", f"清空失败: {e}")
                return
        self._refresh()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    _elevate_if_needed()
    PortProxyGUI().run()
