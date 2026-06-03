import json
import locale
import os
import re
import subprocess
from dataclasses import dataclass, asdict
from datetime import datetime

Rule = tuple[str, str, str, str, str]

_RE_PROTO = re.compile(r"\b(ipv[46])\b", re.IGNORECASE)

_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portproxy_log.json")


@dataclass
class LogEntry:
    timestamp: str
    command: str
    success: bool
    detail: str


_cmd_log: list[LogEntry] = []


def _save_log() -> None:
    with open(_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump([asdict(e) for e in _cmd_log], f, ensure_ascii=False)


def _load_log() -> None:
    try:
        with open(_LOG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            _cmd_log.clear()
            _cmd_log.extend(LogEntry(**d) for d in data)
    except (FileNotFoundError, json.JSONDecodeError):
        pass


_load_log()


def get_log() -> list[LogEntry]:
    return list(_cmd_log)


def clear_log() -> None:
    _cmd_log.clear()
    try:
        os.remove(_LOG_FILE)
    except FileNotFoundError:
        pass


def _try_decode(data: bytes | None) -> str:
    if not data:
        return ""
    for enc in ("utf-8", locale.getpreferredencoding(), "gbk", "cp437"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def _detect_proto(line: str) -> str | None:
    """从形如 'Listen on ipv4: ... Connect to ipv6:' 的区段头推断协议。"""
    parts = _RE_PROTO.findall(line.lower())
    if len(parts) >= 2:
        a = parts[0].removeprefix("ip")
        b = parts[1].removeprefix("ip")
        return f"{a}to{b}"
    return None


def run_netsh(args: list[str]) -> str:
    full_cmd = "netsh interface portproxy " + " ".join(args)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    result = subprocess.run(
        ["netsh", "interface", "portproxy"] + args,
        capture_output=True,
    )
    stdout = _try_decode(result.stdout)
    stderr = _try_decode(result.stderr)
    if result.returncode != 0:
        msg = stderr.strip() or stdout.strip()
        _cmd_log.append(LogEntry(ts, full_cmd, False, msg))
        _save_log()
        raise RuntimeError(msg)
    _cmd_log.append(LogEntry(ts, full_cmd, True, stdout.strip()))
    _save_log()
    return stdout


def _is_data_word(word: str) -> bool:
    """判断是否像真实数据（协议 / IP / 端口），而非表头。"""
    if not word:
        return False
    return any(c.isdigit() for c in word)


def parse_rules(raw: str) -> list[Rule]:
    rows: list[Rule] = []
    current_proto: str | None = None
    header_found = False

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        # 区段头：Listen on ipv4:  …  Connect to ipv6:  → 确定协议
        proto = _detect_proto(stripped)
        if proto:
            current_proto = proto

        if "-----------" in stripped or "----" in stripped:
            header_found = True
            continue
        if not header_found:
            continue

        parts = stripped.split()

        if len(parts) == 5 and _is_data_word(parts[0]):
            # 5 列格式 Protocol ListenAddr ListenPort ConnectAddr ConnectPort
            rows.append((parts[0], parts[1], parts[2], parts[3], parts[4]))
        elif len(parts) == 4 and current_proto and _is_data_word(parts[0]):
            # 4 列格式：区段头已给出协议
            rows.append((current_proto, parts[0], parts[1], parts[2], parts[3]))

    return rows


def build_add_cmd(
    proto: str,
    listenaddr: str,
    listenport: str,
    connectaddr: str,
    connectport: str,
) -> list[str]:
    return [
        "add", proto,
        f"listenaddress={listenaddr}",
        f"listenport={listenport}",
        f"connectaddress={connectaddr}",
        f"connectport={connectport}",
    ]


def build_delete_cmd(proto: str, listenaddr: str, listenport: str) -> list[str]:
    return [
        "delete", proto,
        f"listenaddress={listenaddr}",
        f"listenport={listenport}",
    ]


def show_all() -> list[Rule]:
    return parse_rules(run_netsh(["show", "all"]))


def add_rule(proto: str, listenaddr: str, listenport: str, connectaddr: str, connectport: str) -> None:
    run_netsh(build_add_cmd(proto, listenaddr, listenport, connectaddr, connectport))


def delete_rule(proto: str, listenaddr: str, listenport: str) -> None:
    run_netsh(build_delete_cmd(proto, listenaddr, listenport))
