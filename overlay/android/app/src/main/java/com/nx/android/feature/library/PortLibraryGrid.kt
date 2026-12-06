package com.nx.android.feature.library

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.SportsEsports
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.nx.android.R
import com.nx.android.core.ui.theme.NxPalette
import com.nx.android.domain.GameEntry
import com.nx.android.domain.GameStatus

/** PORT library: a compact searchable grid, using the existing library and build actions. */
@Composable
internal fun PortLibraryGrid(
    entries: List<GameEntry>,
    selected: Int,
    statusOf: (GameEntry) -> GameStatus,
    progress: Float,
    actions: LibraryActions,
    onImport: () -> Unit,
) {
    var search by remember { mutableStateOf("") }
    val shown = entries.withIndex().filter { it.value.label.contains(search, ignoreCase = true) ||
        it.value.titleId.contains(search, ignoreCase = true) }
    val grid = rememberLazyGridState()
    LaunchedEffect(selected, search, entries.size) {
        val index = shown.indexOfFirst { it.index == selected }
        if (index >= 0 && search.isBlank()) grid.scrollToItem(index)
    }
    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Column(Modifier.weight(1f)) {
                Text(stringResource(R.string.port_library), style = MaterialTheme.typography.titleLarge)
                Text(stringResource(R.string.port_game_count, entries.size), color = MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodySmall)
            }
            Button(onClick = onImport) { Text(stringResource(R.string.port_add_game)) }
        }
        if (entries.isNotEmpty()) OutlinedTextField(
            value = search, onValueChange = { search = it },
            placeholder = { Text(stringResource(R.string.port_search)) }, singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        if (entries.isEmpty()) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Icon(Icons.Filled.SportsEsports, null, Modifier.size(46.dp), tint = NxPalette.Brand)
                    Text(stringResource(R.string.port_empty), style = MaterialTheme.typography.titleLarge)
                    Text("NSP / NSZ / XCI / XCZ", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Button(onClick = onImport) { Text(stringResource(R.string.port_add_game)) }
                }
            }
        } else if (shown.isEmpty()) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text(stringResource(R.string.port_no_results))
            }
        } else LazyVerticalGrid(columns = GridCells.Adaptive(280.dp), state = grid,
            horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.fillMaxSize()) {
            items(shown.size) { i ->
                val (index, game) = shown[i]
                val status = statusOf(game)
                val ready = status == GameStatus.DONE
                val building = status == GameStatus.PORTING
                val packing = actions.packingOf(game)
                val failed = !building && !packing && actions.failedOf(game)
                val shape = RoundedCornerShape(14.dp)
                Column(Modifier.fillMaxWidth().clip(shape).background(NxPalette.Surface)
                    .border(1.dp, if (index == selected) NxPalette.Brand else MaterialTheme.colorScheme.outlineVariant, shape)
                    .clickable { actions.onConfigure(game) }.padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(Modifier.size(42.dp).clip(RoundedCornerShape(10.dp)).background(NxPalette.Brand.copy(alpha = 0.12f)),
                            contentAlignment = Alignment.Center) {
                            Icon(Icons.Filled.SportsEsports, null, Modifier.size(24.dp), tint = NxPalette.Cream)
                        }
                        Column(Modifier.weight(1f)) {
                            Text(game.label, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold,
                                maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(game.titleId, style = MaterialTheme.typography.labelSmall, maxLines = 1,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    Text(stringResource(when { packing -> R.string.port_cache_packaging; building -> R.string.port_building; failed -> R.string.port_cache_failed; ready -> R.string.port_ready; else -> R.string.port_not_built }),
                        color = if (failed) NxPalette.Danger else if (packing || building) NxPalette.Building else if (ready) NxPalette.Ready else NxPalette.Unbuilt,
                        style = MaterialTheme.typography.bodySmall)
                    if (building) LinearProgressIndicator(progress = { progress.coerceIn(0f,1f) }, modifier = Modifier.fillMaxWidth())
                    if (packing) LinearProgressIndicator(Modifier.fillMaxWidth())
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            when {
                                building -> actions.onViewBuild(game)
                                failed -> actions.onVerify(game)
                                ready -> actions.onConfigure(game)
                                else -> actions.onBuild(game)
                            }
                        }, enabled = !packing && (building || !actions.busy()), modifier = Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 8.dp)) {
                            Text(stringResource(when { packing -> R.string.port_cache_packaging; building -> R.string.port_progress; failed -> R.string.port_cache_verify; ready -> R.string.port_export_apk; else -> R.string.port_compile }))
                        }
                        OutlinedButton(onClick = { actions.onConfigure(game) },
                            contentPadding = PaddingValues(horizontal = 10.dp)) {
                            Text(stringResource(R.string.port_details))
                        }
                    }
                }
            }
        }
    }
}
