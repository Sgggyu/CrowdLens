package com.crowdlens.edge.data.network

import java.time.Instant
import java.util.UUID
import org.eclipse.paho.client.mqttv3.IMqttActionListener
import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken
import org.eclipse.paho.client.mqttv3.IMqttToken
import org.eclipse.paho.client.mqttv3.MqttAsyncClient
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended
import org.eclipse.paho.client.mqttv3.MqttConnectOptions
import org.eclipse.paho.client.mqttv3.MqttMessage
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence
import org.json.JSONObject

// 管理各设备的 MQTT 连接、状态上报与批次命令订阅
class MqttManager {
    private val clients = mutableMapOf<String, MqttAsyncClient>()
    private var listener: MqttDeviceListener? = null

    // 设置 MQTT 事件监听器
    fun setListener(listener: MqttDeviceListener?) {
        this.listener = listener
    }

    // 为指定设备连接 Broker 并订阅设备命令主题
    @Synchronized
    fun connectDevice(brokerUrl: String, deviceId: String) {
        disconnectDevice(deviceId)
        val url = normalizeBrokerUrl(brokerUrl)
        val clientId = "crowdlens-$deviceId-${UUID.randomUUID().toString().take(8)}"
        val client = MqttAsyncClient(url, clientId, MemoryPersistence())
        clients[deviceId] = client

        // 配置连接回调：重连后重新订阅命令并恢复在线状态
        client.setCallback(object : MqttCallbackExtended {
            override fun connectComplete(reconnect: Boolean, serverURI: String?) {
                listener?.onMqttConnectionChanged(deviceId, true, if (reconnect) "MQTT 已重连" else "MQTT 已连接")
                client.subscribe(commandTopic(deviceId), 1)
                publishStatus(client, deviceId, "online")
            }

            override fun connectionLost(cause: Throwable?) {
                listener?.onMqttConnectionChanged(deviceId, false, "MQTT 已断开: ${cause?.message ?: "连接丢失"}")
            }

            override fun messageArrived(topic: String?, message: MqttMessage?) {
                // 只解析批次命令，图像传输统一走 HTTP
                val body = message?.payload?.toString(Charsets.UTF_8).orEmpty()
                runCatching {
                    val command = JSONObject(body)
                    listener?.onMqttBatchCommand(deviceId, command.optString("batch_id"))
                }
            }

            override fun deliveryComplete(token: IMqttDeliveryToken?) = Unit
        })

        // 配置自动重连、在线状态遗嘱与连接超时
        val options = MqttConnectOptions().apply {
            isAutomaticReconnect = true
            isCleanSession = true
            connectionTimeout = 10
            keepAliveInterval = 30
            setWill(statusTopic(deviceId), createStatusPayload(deviceId, "offline"), 1, true)
        }
        client.connect(options, null, object : IMqttActionListener {
            override fun onSuccess(asyncActionToken: IMqttToken?) {
                listener?.onMqttConnectionChanged(deviceId, true, "MQTT 已连接")
            }

            override fun onFailure(asyncActionToken: IMqttToken?, exception: Throwable?) {
                listener?.onMqttConnectionChanged(deviceId, false, "MQTT 连接失败: ${exception?.message ?: "未知错误"}")
            }
        })
    }

    // 断开指定设备的 MQTT 连接
    @Synchronized
    fun disconnectDevice(deviceId: String) {
        val client = clients.remove(deviceId) ?: return
        runCatching {
            if (client.isConnected) {
                publishStatus(client, deviceId, "offline")
            }
            client.disconnectForcibly()
            client.close()
        }
    }

    // 断开全部设备连接
    @Synchronized
    fun disconnectAll() {
        clients.keys.toList().forEach { disconnectDevice(it) }
    }

    // 发布设备状态消息
    private fun publishStatus(client: MqttAsyncClient, deviceId: String, status: String) {
        runCatching {
            if (client.isConnected) {
                val message = MqttMessage(createStatusPayload(deviceId, status)).apply {
                    qos = 1
                    isRetained = true
                }
                client.publish(statusTopic(deviceId), message)
            }
        }
    }

    // 创建设备状态 JSON 负载
    private fun createStatusPayload(deviceId: String, status: String): ByteArray {
        return JSONObject()
            .put("device_id", deviceId)
            .put("status", status)
            .put("sent_at", Instant.now().toString())
            .toString()
            .toByteArray()
    }

    // 生成设备命令主题
    private fun commandTopic(deviceId: String): String = "crowdlens/v1/devices/$deviceId/commands"

    // 生成设备状态主题
    private fun statusTopic(deviceId: String): String = "crowdlens/v1/devices/$deviceId/status"

    // 为未指定协议的 Broker 地址补充 TCP scheme
    private fun normalizeBrokerUrl(value: String): String {
        val trimmed = value.trim()
        return when {
            trimmed.startsWith("tcp://") || trimmed.startsWith("ssl://") -> trimmed
            trimmed.contains("://") -> trimmed
            else -> "tcp://$trimmed"
        }
    }
}

// 监听 MQTT 连接状态与批次命令事件
interface MqttDeviceListener {
    fun onMqttConnectionChanged(deviceId: String, connected: Boolean, message: String)
    fun onMqttBatchCommand(deviceId: String, batchId: String)
}
