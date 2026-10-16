<template>
  <div class="testcases-page">
    <el-container style="gap: 16px">
      <!-- 左侧：用例视图树（基线用例 + 各版本） -->
      <el-aside width="260px">
        <el-card shadow="never">
          <template #header>
            <div style="display: flex; justify-content: space-between; align-items: center">
              <span style="font-weight: 600">用例视图</span>
            </div>
          </template>
          <el-tree :data="viewTree" node-key="key" highlight-current
                   :current-node-key="currentKey"
                   @node-click="onViewClick"
                   default-expand-all>
            <template #default="{ data }">
              <span style="display: flex; align-items: center; gap: 6px; width: 100%">
                <el-icon v-if="data.kind==='baseline'" color="#4472C4"><ElIcons.Collection /></el-icon>
                <el-icon v-else-if="data.kind==='product'" color="#67C23A"><ElIcons.Platform /></el-icon>
                <el-icon v-else color="#E6A23C"><ElIcons.CollectionTag /></el-icon>
                <span :style="{fontWeight: data.kind==='version' ? 'normal' : '600'}">{{ data.label }}</span>
                <el-tag v-if="data.kind==='baseline'" size="small" type="info">{{ data.count }}</el-tag>
                <el-tag v-else-if="data.kind==='version'" size="small" type="warning">{{ data.count }}</el-tag>
              </span>
            </template>
          </el-tree>
          <div style="font-size: 12px; color: #909399; line-height: 1.6; margin-top: 8px">
            基线用例 = 平台全量用例主库；版本用例从产品项目模块的已有版本中选择（本页不可新建版本）。
          </div>
        </el-card>
      </el-aside>

      <!-- 右侧：当前视图的用例管理 -->
      <el-main style="padding: 0">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>{{ headerTitle }}</span>
              <div>
                <!-- 基线视图：全量用例管理 -->
                <template v-if="currentView.kind === 'baseline'">
                  <el-button @click="handleDownloadTemplate">下载导入模板</el-button>
                  <el-button @click="handleImport">导入</el-button>
                  <el-button @click="handleExport">导出</el-button>
                  <el-button type="primary" @click="showAddDialog">新增用例</el-button>
                </template>
                <!-- 版本视图：该版本基线管理 -->
                <template v-else>
                  <el-button type="primary" size="default" @click="showVersionBindDialog">从基线导入用例</el-button>
                  <el-button type="success" @click="showVersionCreateCase">新建用例</el-button>
                  <el-button @click="showVersionSyncDialog">从其他版本同步</el-button>
                </template>
              </div>
            </div>
          </template>

          <!-- 版本视图提示条 -->
          <el-alert v-if="currentView.kind === 'version'" type="info" :closable="false" style="margin-bottom: 12px">
            <template #title>
              {{ currentView.path }} ｜ 基线 {{ versionStats.total || 0 }} 条：
              未执行 {{ versionStats.not_run || 0 }} / 通过 {{ versionStats.passed || 0 }} /
              失败 {{ versionStats.failed || 0 }} / 阻塞 {{ versionStats.blocked || 0 }}
              （子用例集请到"产品项目"页管理）
            </template>
          </el-alert>

          <el-form :inline="true" :model="filters" class="filter-form">
            <el-form-item label="模块">
              <el-select v-model="filters.module" placeholder="全部" clearable filterable style="width: 150px">
                <el-option v-for="m in moduleOptions" :key="m.name" :label="m.name" :value="m.name" />
              </el-select>
            </el-form-item>
            <el-form-item label="优先级">
              <el-select v-model="filters.priority" placeholder="请选择" clearable style="width: 110px">
                <el-option label="P0" value="P0" />
                <el-option label="P1" value="P1" />
                <el-option label="P2" value="P2" />
                <el-option label="P3" value="P3" />
              </el-select>
            </el-form-item>
            <el-form-item label="状态" v-if="currentView.kind === 'baseline'">
              <el-select v-model="filters.status" placeholder="请选择" clearable style="width: 110px">
                <el-option label="草稿" value="draft" />
                <el-option label="激活" value="active" />
                <el-option label="归档" value="archived" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="reload">查询</el-button>
              <el-button @click="resetFilters">重置</el-button>
            </el-form-item>
          </el-form>

          <el-table :data="tableData" v-loading="loading" border>
            <el-table-column prop="case_number" label="用例编号" width="150">
              <template #default="{ row }">
                <span style="font-family: monospace">{{ row.case_number }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="module" label="模块" width="110" />
            <el-table-column prop="title" label="用例名称" min-width="180" show-overflow-tooltip />
            <el-table-column prop="priority" label="优先级" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="getPriorityType(row.priority)" size="small">{{ getPriorityText(row.priority) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="currentView.kind === 'baseline'" prop="status" label="状态" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="getStatusType(row.status)" size="small">{{ getStatusText(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="currentView.kind === 'version'" label="执行状态" width="110" align="center">
              <template #default="{ row }">
                <el-select :model-value="row.execution_status" size="small"
                           @change="(v) => changeVersionCaseStatus(row, v)">
                  <el-option label="未执行" value="not_run" />
                  <el-option label="通过" value="passed" />
                  <el-option label="失败" value="failed" />
                  <el-option label="阻塞" value="blocked" />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column prop="created_by_name" label="创建人" width="90" />
            <el-table-column label="操作" width="210" align="center">
              <template #default="{ row }">
                <template v-if="currentView.kind === 'baseline'">
                  <el-button type="primary" size="small" @click="handleView(row)">查看</el-button>
                  <el-button type="warning" size="small" @click="handleEdit(row)">编辑</el-button>
                  <el-button type="danger" size="small" @click="handleDelete(row)">删除</el-button>
                </template>
                <template v-else>
                  <el-button type="primary" size="small" @click="handleViewVersionCase(row)">查看</el-button>
                  <el-button type="danger" size="small" plain @click="handleRemoveFromVersion(row)">移出版本</el-button>
                </template>
              </template>
            </el-table-column>
          </el-table>

          <el-pagination
            v-if="currentView.kind === 'baseline'"
            v-model:current-page="pagination.page"
            v-model:page-size="pagination.size"
            :total="pagination.total"
            :page-sizes="[10, 20, 50, 100]"
            layout="total, sizes, prev, pager, next, jumper"
            @size-change="reload"
            @current-change="reload"
            style="margin-top: 20px; justify-content: center"
          />
        </el-card>
      </el-main>
    </el-container>

    <!-- 用例编辑对话框（基线视图，与原版一致） -->
    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="800px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px" :disabled="isView">
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="用例编号" prop="case_number">
              <el-input v-model="form.case_number" placeholder="留空自动分配，如 test_lane_001.py" :disabled="isEdit" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="所属模块" prop="module">
              <el-select v-model="form.module" placeholder="从模块配置选择" filterable allow-create
                         default-first-option style="width: 100%">
                <el-option v-for="m in moduleOptions" :key="m.name" :label="m.name" :value="m.name" />
              </el-select>
              <div class="form-tip">在「模块配置」页维护模块字典；allow-create允许临时新模块</div>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="用例名称" prop="title">
              <el-input v-model="form.title" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="优先级" prop="priority">
              <el-select v-model="form.priority">
                <el-option label="P0" value="P0" />
                <el-option label="P1" value="P1" />
                <el-option label="P2" value="P2" />
                <el-option label="P3" value="P3" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="用例说明">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="前置条件">
          <el-input v-model="form.preconditions" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="测试步骤">
          <el-input v-model="form.stepsText" type="textarea" :rows="4" placeholder="每行一个步骤" />
        </el-form-item>
        <el-form-item label="预期结果" prop="expected_result">
          <el-input v-model="form.expected_result" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="自动化脚本">
          <el-input v-model="form.automation_script"
                    placeholder="仓库相对路径，如 tests/test_lane_001.py（留空可用「脚本自动匹配」生成）" />
          <div class="form-tip">
            编号即脚本名（test_lane_001.py）；此处填脚本在仓库中的相对路径（目录部分），匹配时自动生成
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitLoading" @click="handleSubmit" v-if="!isView">确定</el-button>
      </template>
    </el-dialog>

    <!-- 版本内新建用例 -->
    <el-dialog v-model="versionCaseDialog" :title="`新建用例（${currentView.label}）`" width="620px">
      <el-form :model="versionCaseForm" label-width="100px">
        <el-form-item label="用例名称" required>
          <el-input v-model="versionCaseForm.title" />
        </el-form-item>
        <el-form-item label="用例编号">
          <el-input v-model="versionCaseForm.case_number" placeholder="留空自动分配，如 test_lane_001.py" />
        </el-form-item>
        <el-form-item label="模块">
          <el-input v-model="versionCaseForm.module" placeholder="留空默认用产品编码" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="versionCaseForm.priority">
            <el-option label="P0" value="P0" /><el-option label="P1" value="P1" />
            <el-option label="P2" value="P2" /><el-option label="P3" value="P3" />
          </el-select>
        </el-form-item>
        <el-form-item label="预期结果" required>
          <el-input v-model="versionCaseForm.expected_result" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="测试步骤">
          <el-input v-model="versionCaseForm.stepsText" type="textarea" :rows="3" placeholder="每行一个步骤" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="versionCaseDialog = false">取消</el-button>
        <el-button type="primary" @click="submitVersionCase">创建（入版本基线）</el-button>
      </template>
    </el-dialog>

    <!-- 从基线导入用例到版本 -->
    <el-dialog v-model="versionBindDialog" title="从基线导入用例到本版本" width="640px">
      <el-input v-model="bindSearch" placeholder="按编号/名称搜索基线用例" clearable
                style="margin-bottom: 10px" @change="loadBindOptions" />
      <el-table :data="bindOptions" v-loading="bindLoading" border size="small"
                height="360" @selection-change="onBindSelection">
        <el-table-column type="selection" width="45" />
        <el-table-column label="用例编号" width="150">
          <template #default="{ row }">
            <span style="font-family: monospace">{{ row.case_number }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="用例名称" min-width="200" show-overflow-tooltip />
        <el-table-column prop="module" label="模块" width="110" />
      </el-table>
      <template #footer>
        <el-button @click="versionBindDialog = false">取消</el-button>
        <el-button type="primary" :disabled="!selectedBindIds.length" @click="submitVersionBind">
          导入选中（{{ selectedBindIds.length }}）
        </el-button>
      </template>
    </el-dialog>

    <!-- 从其他版本同步 -->
    <el-dialog v-model="versionSyncDialog" title="从其他版本同步用例（合并到本版本基线）" width="480px">
      <el-form label-width="110px">
        <el-form-item label="选择来源版本">
          <el-select v-model="syncFromVersionId" placeholder="选择要复制的版本" style="width: 100%" filterable>
            <el-option v-for="v in otherVersions" :key="v.id"
                       :label="v.label" :value="v.id" :disabled="v.disabled" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-alert type="info" :closable="false">
            <template #title>复制来源版本基线中的全部用例到本版本（已在的跳过）。执行状态不复制。</template>
          </el-alert>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="versionSyncDialog = false">取消</el-button>
        <el-button type="primary" :disabled="!syncFromVersionId" @click="submitVersionSync">同步</el-button>
      </template>
    </el-dialog>

    <input ref="fileInput" type="file" accept=".xlsx,.xls" style="display: none" @change="handleFileChange" />
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as ElIcons from '@element-plus/icons-vue'
import {
  getTestCaseList, createTestCase, updateTestCase, deleteTestCase,
  importTestCases, exportTestCases, downloadImportTemplate, getModuleList
} from '@/api/testcase'
import {
  getProductTree, bindVersionCases, unbindVersionCase,
  updateVersionCaseStatus, getVersionCaseStatistics, getVersionCases,
  createCaseInVersion, bindVersionCasesFromVersions
} from '@/api/products'

// ------- 视图树（左侧） -------
const viewTree = ref([])
const currentView = ref({ kind: 'baseline', key: 'baseline', label: '基线用例' })
const currentKey = ref('baseline')
const versionStats = ref({})
// 全部版本平铺（供"从其他版本同步"）
const allVersions = ref([])

const headerTitle = computed(() =>
  currentView.value.kind === 'baseline'
    ? '基线用例（平台全量主库）'
    : `版本用例 - ${currentView.value.path}`)

const loadViewTree = async () => {
  try {
    const res = await getProductTree()
    const products = res.results || res.data?.results || res.data || []
    const tree = [{
      key: 'baseline', kind: 'baseline', label: '基线用例',
      count: null, // 加载用例后回填
    }]
    const flat = []
    for (const p of products) {
      const children = (p.projects || []).flatMap(pr =>
        (pr.versions || []).map(v => {
          const node = {
            key: `version-${v.id}`, kind: 'version', id: v.id,
            label: v.name, count: v.case_count,
            path: `${p.name} / ${pr.name}`,
            productId: p.id, projectName: pr.name,
          }
          flat.push({ ...node, treeLabel: `${p.name} / ${pr.name} / ${v.name}` })
          return node
        }))
      if (children.length) {
        tree.push({ key: `product-${p.id}`, kind: 'product', label: p.name, children })
      }
    }
    viewTree.value = tree
    allVersions.value = flat
    // 基线计数
    const cnt = await getTestCaseList({ page_size: 1 })
    const d = cnt.data || cnt
    const total = d.count ?? (d.results || []).length
    if (tree[0]) tree[0].count = total
  } catch (e) {
    viewTree.value = [{ key: 'baseline', kind: 'baseline', label: '基线用例', count: 0 }]
  }
}

const onViewClick = (data) => {
  currentKey.value = data.key
  currentView.value = data
  versionStats.value = {}
  pagination.page = 1
  reload()
}

// ------- 表格数据 -------
const loading = ref(false)
const tableData = ref([])
const pagination = reactive({ page: 1, size: 20, total: 0 })
const filters = reactive({ module: '', priority: '', status: '' })
const moduleOptions = ref([])

const loadModuleOptions = async () => {
  try {
    const res = await getModuleList({ enabled_only: 'true' })
    moduleOptions.value = res.data || res
  } catch (e) {
    moduleOptions.value = []  // 非管理员网络失败不阻断用例页
  }
}

const reload = async () => {
  if (currentView.value.kind === 'baseline') {
    await loadTestCases()
  } else {
    await loadVersionCases()
  }
}

const loadTestCases = async () => {
  loading.value = true
  try {
    const res = await getTestCaseList({
      page: pagination.page, page_size: pagination.size, ...filters
    })
    tableData.value = res.data.results
    pagination.total = res.data.count
    // 回填侧边栏基线计数
    if (viewTree.value[0]) viewTree.value[0].count = pagination.total
  } catch (error) {
    ElMessage.error('加载测试用例失败')
  } finally {
    loading.value = false
  }
}

const loadVersionCases = async () => {
  loading.value = true
  try {
    // 版本视图：拉该版本基线用例（后端支持模块/优先级过滤走用例表字段）
    const vid = currentView.value.id
    const [casesRes, statsRes] = await Promise.all([
      getVersionCases(vid),
      getVersionCaseStatistics(vid)
    ])
    tableData.value = (casesRes.data || casesRes) || []
    // 前端过滤（模块/优先级）
    if (filters.module) {
      tableData.value = tableData.value.filter(c => c.case_module === filters.module)
    }
    if (filters.priority) {
      tableData.value = tableData.value.filter(c => c.case_priority === filters.priority)
    }
    versionStats.value = statsRes.data || statsRes
    // 回填侧边栏版本计数
    const node = findVersionNode(viewTree.value, vid)
    if (node) node.count = versionStats.value.total
  } catch (error) {
    ElMessage.error('加载版本用例失败')
  } finally {
    loading.value = false
  }
}

const findVersionNode = (nodes, vid) => {
  for (const n of nodes) {
    if (n.kind === 'version' && n.id === vid) return n
    if (n.children) {
      const found = findVersionNode(n.children, vid)
      if (found) return found
    }
  }
  return null
}

const resetFilters = () => {
  Object.assign(filters, { module: '', priority: '', status: '' })
  reload()
}

// ------- 基线视图 CRUD（沿用原逻辑） -------
const dialogVisible = ref(false)
const isEdit = ref(false)
const isView = ref(false)
const submitLoading = ref(false)
const formRef = ref()
const fileInput = ref()

const form = reactive({
  id: null, case_number: '', title: '', description: '', module: '',
  priority: 'P2', status: 'draft', preconditions: '', expected_result: '', stepsText: '', automation_script: ''
})

const rules = {
  title: [{ required: true, message: '请输入用例标题', trigger: 'blur' }],
  module: [{ required: true, message: '请输入所属模块', trigger: 'blur' }],
  expected_result: [{ required: true, message: '请输入预期结果', trigger: 'blur' }]
}

const dialogTitle = computed(() => {
  if (isView.value) return '查看用例'
  return isEdit.value ? '编辑用例' : '新增用例'
})

const showAddDialog = () => {
  isEdit.value = false
  isView.value = false
  Object.assign(form, {
    id: null, case_number: '', title: '', description: '', module: '',
    priority: 'P2', status: 'draft', preconditions: '', expected_result: '', stepsText: '', automation_script: ''
  })
  dialogVisible.value = true
}

const handleView = (row) => {
  isEdit.value = true
  isView.value = true
  Object.assign(form, row, {
    stepsText: stepsToText(row.steps)
  })
  dialogVisible.value = true
}

const handleEdit = (row) => {
  isEdit.value = true
  isView.value = false
  Object.assign(form, row, { stepsText: stepsToText(row.steps) })
  dialogVisible.value = true
}

const stepsToText = (steps) => Array.isArray(steps)
  ? steps.map(s => typeof s === 'string' ? s : (s.step || '')).join('\n')
  : ''

const handleSubmit = async () => {
  if (isView.value) { dialogVisible.value = false; return }
  await formRef.value.validate()
  submitLoading.value = true
  try {
    const payload = { ...form }
    payload.steps = form.stepsText
      ? form.stepsText.split('\n').map(s => s.trim()).filter(Boolean) : []
    delete payload.stepsText
    if (!payload.case_number) delete payload.case_number
    if (isEdit.value) {
      await updateTestCase(form.id, payload)
      ElMessage.success('更新成功')
    } else {
      await createTestCase(payload)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    reload()
  } catch (error) {
    const msg = error?.response?.data
    ElMessage.error(typeof msg === 'string' ? msg : (msg ? Object.values(msg).flat().join('; ') : '操作失败'))
  } finally {
    submitLoading.value = false
  }
}

const handleDelete = async (row) => {
  try {
    await ElMessageBox.confirm(`确定要删除用例 ${row.title} 吗？各版本基线中的引用将一并删除。`, '提示', { type: 'warning' })
    await deleteTestCase(row.id)
    ElMessage.success('删除成功')
    await reload()
    loadViewTree()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('删除失败')
  }
}

// ------- 版本视图操作 -------
const handleViewVersionCase = (row) => {
  isEdit.value = true
  isView.value = true
  Object.assign(form, {
    id: row.test_case, case_number: row.case_number, title: row.case_title,
    description: '', module: row.case_module, priority: row.case_priority,
    status: 'draft', preconditions: '', expected_result: '', stepsText: ''
  })
  dialogVisible.value = true
}

const changeVersionCaseStatus = async (row, status) => {
  try {
    await updateVersionCaseStatus(currentView.value.id, row.id, status)
    row.execution_status = status
    const statsRes = await getVersionCaseStatistics(currentView.value.id)
    versionStats.value = statsRes.data || statsRes
  } catch (e) {
    ElMessage.error('状态更新失败')
  }
}

const handleRemoveFromVersion = async (row) => {
  await ElMessageBox.confirm(`把用例「${row.case_number}」移出本版本基线？（平台基线主库与其他版本不受影响）`, '确认', { type: 'warning' })
  try {
    await unbindVersionCase(currentView.value.id, row.id)
    ElMessage.success('已移出版本')
    reload()
    loadViewTree()
  } catch (e) {
    ElMessage.error('操作失败')
  }
}

// 版本内新建
const versionCaseDialog = ref(false)
const versionCaseForm = reactive({ title: '', case_number: '', module: '', priority: 'P2', expected_result: '', stepsText: '' })

const showVersionCreateCase = () => {
  Object.assign(versionCaseForm, { title: '', case_number: '', module: '', priority: 'P2', expected_result: '', stepsText: '' })
  versionCaseDialog.value = true
}

const submitVersionCase = async () => {
  if (!versionCaseForm.title) { ElMessage.warning('请填写用例名称'); return }
  try {
    const res = await createCaseInVersion(currentView.value.id, {
      title: versionCaseForm.title,
      case_number: versionCaseForm.case_number || null,
      module: versionCaseForm.module || undefined,
      priority: versionCaseForm.priority,
      expected_result: versionCaseForm.expected_result,
      steps: versionCaseForm.stepsText
        ? versionCaseForm.stepsText.split('\n').map(s => s.trim()).filter(Boolean) : [],
    })
    const d = res.data || res
    ElMessage.success(`用例${d.case_number}已创建并入版本基线`)
    versionCaseDialog.value = false
    reload()
    loadViewTree()
  } catch (e) {
    const msg = e?.response?.data?.message
    ElMessage.error(msg ? `创建失败: ${msg}` : '创建失败')
  }
}

// 从基线导入
const versionBindDialog = ref(false)
const bindSearch = ref('')
const bindOptions = ref([])
const bindLoading = ref(false)
const selectedBindIds = ref([])

const showVersionBindDialog = async () => {
  versionBindDialog.value = true
  selectedBindIds.value = []
  await loadBindOptions()
}

const loadBindOptions = async () => {
  bindLoading.value = true
  try {
    const res = await getTestCaseList({ page_size: 100, search: bindSearch.value })
    const d = res.data || res
    bindOptions.value = d.results || []
  } catch (e) {
    bindOptions.value = []
  } finally {
    bindLoading.value = false
  }
}

const onBindSelection = (selection) => {
  selectedBindIds.value = selection.map(s => s.id)
}

const submitVersionBind = async () => {
  try {
    const res = await bindVersionCases(currentView.value.id, selectedBindIds.value)
    const d = res.data || res
    ElMessage.success(`导入${d.created}条` + (d.skipped ? `，跳过已存在${d.skipped}条` : ''))
    versionBindDialog.value = false
    reload()
    loadViewTree()
  } catch (e) {
    ElMessage.error('导入失败')
  }
}

// 从其他版本同步
const versionSyncDialog = ref(false)
const syncFromVersionId = ref(null)
const otherVersions = computed(() =>
  allVersions.value.map(v => ({
    id: v.id, label: v.treeLabel, disabled: v.id === currentView.value.id
  })))

const showVersionSyncDialog = () => {
  syncFromVersionId.value = null
  versionSyncDialog.value = true
}

const submitVersionSync = async () => {
  try {
    const res = await bindVersionCasesFromVersions(currentView.value.id, syncFromVersionId.value)
    const d = res.data || res
    ElMessage.success(`从来源版本引入${d.created}条用例`)
    versionSyncDialog.value = false
    reload()
    loadViewTree()
  } catch (e) {
    ElMessage.error('同步失败')
  }
}

// ------- 导入导出（基线视图） -------
const handleImport = () => fileInput.value.click()

const handleDownloadTemplate = async () => {
  try {
    const res = await downloadImportTemplate()
    const url = URL.createObjectURL(new Blob([res]))
    const link = document.createElement('a')
    link.href = url
    link.download = '测试用例导入模板.xlsx'
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error('模板下载失败')
  }
}

const handleFileChange = async (event) => {
  const file = event.target.files[0]
  if (!file) return
  try {
    const res = await importTestCases(file)
    const data = res.data || res
    if (data && Array.isArray(data.errors) && data.errors.length > 0) {
      const detail = data.errors.map(e => `第${e.row}行: ${e.reason}`).join('\n')
      ElMessage.warning(`导入${data.count}条，失败${data.errors.length}条：\n${detail}`)
    } else {
      ElMessage.success(`导入成功${data && data.count ? `（${data.count}条）` : ''}`)
    }
    reload()
    loadViewTree()
  } catch (error) {
    const msg = error?.response?.data?.message
    ElMessage.error(msg ? `导入失败: ${msg}` : '导入失败')
  }
  event.target.value = ''
}

const handleExport = async () => {
  try {
    const res = await exportTestCases(filters)
    const blob = new Blob([res], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'test_cases.xlsx'
    a.click()
    window.URL.revokeObjectURL(url)
    ElMessage.success('导出成功')
  } catch (error) {
    ElMessage.error('导出失败')
  }
}

// ------- 展示辅助 -------
const getPriorityType = (priority) => {
  const typeMap = { P0: 'danger', P1: 'warning', P2: 'primary', P3: 'info' }
  return typeMap[priority] || 'info'
}

const getPriorityText = (priority) => {
  const textMap = { P0: 'P0', P1: 'P1', P2: 'P2', P3: 'P3',
                    low: 'P3', medium: 'P2', high: 'P1', critical: 'P0' }
  return textMap[priority] || priority
}

const getStatusType = (status) => {
  const typeMap = { draft: 'info', active: 'success', archived: 'warning' }
  return typeMap[status] || 'info'
}

const getStatusText = (status) => {
  const textMap = { draft: '草稿', active: '激活', archived: '归档' }
  return textMap[status] || status
}

onMounted(() => {
  loadViewTree()
  loadTestCases()
  loadModuleOptions()
})
</script>

<style scoped>
.testcases-page {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.filter-form {
  margin-bottom: 20px;
}
</style>
