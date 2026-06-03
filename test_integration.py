"""集成测试：使用真实 netsh 命令，测试前后备份/还原规则。"""

import pytest

from core import (
    clear_log,
    delete_rule,
    get_log,
    parse_rules,
    run_netsh,
    show_all,
    add_rule,
    build_delete_cmd,
)

# 用随机端口避免冲突
_PORT = "19750"


def _netsh_show() -> str:
    """直接调用 netsh 看原始输出"""
    return run_netsh(["show", "all"])


@pytest.fixture(scope="module")
def _backup_and_restore():
    """模块级 fixture：测试前备份，测试后还原。"""
    backup = show_all()
    yield
    # 还原：删除当前全部 + 恢复备份
    for r in show_all():
        try:
            delete_rule(r[0], r[1], r[2])
        except RuntimeError:
            pass
    for r in backup:
        try:
            add_rule(r[0], r[1], r[2], r[3], r[4])
        except RuntimeError:
            pass


class TestIntegration:
    """真实 netsh 集成测试。

    执行前会备份已有规则，测试完成后自动还原。
    """

    def test_show_raw_output(self, _backup_and_restore) -> None:
        """步骤1：查看 netsh 原始输出，看 parse_rules 是否正常解析。"""
        raw = _netsh_show()
        print(f"\n=== netsh 原始输出 ===\n{raw}\n=== 输出结束 ===")
        rules = parse_rules(raw)
        if not rules:
            pytest.skip("系统上没有端口转发规则，跳过后续测试")
        print(f"解析到 {len(rules)} 条规则: {rules}")

    def test_add_and_list(self, _backup_and_restore) -> None:
        """步骤2：添加一条规则，确认列表中出现。"""
        clear_log()
        add_rule("v4tov4", "127.0.0.1", _PORT, "127.0.0.1", _PORT)
        rules = show_all()
        matched = [r for r in rules if r[2] == _PORT]
        assert len(matched) == 1, f"应该找到1条端口为{_PORT}的规则，实际找到{len(matched)}: {rules}"
        entry = matched[0]
        assert entry[0] == "v4tov4"
        assert entry[1] == "127.0.0.1"
        assert entry[3] == "127.0.0.1"
        assert entry[4] == _PORT

    def test_delete(self, _backup_and_restore) -> None:
        """步骤3：删除刚添加的规则，确认列表中已清除。"""
        rules_before = show_all()
        matched = [r for r in rules_before if r[2] == _PORT]
        if not matched:
            # 先添加再删
            add_rule("v4tov4", "127.0.0.1", _PORT, "127.0.0.1", _PORT)

        delete_rule("v4tov4", "127.0.0.1", _PORT)
        rules_after = show_all()
        matched_after = [r for r in rules_after if r[2] == _PORT]
        assert len(matched_after) == 0, f"删除后应找不到规则，实际找到: {matched_after}"

    def test_parse_rules_handles_real_output(self, _backup_and_restore) -> None:
        """parse_rules 能正确处理真实 netsh 的各种输出格式。"""
        raw = _netsh_show()
        rules = parse_rules(raw)
        # 验证每一条都是合法协议
        for r in rules:
            assert r[0] in ("v4tov4", "v4tov6", "v6tov4", "v6tov6"), f"未知协议: {r[0]}"
            assert len(r) == 5

    def test_log_records_commands(self, _backup_and_restore) -> None:
        """所有 netsh 调用都会写日志。"""
        clear_log()
        run_netsh(["show", "all"])
        assert len(get_log()) >= 1
        assert "show all" in get_log()[-1].command

    def test_delete_nonexistent_rule_fails(self, _backup_and_restore) -> None:
        """删除不存在的规则应报错。"""
        with pytest.raises(RuntimeError):
            delete_rule("v4tov4", "127.0.0.1", "99999")
