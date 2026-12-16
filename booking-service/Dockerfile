# ---- Stage 1: build the jar (Maven + full JDK; thrown away afterwards) ----
FROM maven:3.9.9-eclipse-temurin-21 AS builder

WORKDIR /app

# pom.xml first: the dependency download is cached until pom.xml changes
COPY pom.xml .
RUN mvn dependency:go-offline -B

COPY src ./src
RUN mvn -B package && cp target/booking-service-*.jar app.jar

# ---- Stage 2: run it (only a Java runtime + the jar) ----
FROM eclipse-temurin:21-jre AS runner

WORKDIR /app

COPY --from=builder /app/app.jar ./app.jar

EXPOSE 4007

# Use at most 75% of the container's memory limit (small hosting plans give ~512 MB)
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75", "-jar", "app.jar"]
