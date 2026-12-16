import pytest

from logic_mcp import snapshot


@pytest.mark.parametrize(("tracks", "strips", "expected"), [
    (["A", "A", "A", "Stereo Out"], ["A", "B", "A", "Aux 1", "Stereo Out"], {3: 4}),
    (["A", "A", "Stereo Out"], ["B", "A", "Aux 1", "Stereo Out"], {2: 3}),
    (["A", "A", "Stereo Out"], ["A", "A", "Aux 1", "Stereo Out"], {0: 0, 1: 1, 2: 3}),
    (["Vocal", "Bass", "Stereo Out"], ["Vocal", "DI", "Stereo Out"], {0: 0, 1: 1, 2: 2}),
    (["Vocal", None], ["Vocal", None], {0: 0}),
])
def test_strip_pairing_uses_only_unambiguous_matches(tracks, strips, expected):
    assert snapshot._pair(tracks, strips) == expected


@pytest.mark.parametrize(("start", "end", "size_description", "complete"), [
    ("3.1.1.1", "10.1.1.1", None, True),
    ("3.1.1.1", "3.1.1.1", None, True),
    ("3.1.1.1", None, "2 bars", False),
    (None, "8.1.1.1", None, False),
    ("10.1.1.1", "3.1.1.1", None, False),
])
def test_region_timing_requires_ordered_musical_endpoints(start, end, size_description, complete):
    assert snapshot._has_ordered_region_end({"start": start, "end": end, "length": size_description}) is complete


def test_take_reports_partial_region_timing_and_ambiguous_strips(monkeypatch):
    track_names = ["A", "A", "A", "Stereo Out"]
    headers = [{"desc": f'Track {number} "{name}"', "y": number * 20}
               for number, name in enumerate(track_names, 1)]
    del headers[2]["y"]
    area = {"children": [
        {"role": "AXLayoutArea", "y": 20, "children": [
            {"role": "AXLayoutItem", "desc": "Chorus",
             "AXHelp": "Chorus, Audio region. starts at 9 bars ends at 12 bars"},
            {"role": "AXLayoutItem", "desc": "Verse",
             "AXHelp": "Verse, Audio region. starts at 3 bars ends at 7 bars"},
        ]},
        {"role": "AXLayoutArea", "y": 40, "children": [
            {"role": "AXLayoutItem", "desc": "Unknown take, muted"},
            {"role": "AXLayoutItem", "desc": "Other take", "AXHelp": "No position available"},
            {"role": "AXImage", "title": "Image region"},
            {"role": "AXGroup", "title": "Take folder, muted",
             "AXHelp": "Folder, Take folder. starts at unknown position"},
            {"role": "AXGroup"},
            {"role": "AXButton", "title": "Unrelated control"},
        ]},
        {"role": "AXLayoutArea", "y": 80, "children": [
            {"role": "AXLayoutItem", "desc": "Partial timing",
             "AXHelp": "Partial timing, Audio region. starts at 3 bars ends at unknown position"},
        ]},
        {"role": "AXLayoutArea", "desc": 'Track 2 "Stale label"', "children": [
            {"role": "AXLayoutItem", "desc": "Bridge",
             "AXHelp": "Bridge, Audio region. starts at 5 bars ends at 8 bars"},
        ]},
        {"role": "AXLayoutArea", "y": 60, "desc": 'Track 3 "Unknown height"', "children": [
            {"role": "AXImage", "title": "Unpositioned audio"},
        ]},
        {"role": "AXLayoutArea", "desc": "Blank lane", "children": [
            {"role": "AXButton", "title": "Unrelated control"},
        ]},
    ]}
    strip_names = ["B", "A", "Aux 1", "Aux 2", "Stereo Out"]
    strips = [{"name": name, "volume_db": index} for index, name in enumerate(strip_names)]
    win = {"title": "Test Project - Tracks"}
    monkeypatch.setattr(snapshot.L, "main_window", lambda _: win)
    monkeypatch.setattr(snapshot.L, "tracks_area", lambda _: area)
    monkeypatch.setattr(snapshot.L, "track_items", lambda _: headers)
    monkeypatch.setattr(snapshot.ax, "children", lambda element: element.get("children", []))
    monkeypatch.setattr(snapshot.ax, "desc", lambda element: element.get("desc"))
    monkeypatch.setattr(snapshot.ax, "title", lambda element: element.get("title"))
    monkeypatch.setattr(snapshot.ax, "role", lambda element: element.get("role"))
    monkeypatch.setattr(snapshot.ax, "attr", lambda element, name: element.get(name))
    monkeypatch.setattr(snapshot.screen, "element_rect",
                        lambda element: (0, element["y"], 10, 20) if "y" in element else None)
    monkeypatch.setattr(snapshot, "project_data_path", lambda _: None)
    monkeypatch.setattr(snapshot, "_mixer_window", lambda _: None)
    monkeypatch.setattr(snapshot, "_open_mixer", lambda *_: (object(), False))
    monkeypatch.setattr(snapshot, "_view", lambda _: None)
    monkeypatch.setattr(snapshot, "read_mixer", lambda *_: (strips, True))

    result = snapshot.take(object(), 123)

    readable, partial, empty, output = result["tracks"]
    assert [(region["name"], region["start_bar"]) for region in readable["regions"]] == [
        ("Verse", 3), ("Chorus", 9)]
    assert [(region["name"], region["start"], region["start_bar"], region["muted"])
            for region in partial["regions"]] == [
        ("Unknown take", None, None, True), ("Other take", None, None, False),
        ("Image region", None, None, False), ("Take folder", None, None, True)]
    assert empty["regions"] == []
    assert all(track["strip"] is None for track in (readable, partial, empty))
    assert output["strip"]["mixer_position"] == 5
    assert [strip["name"] for strip in result["other_strips"]] == strip_names[:-1]
    assert any("region timing" in warning and "[2, 4]" in warning for warning in result["warnings"])
    assert any("2 populated region lanes" in warning for warning in result["warnings"])
    assert readable["regions_complete"] is True
    assert empty["regions_complete"] is False
    assert output["regions"][0]["start"] == "3.1.1.1"
    assert output["regions"][0]["end"] is None
    assert output["regions_complete"] is False
    assert [(lane["label"], lane["regions"][0]["start_bar"]) for lane in result["unmapped_region_lanes"]] == [
        ('Track 2 "Stale label"', 5), ('Track 3 "Unknown height"', None)]
    assert "no mixer strip matched for tracks [1, 2, 3]" in result["warnings"]

    from logic_mcp import server

    monkeypatch.setattr(server, "_snapshot", result)
    cached = server.logic_snapshot.__wrapped__
    assert cached(action="regions", track=3)["regions_complete"] is False
    assert cached(action="regions", track=4)["regions_complete"] is False
    assert cached(action="tracks")["tracks"][2]["regions_complete"] is False
