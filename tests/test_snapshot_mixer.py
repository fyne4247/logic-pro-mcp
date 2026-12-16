import sys
from types import SimpleNamespace

import pytest

from logic_mcp import snapshot


@pytest.mark.parametrize(("reference_x", "selective"), [(150, False), (150, True), (550, True)])
def test_mixer_read_calibrates_and_keeps_physical_insert_slots(monkeypatch, reference_x, selective):
    def plugin(name, y, bypass=False):
        return {"role": "AXGroup", "desc": name, "y": y,
                "kids": [{"desc": "bypass", "value": bypass}]}

    def empty_fx(y):
        return {"role": "AXButton", "desc": "audio effect", "y": y, "AXHelp": "Audio Effect slot"}

    def strip(name, x, kids):
        return {"rect": (x, 0, 45, 400), "kids": [{"desc": "name", "value": name}, *kids]}

    selected = strip("Software Instrument", 100, [
        plugin("Compressor", 160, bypass=True), empty_fx(140), plugin("Instrument", 120),
        empty_fx(180), plugin("MIDI Arp", 100), plugin("Delay", 200), empty_fx(220), empty_fx(140),
    ])
    reference = strip("Reference", reference_x, [{"desc": "input", "y": 120}])
    area = {"kids": [selected, reference]}
    win = {"rect": (0, 0, 500, 400)}
    viewport = 0

    def geometry(el):
        if el is selected or el is reference:
            x, y, width, height = el["rect"]
            return x - viewport, y, width, height
        return el.get("rect") or (0, el["y"], 10, 10)

    def scroll(_, delta):
        nonlocal viewport
        viewport = 0 if delta > 0 else 300

    monkeypatch.setattr(snapshot, "_view", lambda *_: None)
    monkeypatch.setattr(snapshot, "_strip_area", lambda _: area)
    monkeypatch.setattr(snapshot.L, "raise_app", lambda *_, **__: True)
    monkeypatch.setattr(snapshot.L, "owns_point", lambda *_: True)
    monkeypatch.setattr(snapshot.time, "sleep", lambda _: None)
    monkeypatch.setattr(snapshot.ax, "children", lambda el: el.get("kids", []))
    monkeypatch.setattr(snapshot.ax, "role", lambda el: el.get("role"))
    monkeypatch.setattr(snapshot.ax, "desc", lambda el: el.get("desc"))
    monkeypatch.setattr(snapshot.ax, "attr", lambda el, key: el.get(key))
    monkeypatch.setattr(snapshot.ax, "value", lambda el: el.get("value"))
    monkeypatch.setattr(snapshot.ax, "find", lambda el, **_: el["kids"][0])
    monkeypatch.setattr(snapshot.screen, "element_rect", geometry)
    monkeypatch.setitem(sys.modules, "Quartz", SimpleNamespace(
        CGPoint=lambda x, y: SimpleNamespace(x=x, y=y),
        CGEventCreate=lambda *_: None,
        CGEventGetLocation=lambda *_: None,
        CGWarpMouseCursorPosition=lambda *_: None,
        CGEventCreateScrollWheelEvent=lambda *args: args[-1],
        CGEventSetLocation=lambda *_: None,
        CGEventPost=scroll,
        kCGHIDEventTap=0,
        kCGScrollEventUnitPixel=0,
    ))

    def only(names):
        return [names.index("Software Instrument")]

    wanted, complete = snapshot.read_mixer(None, 123, win, "All", only=only if selective else None)
    assert complete
    assert wanted[0]["instrument"] == {"name": "Instrument", "enabled": True}
    assert wanted[0]["midi_fx"] == [{"name": "MIDI Arp", "enabled": True}]
    assert wanted[0]["inserts"] == [
        {"slot": 2, "name": "Compressor", "enabled": False},
        {"slot": 4, "name": "Delay", "enabled": True},
    ]
    assert wanted[1]["name"] == "Reference"
    assert wanted[1].get("unread", False) is selective
