package com.openvibes.webyard

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

object YardColors {
    val Bg = Color(0xFF0B0D12)
    val Panel = Color(0xFF12151C)
    val Panel2 = Color(0xFF181C25)
    val Line = Color(0xFF1F2430)
    val Line2 = Color(0xFF2B3140)
    val Text = Color(0xFFE6E8EE)
    val Dim = Color(0xFF8A92A3)
    val Brand = Color(0xFF4C8DFF)
    val Brand2 = Color(0xFF6AA0FF)
    val Live = Color(0xFF3DDC97)
    val Slow = Color(0xFFF2C14E)
    val Down = Color(0xFFFF5A5F)
    val DownBorder = Color(0xFF4A2427)
    val DownBg = Color(0xFF2A1618)
    val Idle = Color(0xFF6B7280)
    val TileSlate = Color(0xFF9AA3B5)

    fun forState(state: String): Color = when (state) {
        "up" -> Live
        "slow" -> Slow
        "down" -> Down
        else -> Idle
    }

    fun labelForState(state: String): String = when (state) {
        "up" -> "Up"
        "slow" -> "Slow"
        "down" -> "Down"
        "paused" -> "Paused"
        else -> "Unknown"
    }

    fun parseHex(hex: String, fallback: Color = Brand): Color {
        val clean = hex.trim().removePrefix("#")
        if (clean.length != 6) return fallback
        return try {
            Color(0xFF000000L or clean.toLong(16))
        } catch (_: Exception) {
            fallback
        }
    }
}

private val WebYardColorScheme = darkColorScheme(
    primary = YardColors.Brand,
    onPrimary = Color(0xFF06101F),
    secondary = YardColors.Live,
    onSecondary = Color(0xFF061A12),
    background = YardColors.Bg,
    onBackground = YardColors.Text,
    surface = YardColors.Panel,
    onSurface = YardColors.Text,
    surfaceVariant = YardColors.Panel2,
    onSurfaceVariant = YardColors.Dim,
    outline = YardColors.Line2,
    error = YardColors.Down,
    onError = Color(0xFF2A090B),
)

@Composable
fun WebYardTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = WebYardColorScheme,
        content = content,
    )
}

@Composable
fun WebYardMark(size: Dp = 36.dp, modifier: Modifier = Modifier) {
    Canvas(modifier = modifier.size(size)) {
        val s = this.size.minDimension
        val bgRadius = s * (112f / 512f)
        drawRoundRect(
            color = YardColors.Panel,
            size = Size(s, s),
            cornerRadius = CornerRadius(bgRadius, bgRadius),
        )
        val tile = s * (184f / 512f)
        val cr = s * (44f / 512f)
        val p1 = s * (64f / 512f)
        val p2 = s * (264f / 512f)
        drawRoundRect(YardColors.TileSlate, Offset(p1, p1), Size(tile, tile), CornerRadius(cr, cr))
        drawRoundRect(YardColors.Brand, Offset(p2, p1), Size(tile, tile), CornerRadius(cr, cr))
        drawRoundRect(YardColors.TileSlate, Offset(p1, p2), Size(tile, tile), CornerRadius(cr, cr))
        drawRoundRect(YardColors.TileSlate, Offset(p2, p2), Size(tile, tile), CornerRadius(cr, cr))
        drawCircle(
            color = YardColors.Live,
            radius = s * (42f / 512f),
            center = Offset(s * (398f / 512f), s * (114f / 512f)),
        )
    }
}
