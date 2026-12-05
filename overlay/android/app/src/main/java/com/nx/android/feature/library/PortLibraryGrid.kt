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
            if (entries.isNotEmpty()) OutlinedTextField(
                value = search, onValueChange = { search = it },
                placeholder = { Text(stringResource(R.string.port_search)) }, singleLine = true,
                modifier = Modifier.widthIn(max = 220.dp),
            )
            Button(onClick = onImport) { Text(stringResource(R.string.port_add_game)) }
        }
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
        } else LazyVerticalGrid(columns = GridCells.Adaptive(235.dp), state = grid,
            horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.fillMaxSize()) {
            items(shown.size) { i ->
                val (index, game) = shown[i]
                val status = statusOf(game)
                val ready = status == GameStatus.DONE
                val building = status == GameStatus.PORTING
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
                    Text(stringResource(if (ready) R.string.port_ready else if (building) R.string.port_building else R.string.port_not_built),
                        color = if (ready) NxPalette.Ready else if (building) NxPalette.Building else NxPalette.Unbuilt,
                        style = MaterialTheme.typography.bodySmall)
                    if (building) LinearProgressIndicator(progress = { progress.coerceIn(0f,1f) }, modifier = Modifier.fillMaxWidth())
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            when {
                                building -> actions.onViewBuild(game)
                                ready -> actions.onRun(game)
                                else -> actions.onBuild(game)
                            }
                        }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 8.dp)) {
                            Text(stringResource(if (building) R.string.port_progress else if (ready) R.string.common_run else R.string.port_compile))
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
