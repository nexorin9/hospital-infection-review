"""依赖分批调度：拓扑分层、批内并行、依赖环按调用序确定性打破。

语义改写自源仓库 ``components/agents/tool_calling.py::_schedule_tool_calls()``。
"""

from __future__ import annotations

from typing import Iterable


def schedule_layers(tasks: dict[str, Iterable[str]]) -> list[list[str]]:
    """输入 {组件: 依赖集合}，返回分批执行的组件名列表。"""
    names = list(tasks)
    deps = {name: set(tasks[name]) & set(names) for name in names}
    layers: list[list[str]] = []
    done: set[str] = set()
    while len(done) < len(names):
        ready = [name for name in names if name not in done and deps[name] <= done]
        if not ready:
            # 依赖环：按调用序（声明顺序）确定性打破——取第一个未完成的组件，
            # 丢掉它指向同样未完成组件的边，保证同一输入每次得到同一执行序。
            broken = next(name for name in names if name not in done)
            deps[broken] &= done
            ready = [broken]
        layers.append(ready)
        done.update(ready)
    return layers


def assert_order(layers: list[list[str]], before: str, after: str) -> bool:
    """断言 before 所在批次严格早于 after。"""
    before_index = next((index for index, layer in enumerate(layers) if before in layer), -1)
    after_index = next((index for index, layer in enumerate(layers) if after in layer), -1)
    return 0 <= before_index < after_index
