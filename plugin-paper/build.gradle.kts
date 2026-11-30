import io.papermc.hangarpublishplugin.model.Platforms
import org.gradle.api.tasks.SourceSetContainer
import org.gradle.api.tasks.testing.Test
import org.gradle.api.tasks.testing.TestDescriptor
import org.gradle.api.tasks.testing.TestListener
import org.gradle.api.tasks.testing.TestResult

// The Hangar publishing plugin pulls httpclient5 5.5.1 into this project's build
// classpath. Force the patched releases here: they are build-time only (the
// plugin talks to the Hangar API during `publish`) and never ship in the plugin
// JAR. Keep this in sync with docs/security.md.
buildscript {
    configurations.classpath {
        resolutionStrategy {
            force(
                "org.apache.httpcomponents.client5:httpclient5:5.6.3",
                "org.apache.httpcomponents.core5:httpcore5:5.4.3",
                "org.apache.httpcomponents.core5:httpcore5-h2:5.4.3",
            )
        }
    }
}

plugins {
    id("java")
    id("io.papermc.hangar-publish-plugin") version "0.1.4"
    id("com.modrinth.minotaur") version "2.10.0"
}

val paperApiVersion = providers.gradleProperty("paperApiVersion").get()
val coreMainOutput = project(":plugin-core").extensions
    .getByType<SourceSetContainer>()
    .named("main")
    .get()
    .output

val sourceSetContainer = extensions.getByType<SourceSetContainer>()
val foliaAcceptanceSourceSet = sourceSetContainer.create("foliaAcceptance").apply {
    compileClasspath += sourceSetContainer.named("main").get().output
    compileClasspath += configurations.compileClasspath.get()
}

dependencies {
    implementation(project(":plugin-core"))
    compileOnly("io.papermc.paper:paper-api:$paperApiVersion")

    testImplementation(platform("org.junit:junit-bom:6.1.3"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher:6.1.3")
    // MockBukkit validates the Paper API's version-specific registries at startup.
    // Keep this exact API build aligned with the MockBukkit artifact's Paper-Version manifest.
    testImplementation("io.papermc.paper:paper-api:${providers.gradleProperty("mockBukkitPaperApiVersion").get()}")
    testImplementation("org.mockbukkit.mockbukkit:mockbukkit-v26.3:4.126.0")
}

tasks.processResources {
    filteringCharset = "UTF-8"
    filesMatching("plugin.yml") { expand("version" to project.version) }
}

tasks.jar {
    archiveBaseName.set("OrzMCPluginTemplate")
    from(coreMainOutput)
}

tasks.register<Jar>("foliaAcceptanceJar") {
    dependsOn(foliaAcceptanceSourceSet.classesTaskName)
    archiveBaseName.set("OrzMCPluginTemplate")
    archiveClassifier.set("folia-acceptance")
    from(foliaAcceptanceSourceSet.output)
}

// Marketplace publishing is configured against this module's one release JAR.
// Credentials and project identifiers are supplied only by the tag-triggered workflow.
val releaseJar = tasks.named<Jar>("jar")
// Release notes come from CHANGELOG.md so every destination shows the same text.
// The release workflow passes -PreleaseNotesFile=<extracted section>; local builds fall back.
val releaseNotes: Provider<String> = providers.gradleProperty("releaseNotesFile").map { path ->
    rootDir.resolve(path).readText().trim()
}.orElse("Release ${project.version}. See CHANGELOG.md for details.")

val hangarProjectId = providers.environmentVariable("HANGAR_PROJECT_ID")
val modrinthProjectId = providers.environmentVariable("MODRINTH_PROJECT_ID")

hangarPublish {
    publications.register("plugin") {
        version.set(project.version.toString())
        changelog.set(releaseNotes)
        channel.set("Release")
        id.set(hangarProjectId)
        apiKey.set(providers.environmentVariable("HANGAR_API_TOKEN"))
        platforms {
            register(Platforms.PAPER) {
                jar.set(releaseJar.flatMap { it.archiveFile })
                platformVersions.set(listOf("26.3"))
            }
        }
    }
}

modrinth {
    token.set(providers.environmentVariable("MODRINTH_TOKEN"))
    projectId.set(modrinthProjectId)
    versionNumber.set(project.version.toString())
    versionName.set("OrzMC PluginTemplate ${project.version}")
    versionType.set("release")
    changelog.set(releaseNotes)
    uploadFile.set(releaseJar)
    gameVersions.add("26.3")
    loaders.addAll("paper", "folia")
}

tasks.withType<Test>().configureEach {
    testLogging {
        events("passed", "skipped", "failed")
    }
    addTestListener(object : TestListener {
        override fun beforeSuite(suite: TestDescriptor) = Unit
        override fun beforeTest(testDescriptor: TestDescriptor) = Unit
        override fun afterTest(testDescriptor: TestDescriptor, result: TestResult) = Unit

        override fun afterSuite(descriptor: TestDescriptor, result: TestResult) {
            if (descriptor.parent == null) {
                if (result.testCount == 0L) {
                    throw GradleException("Paper integration test suite discovered no tests.")
                }
                val skippedTests = result.testCount - result.successfulTestCount - result.failedTestCount
                if (skippedTests > 0) {
                    throw GradleException(
                        "Paper integration test suite contains $skippedTests skipped tests; " +
                            "MockBukkit unsupported operations must be handled explicitly."
                    )
                }
            }
        }
    })
}
