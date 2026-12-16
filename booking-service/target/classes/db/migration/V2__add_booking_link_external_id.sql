-- The platform's own id for the venue, which its availability API needs
-- (Playo: the venue UUID, "oldPlayoId" on the venue page). NULL for links that only
-- serve as a "Book on ..." button, such as District's.
ALTER TABLE venue_booking_links ADD COLUMN external_id varchar(64);
