<template>
  <div class="automation-webhooks-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>Webhook 配置（CI 自动触发）</span>
          <el-button type="primary" @click="showAddDialog">新增配置</el-button>
        </div>
      </template>

      <el-alert type="info" :closable="false" style="margin-bottom: 16px">
        <template #title>
          在代码仓库平台（如 Gitea：仓库 Settings → Webhooks → Add Webhook → Gitea）填入
          目标 URL <el-tag size="small">{{ webhookUrl }}</el-tag>，
          Secret 与本页配置一致，勾选 Push Events 与 Pull Request Events 即可接入。
        </template>
      </el-alert>

      <el-table :data="configs" v-loading="loading" border style="width: 100%">
        <el-table-column prop="id" label="ID" width="60" align="center" />
        <el-table-column prop="name" label="配置名称" width="140" show-overflow-tooltip />
        <el-table-column prop="platform" label="平台" width="90" align="center">
          <template #default="{ row }">
            <el-tag size="small">{{ platformText(row.platform) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="repo_url" label="仓库地址" min-width="220" show-overflow-tooltip />
        <el-table-column prop="branch_filter" label="分支过滤" width="120" show-overflow-tooltip />
        <el-table-column label="触发事件" width="130" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.on_push" size="small" type="success" style="margin-right:4px">Push</el-tag>
            <el-tag v-if="row.on_pull_request" size="small" type="warning">PR</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="task_count" label="绑定任务" width="90" align="center" />
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-tag :type="row.enabled ? 'success' : 'info'" size="small">
              {{ row.enabled ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center">
          <template #default="{ row }">
            <el-button type="primary" size="small" @click="handleEdit(row)">编辑</el-button>
            <el-button size="small" @click="showDeliveries(row)">投递记录</el-button>
            <el-button type="danger" size="small" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 新增/编辑配置 -->
    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑 Webhook 配置' : '新增 Webhook 配置'" width="640px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <el-form-item label="配置名称" prop="name">
          <el-input v-model="form.name" placeholder="如：算力测试仓-冒烟" />
        </el-form-item>
        <el-form-item label="仓库平台" prop="platform">
          <el-select v-model="form.platform" style="width: 100%">
            <el-option label="Gitea" value="gitea" />
            <el-option label="GitHub" value="github" />
            <el-option label="GitLab" value="gitlab" />
            <el-option label="Gitee" value="gitee" />
          </el-select>
        </el-form-item>
        <el-form-item label="仓库地址" prop="repo_url">
          <el-input v-model="form.repo_url" placeholder="Gitea 仓库页的 HTTP 克隆地址" />
        </el-form-item>
        <el-form-item label="签名密钥" prop="secret">
          <el-input v-model="form.secret" placeholder="与仓库 webhook 配置中的 Secret 一致" show-password />
        </el-form-item>
        <el-form-item label="分支过滤" prop="branch_filter">
          <el-input v-model="form.branch_filter" placeholder="逗号分隔，* 匹配任意，如 main,dev,release-*" />
          <div class="form-tip">留空或 * 表示所有分支都触发</div>
        </el-form-item>
        <el-form-item label="触发事件">
          <el-switch v-model="form.on_push" active-text="Push" style="margin-right: 16px" />
          <el-switch v-model="form.on_pull_request" active-text="Pull Request" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
        <el-form-item v-if="isEdit" label="绑定任务">
          <el-select v-model="form.task_ids" multiple filterable style="width: 100%"
                     placeholder="选择事件到达时自动执行的冒烟任务">
            <el-option v-for="t in tasks" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <div class="form-tip">新任务也可在"自动化任务"编辑页绑定本配置</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitLoading" @click="handleSubmit">确定</el-button>
      </template>
    </el-dialog>

    <!-- 投递记录 -->
    <el-dialog v-model="deliveryVisible" :title="`投递记录 - ${currentConfig?.name || ''}`" width="860px">
      <el-table :data="deliveries" v-loading="deliveryLoading" border size="small">
        <el-table-column prop="id" label="ID" width="60" align="center" />
        <el-table-column prop="event" label="事件" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.event === 'push' ? 'success' : 'warning'">
              {{ row.event === 'push' ? 'Push' : 'PR' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="deliveryStatusType(row.status)">{{ deliveryStatusText(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="Commit" width="110">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ (row.commit_sha || '').slice(0, 8) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="branch" label="分支" width="100" show-overflow-tooltip />
        <el-table-column label="触发任务" min-width="180">
          <template #default="{ row }">
            <span v-if="!row.triggered_tasks?.length" style="color: #909399">-</span>
            <el-tag v-for="t in row.triggered_tasks" :key="t.task_id" size="small" style="margin-right:4px">
              {{ t.task_name }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="detail" label="详情" min-width="140" show-overflow-tooltip />
        <el-table-column prop="created_at" label="时间" width="160">
          <template #default="{ row }">
            <span style="font-size: 12px">{{ formatDateTime(row.created_at) }}</span>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="deliveryPage.page"
        :total="deliveryPage.total"
        :page-size="10"
        layout="total, prev, pager, next"
        @current-change="loadDeliveries"
        style="margin-top: 12px; justify-content: center"
      />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getWebhookConfigList, createWebhookConfig, updateWebhookConfig,
  deleteWebhookConfig, getWebhookDeliveryList, getTaskList
} from '@/api/automation'

const loading = ref(false)
const submitLoading = ref(false)
const dialogVisible = ref(false)
const deliveryVisible = ref(false)
const deliveryLoading = ref(false)
const isEdit = ref(false)
const formRef = ref()
const configs = ref([])
const tasks = ref([])
const deliveries = ref([])
const currentConfig = ref(null)

const deliveryPage = reactive({ page: 1, total: 0 })

const form = reactive({
  id: null,
  name: '',
  platform: 'gitea',
  repo_url: '',
  secret: '',
  branch_filter: '*',
  on_push: true,
  on_pull_request: true,
  enabled: true,
  task_ids: []
})

const rules = {
  name: [{ required: true, message: '请输入配置名称', trigger: 'blur' }],
  platform: [{ required: true, message: '请选择平台', trigger: 'change' }],
  repo_url: [{ required: true, message: '请输入仓库地址', trigger: 'blur' }],
  secret: [{ required: true, message: '请输入签名密钥', trigger: 'blur' }]
}

// 平台入口地址（给用户复制到仓库侧）
const webhookUrl = computed(() => `${window.location.origin}/api/automation/webhooks/git/`)

const platformText = (p) => ({ gitea: 'Gitea', github: 'GitHub', gitlab: 'GitLab', gitee: 'Gitee' }[p] || p)
const deliveryStatusText = (s) => ({ accepted: '已触发', ignored: '已忽略', rejected: '签名拒绝', error: '异常' }[s] || s)
const deliveryStatusType = (s) => ({ accepted: 'success', ignored: 'info', rejected: 'danger', error: 'danger' }[s] || 'info')

const formatDateTime = (dt) => {
  if (!dt) return '-'
  return new Date(dt).toLocaleString('zh-CN', { hour12: false })
}

const loadConfigs = async () => {
  loading.value = true
  try {
    const res = await getWebhookConfigList({ page_size: 100 })
    configs.value = res.results || res.data?.results || []
  } catch (e) {
    ElMessage.error('加载Webhook配置失败')
  } finally {
    loading.value = false
  }
}

const loadTasks = async () => {
  try {
    const res = await getTaskList({ page_size: 100 })
    tasks.value = res.results || res.data?.results || []
  } catch (e) {
    tasks.value = []
  }
}

const showAddDialog = () => {
  isEdit.value = false
  Object.assign(form, {
    id: null, name: '', platform: 'gitea', repo_url: '', secret: '',
    branch_filter: '*', on_push: true, on_pull_request: true, enabled: true, task_ids: []
  })
  dialogVisible.value = true
}

const handleEdit = (row) => {
  isEdit.value = true
  Object.assign(form, {
    id: row.id, name: row.name, platform: row.platform, repo_url: row.repo_url,
    secret: '',  // 后端只写不读，编辑时留空表示不改
    branch_filter: row.branch_filter, on_push: row.on_push,
    on_pull_request: row.on_pull_request, enabled: row.enabled,
    task_ids: []
  })
  dialogVisible.value = true
}

const handleSubmit = async () => {
  await formRef.value.validate()
  submitLoading.value = true
  try {
    const payload = { ...form }
    if (isEdit.value) {
      // 绑定任务通过任务侧接口维护（M2M），配置侧只更新自身字段
      delete payload.task_ids
      if (!payload.secret) delete payload.secret  // 留空不改密钥
      await updateWebhookConfig(form.id, payload)
      ElMessage.success('Webhook配置已更新')
    } else {
      delete payload.task_ids
      await createWebhookConfig(payload)
      ElMessage.success('Webhook配置已创建，请到仓库平台添加 webhook 并填入相同的 Secret')
    }
    dialogVisible.value = false
    loadConfigs()
  } catch (e) {
    ElMessage.error(e.response?.data ? Object.values(e.response.data).flat().join('; ') : '保存失败')
  } finally {
    submitLoading.value = false
  }
}

const handleDelete = async (row) => {
  await ElMessageBox.confirm(`确定删除配置「${row.name}」？绑定的任务将不再被触发`, '确认删除', { type: 'warning' })
  try {
    await deleteWebhookConfig(row.id)
    ElMessage.success('已删除')
    loadConfigs()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

const showDeliveries = (row) => {
  currentConfig.value = row
  deliveryPage.page = 1
  deliveryVisible.value = true
  loadDeliveries()
}

const loadDeliveries = async () => {
  deliveryLoading.value = true
  try {
    const res = await getWebhookDeliveryList({
      config: currentConfig.value.id,
      page: deliveryPage.page, page_size: 10
    })
    const data = res.results ? res : (res.data || {})
    deliveries.value = data.results || []
    deliveryPage.total = data.count || 0
  } catch (e) {
    ElMessage.error('加载投递记录失败')
  } finally {
    deliveryLoading.value = false
  }
}

onMounted(() => {
  loadConfigs()
  loadTasks()
})
</script>

<style scoped>
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.form-tip {
  font-size: 12px;
  color: #909399;
  line-height: 1.4;
  margin-top: 4px;
}
</style>
