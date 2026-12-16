package com.example.bookingservice.controller;

import com.example.bookingservice.dto.BookingDtos.VenueBookingResponse;
import com.example.bookingservice.service.BookingService;
import java.time.LocalDate;
import java.util.UUID;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/bookings")
public class BookingController {

    private final BookingService bookingService;

    public BookingController(BookingService bookingService) {
        this.bookingService = bookingService;
    }

    /**
     * GET /bookings/venues/{venueId}?date=2026-12-05
     * date is optional (defaults to today in India). A malformed id or date gets a 400 from Spring.
     */
    @GetMapping("/venues/{venueId}")
    public VenueBookingResponse getVenueBooking(
            @PathVariable UUID venueId,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return bookingService.getVenueBooking(venueId, date);
    }
}
