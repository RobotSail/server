import pytest

from tronbyt_server.models import (
    App,
    Device,
    Group,
    GroupConditionType,
    GroupStrategy,
    RotationState,
)
from tronbyt_server.routers import manager


def make_device(groups: dict[str, Group], apps: dict[str, App]) -> Device:
    device = Device(
        id="abcd1234",
        name="dev",
        img_url="",
        ws_url="",
        api_key="",
        apps=apps,
        groups=groups,
        rotation_state=RotationState(),
    )
    return device


def test_sequential_skips_disabled_and_advances_on_success():
    default_group = Group(
        id="default",
        name="Default",
        order=0,
        condition_type=GroupConditionType.ALWAYS,
        strategy=GroupStrategy.SEQUENTIAL,
        sample_size=1,
    )
    app_disabled = App(
        id="1",
        iname="1",
        name="A",
        enabled=False,
        order=0,
        group_id="default",
        group_order=0,
    )
    app_enabled = App(
        id="2",
        iname="2",
        name="B",
        enabled=True,
        order=1,
        group_id="default",
        group_order=1,
    )
    device = make_device({"default": default_group}, {"1": app_disabled, "2": app_enabled})

    app, ctx, *_ = manager._get_app_to_display(device)
    assert app is app_enabled
    assert ctx is not None
    assert ctx["group_id"] == "default"
    assert device.rotation_state.group_cursors == {}

    manager._commit_rotation_success(device, ctx)
    assert device.rotation_state.group_cursors["default"] == 0  # wraps after app_enabled
    assert device.rotation_state.loop_counter == 1


def test_random_order_uses_cursor_wrap():
    random_group = Group(
        id="default",
        name="Default",
        order=0,
        condition_type=GroupConditionType.ALWAYS,
        strategy=GroupStrategy.RANDOM,
        sample_size=1,
    )
    apps = {
        "a": App(id="1", iname="a", name="A", enabled=True, order=0, group_id="default", group_order=0),
        "b": App(id="2", iname="b", name="B", enabled=True, order=1, group_id="default", group_order=1),
        "c": App(id="3", iname="c", name="C", enabled=True, order=2, group_id="default", group_order=2),
    }
    device = make_device({"default": random_group}, apps)

    seen = []
    for _ in range(4):  # three apps, then wrap back to start
        app, ctx, *_ = manager._get_app_to_display(device)
        assert app is not None
        seen.append(app.iname)
        manager._commit_rotation_success(device, ctx)

    assert set(seen[:3]) == {"a", "b", "c"}
    assert seen[3] == seen[0]


def test_group_condition_every_k():
    g1 = Group(
        id="default",
        name="Default",
        order=0,
        condition_type=GroupConditionType.ALWAYS,
        strategy=GroupStrategy.SEQUENTIAL,
        sample_size=1,
    )
    g2 = Group(
        id="g2",
        name="Every2",
        order=1,
        condition_type=GroupConditionType.EVERY_K,
        condition_value=2,
        strategy=GroupStrategy.SEQUENTIAL,
        sample_size=1,
    )
    apps = {
        "a": App(id="1", iname="a", name="A", enabled=True, order=0, group_id="default", group_order=0),
        "b": App(id="2", iname="b", name="B", enabled=True, order=1, group_id="g2", group_order=0),
    }
    device = make_device({"default": g1, "g2": g2}, apps)

    sequence = []
    for _ in range(5):
        app, ctx, *_ = manager._get_app_to_display(device)
        assert app is not None
        sequence.append(app.iname)
        manager._commit_rotation_success(device, ctx)

    # Expect: default, g2, default (loop_counter=1 -> g2 skipped), default, g2
    assert sequence == ["a", "b", "a", "a", "b"]
