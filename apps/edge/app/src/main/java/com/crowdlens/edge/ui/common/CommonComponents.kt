package com.crowdlens.edge.ui.common

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// 展示页面标题与说明文字
@Composable
fun SectionHeading(title: String, subtitle: String) {
    Column {
        Text(title, color = EdgeColors.ink, fontSize = 22.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(4.dp))
        Text(subtitle, color = EdgeColors.muted, fontSize = 12.sp, lineHeight = 17.sp)
    }
}

// 展示带标签和占位提示的单行配置输入框
@Composable
fun SettingField(label: String, value: String, placeholder: String, modifier: Modifier = Modifier, onValueChange: (String) -> Unit) {
    Column(modifier) {
        Text(label, color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.Medium)
        Spacer(Modifier.height(5.dp))
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text(placeholder, fontSize = 12.sp, color = EdgeColors.muted) },
            singleLine = true,
            shape = RoundedCornerShape(7.dp),
            textStyle = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.sp, color = EdgeColors.ink),
            colors = OutlinedTextFieldDefaults.colors(
                focusedTextColor = EdgeColors.ink,
                unfocusedTextColor = EdgeColors.ink,
                focusedBorderColor = EdgeColors.primary,
                unfocusedBorderColor = EdgeColors.outline,
                cursorColor = EdgeColors.primary,
                focusedPlaceholderColor = EdgeColors.muted,
                unfocusedPlaceholderColor = EdgeColors.muted,
                focusedContainerColor = EdgeColors.white,
                unfocusedContainerColor = EdgeColors.white,
            ),
        )
    }
}

// 展示带说明的开关配置项
@Composable
fun ToggleRow(label: String, description: String, checked: Boolean, onCheckedChange: (Boolean) -> Unit, enabled: Boolean = true) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label, color = if (enabled) EdgeColors.ink else EdgeColors.muted, fontSize = 12.sp, fontWeight = FontWeight.Medium)
            Spacer(Modifier.height(3.dp))
            Text(description, color = EdgeColors.muted, fontSize = 11.sp, lineHeight = 15.sp)
        }
        Spacer(Modifier.width(10.dp))
        Switch(
            checked = checked,
            onCheckedChange = onCheckedChange,
            enabled = enabled,
            colors = SwitchDefaults.colors(
                checkedThumbColor = EdgeColors.white,
                checkedTrackColor = EdgeColors.primary,
                uncheckedThumbColor = EdgeColors.white,
                uncheckedTrackColor = EdgeColors.idle,
                uncheckedBorderColor = EdgeColors.idle,
                disabledCheckedThumbColor = EdgeColors.white,
                disabledCheckedTrackColor = EdgeColors.outline,
                disabledUncheckedThumbColor = EdgeColors.white,
                disabledUncheckedTrackColor = EdgeColors.idleSoft,
            ),
        )
    }
}

// 展示操作状态与错误信息
@Composable
fun StatusCard(statusText: String, detailText: String, errorText: String? = null, modifier: Modifier = Modifier) {
    val isError = !errorText.isNullOrBlank()
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = if (isError) EdgeColors.dangerSoft else EdgeColors.white),
        border = BorderStroke(1.dp, if (isError) EdgeColors.danger else EdgeColors.line),
    ) {
        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(8.dp).clip(CircleShape).background(if (isError) EdgeColors.danger else EdgeColors.primary))
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(statusText, color = EdgeColors.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                if (detailText.isNotBlank()) {
                    Spacer(Modifier.height(3.dp))
                    Text(detailText, color = EdgeColors.muted, fontSize = 11.sp, lineHeight = 15.sp)
                }
                if (!errorText.isNullOrBlank()) {
                    Spacer(Modifier.height(3.dp))
                    Text(errorText, color = EdgeColors.danger, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
        }
    }
}

// 展示页面内的状态标签
@Composable
fun StatusPill(text: String, active: Boolean) {
    Surface(color = if (active) EdgeColors.primarySoft else EdgeColors.idleSoft, shape = RoundedCornerShape(6.dp)) {
        Row(Modifier.padding(horizontal = 8.dp, vertical = 5.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(6.dp).clip(CircleShape).background(if (active) EdgeColors.primary else EdgeColors.idle))
            Spacer(Modifier.width(6.dp))
            Text(text, color = if (active) EdgeColors.primary else EdgeColors.muted, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}
