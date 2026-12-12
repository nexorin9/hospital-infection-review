"""T22：拓扑分层、批内并行与依赖环确定性打破。"""

from infection_review.pipeline.scheduler import assert_order, schedule_layers


def test_topological_layers_and_order():
    layers = schedule_layers({"intake": [], "merge": ["intake"], "gates": ["merge"], "rules": ["gates"], "card": ["rules"]})
    assert layers == [["intake"], ["merge"], ["gates"], ["rules"], ["card"]]
    assert assert_order(layers, "intake", "card")


def test_parallel_layer():
    layers = schedule_layers({"root": [], "a": ["root"], "b": ["root"]})
    assert layers[0] == ["root"] and set(layers[1]) == {"a", "b"}


def test_cycle_broken_deterministically():
    tasks = {"a": ["c"], "b": ["a"], "c": ["b"]}
    first = schedule_layers(tasks)
    second = schedule_layers(tasks)
    assert first == second
    assert sorted(item for layer in first for item in layer) == ["a", "b", "c"]
