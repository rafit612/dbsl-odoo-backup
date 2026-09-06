# -*- coding: utf-8 -*-
"""
v19.0.1.3.0 — Fleet enhancements with speed violation logs and real estate fields.
"""
import logging
_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        ALTER TABLE fleet_vehicle_trip
        ADD COLUMN IF NOT EXISTS rejection_reason text,
        ADD COLUMN IF NOT EXISTS cancel_reason text,
        ADD COLUMN IF NOT EXISTS speed_alert boolean DEFAULT false,
        ADD COLUMN IF NOT EXISTS trip_category varchar DEFAULT 'other',
        ADD COLUMN IF NOT EXISTS project_site varchar,
        ADD COLUMN IF NOT EXISTS client_name varchar,
        ADD COLUMN IF NOT EXISTS plot_ref varchar
    """)

    cr.execute("""
        ALTER TABLE fleet_vehicle_trip_segment
        ADD COLUMN IF NOT EXISTS speed_exceeded boolean DEFAULT false
    """)

    cr.execute("""
        ALTER TABLE messenger_config
        ADD COLUMN IF NOT EXISTS fleet_speed_limit_kmh double precision DEFAULT 100.0
    """)

    cr.execute("""
        CREATE TABLE IF NOT EXISTS fleet_vehicle_speed_log (
            id serial PRIMARY KEY,
            trip_id integer NOT NULL REFERENCES fleet_vehicle_trip(id) ON DELETE CASCADE,
            vehicle_id integer,
            driver_id integer,
            employee_id integer,
            timestamp timestamp without time zone DEFAULT now(),
            speed_kmh double precision NOT NULL DEFAULT 0,
            limit_kmh double precision NOT NULL DEFAULT 0,
            excess_kmh double precision DEFAULT 0,
            lat double precision DEFAULT 0,
            lon double precision DEFAULT 0,
            address varchar,
            driver_notified boolean DEFAULT false,
            manager_notified boolean DEFAULT false,
            severity varchar DEFAULT 'low',
            create_uid integer,
            write_uid integer,
            create_date timestamp without time zone DEFAULT now(),
            write_date timestamp without time zone DEFAULT now()
        )
    """)
    cr.execute("CREATE INDEX IF NOT EXISTS fleet_vehicle_speed_log_trip_id_idx ON fleet_vehicle_speed_log (trip_id)")
    cr.execute("CREATE INDEX IF NOT EXISTS fleet_vehicle_speed_log_vehicle_id_idx ON fleet_vehicle_speed_log (vehicle_id)")

    _logger.info('Fleet v1.3.0 pre-migration complete (19.0)')
