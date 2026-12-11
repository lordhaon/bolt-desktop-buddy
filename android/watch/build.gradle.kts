plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Bolt on your watch (Wear OS): a tile and a small app that talk to the Bolt app on the paired phone. Same version as
// everything else (version.py), and the same app id as the phone app: Wear OS only links a watch app to the phone app
// with the same id and signing key.
val boltVersion = Regex("VERSION = \"([0-9.]+)\"").find(rootProject.file("../version.py").readText())!!.groupValues[1]
val (vMajor, vMinor, vPatch) = boltVersion.split(".").map { it.toInt() }

android {
    namespace = "com.boltbuddy.bolt.watch"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.boltbuddy.bolt"
        minSdk = 30
        targetSdk = 34
        versionCode = vMajor * 10000 + vMinor * 100 + vPatch
        versionName = boltVersion
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("com.google.android.gms:play-services-wearable:19.0.0")
    implementation("androidx.wear.tiles:tiles:1.4.1")
    implementation("androidx.wear.protolayout:protolayout:1.2.1")
    implementation("androidx.concurrent:concurrent-futures:1.2.0")
}
