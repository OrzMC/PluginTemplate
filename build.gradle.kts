import org.gradle.api.plugins.JavaPluginExtension
import org.gradle.api.tasks.compile.JavaCompile
import org.gradle.api.tasks.testing.Test
import org.gradle.jvm.toolchain.JavaLanguageVersion
plugins {
    base
}
allprojects {
    group = "cn.orzmc.template"
    version = providers.gradleProperty("version").orElse("0.1.0-SNAPSHOT").get()
    repositories {
        mavenCentral()
        maven("https://repo.papermc.io/repository/maven-public/") { name = "papermc" }
    }
}
subprojects {
    apply(plugin = "java")
    extensions.configure<JavaPluginExtension> {
        toolchain.languageVersion.set(JavaLanguageVersion.of(25))
    }
    tasks.withType<JavaCompile>().configureEach {
        options.release.set(25)
        options.encoding = "UTF-8"
    }
    tasks.withType<Test>().configureEach { useJUnitPlatform() }

    // Security overrides for transitive dependencies of the provided Paper API.
    // Paper supplies these at runtime, so only the compile/test classpaths change;
    // every version is at or above the first patched release for its advisory
    // (see docs/security.md). Keep this list in sync with Dependabot alerts.
    val securityOverrides = mapOf(
        "com.google.guava:guava" to "33.7.2-jre",
        "org.apache.logging.log4j:log4j-api" to "2.26.1",
        "org.codehaus.plexus:plexus-utils" to "3.6.1",
        "org.apache.commons:commons-lang3" to "3.18.0",
    )

    configurations.configureEach {
        resolutionStrategy {
            securityOverrides.forEach { (coordinates, version) -> force("$coordinates:$version") }
        }
    }
}
