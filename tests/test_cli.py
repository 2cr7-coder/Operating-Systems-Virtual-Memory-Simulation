import pytest

import main


def test_compare_prints_every_policy(capsys):
    assert main.main(["compare", "--accesses", "200", "--working-set", "20"]) == 0
    out = capsys.readouterr().out
    for policy in ("FIFO", "LRU", "Optimal", "Clock", "LFU"):
        assert policy in out


def test_parity_prints_a_match(capsys):
    assert main.main(["parity"]) == 0
    assert "every phase 1 number is reproduced" in capsys.readouterr().out


def test_translate_prints_the_physical_address(capsys):
    assert main.main(["translate", "--address", "0x1A3C", "--levels", "2",
                      "--level-bits", "4+4"]) == 0
    out = capsys.readouterr().out
    assert "0x053C" in out
    assert "L0[1] -> L1[10]" in out


def test_an_unknown_sweep_is_an_error():
    with pytest.raises(SystemExit) as exc:
        main.main(["sweep", "--vary", "nothing"])
    assert exc.value.code == 2
