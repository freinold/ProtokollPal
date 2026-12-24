FROM docker.io/library/maven:3.9.11-eclipse-temurin-25 AS build
WORKDIR /workspace
COPY pom.xml ./
RUN mvn -B -q dependency:go-offline
COPY src ./src
RUN mvn -B -q package -DskipTests

FROM docker.io/library/eclipse-temurin:25-jre
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system protokollpal \
    && useradd --system --gid protokollpal protokollpal
WORKDIR /app
COPY --from=build /workspace/target/backend.jar ./backend.jar
USER protokollpal
EXPOSE 8082
ENTRYPOINT ["java", "-jar", "/app/backend.jar"]
