from logic_mcp import snapshot


def test_send_slot_preserves_empty_rows(monkeypatch):
    ax = snapshot.ax
    monkeypatch.setattr(ax, "children", lambda e: e.get("kids", []))
    monkeypatch.setattr(ax, "role", lambda e: e.get("role"))
    monkeypatch.setattr(ax, "desc", lambda e: e["desc"])
    monkeypatch.setattr(ax, "attr", lambda e, key: e.get(key))
    monkeypatch.setattr(ax, "value", lambda e: False)
    monkeypatch.setattr(snapshot.screen, "element_rect", lambda e: (0, e["y"], 0, 0))
    def empty(y):
        return dict(role="AXButton", desc="send button", y=y)

    strip = {"kids": [empty(392), dict(role="AXGroup", desc="Bus 1", y=371,
                                      kids=[dict(desc="bypass")]),
                      empty(350), dict(desc="send knob", y=373, AXValueDescription="-19.9")]}
    assert snapshot.read_strip(strip)["sends"][0]["slot"] == 2
    strip["kids"].pop(2)
    assert snapshot.read_strip(strip)["sends"][0]["slot"] == 1
