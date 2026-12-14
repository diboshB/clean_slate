package com.cleanslate.android

import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Environment
import android.os.StatFs
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

data class StorageStats(val totalBytes: Long, val freeBytes: Long, val usedBytes: Long)
data class JunkItem(val name: String, val path: String, val sizeBytes: Long)
data class DuplicateGroup(val hash: String, val wastedBytes: Long, val files: List<File>)
data class InstalledAppItem(val label: String, val packageName: String)

object CleanerEngine {
    private val sensitiveKeywords = listOf(
        "history", "cookie", "password", "login", "credential",
        "keychain", "auth", "token", "session", "account", "autofill", "wallet"
    )

    private fun isSensitive(name: String): Boolean {
        val low = name.lowercase()
        return sensitiveKeywords.any { low.contains(it) }
    }

    fun getStorageStats(): StorageStats {
        val stat = StatFs(Environment.getDataDirectory().path)
        val total = stat.totalBytes
        val free = stat.availableBytes
        return StorageStats(total, free, (total - free).coerceAtLeast(0L))
    }

    fun scanSafeJunk(context: Context): List<JunkItem> {
        val results = mutableListOf<JunkItem>()
        val roots = listOfNotNull(
            context.cacheDir,
            context.externalCacheDir,
            Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
        )
        for (root in roots) {
            if (!root.exists()) continue
            root.walkTopDown().maxDepth(4).forEach { f ->
                if (f.isFile && !isSensitive(f.name)) {
                    val isLogOrTmp = f.name.endsWith(".log", true) ||
                        f.name.endsWith(".tmp", true) ||
                        f.name.endsWith(".cache", true) ||
                        f.absolutePath.contains("/cache/", true)
                    if (isLogOrTmp && f.length() > 0) {
                        results.add(JunkItem(f.name, f.absolutePath, f.length()))
                    }
                }
            }
        }
        return results.sortedByDescending { it.sizeBytes }
    }

    private fun filesIdenticalByteByByte(a: File, b: File): Boolean {
        if (a.length() != b.length()) return false
        val bufA = ByteArray(65536)
        val bufB = ByteArray(65536)
        a.inputStream().use { ia ->
            b.inputStream().use { ib ->
                while (true) {
                    val ra = ia.read(bufA)
                    val rb = ib.read(bufB)
                    if (ra != rb) return false
                    if (ra <= 0) return true
                    for (i in 0 until ra) {
                        if (bufA[i] != bufB[i]) return false
                    }
                }
            }
        }
    }

    fun findByteVerifiedDuplicates(root: File, minBytes: Long = 10_240L): List<DuplicateGroup> {
        val bySize = mutableMapOf<Long, MutableList<File>>()
        root.walkTopDown().onEnter { it.name != "Android" && !it.name.startsWith(".") }.forEach { f ->
            if (f.isFile && f.length() >= minBytes) {
                bySize.getOrPut(f.length()) { mutableListOf() }.add(f)
            }
        }

        val bySha = mutableMapOf<String, MutableList<File>>()
        for ((sz, list) in bySize) {
            if (list.size < 2) continue
            for (f in list) {
                val md = MessageDigest.getInstance("SHA-256")
                f.inputStream().use { ins ->
                    val buf = ByteArray(65536)
                    while (true) {
                        val n = ins.read(buf)
                        if (n <= 0) break
                        md.update(buf, 0, n)
                    }
                }
                val hex = md.digest().joinToString("") { "%02x".format(it) }
                bySha.getOrPut("$sz:$hex") { mutableListOf() }.add(f)
            }
        }

        val groups = mutableListOf<DuplicateGroup>()
        for ((key, files) in bySha) {
            val clusters = mutableListOf<MutableList<File>>()
            for (cand in files) {
                val match = clusters.firstOrNull { filesIdenticalByteByByte(it[0], cand) }
                if (match != null) match.add(cand) else clusters.add(mutableListOf(cand))
            }
            for (cl in clusters) {
                if (cl.size >= 2) {
                    val sorted = cl.sortedBy { it.lastModified() }
                    groups.add(DuplicateGroup(key.substringAfter(":").take(12), sorted[0].length() * (sorted.size - 1), sorted))
                }
            }
        }
        return groups.sortedByDescending { it.wastedBytes }
    }

    fun listUserApps(context: Context): List<InstalledAppItem> {
        val pm = context.packageManager
        return pm.getInstalledApplications(PackageManager.GET_META_DATA)
            .filter { (it.flags and ApplicationInfo.FLAG_SYSTEM) == 0 }
            .map { InstalledAppItem(pm.getApplicationLabel(it).toString(), it.packageName) }
            .sortedBy { it.label.lowercase() }
    }

    fun scheduleAutoClean(context: Context, intervalDays: Long) {
        val req = PeriodicWorkRequestBuilder<AutoCleanWorker>(intervalDays, TimeUnit.DAYS).build()
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            "CleanSlateAutoClean",
            ExistingPeriodicWorkPolicy.UPDATE,
            req
        )
    }
}

class AutoCleanWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        CleanerEngine.scanSafeJunk(applicationContext).forEach { File(it.path).delete() }
        return Result.success()
    }
}
