plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// one version number for the PC and the phone: version.py (1.3.0 -> versionCode 10300)
val boltVersion = Regex("VERSION = \"([0-9.]+)\"").find(rootProject.file("../version.py").readText())!!.groupValues[1]
val (vMajor, vMinor, vPatch) = boltVersion.split(".").map { it.toInt() }

// the pixel effects (pixelfx, MIT: THIRD_PARTY.md) live with the PC's files; the app gets a copy in assets/effects
val fxAssets = layout.buildDirectory.dir("fxassets")
val copyEffects by tasks.registering(Sync::class) {
    from(rootProject.file("../effects")) { include("*.png", "effects.json", "LICENSE-pixelfx.txt") }
    into(fxAssets.map { it.dir("effects") })
}
tasks.named("preBuild") { dependsOn(copyEffects) }

android {
    namespace = "com.boltbuddy.bolt"
    compileSdk = 35

    defaultConfig {
        ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64") }    // the Game Boy core exists for these
        applicationId = "com.boltbuddy.bolt"
        minSdk = 26
        targetSdk = 35
        versionCode = vMajor * 10000 + vMinor * 100 + vPatch
        versionName = boltVersion
    }

    // Two apps from the same code: "phone" is the Bolt app, "assist" is Bolt Assist, a smart display (wall tablet, old
    // tablet, Echo Show-style screen) built around him. Both pair with the PC the same way. assembleDebug builds both.
    flavorDimensions += "app"
    productFlavors {
        create("phone") {
            dimension = "app"
            buildConfigField("String", "UPDATE_ASSET", "\"Bolt.apk\"")
            buildConfigField("int", "LINK_PORT", "5007")
        }
        create("assist") {
            dimension = "app"
            applicationId = "com.boltbuddy.boltassist"
            buildConfigField("String", "UPDATE_ASSET", "\"BoltAssist.apk\"")
            buildConfigField("int", "LINK_PORT", "5017")
        }
    }
    buildFeatures { buildConfig = true }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    sourceSets["main"].assets.srcDir(fxAssets)
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("androidx.core:core:1.13.1")
    implementation("net.java.dev.jna:jna:5.15.0@aar")       // the Game Boy: calls the mGBA core (jniLibs, MPL-2.0) with no C of our own
    implementation("com.google.android.gms:play-services-wearable:19.0.0")   // Bolt on your watch (WatchLink.kt)      // the scanner needs this at runtime (camera permission check)
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20231013")
}
