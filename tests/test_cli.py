"""Tests for the HoneyDB CLI."""

from __future__ import annotations

import json

import pytest

from honeydb import cli

BASE = "https://honeydb.io/api"
CREDS = ["--api-id", "id", "--api-key", "key"]


def run(argv, requests_mock=None):
    return cli.main([*CREDS, *argv])


def test_no_command_prints_help(capsys):
    assert cli.main([]) == 2
    out = capsys.readouterr().out
    assert "usage:" in out


def test_missing_credentials_errors(monkeypatch):
    monkeypatch.delenv("HONEYDB_API_ID", raising=False)
    monkeypatch.delenv("HONEYDB_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        cli.main(["services"])


def test_services_command(capsys, requests_mock):
    requests_mock.get(f"{BASE}/services", json=["ssh", "http"])
    assert run(["services"]) == 0
    assert json.loads(capsys.readouterr().out) == ["ssh", "http"]


def test_pretty_output(capsys, requests_mock):
    requests_mock.get(f"{BASE}/services", json=["ssh"])
    run(["--pretty", "services"])
    assert "\n" in capsys.readouterr().out.strip()


def test_ip_view_flag(capsys, requests_mock):
    m = requests_mock.get(f"{BASE}/ip/8.8.8.8/geo", json={"country": "US"})
    run(["ip", "8.8.8.8", "--geo"])
    assert m.last_request.path == "/api/ip/8.8.8.8/geo"


def test_ip_default_full_context(requests_mock):
    m = requests_mock.get(f"{BASE}/ip/8.8.8.8", json={})
    run(["ip", "8.8.8.8"])
    assert m.last_request.path == "/api/ip/8.8.8.8"


def test_asns_days_7(requests_mock):
    m = requests_mock.get(f"{BASE}/asns-7d", json=[])
    run(["asns", "--days", "7"])
    assert m.last_request.path == "/api/asns-7d"


def test_asn_prefixes(requests_mock):
    m = requests_mock.get(f"{BASE}/asn/15169/prefixes", json=[])
    run(["asn", "15169", "--prefixes"])
    assert m.last_request.path == "/api/asn/15169/prefixes"


def test_asn_default_no_flag(requests_mock):
    m = requests_mock.get(f"{BASE}/asn/15169", json={})
    run(["asn", "15169"])
    assert m.last_request.path == "/api/asn/15169"


def test_asn_risk_flag(requests_mock):
    m = requests_mock.get(f"{BASE}/asn/15169/risk", json={})
    run(["asn", "15169", "--risk"])
    assert m.last_request.path == "/api/asn/15169/risk"


def test_asn_risk_and_prefixes_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        run(["asn", "15169", "--risk", "--prefixes"])


def test_asn_risk_command_no_flags(requests_mock):
    m = requests_mock.get(f"{BASE}/asn-risk", json={})
    assert run(["asn-risk"]) == 0
    assert m.last_request.path == "/api/asn-risk"
    assert m.last_request.qs == {}


def test_asn_risk_command_all_flags(requests_mock):
    m = requests_mock.get(f"{BASE}/asn-risk", json={})
    run(["asn-risk", "--period", "2026-07", "--limit", "all", "--scanners", "only"])
    assert m.last_request.qs == {
        "period": ["2026-07"],
        "limit": ["all"],
        "scanners": ["only"],
    }


def test_asn_risk_command_numeric_limit(requests_mock):
    # --limit arrives as a string and must reach the API unconverted.
    m = requests_mock.get(f"{BASE}/asn-risk", json={})
    assert run(["asn-risk", "--limit", "25"]) == 0
    assert m.last_request.qs == {"limit": ["25"]}


def test_asn_risk_invalid_scanners_exits(requests_mock):
    with pytest.raises(SystemExit):
        run(["asn-risk", "--scanners", "nope"])


def test_asn_risk_invalid_period_returns_1(capsys, requests_mock):
    assert run(["asn-risk", "--period", "2026-13"]) == 1
    assert "error:" in capsys.readouterr().err


def test_asn_risk_command_pretty(capsys, requests_mock):
    requests_mock.get(f"{BASE}/asn-risk", json={"report_month": "2026-08"})
    assert run(["asn-risk", "--limit", "5", "--pretty"]) == 0
    assert "\n" in capsys.readouterr().out.strip()


def test_asn_risk_flag_pretty(capsys, requests_mock):
    requests_mock.get(f"{BASE}/asn/15169/risk", json={"asn": "15169"})
    assert run(["asn", "15169", "--risk", "--pretty"]) == 0
    assert "\n" in capsys.readouterr().out.strip()


def test_monitors_create_bad_json_returns_1(capsys, requests_mock):
    # json.JSONDecodeError subclasses ValueError, which main() now catches.
    assert run(["monitors", "create", "--json", "{bad"]) == 1
    assert "error:" in capsys.readouterr().err


def test_monitors_list(requests_mock):
    m = requests_mock.get(f"{BASE}/monitors", json=[])
    run(["monitors", "list"])
    assert m.last_request.path == "/api/monitors"


def test_global_flag_after_nested_subcommand(capsys, requests_mock):
    # --pretty must be accepted after a nested subcommand action too.
    requests_mock.get(f"{BASE}/monitors", json=[{"id": 1}])
    assert run(["monitors", "list", "--pretty"]) == 0
    assert "\n" in capsys.readouterr().out.strip()


def test_monitors_create_inline_json(requests_mock):
    m = requests_mock.put(f"{BASE}/monitors", json={"ok": True})
    run(["monitors", "create", "--json", '{"monitor_type": "asn"}'])
    assert m.last_request.json() == [{"monitor_type": "asn"}]


def test_monitors_delete(requests_mock):
    m = requests_mock.delete(f"{BASE}/monitors", json={})
    run(["monitors", "delete", "--id", "1", "2"])
    assert m.last_request.json() == {"ids": [1, 2]}


def test_datacenter(requests_mock):
    m = requests_mock.get(f"{BASE}/datacenter/aws", json=[])
    run(["datacenter", "aws"])
    assert m.last_request.path == "/api/datacenter/aws"


@pytest.mark.parametrize(
    "argv", [["ipinfo", "1.2.3.4"], ["netinfo", "lookup", "1.2.3.4"]]
)
def test_retired_commands_exit_2(requests_mock, argv):
    with pytest.raises(SystemExit) as excinfo:
        run(argv)
    assert excinfo.value.code == 2
    assert requests_mock.called is False


def test_sensor_data_count(requests_mock):
    m = requests_mock.get(f"{BASE}/sensor-data/count/mydata", json={"count": 1})
    run(["sensor-data", "--date", "2025-04-01", "--count"])
    assert m.last_request.qs["sensor-data-date"] == ["2025-04-01"]


def test_api_error_returns_1(capsys, requests_mock):
    requests_mock.get(f"{BASE}/services", status_code=401, text="denied")
    assert run(["services"]) == 1
    assert "error:" in capsys.readouterr().err


def test_global_flags_after_subcommand(capsys, requests_mock):
    # --pretty / credentials must work when given after the subcommand too.
    requests_mock.get(f"{BASE}/services", json=["ssh"])
    assert cli.main(["services", "--api-id", "id", "--api-key", "key", "--pretty"]) == 0
    assert "\n" in capsys.readouterr().out.strip()


def test_env_credentials(monkeypatch, requests_mock):
    monkeypatch.setenv("HONEYDB_API_ID", "envid")
    monkeypatch.setenv("HONEYDB_API_KEY", "envkey")
    m = requests_mock.get(f"{BASE}/services", json=[])
    assert cli.main(["services"]) == 0
    assert m.last_request.headers["X-HoneyDb-ApiId"] == "envid"


# -- bad-hosts --format -----------------------------------------------------

CSV_BODY = "remote_host,count,last_seen\n1.2.3.4,10,2026-10-08\n"
CSV_HEADERS = {"Content-Type": "text/csv; charset=utf-8"}


@pytest.mark.parametrize("extra", [[], ["--format", "json"]])
def test_bad_hosts_json_output(capsys, requests_mock, extra):
    m = requests_mock.get(f"{BASE}/bad-hosts", json=[{"remote_host": "1.2.3.4"}])
    assert run(["bad-hosts", *extra]) == 0
    assert json.loads(capsys.readouterr().out) == [{"remote_host": "1.2.3.4"}]
    assert m.last_request.query == ""


@pytest.mark.parametrize("extra", [[], ["--pretty"]])
def test_bad_hosts_csv_output_is_raw(capfdbinary, requests_mock, extra):
    m = requests_mock.get(f"{BASE}/bad-hosts", text=CSV_BODY, headers=CSV_HEADERS)
    assert run(["bad-hosts", "--format", "csv", *extra]) == 0
    # byte-for-byte: not JSON-quoted, no added newline, no \r\n translation
    assert capfdbinary.readouterr().out == CSV_BODY.encode("utf-8")
    assert m.last_request.qs == {"format": ["csv"]}


@pytest.mark.parametrize(
    ("extra", "path"),
    [
        (["--mydata"], "/api/bad-hosts/mydata"),
        (["--service", "ssh"], "/api/bad-hosts/ssh"),
        (["--service", "ssh", "--mydata"], "/api/bad-hosts/ssh/mydata"),
    ],
)
def test_bad_hosts_csv_ignored_returns_json(capsys, requests_mock, extra, path):
    m = requests_mock.get(
        f"https://honeydb.io{path}", json=[{"remote_host": "9.9.9.9"}]
    )
    assert run(["bad-hosts", "--format", "csv", *extra]) == 0
    assert json.loads(capsys.readouterr().out) == [{"remote_host": "9.9.9.9"}]
    assert m.last_request.path == path
    assert m.last_request.query == ""


def test_bad_hosts_invalid_format_exits_2(requests_mock):
    m = requests_mock.get(f"{BASE}/bad-hosts", json=[])
    with pytest.raises(SystemExit) as info:
        run(["bad-hosts", "--format", "xml"])
    assert info.value.code == 2
    assert not m.called


def test_bad_hosts_csv_503_returns_1(capsys, requests_mock):
    requests_mock.get(
        f"{BASE}/bad-hosts",
        status_code=503,
        json={"status": "Service temporarily unavailable. Please retry."},
        headers={"Retry-After": "30"},
    )
    assert run(["bad-hosts", "--format", "csv"]) == 1
    captured = capsys.readouterr()
    assert "error:" in captured.err
    assert captured.out == ""


def test_bad_hosts_csv_json_response_returns_1(capsys, requests_mock):
    requests_mock.get(f"{BASE}/bad-hosts", json=[{"remote_host": "1.2.3.4"}])
    assert run(["bad-hosts", "--format", "csv"]) == 1
    captured = capsys.readouterr()
    assert "error:" in captured.err
    assert captured.out == ""


def test_bad_hosts_help_lists_format(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main(["bad-hosts", "--help"])
    assert info.value.code == 0
    assert "--format" in capsys.readouterr().out


def test_json_bare_string_is_still_json_encoded(capsys, requests_mock):
    requests_mock.get(f"{BASE}/services", json="ok")
    assert run(["services"]) == 0
    assert capsys.readouterr().out == '"ok"\n'


def test_closed_pipe_exits_quietly(capsys, monkeypatch, requests_mock):
    def broken(_data, _pretty):
        raise BrokenPipeError

    requests_mock.get(f"{BASE}/services", json=["ssh"])
    monkeypatch.setattr(cli, "emit", broken)
    assert run(["services"]) == 1
    assert capsys.readouterr().err == ""


# -- bad-hosts --testnet ----------------------------------------------------


@pytest.mark.parametrize(
    ("extra", "path"),
    [
        ([], "/api/bad-hosts"),
        (["--mydata"], "/api/bad-hosts/mydata"),
        (["--service", "ssh"], "/api/bad-hosts/ssh"),
        (["--service", "ssh", "--mydata"], "/api/bad-hosts/ssh/mydata"),
    ],
)
def test_bad_hosts_testnet_include(capsys, requests_mock, extra, path):
    m = requests_mock.get(
        f"https://honeydb.io{path}", json=[{"remote_host": "192.0.2.1"}]
    )
    assert run(["bad-hosts", "--testnet", "include", *extra]) == 0
    assert json.loads(capsys.readouterr().out) == [{"remote_host": "192.0.2.1"}]
    assert m.last_request.path == path
    assert m.last_request.query == "testnet=include"


def test_bad_hosts_testnet_with_csv(capfdbinary, requests_mock):
    m = requests_mock.get(f"{BASE}/bad-hosts", text=CSV_BODY, headers=CSV_HEADERS)
    assert run(["bad-hosts", "--format", "csv", "--testnet", "include"]) == 0
    assert capfdbinary.readouterr().out == CSV_BODY.encode("utf-8")
    assert m.last_request.qs == {"format": ["csv"], "testnet": ["include"]}


def test_bad_hosts_invalid_testnet_exits_2(requests_mock):
    m = requests_mock.get(f"{BASE}/bad-hosts", json=[])
    with pytest.raises(SystemExit) as info:
        run(["bad-hosts", "--testnet", "only"])
    assert info.value.code == 2
    assert not m.called


def test_bad_hosts_help_lists_testnet(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main(["bad-hosts", "--help"])
    assert info.value.code == 0
    assert "--testnet" in capsys.readouterr().out


# -- cve-report, domains, captured-files -------------------------------------


@pytest.mark.parametrize(
    ("argv", "path", "query"),
    [
        (["cve-report"], "/cve-report", ""),
        (["cve-report", "--period", "2026-10"], "/cve-report", "period=2026-10"),
        (["cve-report", "--limit", "all"], "/cve-report", "limit=all"),
        (["domains"], "/domains", ""),
        (["domains", "--index"], "/domains/index", ""),
        (["domains", "--root-domains"], "/domains/root-domains", ""),
        (["domains", "example.com"], "/domains/example.com", ""),
        (["captured-files"], "/captured-files", ""),
        (
            ["captured-files", "--day", "2026-12-13"],
            "/captured-files/daily/2026-12-13",
            "",
        ),
        (
            ["captured-files", "--sha256", "ab" * 32],
            f"/captured-files/sample/{'ab' * 32}",
            "",
        ),
        (["ip", "1.2.3.4", "--captured-files"], "/ip/1.2.3.4/captured-files", ""),
    ],
)
def test_new_commands_request(capsys, requests_mock, argv, path, query):
    m = requests_mock.get(f"{BASE}{path}", json=[])
    assert run(argv) == 0
    assert m.last_request.path == f"/api{path}"
    assert m.last_request.query == query


@pytest.mark.parametrize(
    "argv",
    [
        ["domains", "example.com", "--index"],
        ["domains", "--index", "--root-domains"],
        ["captured-files", "--day", "2026-12-13", "--sha256", "ab" * 32],
    ],
)
def test_new_commands_exclusive_options_exit_2(requests_mock, argv):
    with pytest.raises(SystemExit) as info:
        run(argv)
    assert info.value.code == 2
    assert requests_mock.called is False


@pytest.mark.parametrize(
    "argv", [["domains", ""], ["domains", ".."], ["captured-files", "--day", ""]]
)
def test_new_commands_bad_value_returns_1(capsys, requests_mock, argv):
    assert run(argv) == 1
    assert "error: Invalid" in capsys.readouterr().err
    assert requests_mock.called is False
