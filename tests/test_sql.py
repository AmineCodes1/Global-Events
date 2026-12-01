"""Integration tests for the Postgres schema and alert engine."""

from __future__ import annotations

import os
import time
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "docker" / ".env")


@pytest.fixture
def connection():
    password = os.environ.get("PG_ADMIN_PASSWORD")
    if not password or password.startswith("<"):
        pytest.skip("PG_ADMIN_PASSWORD is not set")
    for _ in range(30):
        try:
            conn = psycopg.connect(
                host=os.environ.get("PG_TEST_HOST", "127.0.0.1"),
                port=5432,
                dbname="events",
                user=os.environ.get("PG_ADMIN_USER", "postgres"),
                password=password,
                connect_timeout=5,
                autocommit=False,
            )
            yield conn
            conn.rollback()
            conn.close()
            return
        except psycopg.OperationalError:
            time.sleep(1)
    pytest.fail("Postgres did not become available")


def test_triggers(connection):
    quake_id = f"test-quake-{uuid4()}"
    flight_id = uuid4().hex[:6]
    acq_date = time.strftime("%Y-%m-%d", time.gmtime())
    acq_time = time.strftime("%H%M", time.gmtime())
    with connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO earthquakes (
              id, event_time_epoch_ms, mag, mag_type, place, depth_km,
              longitude, latitude, tsunami, significance, url
            ) VALUES (%s, %s, 7.2, 'mww', 'Test', 10, -5.6, 36.0, 1, 1500,
                      'https://example.org')
            RETURNING event_time, ST_X(geom::geometry), ST_Y(geom::geometry)
            """,
            (quake_id, int(time.time() * 1000)),
        )
        event_time, quake_lon, quake_lat = cur.fetchone()
        assert event_time is not None
        assert (quake_lon, quake_lat) == (-5.6, 36.0)
        cur.execute(
            """
            INSERT INTO flights_latest (icao24, longitude, latitude, last_contact_epoch)
            VALUES (%s, -5.6, 36.0, %s)
            RETURNING last_contact, ST_X(geom::geometry), ST_Y(geom::geometry)
            """,
            (f"test-{flight_id}", int(time.time())),
        )
        last_contact, flight_lon, flight_lat = cur.fetchone()
        assert last_contact is not None
        assert (flight_lon, flight_lat) == (-5.6, 36.0)
        cur.execute(
            """
            INSERT INTO fires (
              latitude, longitude, acq_date, acq_time, satellite, brightness,
              frp, confidence, frp_class, daynight
            ) VALUES (36.0, -5.6, %s, %s, 'TEST', 320.0, 21.0, 'h', 'high', 'N')
            RETURNING acq_datetime, ST_X(geom::geometry), ST_Y(geom::geometry)
            """,
            (acq_date, acq_time),
        )
        fire_time, fire_lon, fire_lat = cur.fetchone()
        assert fire_time is not None
        assert (fire_lon, fire_lat) == (-5.6, 36.0)
        cur.execute(
            """
            INSERT INTO weather_current (
              location_id, city, country, latitude, longitude,
              observed_at_text
            ) VALUES (%s, 'Test', 'Test', 36.0, -5.6, '2026-01-02T03:04')
            RETURNING observed_at, ST_X(geom::geometry), ST_Y(geom::geometry)
            """,
            (f"test-weather-{uuid4()}",),
        )
        observed_at, weather_lon, weather_lat = cur.fetchone()
        assert observed_at is not None
        assert (weather_lon, weather_lat) == (-5.6, 36.0)


def test_weather_history_stores_multiple_hourly_records_idempotently(connection):
    location_id = f"test-weather-history-{uuid4()}"
    with connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO weather_history (
              location_id, observed_at_text, city, country, latitude, longitude,
              temperature_c
            ) VALUES
              (%s, '2026-11-13T00:00', 'Test', 'Test', 36.0, -5.6, 12.5),
              (%s, '2026-11-13T01:00', 'Test', 'Test', 36.0, -5.6, 13.0)
            """,
            (location_id, location_id),
        )
        cur.execute(
            """
            INSERT INTO weather_history (
              location_id, observed_at_text, city, country, latitude, longitude,
              temperature_c
            ) VALUES
              (%s, '2026-11-13T00:00', 'Test', 'Test', 36.0, -5.6, 14.0)
            ON CONFLICT (location_id, observed_at_text)
            DO UPDATE SET temperature_c = EXCLUDED.temperature_c
            """,
            (location_id,),
        )
        cur.execute(
            """
            SELECT count(*), max(temperature_c), bool_and(geom IS NOT NULL),
                   bool_and(observed_at IS NOT NULL)
            FROM weather_history
            WHERE location_id = %s
            """,
            (location_id,),
        )
        count, max_temperature, has_geometry, has_timestamps = cur.fetchone()

    assert count == 2
    assert max_temperature == 14.0
    assert has_geometry
    assert has_timestamps


def test_new_alerts_is_idempotent(connection):
    quake_id = f"test-alert-{uuid4()}"
    with connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO earthquakes (
              id, event_time_epoch_ms, mag, place, depth_km, longitude, latitude,
              source
            ) VALUES (%s, %s, 7.2, 'Alert test', 10.0, -5.6, 36.0, 'demo')
            """,
            (quake_id, int(time.time() * 1000)),
        )
        cur.execute("SELECT * FROM fn_new_alerts(5.5)")
        first = cur.fetchall()
        cur.execute("SELECT * FROM fn_new_alerts(5.5)")
        second = cur.fetchall()
        assert any(row[1] == "QUAKE" for row in first)
        assert second == []


def test_fire_cluster_alert_is_created_once(connection):
    acq_date = time.strftime("%Y-%m-%d", time.gmtime())
    acq_time = time.strftime("%H%M", time.gmtime())
    rows = [
        (36.0 + index / 1000, -5.6 + index / 1000, acq_date, acq_time, "CLUSTER", "h")
        for index in range(25)
    ]
    with connection.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO fires (
              latitude, longitude, acq_date, acq_time, satellite, confidence
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            rows,
        )
        cur.execute("SELECT * FROM fn_new_alerts(8)")
        first = cur.fetchall()
        cur.execute("SELECT * FROM fn_new_alerts(8)")
        second = cur.fetchall()

    assert any(row[1] == "FIRE_CLUSTER" for row in first)
    assert second == []
