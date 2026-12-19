-- Runs inside the "booking" schema (spring.flyway.default-schema).
--
-- venue_id is the venue's id in venue-service. There is deliberately no foreign key to
-- public.venues: that table belongs to venue-service, and services don't reach into each
-- other's tables, so either could move to its own database later.

-- Where to book a venue: at most one link per platform.
CREATE TABLE venue_booking_links (
    venue_id uuid        NOT NULL,
    provider varchar(16) NOT NULL CHECK (provider IN ('DISTRICT', 'PLAYO')),
    url      text        NOT NULL,
    PRIMARY KEY (venue_id, provider)
);

-- Snapshot of free slots, rebuilt every hour by jobs/refresh_availability.py:
-- the job fills slot_availability_staging, checks it, then swaps it in by renaming
-- (see the job for why). Everything written in one run shares the same fetched_at.
CREATE TABLE slot_availability (
    venue_id    uuid        NOT NULL,
    provider    varchar(16) NOT NULL CHECK (provider IN ('DISTRICT', 'PLAYO')),
    start_time  timestamptz NOT NULL,
    end_time    timestamptz NOT NULL CHECK (end_time > start_time),
    courts_free int         NOT NULL CHECK (courts_free >= 0),
    fetched_at  timestamptz NOT NULL,
    PRIMARY KEY (venue_id, provider, start_time)
);
