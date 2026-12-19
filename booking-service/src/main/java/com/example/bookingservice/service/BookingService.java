package com.example.bookingservice.service;

import com.example.bookingservice.dto.BookingDtos.Slot;
import com.example.bookingservice.dto.BookingDtos.VenueBookingResponse;
import com.example.bookingservice.repository.BookingRepository;
import com.example.bookingservice.repository.BookingRepository.SlotRow;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.Comparator;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;

@Service
public class BookingService {

    /** Venues are in India; "a day" means an Indian calendar day, whatever timezone the server runs in. */
    static final ZoneId VENUE_ZONE = ZoneId.of("Asia/Kolkata");

    private final BookingRepository repository;

    public BookingService(BookingRepository repository) {
        this.repository = repository;
    }

    /**
     * Booking links plus the slots on the given day (today in India if null).
     * An unknown venue gets empty lists, not 404: venue-service owns venues, so this service
     * can't tell "no such venue" from "venue with no links yet".
     */
    public VenueBookingResponse getVenueBooking(UUID venueId, LocalDate date) {
        LocalDate day = date != null ? date : LocalDate.now(VENUE_ZONE);
        OffsetDateTime from = day.atStartOfDay(VENUE_ZONE).toOffsetDateTime();
        OffsetDateTime to = day.plusDays(1).atStartOfDay(VENUE_ZONE).toOffsetDateTime();

        List<SlotRow> rows = repository.findSlots(venueId, from, to);
        OffsetDateTime asOf = rows.stream()
                .map(SlotRow::fetchedAt)
                .max(Comparator.naturalOrder())
                .map(BookingService::inIndia)
                .orElse(null);
        List<Slot> slots = rows.stream()
                .map(r -> new Slot(r.provider(), inIndia(r.startTime()), inIndia(r.endTime()), r.courtsFree()))
                .toList();

        return new VenueBookingResponse(venueId, day, repository.findLinks(venueId), asOf, slots);
    }

    /** Postgres hands timestamps back in UTC; show them as Indian time (same instant, +05:30). */
    private static OffsetDateTime inIndia(OffsetDateTime time) {
        return time.atZoneSameInstant(VENUE_ZONE).toOffsetDateTime();
    }
}
