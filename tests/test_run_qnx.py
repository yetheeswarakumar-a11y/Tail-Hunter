import json
import pathlib
import subprocess
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import pytest

from host import run_qnx


def _invoke(monkeypatch, tmp_path, stats, defense="none", guard="", safety_prio=0, returncode=0):
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"duration_s": 12}), encoding="utf-8")
    out = tmp_path / "out"
    samples = "cycle,lateness_us\n" + "".join(f"{i},100\n" for i in range(1600))
    stdout = (
        f"{run_qnx.STATS}\n{stats}\n{run_qnx.GUARD}\n{guard}\n{run_qnx.ATK}\n\n"
        f"{run_qnx.MARK}\n{samples}"
    )
    completed = subprocess.CompletedProcess([], returncode, stdout, "")
    monkeypatch.setattr(run_qnx.subprocess, "run", lambda *args, **kwargs: completed)
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_qnx.py", str(cfg), str(out), "--local", str(tmp_path), "--safety-prio", str(safety_prio),
         "--defense", defense],
    )
    return out


def _successful_remote_stdout():
    samples = "cycle,lateness_us\n" + "".join(f"{i},100\n" for i in range(1600))
    return (
        f"{run_qnx.STATS}\ncycles=1600 period=10ms deadline=5000us\n"
        f"{run_qnx.GUARD}\n{{\"stalls\":[],\"restart_launches\":0}}\n"
        f"{run_qnx.ATK}\n\n{run_qnx.MARK}\n{samples}"
    )


def test_run_qnx_rejects_invalid_scheduler_status(monkeypatch, tmp_path):
    out = _invoke(
        monkeypatch, tmp_path, "RUN INVALID: SCHED_FIFO priority 50 not applied",
        safety_prio=50,
    )
    with pytest.raises(SystemExit, match="safety loop reported an invalid run"):
        run_qnx.main()
    assert not out.exists()


def test_run_qnx_rejects_invalid_safety_loop_result(monkeypatch, tmp_path):
    out = _invoke(
        monkeypatch, tmp_path,
        "RUN INVALID: could not allocate sorted timing samples",
    )
    with pytest.raises(SystemExit, match="safety loop reported an invalid run"):
        run_qnx.main()
    assert not out.exists()


def test_run_qnx_accepts_non_realtime_status(monkeypatch, tmp_path):
    out = _invoke(monkeypatch, tmp_path, "cycles=1600 period=10ms deadline=5000us")
    run_qnx.main()
    assert (out / "latencies.csv").exists()
    assert (out / "summary.json").exists()


def test_run_qnx_rejects_nonzero_process_status_even_with_csv(monkeypatch, tmp_path):
    out = _invoke(
        monkeypatch, tmp_path, "cycles=1600 period=10ms deadline=5000us",
        returncode=1,
    )
    with pytest.raises(SystemExit, match="run failed \\(exit 1\\)"):
        run_qnx.main()
    assert not out.exists()


def test_parse_samples_preserves_zero_and_rejects_negative():
    assert run_qnx.parse_samples("===CSV===\ncycle,lateness_us\n0,0.000\n") == [0]
    with pytest.raises(RuntimeError, match="bad CSV line"):
        run_qnx.parse_samples("===CSV===\ncycle,lateness_us\n0,-0.001\n")


def test_build_script_propagates_safety_loop_exit_status():
    script = run_qnx.build_script({"duration_s": 12}, 10, 0, "none", 5000)
    assert 'LOOP_PID=$!' in script
    assert 'wait "$LOOP_PID"' in script
    assert script.endswith('exit "$LOOP_STATUS"\n')


def test_ssh_command_quotes_remote_directory_and_stops_on_cd_failure(monkeypatch, tmp_path):
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"duration_s": 12}), encoding="utf-8")
    out = tmp_path / "out"
    completed = subprocess.CompletedProcess([], 0, _successful_remote_stdout(), "")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return completed

    monkeypatch.setattr(run_qnx.subprocess, "run", fake_run)
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_qnx.py", str(cfg), str(out), "--remote-dir", "/tmp/unbreakable dir"],
    )
    run_qnx.main()

    remote_command = captured["command"][-1]
    assert "RUN_BASE='/tmp/unbreakable dir'" in remote_command
    assert 'cd "$RUN_BASE" ||' in remote_command


def test_ssh_invocations_get_distinct_workspaces_and_heartbeats(monkeypatch, tmp_path):
    run_ids = ["a" * 32, "b" * 32]
    uuid_values = iter(uuid.UUID(hex=run_id) for run_id in run_ids)
    monkeypatch.setattr(run_qnx.uuid, "uuid4", lambda: next(uuid_values))
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, _successful_remote_stdout(), "")

    monkeypatch.setattr(run_qnx.subprocess, "run", fake_run)
    for index in range(2):
        cfg = tmp_path / f"cfg-{index}.json"
        cfg.write_text(json.dumps({
            "duration_s": 12, "cpu_hogs": 1, "flood_rate": 500,
            "memory_mb": 16, "crash_at_ms": 2000,
        }), encoding="utf-8")
        out = tmp_path / f"out-{index}"
        monkeypatch.setattr(
            sys,
            "argv",
            ["run_qnx.py", str(cfg), str(out), "--defense", "guardian",
             "--remote-dir", "/tmp/qnx target"],
        )
        run_qnx.main()
        assert (out / "latencies.csv").exists()
        assert json.loads((out / "summary.json").read_text(encoding="utf-8"))["n_samples"] == 1200

    remote_commands = [command[-1] for command in commands]
    assert len(remote_commands) == 2
    for run_id, remote_command in zip(run_ids, remote_commands):
        assert f"RUN_WORKSPACE=unbreakable-{run_id}" in remote_command
        assert f"HEARTBEAT_FILE=/dev/shmem/ub_{run_id}" in remote_command
        assert f"-H /ub_{run_id}" in remote_command
        assert f"-n /ub_{run_id}" in remote_command
    assert f"unbreakable-{run_ids[0]}" not in remote_commands[1]
    assert f"unbreakable-{run_ids[1]}" not in remote_commands[0]


def test_remote_intermediates_and_cleanup_are_run_scoped():
    run_ids = ["c" * 32, "d" * 32]
    cfg = {
        "duration_s": 12, "cpu_hogs": 1, "flood_rate": 500,
        "memory_mb": 16, "crash_at_ms": 2000,
    }
    commands = [
        run_qnx.build_remote_command(cfg, 10, 0, "guardian", 5000, "/tmp/qnx", run_id)
        for run_id in run_ids
    ]

    for index, (run_id, command) in enumerate(zip(run_ids, commands)):
        workspace_enter = command.index('cd "$RUN_WORKSPACE"')
        for path in ("lat_run.csv", "atk.log", "loop_stats.txt", "guard.json",
                     "guard.err", "atk.sh"):
            assert path in command[workspace_enter:]
        assert "../safety_loop" in command
        assert "../cpu_hog" in command
        assert "../msg_flood" in command
        assert "../mem_pressure" in command
        assert "../crash_after" in command
        assert "rm -rf \"$RUN_WORKSPACE\"" in command
        assert 'rm -f "$HEARTBEAT_FILE"' in command
        assert "trap cleanup 0" in command
        assert "/dev/shmem/ub_run" not in command
        assert "rm -f lat_run.csv" not in command
        assert run_ids[1 - index] not in command


def test_workspace_creation_failure_is_reported_without_host_outputs(monkeypatch, tmp_path, capsys):
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"duration_s": 12}), encoding="utf-8")
    out = tmp_path / "out"
    completed = subprocess.CompletedProcess(
        [], 1, "", "RUN INVALID: cannot create remote workspace unbreakable"
    )
    monkeypatch.setattr(run_qnx.subprocess, "run", lambda *args, **kwargs: completed)
    monkeypatch.setattr(run_qnx.uuid, "uuid4", lambda: uuid.UUID(hex="e" * 32))
    monkeypatch.setattr(
        sys, "argv",
        ["run_qnx.py", str(cfg), str(out), "--remote-dir", "/tmp/qnx"],
    )

    with pytest.raises(SystemExit, match="run failed \\(exit 1\\)"):
        run_qnx.main()
    assert "cannot create remote workspace" in capsys.readouterr().err
    assert not out.exists()

    script = run_qnx.build_remote_command(
        {"duration_s": 12}, 10, 0, "none", 5000, "/tmp/qnx", "e" * 32
    )
    assert script.index('if ! mkdir "$RUN_WORKSPACE"') < script.index("trap cleanup 0")
    assert "exit 1" in script[script.index('if ! mkdir "$RUN_WORKSPACE"'):]


def test_run_qnx_rejects_missing_scheduler_confirmation(monkeypatch, tmp_path):
    out = _invoke(
        monkeypatch, tmp_path, "cycles=1600 period=10ms deadline=5000us",
        safety_prio=50,
    )
    with pytest.raises(SystemExit, match="did not confirm"):
        run_qnx.main()
    assert not out.exists()


def test_run_qnx_rejects_guardian_startup_failure(monkeypatch, tmp_path):
    guard = '{"stalls":[],"restarts":0}\nGUARDIAN INVALID: child execution failed'
    out = _invoke(
        monkeypatch, tmp_path, "cycles=1600 period=10ms deadline=5000us",
        defense="guardian", guard=guard,
    )
    with pytest.raises(SystemExit, match="guardian reported an invalid run"):
        run_qnx.main()
    assert not out.exists()
