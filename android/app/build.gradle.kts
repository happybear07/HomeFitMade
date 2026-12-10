// 홈핏 메이트 APK.  담당: 고의찬
// - 앱 화면은 WebView 하나. 그 안에 폰 안의 Flask 서버(homefit/mobile.py)를 띄운다.
// - 파이썬 코드는 저장소의 homefit/ 폴더를 그대로 쓴다(stagePython이 빌드 때 복사). 따로 고치지 않는다.
plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.homefitmate.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.homefitmate.app"
        minSdk = 24
        targetSdk = 36
        versionCode = 182
        versionName = "1.8.2"
        ndk {
            // 실제 폰(arm64)과 PC 에뮬레이터(x86_64)
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

// 저장소의 파이썬 앱을 APK에 넣을 모양으로 모은다.
//   homefit/        → 그대로 (앱 코드)
//   homefit_web/    → templates, static, data/exercises.json (화면 파일과 운동 데이터)
val repoRoot = rootProject.projectDir.parentFile
val pythonStage = layout.buildDirectory.dir("homefit-python")
val stagePython by tasks.registering(Sync::class) {
    into(pythonStage)
    from(File(repoRoot, "homefit")) {
        into("homefit")
        exclude("**/__pycache__/**")
    }
    from(File(repoRoot, "templates")) { into("homefit_web/templates") }
    from(File(repoRoot, "static")) { into("homefit_web/static") }
    from(File(repoRoot, "data/exercises.json")) { into("homefit_web/data") }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        buildPython("py", "-3.12")
        pip {
            install("flask")
            install("cryptography")
            install("tzdata")
        }
        // 화면 파일은 Flask가 실제 파일로 읽어야 하므로 폰 저장소에 풀어 둔다
        extractPackages("homefit_web")
    }
    sourceSets {
        getByName("main") {
            srcDir(pythonStage)
        }
    }
}

tasks.named("preBuild") { dependsOn(stagePython) }
tasks.matching { it.name.contains("Python") }.configureEach {
    if (name != "stagePython") dependsOn(stagePython)
}
