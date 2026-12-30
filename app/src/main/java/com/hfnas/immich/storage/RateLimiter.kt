package com.hfnas.immich.storage

import kotlinx.coroutines.sync.Semaphore
import okhttp3.Headers
import kotlin.math.min
import kotlin.math.pow
import kotlin.random.Random

data class RateLimitState(
    val remaining: Int? = null,
    val resetSeconds: Double? = null,
    val quota: Int? = null,
    val windowSeconds: Int? = null
) {
    fun headroomPct(): Double? {
        if (remaining == null || quota == null || quota <= 0) return null
        return ((remaining.toDouble() / quota.toDouble()) * 100.0).coerceIn(0.0, 100.0)
    }
}

class AdaptiveRateLimiter(
    maxConcurrency: Int = 4,
    private val baseDelayMs: Long = 500L,
    private val maxDelayMs: Long = 60_000L
) {
    val semaphore = Semaphore(maxConcurrency.coerceAtLeast(1))

    @Volatile
    var lastState: RateLimitState = RateLimitState()
        private set

    fun update(headers: Headers): RateLimitState {
        val rl = headers["RateLimit"].orEmpty()
        val rlp = headers["RateLimit-Policy"].orEmpty()
        val rem = Regex("""\br=(\d+)""").find(rl)?.groupValues?.get(1)?.toIntOrNull()
        val rst = Regex("""\bt=(\d+)""").find(rl)?.groupValues?.get(1)?.toDoubleOrNull()
            ?: headers["Retry-After"]?.trim()?.toDoubleOrNull()
        val q = Regex("""\bq=(\d+)""").find(rlp)?.groupValues?.get(1)?.toIntOrNull()
        val w = Regex("""\bw=(\d+)""").find(rlp)?.groupValues?.get(1)?.toIntOrNull()
        val parsed = RateLimitState(rem, rst, q, w)
        if (rem != null || rst != null || q != null) lastState = parsed
        return parsed
    }

    fun backoffMillis(attempt: Int, headers: Headers? = null): Long {
        if (headers != null) {
            val st = update(headers)
            if (st.resetSeconds != null && st.resetSeconds > 0) {
                val jitter = Random.nextLong(100L, 900L)
                return min(maxDelayMs, (st.resetSeconds * 1000.0).toLong() + jitter)
            }
        }
        val cap = min(maxDelayMs.toDouble(), baseDelayMs * 2.0.pow(attempt.coerceAtLeast(0).toDouble())).toLong()
        return Random.nextLong((cap / 4).coerceAtLeast(1L), cap.coerceAtLeast(2L))
    }
}
