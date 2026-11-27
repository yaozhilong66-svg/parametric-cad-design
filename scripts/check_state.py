#!/usr/bin/env python3
"""声明式数值预检工具（非 CAD 验证器）。

用法:
    python scripts/check_state.py <state.json>

只做声明式预检：量纲、范围、约束表达式、依赖环、派生值一致性。
不做真实 CAD 几何验证，也不做完整 JSON Schema 校验。

退出码:
    0  无硬冲突
    1  存在硬冲突（范围越界 / 硬约束违反 / 依赖环 / 派生值不一致）
    2  文件或结构错误
"""

from __future__ import annotations

import ast
import json
import sys
from typing import Any, Dict, List, Optional, Tuple


# --------------------------------------------------------------------------- #
# 安全表达式求值（仅标准库，禁止任意执行）
# --------------------------------------------------------------------------- #
class _SafeEvalError(Exception):
    pass


_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Pow: lambda a, b: a ** b,
    ast.Mod: lambda a, b: a % b,
}

_BOOLOPS = {
    ast.And: lambda a, b: bool(a) and bool(b),
    ast.Or: lambda a, b: bool(a) or bool(b),
}

_CMPOPS = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
}

_UNARYOPS = {
    ast.USub: lambda a: -a,
    ast.UAdd: lambda a: +a,
    ast.Not: lambda a: not bool(a),
}

_ALLOWED_CALLS = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
}


def _eval_node(node: ast.AST, ctx: Dict[str, float]) -> Any:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float, bool)):
            return node.value
        raise _SafeEvalError("不支持的常量类型")
    if isinstance(node, ast.Name):
        if node.id not in ctx:
            raise _SafeEvalError(f"未知参数: {node.id}")
        return ctx[node.id]
    if isinstance(node, ast.BinOp):
        fn = _BINOPS.get(type(node.op))
        if fn is None:
            raise _SafeEvalError(f"不支持的运算符: {type(node.op).__name__}")
        return fn(_eval_node(node.left, ctx), _eval_node(node.right, ctx))
    if isinstance(node, ast.BoolOp):
        fn = _BOOLOPS.get(type(node.op))
        if fn is None:
            raise _SafeEvalError("不支持的布尔运算符")
        values = [_eval_node(v, ctx) for v in node.values]
        acc = values[0]
        for v in values[1:]:
            acc = fn(acc, v)
        return acc
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, ctx)
        for op, comparator in zip(node.ops, node.comparators):
            fn = _CMPOPS.get(type(op))
            if fn is None:
                raise _SafeEvalError("不支持的比较运算符")
            right = _eval_node(comparator, ctx)
            if not fn(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.UnaryOp):
        fn = _UNARYOPS.get(type(node.op))
        if fn is None:
            raise _SafeEvalError("不支持的一元运算符")
        return fn(_eval_node(node.operand, ctx))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_CALLS:
            raise _SafeEvalError("不允许的函数调用")
        args = [_eval_node(a, ctx) for a in node.args]
        return _ALLOWED_CALLS[node.func.id](*args)
    raise _SafeEvalError(f"不支持的语法节点: {type(node).__name__}")


def evaluate(expr: str, ctx: Dict[str, float]) -> Tuple[bool, Any]:
    """求值表达式，返回 (成功, 结果或错误信息)。"""
    try:
        tree = ast.parse(expr, mode="eval")
        return True, _eval_node(tree.body, ctx)
    except _SafeEvalError as exc:
        return False, str(exc)
    except ZeroDivisionError:
        return False, "除零错误"
    except Exception as exc:  # noqa: BLE001
        return False, f"求值异常: {exc}"


# --------------------------------------------------------------------------- #
# 校验逻辑
# --------------------------------------------------------------------------- #
def _find_cycles(deps: List[Dict[str, Any]]) -> List[List[str]]:
    """检测依赖图中的环，返回所有环（每个环是参数 ID 列表）。"""
    graph: Dict[str, List[str]] = {}
    for d in deps:
        derived = d.get("derived")
        sources = d.get("sources") or []
        graph.setdefault(derived, [])
        for s in sources:
            graph.setdefault(s, [])
            graph[derived].append(s)

    cycles: List[List[str]] = []
    visited: set = set()
    stack: List[str] = []

    def dfs(node: str) -> None:
        if node in stack:
            idx = stack.index(node)
            cycles.append(stack[idx:] + [node])
            return
        if node in visited:
            return
        visited.add(node)
        stack.append(node)
        for nxt in graph.get(node, []):
            dfs(nxt)
        stack.pop()

    for node in list(graph.keys()):
        dfs(node)
    return cycles


def check_state(state: Dict[str, Any]) -> Dict[str, Any]:
    report: Dict[str, Any] = {"errors": [], "violations": [], "warnings": []}

    params: Dict[str, Any] = state.get("parameters", {})
    if not isinstance(params, dict) or not params:
        report["errors"].append("parameters 缺失或为空")
        return report

    units = state.get("units", "mm")

    # 1) 参数基本检查 + 范围检查
    for pid, p in params.items():
        if not isinstance(p, dict):
            report["errors"].append(f"参数 {pid} 不是对象")
            continue
        value = p.get("value")
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            report["errors"].append(f"参数 {pid} 的 value 不是数值")
            continue
        unit = p.get("unit", units)
        if unit != units:
            report["warnings"].append(f"参数 {pid} 单位 {unit} 与全局 {units} 不一致")
        lo, hi = p.get("min"), p.get("max")
        decision = p.get("decision", "unknown")
        if lo is not None and value < lo:
            msg = f"参数 {pid} = {value} 低于下限 {lo}"
            if decision == "hard":
                report["violations"].append(msg)
            else:
                report["warnings"].append(msg)
        if hi is not None and value > hi:
            msg = f"参数 {pid} = {value} 高于上限 {hi}"
            if decision == "hard":
                report["violations"].append(msg)
            else:
                report["warnings"].append(msg)

    # 2) 派生值一致性
    ctx: Dict[str, float] = {pid: p.get("value", 0.0) for pid, p in params.items()
                             if isinstance(p.get("value"), (int, float))}
    for pid, p in params.items():
        if p.get("kind") != "derived":
            continue
        expr = p.get("expression")
        if not expr:
            report["warnings"].append(f"派生参数 {pid} 缺少 expression")
            continue
        ok, result = evaluate(expr, ctx)
        if not ok:
            report["violations"].append(f"派生参数 {pid} 表达式求值失败: {result}")
            continue
        declared = p.get("value")
        if isinstance(result, (int, float)) and abs(float(result) - float(declared)) > 1e-6:
            report["violations"].append(
                f"派生参数 {pid} 声明值 {declared} 与计算值 {result} 不一致")

    # 3) 约束表达式
    for c in state.get("constraints", []):
        cid = c.get("id", "<unnamed>")
        expr = c.get("expression")
        if not expr:
            report["warnings"].append(f"约束 {cid} 缺少 expression")
            continue
        ok, result = evaluate(expr, ctx)
        if not ok:
            report["violations"].append(f"约束 {cid} 求值失败: {result}")
            continue
        satisfied = bool(result)
        kind = c.get("kind", "hard")
        if not satisfied:
            msg = f"约束 {cid} 违反: {expr}"
            if kind == "hard":
                report["violations"].append(msg)
            else:
                report["warnings"].append(f"软约束未满足: {msg}")

    # 4) 依赖环
    cycles = _find_cycles(state.get("dependencies", []))
    for cycle in cycles:
        report["violations"].append("依赖环: " + " -> ".join(cycle))

    return report


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        with open(argv[1], "r", encoding="utf-8") as fh:
            state = json.load(fh)
    except OSError as exc:
        print(f"无法读取文件: {exc}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"JSON 解析失败: {exc}")
        return 2

    report = check_state(state)

    if report["errors"]:
        print("结构错误:")
        for e in report["errors"]:
            print(f"  [错误] {e}")
        return 2

    if report["violations"]:
        print("硬冲突:")
        for v in report["violations"]:
            print(f"  [冲突] {v}")
    if report["warnings"]:
        print("警告:")
        for w in report["warnings"]:
            print(f"  [警告] {w}")

    if not report["violations"] and not report["warnings"]:
        print("预检通过：无已检测的硬冲突或警告。")

    return 1 if report["violations"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
