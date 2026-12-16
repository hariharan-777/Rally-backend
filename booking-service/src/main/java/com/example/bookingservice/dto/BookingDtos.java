package com.example.bookingservice.dto;

import com.example.bookingservice.model.Provider;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public final class BookingDtos {
    private BookingDtos() {
    }

    /** "Book on Playo" button: the venue's page on that platform. */
    public record BookingLink(Provider provider, String url) {
    }

    /** One slot that was free at the last refresh. */
    public record Slot(Provider provider, OffsetDateTime startTime, OffsetDateTime endTime, int courtsFree) {
    }

    /**
     * Response of GET /bookings/venues/{venueId}.
     * availabilityAsOf is when the slots were fetched (null if there are none); the slots are a
     * hint up to an hour old, so the frontend should say "as of ..." and link out to book.
     */
    public record VenueBookingResponse(
            UUID venueId,
            LocalDate date,
            List<BookingLink> links,
            OffsetDateTime availabilityAsOf,
            List<Slot> slots) {
    }
}
