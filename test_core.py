from unittest.mock import patch

import pytest

from core import (
    build_add_cmd,
    build_delete_cmd,
    clear_log,
    get_log,
    parse_rules,
    run_netsh,
    show_all,
    add_rule,
    delete_rule,
)


@pytest.fixture(autouse=True)
def _reset_log():
    clear_log()


class TestParseRules:
    def test_empty(self) -> None:
        assert parse_rules("") == []

    def test_no_header(self) -> None:
        raw = "foo\nbar"
        assert parse_rules(raw) == []

    def test_header_only(self) -> None:
        raw = "---------\n"
        assert parse_rules(raw) == []

    def test_single_v4tov4(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
v4tov4      0.0.0.0        8080         127.0.0.1       9090
"""
        assert parse_rules(raw) == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]

    def test_multiple_rules(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
v4tov4      0.0.0.0        8080         127.0.0.1       9090
v4tov6      0.0.0.0        80           ::1             8080
v6tov4      ::             443          192.168.1.1     443
"""
        assert parse_rules(raw) == [
            ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090"),
            ("v4tov6", "0.0.0.0", "80", "::1", "8080"),
            ("v6tov4", "::", "443", "192.168.1.1", "443"),
        ]

    def test_trailing_spaces(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
  v4tov4      0.0.0.0        8080         127.0.0.1       9090
"""
        assert parse_rules(raw) == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]

    def test_dashed_header_line(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----  -------------  ----------  --------------  -----------
v4tov4      0.0.0.0        8080         127.0.0.1       9090
"""
        assert parse_rules(raw) == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]

    def test_real_windows_output(self) -> None:
        raw = """\
通过 IPv4 借助端口转换侦听:

Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
v4tov4      0.0.0.0        8080         127.0.0.1       9090
"""
        assert parse_rules(raw) == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]

    def test_blank_lines_after_header(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------

v4tov4      0.0.0.0        8080         127.0.0.1       9090

"""
        assert parse_rules(raw) == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]

    def test_skips_header_text_as_data(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
v4tov4      0.0.0.0        8080         127.0.0.1       9090
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
v6tov4      ::             443          192.168.1.1     443
"""
        assert parse_rules(raw) == [
            ("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090"),
            ("v6tov4", "::", "443", "192.168.1.1", "443"),
        ]

    def test_skips_unknown_protocol(self) -> None:
        raw = """\
Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort
----------  -------------  ----------  --------------  -----------
bogus       1.2.3.4        5555         5.6.7.8         6666
v4tov4      0.0.0.0        8080         127.0.0.1       9090
"""
        assert parse_rules(raw) == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]


class TestBuildAddCmd:
    def test_v4tov4(self) -> None:
        assert build_add_cmd("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090") == [
            "add", "v4tov4",
            "listenaddress=0.0.0.0",
            "listenport=8080",
            "connectaddress=127.0.0.1",
            "connectport=9090",
        ]

    def test_v6tov6(self) -> None:
        assert build_add_cmd("v6tov6", "::", "443", "::1", "8443") == [
            "add", "v6tov6",
            "listenaddress=::",
            "listenport=443",
            "connectaddress=::1",
            "connectport=8443",
        ]


class TestBuildDeleteCmd:
    def test_v4tov4(self) -> None:
        assert build_delete_cmd("v4tov4", "0.0.0.0", "8080") == [
            "delete", "v4tov4",
            "listenaddress=0.0.0.0",
            "listenport=8080",
        ]

    def test_v6tov6(self) -> None:
        assert build_delete_cmd("v6tov6", "::", "443") == [
            "delete", "v6tov6",
            "listenaddress=::",
            "listenport=443",
        ]


class TestRunNetsh:
    @patch("core.subprocess.run")
    def test_success(self, mock_run) -> None:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = b"ok"
        assert run_netsh(["show", "all"]) == "ok"
        mock_run.assert_called_once_with(
            ["netsh", "interface", "portproxy", "show", "all"],
            capture_output=True,
        )

    @patch("core.subprocess.run")
    def test_failure(self, mock_run) -> None:
        mock_run.return_value.returncode = 1
        mock_run.return_value.stderr = b"error msg"
        with pytest.raises(RuntimeError, match="error msg"):
            run_netsh(["bad"])

    @patch("core.subprocess.run")
    def test_none_stdout(self, mock_run) -> None:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = None
        mock_run.return_value.stderr = None
        assert run_netsh(["show", "all"]) == ""


class TestShowAll:
    @patch("core.run_netsh")
    def test_delegates_and_parses(self, mock_run_netsh) -> None:
        mock_run_netsh.return_value = (
            "Protocol  ListenAddress  ListenPort  ConnectAddress  ConnectPort\n"
            "----------  -------------  ----------  --------------  -----------\n"
            "v4tov4      0.0.0.0        8080         127.0.0.1       9090\n"
        )
        result = show_all()
        assert result == [("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")]
        mock_run_netsh.assert_called_once_with(["show", "all"])


class TestAddRule:
    @patch("core.run_netsh")
    def test_delegates(self, mock_run_netsh) -> None:
        add_rule("v4tov4", "0.0.0.0", "8080", "127.0.0.1", "9090")
        mock_run_netsh.assert_called_once_with([
            "add", "v4tov4",
            "listenaddress=0.0.0.0",
            "listenport=8080",
            "connectaddress=127.0.0.1",
            "connectport=9090",
        ])


class TestDeleteRule:
    @patch("core.run_netsh")
    def test_delegates(self, mock_run_netsh) -> None:
        delete_rule("v4tov4", "0.0.0.0", "8080")
        mock_run_netsh.assert_called_once_with([
            "delete", "v4tov4",
            "listenaddress=0.0.0.0",
            "listenport=8080",
        ])


class TestLog:
    @patch("core.subprocess.run")
    def test_logs_success(self, mock_run) -> None:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = b"ok"
        run_netsh(["show", "all"])
        entries = get_log()
        assert len(entries) == 1
        assert entries[0].success is True
        assert "show all" in entries[0].command

    @patch("core.subprocess.run")
    def test_logs_failure(self, mock_run) -> None:
        mock_run.return_value.returncode = 1
        mock_run.return_value.stderr = b"fail"
        with pytest.raises(RuntimeError):
            run_netsh(["bad"])
        entries = get_log()
        assert len(entries) == 1
        assert entries[0].success is False

    def test_clear_log(self) -> None:
        clear_log()
        assert get_log() == []
