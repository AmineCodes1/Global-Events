"""Static checks for container and NiFi schema configuration."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from analytics.lake_report import configure_azure_secret
from scripts.healthcheck import adls

ROOT = Path(__file__).resolve().parents[1]


def test_compose_uses_pinned_images_and_expected_services():
    compose = yaml.safe_load(
        (ROOT / "docker" / "docker-compose.yml").read_text(encoding="utf-8")
    )
    services = compose["services"]
    assert {"postgres", "nifi", "grafana", "mock-api", "azurite"} <= set(services)
    for service in services.values():
        image = service.get("image")
        if image:
            assert ":latest" not in image
            assert "${" in image or ":" in image


def test_nifi_custom_scripts_mount_does_not_shadow_startup_scripts():
    compose = yaml.safe_load(
        (ROOT / "docker" / "docker-compose.yml").read_text(encoding="utf-8")
    )
    nifi = compose["services"]["nifi"]
    mounts = nifi["volumes"]

    assert "../nifi/scripts:/opt/nifi/custom-scripts:ro" in mounts
    targets = [
        mount["target"] if isinstance(mount, dict) else mount.split(":", 2)[1]
        for mount in mounts
    ]
    assert all(not target.startswith("/opt/nifi/scripts") for target in targets)
    demo_mounts = {
        (mount["source"], mount["target"], mount.get("read_only", False))
        for mount in mounts
        if isinstance(mount, dict)
        and mount.get("target", "").startswith("/opt/nifi-demo/")
    }
    assert demo_mounts == {
        (r"C:\NiFi_DEMO\source", "/opt/nifi-demo/source", False),
        (r"C:\NiFi_DEMO\valid", "/opt/nifi-demo/valid", False),
        (r"C:\NiFi_DEMO\quarantine", "/opt/nifi-demo/quarantine", False),
    }


def test_avro_schema_files_are_valid_json_records():
    for schema_path in (ROOT / "nifi" / "schemas").glob("*.avsc"):
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        assert schema["type"] == "record"
        assert schema["fields"]


def test_firms_query_casts_csv_header_fields_before_numeric_operations():
    sql = (ROOT / "nifi" / "queries" / "firms_shape.sql").read_text(
        encoding="utf-8"
    )
    flow = json.loads(
        (ROOT / "nifi" / "flow-definitions" / "12-ingest-firms.json").read_text(
            encoding="utf-8"
        )
    )
    processor = next(
        processor
        for processor in flow["flowContents"]["processors"]
        if processor["name"] == "Filter and shape fire detections"
    )

    assert "CAST(latitude AS DOUBLE)" in sql
    assert "CAST(longitude AS DOUBLE)" in sql
    assert "CAST(frp AS DOUBLE) >= 100" in sql
    assert processor["properties"]["fires"].strip() == sql.strip()


def test_shell_scripts_use_unix_line_endings():
    for script_path in ROOT.rglob("*.sh"):
        assert b"\r\n" not in script_path.read_bytes()


def test_python_dockerfiles_pin_patch_versions():
    for dockerfile in ROOT.rglob("Dockerfile"):
        for line in dockerfile.read_text(encoding="utf-8").splitlines():
            if line.startswith("FROM python:"):
                image = line.split()[1]
                tag = image.partition(":")[2]
                assert re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9._-]+)?", tag)


def test_adls_exports_use_sensitive_service_principal_parameters():
    required = {"adls.tenant.id", "adls.client.id", "adls.client.secret"}
    for flow_path in (ROOT / "nifi" / "flow-definitions").glob("*.json"):
        flow = json.loads(flow_path.read_text(encoding="utf-8"))
        parameters = flow["parameterContexts"]["events-params"]["parameters"]
        by_name = {parameter["name"]: parameter for parameter in parameters}
        assert required <= by_name.keys()
        assert all(by_name[name]["sensitive"] for name in required)
        assert by_name["adls.account.name"]["sensitive"]
        assert "adls.account.key" not in by_name

    env_example = (ROOT / "docker" / ".env.example").read_text(encoding="utf-8")
    assert "AZURE_TENANT_ID=" in env_example
    assert "AZURE_CLIENT_ID=" in env_example
    assert "AZURE_CLIENT_SECRET=" in env_example
    assert "AZURE_STORAGE_KEY=" not in env_example


def test_lake_report_configures_duckdb_with_service_principal():
    class Connection:
        query = ""
        parameters = []

        def execute(self, query, parameters):
            self.query = query
            self.parameters = parameters

    connection = Connection()
    configure_azure_secret(
        connection, "storage", "tenant", "client", "secret"
    )

    assert "PROVIDER SERVICE_PRINCIPAL" in connection.query
    assert "ACCOUNT_KEY" not in connection.query
    assert connection.parameters == ["tenant", "client", "secret", "storage"]


def test_adls_healthcheck_uses_azure_cli_login(monkeypatch):
    import subprocess

    calls = []

    def fake_run(args, *, check, stdout):
        calls.append((args, check, stdout))

    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT", "storage")
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert adls() == "containers reachable"
    assert calls[0][0][-2:] == ["--auth-mode", "login"]
    assert calls[0][1] is True


def test_grafana_dashboard_uses_supported_postgres_datasource_and_keyless_basemap():
    dashboard = json.loads(
        (
            ROOT
            / "docker"
            / "grafana"
            / "provisioning"
            / "dashboards"
            / "global-events.json"
        ).read_text(encoding="utf-8")
    )
    for panel in dashboard["panels"]:
        datasource = panel.get("datasource")
        if datasource:
            assert datasource["type"] == "grafana-postgresql-datasource"
        for target in panel.get("targets", []):
            datasource = target.get("datasource")
            if datasource:
                assert datasource["type"] == "grafana-postgresql-datasource"
            if "rawSql" in target:
                assert target["rawQuery"] is True
                assert target["editorMode"] == "code"

    geomap = next(panel for panel in dashboard["panels"] if panel["type"] == "geomap")
    assert geomap["options"]["basemap"]["type"] == "osm-standard"
    assert geomap["options"]["tooltip"]["mode"] == "details"
    assert all(layer["tooltip"] for layer in geomap["options"]["layers"])
    assert "Hover a weather marker" in geomap["description"]
    weather_query = next(
        target["rawSql"]
        for target in geomap["targets"]
        if target["refId"] == "weather"
    )
    assert "temperature_c, wind_speed_ms, precipitation_mm" in weather_query

    temperature_panel = next(panel for panel in dashboard["panels"] if panel["id"] == 9)
    assert temperature_panel["title"] == "City Temperatures"
    assert temperature_panel["gridPos"] == {"h": 7, "w": 6, "x": 18, "y": 7}
    assert (
        "city || ': ' || to_char(temperature_c"
        in temperature_panel["targets"][0]["rawSql"]
    )


def test_grafana_dashboard_provider_polls_docker_bind_mounts():
    provider = yaml.safe_load(
        (
            ROOT
            / "docker"
            / "grafana"
            / "provisioning"
            / "dashboards"
            / "dashboard.yml"
        ).read_text(encoding="utf-8")
    )
    assert provider["providers"][0]["updateIntervalSeconds"] > 10


def test_grafana_postgres_provisions_database_for_backend_and_query_editor():
    datasource = yaml.safe_load(
        (
            ROOT
            / "docker"
            / "grafana"
            / "provisioning"
            / "datasources"
            / "postgres.yml"
        ).read_text(encoding="utf-8")
    )["datasources"][0]
    assert datasource["database"] == datasource["jsonData"]["database"] == "events"


def test_alert_http_failures_use_bounded_retry_and_no_retry_uses_error_funnel():
    flow = json.loads(
        (ROOT / "nifi" / "flow-definitions" / "30-alerts.json").read_text(
            encoding="utf-8"
        )
    )["flowContents"]
    send = next(
        processor
        for processor in flow["processors"]
        if processor["name"] == "Send alert to Azure Function"
    )
    retry = next(
        processor
        for processor in flow["processors"]
        if processor["name"] == "Retry Function alert delivery"
    )
    destinations = {}
    for connection in flow["connections"]:
        if connection["source"]["id"] == send["identifier"]:
            for relationship in connection["selectedRelationships"]:
                destinations[relationship] = connection["destination"]["id"]

    dead_letter_funnel_id = next(
        connection["destination"]["id"]
        for connection in flow["connections"]
        if connection["source"]["id"] == retry["identifier"]
        and "retries_exceeded" in connection["selectedRelationships"]
    )
    retry_destinations = {
        relationship: connection["destination"]["id"]
        for connection in flow["connections"]
        if connection["source"]["id"] == retry["identifier"]
        for relationship in connection["selectedRelationships"]
    }

    assert retry["properties"]["maximum-retries"] == "3"
    assert destinations["Failure"] == retry["identifier"]
    assert destinations["Retry"] == retry["identifier"]
    assert destinations["No Retry"] == dead_letter_funnel_id
    assert retry_destinations["retry"] == send["identifier"]
    assert retry_destinations["failure"] == dead_letter_funnel_id
    assert retry_destinations["retries_exceeded"] == dead_letter_funnel_id
