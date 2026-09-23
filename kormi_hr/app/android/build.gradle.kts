allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

val newBuildDir: Directory =
    rootProject.layout.buildDirectory
        .dir("../../build")
        .get()
rootProject.layout.buildDirectory.value(newBuildDir)

subprojects {
    val newSubprojectBuildDir: Directory = newBuildDir.dir(project.name)
    project.layout.buildDirectory.value(newSubprojectBuildDir)
}
// Some plugins we depend on only through other packages still name an old
// compileSdk of their own (flutter_keyboard_visibility 6.0.0 says 31), and the
// AndroidX libraries they pull in now demand 34 or later. AGP 9 refuses to
// build them. Raising it here costs nothing — compileSdk only says which APIs
// may be referenced, not which devices are supported (that is minSdk) or which
// behaviour the app opts into (targetSdk).
subprojects {
    afterEvaluate {
        val android = extensions.findByName("android") ?: return@afterEvaluate
        val get = android.javaClass.methods.firstOrNull { it.name == "getCompileSdk" }
        val set = android.javaClass.methods.firstOrNull {
            it.name == "setCompileSdk" && it.parameterTypes.size == 1
        }
        val current = get?.invoke(android) as? Int
        if (set != null && (current == null || current < 36)) {
            set.invoke(android, 36)
        }
    }
}

subprojects {
    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
