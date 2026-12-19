package com.example.bookingservice.repository;

import com.example.bookingservice.dto.BookingDtos.BookingLink;
import com.example.bookingservice.model.Provider;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/**
 * All SQL for booking-service. Table names are unqualified: the connection's schema is
 * "booking" (spring.datasource.hikari.schema).
 */
@Repository
public class BookingRepository {

    private final JdbcClient jdbc;

    public BookingRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public List<BookingLink> findLinks(UUID venueId) {
        return jdbc.sql("""
                        SELECT provider, url
                        FROM venue_booking_links
                        WHERE venue_id = :venueId
                        ORDER BY provider
                        """)
                .param("venueId", venueId)
                .query((rs, rowNum) -> new BookingLink(Provider.valueOf(rs.getString("provider")), rs.getString("url")))
                .list();
    }

    /** Slots starting in [from, to), earliest first. */
    public List<SlotRow> findSlots(UUID venueId, OffsetDateTime from, OffsetDateTime to) {
        return jdbc.sql("""
                        SELECT provider, start_time, end_time, courts_free, fetched_at
                        FROM slot_availability
                        WHERE venue_id = :venueId
                          AND start_time >= :from
                          AND start_time < :to
                        ORDER BY start_time, provider
                        """)
                .param("venueId", venueId)
                .param("from", from)
                .param("to", to)
                .query((rs, rowNum) -> new SlotRow(
                        Provider.valueOf(rs.getString("provider")),
                        rs.getObject("start_time", OffsetDateTime.class),
                        rs.getObject("end_time", OffsetDateTime.class),
                        rs.getInt("courts_free"),
                        rs.getObject("fetched_at", OffsetDateTime.class)))
                .list();
    }

    /** A slot_availability row; fetched_at is used for "as of", then dropped from the response. */
    public record SlotRow(Provider provider, OffsetDateTime startTime, OffsetDateTime endTime,
                          int courtsFree, OffsetDateTime fetchedAt) {
    }
}
