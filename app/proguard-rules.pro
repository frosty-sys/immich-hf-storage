# HF-NAS for Immich ProGuard / R8 Keep Rules
-keepattributes *Annotation*,Signature,InnerClasses,EnclosingMethod,SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile

# Kotlinx Serialization
-keepclassmembers class kotlinx.serialization.json.** { *; }
-keepattributes RuntimeVisibleAnnotations,AnnotationDefault
-keepclassmembers class * {
    static ** serializer();
    @kotlinx.serialization.Serializable <fields>;
}
-keep,includedescriptorclasses class com.hfnas.immich.**$$serializer { *; }
-keep class com.hfnas.immich.core.** { *; }

# Google Tink & Android Keystore
-keep class com.google.crypto.tink.** { *; }
-keep class com.google.crypto.tink.shaded.protobuf.** { *; }
-dontwarn com.google.errorprone.annotations.**
-dontwarn javax.annotation.**

# Ktor CIO & Coroutines
-keep class io.ktor.** { *; }
-keep class kotlin.coroutines.** { *; }
-dontwarn io.ktor.**
-dontwarn org.slf4j.**
-dontwarn java.lang.management.**
-dontwarn javax.naming.**
-dontwarn org.conscrypt.**
-dontwarn org.openjsse.**
-dontwarn org.bouncycastle.**

# OkHttp & Okio
-dontwarn okhttp3.**
-dontwarn okio.**

# SQLite / WorkManager / DataStore reflection
-keep class * extends androidx.work.ListenableWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}
-keep class com.hfnas.immich.data.** { *; }
-keep class com.hfnas.immich.sync.** { *; }
-keep class com.hfnas.immich.webdav.** { *; }

# Coil & ZXing
-dontwarn coil.**
-keep class com.google.zxing.** { *; }
