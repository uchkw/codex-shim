from __future__ import annotations

import json

import codex_shim.cli as cli


def _write_settings(path):
    path.write_text(
        json.dumps(
            {
                "customModels": [
                    {
                        "model": "local-model",
                        "displayName": "Local Model",
                        "provider": "openai",
                        "baseUrl": "http://example.test/v1",
                    }
                ]
            }
        )
    )


def _patch_runtime_paths(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(cli, "RUNTIME_DIR", runtime)
    monkeypatch.setattr(cli, "CATALOG_PATH", runtime / "custom_model_catalog.json")
    monkeypatch.setattr(cli, "CONFIG_PATH", runtime / "config.toml")
    monkeypatch.setattr(cli, "ACTIVE_MODEL_PATH", runtime / "active_model")
    monkeypatch.setattr(cli, "PID_PATH", runtime / "shim.pid")
    monkeypatch.setattr(cli, "LOG_PATH", runtime / "shim.log")
    monkeypatch.setattr(cli, "CODEX_CONFIG_PATH", tmp_path / "home" / ".codex" / "config.toml")
    monkeypatch.setattr(cli, "CODEX_CONFIG_BACKUP_PATH", runtime / "config.toml.before-codex-shim")
    return runtime


def test_model_use_stores_runtime_default_without_touching_global_config(monkeypatch, tmp_path):
    # `codex-shim model use` 相当の処理が，選択モデルを runtime 側だけへ保存し，global な `~/.codex/config.toml` を作らないことを確認する．
    _patch_runtime_paths(monkeypatch, tmp_path)
    settings = tmp_path / "settings.json"
    _write_settings(settings)

    active = cli.set_active_model(settings, 8765, "local-model")

    assert active == "local-model"
    assert cli.ACTIVE_MODEL_PATH.read_text().strip() == "local-model"
    assert 'model = "local-model"' in cli.CONFIG_PATH.read_text()
    assert not cli.CODEX_CONFIG_PATH.exists()


def test_override_args_use_runtime_default(monkeypatch, tmp_path):
    # `codex-shim codex -- ...` が，global config ではなく runtime の active model から inline override を作ることを確認する．
    _patch_runtime_paths(monkeypatch, tmp_path)
    settings = tmp_path / "settings.json"
    _write_settings(settings)
    cli.set_active_model(settings, 8765, "local-model")

    args = cli._override_args(settings, 8765)

    assert "-c" in args
    assert 'model="local-model"' in args
    assert 'model_provider="factory_byok_shim"' in args


def test_exec_codex_app_launches_plain_desktop_after_managed_config(monkeypatch, tmp_path):
    # Desktop 本体は自前の app-server を起動して `~/.codex/config.toml` を読むため，launch helper は inline override を渡さず plain な `codex app` だけを呼ぶことを確認する．
    _patch_runtime_paths(monkeypatch, tmp_path)
    settings = tmp_path / "settings.json"
    _write_settings(settings)
    cli.set_active_model(settings, 8765, "local-model")
    captured = {}

    monkeypatch.setattr(cli, "_quit_codex_app", lambda: None)
    monkeypatch.setattr(cli, "_foreground_codex_app", lambda: None)
    monkeypatch.setattr(cli.subprocess, "Popen", lambda args: captured.setdefault("args", args))

    cli.exec_codex_app("/tmp/workspace")

    assert captured["args"] == ["codex", "app", "/tmp/workspace"]


def test_app_command_installs_managed_config_before_launch(monkeypatch, tmp_path):
    # `codex-shim app` は Desktop の内部 app-server に inline override を渡せないため，選択済み model slug で managed config を入れてから app 起動へ進むことを確認する．
    _patch_runtime_paths(monkeypatch, tmp_path)
    settings = tmp_path / "settings.json"
    _write_settings(settings)
    calls = {}

    monkeypatch.setattr(cli, "generate", lambda settings_path, port, model_slug=None: "local-model")
    monkeypatch.setattr(cli, "ensure_started", lambda settings_path, port: calls.setdefault("started", (settings_path, port)))
    monkeypatch.setattr(cli, "install_codex_config", lambda settings_path, port, model_slug=None: calls.setdefault("installed", (settings_path, port, model_slug)))
    monkeypatch.setattr(cli, "exec_codex_app", lambda path: calls.setdefault("launched", path))

    assert cli.main(["--settings", str(settings), "app", "/tmp/workspace"]) == 0
    assert calls["started"] == (settings, 8765)
    assert calls["installed"] == (settings, 8765, "local-model")
    assert calls["launched"] == "/tmp/workspace"


def test_stop_terminates_listener_when_pid_file_is_stale(monkeypatch, tmp_path):
    # pid file が古く，実際の daemon PID と一致しない場合でも，health が通る listen PID を検出して停止し，stale pid file を削除することを確認する．
    _patch_runtime_paths(monkeypatch, tmp_path)
    cli.PID_PATH.parent.mkdir(parents=True)
    cli.PID_PATH.write_text("111\n")
    running = {222}
    killed = []

    monkeypatch.setattr(cli, "_healthy", lambda port: True)
    monkeypatch.setattr(cli, "_listener_pids", lambda port: [222])
    monkeypatch.setattr(cli, "_pid_running", lambda pid: pid in running)

    def fake_kill(pid, sig):
        killed.append((pid, sig))
        running.discard(pid)

    monkeypatch.setattr(cli.os, "kill", fake_kill)

    assert cli.stop(8765) == 0
    assert killed == [(222, cli.signal.SIGTERM)]
    assert not cli.PID_PATH.exists()
