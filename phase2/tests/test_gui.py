"""The GUI has to show exactly what the command line shows."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from vm import gui


# ---------------------------------------------------------------- parameters
def test_int_rejects_a_non_number():
    with pytest.raises(gui.BadRequest):
        gui._int({"frames": ["ten"]}, "frames", 10, 1, 256)


def test_int_rejects_a_value_outside_the_range():
    with pytest.raises(gui.BadRequest):
        gui._int({"frames": ["0"]}, "frames", 10, 1, 256)


def test_policy_is_case_insensitive_and_unknown_names_fail():
    assert gui._policy({"policy": ["clock"]}) == "Clock"
    with pytest.raises(gui.BadRequest):
        gui._policy({"policy": ["random"]})


def test_level_bits_that_do_not_add_up_are_refused():
    with pytest.raises(gui.BadRequest):
        gui._config({"levels": ["2"], "level_bits": ["5+4"]})


# ---------------------------------------------------------------- translate
def test_translate_reproduces_the_command_line_numbers():
    data = gui.translate({"va": ["0x1A3C"], "levels": ["2"], "level_bits": ["4+4"]})
    assert data["page"] == 26
    assert data["offset"] == 60
    assert data["walk"] == ["L0[1]", "L1[10]"]
    assert data["frame"] == 5
    assert data["pa_hex"] == "0x053C"
    assert data["indices"] == [1, 10]


def test_translate_refuses_an_address_outside_the_space():
    with pytest.raises(gui.BadRequest):
        gui._address({"va": ["0x1FFFF"]}, gui._config({}))


def test_translate_reports_a_tlb_hit_for_a_page_already_resident():
    data = gui.translate({"va": ["0x0100"], "levels": ["2"], "level_bits": ["4+4"]})
    assert data["page"] == 1
    assert data["tlb_hit"] is True
    assert data["fault"] is False


# ---------------------------------------------------------------- compare
def test_compare_matches_the_deck_numbers():
    data = gui.compare({})
    rows = {row["policy"]: row for row in data["rows"]}
    assert rows["FIFO"]["faults"] == 275
    assert rows["LRU"]["faults"] == 247
    assert rows["Optimal"]["faults"] == 152
    assert rows["Clock"]["faults"] == 252
    assert rows["LFU"]["faults"] == 209
    assert rows["LRU"]["fault_rate"] == 49.4
    assert rows["Optimal"]["hit_rate"] == 69.6


def test_compare_is_deterministic_for_one_seed():
    assert gui.compare({"seed": ["7"]})["rows"] == gui.compare({"seed": ["7"]})["rows"]


# ---------------------------------------------------------------- patterns
def test_patterns_keep_the_85_point_gap():
    data = gui.patterns({})
    rows = {row["pattern"]: row["rates"] for row in data["rows"]}
    assert rows["locality"]["LRU"] == 15.0
    assert rows["sequential"]["LRU"] == 100.0
    assert data["gap"] == 85


def test_patterns_give_every_policy_a_rate():
    data = gui.patterns({})
    for row in data["rows"]:
        assert set(row["rates"]) == set(data["policies"])


# ---------------------------------------------------------------- sweep
def test_sweep_levels_shrink_the_table_and_keep_the_faults():
    data = gui.sweep({"vary": ["levels"], "values": ["1,2,3,4"]})
    rows = data["rows"]
    assert [row["bytes"] for row in rows] == [2048, 640, 608, 608]
    assert {row["faults"] for row in rows} == {247}


def test_sweep_tlb_size_cannot_pass_the_page_hit_rate():
    data = gui.sweep({"vary": ["tlb-size"], "values": ["1,2,4,8,16,32"]})
    for row in data["rows"]:
        assert row["tlb_hit_rate"] <= row["hit_rate"] + 1e-9


def test_sweep_rejects_an_unknown_parameter():
    with pytest.raises(gui.BadRequest):
        gui.sweep({"vary": ["frames"]})


# ---------------------------------------------------------------- simulate
def test_simulate_shows_the_four_step_trace():
    data = gui.simulate({"steps": ["4"], "levels": ["2"], "level_bits": ["4+4"],
                         "tlb": ["8"]})
    assert len(data["steps"]) == 4
    assert [step["tlb_hit"] for step in data["steps"]] == [False, False, False, True]
    assert data["steps"][0]["walk"] == "L0[0] -> L1[9]"
    assert data["steps"][3]["walk"] == ""


def test_simulate_frame_table_matches_the_loaded_pages():
    data = gui.simulate({"steps": ["4"], "levels": ["2"], "level_bits": ["4+4"]})
    assert [frame["page"] for frame in data["frames"]] == [9, 0, 1]
    assert data["free_frames"] == data["trace"]["frames"] - 3
    assert data["frames"][2]["accesses"] == 2


def test_simulate_counts_the_whole_trace():
    data = gui.simulate({})
    assert data["stats"]["accesses"] == 500
    assert data["stats"]["faults"] == 247


# ---------------------------------------------------------------- emat
def test_emat_matches_the_deck_numbers():
    data = gui.emat({"levels": ["2"], "level_bits": ["4+4"], "tlb": ["8"]})
    assert data["off_ns"] == 300.0
    assert data["on_ns"] == 210.6
    assert data["total_ms"] == 3.95


def test_emat_separates_the_fault_cost_from_the_memory_cost():
    data = gui.emat({"levels": ["2"], "level_bits": ["4+4"]})
    assert data["on_ns"] == 210.6
    assert data["fault_cost_ms"] == 3.95
    assert data["fault_cost_ms"] > data["on_ns"] / 1e6 * 100


# ---------------------------------------------------------------- parity
def test_parity_reproduces_every_phase_one_number():
    data = gui.parity({})
    assert data["all_match"] is True
    hits = {row["policy"]: row["phase1"].split(" ")[0] for row in data["rows"]}
    assert hits == {"FIFO": "225", "LRU": "253", "Optimal": "348"}


# ---------------------------------------------------------------- http
@pytest.fixture()
def server():
    httpd = gui.make_server(port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        yield base
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.headers.get("Content-Type"), response.read()


def test_the_page_is_served_with_the_panels(server):
    status, content_type, body = _get(server + "/")
    assert status == 200
    assert "text/html" in content_type
    html = body.decode("utf-8")
    assert 'dir="rtl"' in html
    for panel in ("translate", "compare", "patterns", "sweep", "simulate", "emat", "parity"):
        assert f'data-api="{panel}"' in html


def test_the_json_endpoint_answers(server):
    status, content_type, body = _get(server + "/api/compare?accesses=500&frames=10")
    assert status == 200
    assert "application/json" in content_type
    data = json.loads(body)
    assert data["rows"][0]["policy"] == "FIFO"


def test_a_bad_parameter_is_a_400_with_a_message(server):
    with pytest.raises(urllib.error.HTTPError) as info:
        _get(server + "/api/compare?frames=9999")
    assert info.value.code == 400
    assert "frames" in json.loads(info.value.read())["error"]


def test_an_unknown_panel_is_a_404(server):
    with pytest.raises(urllib.error.HTTPError) as info:
        _get(server + "/api/nothing")
    assert info.value.code == 404
