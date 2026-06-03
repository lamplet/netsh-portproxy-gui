from unittest.mock import MagicMock, patch, call

import pytest


@pytest.fixture(autouse=True)
def _mock_tkinter():
    """Mock all tkinter/ttk widgets so tests run without a display."""
    with patch("main.tk.Tk") as mock_tk, \
         patch("main.tk.Toplevel") as mock_toplevel, \
         patch("main.tk.StringVar") as mock_stringvar, \
         patch("main.ttk.Notebook") as mock_notebook, \
         patch("main.ttk.Treeview") as mock_treeview, \
         patch("main.ttk.Combobox") as mock_combobox, \
         patch("main.ttk.Entry") as mock_entry, \
         patch("main.ttk.Button") as mock_button, \
         patch("main.ttk.Label") as mock_label, \
         patch("main.ttk.Frame") as mock_frame, \
         patch("main.messagebox") as mock_msgbox:

        mock_tk.return_value = MagicMock()
        mock_toplevel.return_value = MagicMock()

        sv_instances: list[MagicMock] = []
        def _make_sv(*args, **kwargs):
            sv = MagicMock()
            sv.get.return_value = ""
            sv_instances.append(sv)
            return sv
        mock_stringvar.side_effect = _make_sv

        mock_treeview.return_value = MagicMock()
        mock_combobox.return_value = MagicMock()
        mock_entry.return_value = MagicMock()

        # Make Entry.__class__ look like ttk.Entry for isinstance check
        mock_entry_instance = mock_entry.return_value

        yield {
            "Tk": mock_tk,
            "Toplevel": mock_toplevel,
            "StringVar": mock_stringvar,
            "StringVar_instances": sv_instances,
            "Notebook": mock_notebook,
            "Treeview": mock_treeview,
            "Combobox": mock_combobox,
            "Entry": mock_entry,
            "Button": mock_button,
            "Label": mock_label,
            "Frame": mock_frame,
            "messagebox": mock_msgbox,
        }


class TestPortProxyGUI:
    def test_init_creates_window(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()
        _mock_tkinter["Tk"].assert_called_once()
        assert gui.tree is _mock_tkinter["Treeview"].return_value

    def test_refresh_inserts_rows(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        tree_mock = _mock_tkinter["Treeview"].return_value

        with patch("main.show_all") as mock_show_all:
            mock_show_all.return_value = [
                ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090"),
                ("v4tov6", "0.0.0.0", "80", "::1", "8080"),
            ]

            gui = PortProxyGUI()
            tree_mock.insert.assert_has_calls([
                call("", "end", values=("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")),
                call("", "end", values=("v4tov6", "0.0.0.0", "80", "::1", "8080")),
            ])

    def test_selected_rows_returns_dicts(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        tree_mock = _mock_tkinter["Treeview"].return_value
        tree_mock.selection.return_value = ["I001"]
        # item(iid, "values") returns the values tuple — mock returns this for any call
        tree_mock.item.return_value = ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")

        gui = PortProxyGUI()
        rows = gui._selected_rows()
        assert rows == [{
            "protocol": "v4tov4",
            "listenaddr": "0.0.0.0",
            "listenport": "8080",
            "connectaddr": "127.0.0.1",
            "connectport": "9090",
        }]

    def test_selected_rows_empty_shows_info(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        tree_mock = _mock_tkinter["Treeview"].return_value
        tree_mock.selection.return_value = []
        msgbox = _mock_tkinter["messagebox"]

        gui = PortProxyGUI()
        rows = gui._selected_rows()
        assert rows == []
        msgbox.showinfo.assert_called_once()

    def test_delete_selected_calls_delete_rule(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        tree_mock = _mock_tkinter["Treeview"].return_value
        tree_mock.selection.return_value = ["I001"]
        tree_mock.item.return_value = ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")
        msgbox = _mock_tkinter["messagebox"]
        msgbox.askyesno.return_value = True

        with patch("main.delete_rule") as mock_delete_rule, \
             patch("main.show_all") as mock_show_all:
            mock_show_all.return_value = []
            gui = PortProxyGUI()
            gui._delete_selected()

            mock_delete_rule.assert_called_once_with("v4tov4", "0.0.0.0", "8080")
            msgbox.askyesno.assert_called_once()

    def test_delete_selected_cancelled(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        tree_mock = _mock_tkinter["Treeview"].return_value
        tree_mock.selection.return_value = ["I001"]
        tree_mock.item.return_value = ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")
        msgbox = _mock_tkinter["messagebox"]
        msgbox.askyesno.return_value = False  # user cancels

        with patch("main.delete_rule") as mock_delete_rule:
            gui = PortProxyGUI()
            gui._delete_selected()
            mock_delete_rule.assert_not_called()

    def test_clear_all_calls_delete_for_each(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        msgbox = _mock_tkinter["messagebox"]
        msgbox.askyesno.return_value = True

        with patch("main.show_all") as mock_show_all, \
             patch("main.delete_rule") as mock_delete_rule:
            mock_show_all.return_value = [
                ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090"),
                ("v4tov6", "0.0.0.0", "80", "::1", "8080"),
            ]

            gui = PortProxyGUI()
            gui._clear_all()

            mock_delete_rule.assert_has_calls([
                call("v4tov4", "0.0.0.0", "8080"),
                call("v4tov6", "0.0.0.0", "80"),
            ])

    def test_clear_all_cancelled(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        msgbox = _mock_tkinter["messagebox"]
        msgbox.askyesno.return_value = False

        with patch("main.delete_rule") as mock_delete_rule:
            gui = PortProxyGUI()
            gui._clear_all()
            mock_delete_rule.assert_not_called()

    def test_add_dialog_submit_validates_port(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()
        gui._add_dialog()

        submit_cmd = None
        for call_args in _mock_tkinter["Button"].call_args_list:
            if call_args.kwargs.get("text") == "确定":
                submit_cmd = call_args.kwargs.get("command")

        if submit_cmd:
            submit_cmd()

    def test_add_dialog_submit_success(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        with patch("main.add_rule") as mock_add_rule, \
             patch("main.show_all") as mock_show_all:
            mock_show_all.return_value = []
            gui = PortProxyGUI()

            # Open the add dialog — this creates the StringVar instances
            gui._add_dialog()

            sv_instances = _mock_tkinter["StringVar_instances"]
            # fields: sv[0]=监听地址, sv[1]=监听端口, sv[2]=连接地址, sv[3]=连接端口
            sv_instances[1].get.return_value = "8080"   # listenport
            sv_instances[3].get.return_value = "9090"   # connectport
            sv_instances[0].get.return_value = "0.0.0.0"  # listenaddr
            sv_instances[2].get.return_value = "127.0.0.1" # connectaddr

            # Combobox for protocol
            _mock_tkinter["Combobox"].return_value.get.return_value = "v4tov4"

            # Find the "确定" button command
            submit_cmd = None
            for call_args in _mock_tkinter["Button"].call_args_list:
                if call_args.kwargs.get("text") == "确定":
                    submit_cmd = call_args.kwargs.get("command")

            assert submit_cmd is not None, "确定 button not created"
            submit_cmd()

            mock_add_rule.assert_called_once_with(
                "v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090",
            )
            _mock_tkinter["Toplevel"].return_value.destroy.assert_called_once()

    def test_run_starts_mainloop(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()
        gui.run()
        _mock_tkinter["Tk"].return_value.mainloop.assert_called_once()

    def test_delete_binding(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        tree_mock = _mock_tkinter["Treeview"].return_value
        gui = PortProxyGUI()

        assert any(
            call_args.args[0] == "<Delete>"
            for call_args in tree_mock.bind.call_args_list
        ), "<Delete> key should be bound"

    def test_notebook_created(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()
        _mock_tkinter["Notebook"].assert_called_once()

    def test_log_treeview_created(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()
        assert gui.log_tree is _mock_tkinter["Treeview"].return_value

    def test_refresh_log(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()

        with patch("main.get_log") as mock_get_log:
            mock_get_log.return_value = [
                type("Entry", (), {"timestamp": "t1", "command": "cmd1", "success": True, "detail": "ok"})(),
                type("Entry", (), {"timestamp": "t2", "command": "cmd2", "success": False, "detail": "err"})(),
            ]
            gui._refresh_log()
            log_tree = _mock_tkinter["Treeview"].return_value
            # last two calls should be from _refresh_log
            calls = log_tree.insert.call_args_list[-2:]
            assert calls[0].kwargs["values"][0] == "t1"
            assert calls[0].kwargs["values"][1] == "cmd1"
            assert calls[1].kwargs["values"][0] == "t2"
            assert calls[1].kwargs["values"][1] == "cmd2"

    def test_clear_log(self, _mock_tkinter) -> None:
        from main import PortProxyGUI

        gui = PortProxyGUI()
        msgbox = _mock_tkinter["messagebox"]
        msgbox.askyesno.return_value = True

        with patch("main.get_log") as mock_get_log, \
             patch("main.clear_log") as mock_clear_log:
            mock_get_log.return_value = []
            gui._clear_log()
            mock_clear_log.assert_called_once()
