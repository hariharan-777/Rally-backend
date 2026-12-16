-- Venues keep only name, location and sports (plus city); the street address is not stored.
ALTER TABLE venues DROP COLUMN address;
