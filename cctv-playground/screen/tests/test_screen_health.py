"""The server skeleton: health, settings, and the address it binds."""
from __future__ import annotations

import dataclasses

from fastapi.testclient import TestClient

import screen.server.__main__ as server_main
from screen.server.app import create_app


def test_health_is_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_settings_lists_the_runs(client):
    answer = client.get("/api/settings").json()
    assert answer["start_command"] == "python -m screen.server"
    first, second, third = answer["runs"]
    assert first["id"] == "20261204-121359-r1" and first["default"] is True
    assert first["name"] == "Demo site (real clips)"
    assert first["line"] == "Sunday 11 March 2018, closed all day"
    assert first["cameras"] == 7
    assert first["cards"] == 8
    assert first["minutes"] == 14
    assert first["rules_on"] is True
    assert first["start"] == "2018-03-11T13:50:00"
    assert first["duration_s"] == 840
    assert second["id"] == "20261204-141838" and second["default"] is False
    assert second["line"] == "No site records: site rules are off for this run"
    assert second["cameras"] == 15
    assert second["cards"] == 19
    assert second["minutes"] == 10
    assert second["rules_on"] is False
    assert third["id"] == "status-fixture" and third["default"] is False       # the first run again, for the camera status
    assert third["name"] == "Camera status (test fixture)"
    assert (third["cameras"], third["cards"], third["minutes"]) == (7, 8, 14) and third["rules_on"] is True
    assert set(answer["sources"]) == {"meva", "caucafall", "aboda"}
    for source in answer["sources"].values():
        assert set(source) == {"used", "show_images", "credit"}


def test_settings_answer_holds_no_path(client, settings):
    text = client.get("/api/settings").text
    assert "/Users/" not in text
    assert str(settings.root) not in text
    assert "runs/" not in text


def test_a_source_that_is_not_used_is_left_out_of_the_counts(settings):
    sources = dict(settings.sources)
    sources["caucafall"] = dataclasses.replace(sources["caucafall"], used=False)
    client = TestClient(create_app(dataclasses.replace(settings, sources=sources)))
    first = client.get("/api/settings").json()["runs"][0]
    assert first["cameras"] == 6          # CAM-04 is left out
    assert first["cards"] < 8
    assert client.get("/api/settings").json()["sources"]["caucafall"]["used"] is False


def test_the_server_binds_to_this_machine_only():
    assert server_main.HOST == "127.0.0.1"
    parser = server_main.build_parser()
    assert not any("--host" in a.option_strings for a in parser._actions)
    assert {"--settings", "--port", "--data-dir"} <= {o for a in parser._actions for o in a.option_strings}


def test_the_front_end_is_not_built_message(client, monkeypatch, tmp_path):
    import screen.server.app as app_module
    monkeypatch.setattr(app_module, "DIST", tmp_path / "no-dist")
    from screen.server.app import create_app as make
    answer = TestClient(make(client.app.state.settings)).get("/")
    assert "The front end is not built yet" in answer.text


def test_a_data_folder_outside_the_root_is_refused(tmp_path, capsys):
    code = server_main.main(["--settings", str(server_main.ROOT / "screen/tests/fixtures/settings.test.yaml"),
                             "--data-dir", str(tmp_path / "elsewhere")])
    assert code == 2
    assert "inside the cctv-playground folder" in capsys.readouterr().err


def test_the_next_free_port_is_taken_when_the_first_is_busy():
    import socket
    # a server as uvicorn starts it: address reuse on, and listening
    with socket.socket() as busy:
        busy.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        busy.bind((server_main.HOST, 0))
        busy.listen()
        taken = busy.getsockname()[1]
        assert server_main.free_port(taken) > taken


def test_a_port_that_a_server_just_left_is_free_again():
    import socket
    with socket.socket() as first:
        first.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        first.bind((server_main.HOST, 0))
        first.listen()
        port = first.getsockname()[1]
        client = socket.create_connection((server_main.HOST, port))
        connection, _ = first.accept()
        connection.close()      # the closing side keeps the port in TIME_WAIT for a while
        client.close()
    assert server_main.free_port(port) == port
