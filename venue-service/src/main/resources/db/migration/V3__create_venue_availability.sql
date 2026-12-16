-- Which hours of a day each venue is booked out, as 24 bits.
--
--   booked_hours  bit 0 (leftmost) = 00:00-01:00 IST ... bit 23 (rightmost) = 23:00-24:00 IST
--                 1 = booked: no court free that hour (also: venue closed, hour already over,
--                     or the platform shows no slot then)
--                 0 = at least one court free
--
--   e.g. B'111111000000111100000111' -> free 06:00-12:00 and 16:00-21:00
--
-- One row per venue per calendar day in India (today and tomorrow). Rebuilt every hour by
-- booking-service/jobs/refresh_availability.py, which fills venue_availability_staging and
-- swaps it in by renaming, so readers always see one complete snapshot.
--
-- No foreign key to venues on purpose: the swap builds the new table with
-- CREATE TABLE ... (LIKE ...), which doesn't copy foreign keys.
--
-- Handy queries:
--   booked at 7 pm?            get_bit(booked_hours, 19) = 1
--   free 6 pm to 9 pm?         booked_hours & B'000000000000000000111000' = B'000000000000000000000000'
--   free hours that day        24 - length(replace(booked_hours::text, '0', ''))

CREATE TABLE venue_availability (
    venue_id     uuid        NOT NULL,
    for_date     date        NOT NULL,
    booked_hours bit(24)     NOT NULL,
    refreshed_at timestamptz NOT NULL,
    PRIMARY KEY (venue_id, for_date)
);
