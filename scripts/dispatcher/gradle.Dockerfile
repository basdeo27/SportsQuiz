# Prepare from a reviewed checkout. Only build metadata enters the networked build.
FROM eclipse-temurin:21-jdk
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m runner && mkdir /work && chown runner /work
USER runner
WORKDIR /work
COPY --chown=runner gradlew build.gradle.kts settings.gradle.kts ./
COPY --chown=runner gradle/wrapper/ gradle/wrapper/
# Resolve the compile and test artifacts, including Kotlin compiler plugins.
RUN mkdir -p src/main/kotlin src/test/kotlin \
    && echo 'class Warmup' > src/main/kotlin/Warmup.kt \
    && echo 'class WarmupTest { @org.junit.jupiter.api.Test fun ready() {} }' > src/test/kotlin/WarmupTest.kt \
    && sh gradlew --no-daemon -Pkotlin.compiler.execution.strategy=in-process test \
    && rm -rf src build .gradle .kotlin gradle gradlew build.gradle.kts settings.gradle.kts
ENV QUIZ_STORAGE=local CI=true
CMD ["sh", "-ec", "tar -xf - && exec sh gradlew --no-daemon --offline -Pkotlin.compiler.execution.strategy=in-process test"]
