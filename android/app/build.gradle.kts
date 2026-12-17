import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val keyProps = Properties().apply { rootProject.file("keystore.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) } }

android {
    namespace = "ir.vctracker.app"
    compileSdk = 35
    buildToolsVersion = "35.0.0"
    defaultConfig {
        applicationId = "ir.vctracker.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 11
        versionName = "2.0"
    }
    signingConfigs {
        create("release") {
            storeFile = file("vctracker.jks").takeIf { it.exists() }
            storePassword = keyProps.getProperty("storePassword")
            keyAlias = "vctracker"
            keyPassword = keyProps.getProperty("storePassword")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            // official builds are signed with app/vctracker.jks (kept private); forks use the debug key
            signingConfig = if (file("vctracker.jks").exists()) signingConfigs.getByName("release") else signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    testOptions { unitTests.isReturnDefaultValues = true }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    implementation("org.jsoup:jsoup:1.18.1")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}

// kntu/sites.json is the single source of the site profiles — copied into assets at build time
val copySitesJson by tasks.registering(Copy::class) {
    from(rootProject.file("../kntu/sites.json"))
    into(layout.projectDirectory.dir("src/main/assets"))
}
// preBuild, not the merge*Assets tasks: the release lint task also reads the assets, and a hook on
// the merge tasks only let Gradle refuse the release build
tasks.named("preBuild") { dependsOn(copySitesJson) }
