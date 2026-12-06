package com.nx.android.domain
import com.nx.android.appstate.PortState
import com.nx.android.domain.porting.PortPhase
object PortCacheRecovery {
    fun failed(source: String?, records: List<PortState.Record>): Boolean {
        if (source.isNullOrBlank()) return false
        val latest = records.filter { it.game == source }.maxByOrNull { it.startedAt } ?: return false
        return latest.phase == PortPhase.FAILED || latest.phase == PortPhase.INTERRUPTED
    }
    fun canPackage(record: PortState.Record, expected: String, actual: String): Boolean =
        record.phase == PortPhase.DONE && record.out.isNotBlank() &&
            expected.matches(Regex("[0-9a-fA-F]{16}")) && expected.equals(actual, ignoreCase = true)
}
