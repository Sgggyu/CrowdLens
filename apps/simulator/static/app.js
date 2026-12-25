const state = {
  status: null,
  batch: null,
  views: [],
  mappings: [],
};

const PAGE_TITLES = {
  overview: '运行总览',
  dataset: '数据集管理',
  devices: '设备映射',
  messaging: 'MQTT 连接与消息',
};

const $ = (id) => document.getElementById(id);

// 发送 JSON 请求并将服务端错误转换为界面异常
async function request(url, options = {}) {
  const response = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (response.ok) {
    return payload;
  }
  const detail = payload.detail;
  if (typeof detail === 'string') {
    throw new Error(detail);
  }
  if (detail && Array.isArray(detail.errors)) {
    throw new Error(`${detail.message}: ${detail.errors.join('; ')}`);
  }
  throw new Error(detail?.message || response.statusText);
}

// 展示短暂的操作反馈
function showToast(message) {
  const toast = $('toast');
  toast.textContent = message;
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 2500);
}

// 展示操作错误
function showError(error) {
  showToast(error.message || String(error));
}

// 转义动态插入页面的文本
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[char]));
}

// 仅在用户未编辑输入框时同步服务端值
function updateInputValue(input, value) {
  if (document.activeElement !== input && input.dataset.edited !== 'true') {
    input.value = value;
  }
}

// 获取总览数据并刷新批次、记录与 MQTT 状态
async function loadStatus() {
  try {
    state.status = await request('/api/v1/status');
    state.views = state.status.dataset.views || [];
    state.mappings = state.status.mappings || [];
    renderStatus();
    await loadBatch();
    await loadRecords();
    await loadMqtt();
  } catch (error) {
    $('serviceLabel').textContent = '服务不可用';
    $('serviceDot').className = 'dot bad';
    $('sideStatus').textContent = '服务不可用';
    $('sideDot').className = 'dot bad';
  }
}

// 将服务状态映射到总览与数据集页面
function renderStatus() {
  const status = state.status;
  const dataset = status.dataset;
  const mqtt = status.mqtt;
  const onlineCount = state.mappings.filter((item) => item.online).length;

  // 更新服务、指标与数据集摘要
  $('serviceLabel').textContent = '服务正常';
  $('serviceDot').className = 'dot ok';
  $('sideStatus').textContent = 'Simulator 已就绪';
  $('sideDot').className = 'dot ok';
  $('metricFrames').textContent = dataset.batch_count.toLocaleString();
  $('metricFrameNote').textContent = dataset.ready
    ? `当前源帧 ${dataset.current_frame_id}`
    : '等待包含图片的视角条目';
  $('metricUploads').textContent = status.record_count.toLocaleString();
  $('metricDevices').textContent = `${onlineCount} / ${state.mappings.length}`;
  $('metricMqtt').textContent = mqtt.connected ? '已连接' : '未连接';
  $('metricMqtt').style.color = mqtt.connected ? 'var(--green)' : 'var(--muted)';
  $('metricMqttHost').textContent = `${mqtt.host}:${mqtt.port}`;
  $('datasetDot').className = `dot ${dataset.ready ? 'ok' : 'warn'}`;
  $('datasetLabel').textContent = dataset.ready
    ? `${dataset.views.length} 个视角 · ${dataset.batch_count} 组同步帧`
    : '数据集未就绪';
  $('datasetName').textContent = dataset.ready
    ? `${dataset.views.length} 个视角已就绪`
    : '尚未配置可用视角';
  $('datasetDetail').textContent = dataset.ready
    ? `当前同步帧 ${dataset.current_frame_id} · ${dataset.batch_count} 组可用帧`
    : '在数据集管理中添加包含图片的视角条目或导入 WILDTRACK 目录';
  $('datasetName2').textContent = dataset.ready
    ? `${dataset.views.length} 个视角 · ${dataset.batch_count} 组同步帧`
    : '等待导入或手动配置';
  $('datasetDetail2').textContent = dataset.ready
    ? dataset.views.map((view) => `${view.camera_id}(${view.image_count})`).join(' / ')
    : '阶段一使用 c2、c5、c6；解压后目录中包含 Image_subsets/C2、C5、C6 即可。';
  $('datasetSummary').textContent = dataset.ready
    ? `已加载 ${dataset.views.length} 个视角、${dataset.batch_count} 组同步帧；当前源帧 ${dataset.current_frame_id}；source_timestamp 为空。`
    : '尚未找到所有视角共有的同步图片，请检查各条目图片目录及源帧文件名。';

  // 同步自动发布与间隔输入状态
  $('autoPublishSwitch').checked = Boolean(status.playing);
  updateInputValue($('intervalInput'), status.interval_ms);
  updateInputValue($('mqttHost'), mqtt.host);
  updateInputValue($('mqttPort'), mqtt.port);
  $('mqttStatusLabel').textContent = mqtt.connected ? 'Broker 已连接' : 'Broker 未连接';
  $('mqttHostLabel').textContent = `${mqtt.host}:${mqtt.port}`;
  $('mqttError').textContent = mqtt.error || '';

  renderDevices();
  renderMappingsTable();
  renderDatasetViews();
}

// 读取并展示当前同步批次
async function loadBatch() {
  try {
    state.batch = await request('/api/v1/batches/current');
    renderBatch();
  } catch (error) {
    state.batch = null;
    $('viewGrid').innerHTML = '<div class="empty" style="grid-column:1/-1">添加视角条目并放入图片后将在此显示同步画面</div>';
    $('batchId').textContent = '等待视角条目';
  }
}

// 按当前视角条目渲染同步图像
function renderBatch() {
  const batch = state.batch;
  if (!batch) {
    return;
  }
  $('batchId').textContent = `${batch.frame_id} · ${batch.cameras.length} 个视角`;
  $('batchTime').textContent = `captured_at ${batch.captured_at} · source_timestamp: null`;
  $('viewGrid').innerHTML = batch.cameras.map((camera) => `
    <article class="view-card">
      <div class="view-photo">
        <img src="${escapeHtml(camera.image_url)}?t=${encodeURIComponent(batch.frame_id)}" alt="${escapeHtml(camera.camera_id)} ${escapeHtml(camera.metadata.source_frame_id)}" loading="lazy">
        <span class="view-tag">${escapeHtml(camera.camera_id)}</span>
        <span class="view-live"></span>
      </div>
      <div class="view-caption">
        <div class="view-name"><span>${escapeHtml(camera.name || camera.camera_id)}</span><span style="color:var(--green)">SYNC</span></div>
        <div class="view-id">${escapeHtml(camera.device_id)} · frame ${escapeHtml(camera.metadata.source_frame_id)}</div>
      </div>
    </article>
  `).join('') || '<div class="empty" style="grid-column:1/-1">当前批次没有可用图像</div>';
}

// 渲染总览中的设备在线状态
function renderDevices() {
  const list = state.mappings;
  $('deviceList').innerHTML = list.length
    ? list.map((item) => `
      <div class="device-row">
        <div class="device-info">
          <div class="device-avatar">${escapeHtml(item.camera_id.slice(-3))}</div>
          <div>
            <div class="device-camera">${escapeHtml(item.name || item.camera_id)}</div>
            <div class="device-id">${escapeHtml(item.camera_id)} · ${escapeHtml(item.device_id)}</div>
          </div>
        </div>
        <div class="device-state"><span class="dot ${item.online ? 'ok' : ''}"></span>${item.online ? '在线' : '待连接'}</div>
      </div>
    `).join('')
    : '<div class="empty">尚无视角条目</div>';
}

// 渲染设备映射编辑列表
function renderMappingsTable() {
  $('mappingCount').textContent = `${state.mappings.length} 个视角`;
  $('mappingEditor').innerHTML = state.mappings.length
    ? state.mappings.map((item) => `
      <div class="mapping-row">
        <span>
          ${escapeHtml(item.name || item.camera_id)}
          <br><span style="font-size:10px;color:var(--muted)">${escapeHtml(item.camera_id)}</span>
        </span>
        <input class="text-input mapping-input" data-view-id="${escapeHtml(item.view_id)}" value="${escapeHtml(item.device_id)}" aria-label="${escapeHtml(item.camera_id)} 设备 ID">
      </div>
    `).join('')
    : '<div class="empty">尚无视角条目，请先在数据集管理中添加</div>';
}

// 渲染数据集视角条目表格
function renderDatasetViews() {
  $('viewCountLabel').textContent = `${state.views.length} 个视角`;
  $('viewRows').innerHTML = state.views.length
    ? state.views.map((view) => {
      const metadata = [
        view.session_id ? `session: ${view.session_id}` : 'session: 默认',
        view.scene_id ? `scene: ${view.scene_id}` : 'scene: 默认',
        view.calibration_id ? `calibration: ${view.calibration_id}` : 'calibration: 自动',
      ].join('<br>');
      return `
        <tr>
          <td><strong>${escapeHtml(view.name || view.camera_id)}</strong><br><span class="mono">${escapeHtml(view.camera_id)}</span></td>
          <td>${escapeHtml(view.device_id)}</td>
          <td>${escapeHtml(view.image_dir)}</td>
          <td>${view.image_count}</td>
          <td style="font-size:10px;color:var(--muted)">${metadata}</td>
          <td>
            <div class="row-actions">
              <button class="button small" data-action="edit" data-view-id="${escapeHtml(view.id)}">编辑</button>
              <button class="button small danger" data-action="delete" data-view-id="${escapeHtml(view.id)}">删除</button>
            </div>
          </td>
        </tr>
      `;
    }).join('')
    : '<tr><td class="empty" colspan="6">尚无视角条目</td></tr>';
}

// 读取并展示最近的 HTTP 传输记录
async function loadRecords() {
  const result = await request('/api/v1/records');
  $('recordCount').textContent = `${result.records.length} 条记录`;
  $('recordRows').innerHTML = result.records.length
    ? result.records.slice(0, 8).map((record) => `
      <tr>
        <td>${escapeHtml(new Date(record.time).toLocaleTimeString())}</td>
        <td>${escapeHtml(record.direction)}<br><span style="color:#89949c">${escapeHtml(record.protocol)}</span></td>
        <td>${escapeHtml(record.device_id)}<br><span style="color:#89949c">${escapeHtml(record.camera_id)}</span></td>
        <td class="mono">${escapeHtml(record.batch_id)}</td>
        <td>${record.image_bytes.toLocaleString()} B / ${record.payload_bytes.toLocaleString()} B</td>
        <td class="mono" title="${escapeHtml(record.sha256)}">${escapeHtml(record.sha256.slice(0, 12))}…</td>
        <td><span class="status-pill ${record.status === 'accepted' ? '' : 'error'}">${escapeHtml(record.status)}</span></td>
      </tr>
    `).join('')
    : '<tr><td class="empty" colspan="7">尚无传输记录</td></tr>';
}

// 读取 MQTT 状态与消息日志
async function loadMqtt() {
  const result = await request('/api/v1/mqtt');
  const logs = result.logs || [];
  const renderLogs = (logList) => logList.length
    ? logList.map((log) => `<div class="mqtt-log"><span class="mono">${escapeHtml(new Date(log.time).toLocaleTimeString())}</span> · ${escapeHtml(log.direction)} · <span class="mono">${escapeHtml(log.topic)}</span> · ${escapeHtml(log.message)}</div>`).join('')
    : '<div class="empty">暂无 MQTT 消息</div>';
  $('mqttLogs').innerHTML = renderLogs(logs.slice(0, 6));
  $('mqttLogsPage').innerHTML = renderLogs(logs);
  $('metricMqtt').textContent = result.connected ? '已连接' : '未连接';
  $('metricMqtt').style.color = result.connected ? 'var(--green)' : 'var(--muted)';
  $('mqttStatusLabel').textContent = result.connected ? 'Broker 已连接' : 'Broker 未连接';
  $('mqttError').textContent = result.error || '';
}

// 刷新全部页面数据
async function refreshAll() {
  await loadStatus();
}

// 切换当前页面并同步导航高亮
function setPage(name) {
  document.querySelectorAll('.nav button').forEach((button) => button.classList.toggle('active', button.dataset.page === name));
  document.querySelectorAll('.page').forEach((page) => page.classList.toggle('active', page.id === `page-${name}`));
  $('crumbName').textContent = PAGE_TITLES[name] || name;
}

// 控制自动发布开关
async function handleAutoPublishChange(event) {
  const enabled = event.target.checked;
  try {
    await request(enabled ? '/api/v1/control/play' : '/api/v1/control/pause', { method: 'POST' });
    showToast(enabled ? '自动发布帧已开启' : '自动发布帧已关闭');
    await refreshAll();
  } catch (error) {
    event.target.checked = !enabled;
    showError(error);
  }
}

// 应用手动输入的发布间隔
async function applyPublishInterval() {
  const input = $('intervalInput');
  const value = Number(input.value);
  if (!Number.isInteger(value) || value < 200 || value > 60000) {
    showError(new Error('发布间隔必须是 200 到 60000 之间的整数毫秒'));
    return;
  }
  try {
    const result = await request('/api/v1/control/interval', {
      method: 'PUT',
      body: JSON.stringify({ interval_ms: value }),
    });
    input.dataset.edited = 'false';
    input.value = result.interval_ms;
    showToast(`发布间隔已设为 ${result.interval_ms} ms`);
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 手动推进或回退同步帧
async function publishFrame(url) {
  try {
    state.batch = await request(url, { method: 'POST' });
    renderBatch();
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 打开视角条目编辑弹窗
function openViewModal(view) {
  const editing = Boolean(view);
  $('viewModalTitle').textContent = editing ? '编辑视角' : '新增视角';
  $('viewIdInput').value = editing ? view.id : '';
  $('viewNameInput').value = editing ? view.name : '';
  $('viewCameraInput').value = editing ? view.camera_id : '';
  $('viewDeviceInput').value = editing ? view.device_id : '';
  $('viewImageDirInput').value = editing ? view.image_dir : '';
  $('viewSessionInput').value = editing ? view.session_id : '';
  $('viewSceneInput').value = editing ? view.scene_id : '';
  $('viewCalibrationInput').value = editing ? view.calibration_id : '';
  $('viewModal').classList.remove('hidden');
}

// 关闭视角条目编辑弹窗
function closeViewModal() {
  $('viewModal').classList.add('hidden');
}

// 提交视角条目新增或编辑
async function submitViewForm(event) {
  event.preventDefault();
  const viewId = $('viewIdInput').value.trim();
  const payload = {
    name: $('viewNameInput').value.trim(),
    camera_id: $('viewCameraInput').value.trim(),
    device_id: $('viewDeviceInput').value.trim(),
    image_dir: $('viewImageDirInput').value.trim(),
    session_id: $('viewSessionInput').value.trim(),
    scene_id: $('viewSceneInput').value.trim(),
    calibration_id: $('viewCalibrationInput').value.trim(),
  };
  const url = viewId ? `/api/v1/dataset/views/${encodeURIComponent(viewId)}` : '/api/v1/dataset/views';
  try {
    await request(url, {
      method: viewId ? 'PUT' : 'POST',
      body: JSON.stringify(payload),
    });
    showToast(viewId ? '视角条目已更新' : '视角条目已添加');
    closeViewModal();
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 删除视角条目
async function deleteView(view) {
  if (!confirm(`确认删除视角条目 ${view.camera_id}？`)) {
    return;
  }
  try {
    await request(`/api/v1/dataset/views/${encodeURIComponent(view.id)}`, { method: 'DELETE' });
    showToast('视角条目已删除');
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 处理视角条目表格的编辑与删除操作
function handleViewRowClick(event) {
  const button = event.target.closest('button[data-action]');
  if (!button) {
    return;
  }
  const view = state.views.find((item) => item.id === button.dataset.viewId);
  if (!view) {
    return;
  }
  if (button.dataset.action === 'edit') {
    openViewModal(view);
  } else {
    deleteView(view);
  }
}

// 导入 WILDTRACK 三视角目录
async function importDataset() {
  const countText = $('importCount').value.trim();
  const imagesPerView = countText === '' ? 0 : Number(countText);
  if (!Number.isInteger(imagesPerView) || imagesPerView < 0) {
    showError(new Error('每个视角导入张数必须是非负整数，留空表示导入全部'));
    return;
  }
  try {
    const result = await request('/api/v1/dataset/import', {
      method: 'POST',
      body: JSON.stringify({
        source_dir: $('wildtrackPath').value.trim(),
        images_per_view: imagesPerView,
      }),
    });
    // 请求张数超过目录实际图片数时提示可用上限
    const limited = imagesPerView > 0 && result.views.some((view) => view.image_count < imagesPerView);
    if (limited) {
      const availableCount = Math.min(...result.views.map((view) => view.image_count));
      showToast(`已导入 ${result.views.length} 个视角、${result.batch_count} 组同步帧（目录每视角仅 ${availableCount} 张可用）`);
    } else {
      showToast(`已导入 ${result.views.length} 个视角、${result.batch_count} 组同步帧`);
    }
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 重新扫描各视角图片目录
async function refreshDataset() {
  try {
    await request('/api/v1/dataset/refresh', { method: 'POST' });
    showToast('已重新扫描视角图片');
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 保存设备映射
async function saveMappings() {
  const mappings = [...$('mappingEditor').querySelectorAll('.mapping-input')].map((input) => ({
    view_id: input.dataset.viewId,
    device_id: input.value.trim(),
  }));
  try {
    const result = await request('/api/v1/devices/mappings', {
      method: 'PUT',
      body: JSON.stringify({ mappings }),
    });
    state.mappings = result.mappings;
    showToast('设备映射已保存');
    await refreshAll();
  } catch (error) {
    showError(error);
  }
}

// 连接 MQTT Broker
async function connectMqtt() {
  const hostInput = $('mqttHost');
  const portInput = $('mqttPort');
  try {
    const result = await request('/api/v1/mqtt', {
      method: 'PUT',
      body: JSON.stringify({ host: hostInput.value.trim(), port: Number(portInput.value) }),
    });
    hostInput.dataset.edited = 'false';
    portInput.dataset.edited = 'false';
    hostInput.value = result.host;
    portInput.value = result.port;
    showToast('正在连接 MQTT Broker');
    setTimeout(loadMqtt, 500);
  } catch (error) {
    showError(error);
  }
}

// 标记用户正在编辑的输入框
function markInputEdited(event) {
  event.target.dataset.edited = 'true';
}

// 绑定导航、页面入口与操作按钮
function bindEvents() {
  document.querySelectorAll('.nav button').forEach((button) => button.addEventListener('click', () => setPage(button.dataset.page)));
  document.querySelectorAll('[data-page-link]').forEach((button) => button.addEventListener('click', () => setPage(button.dataset.pageLink)));
  $('refreshButton').addEventListener('click', refreshAll);
  $('autoPublishSwitch').addEventListener('change', handleAutoPublishChange);
  $('intervalApplyButton').addEventListener('click', applyPublishInterval);
  $('intervalInput').addEventListener('input', markInputEdited);
  $('intervalInput').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      applyPublishInterval();
    }
  });
  $('stepButton').addEventListener('click', () => publishFrame('/api/v1/control/step'));
  $('nextButton').addEventListener('click', () => publishFrame('/api/v1/control/step'));
  $('prevButton').addEventListener('click', () => publishFrame('/api/v1/control/previous'));
  $('addViewButton').addEventListener('click', () => openViewModal(null));
  $('viewModalClose').addEventListener('click', closeViewModal);
  $('viewCancelButton').addEventListener('click', closeViewModal);
  $('viewForm').addEventListener('submit', submitViewForm);
  $('viewRows').addEventListener('click', handleViewRowClick);
  $('importButton').addEventListener('click', importDataset);
  $('refreshDatasetButton').addEventListener('click', refreshDataset);
  $('mappingButton').addEventListener('click', saveMappings);
  $('connectMqttButton').addEventListener('click', connectMqtt);
  $('mqttHost').addEventListener('input', markInputEdited);
  $('mqttPort').addEventListener('input', markInputEdited);
}

bindEvents();
setInterval(refreshAll, 4000);
refreshAll();
