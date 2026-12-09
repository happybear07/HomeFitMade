// 홈핏 메이트 안드로이드 앱(C안): 파이썬 Flask 앱을 Chaquopy로 APK 안에서 돌린다.
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "HomeFitMate"
include(":app")
