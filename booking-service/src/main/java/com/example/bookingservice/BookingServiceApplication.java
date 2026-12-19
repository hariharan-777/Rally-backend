package com.example.bookingservice;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * Booking service: for each venue, where to book it (District / Playo links) and which slots
 * looked free at the last hourly refresh. Bookings themselves happen on those platforms.
 *
 * The hourly refresh is not scheduled in here: it runs as its own job (see jobs/) so it keeps
 * running even when hosting puts this service to sleep.
 */
@SpringBootApplication
public class BookingServiceApplication {

    public static void main(String[] args) {
        SpringApplication.run(BookingServiceApplication.class, args);
    }
}
