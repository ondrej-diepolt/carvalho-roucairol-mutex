from cr_mutex.clock import LamportClock
from cr_mutex.logging_setup import setup_logging


def test_line_has_lamport_time_and_node_id_and_goes_to_file(tmp_path):
    clock = LamportClock()
    log = setup_logging("10.0.0.1:8001", clock, log_dir=tmp_path)

    clock.tick()
    clock.tick()
    log.info("recv REQUEST from 10.0.0.2:8001")

    text = (tmp_path / "10.0.0.1_8001.log").read_text(encoding="utf-8")
    assert "[L=0002] [10.0.0.1:8001] recv REQUEST from 10.0.0.2:8001" in text


def test_line_goes_to_console(tmp_path, capsys):
    clock = LamportClock()
    log = setup_logging("10.0.0.1:8002", clock, log_dir=tmp_path)

    log.info("enter CS")

    assert "[L=0000] [10.0.0.1:8002] enter CS" in capsys.readouterr().out


def test_clock_is_read_when_the_line_is_logged(tmp_path):
    clock = LamportClock()
    log = setup_logging("10.0.0.1:8003", clock, log_dir=tmp_path)

    log.info("first")
    clock.update(41)
    log.info("second")

    text = (tmp_path / "10.0.0.1_8003.log").read_text(encoding="utf-8")
    assert "[L=0000] [10.0.0.1:8003] first" in text
    assert "[L=0042] [10.0.0.1:8003] second" in text


def test_two_nodes_in_one_process_log_separately(tmp_path):
    log_a = setup_logging("10.0.0.1:8004", LamportClock(), log_dir=tmp_path)
    log_b = setup_logging("10.0.0.1:8005", LamportClock(), log_dir=tmp_path)

    log_a.info("from A")
    log_b.info("from B")

    text_a = (tmp_path / "10.0.0.1_8004.log").read_text(encoding="utf-8")
    assert "from A" in text_a
    assert "from B" not in text_a


def test_setting_up_twice_does_not_duplicate_lines(tmp_path):
    clock = LamportClock()
    setup_logging("10.0.0.1:8006", clock, log_dir=tmp_path)
    log = setup_logging("10.0.0.1:8006", clock, log_dir=tmp_path)

    log.info("once")

    text = (tmp_path / "10.0.0.1_8006.log").read_text(encoding="utf-8")
    assert text.count("once") == 1
