package com.cleanslate.android

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.text.format.Formatter
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import java.io.File

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            val dark = isSystemInDarkTheme()
            val scheme = if (dark) darkColorScheme() else lightColorScheme()
            MaterialTheme(colorScheme = scheme) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    CleanSlateAndroidApp()
                }
            }
        }
    }
}

@Composable
fun CleanSlateAndroidApp() {
    val ctx = LocalContext.current
    var showSplash by remember { mutableStateOf(true) }
    var tab by remember { mutableIntStateOf(0) }
    var junkItems by remember { mutableStateOf<List<JunkItem>>(emptyList()) }
    var dupGroups by remember { mutableStateOf<List<DuplicateGroup>>(emptyList()) }
    var apps by remember { mutableStateOf<List<InstalledAppItem>>(emptyList()) }
    val stats = remember { CleanerEngine.getStorageStats() }

    LaunchedEffect(Unit) {
        delay(3000)
        showSplash = false
    }

    Box(modifier = Modifier.fillMaxSize()) {
        Column(modifier = Modifier.fillMaxSize().padding(16.dp)) {
            Text("Clean Slate", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            TabRow(selectedTabIndex = tab) {
                listOf("Overview", "Junk", "Duplicates", "Apps").forEachIndexed { i, title ->
                    Tab(selected = tab == i, onClick = { tab = i }, text = { Text(title) })
                }
            }
            Spacer(Modifier.height(12.dp))

            when (tab) {
                0 -> {
                    Text("Free: ${Formatter.formatFileSize(ctx, stats.freeBytes)} / ${Formatter.formatFileSize(ctx, stats.totalBytes)}")
                    Spacer(Modifier.height(12.dp))
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && !Environment.isExternalStorageManager()) {
                        Button(onClick = {
                            val intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION).apply {
                                data = Uri.parse("package:${ctx.packageName}")
                            }
                            ctx.startActivity(intent)
                        }) { Text("Grant All Files Access") }
                    }
                    Spacer(Modifier.height(8.dp))
                    Button(onClick = { CleanerEngine.scheduleAutoClean(ctx, 7L) }) {
                        Text("Enable Weekly Auto-Clean")
                    }
                }
                1 -> {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { junkItems = CleanerEngine.scanSafeJunk(ctx) }) { Text("Scan Junk") }
                        Button(onClick = {
                            junkItems.forEach { File(it.path).delete() }
                            junkItems = emptyList()
                        }) { Text("Clean All") }
                    }
                    LazyColumn {
                        items(junkItems) { item ->
                            ListItem(
                                headlineContent = { Text(item.name) },
                                supportingContent = { Text(item.path) },
                                trailingContent = { Text(Formatter.formatFileSize(ctx, item.sizeBytes)) }
                            )
                        }
                    }
                }
                2 -> {
                    Button(onClick = {
                        val dl = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
                        dupGroups = CleanerEngine.findByteVerifiedDuplicates(dl)
                    }) { Text("Find Byte-Verified Duplicates") }
                    LazyColumn {
                        items(dupGroups) { g ->
                            ListItem(
                                headlineContent = { Text("${g.files.first().name} (${g.files.size} copies)") },
                                supportingContent = { Text("Wasted: ${Formatter.formatFileSize(ctx, g.wastedBytes)}") }
                            )
                        }
                    }
                }
                3 -> {
                    Button(onClick = { apps = CleanerEngine.listUserApps(ctx) }) { Text("Load Installed Apps") }
                    LazyColumn {
                        items(apps) { app ->
                            ListItem(
                                headlineContent = { Text(app.label) },
                                supportingContent = { Text(app.packageName) },
                                trailingContent = {
                                    TextButton(onClick = {
                                        ctx.startActivity(Intent(Intent.ACTION_DELETE, Uri.parse("package:${app.packageName}")))
                                    }) { Text("Uninstall") }
                                }
                            )
                        }
                    }
                }
            }
        }

        AnimatedVisibility(visible = showSplash, enter = fadeIn(), exit = fadeOut()) {
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Column(
                    modifier = Modifier.fillMaxSize().padding(32.dp),
                    verticalArrangement = Arrangement.Center
                ) {
                    Text("Clean Slate", style = MaterialTheme.typography.headlineLarge, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(8.dp))
                    Text("Keep your Android fast, private, and clutter-free.")
                    Spacer(Modifier.height(24.dp))
                    Text("Developed & Owned by Dibbosh Baruah", fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}
