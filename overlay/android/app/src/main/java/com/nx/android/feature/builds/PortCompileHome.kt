package com.nx.android.feature.builds

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.Inventory2
import androidx.compose.material.icons.outlined.Layers
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.nx.android.R
import com.nx.android.app.AppActions
import com.nx.android.core.ui.theme.NxPalette
import com.nx.android.domain.GAME_FILE_EXTENSIONS
import com.nx.android.feature.filepicker.PickerMode
import com.nx.android.feature.filepicker.PickerRequest
import java.io.File

@Composable
internal fun PortCompileHome(
    target: File?, vm: BuildsViewModel, keys: String, envReady: Boolean,
    actions: AppActions, onRequest: (PickerRequest) -> Unit, onSettings: () -> Unit,
    advanced: @Composable ((PickerRequest) -> Unit, () -> Unit) -> Unit,
) {
    var sheet by remember { mutableStateOf("") }
    val info = vm.gameInfo.info
    val titleId = info?.titleId.orEmpty()
    val modRevision = vm.portModRevision
    val mods = remember(titleId, modRevision) { vm.portMods(titleId) }
    val selectedMods = remember(titleId, modRevision) { vm.portSelectedMods(titleId) }
    val chooseSource = stringResource(R.string.port_choose_sources)
    val chooseFolder = stringResource(R.string.port_choose_folder)
    val modTitle = stringResource(R.string.port_mods)
    fun pickSource(folder: Boolean = false) {
        sheet = ""
        onRequest(PickerRequest(if (folder) PickerMode.DIR else PickerMode.FILE,
            GAME_FILE_EXTENSIONS, target?.let { if (it.isDirectory) it else it.parentFile } ?: File("/storage"),
            if (folder) chooseFolder else chooseSource,
            onPicked = { vm.setTarget(it) }, allowDirectory = !folder))
    }
    val canStart = target != null && (target.isFile || target.isDirectory) && target.canRead() &&
        envReady && actions.storageOk() && keys.isNotBlank() && !vm.port.running && !vm.portModBusy && !vm.library.exportState.running
    val verify = vm.library.verifyCompilationTarget
    val reading = vm.gameInfo.reading
    DisposableEffect(target?.absolutePath) {
        onDispose {
            if (vm.library.verifyCompilationTarget?.first == target?.absolutePath) vm.library.verifyCompilationTarget = null
            if (vm.library.autoPackageTarget?.first == target?.absolutePath) vm.library.autoPackageTarget = null
        }
    }
    LaunchedEffect(verify, reading, info, canStart) {
        val f = target ?: return@LaunchedEffect
        if (verify?.first == f.absolutePath && !reading) {
            vm.library.verifyCompilationTarget = null
            when {
                !canStart || vm.library.exportState.running -> {
                    vm.library.autoPackageTarget = null
                    actions.onToast("Проверка не запущена: проверьте доступ к файлу и инструменты компиляции.")
                }
                info == null || !info.titleId.equals(verify.second, ignoreCase = true) -> {
                    vm.library.autoPackageTarget = null
                    actions.onToast("Проверка не запущена: не подтверждён Title ID исходной игры.")
                }
                else -> {
                    val cfg = vm.preparedConfig ?: vm.library.configOf(f)
                    val effective = com.nx.android.domain.BuildOptions.withExperimental(cfg, info) ?: cfg
                    vm.library.setConfig(f, effective)
                    actions.onStartPort(f, effective)
                }
            }
        }
    }
    val card = RoundedCornerShape(16.dp)
    Column(Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Column(Modifier.fillMaxWidth().clip(card).border(1.dp, Color(0xFF34433B), card)
            .clickable { pickSource() }.padding(horizontal = 16.dp, vertical = 30.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Icons.Outlined.FolderOpen, null, Modifier.size(44.dp), tint = NxPalette.Cream)
            Text(info?.name?.takeIf { it.isNotBlank() } ?: target?.name ?: chooseSource,
                fontSize = 19.sp, fontWeight = FontWeight.Medium, textAlign = TextAlign.Center,
                maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(if (target == null) "NSP · NSZ · XCI · XCZ" else target.absolutePath,
                fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (vm.gameInfo.reading) LinearProgressIndicator(Modifier.fillMaxWidth())
        }
        Column(Modifier.fillMaxWidth().clip(card).background(NxPalette.Surface).padding(horizontal = 14.dp)) {
            PortCompileRow(Icons.Outlined.Inventory2, stringResource(R.string.port_updates_dlc),
                info?.let { "${it.updates.size} + ${it.dlc.size}" }.orEmpty()) { sheet = "updates" }
            HorizontalDivider(color = Color(0xFF34433B))
            PortCompileRow(Icons.Outlined.Layers, modTitle,
                selectedMods.size.takeIf { it > 0 }?.toString().orEmpty()) { sheet = "mods" }
            HorizontalDivider(color = Color(0xFF34433B))
            PortCompileRow(Icons.Outlined.Memory, stringResource(R.string.port_compile_options)) { sheet = "options" }
        }
        Button(onClick = {
            val f = target ?: return@Button
            vm.library.verifyCompilationTarget = null
            vm.library.autoPackageTarget = null
            actions.onStartPort(f, vm.preparedConfig ?: vm.library.configOf(f))
        }, enabled = canStart, modifier = Modifier.fillMaxWidth().heightIn(min = 60.dp),
            shape = RoundedCornerShape(14.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF385E48),
                contentColor = Color.White, disabledContainerColor = Color(0xFF24382D),
                disabledContentColor = Color(0xFF8A9B90))) {
            Text(stringResource(R.string.port_begin_compile), fontSize = 18.sp, fontWeight = FontWeight.Medium)
        }
        if (!envReady || keys.isBlank() || !actions.storageOk()) {
            TextButton(onClick = onSettings, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(if (!envReady) R.string.builds_need_env else if (keys.isBlank())
                    R.string.builds_need_keys else R.string.builds_need_storage))
            }
        }
        vm.gameInfo.error?.message?.takeIf { it.isNotBlank() }?.let {
            Text(it, color = NxPalette.Building, style = MaterialTheme.typography.bodySmall)
        }
    }
    when (sheet) {
        "updates" -> AlertDialog(onDismissRequest = { sheet = "" },
            title = { Text(stringResource(R.string.port_updates_dlc)) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(R.string.port_updates_hint))
                    info?.updates?.forEach { Text("↳ ${it.name} ${it.version}", style = MaterialTheme.typography.bodySmall) }
                    info?.dlc?.forEach { Text("↳ ${it.name}", style = MaterialTheme.typography.bodySmall) }
                    if (target != null) TextButton(onClick = { vm.setTarget(target) }) { Text(stringResource(R.string.port_rescan)) }
                }
            },
            confirmButton = { TextButton(onClick = { pickSource(true) }) { Text(chooseFolder) } },
            dismissButton = { TextButton(onClick = { sheet = "" }) { Text(stringResource(R.string.common_close)) } })
        "mods" -> AlertDialog(onDismissRequest = { if (!vm.portModBusy) sheet = "" },
            title = { Text(modTitle) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(stringResource(if (titleId.isBlank()) R.string.port_select_first else R.string.port_mods_hint))
                    for (mod in mods) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(checked = mod.id in selectedMods, enabled = !vm.portModBusy && mod.romfs != null,
                                onCheckedChange = { vm.changePortMods(titleId) { it.toggle(mod.id) } })
                            Text(mod.name, Modifier.weight(1f), maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                    }
                    if (vm.portModBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
                    if (vm.portModError.isNotBlank()) Text(vm.portModError, color = NxPalette.Danger)
                }
            },
            confirmButton = {
                TextButton(enabled = titleId.isNotBlank() && !vm.portModBusy, onClick = {
                    sheet = ""
                    onRequest(PickerRequest(PickerMode.FILE, setOf("zip"), File("/storage"), modTitle,
                        onPicked = { vm.importPortMod(titleId, it); sheet = "mods" }, allowDirectory = true))
                }) { Text(stringResource(R.string.common_import)) }
            },
            dismissButton = { TextButton(enabled = !vm.portModBusy, onClick = { sheet = "" }) { Text(stringResource(R.string.common_close)) } })
        "options" -> {
            if (target == null) AlertDialog(onDismissRequest = { sheet = "" },
                title = { Text(stringResource(R.string.port_compile_options)) },
                text = { Text(stringResource(R.string.port_select_first)) },
                confirmButton = { TextButton(onClick = { pickSource() }) { Text(chooseSource) } })
            else Dialog(onDismissRequest = { sheet = "" }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
                Surface(Modifier.fillMaxWidth(0.94f).fillMaxHeight(0.92f), shape = card, color = NxPalette.Background) {
                    Column(Modifier.padding(14.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(stringResource(R.string.port_compile_options), Modifier.weight(1f),
                                style = MaterialTheme.typography.titleLarge)
                            TextButton(onClick = { sheet = "" }) { Text(stringResource(R.string.common_close)) }
                        }
                        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                            advanced({ request -> sheet = ""; onRequest(request) }, { sheet = ""; onSettings() })
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun PortCompileRow(icon: ImageVector, label: String, value: String = "", onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).heightIn(min = 72.dp).padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Icon(icon, null, Modifier.size(25.dp), tint = MaterialTheme.colorScheme.onSurface)
        Text(label, Modifier.weight(1f), fontSize = 16.sp)
        if (value.isNotEmpty()) Text(value, color = NxPalette.Cream, fontSize = 12.sp)
    }
}
