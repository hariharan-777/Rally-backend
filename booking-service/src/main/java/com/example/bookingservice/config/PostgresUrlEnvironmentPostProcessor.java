package com.example.bookingservice.config;

import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

import org.springframework.boot.EnvironmentPostProcessor;
import org.springframework.boot.SpringApplication;
import org.springframework.core.Ordered;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;

/**
 * Lets DATABASE_URL be a plain Postgres URL (postgresql://user:pass@host/db?sslmode=require), the
 * form Neon and most hosts hand out, which the JDBC driver can't read. It is turned into
 * spring.datasource.url/username/password before the DataSource and Flyway are created.
 *
 * DATABASE_URL_UNPOOLED (Neon's direct, non -pooler host) wins over DATABASE_URL when both are set:
 * this is a long-running service with its own Hikari pool, and Flyway's migrations need a direct
 * connection. URLs already starting with jdbc: are left alone.
 */
public class PostgresUrlEnvironmentPostProcessor implements EnvironmentPostProcessor, Ordered {

    @Override
    public void postProcessEnvironment(ConfigurableEnvironment environment, SpringApplication application) {
        String url = unquote(environment.getProperty("DATABASE_URL_UNPOOLED"));
        if (url == null) {
            url = unquote(environment.getProperty("DATABASE_URL"));
        }
        if (url == null || !(url.startsWith("postgres://") || url.startsWith("postgresql://"))) {
            return;
        }

        URI uri = URI.create(url);
        StringBuilder jdbcUrl = new StringBuilder("jdbc:postgresql://").append(uri.getHost());
        if (uri.getPort() != -1) {
            jdbcUrl.append(':').append(uri.getPort());
        }
        jdbcUrl.append(uri.getRawPath()).append(jdbcQuery(uri.getRawQuery()));

        Map<String, Object> datasource = new HashMap<>();
        datasource.put("spring.datasource.url", jdbcUrl.toString());
        String userInfo = uri.getRawUserInfo();
        if (userInfo != null) {
            int colon = userInfo.indexOf(':');
            datasource.put("spring.datasource.username", decode(colon < 0 ? userInfo : userInfo.substring(0, colon)));
            if (colon >= 0) {
                datasource.put("spring.datasource.password", decode(userInfo.substring(colon + 1)));
            }
        }
        environment.getPropertySources().addFirst(new MapPropertySource("postgresDatabaseUrl", datasource));
    }

    // Runs after application.properties and the imported .env.local have been loaded.
    @Override
    public int getOrder() {
        return Ordered.LOWEST_PRECEDENCE;
    }

    // Keeps sslmode and friends; drops libpq's channel_binding, which the JDBC driver doesn't know.
    private static String jdbcQuery(String rawQuery) {
        if (rawQuery == null || rawQuery.isEmpty()) {
            return "";
        }
        StringBuilder kept = new StringBuilder();
        for (String param : rawQuery.split("&")) {
            if (param.isEmpty() || param.startsWith("channel_binding=")) {
                continue;
            }
            kept.append(kept.isEmpty() ? '?' : '&').append(param);
        }
        return kept.toString();
    }

    // Values imported from a .env file keep their surrounding quotes.
    private static String unquote(String value) {
        if (value == null || value.isBlank()) {
            return null;
        }
        value = value.trim();
        if (value.length() >= 2 && (value.startsWith("\"") && value.endsWith("\"") || value.startsWith("'") && value.endsWith("'"))) {
            value = value.substring(1, value.length() - 1);
        }
        return value;
    }

    private static String decode(String value) {
        return URLDecoder.decode(value, StandardCharsets.UTF_8);
    }
}
